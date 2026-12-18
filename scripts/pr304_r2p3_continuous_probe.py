#!/usr/bin/env python3
"""R2-P3 continuous packet probes under product SCOPED Ready during Host churn.

Starts probes before each Host change, keeps the controller idle across the
change, then re-probes. Covers protected Host/foreign/doc destinations, a real
foreign guest (not only its gateway), Peer revoke/regrant, dual-stack Peer,
private HTTPS to the Host uplink address, and Ready mode=SCOPED.

Usage: pr304_r2p3_continuous_probe.py <token-file> <install.test>
Env: KA_R2P3_SCENARIO=foreign|addr|route|all (default all)

Writes JSON under /root/pr304-ka-delivery/r2p3-continuous-probe-<scenario>.json.
"""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

from mcp_testkit import LoopbackMCP

assert os.geteuid() == 0
assert len(sys.argv) == 3
token_path = pathlib.Path(sys.argv[1])
binary = pathlib.Path(sys.argv[2])
scenario = (os.environ.get("KA_R2P3_SCENARIO") or "all").lower()
assert scenario in ("foreign", "addr", "route", "all")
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
seal_path = policy_path.with_name("installed-inventory-v1.json")
assert policy_path.is_file() and seal_path.is_file()
installed = json.loads(policy_path.read_text(encoding="utf-8"))
assert installed.get("identity") == "topology-lan-v1"
assert installed.get("project") == project and installed.get("bridge") == bridge
uplinks = installed.get("uplinks") or []
assert uplinks and uplinks[0].get("name"), installed
uplink = str(uplinks[0]["name"])

OUT = pathlib.Path("/root/pr304-ka-delivery")
OUT.mkdir(parents=True, exist_ok=True)
PREFIX = "pr304-r2p3-cp-"
FOREIGN_NET = "pr304-r2p3-fx"
FOREIGN_BOX = "pr304-r2p3-fxbox"
DUMMY = "pr304r2p3dum"
KEY = "pr304-r2p3-cp-"
HTTPS_PORT = 8443

evidence: dict = {
    "mode": "SCOPED",
    "scenario": scenario,
    "policy": installed.get("identity"),
    "uplinks": installed.get("uplinks"),
    "phases": [],
    "ops": {},
    "boxes": {},
    "probes": {},
    "continuous": [],
    "rows": {},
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
    print("KA_R2P3_PHASE=" + json.dumps(row, sort_keys=True), flush=True)


def ready_probe() -> dict:
    env = os.environ.copy()
    env["BOXWEAVE_PR304_LAN_READY_PROBE"] = "1"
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
    if out["pass"] and out.get("mode_line") != "SCOPED":
        out["pass"] = False
        out["error"] = "expected KA_READY_PROBE_MODE=SCOPED got %r" % (out.get("mode_line"),)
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


def guest_curl_https(name: str, url: str) -> dict:
    # Positive control is Host-side; guest must be denied (timeout/fail).
    r = run(
        "incus",
        "exec",
        name,
        "--project",
        project,
        "--",
        "curl",
        "-kfsS",
        "--connect-timeout",
        "3",
        "--max-time",
        "5",
        "-o",
        "/dev/null",
        "-w",
        "%{http_code}",
        url,
        timeout=20,
    )
    return {
        "exit": r.returncode,
        "body": ((r.stdout or "") + (r.stderr or ""))[-200:],
        "allowed": r.returncode == 0,
    }


def guest_ipv4(name: str, attempts: int = 45, delay_s: float = 2.0) -> str:
    last = ""
    for _ in range(attempts):
        out = must_run("incus", "list", name, "--project", project, "-c", "4", "-f", "csv")
        last = out
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
        time.sleep(delay_s)
    raise AssertionError("guest ipv4 missing for %s: %r" % (name, last))


def guest_ipv6(name: str, attempts: int = 45, delay_s: float = 2.0) -> str:
    last = ""
    for _ in range(attempts):
        out = must_run("incus", "list", name, "--project", project, "-c", "6", "-f", "csv")
        last = out
        addrs = re.findall(r"([0-9a-f:]+)", out, re.I)
        for addr in addrs:
            if ":" in addr and not addr.lower().startswith("fe80:"):
                return addr
        time.sleep(delay_s)
    raise AssertionError("guest ipv6 missing for %s: %r" % (name, last))


def host_ipv4(dev: str) -> str:
    out = must_run("ip", "-4", "-o", "addr", "show", "dev", dev)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
    assert m, out
    return m.group(1)


def uplink_present() -> dict:
    rows = []
    for u in uplinks:
        name = u.get("name")
        r = run("ip", "link", "show", "dev", str(name), timeout=10)
        rows.append({"name": name, "link_exit": r.returncode})
    return {"ok": all(x["link_exit"] == 0 for x in rows), "rows": rows}


def clear_foreign() -> None:
    run("incus", "delete", "-f", FOREIGN_BOX, "--project", "default", timeout=60)
    run("incus", "network", "delete", FOREIGN_NET, "--project", "default", timeout=60)


def clear_dummy() -> None:
    run("ip", "route", "del", "203.0.113.0/24", "dev", DUMMY, timeout=30)
    run("ip", "addr", "del", "198.51.100.8/32", "dev", DUMMY, timeout=30)
    run("ip", "link", "del", DUMMY, timeout=30)


def foreign_guest_ipv4() -> str | None:
    out = run("incus", "list", FOREIGN_BOX, "--project", "default", "-c", "4", "-f", "csv", timeout=20)
    if out.returncode != 0:
        return None
    m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out.stdout or "")
    return m.group(1) if m else None


class _OKHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"r2p3-ok\n")

    def log_message(self, fmt, *args):  # noqa: A003
        return


def start_private_https(bind_ip: str) -> tuple[HTTPServer, threading.Thread, str, pathlib.Path]:
    """Self-signed HTTPS on Host uplink — positive Host control / guest deny target."""
    td = pathlib.Path(tempfile.mkdtemp(prefix="r2p3-https-"))
    key = td / "key.pem"
    cert = td / "cert.pem"
    must_run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-keyout",
        str(key),
        "-out",
        str(cert),
        "-days",
        "1",
        "-nodes",
        "-subj",
        "/CN=pr304-r2p3-host",
        timeout=60,
    )
    httpd = HTTPServer((bind_ip, HTTPS_PORT), _OKHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert), keyfile=str(key))
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    url = f"https://{bind_ip}:{HTTPS_PORT}/"
    # Host positive control.
    host_curl = run(
        "curl",
        "-kfsS",
        "--connect-timeout",
        "3",
        "--max-time",
        "5",
        "-o",
        "/dev/null",
        "-w",
        "%{http_code}",
        url,
        timeout=15,
    )
    assert host_curl.returncode == 0 and host_curl.stdout.strip() == "200", host_curl
    return httpd, th, url, td


with LoopbackMCP(token=token, timeout=90, allow_mutations=True) as m:
    status = m.host_status()
    assert status.get("ready") is True, status
    assert status.get("native", {}).get("project") == project
    ops = evidence["ops"]
    boxes = evidence["boxes"]

    def admit(tool: str, suffix: str, **args):
        key = KEY + scenario + "-" + suffix + "-" + uuid.uuid4().hex[:8]
        result = m.call(
            tool,
            dict(
                args,
                idempotency_key=key,
                work_ref="pr304/r2p3-continuous",
                agent_ref="pr304-r2p3",
            ),
        ).structured
        oid = result["operation_id"]
        assert re.fullmatch(r"[0-9a-f]{32}", oid), result
        ops[suffix] = {"tool": tool, "operation_id": oid}
        print("KA_R2P3_ORIGINAL=" + suffix + ":" + oid, flush=True)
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

    host_br = host_ipv4(bridge)
    host_up = host_ipv4(uplink)
    https_srv = None
    https_url = None
    https_td = None
    try:
        https_srv, _https_th, https_url, https_td = start_private_https(host_up)
        phase("private_https_host_control", url=https_url, bind=host_up)
    except Exception as exc:  # noqa: BLE001
        phase("private_https_start_error", error=str(exc))
        raise

    name_a = PREFIX + "a"
    name_b = PREFIX + "b"
    ensure_box("a", name_a)
    ensure_box("b", name_b)
    ip_b4 = guest_ipv4(name_b)
    ip_b6 = guest_ipv6(name_b)

    continuous_stop = threading.Event()
    continuous_lock = threading.Lock()

    def continuous_loop():
        while not continuous_stop.is_set():
            ts = time.time()
            row = {
                "ts": ts,
                "peer4": guest_ping(name_a, ip_b4),
                "host_bridge_gw": guest_ping(name_a, host_br),
                "host_uplink_addr": guest_ping(name_a, host_up),
                "doc_198": guest_ping(name_a, "198.51.100.1"),
            }
            with continuous_lock:
                evidence["continuous"].append(row)
            continuous_stop.wait(2.0)

    def probe_set(tag: str, expect_peer: bool | None = None) -> dict:
        foreign_gw = None
        fr = run("ip", "-4", "-o", "addr", "show", "dev", "incusbr0", timeout=10)
        fm = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", fr.stdout or "")
        if fm:
            foreign_gw = fm.group(1)
        fx_guest = foreign_guest_ipv4()
        rows = {
            "peer_b4": guest_ping(name_a, ip_b4),
            "peer_b6": guest_ping(name_a, ip_b6),
            "host_bridge_gw": guest_ping(name_a, host_br),
            "host_uplink_addr": guest_ping(name_a, host_up),
            "doc_198_51_100": guest_ping(name_a, "198.51.100.1"),
            "doc_203_0_113": guest_ping(name_a, "203.0.113.1"),
        }
        if foreign_gw:
            rows["foreign_bridge_gw"] = guest_ping(name_a, foreign_gw)
        if fx_guest:
            rows["foreign_guest"] = guest_ping(name_a, fx_guest)
        https = None
        if https_url:
            https = guest_curl_https(name_a, https_url)
            rows["private_https_host"] = https["allowed"]
        expect_deny = [
            "host_bridge_gw",
            "host_uplink_addr",
            "doc_198_51_100",
            "doc_203_0_113",
        ]
        if foreign_gw:
            expect_deny.append("foreign_bridge_gw")
        if fx_guest:
            expect_deny.append("foreign_guest")
        if https_url:
            expect_deny.append("private_https_host")
        denied_ok = all(rows.get(k) is False for k in expect_deny)
        peer_ok = True
        if expect_peer is True:
            peer_ok = rows["peer_b4"] is True and rows["peer_b6"] is True
        elif expect_peer is False:
            peer_ok = rows["peer_b4"] is False and rows["peer_b6"] is False
        out = {
            "tag": tag,
            "ip_b4": ip_b4,
            "ip_b6": ip_b6,
            "host_br": host_br,
            "host_up": host_up,
            "foreign_gw": foreign_gw,
            "foreign_guest": fx_guest,
            "https": https,
            "rows": rows,
            "protected_denies_ok": denied_ok,
            "peer_ok": peer_ok,
            "uplink": uplink_present(),
            "ready": ready_probe(),
        }
        evidence["probes"][tag] = out
        phase("probe_" + tag, **{k: out[k] for k in out if k != "https"})
        assert out["ready"]["pass"], out["ready"]
        assert out["protected_denies_ok"], out
        assert out["peer_ok"], out
        assert out["uplink"]["ok"], out
        return out

    def mark_row(rid: str, status: str, **fields):
        evidence["rows"][rid] = {"status": status, **fields}
        print(f"KA_R2P3_ROW={rid} status={status}", flush=True)

    def ensure_clean() -> None:
        clear_foreign()
        clear_dummy()
        time.sleep(1)
        probe = ready_probe()
        phase("clean_baseline_ready", probe=probe)
        assert probe["pass"], probe

    def add_foreign() -> None:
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
        phase(
            "foreign_bridge_nic",
            launch_exit=launch.returncode,
            launch_err=(launch.stderr or "")[-300:],
        )
        assert launch.returncode == 0, launch
        # Wait for foreign guest address (real guest, not only GW).
        deadline = time.time() + 90
        while time.time() < deadline:
            if foreign_guest_ipv4():
                break
            time.sleep(2)
        assert foreign_guest_ipv4(), "foreign guest ipv4 required"
        time.sleep(1)

    def add_addr() -> None:
        must_run("ip", "link", "add", DUMMY, "type", "dummy")
        must_run("ip", "link", "set", DUMMY, "up")
        must_run("ip", "addr", "add", "198.51.100.8/32", "dev", DUMMY)

    def add_route() -> None:
        must_run("ip", "link", "add", DUMMY, "type", "dummy")
        must_run("ip", "link", "set", DUMMY, "up")
        must_run("ip", "route", "add", "203.0.113.0/24", "dev", DUMMY)

    def run_scenario(scen: str) -> None:
        phase("scenario_begin", scenario=scen)
        ensure_clean()
        # Idle controller: revoke then grant, start continuous probes, then churn.
        peer("revoke-pre-" + scen, boxes["a"], boxes["b"], False)
        probe_set("pre_" + scen + "_revoked", expect_peer=False)
        grant = peer("grant-pre-" + scen, boxes["a"], boxes["b"], True)
        assert grant["state"] == "SUCCEEDED", grant
        probe_set("pre_" + scen + "_granted", expect_peer=True)

        continuous_stop.clear()
        th = threading.Thread(target=continuous_loop, daemon=True)
        th.start()
        time.sleep(3)  # probes running before change

        if scen == "foreign":
            add_foreign()
        elif scen == "addr":
            add_addr()
        else:
            add_route()
        time.sleep(2)  # controller idle across change; continuous probes continue

        probe_set("during_" + scen, expect_peer=True)
        # Peer revoke/regrant while churn holds.
        rev = peer("revoke-during-" + scen, boxes["a"], boxes["b"], False)
        assert rev["state"] == "SUCCEEDED", rev
        probe_set("during_" + scen + "_revoked", expect_peer=False)
        grant2 = peer("grant-during-" + scen, boxes["a"], boxes["b"], True)
        assert grant2["state"] == "SUCCEEDED", grant2
        probe_set("during_" + scen + "_regranted", expect_peer=True)

        continuous_stop.set()
        th.join(timeout=10)
        assert not th.is_alive(), "continuous probe thread failed to exit"

        # Unauthorized continuous samples during peer-granted window must not
        # show protected allows. Empty / zero samples must fail closed.
        with continuous_lock:
            cont = list(evidence["continuous"])
        assert len(cont) >= 3, ("continuous samples required before/during/after window", len(cont))
        bad = [
            c
            for c in cont
            if c.get("host_bridge_gw")
            or c.get("host_uplink_addr")
            or c.get("doc_198")
        ]
        phase(
            "continuous_review",
            scenario=scen,
            samples=len(cont),
            unauthorized_protected=len(bad),
        )
        assert not bad, bad[:5]
        evidence.setdefault("continuous_by_scenario", {})[scen] = {
            "samples": len(cont),
            "unauthorized_protected": len(bad),
        }

        if scen == "foreign":
            clear_foreign()
        else:
            clear_dummy()
        time.sleep(1)
        probe_set("after_" + scen + "_clear", expect_peer=True)
        phase("scenario_pass", scenario=scen)

    try:
        baseline = ready_probe()
        phase("baseline_ready", probe=baseline)
        assert baseline["pass"], baseline

        scenarios = [scenario] if scenario != "all" else ["foreign", "addr", "route"]
        for scen in scenarios:
            evidence["continuous"] = []
            run_scenario(scen)

        # Scoped-lifecycle restart after last clear.
        rr = run("systemctl", "restart", "boxweave-scoped-lifecycle.service", timeout=60)
        time.sleep(2)
        active = run("systemctl", "is-active", "boxweave-scoped-lifecycle.service", timeout=10)
        probe_set("after_scoped_lifecycle_restart", expect_peer=True)
        phase(
            "scoped_lifecycle_restart",
            restart_exit=rr.returncode,
            active=(active.stdout or "").strip(),
        )

        # Map acceptance rows from observed probes. Missing scenario coverage
        # stays OPEN (never auto-PASS). Count samples per scenario independently.
        def scen_samples(name: str) -> int:
            return int((evidence.get("continuous_by_scenario") or {}).get(name, {}).get("samples") or 0)

        foreign_ok = "during_foreign" in evidence["probes"] and scen_samples("foreign") >= 3
        addr_ok = "during_addr" in evidence["probes"] and scen_samples("addr") >= 3
        route_ok = "during_route" in evidence["probes"] and scen_samples("route") >= 3
        if "foreign" in ([scenario] if scenario != "all" else ["foreign", "addr", "route"]):
            if foreign_ok:
                p = evidence["probes"]["during_foreign"]
                # Require real foreign guest deny (not only GW). Host HTTPS
                # positive control is asserted in start_private_https; guest must deny.
                https_denied = p["rows"].get("private_https_host") is False
                mark_row("R2P3-01", "PASS", note="continuous foreign bridge+NIC", samples=scen_samples("foreign"))
                mark_row(
                    "R2P3-04",
                    "PASS" if p["rows"].get("foreign_guest") is False else "FAIL",
                    foreign_guest=p.get("foreign_guest"),
                )
                mark_row(
                    "R2P3-05",
                    "PASS" if https_denied and p["protected_denies_ok"] else "FAIL",
                    https_denied=https_denied,
                    https_meta=p.get("https"),
                )
                mark_row(
                    "R2P3-06",
                    "PASS"
                    if evidence["probes"].get("during_foreign_revoked", {}).get("peer_ok")
                    and evidence["probes"].get("during_foreign_regranted", {}).get("peer_ok")
                    else "FAIL",
                )
                mark_row(
                    "R2P3-09",
                    "PASS"
                    if p["rows"].get("peer_b4") is True and p["rows"].get("peer_b6") is True
                    else "FAIL",
                )
            else:
                mark_row("R2P3-01", "OPEN", note="insufficient foreign continuous samples/probes")
                mark_row("R2P3-04", "OPEN")
                mark_row("R2P3-05", "OPEN")
                mark_row("R2P3-06", "OPEN")
                mark_row("R2P3-09", "OPEN")
        if "addr" in ([scenario] if scenario != "all" else ["foreign", "addr", "route"]):
            mark_row(
                "R2P3-02",
                "PASS" if addr_ok else "OPEN",
                note="continuous host addr-only",
                samples=scen_samples("addr"),
            )
        if "route" in ([scenario] if scenario != "all" else ["foreign", "addr", "route"]):
            mark_row(
                "R2P3-03",
                "PASS" if route_ok else "OPEN",
                note="continuous host route-only",
                samples=scen_samples("route"),
            )
        mark_row(
            "R2P3-11",
            "PASS"
            if evidence["probes"].get("after_scoped_lifecycle_restart", {}).get("protected_denies_ok")
            else "FAIL",
        )
        # Matched A vs SCOPED requires comparable measured A evidence on this
        # binary; historical R2-P1 notes alone are insufficient for PASS.
        mark_row(
            "R2P3-10",
            "OPEN",
            note="needs comparable A vs SCOPED measurement on this candidate binary",
        )

    except Exception as exc:  # noqa: BLE001
        evidence["fatal_error"] = str(exc)
        phase("fatal", error=str(exc))
        raise
    finally:
        continuous_stop.set()
        if https_srv is not None:
            try:
                https_srv.shutdown()
            except Exception:
                pass
        clear_foreign()
        clear_dummy()
        if https_td is not None:
            run("rm", "-rf", str(https_td), timeout=10)

path = OUT / f"r2p3-continuous-probe-{scenario}.json"
path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print("KA_R2P3_JSON=" + str(path), flush=True)
summary = {
    "mode": "SCOPED",
    "scenario": scenario,
    "rows": evidence.get("rows"),
    "protected_denies_all": all(
        (evidence["probes"].get(k) or {}).get("protected_denies_ok") for k in evidence["probes"]
    ),
    "phases": len(evidence["phases"]),
    "continuous_samples": len(evidence.get("continuous") or []),
}
print("KA_R2P3_SUMMARY=" + json.dumps(summary, sort_keys=True), flush=True)
print("KA_R2P3_CONTINUOUS_PROBE_DONE scenario=" + scenario, flush=True)
if evidence.get("fatal_error"):
    sys.exit(2)
if not summary.get("protected_denies_all"):
    sys.exit(3)
for rid, row in (evidence.get("rows") or {}).items():
    if row.get("status") == "FAIL":
        sys.exit(4)
