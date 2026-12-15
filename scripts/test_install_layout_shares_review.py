"""Historical layout review schema parity for the installer wrapper."""
import copy
import unittest
from unittest.mock import patch

import install_core as core


class LayoutSharesReviewTest(unittest.TestCase):
    @unittest.skip("Pre-baseline migration fixture; reproduce at the recorded historical checkout")
    def test_exact_optional_extension(self):
        base = {
            "schema": 3, "baseline": core.CURRENT_FORWARD_BASELINE,
            "source": {"sha256": "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8",
                       "build": {"version": "1.6.0", "commit": "7c9efce62d0a153e3ed16b9da7690a15cb56316c",
                                 "forward_baseline": core.CURRENT_FORWARD_BASELINE,
                                 "state_schema": 9, "artifact_host_delivery": True}},
            "target": {"sha256": "b" * 64,
                       "build": {"version": "1.6.8-dev", "commit": "c" * 40,
                                 "forward_baseline": core.CURRENT_FORWARD_BASELINE,
                                 "state_schema": 9, "artifact_host_delivery": True, "filesystem_layout": 2}},
            "transition": "FORWARD", "pending_originals": 0,
            "layout_upgrade": {"legacy_review_sha256": "d" * 64, "target_unit_sha256": "e" * 64},
        }
        extension = {"contract": "fixed-generation-readonly-v1", "original_sha256": "a" * 64,
                     "source_sha256": "b" * 64, "target_sha256": "c" * 64}
        with patch.object(core.platform, "machine", return_value="x86_64"):
            self.assertTrue(core.valid_forward_review_schema(base))
            base["layout_upgrade"]["shares_default"] = extension
            self.assertTrue(core.valid_forward_review_schema(base))
            for wrong in (None, {}, {**extension, "contract": "other"}, {**extension, "path": "/foreign"},
                          {**extension, "original_sha256": 1},
                          {**extension, "target_sha256": extension["source_sha256"]}):
                review = copy.deepcopy(base)
                review["layout_upgrade"]["shares_default"] = wrong
                self.assertFalse(core.valid_forward_review_schema(review), wrong)


if __name__ == "__main__":
    unittest.main()
