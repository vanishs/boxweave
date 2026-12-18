#!/bin/sh
# R3 live lab: owned bridge kernel port membership (foreign / detach / Ready refuse).
# Usage: pr304_r3_bridge_port_lab.sh --exact-product-lab
#
# Ka 7830983904:
#  - ready_refuse PASS only for FAILED + brif/Ready attribution (not UNKNOWN/MCPToolError)
#  - owned ports from volatile.<dev>.host_name; baseline must match before attach
#  - Start-with-foreign records actual behavior; kernel-independent evidence if no Ready
#  - cleanup token dir + self-created Boxes/veths on exit
#
# Same-name bridge replacement remains OPEN (destructive). No global scans.
set -eu
[ "$#" -eq 1 ] || exit 2
[ "$1" = --exact-product-lab ] || exit 2
[ "$(id -u)" -eq 0 ]

JOURNAL=/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1
POLICY=$JOURNAL/installed-policy-v1.json
[ -f "$POLICY" ]
BRIDGE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bridge"])' "$POLICY")
PROJECT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["project"])' "$POLICY")
test -n "$BRIDGE"
test -n "$PROJECT"
BRIF=/sys/class/net/$BRIDGE/brif
test -d "$BRIF"
systemctl is-active --quiet boxweave.service boxweave-scoped-lifecycle.service

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
test -f "$SCRIPT_DIR/mcp_testkit.py"
test -f "$SCRIPT_DIR/pr304_r3_bridge_port_lab_lib.py"

OUT=/root/pr304-r3
mkdir -p "$OUT"
EVIDENCE=$OUT/r3-bridge-port-lab.json
# Host veth names must fit ^veth[a-zA-Z0-9_-]{1,11}$
FOREIGN=vethR3f$$
PEER=vethR3p$$

tokdir=$(mktemp -d /tmp/pr304-r3-brif-token.XXXXXX)
chmod 700 "$tokdir"
tokfile=$tokdir/token

cleanup() {
	ip link del "$FOREIGN" 2>/dev/null || true
	ip link del "$PEER" 2>/dev/null || true
	rm -rf "$tokdir" 2>/dev/null || true
}
trap cleanup EXIT

umask 077
: >"$tokfile"
chmod 600 "$tokfile"
runuser -u boxweave -- boxweave token-create -project "$PROJECT" -ttl 30m \
	| awk -F= '/^token=/{print substr($0,7)}' >"$tokfile"
test -s "$tokfile"
chmod 600 "$tokfile"

export PYTHONPATH=$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}
python3 - <<'PY' "$BRIDGE" "$BRIF" "$FOREIGN" "$PEER" "$EVIDENCE" "$PROJECT" "$tokfile"
import json
import os
import re
import subprocess
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP, MCPToolError
from pr304_r3_bridge_port_lab_lib import (
    assert_brif_diff_exactly_foreign,
    assert_brif_matches_owned,
    classify_ready_refuse_create,
    classify_start_with_foreign,
    kernel_guard_tables_present,
    owned_active_host_ports_from_instances,
    summarize_owned_nft_rule_readback,
)

bridge, brif, foreign, peer, evidence_path, project, tokfile = sys.argv[1:8]
token = open(tokfile, encoding="ascii").read().strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

KEY_PREFIX = "pr304-r3-brif-"
WORK = "pr304/r3-brif"
AGENT = "pr304-r3"


def sh(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True)


def brif_names():
    return sorted(os.listdir(brif))


def incus_instances_json():
    try:
        raw = subprocess.check_output(
            ["incus", "list", "--project", project, "--format", "json"],
            text=True,
        )
    except subprocess.CalledProcessError as e:
        raise AssertionError(f"incus list failed: {e}") from e
    data = json.loads(raw)
    if not isinstance(data, list):
        raise AssertionError("incus list JSON is not a list")
    return data


def box_id_from(result: dict) -> str | None:
    box_id = result.get("box_id") or result.get("box_uuid")
    if box_id:
        return str(box_id)
    for res in result.get("resources") or []:
        if res.get("type") == "box" and res.get("id"):
            return str(res["id"])
    return None


def admit_wait(m: LoopbackMCP, tool: str, **args) -> dict:
    key = KEY_PREFIX + tool.replace("_", "-") + "-" + uuid.uuid4().hex[:8]
    admitted = m.call(
        tool,
        dict(args, idempotency_key=key, work_ref=WORK, agent_ref=AGENT),
    ).structured
    oid = admitted["operation_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", oid), admitted
    final = m.poll_operation(oid, seconds=300)
    final = dict(final)
    final["_operation_id"] = oid
    return final


def stop_delete(m: LoopbackMCP, box_id: str) -> None:
    stop = admit_wait(m, "box_stop", box_id=box_id)
    if stop.get("state") not in ("SUCCEEDED", "FAILED"):
        # Best-effort; record later
        pass
    admit_wait(m, "box_delete", box_id=box_id)


def nft_tables_text() -> str:
    try:
        return subprocess.check_output(["nft", "list", "tables"], text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def nft_rule_readback() -> dict:
    """Owned inet + bridge Peer Guard rule readback; never isolation PASS alone."""
    try:
        raw = subprocess.check_output(["nft", "-j", "list", "ruleset"], text=True)
        data = json.loads(raw)
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError) as e:
        return {"error": str(e), "isolation_pass": False, "empty_or_missing_owned_rules": True}
    return summarize_owned_nft_rule_readback(data)


rows = {
    "bridge": bridge,
    "project": project,
    "ka_comment": "7830983904",
    "baseline_brif": [],
    "rows": [],
    "created_box_ids": [],
    "same_name_bridge_replace": "OPEN",
    "product_faults": [],
}

created: list[str] = []

try:
    with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
        assert m.host_status().get("ready") is True

        # --- Ensure at least one Running owned Box for volatile host_name baseline.
        seed = admit_wait(
            m,
            "box_create",
            name="pr304-r3-brif-seed-" + uuid.uuid4().hex[:6],
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=True,
            start=True,
        )
        if seed.get("state") != "SUCCEEDED":
            raise AssertionError(f"seed create failed: {seed}")
        seed_id = box_id_from(seed)
        if not seed_id:
            raise AssertionError(f"seed create missing box_id: {seed}")
        created.append(seed_id)
        rows["created_box_ids"].append(seed_id)
        admit_wait(m, "box_wait_ready", box_id=seed_id)

        # --- Owned ports from Incus (volatile.<dev>.host_name) + baseline brif.
        instances = incus_instances_json()
        owned_info = owned_active_host_ports_from_instances(
            instances, bridge=bridge, project=project
        )
        baseline = brif_names()
        rows["baseline_brif"] = baseline
        rows["owned_host_ports"] = owned_info["owned_host_ports"]
        rows["owned_detail"] = owned_info["owned_detail"]
        try:
            assert_brif_matches_owned(
                baseline, owned_info["owned_host_ports"], window="baseline"
            )
            baseline_ok = True
            baseline_err = None
        except AssertionError as e:
            baseline_ok = False
            baseline_err = str(e)
        rows["rows"].append(
            {
                "name": "owned_baseline_matches_brif",
                "pass": baseline_ok,
                "detail": {
                    "owned": owned_info["owned_host_ports"],
                    "brif": baseline,
                    "error": baseline_err,
                },
            }
        )
        if not baseline_ok:
            raise AssertionError(baseline_err)

        # --- Attach foreign veth.
        sh("ip", "link", "add", foreign, "type", "veth", "peer", "name", peer)
        sh("ip", "link", "set", foreign, "master", bridge)
        sh("ip", "link", "set", foreign, "up")
        time.sleep(0.2)
        after_foreign = brif_names()
        try:
            assert foreign in after_foreign
            extra = assert_brif_diff_exactly_foreign(
                after_foreign,
                owned_info["owned_host_ports"],
                foreign=foreign,
                window="attach",
            )
            attach_ok = True
            attach_err = None
        except AssertionError as e:
            attach_ok = False
            attach_err = str(e)
            extra = []
        rows["rows"].append(
            {
                "name": "foreign_port_attached",
                "pass": attach_ok and foreign in after_foreign,
                "brif": after_foreign,
                "error": attach_err,
            }
        )
        rows["rows"].append(
            {
                "name": "foreign_vs_owned_incus",
                "pass": attach_ok,
                "foreign_extra": extra,
                "owned_host_ports_from_incus": owned_info["owned_host_ports"],
                "source": "volatile.<device>.host_name",
                "error": attach_err,
            }
        )
        if not attach_ok:
            raise AssertionError(attach_err or "foreign attach row failed")

        # --- Ready-hitting create must FAILED with brif attribution (same candidate).
        create_detail: dict = {}
        refuse_class: dict = {}
        try:
            refused = admit_wait(
                m,
                "box_create",
                name="pr304-r3-brif-rf-" + uuid.uuid4().hex[:6],
                cpu=1,
                memory_mib=512,
                disk_gib=4,
                internet=True,
                start=True,
            )
            create_detail = {
                "operation_id": refused.get("_operation_id"),
                "state": refused.get("state"),
                "error_class": refused.get("error_class"),
                "diagnostic": refused.get("diagnostic"),
                "next_action": refused.get("next_action"),
            }
            # If unexpectedly succeeded, cleanup and fail the refuse row.
            if refused.get("state") == "SUCCEEDED":
                bid = box_id_from(refused)
                if bid:
                    created.append(bid)
                    rows["created_box_ids"].append(bid)
            refuse_class = classify_ready_refuse_create(
                state=refused.get("state"),
                operation=refused,
            )
        except MCPToolError as e:
            create_detail = {
                "mcp_tool_error": str(e),
                "diagnostic": getattr(e, "diagnostic", {}) or {},
            }
            refuse_class = classify_ready_refuse_create(
                mcp_tool_error=str(e),
                mcp_diagnostic=getattr(e, "diagnostic", {}) or {},
            )
        if refuse_class.get("product_fault"):
            rows["product_faults"].append(
                {
                    "row": "ready_refuse_with_foreign",
                    "detail": create_detail,
                    "note": (
                        "repeatable UNKNOWN under foreign brif is a product fault; "
                        "do not discard/reinstall for a green refuse row"
                    ),
                }
            )
        rows["rows"].append(
            {
                "name": "ready_refuse_with_foreign",
                "pass": bool(refuse_class.get("pass")),
                "classification": refuse_class,
                "detail": create_detail,
            }
        )

        # --- Start-with-foreign on the stopped seed Box (Ka §3).
        stop_seed = admit_wait(m, "box_stop", box_id=seed_id)
        start_detail: dict = {
            "stop_state": stop_seed.get("state"),
            "stop_operation_id": stop_seed.get("_operation_id"),
        }
        start_class: dict = {}
        try:
            started = admit_wait(m, "box_start", box_id=seed_id)
            start_detail.update(
                {
                    "operation_id": started.get("_operation_id"),
                    "state": started.get("state"),
                    "error_class": started.get("error_class"),
                    "diagnostic": started.get("diagnostic"),
                }
            )
            tables_txt = nft_tables_text()
            tables_present = kernel_guard_tables_present(tables_txt)
            rules = nft_rule_readback()
            start_detail["nft_tables_text"] = tables_txt.strip().splitlines()
            start_detail["nft_tables_present"] = tables_present
            start_detail["nft_rule_readback"] = rules
            # Traffic isolation under foreign brif is a separate measured row;
            # table/rule presence alone keeps Start isolation OPEN (Ka 7831443629).
            start_detail["traffic_isolation"] = {
                "pass": False,
                "verdict": "OPEN",
                "note": (
                    "requires Peer deny + Host refuse + allow positive under "
                    "foreign brif; not inferred from Start SUCCEEDED or nft names"
                ),
            }
            start_class = classify_start_with_foreign(
                state=started.get("state"),
                operation=started,
                nft_tables_present=tables_present,
                nft_rule_readback=rules,
                traffic_isolation=start_detail["traffic_isolation"],
            )
            # If Start succeeded under foreign, stop again for cleanup safety.
            if started.get("state") == "SUCCEEDED":
                admit_wait(m, "box_stop", box_id=seed_id)
        except MCPToolError as e:
            start_detail["mcp_tool_error"] = str(e)
            start_class = {
                "pass": False,
                "verdict": "FAIL",
                "reason": "MCPToolError on Start is not Ready-refuse PASS",
            }
        start_verdict = start_class.get("verdict")
        # OPEN is not a lab FAIL (Ka 7831443629); only explicit False fails.
        if start_verdict == "OPEN":
            start_pass = None
        else:
            start_pass = bool(start_class.get("pass"))
        rows["rows"].append(
            {
                "name": "start_with_foreign_port",
                "pass": start_pass,
                "verdict": start_verdict,
                "classification": start_class,
                "detail": start_detail,
            }
        )

        # --- Detach foreign; brif must restore to owned baseline.
        sh("ip", "link", "set", foreign, "nomaster")
        sh("ip", "link", "del", foreign)
        time.sleep(0.2)
        # Refresh owned set (seed stopped → may drop its host port from expected).
        instances_after = incus_instances_json()
        try:
            owned_after = owned_active_host_ports_from_instances(
                instances_after, bridge=bridge, project=project
            )
            restored = brif_names()
            assert_brif_matches_owned(
                restored, owned_after["owned_host_ports"], window="detach"
            )
            # Also require foreign gone.
            detach_ok = foreign not in restored
            detach_err = None if detach_ok else f"foreign {foreign} still in brif"
            if not detach_ok:
                raise AssertionError(detach_err)
        except AssertionError as e:
            # If no running boxes after stop, empty owned is expected — brif must
            # equal that empty set and foreign must be gone.
            restored = brif_names()
            if foreign in restored:
                detach_ok = False
                detach_err = str(e)
            elif not restored:
                # All boxes stopped; empty brif is correct.
                detach_ok = True
                detach_err = None
                owned_after = {"owned_host_ports": []}
            else:
                detach_ok = False
                detach_err = str(e)
                owned_after = {"owned_host_ports": []}
        rows["rows"].append(
            {
                "name": "normal_detach_restores",
                "pass": detach_ok,
                "brif": restored,
                "owned_after": owned_after.get("owned_host_ports"),
                "error": detach_err,
            }
        )

        # --- Control create after detach (same candidate shape) must SUCCEEDED.
        # Catch MCPToolError so UNKNOWN_BLOCKER (secondary to foreign UNKNOWN)
        # still records the control row and writes evidence.
        try:
            control = admit_wait(
                m,
                "box_create",
                name="pr304-r3-brifok-" + uuid.uuid4().hex[:6],
                cpu=1,
                memory_mib=512,
                disk_gib=4,
                internet=True,
                start=True,
            )
            control_ok = control.get("state") == "SUCCEEDED"
            control_detail = {
                "operation_id": control.get("_operation_id"),
                "state": control.get("state"),
                "error_class": control.get("error_class"),
            }
            cid = box_id_from(control)
            if cid:
                created.append(cid)
                rows["created_box_ids"].append(cid)
        except MCPToolError as e:
            control_ok = False
            control_detail = {
                "mcp_tool_error": str(e),
                "diagnostic": getattr(e, "diagnostic", {}) or {},
            }
        rows["rows"].append(
            {
                "name": "create_after_detach_control",
                "pass": control_ok,
                "detail": control_detail,
            }
        )

except BaseException as e:  # noqa: BLE001 — still emit evidence/markers
    rows.setdefault("fatal", {"type": type(e).__name__, "error": str(e)})
finally:
    # Cleanup self-created Boxes (best-effort) then veth/token via shell trap.
    try:
        with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as m:
            for bid in list(created):
                try:
                    stop_delete(m, bid)
                except Exception as e:  # noqa: BLE001
                    rows.setdefault("cleanup_residuals", []).append(
                        {"box_id": bid, "error": str(e)}
                    )
    except Exception as e:  # noqa: BLE001
        rows.setdefault("cleanup_residuals", []).append({"mcp": str(e)})
    open(evidence_path, "w", encoding="utf-8").write(
        json.dumps(rows, indent=2, sort_keys=True, default=str) + "\n"
    )
    print("KA_R3_BRIDGE_PORT_JSON=" + evidence_path, flush=True)

# pass=False fails; pass=None (OPEN) does not; pass=True ok.
fails = [r for r in rows["rows"] if r.get("pass") is False]
opens = [r for r in rows["rows"] if r.get("pass") is None or r.get("verdict") == "OPEN"]
if rows.get("product_faults"):
    print(
        "KA_R3_BRIDGE_PORT_PRODUCT_FAULT count=" + str(len(rows["product_faults"])),
        flush=True,
    )
if opens:
    print("KA_R3_BRIDGE_PORT_OPEN count=" + str(len(opens)), flush=True)
    for o in opens:
        print(
            "KA_R3_BRIDGE_PORT_OPEN_ROW=" + json.dumps(o, sort_keys=True, default=str),
            flush=True,
        )
if fails or rows.get("fatal"):
    print("KA_R3_BRIDGE_PORT_LAB_FAIL count=" + str(len(fails)), flush=True)
    for f in fails:
        print(
            "KA_R3_BRIDGE_PORT_FAIL_ROW=" + json.dumps(f, sort_keys=True, default=str),
            flush=True,
        )
    raise SystemExit(1)
if opens:
    print("KA_R3_BRIDGE_PORT_LAB_PARTIAL_OPEN", flush=True)
    raise SystemExit(0)
print("KA_R3_BRIDGE_PORT_LAB_PASS", flush=True)
PY
