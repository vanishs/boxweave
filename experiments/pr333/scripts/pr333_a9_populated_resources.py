#!/usr/bin/env python3
"""Seed Volume, Artifact, Forward and Shares data on a populated v1.7.1 lab."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402

RECEIPT = Path("/root/pr333/a9.receipt")
SEED = Path("/root/pr333/a9-seed.json")
OUT = Path("/root/pr333/a9-resources.json")


def op(client: LoopbackMCP, name: str, args: dict, key: str) -> dict:
    reply = client.call(name, dict(args, idempotency_key=key, work_ref="pr333-a9")).structured
    done = client.poll_operation(reply["operation_id"], seconds=240)
    print(name, done["operation_id"], done["state"], flush=True)
    if done["state"] != "SUCCEEDED":
        raise SystemExit(f"{name} original {done['operation_id']} state={done['state']}")
    merged = dict(done)
    merged.update({k: v for k, v in reply.items() if k not in merged or not merged[k]})
    return merged


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-v171-lab"]:
        raise SystemExit("usage: pr333_a9_populated_resources.py --exact-v171-lab")
    seed = json.loads(SEED.read_text())
    box_id = seed["boxes"]["pr333-a9-on"]
    token = token_from_receipt(RECEIPT)
    resources: dict = {}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        vol = op(
            client,
            "volume_apply",
            {"action": "create", "name": "pr333-a9-vol", "size_gib": 2},
            "pr333-a9-vol-create-20261220",
        )
        volume_id = vol.get("volume_id")
        if not volume_id:
            raise SystemExit(f"volume create missing id: {sorted(vol)}")
        op(
            client,
            "volume_apply",
            {
                "action": "file_create",
                "volume_id": volume_id,
                "file": {"path": "/keep.txt", "content_text": "pr333-a9-volume\n"},
            },
            "pr333-a9-vol-file-20261220",
        )
        resources["volume_id"] = volume_id

        art = op(
            client,
            "artifact_apply",
            {"action": "from_file", "source_box_id": box_id, "source_path": "/root/pr333-a9-data-pr333-a9-on"},
            "pr333-a9-artifact-20261220",
        )
        artifact_id = art.get("artifact_id")
        if not artifact_id:
            raise SystemExit(f"artifact missing id: {sorted(art)}")
        resources["artifact_id"] = artifact_id

        Path(f"/var/lib/boxweave/shares/input/{box_id}").mkdir(parents=True, exist_ok=True)
        share = Path(f"/var/lib/boxweave/shares/input/{box_id}/pr333-a9-share.txt")
        share.write_text("pr333-a9-share\n")
        resources["share_path"] = str(share)

        fwd = op(
            client,
            "endpoint_forward_create",
            {
                "box_id": box_id,
                "endpoints": {
                    "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18171},
                    "connect": {"type": "tcp", "address": "127.0.0.1", "port": 9},
                },
            },
            "pr333-a9-forward-20261220",
        )
        resources["forward"] = {
            k: fwd.get(k) for k in ("forward_id", "operation_id", "listen", "connect") if k in fwd or True
        }
        resources["forward_raw_keys"] = sorted(fwd)

    OUT.write_text(json.dumps(resources, indent=2, sort_keys=True) + "\n")
    print("A9_RESOURCES", json.dumps(resources, sort_keys=True), flush=True)
    print("PR333_A9_POPULATED_RESOURCES=PASS", flush=True)


if __name__ == "__main__":
    main()
