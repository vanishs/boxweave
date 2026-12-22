#!/usr/bin/env python3
"""PR #333 A9 v1.7.1 running, Peer and Forward preparation refusals.

v1.7.1 start of a stopped grant source is refused while a Peer grant is live,
and a stopped plus autostart-off plan can still look ready. This helper
revokes first, starts Boxes through MCP, then plans while ordinary running,
active Peer, and loopback Forward fixtures are live. It never applies.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
CAND = Path("/root/pr333/candidate")
EXPECT = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
PORT = 18194
LISTEN = r"""
import socket,subprocess,sys
port=int(sys.argv[1])
s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
try:
    s.bind(("127.0.0.1",port)); s.close()
except OSError:
    raise SystemExit(0)
subprocess.Popen([sys.executable,"-c",
"import socket,sys\n"
"port=int(sys.argv[1])\n"
"s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);"
"s.bind(('127.0.0.1',port));s.listen(8)\n"
"while True:\n"
" c,_=s.accept();c.sendall(b'A9F');c.close()",
str(port)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
stderr=subprocess.DEVNULL,start_new_session=True)
"""


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, text=True, capture_output=True, check=False)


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


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-bb2f")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def disable_autostart_and_stop() -> None:
    listed = run(["incus", "list", "--project", PROJECT, "--format", "csv", "-c", "n"])
    if listed.returncode != 0:
        raise SystemExit(listed.stderr)
    for name in listed.stdout.splitlines():
        if not name:
            continue
        run(["incus", "config", "set", name, "--project", PROJECT, "boot.autostart=false"])
        state = run(["incus", "info", name, "--project", PROJECT])
        if "Status: RUNNING" in (state.stdout or ""):
            stop = run(["incus", "stop", name, "--project", PROJECT])
            if stop.returncode != 0:
                raise SystemExit(stop.stderr)


def plan() -> str:
    sha = run(["sha256sum", str(CAND / "boxweave")]).stdout.split()[0]
    if sha != EXPECT:
        raise SystemExit(f"candidate digest mismatch {sha}")
    result = run(
        [
            str(CAND / "install.sh"),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            "@default",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(CAND / "boxweave"),
            "--sha256",
            sha,
        ]
    )
    text = (result.stdout or "") + "\n" + (result.stderr or "")
    print("PLAN_RC", result.returncode, flush=True)
    print(text[-5000:], flush=True)
    info = json.loads(run(["/usr/local/bin/boxweave", "build-info"]).stdout)
    if info.get("version") != "1.7.1":
        raise SystemExit(f"installed version changed {info}")
    if result.returncode == 0:
        raise SystemExit("upgrade plan unexpectedly succeeded")
    return text


def require_marker(text: str, *needles: str) -> None:
    missing = [n for n in needles if n not in text]
    if missing:
        raise SystemExit(f"missing refusal markers {missing}")


def start_ready(client: LoopbackMCP, box_id: str, tag: str) -> None:
    succeed(client, "box_start", {"box_id": box_id}, f"pr333-bb2f-a9r-{tag}-start-20261221c")
    succeed(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-bb2f-a9r-{tag}-ready-20261221c",
    )


def stop_box(client: LoopbackMCP, box_id: str, tag: str) -> None:
    succeed(client, "box_stop", {"box_id": box_id}, f"pr333-bb2f-a9r-{tag}-stop-20261221c")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-v171-lab"]:
        raise SystemExit("usage: pr333_a9_bb2f_peer_forward_refusal.py --exact-v171-lab")
    info = json.loads(run(["/usr/local/bin/boxweave", "build-info"]).stdout)
    if info.get("version") != "1.7.1" or info.get("commit") != "05448a92d4e7e9566dc49215b4142c944ef205e5":
        raise SystemExit(f"expected published v1.7.1, got {info}")
    token = token_from_receipt(RECEIPT)
    disable_autostart_and_stop()
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        src = boxes["pr333-a9-grant-src"]["box_id"]
        dst = boxes["pr333-a9-grant-dst"]["box_id"]
        running = boxes["pr333-a9-off"]["box_id"]
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": src, "target_box_id": dst, "allow": False},
            "pr333-bb2f-a9r-peer-revoke-before-start-20261221c",
        )
        start_ready(client, running, "run")
        running_text = plan()
        require_marker(running_text, "LAN_PREPARATION_REQUIRED")
        print("PR333_A9_RUNNING_ONLY_REFUSAL=PASS", flush=True)
        stop_box(client, running, "run")

        start_ready(client, src, "peer-src")
        start_ready(client, dst, "peer-dst")
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": src, "target_box_id": dst, "allow": True},
            "pr333-bb2f-a9r-peer-grant-20261221c",
        )
        peer_text = plan()
        require_marker(peer_text, "LAN_PREPARATION_REQUIRED", "blocking_peer_rows=1")
        print("PR333_A9_PEER_REFUSAL=PASS", flush=True)
        succeed(
            client,
            "box_peer_set",
            {"source_box_id": src, "target_box_id": dst, "allow": False},
            "pr333-bb2f-a9r-peer-revoke-20261221c",
        )
        stop_box(client, src, "peer-src")
        stop_box(client, dst, "peer-dst")

        fwd = boxes["pr333-a9-on"]["box_id"]
        start_ready(client, fwd, "fwd")
        succeed(
            client,
            "box_exec",
            {"box_id": fwd, "argv": ["python3", "-c", LISTEN, str(PORT)], "timeout_ms": 20000},
            "pr333-bb2f-a9r-fwd-listen-20261221c",
        )
        created = succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": fwd,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": PORT},
                    "connect": {"type": "tcp", "port": PORT},
                },
            },
            "pr333-bb2f-a9r-fwd-create-20261221c",
        )
        fwd_text = plan()
        require_marker(fwd_text, "LAN_PREPARATION_REQUIRED", "blocking_forward_rows=1")
        print("PR333_A9_FORWARD_REFUSAL=PASS", flush=True)
        forward_id = created.get("forward_id") or created.get("id")
        if forward_id:
            succeed(
                client,
                "endpoint_forward_delete",
                {"box_id": fwd, "forward_id": forward_id},
                "pr333-bb2f-a9r-fwd-delete-20261221c",
            )
        stop_box(client, fwd, "fwd")
    disable_autostart_and_stop()
    print("PR333_A9_PEER_FORWARD_REFUSAL=PASS", flush=True)


if __name__ == "__main__":
    main()
