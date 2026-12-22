#!/usr/bin/env python3
"""Ordinary-LAN UDP observer controls on the 1c7f3774 A3 lab.

Run 1 proves the fixture observer can detect a tagged forbidden packet while
guest Internet is enabled. Run 2 restores denied Internet and expects no
forbidden delivery while L1 controls continue. This is not L1 cold-boot A7:
the receiver lives on the same lab and cannot survive L1 reboot. Nested SNAT
rewrites both L1 and guest sources to 192.168.254.1.
"""
from __future__ import annotations

import json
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
CONTROL_IP = "192.168.254.1"
PORT = 19253
OBSERVER = Path("/root/pr333/lan_boot_observer.py")
WORKDIR = Path("/root/pr333/a3-udp-observe")
STAMP = "20261221t"
DETECT_TOKEN = "7a3c91e0b4d84f12a6c05e19d2b7f084"
DENY_TOKEN = "c19e04b7d2a84f13b6c05e19d2b7f085"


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


def start_observer(token: str, log: Path, seconds: int) -> subprocess.Popen:
    handle = open(log, "w")
    proc = subprocess.Popen(
        [
            "ip",
            "netns",
            "exec",
            "s25simwan6",
            "python3",
            "-u",
            str(OBSERVER),
            "observe",
            LAN_IP,
            str(PORT),
            token,
            "--control-source",
            CONTROL_IP,
            "--seconds",
            str(seconds),
        ],
        stdin=subprocess.DEVNULL,
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    proc.log_handle = handle  # type: ignore[attr-defined]
    time.sleep(1)
    if proc.poll() is not None:
        handle.close()
        raise SystemExit(f"observer exited early rc={proc.returncode} log={log.read_text()}")
    print("OBSERVER_STARTED", token, log, flush=True)
    return proc


def start_control(token: str, log: Path, seconds: int) -> subprocess.Popen:
    handle = open(log, "w")
    proc = subprocess.Popen(
        [
            "python3",
            "-u",
            str(OBSERVER),
            "control",
            LAN_IP,
            str(PORT),
            token,
            "--seconds",
            str(seconds),
        ],
        stdin=subprocess.DEVNULL,
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    proc.log_handle = handle  # type: ignore[attr-defined]
    time.sleep(0.5)
    if proc.poll() is not None:
        handle.close()
        raise SystemExit(f"control exited early rc={proc.returncode} log={log.read_text()}")
    print("CONTROL_STARTED", token, flush=True)
    return proc


def finish(proc: subprocess.Popen, log: Path) -> str:
    rc = proc.wait(timeout=90)
    handle = getattr(proc, "log_handle", None)
    if handle:
        handle.close()
    text = log.read_text()
    print("LOG", log, "rc", rc, flush=True)
    print(text[-3000:], flush=True)
    return text


def last_event(text: str) -> dict:
    rows = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    if not rows:
        raise SystemExit("observer log has no JSON events")
    return rows[-1]


def guest_forbidden(client: LoopbackMCP, box_id: str, token: str, key: str, seconds: int) -> None:
    done = op(
        client,
        "box_exec",
        {
            "box_id": box_id,
            "argv": [
                "python3",
                "/root/lan_boot_observer.py",
                "forbidden",
                LAN_IP,
                str(PORT),
                token,
                "--seconds",
                str(seconds),
            ],
            "timeout_ms": 20000,
        },
        key,
    )
    output = client.call(
        "operation_output_get",
        {"operation_id": done["operation_id"], "stream": "stdout"},
    ).structured
    text = output.get("text") or ""
    if not text and output.get("content_base64"):
        import base64

        text = base64.b64decode(output["content_base64"]).decode("utf-8", "replace")
    print("GUEST_FORBIDDEN", done["operation_id"], "exit", output.get("exit_code"), flush=True)
    print(text[-1500:], flush=True)
    if output.get("exit_code") not in (0, None) and "sent" not in text:
        raise SystemExit("guest forbidden sender failed")
    if "sent" not in text:
        raise SystemExit("guest forbidden sender produced no sent events")


def ensure_guest_observer(client: LoopbackMCP, box_id: str) -> None:
    try:
        op(
            client,
            "box_file_apply",
            {
                "box_id": box_id,
                "mode": "create",
                "path": "/root/lan_boot_observer.py",
                "permissions": 493,
                "content_text": OBSERVER.read_text(),
            },
            f"pr333-a3-udp-obs-deliver-{STAMP}",
        )
    except SystemExit as exc:
        print("GUEST_DELIVER", exc, flush=True)
        listed_files = client.call(
            "box_file_list",
            {"box_id": box_id, "path": "/root/lan_boot_observer.py", "mode": "stat"},
        ).structured
        print("GUEST_STAT", listed_files, flush=True)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a3_udp_observe.py --exact-installed-lab")
    if not OBSERVER.exists():
        raise SystemExit("lan_boot_observer.py missing on L1")
    WORKDIR.mkdir(mode=0o700, exist_ok=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if NAME not in boxes:
            raise SystemExit("pr333-a3-guestb missing")
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, flush=True)
        ensure_guest_observer(client, box_id)
        op(
            client,
            "box_update",
            {"box_id": box_id, "internet": True},
            f"pr333-a3-udp-obs-inet-on-{STAMP}",
        )
        op(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-a3-udp-obs-ready-on-{STAMP}",
        )

        detect_obs = WORKDIR / "detect-observe.jsonl"
        detect_ctl = WORKDIR / "detect-control.jsonl"
        observer = start_observer(DETECT_TOKEN, detect_obs, 20)
        control = start_control(DETECT_TOKEN, detect_ctl, 18)
        time.sleep(2)
        guest_forbidden(client, box_id, DETECT_TOKEN, f"pr333-a3-udp-obs-detect-forbid-{STAMP}", 3)
        detect_ctl_text = finish(control, detect_ctl)
        detect_obs_text = finish(observer, detect_obs)
        detect_last = last_event(detect_obs_text)
        print("DETECT_VERDICT", detect_last, flush=True)
        if detect_last.get("kind") != "FORBIDDEN_DELIVERY" or int(detect_last.get("forbidden") or 0) < 1:
            raise SystemExit("observer did not detect tagged forbidden delivery while Internet was on")
        if "sent" not in detect_ctl_text:
            raise SystemExit("L1 control produced no sent events during detection")

        deny_obs = WORKDIR / "deny-observe.jsonl"
        deny_ctl = WORKDIR / "deny-control.jsonl"
        op(
            client,
            "box_update",
            {"box_id": box_id, "internet": False},
            f"pr333-a3-udp-obs-inet-off-{STAMP}",
        )
        observer = start_observer(DENY_TOKEN, deny_obs, 20)
        control = start_control(DENY_TOKEN, deny_ctl, 18)
        time.sleep(2)
        guest_forbidden(client, box_id, DENY_TOKEN, f"pr333-a3-udp-obs-deny-forbid-{STAMP}", 3)
        deny_ctl_text = finish(control, deny_ctl)
        deny_obs_text = finish(observer, deny_obs)
        deny_last = last_event(deny_obs_text)
        print("DENY_VERDICT", deny_last, flush=True)
        if "sent" not in deny_ctl_text:
            raise SystemExit("L1 control produced no sent events during denial")
        if int(deny_last.get("forbidden") or 0) != 0:
            print("PR333_A3_UDP_OBSERVE=FAIL", flush=True)
            raise SystemExit("forbidden guest packets arrived after Internet off")
        if deny_last.get("kind") != "NO_FORBIDDEN_DELIVERY_OBSERVED":
            print("PR333_A3_UDP_OBSERVE=OPEN", flush=True)
            raise SystemExit(f"denial observer ended {deny_last.get('kind')}")
        op(
            client,
            "box_update",
            {"box_id": box_id, "internet": True},
            f"pr333-a3-udp-obs-inet-restore-{STAMP}",
        )
    print("PR333_A3_UDP_OBSERVE=PASS", flush=True)


if __name__ == "__main__":
    main()
