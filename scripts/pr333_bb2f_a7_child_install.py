#!/usr/bin/env python3
"""Install the pinned bb2f0294 candidate inside the nested A7 child host.

Copies the parent candidate binaries, imports the Ubuntu image, and applies a
fresh install using the child's reviewed eth0 exit. Protects outer prefixes
and the parent workload bridge. Does not reboot.
"""
from __future__ import annotations

import base64
import hashlib
import os
import sys
from pathlib importPath

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a7p.receipt")
NAME = "pr333-a7-child"
STAMP = "20261221a7i"
CAND = Path("/root/pr333/candidate")
EXPECT_BIN = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
EXPECT_INSTALL = "b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80"
IMPORT = Path("/root/pr333/pr333_import_default_image.sh")
IMPORT_SHA = "157e556df74aa5eb5c3360391dffa0699ca682dde106388d66b5fbf22fde3b59"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64,10.113.86.0/24,fd42:4703:4d30:ab11::/64"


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


def put(client: LoopbackMCP, box_id: str, path: str, data: bytes, mode: int, key: str) -> None:
    op(
        client,
        "box_file_apply",
        {
            "box_id": box_id,
            "mode": "create",
            "path": path,
            "permissions": mode,
            "content_base64": base64.b64encode(data).decode("ascii"),
        },
        key,
    )


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str, timeout_ms: int = 30000, seconds: int = 180) -> tuple[int, str, str]:
    done = op(client, "box_exec", {"box_id": box_id, "argv": argv, "timeout_ms": timeout_ms}, key, seconds=seconds)
    code, text = output_text(client, done["operation_id"])
    print("CHILD", done["operation_id"], "exit", code, flush=True)
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return code, text, done["operation_id"]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-surviving-parent"]:
        raise SystemExit("usage: pr333_bb2f_a7_child_install.py --exact-surviving-parent")
    binary = (CAND / "boxweave").read_bytes()
    installer = (CAND / "install.sh").read_bytes()
    if hashlib.sha256(binary).hexdigest() != EXPECT_BIN:
        raise SystemExit("parent candidate binary digest mismatch")
    if hashlib.sha256(installer).hexdigest() != EXPECT_INSTALL:
        raise SystemExit("parent candidate installer digest mismatch")
    if hashlib.sha256(IMPORT.read_bytes()).hexdigest() != IMPORT_SHA:
        raise SystemExit("image import helper digest mismatch")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        box_id = listed(client)[NAME]["box_id"]
        try:
            op(client, "box_file_apply", {"box_id": box_id, "mode": "mkdir", "path": "/root/pr333/candidate"}, f"pr333-a7-child-cand-mkdir-{STAMP}")
        except Exception as exc:
            print("CAND_MKDIR", type(exc).__name__, exc, flush=True)
        put(client, box_id, "/root/pr333/candidate/boxweave", binary, 0o755, f"pr333-a7-child-bin-{STAMP}")
        put(client, box_id, "/root/pr333/candidate/install.sh", installer, 0o755, f"pr333-a7-child-inst-{STAMP}")
        put(client, box_id, "/root/pr333/pr333_import_default_image.sh", IMPORT.read_bytes(), 0o755, f"pr333-a7-child-import-file-{STAMP}")
        code, text, _ = guest(client, box_id, ["sha256sum", "/root/pr333/candidate/boxweave", "/root/pr333/candidate/install.sh"], f"pr333-a7-child-cand-hash-{STAMP}")
        if code != 0 or EXPECT_BIN not in text or EXPECT_INSTALL not in text:
            raise SystemExit("child candidate digest mismatch")
        code, text, _ = guest(
            client,
            box_id,
            ["/bin/sh", "/root/pr333/pr333_import_default_image.sh", "--exact-nested-lab"],
            f"pr333-a7-child-import-{STAMP}",
            timeout_ms=300000,
            seconds=300,
        )
        if code != 0 or "PR333_DEFAULT_IMAGE=" not in text:
            raise SystemExit("child image import failed")
        review = r"""
set -eu
test "$(id -u)" = 0
CAND=/root/pr333/candidate
SHA=$(sha256sum "$CAND/boxweave" | awk '{print $1}')
test "$SHA" = "e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513"
ip -br addr
ip route
ip -4 route get 192.168.254.2
"$CAND/boxweave" build-info
PLAN=$("$CAND/install.sh" --plan --fresh --lan-uplink eth0 --lan-protected '""" + PROTECTED + r"""' --local-binary "$CAND/boxweave" --sha256 "$SHA")
printf '%s\n' "$PLAN"
HOST=$(printf '%s\n' "$PLAN" | awk -F= '/^host_machine_id_sha256=/{print $2}')
REVIEW=$(printf '%s\n' "$PLAN" | awk -F= '/^scoped_fresh_review_sha256=/{print $2}')
test "${#HOST}" -eq 64
test "${#REVIEW}" -eq 64
"$CAND/install.sh" --apply --fresh --project user-1001 --lan-uplink eth0 --lan-protected '""" + PROTECTED + r"""' --local-binary "$CAND/boxweave" --sha256 "$SHA" --confirm-host-sha256 "$HOST" --scoped-fresh-review-sha256 "$REVIEW"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
echo PR333_A7_CHILD_INSTALL=PASS
"""
        code, text, opid = guest(
            client,
            box_id,
            ["/bin/sh", "-c", review],
            f"pr333-a7-child-install-{STAMP}",
            timeout_ms=600000,
            seconds=600,
        )
        if code != 0 or "PR333_A7_CHILD_INSTALL=PASS" not in text:
            raise SystemExit("child install failed")
        print("CHILD_INSTALL_OP", opid, flush=True)
        print("PR333_A7_CHILD_INSTALL=PASS", box_id, flush=True)


if __name__ == "__main__":
    main()
