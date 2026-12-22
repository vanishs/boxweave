#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt

token = token_from_receipt(Path("/root/pr333/a9.receipt"))
with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
    reply = client.call(
        "endpoint_forward_delete",
        {
            "forward_id": "4f50963bdc4634420b7138510cbca013",
            "idempotency_key": "pr333-bb2f-a9r-fwd-delete-20261221d",
            "work_ref": "pr333-bb2f",
        },
    ).structured
    done = client.poll_operation(reply["operation_id"], seconds=120)
    print("DELETE", done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit("forward delete failed")
    stop = client.call(
        "box_stop",
        {
            "box_id": "d1e9ef82-24ab-40b3-a923-8c7e09b0ff36",
            "idempotency_key": "pr333-bb2f-a9r-fwd-stop-20261221d",
            "work_ref": "pr333-bb2f",
        },
    ).structured
    stopped = client.poll_operation(stop["operation_id"], seconds=120)
    print("STOP", stopped["operation_id"], stopped["state"], flush=True)
    if stopped["state"] != "SUCCEEDED":
        raise SystemExit("box stop failed")
    listed = client.call("endpoint_forward_list", {"box_id": "d1e9ef82-24ab-40b3-a923-8c7e09b0ff36"}).structured
    print("FORWARDS", listed.get("forwards"), flush=True)
    print("PR333_A9_FORWARD_CLEANUP=PASS", flush=True)
