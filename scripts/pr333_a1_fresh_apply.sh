#!/bin/sh
# PR #333 A1 reviewed fresh install on an empty nested lab.
# MODE=unattended uses explicit --apply with plan digests.
# MODE=interactive uses a pty and types the documented approval text.
set -eu

if [ "$#" -ne 2 ] || [ "$1" != "--exact-empty-lab" ]; then
  echo "usage: $0 --exact-empty-lab unattended|interactive" >&2
  exit 2
fi
MODE=$2
case "$MODE" in
  unattended|interactive) ;;
  *) echo "unsupported mode: $MODE" >&2; exit 2 ;;
esac

test "$(id -u)" = 0
test ! -e /usr/local/bin/boxweave
CAND=/root/pr333/candidate
test -x "$CAND/install.sh"
test -x "$CAND/boxweave"
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
PROTECTED='10.249.1.0/24,fd42:13bd:c9f1:24a3::/64'
UPLINK=@default
PROJECT=user-1001

echo "INVENTORY_BEFORE"
ip -br addr
ip route
ip -6 route
nft list tables || true
"$CAND/boxweave" build-info

PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64
echo "PARSED_HOST=$HOST"
echo "PARSED_REVIEW=$REVIEW"

if [ "$MODE" = unattended ]; then
  "$CAND/install.sh" --apply --fresh --project "$PROJECT" --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
    --local-binary "$CAND/boxweave" --sha256 "$SHA" \
    --confirm-host-sha256 "$HOST" \
    --scoped-fresh-review-sha256 "$REVIEW"
else
  python3 - "$CAND/install.sh" "$CAND/boxweave" "$SHA" "$UPLINK" "$PROTECTED" "$PROJECT" <<'PY'
import os, pty, select, sys, time
script, binary, sha, uplink, protected, project = sys.argv[1:]
cmd = ["sh", script, "--interactive", "--fresh", "--lan-uplink", uplink,
       "--lan-protected", protected, "--local-binary", binary, "--sha256", sha,
       "--project", project]
pid, fd = pty.fork()
if pid == 0:
    os.execvp(cmd[0], cmd)
buf = b""
deadline = time.time() + 420
approved = False
oauth_declined = False
while time.time() < deadline:
    ready, _, _ = select.select([fd], [], [], 1)
    if fd in ready:
        try:
            chunk = os.read(fd, 4096)
        except OSError:
            break
        if not chunk:
            break
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
        buf += chunk
        if (not approved) and b"Type INSTALL SCOPED " in buf:
            os.write(fd, f"INSTALL SCOPED {project}\n".encode())
            approved = True
        if (not oauth_declined) and b"Configure a new OAuth approval password?" in buf:
            os.write(fd, b"N\n")
            oauth_declined = True
    else:
        wpid, status = os.waitpid(pid, os.WNOHANG)
        if wpid == pid:
            if os.WIFEXITED(status):
                raise SystemExit(os.WEXITSTATUS(status))
            raise SystemExit(1)
else:
    os.kill(pid, 9)
    raise SystemExit("interactive install timed out")
_, status = os.waitpid(pid, 0)
if not approved:
    raise SystemExit("interactive prompt not observed")
if not oauth_declined:
    raise SystemExit("oauth prompt not observed")
if os.WIFEXITED(status):
    raise SystemExit(os.WEXITSTATUS(status))
raise SystemExit(1)
PY
fi

echo "INVENTORY_AFTER"
test -x /usr/local/bin/boxweave
/usr/local/bin/boxweave build-info
systemctl is-active boxweave.service
systemctl is-active boxweave-scoped-guard.service boxweave-scoped-lifecycle.service
nft list tables
ip -d link show | sed -n '1,80p'
echo "PR333_A1_FRESH_APPLY=PASS mode=$MODE"
