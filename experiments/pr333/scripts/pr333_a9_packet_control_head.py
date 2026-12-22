#!/usr/bin/env python3
"""Prove Peer and Forward packets still work after refused ordinary stops.

Uses existing A9 maintenance Boxes. Does not stop Boxes, revoke grants, or
delete Forwards. Requires a live Peer HTTP allow and loopback Forward hit.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
if not RECEIPT.exists():
    RECEIPT = Path("/root/pr333/a2.receipt")
STAMP = "20261220j"
HTTP = r"""
import http.client,sys
try:
    c=http.client.HTTPConnection(sys.argv[1], int(sys.argv[2]), timeout=3)
    c.request("GET","/")
    r=c.getresponse(); body=r.read()
    sys.exit(0 if r.status==200 else 8)
except OSError:
    sys.exit(7)
"""
FWD = r"""
import socket,sys
s=socket.create_connection(("127.0.0.1", int(sys.argv[1])), 3)
data=s.recv(16); s.close()
sys.exit(0 if data in (b"A9M", b"A9H") else 8)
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


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box: str, code: str, key: str, *args: str, expected: int = 0) -> None:
    done = succeed(client, "box_exec", {"box_id": box, "argv": ["python3", "-c", code, *args]}, key)
    out = client.operation_output(done["operation_id"])
    if int(out.get("exit_code", -1)) != expected:
        raise SystemExit(f"{key} exit {out.get('exit_code')} expected {expected}")


def ipv4(name: str) -> str:
    import subprocess

    raw = subprocess.check_output(
        ["incus", "list", name, "--project", "user-1001", "-f", "json"],
        text=True,
    )
    rows = json.loads(raw)
    match = [row for row in rows if row.get("name") == name]
    net = ((match[0].get("state") or {}).get("network") or {}).get("eth0") or {}
    for addr in net.get("addresses") or []:
        if addr.get("family") == "inet" and addr.get("scope") == "global":
            return addr["address"]
    raise SystemExit(f"missing ipv4 for {name}")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_packet_control_head.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        peer_src = boxes["pr333-a9m-peer-src"]["box_id"]
        peer_dst = boxes["pr333-a9m-peer-dst"]["box_id"]
        fwd = boxes["pr333-a9m-fwd"]["box_id"]
        comb = boxes["pr333-a9m-comb-src"]["box_id"]
        for name, box_id in (
            ("peer-src", peer_src),
            ("peer-dst", peer_dst),
            ("fwd", fwd),
            ("comb", comb),
        ):
            succeed(
                client,
                "box_wait_ready",
                {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
                f"pr333-a9-pkt-ready-{name}-{STAMP}",
            )
        dst_ip = ipv4("pr333-a9m-peer-dst")
        guest(
            client,
            peer_dst,
            "import subprocess,sys; subprocess.Popen([sys.executable,'-m','http.server','18080','--bind','0.0.0.0'],"
            "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)",
            f"pr333-a9-pkt-http-dst-{STAMP}",
        )
        guest(client, peer_dst, "import time;time.sleep(1)", f"pr333-a9-pkt-http-wait-{STAMP}")
        guest(client, peer_src, HTTP, f"pr333-a9-pkt-peer-allow-{STAMP}", dst_ip, "18080")
        guest(client, peer_dst, HTTP, f"pr333-a9-pkt-peer-local-{STAMP}", "127.0.0.1", "18080")
        import subprocess

        host_fwd = subprocess.run(["python3", "-c", FWD, "18181"], check=False)
        host_comb = subprocess.run(["python3", "-c", FWD, "18182"], check=False)
        print("A9_FORWARD_HOST", host_fwd.returncode, host_comb.returncode, flush=True)
        if host_fwd.returncode != 0 or host_comb.returncode != 0:
            raise SystemExit("loopback Forward control failed")
        print("PR333_A9_PACKET_CONTROL=PASS", flush=True)


if __name__ == "__main__":
    main()
