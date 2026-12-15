"""Single-lane development route contracts; no native effects."""
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest

import ci_native_modes as lanes

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "a" * 40
REF = "refs/heads/dev/native-test"


class DevelopmentPlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.event = Path(tmp.name) / "event.json"
        self.env = {
            "GITHUB_REPOSITORY": "vanishs/boxweave",
            "GITHUB_REPOSITORY_ID": "1428014084",
            "GITHUB_ACTIONS": "true",
            "RUNNER_ENVIRONMENT": "github-hosted",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF_TYPE": "branch",
            "GITHUB_REF_PROTECTED": "false",
            "GITHUB_REF": REF,
            "GITHUB_WORKFLOW_REF": lanes.DEV_WORKFLOW + "@" + REF,
            "GITHUB_SHA": SOURCE,
            "GITHUB_EVENT_PATH": str(self.event),
            "N2_EXACT_HEAD": SOURCE,
            "N2_DEVELOPMENT": "1",
        }
        self.select("scoped-noquota")

    def select(self, lane, source=SOURCE, **extra):
        self.event.write_text(json.dumps({"inputs": {"lane": lane, "expected_source": source, **extra}}))

    def test_every_lane_has_original_pr_flags_and_local_candidates(self):
        self.assertEqual(lanes.modes("development"), lanes.modes("pr"))
        self.assertEqual(len(lanes.modes("development")), 33)
        for lane in lanes.modes("pr"):
            with self.subTest(lane=lane):
                self.select(lane)
                pr = lanes.describe(lane, "pr")
                dev = lanes.development_plan(self.env, SOURCE)
                self.assertEqual(dev, {**pr, "stage": "development",
                                       "common_fixtures": "FULL", "advisory_research": "RUN"})
                self.assertEqual(lanes.verify_env({**self.env, **dev["env"]}), dev)
                self.assertEqual(dev["candidate_a"], "unknown-lab" if lane == "scoped-unknown-lab" else "n2-a")
                self.assertEqual(dev["proof"], "PLAN_ONLY")

    def test_reject_foreign_protected_or_wrong_context(self):
        for key, value in (
            ("GITHUB_REPOSITORY", "other/boxweave"),
            ("GITHUB_REPOSITORY_ID", "1"),
            ("GITHUB_ACTIONS", "false"),
            ("RUNNER_ENVIRONMENT", "self-hosted"),
            ("GITHUB_EVENT_NAME", "pull_request"),
            ("GITHUB_EVENT_NAME", "push"),
            ("GITHUB_REF_TYPE", "tag"),
            ("GITHUB_REF_PROTECTED", "true"),
            ("GITHUB_REF_PROTECTED", ""),
            ("GITHUB_WORKFLOW_REF", "vanishs/boxweave/.github/workflows/v1-s2-native.yml@" + REF),
            ("GITHUB_SHA", "main"),
            ("BW_BUILD_CLAIM", "claim"),
            ("BW_RELEASE_ASSETS", "/tmp/assets"),
            ("BW_RELEASE_SEAL", "/tmp/seal"),
            ("BW_PR_NATIVE_BUILD", "/tmp/shared"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                lanes.development_plan({**self.env, key: value}, SOURCE)
        for ref in ("refs/heads/v1", "refs/heads/main", "refs/heads/release/v1.0.0-rc.22",
                    "refs/tags/v1.0.0", "refs/pull/235/merge", "refs/heads/random"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                lanes.development_plan({**self.env, "GITHUB_REF": ref,
                                        "GITHUB_WORKFLOW_REF": lanes.DEV_WORKFLOW + "@" + ref}, SOURCE)

    def test_refuses_wrong_source_lane_or_matrix(self):
        with self.assertRaises(ValueError):
            lanes.development_plan(self.env, "b" * 40)
        for lane in ("unknown", "scoped,scoped-noquota", '["scoped"]', ""):
            self.select(lane)
            with self.subTest(lane=lane), self.assertRaises(ValueError):
                lanes.development_plan(self.env, SOURCE)
        self.select("scoped", source="b" * 40)
        with self.assertRaises(ValueError):
            lanes.development_plan(self.env, SOURCE)
        self.select("scoped", release="true")
        with self.assertRaises(ValueError):
            lanes.development_plan(self.env, SOURCE)
        self.select("scoped")
        for flags in (lanes.describe("scoped-noquota", "development")["env"],
                      {**lanes.describe("scoped", "development")["env"], "P1B_S2_NOQUOTA": "1"},
                      {**lanes.describe("scoped", "development")["env"], "N2_DEVELOPMENT": "0"}):
            with self.assertRaises(ValueError):
                lanes.verify_env({**self.env, **flags})

    def test_pr_and_release_cannot_claim_dev_context(self):
        for stage, event in (("pr", "pull_request"), ("release", "push")):
            for lane in lanes.modes(stage):
                row = lanes.describe(lane, stage)
                self.assertEqual(lanes.verify_env({**row["env"], "GITHUB_EVENT_NAME": event}), row)
                with self.assertRaises(ValueError):
                    lanes.verify_env({**self.env, **row["env"], "GITHUB_EVENT_NAME": event})

    def test_common_fixture_partition_and_advisory_route(self):
        full = {"scoped", "scoped-retirement", "scoped-offline-empty",
                "scoped-offline-settled", "scoped-offline-original",
                "scoped-noquota", "scoped-physical-quota", "scoped-altpool",
                "scoped-unknown-lab", "scoped-sdk-compat", "scoped-auth-races"}
        self.assertEqual(lanes.PR_FULL_COMMON_MODES, full)
        self.assertEqual(len(lanes.modes("pr")) - len(full), 22)
        for stage in ("pr", "release", "development"):
            for lane in lanes.modes(stage):
                row = lanes.describe(lane, stage)
                expected = "FULL" if stage != "pr" or lane in full else "LANE_PREFLIGHT"
                self.assertEqual(row["common_fixtures"], expected)
                self.assertEqual(row["advisory_research"], "NOT_RUN" if stage == "pr" else "RUN")
        for func in (lanes.common_fixtures, lanes.advisory_research):
            with self.assertRaises(ValueError):
                func("unknown", "pr")
            with self.assertRaises(ValueError):
                func("scoped", "unknown")

    def test_actual_gate_rejects_missing_or_conflicting_common_evidence(self):
        # Exercise the actual read-only shell gate using original marker sets.
        # No native commands, no fake installed acceptance.
        basic = [
            "N2_CLEAN_BOOTSTRAP_ADDRESS_POOL=PASS 10.0.0.1/21 2045",
            "PR177_D3_INSTALLED_ABSENT_ISSUE_NO_EFFECT=PASS",
            "PR177_D2_INSTALLED_EMPTY_DIAGNOSTIC_COVERAGE=PASS",
            "PR177_D1_INSTALLED_MODE_AND_AUTHORITY=PASS",
            "PR177_D1_INSTALLED_NO_SERVICE_RESTART=PASS",
            "PR188_H4A_INSTALLED_PREFLIGHT=PASS",
        ]
        extended = ["PR188_H3A_" + m + "=PASS" for m in
                    ("WRAPPER", "REAL_OAUTH_RESUME", "INSTALLED_NO_EFFECT")]
        extended += ["PR188_" + m + "=PASS" for m in (
            "H3B_INSTALLED_DIAGNOSTIC", "H4B_INSTALLED_CAPACITY_PARITY",
            "H1A_ACTIVE_EMPTY", "H1A_OFFLINE_EMPTY", "H1B_ACTIVE_EMPTY",
            "H1B_OFFLINE_EMPTY", "H1B_UNTRUSTED_OBSERVER_NONROOT",
            "H1B_UNSAFE_STATE_STALE", "H1B_NEGATIVE_NO_EFFECT")]
        automatic = ["PR211_AUTOMATIC_EXEC_NO_REPLAY=PASS " + "a" * 32,
                     "PR211_SUITE_AUTOMATIC=PASS",
                     "PR211_INDEPENDENT_MCP_OPERATIONS=PASS",
                     "PR211_NEW_CREATE_AFTER_DISCARD=PASS"]
        noquota = [m + "=PASS" for m in ("PR178_N2_INSTALL", "PR178_N2_FRESH_ONLY",
                    "P1B_SCOPED_NOQUOTA_SEPARATE_EXT4_NO_PROJECT_QUOTA",
                    "P1B_SCOPED_NOQUOTA_INSTALLED_ROOT_AND_RESTRICTED_WARNING",
                    "P1B_SCOPED_NOQUOTA_INSTALLED_LIFECYCLE_NATIVE_ABSENCE")]
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "n2-installed.log"
            def gate(lane, rows, stage="pr"):
                env = {"PATH": os.environ["PATH"], "RUNNER_TEMP": temp,
                       "GITHUB_EVENT_NAME": "pull_request" if stage == "pr" else "push",
                       **lanes.describe(lane, stage)["env"]}
                log.write_text("\n".join(rows) + "\n")
                return subprocess.run(["bash", "scripts/pr191_n2_installed_gate.sh"],
                                      cwd=ROOT, env=env, capture_output=True).returncode

            lean = ["N2_COMMON_FIXTURES=LANE_PREFLIGHT", "N2_COMMON_EXTENDED=NOT_RUN"] + basic + automatic
            self.assertEqual(gate("scoped-pr211-automatic", lean), 0)
            for marker in lean:
                self.assertNotEqual(gate("scoped-pr211-automatic", [m for m in lean if m != marker]), 0)
            for extra in ("N2_COMMON_FIXTURES=FULL", "N2_COMMON_EXTENDED=NOT_RUN", extended[0]):
                self.assertNotEqual(gate("scoped-pr211-automatic", lean + [extra]), 0)
            full = ["N2_COMMON_FIXTURES=FULL"] + basic + extended + noquota
            for stage in ("pr", "release"):
                self.assertEqual(gate("scoped-noquota", full, stage), 0)
                for marker in extended:
                    self.assertNotEqual(gate("scoped-noquota", [m for m in full if m != marker], stage), 0)
                self.assertNotEqual(gate("scoped-noquota", full + ["N2_COMMON_EXTENDED=NOT_RUN"], stage), 0)
            self.assertNotEqual(gate("scoped-noquota", lean, "release"), 0)

    def test_workflow_is_manual_and_noncanonical(self):
        root = ROOT / ".github/workflows"
        caller = (root / "v1-native-development.yml").read_text()
        n2 = (root / "v1-n2-installed-lifecycle.yml").read_text()
        self.assertIn("on:\n  workflow_dispatch:", caller)
        for forbidden in ("  push:", "  pull_request:", "  schedule:", "secrets:", "write:", "environment:"):
            self.assertNotIn(forbidden, caller)
        self.assertIn("development: true", caller)
        self.assertIn('test "$LANE_PASS" = true', caller)
        self.assertIn("ref: ${{ github.sha }}", caller)
        dev = n2.split("      - name: Report single-lane development result", 1)[1].split(
            "      - name: Index mapped lane", 1)[0]
        self.assertIn("if: inputs.development", dev)
        self.assertIn("NATIVE_DEVELOPMENT_ONLY=PASS", dev)
        self.assertIn("passed=true", dev)
        self.assertNotIn("--ci-receipt", dev)
        self.assertNotIn("upload-artifact", dev)
        self.assertIn('if: "!inputs.development"', n2)
        self.assertIn("bash scripts/pr191_n2_installed_gate.sh", n2)
        self.assertIn("sh scripts/n2_installed_lifecycle.sh", n2)


if __name__ == "__main__":
    unittest.main()
