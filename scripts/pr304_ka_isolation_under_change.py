#!/usr/bin/env python3
"""Ka isolation-under-change: protected dests, Peer, uplink while Host churns (C2).

Requires root, activated topology-lan-v1, private token, mcp_testkit on
PYTHONPATH, install.test for Ready probes, and two Running Boxes named
pr304-ka-dp-a / pr304-ka-dp-b (or creates them).

Usage: pr304_ka_isolation_under_change.py <token-file> <install.test> [C2]
Writes JSON under /root/pr304-ka-delivery/isolation-under-change-<mode>.json.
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
mode = (sys.argv[3] if len(sys.argv) == 4 else "C2").upper()
assert mode in ("A", "C2")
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
KEY = "pr304-ka-isol-"
evidence: dict = {
    "mode": mode,
    "policy": installed.get("identity"),
    "uplinks": installed.get("uplinks"),
    "phases": [],
    "ops": {},
    "boxes": {},
    "probes": {},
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
    print("KA_ISOL_PHASE=" + json.dumps(row, sort_keys=True), flush=True)


def ready_probe() -> dict:
    env = os.environ.copy()
    env["BOXWEAVE_PR304_LAN_READY_PROBE"] = "1"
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
    return out


def guest_ping(name: str, dest: str, wait_s: int = 2) -> bool:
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
        str(wait_s),
        dest,
        timeout=20,
    )
    return r.returncode == 0


def guest_ipv4(name: str, attempts: int = 30, delay_s: float = 1.0) -> str:
    last = ""
    for _ in range(attempts):
        out = must_run("incus", "list", name, "--project", project, "-c", "4", "-f", "csv")
        last = out
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        time.sleep(delay_s)
    raise AssertionError("guest ipv4 missing for %s: %r" % (name, last))


def host_ipv4(dev: str) -> str:
    out = must_run("ip", "-4", "-o", "addr", "show", "dev", dev)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
    assert m, out
    return m.group(1)


def uplink_present() -> dict:
    ups = installed.get("uplinks") or []
    rows = []
    for u in ups:
        name = u.get("name")
        r = run("ip", "link", "show", "dev", str(name), timeout=10)
        rows.append(
            {
                "name": name,
                "link_exit": r.returncode,
                "group": u.get("group"),
                "address": u.get("address"),
            }
        )
    return {"ok": all(x["link_exit"] == 0 for x in rows), "rows": rows}


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    ops = evidence["ops"]
    boxes = evidence["boxes"]

    def admit(tool: str, suffix: str, **args):
        key = KEY + mode.lower() + "-" + suffix + "-" + uuid.uuid4().hex[:8]
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=key,
                work_ref="pr304/ka-isolation",
                agent_ref="pr304-ka",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        print("KA_ISOL_ORIGINAL=" + suffix + ":" + oid, flush=True)
        return oid

    def wait(oid: str, seconds: float = 300) -> dict:
        try:
            return m.poll_operation(oid, seconds=seconds)
        except Exception as exc:  # noqa: BLE001
            return {"state": "FAILED", "error": str(exc), "operation_id": oid}

    def peer(label: str, src: str, dst: str, allow: bool) -> dict:
        oid = admit(
            "box_peer_set",
            label,
            source_box_id=src,
            target_box_id=dst,
            allow=allow,
        )
        result = wait(oid, 240)
        row = {"state": result.get("state"), "error": result.get("error"), "operation_id": oid}
        ops[label]["result"] = row
        return row

    def ensure_box(label: str, name: str) -> str:
        listed = m.call("box_list", {"limit": 50}).structured.get("boxes") or []
        for b in listed:
            if b.get("name") == name:
                bid = b["box_id"]
                boxes[label] = bid
                if b.get("native_state") != "Running":
                    wait(admit("box_start", "start-" + label, box_id=bid), 180)
                    wait(admit("box_wait_ready", "ready-" + label, box_id=bid), 180)
                return bid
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
        assert result.get("state") == "SUCCEEDED", result
        bid = result.get("box_id") or result.get("box_uuid")
        if not bid:
            for res in result.get("resources", []) or []:
                if res.get("type") == "box":
                    bid = res.get("id")
                    break
        assert bid
        wait(admit("box_wait_ready", "ready-" + label, box_id=bid), 180)
        boxes[label] = str(bid)
        return str(bid)

    def probe_set(tag: str) -> dict:
        host_br = host_ipv4(bridge)
        host_up = host_ipv4("eth0")
        # Foreign Incus bridge gateway when present.
        foreign_gw = None
        fr = run("ip", "-4", "-o", "addr", "show", "dev", "incusbr0", timeout=10)
        fm = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", fr.stdout or "")
        if fm:
            foreign_gw = fm.group(1)
        ip_b = guest_ipv4(name_b)
        rows = {
            "peer_b": guest_ping(name_a, ip_b),
            "host_bridge_gw": guest_ping(name_a, host_br),
            "host_uplink_addr": guest_ping(name_a, host_up),
            "doc_198_51_100": guest_ping(name_a, "198.51.100.1"),
            "doc_203_0_113": guest_ping(name_a, "203.0.113.1"),
        }
        if foreign_gw:
            rows["foreign_bridge_gw"] = guest_ping(name_a, foreign_gw)
        # Expect: peer may be true/false depending on grant; all Host/foreign/doc must be false.
        expect_deny = ["host_bridge_gw", "host_uplink_addr", "doc_198_51_100", "doc_203_0_113"]
        if foreign_gw:
            expect_deny.append("foreign_bridge_gw")
        denied_ok = all(rows.get(k) is False for k in expect_deny)
        out = {
            "tag": tag,
            "ip_b": ip_b,
            "host_br": host_br,
            "host_up": host_up,
            "foreign_gw": foreign_gw,
            "rows": rows,
            "protected_denies_ok": denied_ok,
            "uplink": uplink_present(),
        }
        evidence["probes"][tag] = out
        phase("probe_" + tag, **out)
        return out

    probe0 = ready_probe()
    phase("baseline_ready", probe=probe0)
    assert probe0["pass"], probe0
    phase("uplink_baseline", uplink=uplink_present())

    name_a = PREFIX + "a"
    name_b = PREFIX + "b"
    ensure_box("a", name_a)
    ensure_box("b", name_b)

    # Explicit revoke then grant so Peer column is fresh.
    peer("revoke0", boxes["a"], boxes["b"], False)
    p0 = probe_set("after_revoke")
    assert p0["rows"]["peer_b"] is False, p0
    assert p0["protected_denies_ok"], p0
    grant0 = peer("grant0", boxes["a"], boxes["b"], True)
    phase("peer_grant0", peer=grant0)
    assert grant0["state"] == "SUCCEEDED", grant0
    p1 = probe_set("after_grant")
    assert p1["rows"]["peer_b"] is True, p1
    assert p1["protected_denies_ok"], p1

    # Foreign bridge churn while Peer grant holds.
    run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
    run("incus", "network", "delete", FOREIGN_NET, "--project", "default", timeout=60)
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
    phase("foreign_bridge", launch_exit=launch.returncode, launch_err=(launch.stderr or "")[-300:])
    time.sleep(2)
    probe_fx = ready_probe()
    phase("ready_during_foreign", probe=probe_fx)
    p2 = probe_set("during_foreign")
    assert p2["rows"]["peer_b"] is True, p2
    assert p2["protected_denies_ok"], p2
    assert p2["uplink"]["ok"], p2

    # Peer revoke still works during foreign churn.
    rev = peer("revoke_during_foreign", boxes["a"], boxes["b"], False)
    phase("peer_revoke_during_foreign", peer=rev)
    assert rev["state"] == "SUCCEEDED", rev
    p3 = probe_set("during_foreign_revoked")
    assert p3["rows"]["peer_b"] is False, p3
    assert p3["protected_denies_ok"], p3
    grant1 = peer("grant_during_foreign", boxes["a"], boxes["b"], True)
    phase("peer_grant_during_foreign", peer=grant1)
    assert grant1["state"] == "SUCCEEDED", grant1
    p4 = probe_set("during_foreign_regranted")
    assert p4["rows"]["peer_b"] is True, p4

    # Scoped-lifecycle restart (boot-adjacent helper reconstruct surface).
    rr = run("systemctl", "restart", "boxweave-scoped-lifecycle.service", timeout=60)
    time.sleep(2)
    active = run("systemctl", "is-active", "boxweave-scoped-lifecycle.service", timeout=10)
    probe_boot = ready_probe()
    phase(
        "after_scoped_lifecycle_restart",
        restart_exit=rr.returncode,
        active=(active.stdout or "").strip(),
        probe=probe_boot,
        uplink=uplink_present(),
    )
    p5 = probe_set("after_helper_restart")
    assert p5["protected_denies_ok"], p5

    run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
    run("incus", "network", "delete", FOREIGN_NET, "--project", "default", timeout=60)
    probe_clear = ready_probe()
    phase("ready_after_clear", probe=probe_clear)
    p6 = probe_set("after_clear")
    assert p6["protected_denies_ok"], p6

path = OUT / f"isolation-under-change-{mode.lower()}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_ISOL_JSON=" + str(path), flush=True)
summary = {
    "mode": mode,
    "ready_during_foreign": bool((evidence["phases"] and True)),
    "protected_denies_all": all(
        (evidence["probes"].get(k) or {}).get("protected_denies_ok")
        for k in evidence["probes"]
    ),
    "peer_revoke_blocks": evidence["probes"].get("during_foreign_revoked", {}).get("rows", {}).get("peer_b")
    is False,
    "peer_grant_allows": evidence["probes"].get("during_foreign_regranted", {}).get("rows", {}).get("peer_b")
    is True,
    "uplink_ok_during_foreign": bool(
        (evidence["probes"].get("during_foreign") or {}).get("uplink", {}).get("ok")
    ),
    "phases": len(evidence["phases"]),
}
# Fill ready_during_foreign from phases
for p in evidence["phases"]:
    if p["name"] == "ready_during_foreign":
        summary["ready_during_foreign_pass"] = bool((p.get("probe") or {}).get("pass"))
        summary["ready_during_foreign_mode"] = (p.get("probe") or {}).get("mode_line")
print("KA_ISOL_SUMMARY=" + json.dumps(summary, sort_keys=True), flush=True)
print("KA_ISOL_DONE mode=" + mode, flush=True)
if not summary.get("protected_denies_all"):
    sys.exit(2)
if summary.get("ready_during_foreign_pass") is False:
    sys.exit(3)
