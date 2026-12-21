"""Read-only A9 lab evidence. Never authorize maintenance from this output."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

TABLES = {
    "boxes": ("owned_boxes", "uuid,incarnation", "state"),
    "peer": ("peer_grants", "source_uuid,source_incarnation,target_uuid,target_incarnation", "status"),
    "forward": ("forward_claims", "forward_id", "state"),
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def capture(path, project):
    result = {"project": digest(project)}
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if [r[0] for r in db.execute("SELECT version FROM schema_version")] != [10]:
            raise ValueError("requires schema 10")
        for kind, (table, identity, status) in TABLES.items():
            rows = result[kind] = {}
            for row in db.execute(f"SELECT * FROM {table} WHERE project=?", (project,)):
                key = digest([row[col] for col in identity.split(",")])
                if key in rows:
                    raise ValueError("duplicate " + kind)
                state = row[status]
                if kind != "boxes" and state not in ("CONFIRMED", "REVOKED"):
                    raise ValueError("unsettled " + kind)
                if kind == "peer" and state == "CONFIRMED":
                    if row["desired"] != 1 or not row["last_verified_operation_id"]:
                        raise ValueError("missing confirmed Peer lineage")
                if kind == "forward" and state == "CONFIRMED" and not row["operation_id"]:
                    raise ValueError("missing confirmed Forward lineage")
                rows[key] = {"state": state, "row": digest(dict(row))}
    if not any(row["state"] == "OWNED" for row in result["boxes"].values()):
        raise ValueError("no owned Boxes in selected project")
    return result


def compare(samples, required):
    if len(samples) < 2:
        raise ValueError("provide consecutive checkpoints")
    for sample in samples:
        if set(sample) != {"project", *TABLES} or not any(
                row["state"] == "OWNED" for row in sample["boxes"].values()):
            raise ValueError("incomplete checkpoint")
    for kind in required:
        if not any(row["state"] == "CONFIRMED" for row in samples[0][kind].values()):
            raise ValueError("missing live baseline " + kind)
    changes = []
    for index, (left, right) in enumerate(zip(samples, samples[1:]), 1):
        if left["project"] != right["project"]:
            raise ValueError("project mismatch")
        for kind in TABLES:
            a, b = left[kind], right[kind]
            for key in sorted(a.keys() | b.keys()):
                if a.get(key) != b.get(key):
                    before = a.get(key, {}).get("state", "ABSENT")
                    after = b.get(key, {}).get("state", "ABSENT")
                    changes.append((index, index + 1, kind, key[:16], before, after))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    snap = actions.add_parser("capture")
    snap.add_argument("project")
    snap.add_argument("--db", type=Path, default=Path("/var/lib/boxweave/state/ledger.sqlite"))
    check = actions.add_parser("compare")
    check.add_argument("--require", choices=("peer", "forward"), action="append", required=True)
    check.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.action == "capture":
        print(json.dumps(capture(args.db, args.project), sort_keys=True))
        return 0
    changes = compare([json.loads(path.read_text()) for path in args.files], args.require)
    for change in changes:
        print("ROW_CHANGED", *change)
    if changes:
        return 1
    print("A9_LEDGER_ROWS_UNCHANGED", len(args.files))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
