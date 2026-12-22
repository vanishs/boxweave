#!/usr/bin/env python3
"""PR #333 A11 compare installed CLI, MCP discovery and operator docs on d1f5cb76.

Read-only. Records build-info, doctor summary, host_status, tools/list
descriptions, and required operator phrases. Does not repair, print tokens
or change the LAN record. Pins the d1f5cb76 candidate.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a6.receipt")
PROJECT = "user-1001"
RECORD = Path("/var/lib/boxweave/scoped/lan-boundary.json")
LEDGER = Path("/var/lib/boxweave/state/ledger.sqlite")
EXPECT_SHA = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
EXPECT_COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def sha256(path: Path) -> str:
    return subprocess.check_output(["sha256sum", str(path)], text=True).split()[0]


def pin() -> dict:
    sha = sha256(Path("/usr/local/bin/boxweave"))
    info = json.loads(subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True))
    print("A11_PIN", sha, info.get("commit"), info.get("version"), flush=True)
    if sha != EXPECT_SHA or info.get("commit") != EXPECT_COMMIT:
        raise SystemExit("installed binary is not the pinned d1f5cb76 candidate")
    return info


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_d1f5_a11_cli_mcp.py --exact-installed-lab")
    before = (sha256(RECORD), sha256(LEDGER))
    info = pin()
    print("A11_BUILD", json.dumps(info, sort_keys=True), flush=True)
    if info.get("lan_protocol") != "scoped-lan-v1":
        raise SystemExit("installed binary missing scoped-lan-v1")
    help_text = subprocess.check_output(["/usr/local/bin/boxweave", "doctor", "--help"], text=True, stderr=subprocess.STDOUT)
    print("A11_DOCTOR_HELP", help_text.replace("\n", " | ")[:800], flush=True)
    doctor = subprocess.run(
        ["/usr/local/bin/boxweave", "doctor", "--summary", "-project", PROJECT],
        check=False,
        text=True,
        capture_output=True,
    )
    print("A11_DOCTOR_RC", doctor.returncode, flush=True)
    doctor_text = (doctor.stdout or "") + (doctor.stderr or "")
    if any(token in doctor_text.lower() for token in ("begin rsa private", "begin openssh private", "password=")):
        raise SystemExit("doctor output contained credential-like material")
    print("A11_DOCTOR_HAS_LAN_UNVERIFIED", "LAN_BOUNDARY_UNVERIFIED" in doctor_text, flush=True)
    if not RECEIPT.is_file():
        raise SystemExit("a6 receipt missing")
    token = token_from_receipt(str(RECEIPT))
    with LoopbackMCP(token=token, allow_mutations=False, timeout=60) as client:
        status = client.call("host_status", {}).structured
        tools = client.all_tools()
    print("A11_HOST_STATUS_VERSION", status.get("version"), status.get("commit"), flush=True)
    print("A11_HOST_STATUS_PEER_MODE", status.get("peer_mode"), flush=True)
    print("A11_HOST_STATUS_READY", status.get("ready"), status.get("mcp_ready"), flush=True)
    host_desc = tools["host_status"].get("description") or ""
    peer_desc = tools["box_peer_set"].get("description") or ""
    start_desc = tools["box_start"].get("description") or ""
    print("A11_MCP_HOST_STATUS", host_desc, flush=True)
    print("A11_MCP_PEER_SET", peer_desc, flush=True)
    print("A11_MCP_START", start_desc, flush=True)
    missing = []
    if "host_status" not in tools or "box_peer_set" not in tools:
        missing.append("required MCP tools")
    if "No foreign inventory" not in host_desc:
        missing.append("host_status foreign inventory phrase")
    if status.get("peer_mode") != "SCOPED_V2":
        missing.append("peer_mode SCOPED_V2")
    if status.get("commit") != info.get("commit"):
        missing.append("CLI/MCP commit mismatch")
    after = (sha256(RECORD), sha256(LEDGER))
    print("A11_HASH_BEFORE", before[0], before[1], flush=True)
    print("A11_HASH_AFTER", after[0], after[1], flush=True)
    if before != after:
        raise SystemExit("read-only A11 comparison changed LAN record or ledger")
    src = Path("/root/pr333/src")
    docs = {
        src / "docs/design/NETWORK.md": ("ordinary private LAN", "LAN_BOUNDARY_UNVERIFIED"),
        src / "docs/getting-started/MANUAL_INSTALL.md": ("--lan-uplink", "--lan-protected"),
        src / "docs/process/DOCTOR_RECOVER.md": ("host_status", "doctor --summary"),
        src / "docs/design/MCP_TOOLS.md": ("No foreign inventory",),
    }
    for path, phrases in docs.items():
        text = path.read_text()
        for phrase in phrases:
            print("A11_DOC", path.name, phrase, phrase in text, flush=True)
            if phrase not in text:
                missing.append(f"{path.name} missing {phrase}")
    if "LAN_BOUNDARY_UNVERIFIED" in doctor_text:
        missing.append("healthy doctor reported LAN_BOUNDARY_UNVERIFIED")
    if missing:
        raise SystemExit("A11 comparison gaps: " + ", ".join(missing))
    print("PR333_A11_CLI_MCP=PASS", flush=True)


if __name__ == "__main__":
    main()
