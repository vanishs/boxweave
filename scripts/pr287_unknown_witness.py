"""Check exact linked P4/P6 UNKNOWN acceptance markers in an original lane log.

A valid log is navigation evidence only. The caller still verifies the
original CI job, source, binary and installed assertions.
"""
import argparse
from pathlib import Path
import re

ID = r"[a-f0-9]{32}"
BOX = r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
LAB_MARKERS = (
    "TAGGED_BUILD_ONLY", "ENROLLMENT", "CLI_INJECTION", "DRIFT_REFUSED",
    "DEVELOPER_INJECTION", "RESTART_REPLAY", "EXPIRED_REFUSED",
    "CONFLICT_ISOLATED", "BOB_RECOVERY_NEW_WORK", "REVOKED_REFUSED",
)


def marker(lines, text):
    hits = [i for i, line in enumerate(lines) if line == text]
    if len(hits) != 1:
        raise ValueError("missing or ambiguous marker: " + text)
    return hits[0]


def lineage(lines, prefix, fields):
    hits = [(i, line) for i, line in enumerate(lines) if line.startswith(prefix + " ")]
    if len(hits) != 1:
        raise ValueError("missing or ambiguous lineage: " + prefix)
    index, line = hits[0]
    values = line.split(" ")[1:]
    if len(values) != len(fields) or any(not re.fullmatch(f,v) for f,v in zip(fields,values)):
        raise ValueError("invalid lineage: " + prefix)
    return index, values


def verify(lines, lane):
    if lane == "scoped-unknown-lab":
        order = [marker(lines,"PR287_P6_"+m+"=PASS") for m in LAB_MARKERS]
        index, ids = lineage(lines,"PR287_P6_LAB_ORIGINALS",[ID]*5)
        if order != sorted(order) or order[-1] >= index or len(set(ids)) != 5:
            raise ValueError("lab evidence order or linked operation identity mismatch")
    elif lane == "scoped-stop-ack":
        order = [marker(lines,x) for x in (
            "PR287_P4_TYPED_LOCAL_CLOSURE_NO_REPLAY=PASS",
            "PR287_P6_REAL_CLOSED_HISTORY_NEW_WORK=PASS",
            "PR287_P4_REVIEWED_CLOSED_HISTORY_DRAIN_COMPLETE=PASS",
            "PR287_P4_REVIEWED_CLOSED_HISTORY_ARCHIVE_EXACT=PASS")]
        new_i, new = lineage(lines,"PR287_P6_REAL_NEW_WORK_ORIGINAL",[ID,ID,BOX,ID,ID,ID])
        drain_i, drain = lineage(lines,"PR287_P4_CLOSED_HISTORY_ORIGINAL",[ID,ID,BOX,ID,ID])
        ids = new[:2] + new[3:] + drain[3:]
        if (not order[0] < order[1] < new_i < order[2] < order[3] < drain_i
                or new[:3] != drain[:3] or len(set(ids)) != 7):
            raise ValueError("real closure/new work/drain lineage mismatch")
    else:
        raise ValueError("unsupported UNKNOWN evidence lane")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lane", choices=("scoped-unknown-lab","scoped-stop-ack"))
    p.add_argument("log", type=Path)
    a = p.parse_args()
    try:
        if not 0 < a.log.stat().st_size <= 32*1024*1024:
            raise ValueError("missing or oversized lane transcript")
        verify(a.log.read_text(encoding="utf-8").splitlines(),a.lane)
    except (OSError,ValueError) as e:
        raise SystemExit(str(e))
    print("PR287 linked UNKNOWN witness check: PASS")


if __name__ == "__main__":
    main()
