"""DuoDiscover explicit trigger, catalog, fidelity and counterexample checks."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context

SKILL = ".agents/skills/boxweave-duodiscover/SKILL.md"
ROUND = ROOT / ".agents/skills/boxweave-duodiscover/scripts/round.py"


def discover(query, limit=3):
    result, code = context.run(argparse.Namespace(
        path=[], query=query, limit=limit, all=False, compact=True), ROOT)
    if code:
        raise AssertionError(result)
    return result


def run_round(*args):
    return subprocess.run([sys.executable, str(ROUND), *args], cwd=ROOT,
                          capture_output=True, text=True)


class DuoDiscoverTests(unittest.TestCase):
    def test_bare_instruction_locates_skill_without_bdh(self):
        for query in ("DuoDiscover", "DuoDiscover优化", "DuoDiscover optimization"):
            with self.subTest(query=query):
                result = discover(query)
                self.assertEqual([row["id"] for row in result["assets"]],
                                 ["skill.boxweave-duodiscover"])
                self.assertNotIn("skill.bdh-optimize", [row["id"] for row in result["assets"]])
                self.assertIn("not authorization", result["note"])

    def test_discussion_quote_status_and_negation_do_not_locate(self):
        for query in (
            "Please explain DuoDiscover",
            'quoted "DuoDiscover"',
            "DuoDiscover status",
            "不要DuoDiscover",
            "DuoDiscover，只调查不修改",
            "BDH优化",
            "CI failure",
            "calendar",
        ):
            with self.subTest(query=query):
                ids = [row["id"] for row in discover(query, limit=8)["assets"]]
                if query == "BDH优化":
                    self.assertEqual(ids, ["skill.bdh-optimize"])
                elif query == "DuoDiscover，只调查不修改":
                    self.assertEqual(ids, ["skill.boxweave-duodiscover"])
                    self.assertEqual(discover(query).get("duodiscover_hint"),
                                     {"constraint": "READ_ONLY"})
                else:
                    self.assertNotIn("skill.boxweave-duodiscover", ids)

    def test_canonical_identity_and_locator(self):
        name, description = context.skill_header(ROOT / SKILL)
        self.assertEqual(name, "boxweave-duodiscover")
        self.assertIn("DuoDiscover", description)
        self.assertIn("explicit", description.lower())
        self.assertIn(SKILL, (ROOT / ".claude/skills/boxweave-duodiscover/SKILL.md").read_text())
        row = next(item for item in context.assets(ROOT) if item["id"] == "skill.boxweave-duodiscover")
        self.assertEqual(row["status"], "Explicit")
        self.assertEqual(row["canonical_path"], SKILL)

    def test_classify_start_discussion_and_dedup(self):
        started = json.loads(run_round("classify", "--query", "DuoDiscover").stdout)
        self.assertTrue(started["start_round"])
        discussed = json.loads(run_round("classify", "--query", "Please explain DuoDiscover").stdout)
        self.assertFalse(discussed["start_round"])
        blocked = json.loads(run_round("start", "--query", "Please explain DuoDiscover",
                                       "--baseline", "discuss-only").stdout)
        self.assertEqual(blocked["status"], "NOT_STARTED")
        baseline = "dedup-fixture-" + next(tempfile._get_candidate_names())
        first = json.loads(run_round("start", "--query", "DuoDiscover",
                                     "--baseline", baseline).stdout)
        self.assertEqual(first["status"], "STARTED")
        second = json.loads(run_round("start", "--query", "DuoDiscover",
                                      "--baseline", baseline).stdout)
        self.assertEqual(second["status"], "DEDUPED")
        self.assertEqual(second["previous"]["round_key"], first["round_key"])

    def test_faster_wrong_result_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps({
                "median_ns": 1000, "min_ns": 990, "max_ns": 1010,
                "max_alloc_bytes": 100, "correct": True, "ledger_digest": "aaa",
            }))
            candidate.write_text(json.dumps({
                "median_ns": 100, "min_ns": 90, "max_ns": 110,
                "max_alloc_bytes": 80, "correct": False, "ledger_digest": "bbb",
            }))
            result = json.loads(run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "FAIL_CORRECTNESS")
            self.assertFalse(result["success"])

    def test_proxy_rank_distortion_is_not_verified(self):
        pairs = {"pairs": [
            {"id": f"s{i}", "proxy": float(i), "true": float(10 - i)}
            for i in range(8)
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pairs.json"
            path.write_text(json.dumps(pairs))
            result = json.loads(run_round("fidelity", "--pairs", str(path), "--noise", "0.1").stdout)
            self.assertFalse(result["verified"])
            self.assertIn(result["status"], ("DRIFT", "UNVERIFIED"))

    def test_gain_inside_noise_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps({
                "median_ns": 1000, "min_ns": 980, "max_ns": 1020,
                "max_alloc_bytes": 100, "correct": True, "ledger_digest": "aaa",
            }))
            candidate.write_text(json.dumps({
                "median_ns": 990, "min_ns": 970, "max_ns": 1010,
                "max_alloc_bytes": 100, "correct": True, "ledger_digest": "aaa",
            }))
            result = json.loads(run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "WITHIN_NOISE")
            self.assertFalse(result["success"])

    def test_catalog_has_repeatable_real_task(self):
        catalog = json.loads((ROOT / ".agents/skills/boxweave-duodiscover/references/tasks.json").read_text())
        ids = [task["id"] for task in catalog["tasks"]]
        self.assertIn("native-ledger-proven-create", ids)
        task = next(item for item in catalog["tasks"] if item["id"] == "native-ledger-proven-create")
        self.assertGreaterEqual(task["budget"]["noise_repeats"], 2)
        self.assertTrue(task["allowed_paths"])
        self.assertTrue(task["correctness"])


if __name__ == "__main__":
    unittest.main()
