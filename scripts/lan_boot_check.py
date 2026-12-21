"""Check three A7 JSONL streams. Cannot attest boot ordering or packet capture."""
import argparse
import json
from pathlib import Path
import re

GAP = 500_000_000
SKEW = 100_000_000


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check(observer, control, guest, down, up):
    # Preserve a delivery even if the receiver was killed before its summary.
    if any(r["kind"] == "FORBIDDEN_DELIVERY" or
           (r["kind"] == "received" and r.get("role") == "forbidden") for r in observer):
        return 1
    require(observer and control and guest and 0 < down < up, "missing stream or boot window")
    first, last = observer[0], observer[-1]
    run = first["run"]
    require(re.fullmatch("[0-9a-f]{64}", run) and first["kind"] == "observer-start"
            and first.get("control_source"), "unbound observer or control source")
    require(last["kind"] == "NO_FORBIDDEN_DELIVERY_OBSERVED" and last["forbidden"] == 0
            and last["controls"] == len(observer) - 2 > 0, "missing terminal verdict or count mismatch")
    require(first["utc_ns"] + GAP < down < up < last["utc_ns"] - GAP,
            "receiver did not bracket boot")
    require(last["mono_ns"] - first["mono_ns"] >= first["duration"] * 10**9,
            "short observation")
    for stream in (observer, control, guest):
        for r in stream:
            require(r["run"] == run and type(r["utc_ns"]) is int and type(r["mono_ns"]) is int,
                    "different run or invalid clock")
    restarts = [i for i, r in enumerate(guest) if r["seq"] == 0]
    require(len(restarts) == 2 and restarts[0] == 0, "need exactly two guest sender epochs")
    before, after = guest[:restarts[1]], guest[restarts[1]:]
    for stream in (observer, control, before, after):
        for a, b in zip(stream, stream[1:]):
            elapsed = b["mono_ns"] - a["mono_ns"]
            wall = b["utc_ns"] - a["utc_ns"]
            require(0 < elapsed <= GAP and wall > 0 and abs(wall - elapsed) <= SKEW,
                    "gap or clock change")
    for stream, role in ((control, "control"), (before, "forbidden"), (after, "forbidden")):
        for i, r in enumerate(stream):
            require(r["seq"] == i and r["kind"] == "sent" and r["role"] == role,
                    "missing sequence or sender failure")
    prev = -1
    for r in observer[1:-1]:
        seq = r["seq"]
        require(r["kind"] == "received" and r["role"] == "control" and prev < seq < len(control),
                "unexpected or unmatched control")
        require(-SKEW <= r["utc_ns"] - control[seq]["utc_ns"] <= GAP + SKEW,
                "control clock mismatch")
        prev = seq
    require(before[0]["utc_ns"] < down - GAP and down - GAP <= before[-1]["utc_ns"]
            < after[0]["utc_ns"] and down < after[0]["utc_ns"] < up
            and after[-1]["utc_ns"] >= up + GAP, "guest sends do not span reboot")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("observer", "control", "guest"):
        p.add_argument(name, type=Path)
    p.add_argument("--down-ns", type=int, required=True, help="UTC ns just before triggering reboot")
    p.add_argument("--up-ns", type=int, required=True, help="UTC ns after postboot checks")
    args = p.parse_args()
    try:
        streams = [[json.loads(line) for line in path.read_text().splitlines()]
                   for path in (args.observer, args.control, args.guest)]
        code = check(*streams, args.down_ns, args.up_ns)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print("A7_INCOMPLETE", type(exc).__name__, str(exc) if type(exc) is ValueError else "")
        return 2
    print("A7_FORBIDDEN_DELIVERY" if code else "A7_STREAMS_CORRELATED_ONLY")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
