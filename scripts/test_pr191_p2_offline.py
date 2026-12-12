"""Source-only calibration of the exceptional missing-ACK review oracle."""
from copy import deepcopy
import unittest

from pr191_p2_offline import missing_ack_review_matches, closed_drain_matches, closed_history, u


class MissingAckReview(unittest.TestCase):
    def test_exact_review_and_negative_controls(self):
        project, original = "user-1001", "a"*32
        box = "11111111-1111-4111-8111-111111111111"
        good = {"ready": True, "blockers": [], "offline_entry": True,
                "snapshot_action": "offline-full", "mode": u.SCOPED_MODE,
                "project": project, "allowlist": [box], "offline_archive": {
                    "project": project, "ledger_sha256": "b"*64, "review_sha256": "c"*64,
                    "originals": [{"id": original, "action": "box_stop", "state": "UNKNOWN",
                                   "box_uuid": box, "incarnation": box, "native_receipt": False,
                                   "recorded_claims": 1, "claim_protection": "RETAINED",
                                   "retirement_scope": "EXACT_OWNED_LOCAL_MISSING_ACK_ORIGINAL"}],
                    "targets": [{"uuid": box, "name": "bw-s2-p1-stop-110p",
                                 "acl_sha256": "d"*64, "instance_sha256": "e"*64}]}}
        self.assertTrue(missing_ack_review_matches(good, project, original, box))
        for mutate in (
            lambda p: p.update(ready=False),
            lambda p: p.update(offline_entry=False),
            lambda p: p.update(allowlist=[box, "foreign"]),
            lambda p: p["offline_archive"]["originals"][0].update(native_receipt=True),
            lambda p: p["offline_archive"]["originals"][0].update(state="SUCCEEDED"),
            lambda p: p["offline_archive"]["originals"][0].update(claim_protection="REVIEWED_RELEASED"),
            lambda p: p["offline_archive"]["originals"][0].update(recorded_claims=2),
            lambda p: p["offline_archive"]["originals"][0].update(retirement_scope="OTHER"),
            lambda p: p["offline_archive"]["targets"][0].update(uuid="foreign"),
            lambda p: p["offline_archive"]["targets"][0].update(acl_sha256=""),
        ):
            bad = deepcopy(good)
            mutate(bad)
            self.assertFalse(missing_ack_review_matches(bad, project, original, box))

    def test_closed_history_drain_exact_effects(self):
        original = "a"*32
        box = "11111111-1111-4111-8111-111111111111"
        good = {"capture":{"scope":{
            "boxes":[{"uuid":box,"incarnation":box,"create_proof":True,"binding_state":"PINNED"}],
            "power":{box:"Stopped"},"peers":[],"forwards":[],
            "reviewed_updates":[{"id":original,"box_uuid":box,"proof":"b"*64,"typed_local":True}],
        }}, "steps":[{"action":"box_stop","box":box},{"action":"box_delete","box":box}]}
        self.assertTrue(closed_drain_matches(good,box,original))
        for mutate in (
            lambda p:p["capture"]["scope"]["boxes"].append({"uuid":"foreign"}),
            lambda p:p["capture"]["scope"]["boxes"][0].update(incarnation="other"),
            lambda p:p["capture"]["scope"]["boxes"][0].update(create_proof=False),
            lambda p:p["capture"]["scope"].update(power={box:"Running"}),
            lambda p:p["capture"]["scope"].update(peers=[{}]),
            lambda p:p["capture"]["scope"].update(forwards=[{}]),
            lambda p:p["capture"]["scope"]["reviewed_updates"].append({"id":"foreign"}),
            lambda p:p["capture"]["scope"]["reviewed_updates"][0].update(typed_local=False),
            lambda p:p["capture"]["scope"]["reviewed_updates"][0].update(proof="bad"),
            lambda p:p["capture"]["scope"]["reviewed_updates"][0].update(id="other"),
            lambda p:p["steps"].append({"action":"box_delete","box":"foreign"}),
            lambda p:p["steps"].reverse(),
        ):
            bad=deepcopy(good)
            mutate(bad)
            self.assertFalse(closed_drain_matches(bad,box,original))

    def test_archive_witness_covers_original_recovery_and_all_adjunct_rows(self):
        import sqlite3
        from contextlib import closing
        original,recovery = "a"*32,"b"*32
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.executescript("""
                CREATE TABLE operations (id TEXT, payload TEXT);
                CREATE TABLE operation_events (operation_id TEXT, seq INTEGER, payload TEXT);
                CREATE TABLE operation_resource_claims (operation_id TEXT, resource_key TEXT);
                CREATE TABLE recovery_audit (operation_id TEXT, seq INTEGER, decision TEXT);
                CREATE TABLE unknown_incidents (operation_id TEXT, reason TEXT);
                CREATE TABLE unknown_closures (operation_id TEXT, recovery_id TEXT);
            """)
            conn.executemany("INSERT INTO operations VALUES (?,?)",[(original,"UNKNOWN"),(recovery,"SUCCEEDED")])
            conn.executemany("INSERT INTO operation_events VALUES (?,?,?)",[(original,1,"UNKNOWN"),(original,2,"CLOSED"),(recovery,3,"SUCCEEDED")])
            conn.execute("INSERT INTO operation_resource_claims VALUES (?,?)",(original,"box:fixture"))
            conn.execute("INSERT INTO recovery_audit VALUES (?,?,?)",(original,1,"RELEASED"))
            conn.execute("INSERT INTO unknown_incidents VALUES (?,?)",(original,"SYSTEM"))
            conn.execute("INSERT INTO unknown_closures VALUES (?,?)",(original,recovery))
            read=lambda sql, params: conn.execute(sql,params).fetchall()
            before=closed_history(read,original,recovery)
            self.assertEqual(set(before),{"original","recovery","events","claims","audits","incident","closure"})
            for sql,params in (
                ("UPDATE operations SET payload='CHANGED' WHERE id=?",(recovery,)),
                ("UPDATE operations SET payload='SUCCEEDED' WHERE id=?",(original,)),
                ("UPDATE operation_events SET payload='CHANGED' WHERE operation_id=?",(original,)),
                ("UPDATE operation_resource_claims SET resource_key='box:other' WHERE operation_id=?",(original,)),
                ("UPDATE recovery_audit SET decision='CHANGED' WHERE operation_id=?",(original,)),
                ("UPDATE unknown_incidents SET reason='CHANGED' WHERE operation_id=?",(original,)),
                ("UPDATE unknown_closures SET recovery_id='wrong' WHERE operation_id=?",(original,)),
            ):
                conn.execute("SAVEPOINT negative")
                conn.execute(sql,params)
                self.assertNotEqual(closed_history(read,original,recovery),before)
                conn.execute("ROLLBACK TO negative")
                conn.execute("RELEASE negative")
            conn.execute("DELETE FROM unknown_closures")
            with self.assertRaises(AssertionError):
                closed_history(read,original,recovery)
