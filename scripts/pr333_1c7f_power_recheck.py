#!/usr/bin/env python3
"""PR #333 1c7f3774 installed power recheck on a fresh candidate lab.

With no Forward, ordinary stop, start and restart succeed. A live loopback
Forward still allows retained stop/start and must refuse restart. After the
Forward is deleted, stop without claims remains available. Does not add a
foreign proxy, loosen project restrictions, force power or edit SQLite.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt  # noqa: E402

PROJECT = "user-1001"
RECEIPT = Path("/root/pr333/power.receipt")
INVENTORY = Path("/root/pr333/power-recheck.json")
NAME = "pr333-1c7f-pwr"
IMAGE = "boxweave-ubuntu-24.04"
MARKER = "PR333-1C7F-POWER"
LISTEN = 18221
GUEST = 8080
STAMP = "202612211c7f"
EXPECT_SHA = "abe8d7ffbd8246a931ef445817e91d8e5e325201429cb2a8d96b392dd2f4af07"
EXPECT_COMMIT = "1c7f3774e08fe9c367ffbad22b04327df3987cd1"


def pin() -> None:
    sha = subprocess.check_output(["sha256sum", "/usr/local/bin/boxweave"], text=True).split()[0]
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("POWER_PIN", json.dumps({"sha256": sha, "commit": info.get("commit"), "version": info.get("version")}), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned 1c7f3774 candidate")


def native_state(name: str) -> str:
    return subprocess.check_output(
        ["incus", "--project", PROJECT, "info", name],
        text=True,
    )


def native_status(name: str) -> str:
    for line in native_state(name).splitlines():
        if line.startswith("Status:"):
            return line.split(":", 1)[1].strip()
    raise SystemExit("native status missing")


def native_ops(name: str) -> list[str]:
    raw = subprocess.check_output(
        ["incus", "--project", PROJECT, "operation", "list", "--format", "csv"],
        text=True,
    )
    rows = []
    for line in raw.splitlines():
        if name in line:
            rows.append(line)
    return rows


def succeed(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-1c7f-pwr")).structured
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


def start_http(client: LoopbackMCP, box_id: str, key: str) -> str:
    done = succeed(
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
    return done["operation_id"]


def http_marker() -> str:
    with urllib.request.urlopen(f"http://127.0.0.1:{LISTEN}/", timeout=5) as resp:
        body = resp.read().decode()
        if resp.status != 200:
            raise SystemExit(f"http status {resp.status}")
        return body


def attempt(client: LoopbackMCP, tool: str, args: dict, key: str) -> dict:
    try:
        reply = client.call(tool, dict(args, idempotency_key=key, work_ref="pr333-1c7f-pwr")).structured
    except MCPToolError as err:
        rec = {"admitted": False, "diagnostic": err.diagnostic, "message": str(err)[:240]}
        print("POWER_REFUSAL", json.dumps(rec, sort_keys=True, default=str), flush=True)
        return rec
    done = client.poll_operation(reply["operation_id"], seconds=120)
    rec = {
        "admitted": True,
        "operation_id": reply["operation_id"],
        "state": done.get("state"),
        "error_class": done.get("error_class"),
        "diagnostic": done.get("diagnostic"),
    }
    print("POWER_OP", json.dumps(rec, sort_keys=True, default=str), flush=True)
    return rec


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_1c7f_power_recheck.py --exact-installed-lab")
    if INVENTORY.exists():
        raise SystemExit(f"inventory already exists: {INVENTORY}")
    pin()
    token = token_from_receipt(RECEIPT)
    evidence: dict = {"stamp": STAMP, "steps": []}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        tools = client.all_tools()
        for needed in ("box_create", "box_start", "box_stop", "endpoint_forward_create", "endpoint_forward_delete"):
            if needed not in tools:
                raise SystemExit(f"inner MCP missing {needed}")
        if listed_boxes(client).get(NAME):
            raise SystemExit(f"fixture already exists: {NAME}")
        created = succeed(
            client,
            "box_create",
            {
                "name": NAME,
                "image": IMAGE,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "boot.autostart": False,
                "internet": False,
                "start": True,
            },
            f"pr333-1c7f-pwr-create-{STAMP}",
        )
        box_id = created.get("box_uuid") or created.get("box_id") or (created.get("resources") or [{}])[0].get("id")
        if not box_id:
            box = listed_boxes(client)[NAME]
            box_id = box.get("box_id") or box.get("box_uuid")
        if not box_id:
            raise SystemExit("create missing box id")
        evidence["box_id"] = box_id
        evidence["create"] = created["operation_id"]
        ready = succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec", "ipv4"]},
            f"pr333-1c7f-pwr-ready-{STAMP}",
        )
        evidence["ready"] = ready["operation_id"]
        autostart = subprocess.check_output(
            ["incus", "--project", PROJECT, "config", "get", NAME, "boot.autostart"],
            text=True,
        ).strip()
        if autostart.lower() != "false":
            raise SystemExit("autostart was not disabled")
        forwards = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
        if forwards:
            raise SystemExit(f"unexpected forwards before power: {forwards!r}")

        stop1 = succeed(client, "box_stop", {"box_id": box_id, "timeout_seconds": 30}, f"pr333-1c7f-pwr-stop1-{STAMP}")
        if native_status(NAME).lower() != "stopped":
            raise SystemExit("no-claims stop left the Box running")
        evidence["stop_noclaims"] = stop1["operation_id"]

        start1 = succeed(client, "box_start", {"box_id": box_id}, f"pr333-1c7f-pwr-start1-{STAMP}")
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec"]},
            f"pr333-1c7f-pwr-startready-{STAMP}",
        )
        if native_status(NAME).lower() != "running":
            raise SystemExit("no-claims start left the Box stopped")
        evidence["start_noclaims"] = start1["operation_id"]

        restart1 = succeed(
            client,
            "box_start",
            {"box_id": box_id, "mode": "restart"},
            f"pr333-1c7f-pwr-restart1-{STAMP}",
        )
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec"]},
            f"pr333-1c7f-pwr-restartready-{STAMP}",
        )
        if native_status(NAME).lower() != "running":
            raise SystemExit("no-claims restart left the Box stopped")
        evidence["restart_noclaims"] = restart1["operation_id"]
        print("POWER_NOCLAIMS=PASS", flush=True)

        evidence["http"] = start_http(client, box_id, f"pr333-1c7f-pwr-http-{STAMP}")
        fwd = succeed(
            client,
            "endpoint_forward_create",
            {
                "box_id": box_id,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": LISTEN},
                    "connect": {"type": "tcp", "port": GUEST},
                },
            },
            f"pr333-1c7f-pwr-fwd-{STAMP}",
        )
        evidence["forward_create"] = fwd["operation_id"]
        rows = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
        if len(rows) != 1 or rows[0].get("state") != "CONFIRMED":
            raise SystemExit(f"Forward not confirmed: {rows!r}")
        forward_id = rows[0]["forward_id"]
        evidence["forward_id"] = forward_id
        body = http_marker()
        if MARKER not in body:
            raise SystemExit(f"unexpected HTTP body {body!r}")
        print("POWER_HTTP", body.strip(), flush=True)

        before_status = native_status(NAME)
        before_ops = native_ops(NAME)
        restart_live = attempt(
            client,
            "box_start",
            {"box_id": box_id, "mode": "restart"},
            f"pr333-1c7f-pwr-restart-live-{STAMP}",
        )
        after_status = native_status(NAME)
        after_ops = native_ops(NAME)
        evidence["restart_live"] = restart_live
        evidence["restart_live_native"] = {
            "before": before_status,
            "after": after_status,
            "ops_before": before_ops,
            "ops_after": after_ops,
        }
        diag = json.dumps(restart_live, sort_keys=True, default=str)
        code = ((restart_live.get("diagnostic") or {}).get("code") if isinstance(restart_live.get("diagnostic"), dict) else None)
        if restart_live.get("admitted") or (code != "DEPENDENCY_REVIEW_REQUIRED" and "DEPENDENCY_REVIEW_REQUIRED" not in diag):
            raise SystemExit("live Forward restart was not refused with DEPENDENCY_REVIEW_REQUIRED")
        if after_status.lower() != "running" or before_status.lower() != "running":
            raise SystemExit("refused restart changed native power")
        if after_ops != before_ops:
            raise SystemExit("refused restart dispatched a native power operation")
        print("POWER_RESTART_LIVE_FORWARD=PASS", flush=True)

        stop_fwd = succeed(
            client,
            "box_stop",
            {"box_id": box_id, "timeout_seconds": 30},
            f"pr333-1c7f-pwr-stop-fwd-{STAMP}",
        )
        if native_status(NAME).lower() != "stopped":
            raise SystemExit("retained Forward stop left the Box running")
        retained = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
        if len(retained) != 1 or retained[0].get("forward_id") != forward_id or retained[0].get("state") != "CONFIRMED":
            raise SystemExit(f"Forward not retained after stop: {retained!r}")
        evidence["stop_retained_forward"] = stop_fwd["operation_id"]

        start_fwd = succeed(client, "box_start", {"box_id": box_id}, f"pr333-1c7f-pwr-start-fwd-{STAMP}")
        succeed(
            client,
            "box_wait_ready",
            {"box_id": box_id, "timeout_seconds": 180, "checks": ["running", "exec"]},
            f"pr333-1c7f-pwr-startfwdready-{STAMP}",
        )
        evidence["http_restart"] = start_http(client, box_id, f"pr333-1c7f-pwr-http2-{STAMP}")
        body2 = http_marker()
        if MARKER not in body2:
            raise SystemExit(f"unexpected HTTP body after retained start {body2!r}")
        evidence["start_retained_forward"] = start_fwd["operation_id"]
        print("POWER_RETAINED_FORWARD_STOP_START=PASS", flush=True)

        deleted = succeed(
            client,
            "endpoint_forward_delete",
            {"forward_id": forward_id},
            f"pr333-1c7f-pwr-fwddel-{STAMP}",
        )
        leftover = client.call("endpoint_forward_list", {"box_id": box_id}).structured.get("forwards") or []
        if leftover:
            raise SystemExit(f"Forward remained after delete: {leftover!r}")
        evidence["forward_delete"] = deleted["operation_id"]

        stop2 = succeed(client, "box_stop", {"box_id": box_id, "timeout_seconds": 30}, f"pr333-1c7f-pwr-stop2-{STAMP}")
        if native_status(NAME).lower() != "stopped":
            raise SystemExit("post-Forward no-claims stop left the Box running")
        evidence["stop_after_delete"] = stop2["operation_id"]
        print("POWER_STOP_NOCLAIMS_AFTER_DELETE=PASS", flush=True)

    INVENTORY.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    os.chmod(INVENTORY, 0o600)
    print("PR333_1C7F_POWER_RECHECK=PASS", flush=True)


if __name__ == "__main__":
    main()
