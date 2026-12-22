#!/usr/bin/env python3
"""PR #333 A12 create/start/grant/revoke timings for 8 Boxes.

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
from pr333_a12_timing import IMAGE, stop_and_delete, timed  # noqa: E402

COUNT = 8
PREFIX = "pr333-a12e"


def names() -> list[str]:
    return [f"{PREFIX}-{i}" for i in range(COUNT)]


def create_set(client: LoopbackMCP, cycle: str) -> None:
    for name in names():
        existing = listed_boxes(client).get(name)
        if existing:
            stop_and_delete(client, existing, f"pr333-a12e-cleanold-{name}-{cycle}")
        op(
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
            f"pr333-a12e-create-{name}-{cycle}",
        )


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-installed-lab"]:
        raise SystemExit("usage: pr333_a12_timing_8.py --exact-installed-lab")
    token = token_from_receipt(RECEIPT)
    samples = {k: [] for k in ("create", "start", "grant", "revoke")}
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        for i, cycle in enumerate(["cold", "w1", "w2", "w3", "w4", "w5"]):
            _, create_s = timed(f"create8-{cycle}", lambda c=cycle: create_set(client, c))
            boxes = listed_boxes(client)
            ids = [boxes[name]["box_id"] for name in names()]

            def start_all(ids=ids, c=cycle):
                for idx, box_id in enumerate(ids):
                    op(client, "box_start", {"box_id": box_id}, f"pr333-a12e-start-{idx}-{c}")

            _, start_s = timed(f"start8-{cycle}", start_all)

            def grant_chain(ids=ids, c=cycle):
                for idx in range(COUNT - 1):
                    op(
                        client,
                        "box_peer_set",
                        {"source_box_id": ids[idx], "target_box_id": ids[idx + 1], "allow": True},
                        f"pr333-a12e-grant-{idx}-{c}",
                    )

            _, grant_s = timed(f"grant8-{cycle}", grant_chain)

            def revoke_chain(ids=ids, c=cycle):
                for idx in range(COUNT - 1):
                    op(
                        client,
                        "box_peer_set",
                        {"source_box_id": ids[idx], "target_box_id": ids[idx + 1], "allow": False},
                        f"pr333-a12e-revoke-{idx}-{c}",
                    )

            _, revoke_s = timed(f"revoke8-{cycle}", revoke_chain)
            samples["create"].append(create_s)
            samples["start"].append(start_s)
            samples["grant"].append(grant_s)
            samples["revoke"].append(revoke_s)
            for idx, box_id in enumerate(ids):
                stop_and_delete(client, box_id, f"pr333-a12e-clean-{idx}-{cycle}")
            print(f"A12E_CYCLE {cycle} done warm_index={i}", flush=True)
    for key, values in samples.items():
        warm = values[1:]
        print(
            f"A12E_{key.upper()} cold={values[0]:.3f}s warm_n={len(warm)} "
            f"median={statistics.median(warm):.3f}s min={min(warm):.3f}s max={max(warm):.3f}s",
            flush=True,
        )
    print("PR333_A12_TIMING8=PASS boxes=8 sdk_trace=UNAVAILABLE", flush=True)


if __name__ == "__main__":
    main()
