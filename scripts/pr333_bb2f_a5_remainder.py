#!/usr/bin/env python3
"""Finish A5 after live TCP/UDP revoke already passed on bb2f0294.

Continues on the existing disposable pair. Restores Internet, records WAN
denial with an L1 control, then concurrent update, running-delete refusal
as DELETE_REQUIRES_STOPPED, and stop-before-delete with native absence.
Does not replay the failed original or conflicted keys.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a5.receipt"
NAME_A = "pr333-bb2f-a5a"
NAME_B = "pr333-bb2f-a5b"
NAME_C = "pr333-bb2f-a5c"
IMAGE = "boxweave-ubuntu-24.04"
PROJECT = "user-1001"
STAMP = "20261221bb2fa5r2"
EXPECT_SHA = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_COMMIT = "bb2f0294562df7d4973d6b8dfe0f398ff144c61a"

TCP_SERVER = r"""
import socket, threading
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 18151)); s.listen(8)
def serve():
    while True:
        c,_=s.accept()
        def hold(conn):
            try:
                conn.sendall(b"A5BB2F")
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
FRESH_TCP = r"""
import socket,sys
try:
    s=socket.create_connection((sys.argv[1],18151), timeout=3)
except OSError:
    sys.exit(7)
got=s.recv(16)
sys.exit(0 if got==b"A5BB2F" else 8)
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
import http.client,ssl,sys
try:
    c=http.client.HTTPSConnection("example.com", timeout=8, context=ssl.create_default_context())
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
        raise SystemExit("installed binary is not the pinned bb2f0294 candidate")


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
    print(label, done["operation_id"], done["state"], flush=True)
    return done


def listed(client: LoopbackMCP) -> dict:
    boxes = {}
    cursor = None
    while True:
        args = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for row in page.get("boxes") or []:
            boxes[row.get("name")] = row
        cursor = page.get("next_cursor")
        if not cursor:
            return boxes


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    import base64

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
    out = subprocess.check_output(
        ["incus", "list", "--project", PROJECT, name, "-c", "4", "--format", "csv"],
        text=True,
    ).strip()
    return out.split()[0]


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    data = ((got.get("sections") or {}).get("peers") or {}).get("data") or []
    print("PEERS", box_id, json.dumps(data, sort_keys=True, default=str), flush=True)
    return data


def l1_wan() -> bool:
    proc = subprocess.run(
        ["python3", "-c", WAN],
        capture_output=True,
        text=True,
        timeout=12,
    )
    print("L1_WAN", proc.returncode, proc.stdout, proc.stderr, flush=True)
    return proc.returncode == 0


def ensure_box(client: LoopbackMCP, name: str, suffix: str) -> str:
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
                "boot.autostart": False,
            },
            f"pr333-a5-create-{suffix}-{STAMP}",
        )
        boxes = listed(client)
        print("CREATED", name, created["operation_id"], boxes[name]["box_id"], flush=True)
    box_id = boxes[name]["box_id"]
    if boxes[name].get("native_state") != "Running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a5-start-{suffix}-{STAMP}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a5-ready-{suffix}-{STAMP}",
    )
    return box_id


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_bb2f_a5_remainder.py --exact-installed-lab")
    pin()
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("PAIR", a, b, flush=True)
        if boxes[NAME_A].get("internet") is not True:
            op(client, "box_update", {"box_id": a, "internet": True}, f"pr333-a5-restore-inet-{STAMP}")
        op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a5-ready-a-{STAMP}")
        op(client, "box_wait_ready", {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a5-ready-b-{STAMP}")
        guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5-tcp-b-{STAMP}")
        guest(client, b, ["python3", "-c", START_UDP], f"pr333-a5-udp-b-{STAMP}")
        time.sleep(1)
        ip_b = ipv4(NAME_B)
        rows = peers(client, a)
        granted = any(row.get("desired") and row.get("target_box_id") == b for row in rows)
        if not granted:
            op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": True}, f"pr333-a5-regrant-{STAMP}")
        guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-allow-tcp-{STAMP}")
        guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-allow-udp-{STAMP}")
        if not l1_wan():
            raise SystemExit("L1 WAN control failed before guest internet off")
        guest(client, a, ["python3", "-c", WAN], f"pr333-a5-wan-on-before-off-{STAMP}")
        op(client, "box_update", {"box_id": a, "internet": False}, f"pr333-a5-inet-off-{STAMP}")
        code, text, wan_op = guest(
            client,
            a,
            ["python3", "-c", WAN],
            f"pr333-a5-wan-off-{STAMP}",
            expected=None,
            timeout_ms=25000,
        )
        print("WAN_OFF", wan_op, code, text, flush=True)
        if code == 0:
            raise SystemExit("guest WAN still succeeded with Internet off")
        if not l1_wan():
            raise SystemExit("L1 WAN control failed during guest Internet off")
        guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-udp-grant-inet-off-{STAMP}")
        op(client, "box_update", {"box_id": a, "internet": True}, f"pr333-a5-inet-on-{STAMP}")
        guest(client, a, ["python3", "-c", WAN], f"pr333-a5-wan-on-{STAMP}")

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
            print("CONCURRENT_UPDATE_REFUSAL", json.dumps(upd, sort_keys=True, default=str), flush=True)
        rst_done = finish(client, rst["operation_id"], "restart-b")
        if rst_done["state"] != "SUCCEEDED":
            raise SystemExit("restart original did not succeed")
        if upd.get("admitted"):
            upd_done = finish(client, upd["operation_id"], "update-a")
            if upd_done["state"] != "SUCCEEDED":
                raise SystemExit("concurrent update original did not succeed")
        else:
            if "RESOURCE_BUSY" not in json.dumps(upd, default=str):
                raise SystemExit("concurrent update refusal was not RESOURCE_BUSY")
            op(
                client,
                "box_update",
                {"box_id": a, "description": "pr333-a5-concurrent-after-busy"},
                f"pr333-a5-update-a-after-busy-{STAMP}",
            )
        op(client, "box_wait_ready", {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a5-ready-b-after-{STAMP}")
        guest(client, b, ["python3", "-c", START_TCP], f"pr333-a5-tcp-b-after-{STAMP}")
        guest(client, b, ["python3", "-c", START_UDP], f"pr333-a5-udp-b-after-{STAMP}")
        time.sleep(1)
        ip_b = ipv4(NAME_B)
        guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-allow-after-concurrent-{STAMP}")
        guest(client, a, ["python3", "-c", UDP_PROBE, ip_b], f"pr333-a5-udp-after-concurrent-{STAMP}")

        c = ensure_box(client, NAME_C, "c")
        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": True}, f"pr333-a5-grant-c-{STAMP}")
        running_del = admit_raw(client, "box_delete", {"box_id": c}, f"pr333-a5-delete-c-running-{STAMP}")
        blob = json.dumps(running_del, default=str)
        if running_del.get("admitted"):
            done = finish(client, running_del["operation_id"], "delete-c-running")
            blob = json.dumps(done, default=str)
            print("RUNNING_DELETE_ADMITTED", blob, flush=True)
            if done["state"] == "SUCCEEDED":
                raise SystemExit("running delete unexpectedly succeeded")
        else:
            print("RUNNING_DELETE_REFUSED", blob, flush=True)
        if "RESOURCE_BUSY" in blob and "DELETE_REQUIRES_STOPPED" not in blob:
            raise SystemExit("running delete classified as RESOURCE_BUSY")
        if "DELETE_REQUIRES_STOPPED" not in blob:
            raise SystemExit("running delete was not DELETE_REQUIRES_STOPPED")

        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": c, "allow": False}, f"pr333-a5-revoke-c-{STAMP}")
        op(client, "box_stop", {"box_id": c}, f"pr333-a5-stop-c-{STAMP}")
        native = subprocess.check_output(["incus", "--project", PROJECT, "info", NAME_C], text=True)
        print("C_NATIVE_AFTER_STOP", native.splitlines()[:8], flush=True)
        if "Status: Stopped" not in native:
            raise SystemExit("C was not Stopped before ordinary delete")
        op(client, "box_delete", {"box_id": c}, f"pr333-a5-delete-c-stopped-{STAMP}")
        boxes = listed(client)
        if NAME_C in boxes:
            raise SystemExit("C remained in box_list after stopped delete")
        absent = subprocess.run(["incus", "--project", PROJECT, "info", NAME_C], text=True, capture_output=True)
        print("C_NATIVE_ABSENCE", absent.returncode, (absent.stderr or absent.stdout)[:200], flush=True)
        if absent.returncode == 0:
            raise SystemExit("C still present natively after delete")
        print("PEERS_AFTER_C_DELETE", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)

        op(client, "box_peer_set", {"source_box_id": a, "target_box_id": b, "allow": False}, f"pr333-a5-final-revoke-{STAMP}")
        guest(client, a, ["python3", "-c", FRESH_TCP, ip_b], f"pr333-a5-final-deny-{STAMP}", expected=7)
        print("FINAL_PEERS", json.dumps(peers(client, a), sort_keys=True, default=str), flush=True)
        print("PR333_BB2F_A5_REMAINDER=PASS", flush=True)


if __name__ == "__main__":
    main()
