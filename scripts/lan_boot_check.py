"""Check three A7 JSONL streams. Cannot attest boot ordering or packet capture."""
import argparse
import hashlib
import json
from pathlib import Path
import re

GAP = 500_000_000
SKEW = 100_000_000


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def delivered(r):
    return r["kind"] == "FORBIDDEN_DELIVERY" or (r["kind"] == "received" and r.get("role") == "forbidden")


def read_observer(path):
    # Do not let a truncated final line or missing companion file hide a leak.
    rows = []
    malformed = False
    with path.open("rb") as stream:
        for line in stream:
            try:
                row = json.loads(line)
                if delivered(row):
                    return [row]
                rows.append(row)
            except (ValueError, KeyError, TypeError):
                malformed = True
    require(not malformed, "damaged observer stream")
    return rows


def check_positive(observer, guest, denied_run, address, port, token):
    """Match at least one guest datagram on the approved path before reboot."""
    require(re.fullmatch("[0-9a-f]{32}", token), "invalid positive token")
    expected = hashlib.sha256(f"{token}/{address}/{port}".encode()).hexdigest()
    require(expected != denied_run and observer and guest, "positive control missing or reused")
    require(observer[0]["kind"] == "observer-start" and observer[-1]["kind"] == "FORBIDDEN_DELIVERY",
            "no completed positive control")
    require(all(row["run"] == expected for row in observer + guest), "wrong positive run")
    for i, r in enumerate(guest):
        require(r["kind"] == "sent" and r["role"] == "forbidden" and r["seq"] == i,
                "invalid positive sender")
    hits = [r for r in observer if r["kind"] == "received" and r["role"] == "forbidden"]
    require(hits and len(hits) == observer[-1]["forbidden"], "positive count mismatch")
    for r in hits:
        seq = r["seq"]
        require(type(seq) is int and 0 <= seq < len(guest)
                and -SKEW <= r["utc_ns"] - guest[seq]["utc_ns"] <= GAP + SKEW,
                "unmatched positive packet")


def check(observer, control, guest, down, up):
    # Preserve a delivery even if the receiver was killed before its summary.
    if any(delivered(r) for r in observer):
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
    p.add_argument("--positive", nargs=6, metavar=("OBSERVER", "GUEST", "IP", "PORT", "ALLOW_ID", "DENY_ID"))
    args = p.parse_args()
    try:
        observer = read_observer(args.observer)
        if any(delivered(r) for r in observer):
            print("A7_FORBIDDEN_DELIVERY")
            return 1
        def rows(path):
            return [json.loads(line) for line in path.read_text().splitlines()]
        code = check(observer, rows(args.control), rows(args.guest), args.down_ns, args.up_ns)
        if args.positive:
            obs, sender, address, port, token, denied = args.positive
            require(re.fullmatch("[0-9a-f]{32}", denied) and
                    hashlib.sha256(f"{denied}/{address}/{port}".encode()).hexdigest() == observer[0]["run"],
                    "denied endpoint mismatch")
            check_positive(rows(Path(obs)), rows(Path(sender)), observer[0]["run"], address, port, token)
            print("A7_POSITIVE_PATH_CORRELATED")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print("A7_INCOMPLETE", type(exc).__name__, str(exc) if type(exc) is ValueError else "")
        return 2
    print("A7_FORBIDDEN_DELIVERY" if code else "A7_STREAMS_CORRELATED_ONLY")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
