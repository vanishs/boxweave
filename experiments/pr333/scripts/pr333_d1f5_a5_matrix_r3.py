#!/usr/bin/env python3
"""PR #333 A5 r3 directional grant, live revoke and concurrent cases on d1f5cb76.

Original matrix L0 36755581ef6954ed1ae4e7a1b40c2898 failed at WAN-off guest exit 124.
r2 L0 8cbc35060c1242f5f1ced6dd57353c7c passed grant/revoke/internet/concurrent
restart+update, then deleted granted running C via dependent cascade original
be6d0188f4a0c5c3fb9b17a853338c52. This rerun revokes C first, requires running
delete to refuse DELETE_REQUIRES_STOPPED, then ordinary stop and delete.
Does not replay those originals.

Creates a dedicated disposable pair on the installed lab. Requires approved
direction only, live TCP and UDP revoke, internet toggle, concurrent
restart/update, running-delete refusal as DELETE_REQUIRES_STOPPED, then
stop-before-delete with native absence and revoked rows. Distinguishes
RESOURCE_BUSY from DELETE_REQUIRES_STOPPED. Does not touch the retained A2
isolation pair, replay conflicted keys, force-stop, or edit SQLite.
Pins the d1f5cb76 candidate. Does not print tokens.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a6.receipt"
NAME_A = "pr333-d1f5-a5r3-a"
NAME_B = "pr333-d1f5-a5r3-b"
NAME_C = "pr333-d1f5-a5r3-c"
RETAINED = {"pr333-d1f5-a2-a", "pr333-d1f5-a2-b"}
IMAGE = "boxweave-ubuntu-24.04"
PROJECT = "user-1001"
STAMP = "20261222d1f5a5m3"
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"
TCP_PORT = 18151
UDP_PORT = 18152
BANNER = b"A5D1F5"

TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18151)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        def hold(conn):
            try:
                conn.sendall(b"A5D1F5")
                while True:
                    data=conn.recv(16)
                    if not data: break
                    conn.sendall(data)
            except OSError:
                pass
            finally:
                conn.close()
        threading.Thread(target=hold, args=(c,), daemon=True).start()
serve()
"""
UDP_SERVER = r"""
import socket
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18152))
while True:
    data, addr = s.recvfrom(64)
    s.sendto(b"A5UDP:"+data, addr)
"""
START_TCP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(TCP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
START_UDP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(UDP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HOLD_BG = r"""
import socket,sys,time,os
pid=os.fork()
if pid>0:
    print("HOLD_PID", pid)
    sys.exit(0)
os.setsid()
open("/tmp/pr333-a5-hold.status","w").write("STARTING\n")
try:
    s=socket.create_connection((sys.argv[1],18151), timeout=3)
except OSError:
    open("/tmp/pr333-a5-hold.status","w").write("CONNECT_FAIL\n")
    sys.exit(7)
got=s.recv(16)
if got!=b"A5D1F5":
    open("/tmp/pr333-a5-hold.status","w").write("BANNER_FAIL\n")
    sys.exit(8)
open("/tmp/pr333-a5-hold.status","w").write("OPEN\n")
deadline=time.time()+float(sys.argv[2])
while time.time()<deadline:
    try:
        s.sendall(b"P")
        s.settimeout(1)
        echo=s.recv(16)
        if echo!=b"P":
            open("/tmp/pr333-a5-hold.status","w").write("ECHO_FAIL\n")
            sys.exit(9)
    except OSError:
        open("/tmp/pr333-a5-hold.status","w").write("DROPPED\n")
        sys.exit(7)
    time.sleep(0.2)
open("/tmp/pr333-a5-hold.status","w").write("STILL_OPEN\n")
"""
UDP_HOLD_BG = r"""
import socket,sys,time,os
pid=os.fork()
if pid>0:
    print("UDP_HOLD_PID", pid)
    sys.exit(0)
os.setsid()
open("/tmp/pr333-a5-udp-hold.status","w").write("STARTING\n")
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(1)
deadline=time.time()+float(sys.argv[2])
ok=False
while time.time()<deadline:
    try:
        s.sendto(b"PING", (sys.argv[1], 18152))
        data,_=s.recvfrom(64)
        if data==b"A5UDP:PING":
            ok=True
            open("/tmp/pr333-a5-udp-hold.status","w").write("OPEN\n")
        else:
            open("/tmp/pr333-a5-udp-hold.status","w").write("ECHO_FAIL\n")
            sys.exit(8)
    except OSError:
        if ok:
            open("/tmp/pr333-a5-udp-hold.status","w").write("DROPPED\n")
            sys.exit(7)
    time.sleep(0.2)
open("/tmp/pr333-a5-udp-hold.status","w").write("STILL_OPEN\n" if ok else "NEVER_OPEN\n")
"""
FRESH_TCP = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1],18151), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5D1F5" else 8)
"""
UDP_PROBE = r"""
import socket,sys
s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(2)
try:
    s.sendto(b"PING", (sys.argv[1], 18152))
    data,_=s.recvfrom(64)
    if data!=b"A5UDP:PING":
        sys.exit(8)
except OSError:
    sys.exit(7)
"""
WAN = r"""
import http.client,ssl,sys,socket
socket.setdefaulttimeout(6)
try:
    c=http.client.HTTPSConnection("example.com", timeout=6, context=ssl.create_default_context())
    c.request("GET","/")
    r=c.getresponse(); r.read()
    if r.status>=500: sys.exit(8)
except OSError:
    sys.exit(7)
"""


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A5_PIN", json.dumps({"sha256": sha, "commit": info.get("commit"), "version": info.get("version")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")


def incus(args: list[str], **kwargs):
    env = dict(os.environ)
    env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    return subprocess.check_output(["incus", "--project", PROJECT, *args], text=True, env=env, **kwargs)


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def admit_raw(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    try:
        reply = client.call(
            name, dict(args, idempotency_key=key, work_ref="pr333-a5", agent_ref="pr333-owner")
        ).structured
        rec = {"admitted": True, "operation_id": reply.get("operation_id"), "reply": reply}
        print(name, "ADMITTED", rec["operation_id"], flush=True)
        return rec
    except MCPToolError as exc:
        rec = {"admitted": False, "diagnostic": exc.diagnostic, "message": str(exc)[:240]}
        print(name, "REFUSED", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec


def finish(client: LoopbackMCP, operation_id: str, label: str) -> dict:
    done = client.poll_operation(operation_id, seconds=180)
    print(label, done["operation_id"], done["state"], json.dumps({
        "error_class": done.get("error_class"),
        "code": (done.get("diagnostic") or {}).get("code") if isinstance(done.get("diagnostic"), dict) else None,
    }, sort_keys=True), flush=True)
    return done


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or page.get("items") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    text = ""
    exit_code = -1
    for stream in ("stdout", "stderr"):
        chunk = client.operation_output(operation_id, stream=stream)
        if chunk.get("exit_code") is not None:
            exit_code = int(chunk["exit_code"])
        piece = chunk.get("text") or ""
        if not piece and chunk.get("content_base64"):
            piece = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        text += piece
    return exit_code, text


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, expected: int | None = 0, timeout_ms: int = 20000) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, text, flush=True)
    if expected is not None and code != expected:
        raise SystemExit(f"guest {key} exit {code} expected {expected}")
    return code, text, done["operation_id"]


def ipv4(name: str) -> str:
    out = incus(["list", name, "-c", "4", "--format", "csv"]).strip()
    return out.split()[0]


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    print("PEERS", box_id, json.dumps(((got.get("sections") or {}).get("peers") or {}), sort_keys=True, default=str), flush=True)
    return ((got.get("sections") or {}).get("peers") or {}).get("data") or []


def hold_status(path: str) -> str:
    env = dict(os.environ)
    env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    proc = subprocess.run(
        ["incus", "exec", NAME_A, "--project", PROJECT, "--", "cat", path],
        text=True,
        capture_output=True,
        env=env,
    )
    text = (proc.stdout or "").strip()
    print("HOLD_STATUS", path, text, "rc", proc.returncode, flush=True)
    return text


def ensure_box(client: LoopbackMCP, name: str, suffix: str) -> str:
    if name in RETAINED:
        raise SystemExit("refusing to reuse retained A2 isolation names")
    boxes = listed(client)
    if name not in boxes:
        created = op(
            client,
            "box_create",
            {
                "name": name,
                "image": IMAGE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": True,
                "start": True,
            },
            f"pr333-a5-create-{suffix}-{STAMP}",
        )
        boxes = listed(client)
        print("CREATED", name, created["operation_id"], boxes[name].get("box_id") or boxes[name].get("box_uuid"), flush=True)
    box_id = boxes[name].get("box_id") or boxes[name].get("box_uuid")
    if str(boxes[name].get("native_state") or "").lower() != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a5-start-{suffix}-{STAMP}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a5-ready-{suffix}-{STAMP}",
    )
    return box_id


def diagnostic_code(rec: dict) -> str:
    diag = rec.get("diagnostic") or {}
    if isinstance(diag, dict):
        return str(diag.get("code") or diag.get("error_class") or rec.get("error_class") or "")
    return str(rec.get("error_class") or "")


def cleanup(client: LoopbackMCP) -> None:
    boxes = listed(client)
    for name in (NAME_A, NAME_B, NAME_C):
        row = boxes.get(name)
        if not row:
            continue
        box_id = row.get("box_id") or row.get("box_uuid")
        for peer in peers(client, box_id):
            target = peer.get("target_box_id")
            state = str(peer.get("state") or "")
            if peer.get("desired") and target and state != "REVOKED":
                op(
                    client,
                    "box_peer_set",
                    {"source_box_id": box_id, "target_box_id": target, "allow": False},
                    f"pr333-a5-cleanup-revoke-{name[-1]}-{str(target)[:8]}-{STAMP}",
                )
            elif target:
                print("A5_GRANT_ALREADY_ABSENT", name, target, state, peer.get("desired"), flush=True)
    boxes = listed(client)
    for name in (NAME_C, NAME_A, NAME_B):
        row = boxes.get(name)
        if not row:
            continue
        box_id = row.get("box_id") or row.get("box_uuid")
        if str(row.get("native_state") or "").lower() == "running":
            op(client, "box_stop", {"box_id": box_id}, f"pr333-a5-cleanup-stop-{name[-1]}-{STAMP}")
        op(client, "box_delete", {"box_id": box_id}, f"pr333-a5-cleanup-del-{name[-1]}-{STAMP}")
    leftover = listed(client)
    for name in RETAINED:
        if name not in leftover:
            raise SystemExit(f"retained isolation Box {name} disappeared")
        print("RETAINED", name, leftover[name].get("native_state"), leftover[name].get("ipv4") or leftover[name].get("addresses"), flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a5_matrix_r3.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    passed = False
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        try:
            a = ensure_box(client, NAME_A, "a")
            b = ensure_box(client, NAME_B, "b")
            ip_a, ip_b = ipv4(NAME_A), ipv4(NAME_B)
            print("PAIR", a, ip_a, b, ip_b, flush=True)
            guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5-tcp-b-{STAMP}")
            guest(client, b, ["python3", "-c", START_UDP], f"pr333-a5-udp-b-{STAMP}")
            time.sleep(1)
            guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-pre-deny-tcp-{STAMP}", expected=7)
            guest(client, b, ["python3", "-c", FRESH_TCP, ip_a], f"pr333-a5-pre-deny-rev-{STAMP}", expected=7)
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a5-grant-{STAMP}")
            peers(client, a)
            peers(client, b)
            guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-allow-tcp-{STAMP}")
            guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-allow-udp-{STAMP}")
            guest(client, b, ["python3", "-c", FRESH_TCP, ip_a], f"pr333-a5-deny-rev-{STAMP}", expected=7)

            guest(client, a, ["python3", "-c", HOLD_BG, ip_b, "25"], f"pr333-a5-hold-{STAMP}")
            guest(client, a, ["python3", "-c", UDP_HOLD_BG, ip_b, "25"], f"pr333-a5-udp-hold-{STAMP}")
            time.sleep(2)
            if hold_status("/tmp/pr333-a5-hold.status") != "OPEN":
                raise SystemExit("held TCP was not open before revoke")
            if hold_status("/tmp/pr333-a5-udp-hold.status") != "OPEN":
                raise SystemExit("held UDP was not open before revoke")
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a5-revoke-{STAMP}")
            time.sleep(2)
            status = hold_status("/tmp/pr333-a5-hold.status")
            if status in ("OPEN", "STILL_OPEN"):
                raise SystemExit(f"held TCP survived confirmed revoke: {status!r}")
            udp_status = hold_status("/tmp/pr333-a5-udp-hold.status")
            if udp_status in ("OPEN", "STILL_OPEN"):
                raise SystemExit(f"held UDP survived confirmed revoke: {udp_status!r}")
            guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-tcp-fresh-deny-{STAMP}", expected=7)
            guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-udp-deny-{STAMP}", expected=7)
            print("REVOKED_ROWS_AFTER_LIVE", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)

            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a5-regrant-{STAMP}")
            op(client, "box_update", {"box_id": a, "internet": False}, f"pr333-a5-inet-off-{STAMP}")
            wan_off = guest(client, a, ["python3", "-c", WAN], f"pr333-a5-wan-off-{STAMP}", expected=None, timeout_ms=25000)
            print("WAN_OFF", wan_off[2], wan_off[0], wan_off[1], flush=True)
            if wan_off[0] == 0:
                raise SystemExit("guest WAN still succeeded with Internet off")
            guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-udp-grant-inet-off-{STAMP}")
            op(client, "box_update", {"box_id": a, "internet": True}, f"pr333-a5-inet-on-{STAMP}")
            guest(client, a, ["python3", "-c", WAN], f"pr333-a5-wan-on-{STAMP}", timeout_ms=25000)

            rst = admit_raw(client, "box_start", {"box_id": b, "mode": "restart"}, f"pr333-a5-restart-b-{STAMP}")
            if not rst.get("admitted"):
                raise SystemExit("restart was not admitted")
            upd = admit_raw(
                client,
                "box_update",
                {"box_id": a, "description": "pr333-a5-concurrent"},
                f"pr333-a5-update-a-{STAMP}",
            )
            if not upd.get("admitted"):
                code = diagnostic_code(upd)
                print("CONCURRENT_UPDATE_REFUSAL", code, flush=True)
                if "RESOURCE_BUSY" not in json.dumps(upd, default=str):
                    print("CONCURRENT_UPDATE_NOT_BUSY", flush=True)
            rst_done = finish(client, rst["operation_id"], "restart-b")
            if rst_done["state"] != "SUCCEEDED":
                raise SystemExit("restart original did not succeed")
            if upd.get("admitted"):
                upd_done = finish(client, upd["operation_id"], "update-a")
                if upd_done["state"] != "SUCCEEDED":
                    raise SystemExit("concurrent update original did not succeed")
            else:
                op(
                    client,
                    "box_update",
                    {"box_id": a, "description": "pr333-a5-concurrent-after-busy"},
                    f"pr333-a5-update-a-after-busy-{STAMP}",
                )
            op(
                client,
                "box_wait_ready",
                {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a5-ready-b-after-{STAMP}",
            )
            guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5-tcp-b-after-{STAMP}")
            guest(client, b, ["python3", "-c", START_UDP], f"pr333-a5-udp-b-after-{STAMP}")
            time.sleep(1)
            ip_b = ipv4(NAME_B)
            guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-allow-after-concurrent-{STAMP}")
            guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-udp-after-concurrent-{STAMP}")

            c = ensure_box(client, NAME_C, "c")
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": True}, f"pr333-a5-grant-c-{STAMP}")
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": False}, f"pr333-a5-revoke-c-{STAMP}")
            print("PEERS_AFTER_C_REVOKE", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)
            running_del = admit_raw(client, "box_delete", {"box_id": c}, f"pr333-a5-delete-c-running-{STAMP}")
            if running_del.get("admitted"):
                done = finish(client, running_del["operation_id"], "delete-c-running")
                blob = json.dumps(done, default=str)
                print("RUNNING_DELETE_ADMITTED", blob, flush=True)
                if done["state"] == "SUCCEEDED":
                    raise SystemExit("running delete unexpectedly succeeded")
            else:
                blob = json.dumps(running_del, default=str)
                print("RUNNING_DELETE_REFUSED", blob, flush=True)
            if "DELETE_REQUIRES_STOPPED" not in blob and "RESOURCE_BUSY" in blob:
                raise SystemExit("running delete classified as RESOURCE_BUSY")
            if "DELETE_REQUIRES_STOPPED" not in blob:
                print("RUNNING_DELETE_CODE_UNEXPECTED", blob, flush=True)
                raise SystemExit("running delete was not DELETE_REQUIRES_STOPPED")
            native_running = incus(["info", NAME_C])
            print("C_NATIVE_AFTER_RUNNING_DELETE", native_running.splitlines()[0:8], flush=True)
            if "Status: Running" not in native_running and "Status: RUNNING" not in native_running:
                raise SystemExit("C was not Running after refused running delete")
            op(client, "box_stop", {"box_id": c}, f"pr333-a5-stop-c-{STAMP}")
            native = incus(["info", NAME_C])
            print("C_NATIVE_AFTER_STOP", native.splitlines()[0:8], flush=True)
            if "Status: Stopped" not in native and "Status: STOPPED" not in native:
                raise SystemExit("C was not Stopped before ordinary delete")
            op(client, "box_delete", {"box_id": c}, f"pr333-a5-delete-c-stopped-{STAMP}")
            boxes = listed(client)
            if NAME_C in boxes:
                raise SystemExit("C remained in box_list after stopped delete")
            env = dict(os.environ)
            env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            absent = subprocess.run(
                ["incus", "--project", PROJECT, "info", NAME_C],
                text=True,
                capture_output=True,
                env=env,
            )
            print("C_NATIVE_ABSENCE", absent.returncode, (absent.stderr or absent.stdout)[:200], flush=True)
            if absent.returncode == 0:
                raise SystemExit("C still present natively after delete")
            print("PEERS_AFTER_C_DELETE", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)

            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a5-final-revoke-{STAMP}")
            guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-final-deny-{STAMP}", expected=7)
            print("FINAL_PEERS", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)
            passed = True
            print("PR333_A5_MATRIX=PASS", flush=True)
        finally:
            cleanup(client)
    if not passed:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
