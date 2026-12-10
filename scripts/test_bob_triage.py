"""Cross-version advice must not become a readiness or approval oracle."""
import unittest
from unittest.mock import patch
from bob_triage import compare_policy, literal_capabilities


class TriageTests(unittest.TestCase):
    def test_policy_match_is_version_relative(self):
        key="restricted.devices.gpu"
        doctor={"project_policy":{"state":"MATCH","settings":[
            {"key":key,"actual":"block","expected":"block"}]}}
        rows=compare_policy(doctor,{key:"allow","restricted.backups":"allow"})
        self.assertEqual(rows[0]["comparison"],"NOT_OBSERVED")
        self.assertEqual(rows[1]["comparison"],"DIFFERENT")
        self.assertEqual(rows[1]["installed_expected"],"block")

    def test_literal_and_alias(self):
        source = """func scopedProjectCapabilitiesV120() api.ConfigMap {
    return api.ConfigMap{
        "restricted.devices.gpu": "allow",
    }
}
func scopedProjectCapabilities() api.ConfigMap {
    return scopedProjectCapabilitiesV120()
}
"""
        with patch("bob_triage.git",return_value=source):
            self.assertEqual(literal_capabilities("/tmp","a"*40),{"restricted.devices.gpu":"allow"})
        with patch("bob_triage.git",return_value=source.replace('"allow"', "dynamic()")):
            with self.assertRaises(ValueError):
                literal_capabilities("/tmp","a"*40)

    def test_duplicate_policy_refused(self):
        row={"key":"restricted.devices.gpu","actual":"block","expected":"block"}
        with self.assertRaises(ValueError):
            compare_policy({"project_policy":{"settings":[row,row]}},{row["key"]:"allow"})
