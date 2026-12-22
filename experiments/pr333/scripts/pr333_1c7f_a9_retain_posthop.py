#!/usr/bin/env python3
"""PR #333 1c7f3774 A9 post-hop start, Peer traffic and retained Forward.

Starts the retained Peer pair and Forward Box on the re-upgraded
candidate. Checks directional Peer HTTP, data marker, Forward loopback
echo, then stops through ordinary MCP. Does not revoke grants or delete
the Forward.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import ensure_http  # noqa: E402

RECEIPT = Path("/root/pr333/power.receipt")
INVENTORY = Path("/root/pr333/a9-retain.json")
WORK = Path("/root/pr333/a9-ledger")
NAME_A = "pr333-a9c-a"
NAME_B = "pr333-a9c-b"
NAME_F = "pr333-a9f"
MARKER = "pr333-a9-retain-peer"
LISTEN = 18194
STAMP = "20261221c7fh"
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1],18080,timeout=3)
    c.request("GET","/")
    r=c.getresponse()
    body=r.read()
    if r.status!=200 or body!=b"A2OK":
        sys.exit(8)
except OSError:
    sys.exit(7)
"""
ECHO = r"""
import socket,sys
s=socket.socket(); s.settimeout(3)
s.connect(("127.0.0.1", int(sys.argv[1])))
data=s.recv(16)
s.close()
sys.exit(0 if data==b"A9F" else 8)
"""


def listed_boxes(client: LoopbackMCP) -> dict[str, dict]:
    found: dict[str, dict] = {}
    cursor = ""
    for _ in range(20):
        args: dict = {"limit": 50}
        if cursor:
            args["cursor"] = cursor
        page = client.call("box_list", args).structured
        for box in page.get("boxes") or []:
            found[box["name"]] = box
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found
    raise SystemExit("box_list pagination exceeded")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9h")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> None:
    done = op(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args]}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")


def start_ready(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    current = listed_boxes(client)
    state = ""
    for box in current.values():
        if box.get("box_id") == box_id:
            state = str(box.get("native_state") or box.get("state") or "")
            break
    if state.lower() != "running":
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9h-start-{suffix}-{STAMP}")
    op(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9h-ready-{suffix}-{STAMP}",
    )


def ipv4(name: str) -> str:
    import subprocess

    raw = subprocess.check_output(
        ["incus", "list", name, "--project", "user-1001", "--format", "csv", "-c", "4"],
        text=True,
    )
    for part in raw.replace("(", " ").replace(")", " ").split():
        if part.count(".") == 3:
            return part
    raise SystemExit(f"missing ipv4 {name}: {raw}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a9_retain_posthop.py --exact-installed-lab")
    inv = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        f = boxes[NAME_F]["box_id"]
        if a != inv["a"] or b != inv["b"]:
            raise SystemExit(f"peer UUID changed a={a} b={b}")
        start_ready(client, a, "a")
        start_ready(client, b, "b")
        start_ready(client, f, "f")
        ensure_http(client, a, "a9ha")
        ensure_http(client, b, "a9hb")
        ip_a, ip_b = ipv4(NAME_A), ipv4(NAME_B)
        print(f"A9H_ADDR a={a} {ip_a} b={b} {ip_b} f={f}", flush=True)
        guest(client, a, HTTP, f"pr333-a9h-grant-a-to-b-{STAMP}", ip_b)
        guest(client, b, HTTP, f"pr333-a9h-deny-b-to-a-{STAMP}", ip_a, expected=7)
        guest(
            client,
            a,
            "import pathlib,sys; sys.exit(0 if pathlib.Path('/root/pr333-a9-retain-peer').read_text().strip()==sys.argv[1] else 8)",
            f"pr333-a9h-marker-{STAMP}",
            MARKER,
        )
        op(
            client,
            "box_exec",
            {
                "box_id": f,
                "argv": [
                    "python3",
                    "-c",
                    "import socket,subprocess,sys\n"
                    "s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
                    "try:\n"
                    f"    s.bind(('127.0.0.1',{LISTEN})); s.close()\n"
                    "except OSError:\n"
                    "    raise SystemExit(0)\n"
                    "subprocess.Popen([sys.executable,'-c',"
                    f"'import socket,threading\\n"
                    f"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
                    f"s.bind((\\\"127.0.0.1\\\",{LISTEN}));s.listen(8)\\n"
                    "while True:\\n"
                    " c,_=s.accept();c.sendall(b\\\"A9F\\\");c.close()'],"
                    "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,"
                    "stderr=subprocess.DEVNULL,start_new_session=True)\n",
                ],
            },
            f"pr333-a9h-listen-{STAMP}",
        )
        guest(client, f, ECHO, f"pr333-a9h-echo-guest-{STAMP}", str(LISTEN))
        import socket

        sock = socket.socket()
        sock.settimeout(3)
        sock.connect(("127.0.0.1", LISTEN))
        data = sock.recv(16)
        sock.close()
        if data != b"A9F":
            raise SystemExit(f"host forward marker mismatch {data!r}")
        print("A9H_FORWARD_MARKER A9F", flush=True)
        started = WORK / "started.json"
        if started.exists():
            raise SystemExit("started checkpoint already exists")
        import subprocess

        raw = subprocess.check_output(
            ["python3", "/root/pr333/lan_ledger_check.py", "capture", "user-1001"],
            text=True,
        )
        started.write_text(raw)
        os.chmod(started, 0o600)
        subprocess.check_call(
            [
                "python3",
                "/root/pr333/lan_ledger_check.py",
                "compare",
                "--require",
                "peer",
                "--require",
                "forward",
                str(WORK / "before.json"),
                str(WORK / "stopped.json"),
                str(WORK / "legacy.json"),
                str(WORK / "restored.json"),
                str(started),
            ]
        )
        for name, suffix in ((NAME_A, "a"), (NAME_B, "b"), (NAME_F, "f")):
            box = listed_boxes(client)[name]
            state = str(box.get("native_state") or box.get("state") or "").lower()
            if state == "running":
                op(client, "box_stop", {"box_id": box["box_id"]}, f"pr333-a9h-stop-{suffix}-{STAMP}")
        print("PR333_1C7F_A9_RETAIN_POSTHOP=PASS", flush=True)


if __name__ == "__main__":
    main()
