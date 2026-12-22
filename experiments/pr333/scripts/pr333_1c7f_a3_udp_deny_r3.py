#!/usr/bin/env python3
"""Repeat ordinary-LAN UDP denial after starting the control sender first.

deny-r2 recorded forbidden=0 and a single 816 ms start gap because the
observer began before the L1 control sender. This rerun starts control first.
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
PORT = 19255
OBSERVER = Path("/root/pr333/lan_boot_observer.py")
WORKDIR = Path("/root/pr333/a3-udp-observe")
STAMP = "20261221v"
TOKEN = "b92f15c8e3b95024c7d16f20e3c8a197"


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


def start_logged(argv: list[str], log: Path) -> subprocess.Popen:
    handle = open(log, "w")
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    proc.log_handle = handle  # type: ignore[attr-defined]
    return proc


def wait_log(proc: subprocess.Popen, log: Path, needle: str) -> None:
    for _ in range(40):
        if log.exists() and needle in log.read_text():
            return
        if proc.poll() is not None:
            raise SystemExit(f"process exited early rc={proc.returncode} log={log.read_text()}")
        time.sleep(0.1)
    raise SystemExit(f"{needle} not seen in {log}")


def finish(proc: subprocess.Popen, log: Path) -> str:
    rc = proc.wait(timeout=90)
    handle = getattr(proc, "log_handle", None)
    if handle:
        handle.close()
    text = log.read_text()
    print("LOG", log, "rc", rc, flush=True)
    print(text[-1500:], flush=True)
    return text


def last_event(text: str) -> dict:
    rows = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    if not rows:
        raise SystemExit("observer log has no JSON events")
    return rows[-1]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_a3_udp_deny_r3.py --exact-installed-lab")
    WORKDIR.mkdir(mode=0o700, exist_ok=True)
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        boxes = listed(client)
        if NAME not in boxes:
            raise SystemExit("pr333-a3-guestb missing")
        box_id = boxes[NAME]["box_id"]
        print("GUEST_ID", box_id, "INTERNET", boxes[NAME].get("internet"), flush=True)
        op(
            client,
            "box_update",
            {"box_id": box_id, "internet": False},
            f"pr333-a3-udp-deny3-off-{STAMP}",
        )
        obs_log = WORKDIR / "deny-r3-observe.jsonl"
        ctl_log = WORKDIR / "deny-r3-control.jsonl"
        control = start_logged(
            [
                "python3",
                "-u",
                str(OBSERVER),
                "control",
                LAN_IP,
                str(PORT),
                TOKEN,
                "--seconds",
                "20",
            ],
            ctl_log,
        )
        wait_log(control, ctl_log, '"kind": "sent"')
        print("CONTROL_STARTED", TOKEN, flush=True)
        observer = start_logged(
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
                TOKEN,
                "--control-source",
                CONTROL_IP,
                "--seconds",
                "16",
            ],
            obs_log,
        )
        wait_log(observer, obs_log, "observer-start")
        print("OBSERVER_STARTED", TOKEN, flush=True)
        time.sleep(2)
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
                    TOKEN,
                    "--seconds",
                    "3",
                ],
                "timeout_ms": 20000,
            },
            f"pr333-a3-udp-deny3-forbid-{STAMP}",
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
        print(text[-800:], flush=True)
        if "sent" not in text:
            raise SystemExit("guest forbidden sender produced no sent events")
        obs_text = finish(observer, obs_log)
        ctl_text = finish(control, ctl_log)
        last = last_event(obs_text)
        print("DENY_VERDICT", last, flush=True)
        op(
            client,
            "box_update",
            {"box_id": box_id, "internet": True},
            f"pr333-a3-udp-deny3-restore-{STAMP}",
        )
        if "sent" not in ctl_text:
            raise SystemExit("L1 control produced no sent events")
        if int(last.get("forbidden") or 0) != 0:
            print("PR333_A3_UDP_DENY=FAIL", flush=True)
            raise SystemExit("forbidden guest packets arrived after Internet off")
        if last.get("kind") != "NO_FORBIDDEN_DELIVERY_OBSERVED":
            print("PR333_A3_UDP_DENY=OPEN", flush=True)
            raise SystemExit(f"denial observer ended {last.get('kind')}")
    print("PR333_A3_UDP_DENY=PASS", flush=True)


if __name__ == "__main__":
    main()
