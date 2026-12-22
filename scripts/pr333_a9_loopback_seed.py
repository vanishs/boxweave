#!/usr/bin/env python3
"""PR #333 A9 retained loopback Forward seed on a fresh candidate.

Creates one autostart-off Box before any Forward, starts a unique HTTP
marker, publishes Host loopback TCP to guest loopback, proves the marker,
and captures before.json. Does not stop the Box.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/a9.receipt")
WORK = Path("/root/pr333/a9-ledger")
INVENTORY = Path("/root/pr333/a9-loopback.json")
NAME = "pr333-a9-fwd"
IMAGE = "boxweave-ubuntu-24.04"
MARKER = "PR333-A9-944D-LOOPBACK"
LISTEN = 18211
GUEST = 8080
STAMP = "20261221944d"


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9-fwd")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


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


def capture(name: str) -> None:
    WORK.mkdir(mode=0o700, exist_ok=True)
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


def http_marker() -> str:
    with urllib.request.urlopen(f"http://127.0.0.1:{LISTEN}/", timeout=5) as resp:
        body = resp.read().decode()
        if resp.status != 200:
            raise SystemExit(f"http status {resp.status}")
        return body


def start_http(client: LoopbackMCP, box_id: str, key: str) -> None:
    done = op(
        client,
        "box_exec",
        {
            "box_id": box_id,
            "argv": [
                "/bin/sh",
                "-ec",
                "install -d -m 755 /srv/bw-http; "
                f"printf '%s\\n' {MARKER} > /srv/bw-http/index.html; "
                "systemctl stop bw-http.service >/dev/null 2>&1 || true; "
                "systemd-run --unit=bw-http --property=User=nobody --property=NoNewPrivileges=yes "
                f"/usr/bin/python3 -m http.server {GUEST} --bind 127.0.0.1 --directory /srv/bw-http; "
                "sleep 1; systemctl is-active --quiet bw-http",
            ],
            "timeout_ms": 20000,
        },
        key,
    )
    if done.get("guest_exit_code") not in (0, None) and done.get("exit_code") not in (0, None):
        pass
    print("A9_HTTP_SERVICE", done["operation_id"], flush=True)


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


def native_autostart(name: str) -> str:
    return subprocess.check_output(
        ["incus", "--project", PROJECT, "config", "get", name, "boot.autostart"],
        text=True,
    ).strip()


def finish_seed(client: LoopbackMCP, box_id: str, created_fwd_id: str | None) -> None:
    autostart = native_autostart(NAME)
    print(f"A9_CREATED uuid={box_id} autostart={autostart}", flush=True)
    if autostart.lower() != "false":
        raise SystemExit("autostart was not disabled before Forward")
    forwards = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
    if len(forwards) != 1:
        raise SystemExit(f"expected one Forward, got {forwards!r}")
    row = forwards[0]
    forward_id = row.get("forward_id")
    if row.get("state") != "CONFIRMED" or not forward_id:
        raise SystemExit(f"Forward not confirmed: {row!r}")
    if created_fwd_id and forward_id != created_fwd_id:
        raise SystemExit(f"Forward id mismatch {forward_id} vs {created_fwd_id}")
    device = row.get("native_device") or ("bwpf-" + str(forward_id)[:16])
    proxy = devices(NAME, device)
    if proxy["listen_local"] != f"tcp:127.0.0.1:{LISTEN}" or proxy["listen_expanded"] != f"tcp:127.0.0.1:{LISTEN}":
        raise SystemExit("local/expanded listen mismatch")
    body = http_marker()
    if MARKER not in body:
        raise SystemExit(f"unexpected HTTP body {body!r}")
    print(f"A9_HTTP_BODY {body!r}", flush=True)
    capture("before")
    INVENTORY.write_text(
        json.dumps(
            {
                "box_id": box_id,
                "name": NAME,
                "forward_id": forward_id,
                "device": device,
                "listen": LISTEN,
                "guest": GUEST,
                "marker": MARKER,
                "proxy": proxy,
                "http_create": forward_id,
            },
            sort_keys=True,
        )
        + "\n"
    )
    os.chmod(INVENTORY, 0o600)
    print(
        f"PR333_A9_LOOPBACK_SEED=PASS uuid={box_id} forward={forward_id} device={device}",
        flush=True,
    )


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_seed.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        existing = listed_boxes(client).get(NAME)
        if existing:
            if INVENTORY.exists() or (WORK / "before.json").exists():
                raise SystemExit(f"fixture already captured: {existing['box_id']}")
            box_id = existing.get("box_id") or existing.get("box_uuid")
            if not box_id:
                raise SystemExit(f"existing fixture missing id: {existing!r}")
            print(f"A9_SEED_RESUME uuid={box_id}", flush=True)
            finish_seed(client, box_id, None)
            return
        created = op(
            client,
            "box_create",
            {
                "name": NAME,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": False,
                "boot.autostart": False,
            },
            f"pr333-a9-fwd-create-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id")
        if not box_id:
            raise SystemExit("create missing box id")
        op(client, "box_start", {"box_id": box_id}, f"pr333-a9-fwd-start-{STAMP}")
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a9-fwd-ready-{STAMP}",
        )
        start_http(client, box_id, f"pr333-a9-fwd-http-{STAMP}")
        created_fwd = op(
            client,
            "endpoint_forward_create",
            {
                "box_id": box_id,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": LISTEN},
                    "connect": {"type": "tcp", "port": GUEST},
                },
            },
            f"pr333-a9-fwd-create-fwd-{STAMP}",
        )
        finish_seed(client, box_id, created_fwd["operation_id"])


if __name__ == "__main__":
    main()
