#!/usr/bin/env python3
"""PR #333 A12 one create/start/grant/revoke cycle.

Runs exactly one cycle so a nested Exec stays inside the 900s observation
window. COUNT is 2 or 8. CYCLE is cold or w1..w5.

Cold cycles create Boxes. Warm cycles reuse the same names when they
already exist, because retained directional grants including REVOKED
are capped at 32 and deleting Boxes does not free those rows. Same
incarnation regrant reuses the retained row. Boxes are stopped at the
end of the cycle and kept for the next warm sample. Does not claim SDK
call counts without an independent trace.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, "/root/pr333")
sys.path.insert(0, "/root/pr333/src/scripts")
from mcp_testkit import LoopbackMCP, token_from_receipt  # noqa: E402
from pr333_a2_isolation_v4 import RECEIPT, listed_boxes, op  # noqa: E402
from pr333_a12_timing import IMAGE  # noqa: E402

ALLOWED_CYCLES = {"cold", "w1", "w2", "w3", "w4", "w5"}


def names(prefix: str, count: int) -> list[str]:
    if count == 2:
        return [f"{prefix}-a", f"{prefix}-b"]
    return [f"{prefix}-{i}" for i in range(count)]


def timed(label: str, fn):
    start = time.monotonic()
    result = fn()
    elapsed = time.monotonic() - start
    print(f"A12_SAMPLE {label} {elapsed:.3f}s", flush=True)
    return result, elapsed


def create_missing(client: LoopbackMCP, prefix: str, count: int, run: str) -> str:
    boxes = listed_boxes(client)
    wanted = names(prefix, count)
    present = [name for name in wanted if name in boxes]
    if present and len(present) != count:
        raise SystemExit(f"partial leftover set {present}")
    if len(present) == count:
        print(f"A12_REUSE boxes={count} run={run}", flush=True)
        return "reuse"
    for name in wanted:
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
            f"pr333-a12c-create-{name}-{run}",
        )
    return "create"


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) not in (5, 6) or sys.argv[1] != "--exact-installed-lab":
        raise SystemExit(
            "usage: pr333_a12_timing_cycle.py --exact-installed-lab COUNT CYCLE PREFIX [RUN]"
        )
    count = int(sys.argv[2])
    cycle = sys.argv[3]
    prefix = sys.argv[4]
    run = sys.argv[5] if len(sys.argv) == 6 else cycle
    if not run.replace("-", "").isalnum() or len(run) > 32:
        raise SystemExit("RUN must be a short alphanumeric token")
    if count not in (2, 8):
        raise SystemExit("COUNT must be 2 or 8")
    if cycle not in ALLOWED_CYCLES:
        raise SystemExit("CYCLE must be cold or w1..w5")
    if not prefix.startswith("pr333-a12"):
        raise SystemExit("PREFIX must start with pr333-a12")
    token = token_from_receipt(RECEIPT)
    with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
        _, create_s = timed(
            f"create{count}-{cycle}",
            lambda: create_missing(client, prefix, count, run),
        )
        boxes = listed_boxes(client)
        ids = [boxes[name]["box_id"] for name in names(prefix, count)]

        def start_all() -> None:
            current = listed_boxes(client)
            for idx, name in enumerate(names(prefix, count)):
                state = str(current[name].get("native_state") or current[name].get("state") or "").lower()
                if state != "running":
                    op(client, "box_start", {"box_id": ids[idx]}, f"pr333-a12c-start-{prefix}-{idx}-{run}")

        _, start_s = timed(f"start{count}-{cycle}", start_all)

        def grant_chain() -> None:
            for idx in range(count - 1):
                op(
                    client,
                    "box_peer_set",
                    {
                        "source_box_id": ids[idx],
                        "target_box_id": ids[idx + 1],
                        "allow": True,
                    },
                    f"pr333-a12c-grant-{prefix}-{idx}-{run}",
                )

        _, grant_s = timed(f"grant{count}-{cycle}", grant_chain)

        def revoke_chain() -> None:
            for idx in range(count - 1):
                op(
                    client,
                    "box_peer_set",
                    {
                        "source_box_id": ids[idx],
                        "target_box_id": ids[idx + 1],
                        "allow": False,
                    },
                    f"pr333-a12c-revoke-{prefix}-{idx}-{run}",
                )

        _, revoke_s = timed(f"revoke{count}-{cycle}", revoke_chain)
        for idx, box_id in enumerate(ids):
            op(client, "box_stop", {"box_id": box_id}, f"pr333-a12c-stop-{prefix}-{idx}-{run}")
        print(
            f"PR333_A12_CYCLE=PASS boxes={count} cycle={cycle} "
            f"create={create_s:.3f}s start={start_s:.3f}s "
            f"grant={grant_s:.3f}s revoke={revoke_s:.3f}s sdk_trace=UNAVAILABLE",
            flush=True,
        )


if __name__ == "__main__":
    main()
