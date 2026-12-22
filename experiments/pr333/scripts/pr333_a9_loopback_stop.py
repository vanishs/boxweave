#!/usr/bin/env python3
"""PR #333 A9 ordinary stop of a retained loopback Forward fixture.

Stops the seeded Box through MCP, verifies the Host listener is gone, the
CONFIRMED Forward ID and proxy devices survived, then captures stopped.json.
Does not force Incus power or edit SQLite.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
WORK = Path("/root/pr333/a9-ledger")
INVENTORY = Path("/root/pr333/a9-loopback.json")
STAMP = "20261221944d"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9-fwd")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    return done


def capture(name: str) -> None:
    path = WORK / f"{name}.json"
    if path.exists():
        raise SystemExit(f"checkpoint already exists: {path}")
    raw = subprocess.check_output(
        ["python3", "/root/pr333/lan_ledger_check.py", "capture", PROJECT],
        text=True,
    )
    path.write_text(raw)
    os.chmod(path, 0o600)
    print(f"A9_LEDGER_CAPTURE {name} {path}", flush=True)


def listener_present(port: int) -> bool:
    rows = subprocess.check_output(["ss", "-H", "-ltn", f"sport = :{port}"], text=True)
    return bool(rows.strip())


def expanded_device(name: str, device: str) -> dict[str, str]:
    raw = subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "show", name, "--expanded"],
        text=True,
    )
    rec: dict[str, str] = {}
    in_devices = False
    in_target = False
    for line in raw.splitlines():
        if line == "devices:":
            in_devices = True
            continue
        if in_devices and line and not line.startswith(" "):
            break
        if in_devices and line.startswith("  ") and not line.startswith("    ") and line.endswith(":"):
            in_target = line.strip()[:-1] == device
            continue
        if in_target and line.startswith("    ") and ":" in line:
            key, val = line.strip().split(":", 1)
            rec[key.strip()] = val.strip().strip('"')
    if rec.get("type") != "proxy" or "listen" not in rec or "connect" not in rec:
        raise SystemExit(f"expanded proxy missing: {device} {rec!r}")
    return rec


def devices(name: str, device: str) -> dict[str, str]:
    local = subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "device", "get", name, device, "listen"],
        text=True,
    ).strip()
    connect_local = subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "device", "get", name, device, "connect"],
        text=True,
    ).strip()
    expanded = expanded_device(name, device)
    rec = {
        "listen_local": local,
        "listen_expanded": expanded["listen"],
        "connect_local": connect_local,
        "connect_expanded": expanded["connect"],
    }
    print("A9_PROXY", json.dumps(rec, sort_keys=True), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_stop.py --exact-installed-lab")
    inv = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        stopped = op(
            client,
            "box_stop",
            {"box_id": inv["box_id"], "timeout_seconds": 60},
            f"pr333-a9-fwd-stop-{STAMP}",
        )
        box = client.call("box_get", {"box_id": inv["box_id"]}).structured.get("box") or {}
        state = str(box.get("native_state") or box.get("state") or "")
        print(f"A9_STOPPED_STATE {state} stop={stopped['operation_id']}", flush=True)
        if state.lower() != "stopped":
            raise SystemExit(f"Box not stopped: {state}")
        if listener_present(int(inv["listen"])):
            raise SystemExit("Host listener still present after stop")
        forwards = client.call("endpoint_forward_list", {"box_id": inv["box_id"]}).structured.get("forwards") or []
        if len(forwards) != 1:
            raise SystemExit(f"Forward list changed: {forwards!r}")
        row = forwards[0]
        if row.get("state") != "CONFIRMED" or row.get("forward_id") != inv["forward_id"]:
            raise SystemExit(f"Forward identity changed: {row!r}")
        proxy = devices(inv["name"], inv["device"])
        if proxy != inv["proxy"]:
            raise SystemExit(f"proxy changed after stop: {proxy} vs {inv['proxy']}")
        capture("stopped")
        print(
            f"PR333_A9_LOOPBACK_STOP=PASS stop={stopped['operation_id']} forward={inv['forward_id']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
