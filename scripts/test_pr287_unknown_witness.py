"""Source-only calibration of independent installed evidence indexing."""
import unittest
from pr287_unknown_witness import LAB_MARKERS, verify

IDS = [c*32 for c in "abcdef0"]
BOX = "11111111-1111-4111-8111-111111111111"


class UnknownWitness(unittest.TestCase):
    def test_lab_marker_order_and_distinct_identity(self):
        lane = "scoped-unknown-lab"
        lines = ["PR287_P6_"+m+"=PASS" for m in LAB_MARKERS]
        lines.append("PR287_P6_LAB_ORIGINALS "+" ".join(IDS[:5]))
        verify(lines,lane)
        for bad in (lines[:-1],lines+[lines[-1]],lines+[lines[0]],
                    lines[:1]+lines[2:3]+lines[1:2]+lines[3:],
                    lines[:-1]+["PR287_P6_LAB_ORIGINALS "+" ".join([IDS[0]]*5)]):
            with self.assertRaises(ValueError):
                verify(bad,lane)

    def test_real_new_work_and_drain_are_same_exact_original(self):
        lane = "scoped-stop-ack"
        lines = [
            "PR287_P4_TYPED_LOCAL_CLOSURE_NO_REPLAY=PASS",
            "PR287_P6_REAL_CLOSED_HISTORY_NEW_WORK=PASS",
            "PR287_P6_REAL_NEW_WORK_ORIGINAL "+" ".join(IDS[:2]+[BOX]+IDS[2:5]),
            "PR287_P4_REVIEWED_CLOSED_HISTORY_DRAIN_COMPLETE=PASS",
            "PR287_P4_REVIEWED_CLOSED_HISTORY_ARCHIVE_EXACT=PASS",
            "PR287_P4_CLOSED_HISTORY_ORIGINAL "+" ".join(IDS[:2]+[BOX]+IDS[5:])]
        verify(lines,lane)
        for bad in (lines[:-1],lines+[lines[2]],lines+[lines[0]],
                    lines[:-1]+[lines[-1].replace(IDS[0],IDS[2],1)],
                    lines[:-1]+[lines[-1].replace(BOX,"22222222-2222-4222-8222-222222222222")],
                    lines[:-1]+[lines[-1].replace(IDS[5],IDS[2])],
                    lines[:2]+lines[3:]+lines[2:3]):
            with self.assertRaises(ValueError):
                verify(bad,lane)

    def test_unrelated_lane_refused(self):
        with self.assertRaises(ValueError):
            verify([],"scoped")
