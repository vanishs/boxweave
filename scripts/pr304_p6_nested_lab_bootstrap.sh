#!/usr/bin/env bash
# P6.1 parent-lab bootstrap: generate install wrapper, build activate test
# binary, recreate a clean nesting host, then run full L0/L1 acceptance.
# Usage: pr304_p6_nested_lab_bootstrap.sh --exact-product-lab
set -euo pipefail
[[ ${1:-} == --exact-product-lab && $# == 1 ]]
[[ $(id -u) == 0 ]]
systemctl is-active --quiet boxweave.service
PROJECT="user-$(id -u boxweave)"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
WORKDIR=${BOXWEAVE_PR304_P61_WORKDIR:-/root/pr304-p4}
SRC=${BOXWEAVE_PR304_P61_SRC:-$WORKDIR/src}
OUTDIR=$WORKDIR/p61-build
mkdir -p "$OUTDIR"

test -f "$SCRIPT_DIR/mcp_testkit.py"
test -f "$SCRIPT_DIR/pr304_p6_nested_host_create.sh"
test -f "$SCRIPT_DIR/pr304_p6_nested_l01_accept.sh"
test -x /usr/local/bin/boxweave
test -d "$SRC"

export PATH=/usr/local/go/bin:${PATH:-}
command -v go >/dev/null
go version

# Standalone install.sh matching the lab checkout's install_core.
python3 "$SRC/scripts/generate_install_wrapper.py" --output "$OUTDIR/install.sh"
chmod 0755 "$OUTDIR/install.sh"

# Reuse the lab's installed candidate binary (topology-capable).
cp -f /usr/local/bin/boxweave "$OUTDIR/boxweave"
chmod 0755 "$OUTDIR/boxweave"
SHA=$(sha256sum "$OUTDIR/boxweave" | awk '{print $1}')
/usr/local/bin/boxweave build-info | tee "$OUTDIR/candidate-build-info.json"

# Activate test binary from the lab checkout (opt-in P2.3 activate).
(
  cd "$SRC"
  export CGO_ENABLED=1
  go test -c -o "$OUTDIR/install.test" -trimpath -buildvcs=false \
    ./internal/install
)
chmod 0755 "$OUTDIR/install.test"
test -x "$OUTDIR/install.test"
echo "P6_1_BUILD_PASS sha=$SHA out=$OUTDIR"

# Delete polluted nesting host if present (Ubuntu Incus probe residue).
export PYTHONPATH="${SCRIPT_DIR}${PYTHONPATH:+:$PYTHONPATH}"
tokdir=$(mktemp -d /tmp/pr304-p61-boot-token.XXXXXX)
chmod 700 "$tokdir"
tokfile="$tokdir/token"
cleanup() { rm -rf "$tokdir"; }
trap cleanup EXIT
runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 60m \
  | awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
chmod 600 "$tokfile"
python3 - <<'PY' "$tokfile"
import pathlib, re, sys
from mcp_testkit import LoopbackMCP
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)
targets = {"pr304-p61-host", "pr304-p61b-host"}
with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    cursor = ""
    found = []
    for _ in range(20):
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = m.call("box_list", args).structured
        for box in page.get("boxes") or []:
            if isinstance(box, dict) and box.get("name") in targets:
                found.append(box)
        for item in page.get("items") or []:
            box = item.get("box") if isinstance(item, dict) else None
            if isinstance(box, dict) and box.get("name") in targets:
                found.append(box)
        cursor = page.get("next_cursor") or ""
        if not cursor:
            break
    seen = set()
    for box in found:
        box_id = box.get("box_id")
        name = box.get("name")
        if not box_id or box_id in seen:
            continue
        seen.add(box_id)
        print("P61_DELETE=" + name + ":" + str(box_id), flush=True)
        stop = m.call(
            "box_stop",
            {
                "box_id": box_id,
                "idempotency_key": "pr304-p61-boot-stop-" + name[-8:],
                "work_ref": "pr304/p61-bootstrap",
                "agent_ref": "pr304-p6",
            },
        ).structured
        m.poll_operation(stop["operation_id"], seconds=180)
        delete = m.call(
            "box_delete",
            {
                "box_id": box_id,
                "idempotency_key": "pr304-p61-boot-del-" + name[-8:],
                "work_ref": "pr304/p61-bootstrap",
                "agent_ref": "pr304-p6",
            },
        ).structured
        waited = m.poll_operation(delete["operation_id"], seconds=300)
        assert waited["state"] == "SUCCEEDED", waited
        print("P61_DELETED=" + name, flush=True)
print("P6_1_HOST_CLEANUP_PASS", flush=True)
PY

# Create a clean nesting host with fresh idempotency keys.
export BOXWEAVE_PR304_P61_HOST=pr304-p61b-host
export BOXWEAVE_PR304_P61_KEY_PREFIX=pr304-p61b-
export BOXWEAVE_PR304_P61_OUT=$WORKDIR/p61-host.json
bash "$SCRIPT_DIR/pr304_p6_nested_host_create.sh" --exact-product-lab

# Full L0/L1 acceptance.
bash "$SCRIPT_DIR/pr304_p6_nested_l01_accept.sh" --exact-product-lab \
  "$OUTDIR/install.sh" "$OUTDIR/boxweave" "$SHA" "$OUTDIR/install.test"
echo P6_1_NESTED_LAB_BOOTSTRAP_PASS
