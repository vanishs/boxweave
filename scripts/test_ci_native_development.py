"""Single-lane development route contracts; no native effects."""
import json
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
                self.assertEqual(dev, {**pr, "stage": "development"})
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
