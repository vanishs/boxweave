"""BOB discovery and offline planning regressions; no live client access."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import bob


class BobTests(unittest.TestCase):
    def test_catalog_reports_missing_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for _, entry, guide in bob.ROUTES:
                for name in (entry, guide):
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.touch()
            data, code = bob.catalog(root)
            self.assertEqual(code, 0)
            self.assertEqual(data["status"], "OBSERVED")
            self.assertFalse(data["installed_acceptance"])
            (root / "install.sh").unlink()
            data, code = bob.catalog(root)
            self.assertEqual(code, 2)
            self.assertEqual(data["status"], "REVIEW_REQUIRED")
            self.assertEqual([r["id"] for r in data["routes"] if not r["present"]], ["install"])

    def test_catalog_discovers_local_composition_and_workflow(self):
        with patch.object(bob, "observe", return_value={}):
            data, code = bob.catalog(ROOT)
        self.assertEqual(code, 0)
        routes = {row["id"]: row for row in data["routes"]}
        for name, entry in (("local-composition", "scripts/bob_local.py"),
                            ("mcp-workflow", "scripts/mcp_workflow.py"),
                            ("mcp-catalog-diff", "scripts/mcp_catalog_diff.py"),
                            ("lab-unlock-accept", "scripts/bob_unknown_unlock_accept.py"),
                            ("lab-unlock-nested", "scripts/bob_unknown_unlock_nested.py"),
                            ("lab-unlock-parent-stop", "scripts/bob_unknown_unlock_parent_stop_lab.py"),
                            ("lab-unlock-resource", "scripts/bob_unknown_unlock_resource.py"),
                            ("lab-unlock-network", "scripts/bob_unknown_unlock_network.py"),
                            ("native-preflight", "scripts/ci_native_preflight.py"),
                            ("lab-identity", "scripts/bob_lab_identity.py"),
                            ("lab-pin", "scripts/bob_candidate_pin.py"),
                            ("lab-delivery", "scripts/bob_lab_delivery.py"),
                            ("lab-receipt", "scripts/bob_lab_receipt.py"),
                            ("lab-ready", "scripts/bob_lab_ready.py"),
                            ("lab-activity", "scripts/bob_lab_activity.py"),
                            ("lab-inventory", "scripts/bob_lab_inventory.py"),
                            ("lab-evidence", "scripts/bob_lab_evidence.py"),
                            ("lab-delta", "scripts/bob_lab_delta.py"),
                            ("lab-preflight", "scripts/bob_lab_preflight.py"),
                            ("lab-harness", "scripts/bob_lab_harness.py"),
                            ("nested-host", "scripts/bob_nested_host_setup.sh"),
                            ("lab-service-identity", "scripts/bob_lab_service_identity.sh"),
                            ("lab-image", "scripts/bob_lab_image.sh"),
                            ("lab-build", "scripts/bob_lab_build.sh"),
                            ("lab-install", "scripts/bob_lab_install.py"),
                            ("nanny-accept", "scripts/bob_nanny_accept.py"),
                            ("inner-token", "scripts/bob_inner_token.sh"),
                            ("inner-mcp", "scripts/bob_inner_mcp.py"),
                            ("ci-schedule", "scripts/bob_ci_schedule.py")):
            self.assertEqual(routes[name]["entry"], entry)
            self.assertTrue(routes[name]["present"])
        self.assertFalse(data["installed_acceptance"])

    def test_catalog_never_dispatches(self):
        with patch.object(bob, "observe", return_value={}), patch.object(bob.subprocess, "run") as call:
            data, _ = bob.catalog(ROOT)
            self.assertEqual(data["evidence_kind"], "LOCAL_SOURCE_DISCOVERY")
            call.assert_not_called()

    def test_fixed_offline_command_and_scope(self):
        plan = {"profile": "affected", "scope": "OFFLINE_VALIDATED_NOT_NATIVE", "steps": 8}
        with patch.object(bob, "observe", return_value={}), patch.object(bob.subprocess, "run") as call:
            call.return_value = subprocess.CompletedProcess([], 0, json.dumps(plan), "")
            data, code = bob.mcp_plan(ROOT, "affected", ["filesystem-artifact-roundtrip"], [])
            self.assertEqual(code, 0)
            self.assertEqual(data["plan"], plan)
            self.assertFalse(data["installed_acceptance"])
            argv = call.call_args.args[0]
            self.assertEqual(argv[4:], ["plan", "affected", "--case", "filesystem-artifact-roundtrip"])
            self.assertEqual(call.call_args.kwargs["env"], {})
            self.assertNotIn("shell", call.call_args.kwargs)

    def test_invalid_selection_no_dispatch(self):
        with patch.object(bob, "observe", return_value={}), patch.object(bob.subprocess, "run") as call:
            for profile, cases, tags in [("run", [], []), ("full", ["x"], []), ("affected", [], []),
                                          ("affected", ["--live"], []), ("affected", [], ["x; y"])]:
                with self.subTest(profile=profile, cases=cases, tags=tags):
                    data, code = bob.mcp_plan(ROOT, profile, cases, tags)
                    self.assertEqual((code, data["reason"]), (2, "INVALID_PROFILE_SELECTION"))
            call.assert_not_called()

    def test_planner_error_does_not_echo_output(self):
        with patch.object(bob, "observe", return_value={}), patch.object(bob.subprocess, "run") as call:
            call.return_value = subprocess.CompletedProcess([], 2, "private stdout", "private stderr")
            data, code = bob.mcp_plan(ROOT, "smoke", [], [])
            self.assertEqual(code, 2)
            self.assertEqual(data["reason"], "PROFILE_PLANNER_REJECTED")
            self.assertNotIn("private", json.dumps(data))
            call.return_value = subprocess.CompletedProcess([], 0, '{"scope":"LIVE"}', "")
            data, code = bob.mcp_plan(ROOT, "smoke", [], [])
            self.assertEqual((code, data["reason"]), (2, "PROFILE_PLANNER_INVALID_RESULT"))
            call.side_effect = subprocess.TimeoutExpired([], 30)
            data, code = bob.mcp_plan(ROOT, "smoke", [], [])
            self.assertEqual((code, data["reason"]), (2, "PROFILE_PLANNER_UNAVAILABLE"))

    def test_cli_parser_is_offline_only(self):
        parser = argparse.ArgumentParser()
        bob.register(parser)
        self.assertEqual(parser.parse_args(["catalog"]).bob_action, "catalog")
        for args in (["run"], ["mcp-plan", "full", "--allow-mutations"],
                     ["mcp-plan", "smoke", "--token-file", "fixture"]):
            with self.assertRaises(SystemExit):
                parser.parse_args(args)

    def test_real_offline_profile_parity(self):
        for profile, extra in (("smoke", []), ("full", []), ("specialist", []),
                               ("affected", ["--tag", "file"])):
            with self.subTest(profile=profile):
                direct = subprocess.run([sys.executable, "-B", "scripts/mcp_suite_profiles.py",
                                         "plan", profile, *extra], cwd=ROOT, check=True,
                                        capture_output=True, text=True)
                routed = subprocess.run([sys.executable, "-B", "dev/bwdev", "--json", "bob",
                                         "mcp-plan", profile, *extra], cwd=ROOT, check=True,
                                        capture_output=True, text=True)
                data = json.loads(routed.stdout)
                self.assertEqual(data["plan"], json.loads(direct.stdout))
                self.assertFalse(data["installed_acceptance"])
                self.assertEqual(data["evidence_kind"], "OFFLINE_PLAN")


if __name__ == "__main__":
    unittest.main()
