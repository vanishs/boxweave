#!/usr/bin/env python3
"""PR #333 A9 start retained loopback Forward after v1.7.1 round trip.

Starts the retained Box on the candidate, waits for readiness, restores the
guest HTTP marker, proves the same response, and captures started.json.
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
STAMP = "20261221944dstart"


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


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a9_loopback_start.py --exact-installed-lab")
    inv = json.loads(INVENTORY.read_text())
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        started = op(client, "box_start", {"box_id": inv["box_id"]}, f"pr333-a9-fwd-restart-{STAMP}")
        ready = op(
            client,
            "box_wait_ready",
            {"box_id": inv["box_id"], "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a9-fwd-reready-{STAMP}",
        )
        http = op(
            client,
            "box_exec",
            {
                "box_id": inv["box_id"],
                "argv": [
                    "/bin/sh",
                    "-ec",
                    "install -d -m 755 /srv/bw-http; "
                    f"printf '%s\\n' {inv['marker']} > /srv/bw-http/index.html; "
                    "systemctl stop bw-http.service >/dev/null 2>&1 || true; "
                    "systemd-run --unit=bw-http --property=User=nobody --property=NoNewPrivileges=yes "
                    f"/usr/bin/python3 -m http.server {inv['guest']} --bind 127.0.0.1 --directory /srv/bw-http; "
                    "sleep 1; systemctl is-active --quiet bw-http",
                ],
                "timeout_ms": 20000,
            },
            f"pr333-a9-fwd-rehttp-{STAMP}",
        )
        forwards = client.call("endpoint_forward_list", {"box_id": inv["box_id"]}).structured.get("forwards") or []
        if len(forwards) != 1 or forwards[0].get("forward_id") != inv["forward_id"] or forwards[0].get("state") != "CONFIRMED":
            raise SystemExit(f"Forward identity changed after start: {forwards!r}")
        listen = subprocess.check_output(
            ["incus", "--project", PROJECT, "config", "device", "get", inv["name"], inv["device"], "listen"],
            text=True,
        ).strip()
        expanded_raw = subprocess.check_output(
            ["incus", "--project", PROJECT, "config", "show", inv["name"], "--expanded"],
            text=True,
        )
        expanded = ""
        in_devices = False
        in_target = False
        for line in expanded_raw.splitlines():
            if line == "devices:":
                in_devices = True
                continue
            if in_devices and line and not line.startswith(" "):
                break
            if in_devices and line.startswith("  ") and not line.startswith("    ") and line.endswith(":"):
                in_target = line.strip()[:-1] == inv["device"]
                continue
            if in_target and line.strip().startswith("listen:"):
                expanded = line.split(":", 1)[1].strip().strip('"')
        if listen != inv["proxy"]["listen_local"] or expanded != inv["proxy"]["listen_expanded"]:
            raise SystemExit("proxy listen changed after start")
        with urllib.request.urlopen(f"http://127.0.0.1:{inv['listen']}/", timeout=5) as resp:
            body = resp.read().decode()
            if resp.status != 200 or inv["marker"] not in body:
                raise SystemExit(f"unexpected HTTP after start {resp.status} {body!r}")
        print(f"A9_HTTP_BODY {body!r}", flush=True)
        capture("started")
        subprocess.check_call(
            [
                "python3",
                "/root/pr333/lan_ledger_check.py",
                "compare",
                "--require",
                "forward",
                str(WORK / "before.json"),
                str(WORK / "stopped.json"),
                str(WORK / "legacy.json"),
                str(WORK / "restored.json"),
                str(WORK / "started.json"),
            ]
        )
        print(
            "PR333_A9_LOOPBACK_START=PASS "
            f"start={started['operation_id']} ready={ready['operation_id']} http={http['operation_id']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
