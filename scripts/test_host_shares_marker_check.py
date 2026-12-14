"""Offline marker-check tests; no native calls, mount or permission effects."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import host_shares_marker_check as marker
import host_shares_check as shape


class MarkerCheck(unittest.TestCase):
    def test_managed_refusal_precedes_marker(self):
        with patch.object(marker, "verify_disposable", side_effect=ValueError("PROJECT_DISK_POLICY_MISMATCH")), \
                patch.object(marker.tempfile, "mkstemp") as create:
            with self.assertRaisesRegex(ValueError, "POLICY_MISMATCH"):
                marker.probe("user-1001", "fixture", "unused")
            create.assert_not_called()

    def test_empty_input_live_update_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            read_values = []

            def guest(project, box, *argv):
                if argv[0] == "cat":
                    value = (source / Path(argv[1]).name).read_text()
                    read_values.append(value)
                    return value
                self.assertEqual(argv[0], "sh")
                return "denied"

            with patch.object(marker, "verify_disposable", return_value=source), \
                    patch.object(marker, "guest", side_effect=guest):
                result = marker.probe("user-1001", "fixture", "unused")
            self.assertEqual(result["result"], "PASS")
            self.assertEqual(read_values, ["boxweave-shares-initial\n",
                                           "boxweave-shares-updated\n",
                                           "boxweave-shares-updated\n"])
            self.assertEqual(list(source.iterdir()), [])

    def test_failed_read_removes_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            with patch.object(marker, "verify_disposable", return_value=source), \
                    patch.object(marker, "guest", return_value="wrong"):
                with self.assertRaisesRegex(ValueError, "GUEST_CONTENT_MISMATCH"):
                    marker.probe("user-1001", "fixture", "unused")
            self.assertEqual(list(source.iterdir()), [])

    def test_nonempty_input_never_touched(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            keep = source / "keep"
            keep.write_text("existing")
            with patch.object(marker, "verify_disposable", return_value=source), \
                    patch.object(marker, "guest") as guest:
                with self.assertRaisesRegex(ValueError, "EMPTY_INPUT_REQUIRED"):
                    marker.probe("user-1001", "fixture", "unused")
                guest.assert_not_called()
            self.assertEqual(keep.read_text(), "existing")
            self.assertEqual(list(source.iterdir()), [keep])


if __name__ == "__main__":
    unittest.main()
