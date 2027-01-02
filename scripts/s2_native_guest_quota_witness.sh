#!/bin/sh
# Sourced only by the guarded disposable S2/N2 lab after exact fixture Create.
# The caller owns lifecycle and supplies the restricted native SDK function.
set -eu
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "$(id -u)" != 0
case "$work" in /tmp/bw-v1-s2-ghci.*|/tmp/bw-n2-installed.*) ;; *) exit 88 ;; esac
test "$project" = "user-$(id -u boxweave)"
test "$quota_name" = bw-s2-quota-native-110h
test "$(sudo incus config get "$quota_name" volatile.uuid --project "$project")" = "$quota_uuid"
test "$(findmnt -n -o FSTYPE --mountpoint "$work/mounted")" = ext4
findmnt -n -o OPTIONS --mountpoint "$work/mounted" | grep -Eq '(^|,)prjquota(,|$)'
test "$(sudo incus storage get bw-s2-native-pool source)" = "$work/mounted/native-pool"
# Wait for read-only guest shell readiness, never retry a native mutation.
ready=0
for attempt in $(seq 1 40); do
  if sudo incus exec "$quota_name" --project "$project" -- /bin/true >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
test "$ready" -eq 1
s2_quota_native seed > "$work/quota-guest-seed.txt"
grep -Fqx "S2_NATIVE_QUOTA_SPOOL_SEEDED=PASS" "$work/quota-guest-seed.txt"

native_quota_spool="$(printf '/var/lib/incus/containers/%s_%s/exec-output' "$project" "$quota_name")"
sudo test -d "$native_quota_spool"
test "$(sudo stat -Lc '%d' "$native_quota_spool")" = "$(sudo stat -Lc '%d' "$work/mounted/native-pool")"
test "$(sudo stat -Lc '%d' "$native_quota_spool")" != "$(sudo stat -Lc '%d' /)"
sudo lsattr -p -d "$native_quota_spool"
quota_state_url="/1.0/storage-pools/bw-s2-native-pool/volumes/container/$quota_name/state?project=$project"
sudo incus query "$quota_state_url" > "$work/quota-guest-before.json"
quota_values="$(python3 - "$work/quota-guest-before.json" <<'PY'
import json,sys
v=json.load(open(sys.argv[1]))
v=v.get("metadata",v)["usage"]
print(int(v["used"]),int(v["total"]))
PY
)"
quota_used="$(printf '%s\n' "$quota_values" | awk '{print $1}')"
quota_limit="$(printf '%s\n' "$quota_values" | awk '{print $2}')"
test "$quota_limit" -eq 2147483648
test "$quota_used" -gt 10485760
quota_headroom=50331648
quota_fill_bytes=$((quota_limit - quota_used - quota_headroom))
test "$quota_fill_bytes" -gt 1073741824
physical_available="$(df -B1 --output=avail "$work/mounted" | tail -n1 | tr -d ' ')"
test "$physical_available" -gt $((quota_fill_bytes + 268435456))
host_available_before_fill="$(df -B1 --output=avail / | tail -n1 | tr -d ' ')"
test "$host_available_before_fill" -gt $((quota_fill_bytes + 4294967296))
quota_filler="$native_quota_spool/.boxweave-s2-guest-quota-filler"
sudo test ! -e "$quota_filler"
sudo timeout 30s setpriv --bounding-set=-sys_resource --nnp -- \
  fallocate -l "$quota_fill_bytes" "$quota_filler"
sudo incus query "$quota_state_url" > "$work/quota-guest-filled.json"
quota_used_filled="$(python3 - "$work/quota-guest-filled.json" <<'PY'
import json,sys
v=json.load(open(sys.argv[1]))
print(int(v.get("metadata",v)["usage"]["used"]))
PY
)"
test "$quota_used_filled" -gt $((quota_limit - 100663296))
test "$quota_used_filled" -le "$quota_limit"
echo "S2_NATIVE_GUEST_EXEC_QUOTA_NEAR_LIMIT_PRECONDITION=PASS"

# This original Incus operation is dispatched ONCE by the test-only native
# SDK helper. It tries to record 128MiB with only ~48MiB of quota left.
s2_quota_native flood > "$work/quota-guest-flood.txt"
quota_exec_id="$(sed -n 's/^S2_NATIVE_QUOTA_OP_ID=//p' "$work/quota-guest-flood.txt")"
echo "$quota_exec_id" | grep -Eq '^[0-9a-f-]{36}$'
grep -Fq 'S2_NATIVE_QUOTA_OP_STATUS=' "$work/quota-guest-flood.txt"
grep -Fq 'S2_NATIVE_QUOTA_OP_STATUS_CODE=' "$work/quota-guest-flood.txt"
# Only original Incus native status, operation ID and observed guest exit;
# no auth material, guest output or arbitrary host paths are logged.
cat "$work/quota-guest-flood.txt"
quota_stdout="$(printf '%s/exec_%s.stdout' "$native_quota_spool" "$quota_exec_id")"
sudo test -f "$quota_stdout"
quota_stdout_bytes="$(sudo stat -c '%s' "$quota_stdout")"
echo "S2_NATIVE_GUEST_QUOTA_PARTIAL_STDOUT_BYTES=$quota_stdout_bytes"
test "$quota_stdout_bytes" -gt 0
test "$quota_stdout_bytes" -lt 134217728
# Native quota recovery may briefly overlap Incus's accounting refresh.
# A failed read is NOT proof of safe quota; bounded read-only retries leave
# the original native Exec, SQLite and output files completely untouched.
quota_read_pass=0
for quota_attempt in 1 2 3 4; do
  if sudo incus query "$quota_state_url" > "$work/quota-guest-after-output.json"; then
    quota_read_pass=1
    break
  fi
  echo "S2_NATIVE_GUEST_QUOTA_STATE_TRANSIENT_READ_FAIL_ATTEMPT=$quota_attempt"
  sleep 1
done
if [ "$quota_read_pass" -ne 1 ]; then
  echo "S2_NATIVE_FAIL: actual native post-quota used/total unavailable" >&2
  exit 121
fi
quota_used_output="$(python3 - "$work/quota-guest-after-output.json" <<'PY'
import json,sys
v=json.load(open(sys.argv[1]))
print(int(v.get("metadata",v)["usage"]["used"]))
PY
)"
echo "S2_NATIVE_GUEST_QUOTA_USAGE_AFTER_OUTPUT_BYTES=$quota_used_output"
echo "S2_NATIVE_GUEST_QUOTA_VERIFIED_LIMIT_BYTES=$quota_limit"
if [ "$quota_used_output" -gt "$quota_limit" ]; then
  # Same one-block kernel accounting edge as the MCP quota witness.
  quota_block_size="$(stat -f -c %S "$work/mounted")"
  test "$quota_block_size" -gt 0
  if [ "$quota_used_output" -gt $((quota_limit + quota_block_size)) ]; then
    echo "S2_NATIVE_FAIL: actual native quota usage exceeded real limit" >&2
    exit 122
  fi
  quota_kernel="$(sudo python3 scripts/s2_project_quota_state.py "$native_quota_spool")"
  quota_kernel_used="$(printf '%s\n' "$quota_kernel" | sed -n 's/^USED_BYTES=//p')"
  quota_kernel_hard="$(printf '%s\n' "$quota_kernel" | sed -n 's/^HARD_LIMIT_BYTES=//p')"
  test "$quota_kernel_used" = "$quota_used_output"
  test "$quota_kernel_hard" = "$quota_limit"
  quota_probe="$native_quota_spool/.boxweave-s2-native-quota-one-block-probe"
  sudo test ! -e "$quota_probe"
  quota_probe_rc=0
  sudo env LC_ALL=C timeout 20s setpriv --bounding-set=-sys_resource --nnp -- \
    fallocate -l $((quota_block_size * 2)) "$quota_probe" > "$work/quota-one-block-probe.log" 2>&1 || quota_probe_rc=$?
  if [ "$quota_probe_rc" -eq 0 ] || ! grep -Fq 'Disk quota exceeded' "$work/quota-one-block-probe.log"; then
    echo "S2_NATIVE_FAIL: one filesystem block overage was not refused by kernel project quota" >&2
    cat "$work/quota-one-block-probe.log" >&2 || :
    sudo rm -f -- "$quota_probe"
    exit 122
  fi
  sudo rm -f -- "$quota_probe"
  sudo test ! -e "$quota_probe"
  echo "S2_NATIVE_GUEST_QUOTA_ONE_BLOCK_KERNEL_REFUSAL=PASS"
fi
echo "S2_NATIVE_REAL_GUEST_RECORDED_EXEC_QUOTA_PARTIAL_OUTPUT=PASS"

# Remove only the unique quota-test filler, NEVER original native
# stdout/stderr or an unresolved task. Independently confirm recovered space.
sudo rm -f -- "$quota_filler"
sudo test ! -e "$quota_filler"
sudo incus query "$quota_state_url" > "$work/quota-guest-reclaimed.json"
quota_used_reclaimed="$(python3 - "$work/quota-guest-reclaimed.json" <<'PY'
import json,sys
v=json.load(open(sys.argv[1]))
print(int(v.get("metadata",v)["usage"]["used"]))
PY
)"
test "$quota_used_reclaimed" -lt $((quota_used_output - quota_fill_bytes / 2))
test "$(sudo incus config get "$quota_name" volatile.uuid --project "$project")" = "$quota_uuid"
# Independent kernel refusal on the same exact owned volume after reclaim.
# The legacy 3GiB probe remains unchanged. Only the installed one-use
# Scoped runner executes this additional oracle, with physical headroom.
if [ "${P1B_S2_PHYSICAL_QUOTA:-0}" = 1 ]; then
  test "${PR178_SCOPED_N2:-0}" = 1
  test "$(sudo incus config device get "$quota_name" root size --project "$project")" = 2GiB
  test "$(sudo stat -Lc '%d' "$native_quota_spool")" = "$(sudo stat -Lc '%d' "$work/mounted/native-pool")"
  edquot_bytes=$((quota_limit + 4194304))
  physical_available="$(df -B1 --output=avail "$work/mounted" | tail -n1 | tr -d ' ')"
  host_available="$(df -B1 --output=avail / | tail -n1 | tr -d ' ')"
  test "$physical_available" -gt $((edquot_bytes + 268435456))
  test "$host_available" -gt $((edquot_bytes + 4294967296))
  edquot_file="$native_quota_spool/.boxweave-p1b-independent-edquot"
  sudo test ! -e "$edquot_file"
  sudo test ! -L "$edquot_file"
  edquot_rc=0
  sudo env LC_ALL=C timeout 40s setpriv --bounding-set=-sys_resource --nnp -- fallocate -l "$edquot_bytes" "$edquot_file" > "$work/direct-edquot.log" 2>&1 || edquot_rc=$?
  if [ "$edquot_rc" -eq 0 ] || ! grep -Fq 'Disk quota exceeded' "$work/direct-edquot.log"; then
    echo P1B_SCOPED_INDEPENDENT_EDQUOT_NOT_PROVED >&2
    exit 106
  fi
  sudo rm -- "$edquot_file"
  sudo test ! -e "$edquot_file"
  sudo incus query "$quota_state_url" > "$work/direct-edquot-after.json"
  # Incus may create additional guest exec output and metadata between
  # observations. A 1MiB delta from the earlier reclaimed sample is not
  # the quota contract. Recheck the actual kernel project-quota counters
  # after removing the unique EDQUOT probe; require independent API parity,
  # the unchanged hard limit and preserved large-volume reclamation.
  quota_kernel_after="$(sudo python3 scripts/s2_project_quota_state.py "$native_quota_spool")"
  quota_kernel_after_used="$(printf '%s\n' "$quota_kernel_after" | sed -n 's/^USED_BYTES=//p')"
  quota_kernel_after_hard="$(printf '%s\n' "$quota_kernel_after" | sed -n 's/^HARD_LIMIT_BYTES=//p')"
  python3 - "$work/direct-edquot-after.json" "$quota_limit" "$quota_used_reclaimed" \
    "$quota_used_output" "$quota_fill_bytes" "$quota_kernel_after_used" "$quota_kernel_after_hard" <<'EDQUOT'
import json,sys
v=json.load(open(sys.argv[1]))
u=v.get("metadata",v)["usage"]
total,used,limit,reclaimed,filled,fill_bytes,kernel_used,kernel_hard = (
    int(u["total"]),int(u["used"]),*(int(v) for v in sys.argv[2:]))
print("P1B_SCOPED_EDQUOT_ACCOUNTING"
      f" total={total} used={used} expected_limit={limit}"
      f" reclaimed={reclaimed} delta={used-reclaimed}"
      f" kernel_used={kernel_used} fill_bytes={fill_bytes}",flush=True)
assert total==limit==kernel_hard, "EDQUOT hard limit changed or kernel and Incus disagree"
assert 0<=used<=limit, "EDQUOT postimage exceeded the quota limit"
assert used==kernel_used, "EDQUOT postimage disagrees with kernel project-quota accounting"
# The first reclamation check already required >half the disposable filler
# to be freed. This post-probe observation independently preserves that
# same actual reclaimed capacity without treating unrelated small live
# guest writes as a leaked EDQUOT probe.
assert used < filled-fill_bytes//2, "EDQUOT postimage lost proven reclaimed capacity"
print("P1B_SCOPED_INDEPENDENT_EDQUOT_REAL_KERNEL_REFUSAL=PASS")
EDQUOT
fi
