"""Source-only calibration of the exceptional missing-ACK review oracle."""
from copy import deepcopy
import unittest

from pr191_p2_offline import missing_ack_review_matches, u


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
