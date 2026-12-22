#!/usr/bin/env python3
"""A7 postboot A2 isolation for the 944dfc79 packet pair.

Requires pr333-a7-a and pr333-a7-b Running with Internet off.
Proves local HTTP, then requires peer denial in both directions.
"""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a7.receipt"
NAME_A = "pr333-a7-a"
NAME_B = "pr333-a7-b"
PROJECT = "user-1001"
STAMP = "20261221p"
SERVER = r"""
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"A2OK")
    def log_message(self, *_args):
        return
HTTPServer(("0.0.0.0", 18080), H).serve_forever()
"""
APP = (
    "import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
    + repr(SERVER)
    + "],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)"
)
HTTP = r"""
import sys,urllib.request
try:
    urllib.request.urlopen("http://%s:18080/" % sys.argv[1], timeout=3).read()
except OSError:
    sys.exit(7)
"""


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=180)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def guest(client: LoopbackMCP, box: str, argv: list, key: str) -> tuple[int, str]:
    done = op(client, "box_exec", {"box_id": box, "argv": argv, "timeout_ms": 15000}, key)
    out = client.operation_output(done["operation_id"])
    text = out.get("text") or ""
    if not text and out.get("content_base64"):
        import base64

        text = base64.b64decode(out["content_base64"]).decode()
    rc = out.get("exit_code")
    return int(rc if rc is not None else 1), text


def ipv4(name: str) -> str:
    raw = subprocess.check_output(
        ["incus", "--project", PROJECT, "list", name, "--format", "csv", "-c", "4"],
        text=True,
    )
    return raw.split()[0]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a7_postboot_isolation_944d.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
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
                break
        a = boxes[NAME_A]["box_id"]
        b = boxes[NAME_B]["box_id"]
        print("A7_A", a, "internet", boxes[NAME_A].get("internet"), flush=True)
        print("A7_B", b, "internet", boxes[NAME_B].get("internet"), flush=True)
        if boxes[NAME_A].get("internet") or boxes[NAME_B].get("internet"):
            raise SystemExit("postboot isolation requires Internet off")
        op(client, "box_wait_ready", {"box_id": a, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a7-post-ready-a-{STAMP}")
        op(client, "box_wait_ready", {"box_id": b, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]}, f"pr333-a7-post-ready-b-{STAMP}")
        guest(client, a, ["python3", "-c", APP], f"pr333-a7-post-http-a-{STAMP}")
        guest(client, b, ["python3", "-c", APP], f"pr333-a7-post-http-b-{STAMP}")
        ip_a, ip_b = ipv4(NAME_A), ipv4(NAME_B)
        print("A7_IP_A", ip_a, "A7_IP_B", ip_b, flush=True)
        rc, text = guest(client, a, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a7-post-local-a-{STAMP}")
        if rc != 0:
            raise SystemExit("local HTTP A failed")
        rc, text = guest(client, b, ["python3", "-c", HTTP, "127.0.0.1"], f"pr333-a7-post-local-b-{STAMP}")
        if rc != 0:
            raise SystemExit("local HTTP B failed")
        rc, _ = guest(client, a, ["python3", "-c", HTTP, ip_b], f"pr333-a7-post-peer-ab-{STAMP}")
        print("A_TO_B_RC", rc, flush=True)
        if rc == 0:
            raise SystemExit("peer A to B unexpectedly succeeded")
        rc, _ = guest(client, b, ["python3", "-c", HTTP, ip_a], f"pr333-a7-post-peer-ba-{STAMP}")
        print("B_TO_A_RC", rc, flush=True)
        if rc == 0:
            raise SystemExit("peer B to A unexpectedly succeeded")
        print("PR333_A7_POSTBOOT_ISOLATION=PASS", flush=True)


if __name__ == "__main__":
    main()
