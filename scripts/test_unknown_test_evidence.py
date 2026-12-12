"""Positive and damaged evidence controls for installed UNKNOWN assertions."""
import hashlib
import json
import unittest

from unknown_test_evidence import system_unknown_events


class UnknownEvidenceTests(unittest.TestCase):
    def test_exact_provenance_and_original_reason(self):
        oid="1"*32
        at=123
        reason="NATIVE_ACK_DURABILITY_UNVERIFIED"
        incident=[("SYSTEM",reason,0,at)]
        marker="UNKNOWN_PROVENANCE_V1:"+hashlib.sha256(json.dumps(
            ["boxweave-unknown-provenance-v1",oid,"SYSTEM",reason,False,at],
            separators=(",",":")).encode()).hexdigest()
        events=[(at,marker),(at,reason)]

        def read(incidents, event_rows):
            return lambda query, args: incidents if "unknown_incidents" in query else event_rows

        self.assertEqual(system_unknown_events(read(incident,events),oid,reason),
                         ([marker,reason],{"unknown_source":"SYSTEM","unknown_reason":reason,"synthetic":False}))
        for incidents, event_rows in (
            ([],events), (incident,events[1:]), (incident,events+events[-1:]),
            (incident,[(at,"UNKNOWN_PROVENANCE_V1:"+"0"*64),events[1]]),
            (incident,[(at,marker),(at+1,reason)]),
            ([("USER_CLI",reason,1,at)],events),
            (incident,[(at,marker),(at,"DIFFERENT_REASON")]),
        ):
            with self.subTest(incidents=incidents, events=event_rows):
                with self.assertRaises(AssertionError):
                    system_unknown_events(read(incidents,event_rows),oid,reason)


if __name__ == "__main__":
    unittest.main()
