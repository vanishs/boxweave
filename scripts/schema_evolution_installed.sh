#!/bin/sh
# Focused independent hosted VM fixture. No shared or nested host fallback.
set -eu
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "${GITHUB_REPOSITORY:-}" = vanishs/boxweave
test "${GITHUB_EVENT_NAME:-}" = pull_request
case "${GITHUB_WORKFLOW_REF:-}" in
  vanishs/boxweave/.github/workflows/v1-schema-evolution-installed.yml@*) ;;
  *) exit 1 ;;
esac
test "$(git rev-parse HEAD)" = "${SCHEMA_HEAD:?}"
test -z "$(git status --porcelain)"
python3 -m py_compile scripts/schema_evolution_installed.py scripts/schema_evolution_demo.py
test "$(id -u)" != 0
sudo -n true
grep -qx 'ID=ubuntu' /etc/os-release
grep -Eq '^VERSION_ID="?24\.04"?$' /etc/os-release
for path in /var/lib/incus /var/lib/boxweave /var/lib/boxweave-native-prereq-v1.json /var/lib/boxweave-scoped-peer-v2 /var/lib/boxweave-forward-upgrade-v1.json /usr/local/bin/boxweave /etc/systemd/system/boxweave.service; do
  test ! -e "$path" && test ! -L "$path"
done
! id boxweave >/dev/null 2>&1
# Same protected root parent contract as N2.
sudo python3 - <<'PYCI'
import os, stat
for path in ("/", "/usr", "/usr/local", "/usr/local/bin"):
    s = os.lstat(path)
    assert stat.S_ISDIR(s.st_mode) and s.st_uid == 0
    if path in ("/usr/local", "/usr/local/bin"):
        os.chmod(path, stat.S_IMODE(s.st_mode) & ~0o022)
    assert not os.lstat(path).st_mode & 0o022
PYCI
work="$(mktemp -d /tmp/bw-schema-evolution.XXXXXX)"
chmod 0755 "$work"
python3 scripts/ci_candidate_build.py 1.6.1-rc.1 "$SCHEMA_HEAD" amd64 "$work/candidate-a"
candidate_dir="$work"
python3 scripts/ci_candidate_build.py 1.6.1-rc.2 "$SCHEMA_HEAD" amd64 "$work/candidate-b"
first="$(sha256sum "$candidate_dir/candidate-a" | cut -d' ' -f1)"
second="$(sha256sum "$candidate_dir/candidate-b" | cut -d' ' -f1)"
test "$first" != "$second"
private_dir=""
if test "$SCHEMA_SOURCE" = fresh-v10; then
  private_dir="$work/private-schema11"
  python3 scripts/schema_evolution_candidate.py "$SCHEMA_HEAD" "$private_dir"
fi
case "${SCHEMA_SOURCE:?}" in
  1.2.0)
    old_sha=7721f6ae5a7e9e5e2160beaad1c351b923a8018b63af207839ab7c34eb453cb4
    wrapper_sha=cc9a6e3703eb2bed397a1d56af58e20390c35f42678d669f57430487d9b7e5c6
    old_commit=b03327fe8e699ea3ef221b6d797b4ae695ff1ac2 ;;
  1.1.0)
    old_sha=46d75225b5cf336f77db8c7e75a0f379433a152963676cf5397fa51d90d3dd64
    wrapper_sha=3fb30f952f56d1c83e8a803ca000a8e7995a039123acb69ba5fc51ac6b49b2ef
    old_commit=d49f77ab64daf456a687d48465626c3daaebe9c3 ;;
  1.0.0)
    old_sha=4ec495db0c1ca450b6eb633b470cd0b4b14c74102b5e9cb95cc84d5a9c1ed9f5
    wrapper_sha=9a2eb16bbc6e987fb28de3d10137a25bda4568017a30d18b075113a6c6c95d22
    old_commit=4b27f01994064d664286e88d16a94deba7b0f838 ;;
  1.3.2)
    old_sha=87893aea49038124a6b053b5cdcd3cdaa9d148cf98a862c1df65e310a5d2b396
    wrapper_sha=1461891c6a54eaf09be17da99640265308b2aeaf3324a4209752093d86c32a6f
    old_commit=3d3ed29bc293202a3a01800d247aea7f8b900c48 ;;
  fresh-v10)
    old_sha="$first"
    python3 scripts/generate_install_wrapper.py --output "$work/source-install.sh"
    wrapper_sha="$(sha256sum "$work/source-install.sh" | cut -d' ' -f1)"
    old_commit="$SCHEMA_HEAD" ;;
  *) exit 1 ;;
esac
if test "$SCHEMA_SOURCE" = fresh-v10; then
  cp "$work/candidate-a" "$work/source"
else
  release="$SCHEMA_SOURCE"
  base="https://github.com/vanishs/boxweave/releases/download/v$release"
  curl -fsSL --connect-timeout 15 --max-time 120 "$base/boxweave-v$release-linux-amd64" -o "$work/source"
  curl -fsSL --connect-timeout 15 --max-time 60 "$base/install.sh" -o "$work/source-install.sh"
fi
printf '%s  %s\n' "$old_sha" "$work/source" "$wrapper_sha" "$work/source-install.sh" | sha256sum -c
chmod 0755 "$work/source"
python3 - "$work/source" "$SCHEMA_SOURCE" "$old_commit" <<'PYCI'
import json, subprocess, sys
binary, source, commit = sys.argv[1:]
x = json.loads(subprocess.check_output([binary, "build-info"]))
assert x["commit"] == commit
if source == "fresh-v10":
    assert x["version"] == "1.6.1-rc.1" and x["state_schema"] == 10 and x["forward_baseline"] == "scoped-evolution-v1"
else:
    assert x["version"] == source and x["state_schema"] == 8 and x["forward_baseline"] == "scoped-v2-schema8-forward-v2"
print("E3A_INSTALLED_SOURCE_BUILD", source, x["commit"], flush=True)
PYCI
# Use original signed APT helpers and the original source's native plan.
sudo env GITHUB_ACTIONS="$GITHUB_ACTIONS" RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" python3 scripts/pr191_ci_apt_sources.py
. scripts/pr191_ci_apt_stage.sh
ci_apt_stage ubuntu-index 360 update
ci_apt_stage ubuntu-packages 300 install -y --no-install-recommends ca-certificates curl gpg dnsmasq-base conntrack nftables iproute2
curl -fsSL --retry 2 --retry-max-time 75 --connect-timeout 15 --max-time 35 https://pkgs.zabbly.com/key.asc -o "$work/key.asc"
python3 scripts/pr191_ci_apt_sources.py verify-incus-key "$work/key.asc"
sudo install -m 0644 "$work/key.asc" /etc/apt/keyrings/bw-n2-install.asc
echo 'deb [arch=amd64 signed-by=/etc/apt/keyrings/bw-n2-install.asc] https://pkgs.zabbly.com/incus/stable noble main' | sudo tee /etc/apt/sources.list.d/bw-n2-install.list >/dev/null
ci_apt_stage incus-index 360 update
pkg="$(python3 scripts/pr191_ci_apt_sources.py incus-package)"
test -n "$pkg"
ci_apt_config "$work/ci-apt.conf"
sudo timeout --kill-after=15s 120s env DEBIAN_FRONTEND=noninteractive APT_CONFIG="$work/ci-apt.conf" "$work/source" native-plan -incus-package-version "$pkg" > "$work/bootstrap-plan.json"
digest="$(python3 -c 'import json,sys,re;x=json.load(open(sys.argv[1]));assert x["mode"]=="fresh-install-proposed" and re.fullmatch("[a-f0-9]{64}",x["plan_sha256"]);print(x["plan_sha256"])' "$work/bootstrap-plan.json")"
sudo timeout --kill-after=15s 600s env DEBIAN_FRONTEND=noninteractive APT_CONFIG="$work/ci-apt.conf" "$work/source" native-bootstrap -incus-package-version "$pkg" -native-plan-sha256 "$digest" -approve-native-bootstrap > "$work/bootstrap-apply.json"
python3 -c 'import json,sys;assert json.load(open(sys.argv[1]))["mode"]=="new-daemon-ready"' "$work/bootstrap-apply.json"
project="user-$(id -u boxweave)"
test "$(sudo incus project get "$project" restricted)" = true
test -z "$(sudo incus list --all-projects -c n -f csv)"
# The separate native Project is created only after clean bootstrap and
# before the managed controller exists. The test removes its exact empty
# probe and verifies the managed Project was not changed.
probe_rc=0
if test "$SCHEMA_SOURCE" = fresh-v10; then
  go test -c -o "$work/project-policy-native.test" ./internal/install
  sudo incus project show "$project" > "$work/managed-project-before.yaml"
  sudo env BW_P7_PROJECT_NATIVE_PROBE=1 GITHUB_ACTIONS="$GITHUB_ACTIONS" \
    RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" GITHUB_REPOSITORY="$GITHUB_REPOSITORY" \
    GITHUB_EVENT_NAME="$GITHUB_EVENT_NAME" GITHUB_WORKFLOW_REF="$GITHUB_WORKFLOW_REF" \
    "$work/project-policy-native.test" -test.run '^TestEvolutionBaselineProjectNativeProbe$' -test.v -test.timeout=120s || probe_rc=$?
  # If the probe failed but left no residual Project or managed drift, still
  # collect the independent schema evidence. The lane remains failed below.
  sudo incus project list -c n -f csv > "$work/projects-after-probe.txt"
  ! grep -Fxq 'bw-p7-project-policy-probe' "$work/projects-after-probe.txt" || exit 1
  sudo incus project show "$project" > "$work/managed-project-after.yaml"
  cmp "$work/managed-project-before.yaml" "$work/managed-project-after.yaml"
  if test "$probe_rc" = 0; then
    echo "P7_NATIVE_PROJECT_PAIR_PROBE=PASS $SCHEMA_SOURCE $SCHEMA_HEAD"
  fi
fi
sudo sh "$work/source-install.sh" --plan --scoped-peer-fresh --project "$project" --local-binary "$work/source" --sha256 "$old_sha" > "$work/install-plan.txt"
host="$(sed -n 's/^host_machine_id_sha256=//p' "$work/install-plan.txt")"
review="$(sed -n 's/^scoped_fresh_review_sha256=//p' "$work/install-plan.txt")"
python3 -c 'import re,sys;assert all(re.fullmatch("[a-f0-9]{64}",x) for x in sys.argv[1:])' "$host" "$review"
sudo sh "$work/source-install.sh" --apply --scoped-peer-fresh --project "$project" --local-binary "$work/source" --sha256 "$old_sha" --confirm-host-sha256 "$host" --scoped-fresh-review-sha256 "$review"
test "$(sudo sha256sum /usr/local/bin/boxweave | cut -d' ' -f1)" = "$old_sha"
sudo systemctl is-active --quiet boxweave.service boxweave-scoped-guard.service boxweave-scoped-lifecycle.service
sudo incus image copy images:ubuntu/24.04 local: --target-project "$project" --alias boxweave-ubuntu-24.04
# Only the authorized disposable actor sees the credential. Keep it out of logs.
sudo env SCHEMA_SOURCE="$SCHEMA_SOURCE" SCHEMA_HEAD="$SCHEMA_HEAD" GITHUB_ACTIONS="$GITHUB_ACTIONS" \
  RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" GITHUB_REPOSITORY="$GITHUB_REPOSITORY" \
  GITHUB_EVENT_NAME="$GITHUB_EVENT_NAME" GITHUB_WORKFLOW_REF="$GITHUB_WORKFLOW_REF" \
  python3 scripts/schema_evolution_installed.py "$project" "$candidate_dir" "$old_sha" "$first" "$second" "$private_dir"
test "$probe_rc" = 0
