#!/usr/bin/env python3
"""PR #333 A12 create/start/grant/revoke timings for 2 Boxes.

Records one cold sample and five warm cycles. Does not claim SDK call
counts without an independent trace.
"""
from __future__ import annotations

import os
import statistics
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402

IMAGE = "local:boxweave-ubuntu-24.04"


def timed(label: str, fn):
    start = time.monotonic()
    result = fn()
    elapsed = time.monotonic() - start
    print(f"A12_SAMPLE {label} {elapsed:.3f}s", flush=True)
    return result, elapsed


def stop_and_delete(client: LoopbackMCP, box: dict | str, key: str) -> None:
    if isinstance(box, dict):
        box_id = box["box_id"]
        state = str(box.get("native_state") or box.get("state") or "").lower()
        if state != "stopped":
            op(client, "box_stop", {"box_id": box_id}, f"{key}-stop")
    else:
        box_id = box
        op(client, "box_stop", {"box_id": box_id}, f"{key}-stop")
    op(client, "box_delete", {"box_id": box_id}, f"{key}-del")


def create_pair(client: LoopbackMCP, prefix: str, cycle: str) -> tuple[str, str]:
    ids = []
    for suffix in ("a", "b"):
        name = f"{prefix}-{suffix}"
        existing = listed_boxes(client).get(name)
        if existing:
            stop_and_delete(client, existing, f"pr333-a12-cleanold-{prefix}-{suffix}-{cycle}")
        created = op(
            client,
            "box_create",
            {
                "name": name,
                "cpu": 1,
                "memory_mib": 512,
                "disk_gib": 4,
                "image": IMAGE,
                "internet": False,
                "start": False,
            },
            f"pr333-a12-create-{prefix}-{suffix}-{cycle}",
        )
        ids.append(created.get("box_uuid") or created.get("box_id"))
    return ids[0], ids[1]


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a12_timing.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    samples = {k: [] for k in ("create", "start", "grant", "revoke")}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        for i, cycle in enumerate(["cold", "w1", "w2", "w3", "w4", "w5"]):
            prefix = "pr333-a12"
            _, create_s = timed(
                f"create-{cycle}",
                lambda c=cycle: create_pair(client, prefix, c),
            )
            boxes = listed_boxes(client)
            a = boxes[f"{prefix}-a"]["box_id"]
            b = boxes[f"{prefix}-b"]["box_id"]
            def start_pair(a=a, b=b, c=cycle):
                op(client, "box_start", {"box_id": a}, f"pr333-a12-start-a-{c}")
                op(client, "box_start", {"box_id": b}, f"pr333-a12-start-b-{c}")
            _, start_s = timed(f"start-{cycle}", start_pair)
            _, grant_s = timed(
                f"grant-{cycle}",
                lambda a=a, b=b, c=cycle: op(
                    client,
                    "box_peer_set",
                    {"source_box_id": a, "target_box_id": b, "allow": True},
                    f"pr333-a12-grant-{c}",
                ),
            )
            _, revoke_s = timed(
                f"revoke-{cycle}",
                lambda a=a, b=b, c=cycle: op(
                    client,
                    "box_peer_set",
                    {"source_box_id": a, "target_box_id": b, "allow": False},
                    f"pr333-a12-revoke-{c}",
                ),
            )
            samples["create"].append(create_s)
            samples["start"].append(start_s)
            samples["grant"].append(grant_s)
            samples["revoke"].append(revoke_s)
            stop_and_delete(client, a, f"pr333-a12-clean-a-{cycle}")
            stop_and_delete(client, b, f"pr333-a12-clean-b-{cycle}")
            print(f"A12_CYCLE {cycle} done warm_index={i}", flush=True)
    for key, values in samples.items():
        warm = values[1:]
        print(
            f"A12_{key.upper()} cold={values[0]:.3f}s warm_n={len(warm)} "
            f"median={statistics.median(warm):.3f}s min={min(warm):.3f}s max={max(warm):.3f}s",
            flush=True,
        )
    print("PR333_A12_TIMING=PASS boxes=2 sdk_trace=UNAVAILABLE", flush=True)


if __name__ == "__main__":
    main()
