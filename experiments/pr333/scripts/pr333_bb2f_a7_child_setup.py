#!/usr/bin/env python3
"""Bootstrap nested Incus inside the A7 child controller host.

Delivers the reviewed nested-host setup script into the child, verifies
digest and mode, then invokes it separately. Does not install BoxWeave.
"""
from __future__ import annotations

import base64
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a7p.receipt")
NAME = "pr333-a7-child"
STAMP = "20261221a7s"
SETUP = Path("/root/pr333/pr333_nested_host_setup.sh")
SETUP_SHA = "0151eecea9682ab7291ccac419f9e5d528ca998d48fd05a15ad76dcb8e9e6566"
CHILD_SETUP = "/root/pr333/pr333_nested_host_setup.sh"


def op(client: LoopbackMCP, name: str, args: dict, key: str, seconds: int = 180) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a7")).structured
    done = client.poll_operation(reply["operation_id"], seconds=seconds)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def output_text(client: LoopbackMCP, operation_id: str) -> tuple[int, str]:
    import base64 as b64

    text = ""
    exit_code = -1
    for stream in ("stdout", "stderr"):
        chunk = client.operation_output(operation_id, stream=stream)
        if chunk.get("exit_code") is not None:
            exit_code = int(chunk["exit_code"])
        piece = chunk.get("text") or ""
        if not piece and chunk.get("content_base64"):
            piece = b64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        text += piece
    return exit_code, text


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


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-surviving-parent"]:
        raise SystemExit("usage: pr333_bb2f_a7_child_setup.py --exact-surviving-parent")
    if hashlib.sha256(SETUP.read_bytes()).hexdigest() != SETUP_SHA:
        raise SystemExit("nested setup helper digest mismatch")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        box = listed(client)[NAME]
        box_id = box["box_id"]
        print("CHILD", box_id, box.get("native_state"), "nesting", box.get("nesting"), flush=True)
        try:
            op(client, "box_file_apply", {"box_id": box_id, "mode": "mkdir", "path": "/root/pr333"}, f"pr333-a7-child-mkdir-{STAMP}")
        except Exception as exc:
            print("CHILD_MKDIR", type(exc).__name__, exc, flush=True)
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "create",
                "path": CHILD_SETUP,
                "permissions": 0o755,
                "content_base64": base64.b64encode(SETUP.read_bytes()).decode("ascii"),
            },
            f"pr333-a7-child-setup-file-{STAMP}",
        )
        hashed = op(
            client,
            "box_exec",
            {"box_id": box_id, "argv": ["sha256sum", CHILD_SETUP], "timeout_ms": 15000},
            f"pr333-a7-child-setup-hash-{STAMP}",
        )
        code, text = output_text(client, hashed["operation_id"])
        print(text, end="" if text.endswith("\n") else "\n", flush=True)
        if code != 0 or SETUP_SHA not in text:
            raise SystemExit("child setup digest mismatch")
        mode = op(
            client,
            "box_exec",
            {"box_id": box_id, "argv": ["stat", "-c", "%a", CHILD_SETUP], "timeout_ms": 10000},
            f"pr333-a7-child-setup-mode-{STAMP}",
        )
        _, mode_text = output_text(client, mode["operation_id"])
        print("MODE", mode_text, flush=True)
        if mode_text.strip() != "755":
            raise SystemExit("child setup mode mismatch")
        ran = op(
            client,
            "box_exec",
            {
                "box_id": box_id,
                "argv": ["/bin/sh", CHILD_SETUP, "--exact-nesting-host"],
                "timeout_ms": 900000,
            },
            f"pr333-a7-child-setup-exec-{STAMP}",
            seconds=900,
        )
        code, text = output_text(client, ran["operation_id"])
        print(text, end="" if text.endswith("\n") else "\n", flush=True)
        if code != 0 or "PR333_NESTED_HOST_SETUP=PASS" not in text:
            raise SystemExit("child nested host setup failed")
        print("PR333_A7_CHILD_SETUP=PASS", box_id, flush=True)


if __name__ == "__main__":
    main()
