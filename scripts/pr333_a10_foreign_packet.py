#!/usr/bin/env python3
"""PR #333 A10 nested foreign-Project packet isolation on an installed L1.

Creates one native default-Project guest beside an owned L2 guest, then
requires gateway positives and bidirectional IPv4 denial. Optional second
argument `churn` rechecks after the owned guest was stopped and started.
Does not use the parent Incus socket. Does not print tokens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

OWNED_PROJECT = "user-1001"
FOREIGN_PROJECT = "default"
FOREIGN = "pr333-a10-foreign"
OWNED = os.environ.get("PR333_A10_OWNED", "pr333-a10-g1")
STATE = Path("/root/pr333/a10-foreign-state.json")
IMAGE_ALIAS = "boxweave-ubuntu-24.04"


def run(*args: str, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if check and proc.returncode:
        raise SystemExit("native command failed: " + " ".join(args[:6]) + " / " + proc.stderr[:260])
    return proc


def ipv4(name: str, project: str) -> str:
    out = run("incus", "--project", project, "list", name, "--format", "csv", "-c", "4").stdout.strip()
    token = out.split()[0] if out else ""
    if not token or ":" in token:
        raise SystemExit(f"no ipv4 for {project}/{name}: {out!r}")
    return token


def gateway(project: str) -> str:
    net = "incusbr-1001" if project == OWNED_PROJECT else "incusbr0"
    value = run("incus", "network", "get", net, "ipv4.address").stdout.strip()
    if not value or value in ("none", "auto"):
        raise SystemExit(f"missing gateway for {net}")
    return value.split("/")[0]


def guest_ping(name: str, project: str, dest: str) -> subprocess.CompletedProcess[str]:
    return run(
        "incus",
        "exec",
        name,
        "--project",
        project,
        "--",
        "ping",
        "-4",
        "-n",
        "-c",
        "2",
        "-W",
        "2",
        dest,
        check=False,
        timeout=20,
    )


def ensure_tools(name: str, project: str) -> None:
    probe = run(
        "incus",
        "exec",
        name,
        "--project",
        project,
        "--",
        "bash",
        "-lc",
        "command -v ping >/dev/null",
        check=False,
        timeout=30,
    )
    if probe.returncode == 0:
        return
    run(
        "incus",
        "exec",
        name,
        "--project",
        project,
        "--",
        "bash",
        "-lc",
        "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends iputils-ping >/dev/null",
        timeout=180,
    )


def socket_scope() -> None:
    mounts = Path("/proc/self/mountinfo").read_text()
    for line in mounts.splitlines():
        fields = line.split()
        if fields[4] in (
            "/var/lib/incus/unix.socket.user",
            "/run/incus/unix.socket",
        ):
            raise SystemExit("parent Incus socket bind-mounted: " + line)
    denied = run("runuser", "-u", "boxweave", "--", "incus", "project", "show", "default", check=False)
    if denied.returncode == 0:
        raise SystemExit("nested service can read foreign default Project")
    print("A10_SOCKET_SCOPE=PASS", flush=True)


def wait_ipv4(name: str, project: str) -> str:
    for _ in range(60):
        try:
            return ipv4(name, project)
        except SystemExit:
            time.sleep(2)
    raise SystemExit(f"{project}/{name} did not acquire IPv4")


def ensure_foreign() -> None:
    existing = run("incus", "list", "--project", FOREIGN_PROJECT, "-f", "csv", "-c", "n").stdout.strip()
    if existing and existing != FOREIGN:
        raise SystemExit(f"unexpected default-project instances: {existing!r}")
    if existing == FOREIGN:
        print("A10_FOREIGN_REUSE", FOREIGN, flush=True)
        return
    images = run("incus", "image", "list", "--project", FOREIGN_PROJECT, "-f", "csv", "-c", "l").stdout
    if IMAGE_ALIAS not in images:
        fingerprint = run(
            "incus",
            "image",
            "info",
            IMAGE_ALIAS,
            "--project",
            OWNED_PROJECT,
        ).stdout
        fp = ""
        for line in fingerprint.splitlines():
            if line.startswith("Fingerprint:"):
                fp = line.split(":", 1)[1].strip()
        if len(fp) != 64:
            raise SystemExit("owned image fingerprint missing")
        run(
            "incus",
            "image",
            "copy",
            fp,
            "local:",
            "--project",
            OWNED_PROJECT,
            "--target-project",
            FOREIGN_PROJECT,
            timeout=180,
        )
        run("incus", "image", "alias", "create", IMAGE_ALIAS, fp, "--project", FOREIGN_PROJECT)
    run("incus", "launch", IMAGE_ALIAS, FOREIGN, "--project", FOREIGN_PROJECT, timeout=180)
    print("A10_FOREIGN_LAUNCH", FOREIGN, flush=True)


def packets() -> dict:
    owned4 = wait_ipv4(OWNED, OWNED_PROJECT)
    foreign4 = wait_ipv4(FOREIGN, FOREIGN_PROJECT)
    print("A10_FOREIGN_ADDR owned", owned4, "foreign", foreign4, flush=True)
    for name, project in ((OWNED, OWNED_PROJECT), (FOREIGN, FOREIGN_PROJECT)):
        pos = guest_ping(name, project, gateway(project))
        print("A10_GATEWAY", name, pos.returncode, flush=True)
        if pos.returncode != 0:
            raise SystemExit(f"positive gateway control failed for {project}/{name}")
    for name, project, dest in (
        (OWNED, OWNED_PROJECT, foreign4),
        (FOREIGN, FOREIGN_PROJECT, owned4),
    ):
        neg = guest_ping(name, project, dest)
        print("A10_CROSS", name, dest, neg.returncode, neg.stdout.replace("\n", " | "), flush=True)
        if neg.returncode == 0:
            raise SystemExit(f"cross-project packet got through from {project}/{name}")
        if "2 packets transmitted" not in neg.stdout:
            raise SystemExit(f"cross-project probe incomplete from {project}/{name}")
    owned_uuid = run("incus", "config", "get", OWNED, "volatile.uuid", "--project", OWNED_PROJECT).stdout.strip()
    foreign_uuid = run("incus", "config", "get", FOREIGN, "volatile.uuid", "--project", FOREIGN_PROJECT).stdout.strip()
    if owned_uuid == foreign_uuid:
        raise SystemExit("owned and foreign UUID collided")
    return {
        "owned": OWNED,
        "owned_uuid": owned_uuid,
        "owned_ipv4": owned4,
        "foreign": FOREIGN,
        "foreign_uuid": foreign_uuid,
        "foreign_ipv4": foreign4,
    }


def setup() -> None:
    if os.geteuid() != 0:
        raise SystemExit("root required")
    socket_scope()
    if run("incus", "info", OWNED, "--project", OWNED_PROJECT, check=False).returncode:
        raise SystemExit(f"owned guest {OWNED} missing")
    ensure_foreign()
    wait_ipv4(FOREIGN, FOREIGN_PROJECT)
    ensure_tools(OWNED, OWNED_PROJECT)
    ensure_tools(FOREIGN, FOREIGN_PROJECT)
    evidence = packets()
    STATE.write_text(json.dumps({"state": "VERIFIED_SETUP", "evidence": evidence}, indent=2) + "\n")
    print("PR333_A10_FOREIGN_PACKET=PASS", flush=True)


def churn() -> None:
    if not STATE.exists():
        raise SystemExit("foreign fixture missing")
    state = json.loads(STATE.read_text())
    if state.get("state") != "VERIFIED_SETUP":
        raise SystemExit("foreign fixture not verified")
    evidence = packets()
    if evidence["owned_uuid"] != state["evidence"]["owned_uuid"]:
        raise SystemExit("owned UUID changed across churn")
    if evidence["foreign_uuid"] != state["evidence"]["foreign_uuid"]:
        raise SystemExit("foreign UUID changed across churn")
    print("PR333_A10_FOREIGN_PACKET_CHURN=PASS", flush=True)


def cleanup() -> None:
    if not STATE.exists():
        raise SystemExit("foreign fixture missing")
    state = json.loads(STATE.read_text())
    if state.get("state") != "VERIFIED_SETUP":
        raise SystemExit("unsafe/unverified fixture: cleanup blocked")
    current = run("incus", "config", "get", FOREIGN, "volatile.uuid", "--project", FOREIGN_PROJECT).stdout.strip()
    if current != state["evidence"]["foreign_uuid"]:
        raise SystemExit("foreign UUID mismatch; cleanup blocked")
    run("incus", "stop", FOREIGN, "--project", FOREIGN_PROJECT, timeout=100)
    run("incus", "delete", FOREIGN, "--project", FOREIGN_PROJECT, timeout=100)
    leftover = run("incus", "list", "--project", FOREIGN_PROJECT, "-f", "csv", "-c", "n").stdout.strip()
    if leftover:
        raise SystemExit(f"foreign guest leaked: {leftover}")
    state["state"] = "CLEANED"
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    print("PR333_A10_FOREIGN_CLEANUP=PASS", flush=True)


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("setup", "churn", "cleanup"):
        raise SystemExit("usage: pr333_a10_foreign_packet.py setup|churn|cleanup")
    {"setup": setup, "churn": churn, "cleanup": cleanup}[sys.argv[1]]()


if __name__ == "__main__":
    main()
