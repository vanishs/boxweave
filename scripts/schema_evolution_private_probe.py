"""Fixed test-only Schema 11 row editor for the guarded installed fixture."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


PRIVATE_PROBE_DDL = "CREATE TABLE evolution_probe (box_uuid TEXT NOT NULL PRIMARY KEY REFERENCES owned_boxes(uuid), payload BLOB NOT NULL) WITHOUT ROWID"
PRIVATE_PROBE_PAYLOAD = b"\x00\xffP7-incompatible\x01"


def private_probe_rows(db):
    assert db.execute("SELECT version FROM schema_version").fetchall() == [(11,)]
    assert db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='evolution_probe'").fetchall() == [(PRIVATE_PROBE_DDL,)]
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    return db.execute("SELECT box_uuid, payload FROM evolution_probe ORDER BY box_uuid").fetchall()


def edit_private_probe(path, project, box_id, action):
    """Test-owned row only; no product DDL, generic SQL, or other row changes."""
    assert action in ("insert", "remove")
    with closing(sqlite3.connect(Path(path).as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        assert db.execute("SELECT uuid FROM owned_boxes WHERE project=? AND uuid=? AND deleted_at=0",
                          (project, box_id)).fetchall() == [(box_id,)]
        before = private_probe_rows(db)
        row = [(box_id, PRIVATE_PROBE_PAYLOAD)]
        if action == "insert":
            assert before == []
            db.execute("INSERT INTO evolution_probe VALUES (?, ?)", row[0])
            assert private_probe_rows(db) == row
        else:
            assert before == row
            assert db.execute("DELETE FROM evolution_probe WHERE box_uuid=? AND payload=?", row[0]).rowcount == 1
            assert private_probe_rows(db) == []


def run_private_probe_as(user, path, project, box_id, action):
    # The runner checkout may be inaccessible to the service account. Read
    # this exact, self-contained stdlib-only fixture before dropping privilege;
    # pass bytes via stdin, never relax checkout permissions or run SQL as root.
    subprocess.run(["runuser", "-u", user, "--", sys.executable, "-I", "-",
                    str(path), project, box_id, action],
                   input=Path(__file__).resolve().read_bytes(), cwd="/",
                   check=True, timeout=30)


if __name__ == "__main__":
    # The child must be the non-root owner of the private ledger fixture.
    assert os.geteuid() != 0 and Path(sys.argv[1]).stat().st_uid == os.geteuid()
    edit_private_probe(*sys.argv[1:])
