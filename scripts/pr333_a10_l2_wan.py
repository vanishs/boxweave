#!/usr/bin/env python3
"""Independent public WAN probe on nested A10 L2 guests.

Uses inner MCP box_exec. Does not pipe curl through head. Records the
guest curl exit code separately from process success.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a10.receipt")
NAMES = ("pr333-a10-g1", "pr333-a10-g2")
STAMP = "20261221w"
CURL = r"""
import subprocess,sys
r=subprocess.run(["curl","-4","-fsSI","--connect-timeout","5","--max-time","15","https://example.com"],capture_output=True,text=True)
print("CURL_RC", r.returncode)
print((r.stdout or "")[:180])
print((r.stderr or "")[:180])
sys.exit(0)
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


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a10_l2_wan.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed_boxes(client)
        for name in NAMES:
            box = boxes.get(name)
            if not box:
                raise SystemExit(f"missing {name}")
            reply = client.call(
                "box_exec",
                {
                    "box_id": box["box_id"],
                    "argv": ["python3", "-c", CURL],
                    "idempotency_key": f"pr333-a10-l2-wan-{name}-{STAMP}",
                    "timeout_ms": 30000,
                    "work_ref": "pr333-a10",
                },
            ).structured
            done = client.poll_operation(reply["operation_id"], seconds=60)
            print(name, box["box_id"], done["operation_id"], done["state"], flush=True)
            out = client.operation_output(done["operation_id"])
            text = out.get("text") or ""
            if not text and out.get("content_base64"):
                import base64

                text = base64.b64decode(out["content_base64"]).decode()
            print(text, flush=True)
        print("PR333_A10_L2_WAN=RECORDED", flush=True)


if __name__ == "__main__":
    main()
