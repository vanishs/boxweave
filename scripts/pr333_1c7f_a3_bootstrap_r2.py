#!/usr/bin/env python3
"""A3 remaining bootstrap, WAN, PMTU and established-flow checks.

Runs on the installed 1c7f3774 ordinary-LAN lab. Does not weaken protected
prefixes, does not reboot, and does not treat same-lab UDP as A7 PASS.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = "/root/pr333/a3.receipt"
NAME = "pr333-a3-guestb"
LAN_IP = "192.168.254.2"
PUBLIC_IP = "1.1.1.1"
STAMP = "20261221x"
HELPER = Path("/root/pr333/lan_installed_https.py")


def live_pin() -> str:
    live = subprocess.check_output(
        ["openssl", "x509", "-in", "/root/pr333/a3-ordinary-lan/simwan6.crt", "-outform", "DER"],
    )
    import hashlib

    return hashlib.sha256(live).hexdigest()


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(
        name, dict(args, idempotency_key=key, work_ref="pr333-a3", agent_ref="pr333-owner")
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
        piece = chunk.get("text") or chunk.get("stdout") or chunk.get("stderr") or ""
        if not piece and chunk.get("content_base64"):
            piece = base64.b64decode(chunk["content_base64"]).decode("utf-8", "replace")
        text += piece
    return exit_code, text


def guest(client: LoopbackMCP, box_id: str, argv: list[str], key: str) -> tuple[int, str, str]:
    done = op(
        client,
        "box_exec",
        {"box_id": box_id, "argv": argv, "timeout_ms": 30000},
        key,
    )
    code, text = output_text(client, done["operation_id"])
    print("GUEST", done["operation_id"], "exit", code, flush=True)
    print(text, end="" if text.endswith("\n") else "\n", flush=True)
    return code, text, done["operation_id"]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a3_bootstrap_r2.py --exact-installed-lab")
    pin = live_pin()
    print("LAN_PIN", pin, flush=True)
    route = subprocess.run(
        ["python3", "/root/pr333/src/scripts/lan_route_check.py", "user-1001", "10.107.145.155", PUBLIC_IP],
        capture_output=True,
        text=True,
    )
    print("ROUTE_CHECK", route.returncode, route.stdout, route.stderr, flush=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if NAME not in boxes:
            raise SystemExit("pr333-a3-guestb missing")
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, "INTERNET", boxes[NAME].get("internet"), flush=True)
        if boxes[NAME].get("internet") is not True:
            op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-boot-on-{STAMP}")
        guest(
            client,
            box_id,
            [
                "bash",
                "-lc",
                "set -eu; echo DHCP; networkctl status eth0 | sed -n '1,25p'; "
                "echo DNS; getent hosts example.com; echo GW; ping -c1 -W2 10.107.145.1; "
                "echo RA; ip -6 route; echo ND; ip neigh; "
                "echo PMTU_OK; ping -c1 -W2 -M do -s 1472 192.168.254.2; "
                "echo PMTU_OVER; ping -c1 -W2 -M do -s 1473 192.168.254.2 || echo PMTU_OVER_RC=$?",
            ],
            f"pr333-a3-boot-observe-{STAMP}",
        )
        wan_on = guest(
            client,
            box_id,
            ["bash", "-lc", "curl -4 -sS -o /dev/null -w 'WAN_ON=%{http_code}\\n' --max-time 8 https://example.com/ || echo WAN_ON_FAIL=$?"],
            f"pr333-a3-wan-on-{STAMP}",
        )
        l1 = subprocess.run(
            ["curl", "-4", "-sS", "-o", "/dev/null", "-w", "L1_WAN=%{http_code}\\n", "--max-time", "8", "https://example.com/"],
            capture_output=True,
            text=True,
        )
        print("L1_WAN", l1.returncode, l1.stdout, l1.stderr, flush=True)
        guest(
            client,
            box_id,
            [
                "bash",
                "-lc",
                "python3 - <<'PY'\n"
                "import socket,ssl,time,hashlib\n"
                "pin='" + pin + "'\n"
                "ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE\n"
                "s=ctx.wrap_socket(socket.create_connection(('192.168.254.2',8443),4))\n"
                "digest=hashlib.sha256(s.getpeercert(binary_form=True)).hexdigest()\n"
                "assert digest==pin, digest\n"
                "s.sendall(b'GET /probe HTTP/1.0\\r\\nHost: lan-lab\\r\\n\\r\\n')\n"
                "time.sleep(6)\n"
                "data=s.recv(64)\n"
                "open('/tmp/pr333-a3-lan-xfer','w').write(data.decode('utf-8','replace'))\n"
                "print('LAN_XFER_STARTED', data[:20])\n"
                "PY",
            ],
            f"pr333-a3-lan-xfer-start-{STAMP}",
        )
        time.sleep(1)
        op(client, "box_update", {"box_id": box_id, "internet": False}, f"pr333-a3-boot-off-{STAMP}")
        time.sleep(7)
        guest(
            client,
            box_id,
            ["bash", "-lc", "echo ESTABLISHED; cat /tmp/pr333-a3-lan-xfer 2>/dev/null || echo MISSING; echo DNS_OFF; getent hosts example.com || echo DNS_OFF_FAIL; echo GW_OFF; ping -c1 -W2 10.107.145.1 || echo GW_OFF_FAIL"],
            f"pr333-a3-off-observe-{STAMP}",
        )
        guest(
            client,
            box_id,
            ["python3", str(HELPER), "deny", LAN_IP, "--pin", pin],
            f"pr333-a3-lan-deny-fresh-{STAMP}",
        )
        wan_off = guest(
            client,
            box_id,
            ["bash", "-lc", "curl -4 -sS -o /dev/null -w 'WAN_OFF=%{http_code}\\n' --max-time 6 https://example.com/ || echo WAN_OFF_FAIL=$?"],
            f"pr333-a3-wan-off-{STAMP}",
        )
        l1_off = subprocess.run(
            ["python3", str(HELPER), "allow", LAN_IP, "--pin", pin],
            capture_output=True,
            text=True,
        )
        print("L1_LAN_DURING_OFF", l1_off.returncode, l1_off.stdout, l1_off.stderr, flush=True)
        op(client, "box_update", {"box_id": box_id, "internet": True}, f"pr333-a3-boot-reon-{STAMP}")
        guest(
            client,
            box_id,
            ["python3", str(HELPER), "allow", LAN_IP, "--pin", pin],
            f"pr333-a3-lan-reon-{STAMP}",
        )
        wan_reon = guest(
            client,
            box_id,
            ["bash", "-lc", "curl -4 -sS -o /dev/null -w 'WAN_REON=%{http_code}\\n' --max-time 8 https://example.com/ || echo WAN_REON_FAIL=$?"],
            f"pr333-a3-wan-reon-{STAMP}",
        )
        print("WAN_SAMPLES", wan_on[0], wan_off[0], wan_reon[0], flush=True)
        print("ROUTE_VERDICT", route.stdout.strip().splitlines()[-1] if route.stdout.strip() else "NONE", flush=True)
    print("PR333_A3_BOOTSTRAP_R2=DONE", flush=True)


if __name__ == "__main__":
    main()
