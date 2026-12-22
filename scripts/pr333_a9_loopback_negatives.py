#!/usr/bin/env python3
"""PR #333 A9 Forward negative controls on separate fixtures.

External, Unix and mixed live Forwards must refuse ordinary stop.
A running-release downgrade plan must refuse. After the TCP fixture is
stopped, occupying the retained Host port must not be treated as the
original guest service. Does not force power, edit SQLite or replay keys.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
IMAGE = "boxweave-ubuntu-24.04"
STAMP = "20261221944dneg"
TCP_INV = Path("/root/pr333/a9-loopback.json")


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
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9-neg")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def attempt_stop(client: LoopbackMCP, box_id: str, key: str) -> dict:
    try:
        reply = client.call(
            "box_stop",
            {"box_id": box_id, "timeout_seconds": 30, "idempotency_key": key, "work_ref": "pr333-a9-neg"},
        ).structured
    except MCPToolError as err:
        rec = {"admitted": False, "diagnostic": err.diagnostic, "message": str(err)[:240]}
        print("A9_NEG_REFUSAL", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec
    done = client.poll_operation(reply["operation_id"], seconds=120)
    rec = {
        "admitted": True,
        "operation_id": reply["operation_id"],
        "state": done.get("state"),
        "error_class": done.get("error_class"),
        "diagnostic": done.get("diagnostic"),
    }
    print("A9_NEG_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def ensure_running(client: LoopbackMCP, name: str, suffix: str) -> str:
    existing = listed_boxes(client).get(name)
    if existing:
        raise SystemExit(f"negative fixture already exists: {name}")
    created = succeed(
        client,
        "box_create",
        {
            "name": name,
            "cpu": 1,
            "memory_mib": 512,
            "disk_gib": 4,
            "image": IMAGE,
            "internet": False,
            "start": False,
            "boot.autostart": False,
        },
        f"pr333-a9-neg-create-{suffix}-{STAMP}",
    )
    box_id = created.get("box_uuid") or created.get("box_id")
    succeed(client, "box_start", {"box_id": box_id}, f"pr333-a9-neg-start-{suffix}-{STAMP}")
    succeed(
        client,
        "box_wait_ready",
        {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
        f"pr333-a9-neg-ready-{suffix}-{STAMP}",
    )
    return box_id


def require_stop_refusal(client: LoopbackMCP, box_id: str, suffix: str) -> None:
    rec = attempt_stop(client, box_id, f"pr333-a9-neg-stop-{suffix}-{STAMP}")
    box = client.call("box_get", {"box_id": box_id}).structured.get("box") or {}
    state = str(box.get("native_state") or box.get("state") or "")
    text = json.dumps(rec, default=str)
    if "DEPENDENCY_REVIEW_REQUIRED" not in text or state.lower() != "running":
        raise SystemExit(f"{suffix} stop was not refused: {rec} state={state}")
    print(f"A9_NEG_STOP_REFUSED {suffix}", flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_negatives.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        ext = ensure_running(client, "pr333-a9-ext", "ext")
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": ext,
                "confirm_external_exposure": True,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "0.0.0.0", "port": 18221},
                    "connect": {"type": "tcp", "port": 8080},
                },
            },
            f"pr333-a9-neg-fwd-ext-{STAMP}",
        )
        require_stop_refusal(client, ext, "ext")

        unix = ensure_running(client, "pr333-a9-unix", "unix")
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": unix,
                "endpoints": {
                    "listen": {"type": "unix"},
                    "connect": {"type": "tcp", "port": 8080},
                },
            },
            f"pr333-a9-neg-fwd-unix-{STAMP}",
        )
        require_stop_refusal(client, unix, "unix")

        mixed = ensure_running(client, "pr333-a9-mix", "mix")
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": mixed,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18222},
                    "connect": {"type": "tcp", "port": 8080},
                },
            },
            f"pr333-a9-neg-fwd-mix-loop-{STAMP}",
        )
        succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": mixed,
                "confirm_external_exposure": True,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "0.0.0.0", "port": 18223},
                    "connect": {"type": "tcp", "port": 8080},
                },
            },
            f"pr333-a9-neg-fwd-mix-ext-{STAMP}",
        )
        require_stop_refusal(client, mixed, "mix")

    cand = Path("/root/pr333/candidate")
    rel = Path("/root/pr333/v171/boxweave-v1.7.1-linux-amd64")
    sha = subprocess.check_output(["sha256sum", str(rel)], text=True).split()[0]
    plan = subprocess.run(
        [str(cand / "install.sh"), "--downgrade", "--plan", "--local-binary", str(rel), "--sha256", sha],
        text=True,
        capture_output=True,
    )
    print("A9_RUNNING_DOWNGRADE_RC", plan.returncode, flush=True)
    print(plan.stdout[-2000:], flush=True)
    print(plan.stderr[-2000:], flush=True)
    if plan.returncode == 0:
        raise SystemExit("running Boxes were allowed to plan downgrade")
    print("A9_RUNNING_DOWNGRADE_REFUSED", flush=True)

    if TCP_INV.exists():
        inv = json.loads(TCP_INV.read_text())
        port = int(inv["listen"])
        occupier = socket.socket()
        occupier.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            occupier.bind(("127.0.0.1", port))
            occupier.listen(1)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as resp:
                    body = resp.read().decode()
                if inv["marker"] in body:
                    raise SystemExit("occupied port returned original marker")
                print(f"A9_PORT_OCCUPIED_BODY {body!r}", flush=True)
            except Exception as err:
                print(f"A9_PORT_OCCUPIED_NO_MARKER {type(err).__name__}", flush=True)
        finally:
            occupier.close()
        print("A9_PORT_OCCUPATION_CHECKED", flush=True)

    print("PR333_A9_LOOPBACK_NEGATIVES=PASS", flush=True)


if __name__ == "__main__":
    main()
