"""Offline A9 regression fixtures with no installation dependency."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

if __package__:
    from .lan_ledger_check import capture, compare
else:
    from lan_ledger_check import capture, compare


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.change("""
            CREATE TABLE schema_version(version);
            INSERT INTO schema_version VALUES(10);
            CREATE TABLE owned_boxes(project,uuid,incarnation,state);
            INSERT INTO owned_boxes VALUES('lab','a','a','OWNED'),('lab','b','b','OWNED');
            CREATE TABLE peer_grants(project,source_uuid,source_incarnation,target_uuid,
                target_incarnation,status,desired,operation_id,last_verified_operation_id);
            INSERT INTO peer_grants VALUES('lab','a','a','b','b','CONFIRMED',1,'','original-grant');
            CREATE TABLE forward_claims(project,forward_id,state,operation_id,listen_port);
            INSERT INTO forward_claims VALUES('lab','original-forward','CONFIRMED','create',8443);
        """)

    def change(self, sql):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(sql)

    def test_live_and_same_direction_regrant(self):
        before = self.path.read_bytes()
        first = capture(self.path, "lab")
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn("original-", json.dumps(first))
        self.assertEqual(compare([first, capture(self.path, "lab")], ["peer", "forward"]), [])
        self.change("UPDATE peer_grants SET last_verified_operation_id='new-grant'")
        last = capture(self.path, "lab")
        self.assertEqual([x[:3] for x in compare([first, first, last], ["peer"])], [(2, 3, "peer")])

    def test_revoke_and_replace(self):
        before = capture(self.path, "lab")
        self.change("UPDATE forward_claims SET state='REVOKED'")
        mid = capture(self.path, "lab")
        with self.assertRaises(ValueError):
            compare([mid, mid], ["forward"])
        self.change("INSERT INTO forward_claims VALUES('lab','new','CONFIRMED','new-op',8443)")
        changes = compare([before, mid, capture(self.path, "lab")], ["forward"])
        self.assertEqual([x[-2:] for x in changes], [("CONFIRMED", "REVOKED"), ("ABSENT", "CONFIRMED")])

    def test_refuse_uncertain(self):
        with self.assertRaises(ValueError):
            capture(self.path, "other")
        for stmt in ["UPDATE peer_grants SET status='UNKNOWN'",
                     "UPDATE peer_grants SET status='CONFIRMED',last_verified_operation_id=NULL",
                     "UPDATE schema_version SET version=9"]:
            self.change(stmt)
            with self.assertRaises(ValueError):
                capture(self.path, "lab")


if __name__ == "__main__":
    unittest.main()
