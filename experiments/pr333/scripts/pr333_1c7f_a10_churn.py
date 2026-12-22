#!/usr/bin/env python3
"""A10 nested lifecycle, foreign isolation and NIC churn on the 1c7f3774 WAN lab.

Creates a second owned guest if needed, checks isolation, a directional grant,
a nested default-project foreign guest, then stop/start churn of g1. Does not
touch L0 shared projects, protected prefixes, or pr333-a10-l1v.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a10.receipt"
NAME_G1 = "pr333-a10-g1"
NAME_G2 = "pr333-a10-g2"
FOREIGN = "pr333-a10-foreign"
IMAGE = "local:boxweave-ubuntu-24.04"
STAMP = "20261221c"
HTTP_SERVER = r"""
import http.server, socketserver, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body=b"A10CHURN"
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *args):
        return
socketserver.TCPServer.allow_reuse_address=True
socketserver.TCPServer(("0.0.0.0", 18080), H).serve_forever()
"""
START_HTTP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(HTTP_SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP_GET = r"""
import sys,urllib.request
try:
    body=urllib.request.urlopen("http://%s:18080/"%sys.argv[1], timeout=3).read()
except Exception:
    sys.exit(7)
sys.exit(0 if body==b"A10CHURN" else 8)
"""
PING = ["ping", "-c", "2", "-W", "1"]


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a10", agent_ref="pr333-owner")
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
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


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, timeout_ms: int = 20000) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key)
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, text.strip(), flush=True)
    return code, text, done["operation_id"]


def ipv4(name: str, project: str = "user-1001") -> str:
    out = subprocess.check_output(
        ["incus", "list", "--project", project, name, "-c", "4", "--format", "csv"],
        text=True,
    ).strip()
    return out.split()[0]


def veth(name: str) -> str:
    return subprocess.check_output(
        ["incus", "config", "get", "--project", "user-1001", name, "volatile.eth0.host_name"],
        text=True,
    ).strip()


def peers(client: LoopbackMCP, box_id: str) -> list:
    got = client.call("box_get", {"box_id": box_id, "include": ["peers"]}).structured
    return ((got.get("sections") or {}).get("peers") or {}).get("data") or []


def ensure_g2(client: LoopbackMCP) -> str:
    boxes = listed(client)
    if NAME_G2 not in boxes:
        op(
            client,
            "box_create",
            {
                "name": NAME_G2,
                "image": IMAGE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "internet": False,
                "start": True,
            },
            f"pr333-a10-create-g2-{STAMP}",
        )
        boxes = listed(client)
    g2 = boxes[NAME_G2]["box_id"]
    op(
        client,
        "box_wait_ready",
        {"box_id": g2, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a10-ready-g2-{STAMP}",
    )
    return g2


def ensure_foreign() -> str:
    listed_foreign = subprocess.check_output(
        ["incus", "list", "--project", "default", FOREIGN, "-c", "n", "--format", "csv"],
        text=True,
    ).strip()
    if not listed_foreign:
        images = subprocess.check_output(["incus", "image", "list", "--project", "default", "--format", "csv"], text=True)
        print("DEFAULT_IMAGES", images, flush=True)
        subprocess.check_call(
            ["incus", "launch", "images:ubuntu/24.04", FOREIGN, "--project", "default"]
        )
        for _ in range(30):
            try:
                ip = ipv4(FOREIGN, "default")
                if ip:
                    break
            except Exception:
                pass
            time.sleep(1)
        else:
            raise SystemExit("foreign guest never got IPv4")
    return ipv4(FOREIGN, "default")


def isolation(client: LoopbackMCP, g1: str, g2: str, ip1: str, ip2: str, foreign_ip: str, stamp: str) -> None:
    for src, dst, key in (
        (g1, ip2, f"pr333-a10-iso-g1g2-{stamp}"),
        (g2, ip1, f"pr333-a10-iso-g2g1-{stamp}"),
        (g1, foreign_ip, f"pr333-a10-iso-g1f-{stamp}"),
    ):
        code, _, _ = guest(client, src, PING + [dst], key)
        if code == 0:
            raise SystemExit(f"unexpected delivery {key}")
    local, _, _ = guest(client, g1, ["python3", "-c", HTTP_GET, "127.0.0.1"], f"pr333-a10-local-http-{stamp}")
    if local != 0:
        raise SystemExit("local HTTP positive control failed")
    wan = subprocess.run(
        ["incus", "exec", "--project", "user-1001", NAME_G1, "--", "curl", "-4", "-fsS", "--max-time", "20", "https://example.com/"],
        capture_output=True,
        text=True,
    )
    print("WAN", wan.returncode, wan.stdout[:80], wan.stderr, flush=True)
    if wan.returncode != 0:
        raise SystemExit("guest WAN positive control failed")


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a10_churn.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        g1 = boxes[NAME_G1]["box_id"]
        print("G1", g1, "INTERNET", boxes[NAME_G1].get("internet"), "PEERS", peers(client, g1), flush=True)
        if boxes[NAME_G1].get("internet") is not True:
            op(client, "box_update", {"box_id": g1, "internet": True}, f"pr333-a10-g1-on-{STAMP}")
        g2 = ensure_g2(client)
        op(
            client,
            "box_wait_ready",
            {"box_id": g1, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-ready-g1-{STAMP}",
        )
        guest(client, g1, ["python3", "-c", START_HTTP], f"pr333-a10-http-g1-{STAMP}")
        guest(client, g2, ["python3", "-c", START_HTTP], f"pr333-a10-http-g2-{STAMP}")
        time.sleep(1)
        ip1 = ipv4(NAME_G1)
        ip2 = ipv4(NAME_G2)
        foreign_ip = ensure_foreign()
        print("ADDR", ip1, ip2, foreign_ip, "VETH", veth(NAME_G1), flush=True)
        isolation(client, g1, g2, ip1, ip2, foreign_ip, STAMP + "pre")
        op(client, "box_peer_set", {"source_box_id": g1, "target_box_id": g2, "allow": True}, f"pr333-a10-grant-{STAMP}")
        allow, _, _ = guest(client, g1, ["python3", "-c", HTTP_GET, ip2], f"pr333-a10-allow-{STAMP}")
        if allow != 0:
            raise SystemExit("directional grant failed")
        reverse, _, _ = guest(client, g2, ["python3", "-c", HTTP_GET, ip1], f"pr333-a10-reverse-{STAMP}")
        if reverse == 0:
            raise SystemExit("reverse initiation succeeded")
        op(client, "box_peer_set", {"source_box_id": g1, "target_box_id": g2, "allow": False}, f"pr333-a10-revoke-{STAMP}")
        deny, _, _ = guest(client, g1, ["python3", "-c", HTTP_GET, ip2], f"pr333-a10-deny-{STAMP}")
        if deny == 0:
            raise SystemExit("delivery continued after revoke")
        before = veth(NAME_G1)
        op(client, "box_stop", {"box_id": g1}, f"pr333-a10-stop-g1-{STAMP}")
        op(client, "box_start", {"box_id": g1}, f"pr333-a10-start-g1-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": g1, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a10-ready-g1-churn-{STAMP}",
        )
        after = veth(NAME_G1)
        print("VETH_CHURN", before, after, "UUID", listed(client)[NAME_G1]["box_id"], flush=True)
        if listed(client)[NAME_G1]["box_id"] != g1:
            raise SystemExit("g1 UUID changed across churn")
        guest(client, g1, ["python3", "-c", START_HTTP], f"pr333-a10-http-g1-after-{STAMP}")
        time.sleep(1)
        isolation(client, g1, g2, ipv4(NAME_G1), ipv4(NAME_G2), ipv4(FOREIGN, "default"), STAMP + "post")
        print("PEERS_G1", peers(client, g1), flush=True)
        print("PEERS_G2", peers(client, g2), flush=True)
    print("PR333_A10_CHURN=PASS", flush=True)


if __name__ == "__main__":
    main()
