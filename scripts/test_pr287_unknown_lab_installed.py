"""Independent P6 oracle calibration; no installed or remote effects."""
from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch

import pr287_unknown_lab_installed as lab


class SyntheticWitness(unittest.TestCase):
    def test_exact_incident_claim_and_no_native_dispatch(self):
        original="a"*32
        actor="b"*32
        box="11111111-1111-4111-8111-111111111111"
        project="user-1001"
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE operations (id,layer,actor_id,token_id,action,state,native_operation_id,box_uuid,incarnation,error_class);
                CREATE TABLE operation_resource_claims (operation_id,layer,resource_key);
                CREATE TABLE operation_events (operation_id,seq,state);
                CREATE TABLE unknown_incidents (operation_id,source,reason,synthetic);
                CREATE TABLE unknown_closures (operation_id);
            """)
            db.execute("INSERT INTO operations VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (original,project,actor,actor,"box_start","UNKNOWN","",box,box,
                        "SYNTHETIC_UNKNOWN_NO_DISPATCH"))
            db.execute("INSERT INTO operation_resource_claims VALUES (?,?,?)",(original,project,"box:fixture"))
            db.execute("INSERT INTO unknown_incidents VALUES (?,?,?,?)",(original,"USER_CLI","P6_CLI",1))
            db.executemany("INSERT INTO operation_events VALUES (?,?,?)",
                           [(original,i,state) for i,state in enumerate(["ADMITTED","UNKNOWN","UNKNOWN","UNKNOWN"])])
            read=lambda sql,args=():db.execute(sql,args).fetchall()
            def verify():
                return lab.assert_synthetic(read,original,project,actor,box,"USER_CLI","P6_CLI")
            self.assertEqual(verify(),[(project,"box:fixture")])
            for sql in (
                "UPDATE operations SET state='SUCCEEDED'",
                "UPDATE operations SET native_operation_id='native-id'",
                "UPDATE operations SET incarnation='foreign'",
                "UPDATE unknown_incidents SET synthetic=0",
                "UPDATE unknown_incidents SET reason='OTHER'",
                "UPDATE unknown_incidents SET source='DEV_TOOLS'",
                "DELETE FROM operation_resource_claims",
                "UPDATE operation_resource_claims SET resource_key='project:shared'",
                "UPDATE operation_events SET state='DISPATCHING' WHERE seq=1",
                "DELETE FROM operation_events WHERE seq=1",
            ):
                db.execute("SAVEPOINT negative")
                try:
                    db.execute(sql)
                    with self.assertRaises(AssertionError):
                        verify()
                finally:
                    db.execute("ROLLBACK TO negative")
                    db.execute("RELEASE negative")

    def test_only_selected_disposable_lane(self):
        with patch.dict(lab.os.environ,{"N2_EVIDENCE_LANE":"scoped"}),patch(
                "pr287_unknown_lab_installed.exact_fixture") as fixture:
            with self.assertRaises(AssertionError):
                lab.main("user-1001","/unused","a"*64)
            fixture.assert_not_called()


if __name__=="__main__":
    unittest.main()
