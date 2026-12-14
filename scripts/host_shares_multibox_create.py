"""Create two retained disposable Boxes through the exact fresh controller.

Uses the standard task-bounded local MCP lease; retains original receipts.
No native device or Project mutations outside the supported BW workflow.
"""
import argparse
import json
from pathlib import Path
import os
import sys

from mcp_acceptance import LocalLease, status_identity
from mcp_testkit import LoopbackMCP
from mcp_operation import observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--receipts", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    args.receipts.mkdir(mode=0o700)
    lease = LocalLease(args.receipts)
    results = []
    ok = False
    try:
        token = lease.acquire()
        with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as client:
            for index, name in enumerate(("pr293-p42-a", "pr293-p42-b")):
                identity = status_identity(client.host_status())
                if (identity["project"], identity["commit"], identity["binary_sha256"],
                    identity["owned"], identity["pending_creates"]) != (
                        "user-1001", args.commit, args.sha256, index, 0):
                    raise ValueError("fresh installed identity mismatch")
                created = client.call("box_create", {
                    "name": name, "cpu": 1, "memory_mib": 512, "disk_gib": 4,
                    "start": True, "internet": True,
                    "idempotency_key": name + "-create-v1",
                }).structured
                original = created["operation_id"]
                result = {"name": name, "create_operation": original}
                results.append(result)
                (args.receipts / (name + "-create.json")).write_text(json.dumps(result))
                for reply in observations(client, original, seconds=190):
                    op = reply["operation"]
                if op["state"] != "SUCCEEDED":
                    raise ValueError("create not proven successful")
                uuid = op["box_id"]
                result["uuid"] = uuid
                listed = client.call("box_list", {"box_ids": [uuid]}).structured["boxes"]
                if len(listed) != 1 or listed[0]["name"] != name or listed[0]["box_id"] != uuid:
                    raise ValueError("created identity mismatch")
                ready = client.call("box_wait_ready", {
                    "box_id": uuid, "checks": ["running", "exec"], "timeout_seconds": 60,
                    "idempotency_key": name + "-ready-v1",
                }).structured
                result["ready_operation"] = ready["operation_id"]
                for reply in observations(client, ready["operation_id"], seconds=75):
                    op = reply["operation"]
                if op["state"] != "SUCCEEDED" or not reply.get("readiness", {}).get("ready"):
                    raise ValueError("readiness unverified")
                result["ready"] = True
                print(json.dumps(result, sort_keys=True), flush=True)
            ok = True
    finally:
        revoked = lease.release()
        result = {"boxes": results, "credential": revoked, "result": "PASS" if ok and revoked == "REVOKED" else "FAIL"}
        (args.receipts / "result.json").write_text(json.dumps(result, sort_keys=True))
        print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if ok and revoked == "REVOKED" else 1


if __name__ == "__main__":
    sys.exit(main())
