import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from runtime_versions import WORKFLOWS, latest, pins


class RuntimeVersionsTest(unittest.TestCase):
    def test_actual_workflow_pins(self):
        current = pins()
        self.assertEqual(40, len(current["ct_commit"]))
        self.assertTrue(current["cli_version"])

    def test_drift_or_moving_ref_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name in ("copilot-triage.yml", "copilot-triage-assess.yml"):
                text = (WORKFLOWS / name).read_text()
                if name == "copilot-triage.yml":
                    text = text.replace(pins()["ct_commit"], "main", 1)
                (path / name).write_text(text)
            with self.assertRaises(ValueError):
                pins(path)

    def test_compare_and_unavailable_independently(self):
        current = {"ct_commit": "a" * 40, "cli_version": "1.2.3"}
        fetch = Mock(side_effect=[{"tag_name": "v1.0.0"}, {"sha": "b" * 40},
                                  {"version": "1.2.3"}])
        data = latest(current, fetch)
        self.assertEqual("review_candidate", data["ct"]["status"])
        self.assertEqual("same", data["cli"]["status"])
        fetch = Mock(side_effect=[OSError(), {"version": "1.2.4"}])
        data = latest(current, fetch)
        self.assertEqual("unavailable", data["ct"]["status"])
        self.assertEqual("review_candidate", data["cli"]["status"])
