"""Representative installed Create/Delete overlap under active Shares."""
import json
import os

from mcp_acceptance import LocalLease, status_identity
from mcp_testkit import LoopbackMCP, MCPToolError
from host_shares_lifecycle_check import (
    ROOT, SHARES, NAMES, RETAINED, COMMIT, SHA, Operations,
    require, inventory, instance, fixture, wait_read, check_device,
)


def main():
    os.umask(0o077)
    prior = json.loads((ROOT / "lifecycle.json").read_text())
    expected = {**RETAINED, NAMES[0]: prior["a"], NAMES[1]: prior["b"]}
    require(os.geteuid() == 0 and inventory() == expected, "EXACT_LIFECYCLE_FIXTURE_REQUIRED")
    root = ROOT / "concurrent"
    root.mkdir()
    lease = LocalLease(root)
    ok = False
    try:
        token = lease.acquire()
        with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as client:
            status = status_identity(client.host_status())
            require(status["commit"] == COMMIT and status["binary_sha256"] == SHA
                    and status["owned"] == len(expected), "BUILD_MISMATCH")
            ops = Operations(client, root, "pr293-p46-concurrent")
            name, other = "pr293-p46-race", "pr293-p46-race-new"
            uuid = ops.create(name, "create")
            source,target = fixture(name, uuid, "race-source")
            ops.op("box_stop", "stop", box_id=uuid)
            delete = ops.admit("box_delete", "delete", box_id=uuid)
            args = dict(name=other, cpu=1, memory_mib=256, disk_gib=2, internet=False, start=True)
            busy = False
            try:
                new = ops.admit("box_create", "parallel-create", **args)
            except MCPToolError as exc:
                d = exc.diagnostic
                require(d.get("code") == "RESOURCE_BUSY" and d.get("admission") == "NOT_ADMITTED"
                        and d.get("next_action", {}).get("operation_id") == delete,
                        "UNEXPECTED_ADMISSION_REFUSAL")
                (root / "busy.json").write_text(json.dumps(d))
                busy = True
            ops.settle(delete, "delete")
            if busy:
                # Normal documented continuation after the original settled.
                new = ops.admit("box_create", "parallel-create", **args)
            created = ops.settle(new, "parallel-create")
            new_uuid = instance(other)["config"]["volatile.uuid"]
            require(created.get("box_id", created.get("box_uuid")) == new_uuid and new_uuid != uuid,
                    "NEW_IDENTITY_UNVERIFIED")
            ops.op("box_wait_ready", "ready", box_id=new_uuid)
            check_device(other, new_uuid)
            require(inventory() == {**expected, other:new_uuid} and not (SHARES / "views" / uuid).exists(),
                    "GENERATION_INVENTORY_CHANGED")
            require((source / "marker").read_text() == "race-source" and
                    (target / "marker").read_text() == "race-source", "SOURCE_CHANGED")
            require(not list((SHARES / "input" / new_uuid).iterdir()), "INHERITED_INPUT")
            wait_read(other, new_uuid, "bind/marker", None)
            wait_read(NAMES[0], prior["a"], "plain", "new-a")
            wait_read(NAMES[1], prior["b"], "bind/marker", "b-during-stop")
            result = {"result":"PASS","admission":"SERIALIZED_BUSY" if busy else "BOTH_ADMITTED",
                      "retired":uuid,"new":new_uuid,"name":other}
            (ROOT / "concurrent.json").write_text(json.dumps(result))
            print(json.dumps(result, sort_keys=True), flush=True)
            ok = True
    finally:
        revoked = lease.release()
        print("credential=" + revoked)
    require(ok and revoked == "REVOKED", "CONCURRENT_ACCEPTANCE_FAILED")


if __name__ == "__main__":
    main()
