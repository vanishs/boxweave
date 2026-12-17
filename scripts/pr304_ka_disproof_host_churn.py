#!/usr/bin/env python3
"""Ka disproof: unrelated Host/Incus topology churn during Create/Start/Peer.

Requires root, activated topology-lan-v1, private token, mcp_testkit on
PYTHONPATH, and install.test for Ready probes.

Usage: pr304_ka_disproof_host_churn.py <token-file> <install.test> [A|C2|SCOPED]
Writes JSON evidence under /root/pr304-ka-delivery/.
Leaves disposable Boxes/networks for inspection unless KA_DISPROOF_CLEANUP=1.

Modes:
  A — historical full Host inventory Ready (lab C2 env off)
  C2 — lab-only BOXWEAVE_PR304_LAN_C2=1 (experimental #325)
  SCOPED — product R2-P2 path: no C2 env; expects sealed inventory Ready

Scenario (KA_DISPROOF_SCENARIO, default combined):
  foreign  — foreign bridge + running NIC from clean baseline
  addr     — Host address-only churn from clean baseline
  route    — Host route-only churn from clean baseline
  combined — foreign then addr then route stacked (legacy shape)
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import subprocess
import sys
import time
import uuid

from mcp_testkit import LoopbackMCP, MCPToolError

assert os.geteuid() == 0
assert len(sys.argv) in (3, 4)
token_path = pathlib.Path(sys.argv[1])
binary = pathlib.Path(sys.argv[2])
mode = (sys.argv[3] if len(sys.argv) == 4 else "A").upper()
assert mode in ("A", "C2", "SCOPED")
scenario = os.environ.get("KA_DISPROOF_SCENARIO", "combined").strip().lower()
assert scenario in ("foreign", "addr", "route", "combined")
assert token_path.is_file() and token_path.stat().st_mode & 0o077 == 0
assert binary.is_file() and os.access(binary, os.X_OK)
token = token_path.read_text(encoding="ascii").strip()
assert re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,4096}", token)

uid = pwd.getpwnam("boxweave").pw_uid
project = "user-" + str(uid)
bridge = "incusbr-" + str(uid)
policy_path = pathlib.Path(
    "/var/lib/boxweave/maintenance/boxweave-native-lan-route-guard-v1/installed-policy-v1.json"
)
assert policy_path.is_file()
installed = json.loads(policy_path.read_text(encoding="utf-8"))
assert installed.get("identity") == "topology-lan-v1"
assert installed.get("project") == project and installed.get("bridge") == bridge

OUT = pathlib.Path("/root/pr304-ka-delivery")
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = "pr304-ka-dp-"
FOREIGN_NET = "pr304-ka-fx"
FOREIGN_BOX = "pr304-ka-fxbox"
DUMMY = "pr304kadummy"
KEY = "pr304-ka-disproof-"
evidence: dict = {
    "mode": mode,
    "scenario": scenario,
    "policy": installed.get("identity"),
    "inventory_digest_prefix": str(installed.get("inventory_digest", ""))[:16],
    "phases": [],
    "ops": {},
    "boxes": {},
}


def run(*argv: str, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, timeout=timeout)


def must_run(*argv: str, timeout: int = 90) -> str:
    r = run(*argv, timeout=timeout)
    assert r.returncode == 0, (argv, r.stdout, r.stderr)
    return r.stdout


def phase(name: str, **fields):
    row = {"name": name, "ts": time.time(), **fields}
    evidence["phases"].append(row)
    print("KA_DISPROOF_PHASE=" + json.dumps(row, sort_keys=True), flush=True)


def ready_probe() -> dict:
    env = os.environ.copy()
    env["BOXWEAVE_PR304_LAN_READY_PROBE"] = "1"
    # Product SCOPED and historical A both leave lab C2 unset; only C2 sets it.
    if mode == "C2":
        env["BOXWEAVE_PR304_LAN_C2"] = "1"
    else:
        env.pop("BOXWEAVE_PR304_LAN_C2", None)
    r = subprocess.run(
        [str(binary), "-test.run", "^TestPR304KaLifecycleReadyProbe$", "-test.v", "-test.count=1"],
        text=True,
        capture_output=True,
        timeout=180,
        env=env,
    )
    text = (r.stdout or "") + "\n" + (r.stderr or "")
    fail_m = re.search(r"KA_READY_PROBE_FAIL=(.+)", text)
    pass_m = re.search(r"KA_READY_PROBE_PASS identity=(\S+)", text)
    out = {
        "exit": r.returncode,
        "pass": bool(pass_m) and r.returncode == 0,
        "identity": pass_m.group(1) if pass_m else None,
        "error": fail_m.group(1).strip() if fail_m else None,
        "mode_line": None,
    }
    mm = re.search(r"KA_READY_PROBE_MODE=(\S+)", text)
    if mm:
        out["mode_line"] = mm.group(1)
    # R2-P2: product sealed Ready must report SCOPED, not full A.
    if mode == "SCOPED" and out["pass"] and out.get("mode_line") != "SCOPED":
        out["pass"] = False
        out["error"] = "expected KA_READY_PROBE_MODE=SCOPED got %r" % (out.get("mode_line"),)
    return out


def guest_ping(name: str, dest: str) -> bool:
    r = run(
        "incus",
        "exec",
        name,
        "--project",
        project,
        "--",
        "ping",
        "-c",
        "1",
        "-W",
        "2",
        dest,
        timeout=20,
    )
    return r.returncode == 0


def guest_ipv4(name: str, attempts: int = 30, delay_s: float = 1.0) -> str:
    # box_wait_ready can return before Incus CSV address column is populated.
    last = ""
    for _ in range(attempts):
        out = must_run("incus", "list", name, "--project", project, "-c", "4", "-f", "csv")
        last = out
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        time.sleep(delay_s)
    raise AssertionError("guest ipv4 missing for %s after %ss: %r" % (name, attempts * delay_s, last))


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project
    ops = evidence["ops"]
    boxes = evidence["boxes"]

    def admit(tool: str, suffix: str, **args):
        key = KEY + mode.lower() + "-" + suffix + "-" + uuid.uuid4().hex[:8]
        try:
            result = m.call(
                tool,
                dict(
                    args,
                    idempotency_key=key,
                    work_ref="pr304/ka-disproof",
                    agent_ref="pr304-ka",
                ),
            ).structured
        except MCPToolError as exc:
            ops[suffix] = {
                "tool": tool,
                "admit_error": str(exc),
                "diagnostic": getattr(exc, "diagnostic", None),
            }
            print(
                "KA_DISPROOF_ADMIT_FAIL="
                + json.dumps(ops[suffix], sort_keys=True, default=str),
                flush=True,
            )
            raise
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid, "admit": {"duplicate": result.get("duplicate")}}
        print("KA_DISPROOF_ORIGINAL=" + suffix + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 300) -> dict:
        try:
            result = m.poll_operation(oid, seconds=seconds)
            return result
        except Exception as exc:  # noqa: BLE001 — record refusal site
            return {"state": "FAILED", "error": str(exc), "operation_id": oid}

    def create_box(label: str, name: str) -> str:
        oid = admit(
            "box_create",
            "create-" + label,
            name=name,
            cpu=1,
            memory_mib=512,
            disk_gib=4,
            internet=True,
            start=True,
        )
        result = wait(oid, 300)
        st = result.get("state")
        box_id = result.get("box_id") or result.get("box_uuid")
        if not box_id:
            for res in result.get("resources", []) or []:
                if res.get("type") == "box" and res.get("role") in ("created", "affected"):
                    box_id = res.get("id")
                    break
        ops["create-" + label]["wait_state"] = st
        ops["create-" + label]["box_id"] = box_id
        ops["create-" + label]["wait_error"] = result.get("error")
        if st != "SUCCEEDED" or not box_id:
            return ""
        wait(admit("box_wait_ready", "ready-" + label, box_id=box_id), 180)
        boxes[label] = str(box_id)
        return str(box_id)

    def peer(label: str, src: str, dst: str, allow: bool) -> dict:
        oid = admit(
            "box_peer_set",
            label,
            source_box_id=src,
            target_box_id=dst,
            allow=allow,
        )
        result = wait(oid, 240)
        row = {
            "state": result.get("state"),
            "error": result.get("error"),
            "error_class": result.get("error_class"),
            "operation_id": oid,
            "safe_reason": result.get("safe_reason") or result.get("reason"),
            "diagnostic": result.get("diagnostic"),
        }
        ops[label]["result"] = row
        return row

    def require_peer(row: dict, *, expect: str, label: str) -> None:
        """Fail the harness on unmet peer assertions (including injected failures)."""
        if row.get("state") != expect:
            raise AssertionError(
                f"peer {label}: want state={expect} got={row.get('state')} row={row}"
            )

    def peer_transition(label: str, src: str, dst: str, *, allow: bool) -> dict:
        row = peer(label, src, dst, allow)
        require_peer(row, expect="SUCCEEDED", label=label)
        return row

    def peer_duplicate_grant(label: str, src: str, dst: str) -> dict:
        """Already-CONFIRMED allow=true must FAIL pre-dispatch (not a transition)."""
        row = peer(label, src, dst, True)
        require_peer(row, expect="FAILED", label=label)
        blob = " ".join(
            [
                str(row.get("error_class") or ""),
                str(row.get("safe_reason") or ""),
                json.dumps(row.get("diagnostic") or {}, sort_keys=True, default=str),
            ]
        )
        if row.get("error_class") and "SCOPED_PEER_V2_PRE_DISPATCH_REFUSED" not in blob:
            raise AssertionError(
                f"duplicate grant {label}: expected SCOPED_PEER_V2_PRE_DISPATCH_REFUSED, got {row}"
            )
        if "SCOPED_PEER_V2_PRE_DISPATCH_REFUSED" not in blob:
            phase(
                label + "_reason_unverified",
                note="FAILED without error_class in poll receipt; nested ledger class known from R2-P1 inspect",
                row=row,
            )
        return row

    probe0 = ready_probe()
    phase("baseline_ready", probe=probe0)
    assert probe0["pass"], probe0
    hs = m.host_status()
    phase(
        "baseline_host_status",
        default_image_local_ready=hs.get("native", {}).get("default_image_local_ready"),
        mcp_ready=hs.get("mcp_ready"),
        address_level=(hs.get("address_capacity") or {}).get("level"),
    )

    name_a = PREFIX + "a"
    name_b = PREFIX + "b"
    name_c = PREFIX + "c"

    def product_stop_delete(box_id: str, label: str) -> None:
        """Stop then delete one owned Box via MCP (DELETE_REQUIRES_STOPPED)."""
        try:
            stop_r = wait(admit("box_stop", label + "-stop", box_id=str(box_id)), 180)
            phase(label + "_stop", box_id=box_id, state=stop_r.get("state"))
        except Exception as exc:  # noqa: BLE001 — already stopped is fine
            phase(label + "_stop_error", box_id=box_id, error=str(exc))
        del_r = wait(admit("box_delete", label + "-del", box_id=str(box_id)), 180)
        phase(label + "_delete", box_id=box_id, state=del_r.get("state"))
        if del_r.get("state") != "SUCCEEDED":
            raise AssertionError(label + " delete failed: " + json.dumps(del_r, default=str))

    def product_delete_named(*names: str) -> None:
        """Delete owned Boxes via MCP only. Never use raw incus delete -f on
        project instances: that orphans ledger OWNED rows and peer ACLs under
        activated topology-lan-v1 and blocks later Create/inventory."""
        for name in names:
            try:
                listed = m.call("box_list", {"name": name, "limit": 5}).structured
            except MCPToolError as exc:
                phase("preflight_list_error", box_name=name, error=str(exc))
                continue
            for b in listed.get("boxes") or []:
                bid = b.get("box_id") or b.get("id")
                if not bid:
                    continue
                try:
                    product_stop_delete(str(bid), "preflight-" + name)
                except Exception as exc:  # noqa: BLE001 — keep going; Create will fail loudly
                    phase("preflight_delete_error", box_name=name, box_id=bid, error=str(exc))

    product_delete_named(name_a, name_b, name_c, "pr304-ka-dbg1")
    # Foreign Host/Incus fixtures are outside the owned project.
    run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
    run("incus", "network", "delete", FOREIGN_NET, "--project", "default", timeout=60)
    run("ip", "link", "del", DUMMY, timeout=30)

    # Warm default image if needed (nested labs often start with local_ready=false).
    for attempt in range(1, 4):
        try:
            if create_box("a", name_a):
                break
        except MCPToolError:
            phase("baseline_create_a_retry", attempt=attempt)
            time.sleep(5)
    else:
        raise AssertionError("baseline create a failed after retries: " + json.dumps(ops.get("create-a"), default=str))
    assert create_box("b", name_b)
    ip_b = guest_ipv4(name_b)
    grant0 = peer_transition("grant-ab0", boxes["a"], boxes["b"], allow=True)
    phase("baseline_peer_grant", peer=grant0, traffic=guest_ping(name_a, ip_b))
    assert guest_ping(name_a, ip_b)

    # Separate duplicate-grant class from genuine revoke→grant transitions.
    dup0 = peer_duplicate_grant("grant-ab-dup0", boxes["a"], boxes["b"])
    phase("baseline_duplicate_grant", peer=dup0, traffic=guest_ping(name_a, ip_b))
    assert guest_ping(name_a, ip_b), "duplicate grant must not drop live traffic"

    # Injected failure proof: unmet required assertion must exit nonzero.
    # Clean owned Boxes via MCP before re-raising — this path never reaches
    # the later try/finally, and raw incus delete would orphan ledger state.
    if os.environ.get("KA_DISPROOF_INJECT_FAIL") == "1":
        inject_err: BaseException | None = None
        try:
            require_peer(
                {"state": "FAILED", "operation_id": "inject", "error": "forced"},
                expect="SUCCEEDED",
                label="inject-fail",
            )
        except AssertionError as exc:
            inject_err = exc
        # Revoke → stop → delete (DEPENDENCY_REVIEW_REQUIRED / DELETE_REQUIRES_STOPPED).
        if boxes.get("a") and boxes.get("b"):
            try:
                peer_transition("inject-cleanup-revoke", boxes["a"], boxes["b"], allow=False)
            except Exception as exc:  # noqa: BLE001 — best-effort before delete
                phase("inject_cleanup_revoke_error", error=str(exc))
        for label, bid in list(boxes.items()):
            try:
                product_stop_delete(str(bid), "inject-cleanup-" + label)
            except Exception as exc:  # noqa: BLE001 — still fail the inject proof
                phase("inject_cleanup_error", label=label, box_id=bid, error=str(exc))
        if inject_err is not None:
            raise inject_err
        raise AssertionError("inject-fail did not raise as required")

    def clear_foreign() -> None:
        run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
        run("incus", "network", "delete", FOREIGN_NET, "--project", "default", timeout=60)

    def clear_dummy() -> None:
        run("ip", "route", "del", "203.0.113.0/24", "dev", DUMMY, timeout=30)
        run("ip", "addr", "del", "198.51.100.8/32", "dev", DUMMY, timeout=30)
        run("ip", "link", "del", DUMMY, timeout=30)

    def ensure_clean_host_churn() -> None:
        """Verified clean baseline before an independent churn case."""
        clear_foreign()
        clear_dummy()
        time.sleep(1)
        probe = ready_probe()
        phase("clean_baseline_ready", scenario=scenario, probe=probe)
        assert probe["pass"], probe

    def lifecycle_under_churn(tag: str) -> None:
        """Full Create / revoke→grant / Stop→Start / Delete under active churn."""
        create_c = create_box("c", name_c)
        phase(
            tag + "_create",
            box_id=create_c or None,
            create_state=ops.get("create-c", {}).get("wait_state"),
            create_error=ops.get("create-c", {}).get("wait_error"),
        )
        assert create_c and ops.get("create-c", {}).get("wait_state") == "SUCCEEDED", ops.get("create-c")
        rev1 = peer_transition(tag + "-revoke", boxes["a"], boxes["b"], allow=False)
        phase(tag + "_peer_revoke", peer=rev1, traffic=guest_ping(name_a, ip_b))
        assert not guest_ping(name_a, ip_b), "revoke must deny guest traffic"
        grant2 = peer_transition(tag + "-regrant", boxes["a"], boxes["b"], allow=True)
        phase(tag + "_peer_regrant", peer=grant2, traffic=guest_ping(name_a, ip_b))
        assert guest_ping(name_a, ip_b), "regrant must restore guest traffic"
        peer_transition(tag + "-revoke-before-stop", boxes["a"], boxes["b"], allow=False)
        stop_r = wait(admit("box_stop", tag + "-stop-b", box_id=boxes["b"]), 180)
        require_peer(stop_r, expect="SUCCEEDED", label=tag + "-stop-b")
        start_r = wait(admit("box_start", tag + "-start-b", box_id=boxes["b"]), 180)
        require_peer(start_r, expect="SUCCEEDED", label=tag + "-start-b")
        grant_after = peer_transition(tag + "-grant-after-start", boxes["a"], boxes["b"], allow=True)
        phase(
            tag + "_stop_start",
            stop=stop_r.get("state"),
            start=start_r.get("state"),
            grant_after=grant_after,
            traffic_after=guest_ping(name_a, ip_b),
        )
        assert guest_ping(name_a, ip_b), "traffic must work after stop/start regrant"
        # Delete create-c under churn (stop first).
        product_stop_delete(boxes["c"], tag + "-c")
        del boxes["c"]
        # Recreate peer path for subsequent cases if needed.
        if not guest_ping(name_a, ip_b):
            peer_transition(tag + "-restore-grant", boxes["a"], boxes["b"], allow=True)
            assert guest_ping(name_a, ip_b)

    def add_foreign_running_nic() -> None:
        must_run(
            "incus",
            "network",
            "create",
            FOREIGN_NET,
            "--project",
            "default",
            "ipv4.address=198.19.77.1/24",
            "ipv4.nat=false",
            "ipv6.address=none",
        )
        run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
        launch = run(
            "incus",
            "launch",
            "images:ubuntu/24.04",
            FOREIGN_BOX,
            "--project",
            "default",
            "-c",
            "limits.cpu=1",
            "-c",
            "limits.memory=256MiB",
            "--network",
            FOREIGN_NET,
            timeout=180,
        )
        phase(
            "foreign_bridge_nic",
            launch_exit=launch.returncode,
            launch_err=(launch.stderr or "")[-400:],
        )
        assert launch.returncode == 0, "foreign guest launch required (running NIC)"
        time.sleep(3)
        probe = ready_probe()
        phase("foreign_bridge_add_ready", probe=probe)

    def add_host_addr_only() -> None:
        must_run("ip", "link", "add", DUMMY, "type", "dummy")
        must_run("ip", "link", "set", DUMMY, "up")
        must_run("ip", "addr", "add", "198.51.100.8/32", "dev", DUMMY)
        probe = ready_probe()
        phase("host_addr_add_ready", probe=probe)

    def add_host_route_only() -> None:
        # Route-only from clean baseline: dummy device + route, no test address.
        must_run("ip", "link", "add", DUMMY, "type", "dummy")
        must_run("ip", "link", "set", DUMMY, "up")
        must_run("ip", "route", "add", "203.0.113.0/24", "dev", DUMMY)
        probe = ready_probe()
        phase("host_route_add_ready", probe=probe)

    traffic = subprocess.Popen(
        [
            "bash",
            "-lc",
            f"while true; do incus exec {name_a} --project {project} -- "
            f"ping -c 1 -W 2 {ip_b} >/dev/null 2>&1 || true; sleep 2; done",
        ]
    )

    try:
        phase("scenario_start", scenario=scenario)
        if scenario == "foreign":
            ensure_clean_host_churn()
            add_foreign_running_nic()
            lifecycle_under_churn("foreign")
            clear_foreign()
            probe = ready_probe()
            phase("foreign_bridge_remove_ready", probe=probe)
            assert probe["pass"], probe
        elif scenario == "addr":
            ensure_clean_host_churn()
            add_host_addr_only()
            lifecycle_under_churn("addr")
            clear_dummy()
            probe = ready_probe()
            phase("host_addr_cleared_ready", probe=probe)
            assert probe["pass"], probe
        elif scenario == "route":
            ensure_clean_host_churn()
            add_host_route_only()
            lifecycle_under_churn("route")
            clear_dummy()
            probe = ready_probe()
            phase("host_route_cleared_ready", probe=probe)
            assert probe["pass"], probe
        else:  # combined — stacked foreign then addr then route (legacy matrix shape)
            ensure_clean_host_churn()
            add_foreign_running_nic()
            lifecycle_under_churn("foreign")
            clear_foreign()
            probe = ready_probe()
            phase("foreign_bridge_remove_ready", probe=probe)
            add_host_addr_only()
            peer_transition("combined-addr-revoke", boxes["a"], boxes["b"], allow=False)
            grant3 = peer_transition("combined-addr-grant", boxes["a"], boxes["b"], allow=True)
            phase("host_addr_add_peer", peer=grant3, traffic=guest_ping(name_a, ip_b))
            assert guest_ping(name_a, ip_b)
            must_run("ip", "route", "add", "203.0.113.0/24", "dev", DUMMY)
            probe4 = ready_probe()
            phase("host_route_add_ready", probe=probe4)
            peer_transition("combined-route-revoke", boxes["a"], boxes["b"], allow=False)
            grant4 = peer_transition("combined-route-grant", boxes["a"], boxes["b"], allow=True)
            phase("host_route_add_peer", peer=grant4, traffic=guest_ping(name_a, ip_b))
            assert guest_ping(name_a, ip_b)
            clear_dummy()
            probe5 = ready_probe()
            phase("host_churn_cleared_ready", probe=probe5)
        phase("scenario_pass", scenario=scenario)

    except Exception as exc:  # noqa: BLE001 — keep partial evidence; exit after write
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
    finally:
        traffic.terminate()
        try:
            traffic.wait(timeout=5)
        except Exception:
            traffic.kill()
        if os.environ.get("KA_DISPROOF_CLEANUP") == "1":
            # Product stop+delete only — raw incus delete -f orphans scoped ledger/ACLs.
            if boxes.get("a") and boxes.get("b"):
                try:
                    peer_transition("cleanup-revoke", boxes["a"], boxes["b"], allow=False)
                except Exception as exc:  # noqa: BLE001 — best-effort
                    phase("cleanup_revoke_error", error=str(exc))
            for label, bid in list(boxes.items()):
                try:
                    product_stop_delete(str(bid), "cleanup-" + label)
                except Exception as exc:  # noqa: BLE001 — record; do not raw-delete
                    phase("cleanup_delete_error", label=label, box_id=bid, error=str(exc))
            product_delete_named(name_a, name_b, name_c)
            clear_foreign()
            clear_dummy()

path = OUT / f"disproof-host-churn-{mode.lower()}-{scenario}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_DISPROOF_JSON=" + str(path), flush=True)

ready_during = None
for p in evidence["phases"]:
    if p["name"] in (
        "foreign_bridge_add_ready",
        "host_addr_add_ready",
        "host_route_add_ready",
    ):
        ready_during = p.get("probe")
        break
print(
    "KA_DISPROOF_SUMMARY="
    + json.dumps(
        {
            "mode": mode,
            "scenario": scenario,
            "ready_during_pass": bool((ready_during or {}).get("pass")),
            "ready_during_error": (ready_during or {}).get("error"),
            "create_c_state": ops.get("create-c", {}).get("wait_state"),
            "phases": len(evidence["phases"]),
            "fatal_error": evidence.get("fatal_error"),
        },
        sort_keys=True,
    ),
    flush=True,
)
print("KA_DISPROOF_HOST_CHURN_DONE mode=" + mode + " scenario=" + scenario, flush=True)
if evidence.get("fatal_error"):
    sys.exit(1)
# Required assertions already raise into fatal_error; keep explicit nonzero exit.
sys.exit(0)
