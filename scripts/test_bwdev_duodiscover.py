"""DuoDiscover explicit trigger, catalog, fidelity and counterexample checks."""
import argparse
import json
import os
import stat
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
ALLOWED = "internal/state/network_native_inventory.go"
sys.path.insert(0, str(ROUND.parent))
import round as duodiscover_round


def discover(query, limit=3):
    result, code = context.run(argparse.Namespace(
        path=[], query=query, limit=limit, all=False, compact=True), ROOT)
    if code:
        raise AssertionError(result)
    return result


def complete_report(**overrides):
    report = {
        "schema": 1,
        "fixture": "proven-create",
        "boxes": 1024,
        "repeats": 2,
        "samples_ns": [1000, 1100],
        "median_ns": 1050,
        "min_ns": 1000,
        "max_ns": 1100,
        "max_alloc_bytes": 100,
        "correct": True,
        "original_proof_all": True,
        "name_lineage_all": True,
        "fence_proof_all": True,
        "warmup_semantic_digest": "sem",
        "semantic_digest": "sem",
        "semantic": [{"UUID": "u1", "MAC": "02:16:3e:11:00:01", "IPv4": "10.243.16.3"}],
        "orphan_bindings": 0,
        "orphan_fences": 0,
        "unsettled": 0,
        "round_key": "round",
        "task": "native-ledger-proven-create",
        "baseline": "abc",
        "harness_digest": "harness",
        "workload": "ledger",
        "tests_ok": True,
        "tamper_ok": True,
    }
    report.update(overrides)
    return report


class DuoDiscoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"
        self.env = dict(os.environ, DUODISCOVER_STATE_DIR=str(self.state))

    def run_round(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, str(ROUND), *args], cwd=cwd or ROOT,
                              capture_output=True, text=True, env=env or self.env)

    def start_selected(self, baseline="cli-fixture"):
        started = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                            "--baseline", baseline).stdout)
        self.assertEqual(started["status"], "STARTED")
        selected = json.loads(self.run_round(
            "select", "--baseline", baseline, "--task", "native-ledger-proven-create",
            "--reason", "fixture").stdout)
        self.assertEqual(selected["status"], "SELECTED")
        return baseline

    def write_patch(self, text, name="change.diff"):
        path = Path(self.tmp.name) / name
        path.write_text(text)
        return path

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

    def test_classify_start_resume_dedup_and_frozen_select(self):
        started = json.loads(self.run_round("classify", "--query", "DuoDiscover").stdout)
        self.assertTrue(started["start_round"])
        discussed = json.loads(self.run_round("classify", "--query", "Please explain DuoDiscover").stdout)
        self.assertFalse(discussed["start_round"])
        blocked = json.loads(self.run_round("start", "--query", "Please explain DuoDiscover",
                                            "--baseline", "discuss-only").stdout)
        self.assertEqual(blocked["status"], "NOT_STARTED")
        baseline = "dedup-fixture-" + next(tempfile._get_candidate_names())
        first = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                          "--baseline", baseline).stdout)
        self.assertEqual(first["status"], "STARTED")
        resumed = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                            "--baseline", baseline).stdout)
        self.assertEqual(resumed["status"], "RESUMED")
        self.run_round("select", "--baseline", baseline, "--task", "native-ledger-proven-create",
                       "--reason", "first")
        overwrite = self.run_round("select", "--baseline", baseline, "--task",
                                   "native-ledger-proven-create", "--reason", "second")
        self.assertNotEqual(overwrite.returncode, 0)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "fixture")
        second = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                           "--baseline", baseline).stdout)
        self.assertEqual(second["status"], "DEDUPED")
        fresh = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                          "--baseline", baseline, "--fresh").stdout)
        self.assertEqual(fresh["status"], "STARTED")
        self.assertNotEqual(fresh["round_key"], first["round_key"])

    def test_unsupported_task_is_unavailable_and_sqlite_refuses_it(self):
        baseline = "unsupported-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        selected = json.loads(self.run_round(
            "select", "--baseline", baseline, "--task", "native-network-activity",
            "--reason", "no lab").stdout)
        self.assertEqual(selected["status"], "UNAVAILABLE")
        measured = self.run_round("measure-ledger", "--baseline", baseline, "--boxes", "2")
        self.assertNotEqual(measured.returncode, 0)

    def test_incomplete_reports_cannot_succeed(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps({"correct": True, "median_ns": 100}))
            candidate.write_text(json.dumps({"correct": True, "median_ns": 50}))
            result = json.loads(self.run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "INVALID_EVIDENCE")
            self.assertFalse(result["success"])

    def test_faster_wrong_result_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps(complete_report()))
            candidate.write_text(json.dumps(complete_report(
                median_ns=100, samples_ns=[90, 110], min_ns=90, max_ns=110, correct=False)))
            result = json.loads(self.run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "INVALID_EVIDENCE")
            self.assertFalse(result["success"])

    def test_changed_binding_with_same_flags_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps(complete_report()))
            candidate.write_text(json.dumps(complete_report(
                median_ns=100, samples_ns=[90, 110], min_ns=90, max_ns=110,
                semantic=[{"UUID": "u1", "MAC": "02:16:3e:11:00:99", "IPv4": "10.243.16.3"}],
                semantic_digest="other", warmup_semantic_digest="other")))
            result = json.loads(self.run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "FAIL_CORRECTNESS")
            self.assertFalse(result["success"])

    def test_gain_inside_noise_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps(complete_report(median_ns=1000, samples_ns=[980, 1020],
                                                           min_ns=980, max_ns=1020)))
            candidate.write_text(json.dumps(complete_report(median_ns=990, samples_ns=[970, 1010],
                                                            min_ns=970, max_ns=1010)))
            result = json.loads(self.run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate), "--noise", "0.02").stdout)
            self.assertEqual(result["status"], "WITHIN_NOISE")
            self.assertFalse(result["success"])

    def test_proxy_rank_distortion_is_not_verified(self):
        pairs = {"pairs": [
            {"id": f"s{i}", "proxy": float(i), "true": float(10 - i), "correct": True}
            for i in range(8)
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        result = json.loads(self.run_round("fidelity", "--pairs", str(path), "--noise", "0.1").stdout)
        self.assertFalse(result["verified"])
        self.assertIn(result["status"], ("DRIFT", "UNVERIFIED"))

    def test_noise_restricted_kendall_matches_paper_example(self):
        pairs = {"pairs": [
            {"id": "a", "proxy": 2, "true": 100, "correct": True},
            {"id": "b", "proxy": 1, "true": 101, "correct": True},
            {"id": "c", "proxy": 3, "true": 120, "correct": True},
            {"id": "d", "proxy": 4, "true": 140, "correct": True},
            {"id": "e", "proxy": 5, "true": 160, "correct": True},
            {"id": "f", "proxy": 6, "true": 180, "correct": True},
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        result = json.loads(self.run_round("fidelity", "--pairs", str(path), "--noise", "2").stdout)
        self.assertEqual(result["compared_pairs"], 14)
        self.assertEqual(result["kendall_tau"], 1)
        self.assertEqual(result["distinguishable_states"], 6)

    def test_incorrect_controls_are_rejected_from_fidelity(self):
        pairs = {"pairs": [
            {"id": "a", "proxy": 1, "true": 10, "correct": False, "control": True},
            {"id": "b", "proxy": 2, "true": 20, "correct": True},
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        result = json.loads(self.run_round("fidelity", "--pairs", str(path), "--noise", "1").stdout)
        self.assertEqual(result["status"], "UNVERIFIED")

    def test_slow_loop_rejects_bad_patches_without_invoking_go(self):
        baseline = self.start_selected("slow-loop-" + next(tempfile._get_candidate_names()))
        fake_bin = Path(self.tmp.name) / "bin"
        fake_bin.mkdir()
        marker = Path(self.tmp.name) / "go-invoked"
        go = fake_bin / "go"
        go.write_text("#!/bin/sh\necho invoked >> '%s'\nexit 99\n" % marker)
        go.chmod(go.stat().st_mode | stat.S_IEXEC)
        env = dict(self.env, PATH=str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        cases = {
            "empty": "",
            "outside": (
                "diff --git a/README.md b/README.md\n"
                "--- a/README.md\n+++ b/README.md\n"
                "@@ -1,1 +1,1 @@\n-BoxWeave\n+Changed\n"
            ),
            "mixed": (
                "diff --git a/internal/state/network_native_inventory.go b/internal/state/network_native_inventory.go\n"
                "--- a/internal/state/network_native_inventory.go\n"
                "+++ b/internal/state/network_native_inventory.go\n"
                "@@ -1,1 +1,1 @@\n-package state\n+package state\n"
                "diff --git a/README.md b/README.md\n"
                "--- a/README.md\n+++ b/README.md\n"
                "@@ -1,1 +1,1 @@\n-BoxWeave\n+Changed\n"
            ),
            "rename": (
                "diff --git a/internal/state/network_native_inventory.go b/internal/state/renamed.go\n"
                "similarity index 100%\n"
                "rename from internal/state/network_native_inventory.go\n"
                "rename to internal/state/renamed.go\n"
            ),
            "mode": (
                "diff --git a/internal/state/network_native_inventory.go b/internal/state/network_native_inventory.go\n"
                "old mode 100644\n"
                "new mode 100755\n"
            ),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                patch = self.write_patch(text, name + ".diff")
                worktree = Path(self.tmp.name) / ("wt-" + name)
                result = self.run_round(
                    "slow-loop", "--baseline", head, "--record-baseline", baseline,
                    "--worktree", str(worktree), "--patch", str(patch), env=env)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(marker.exists(), result.stdout + result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["status"], "REFUSED")

    def test_valid_unified_diff_is_accepted_by_inspection(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        edited = Path(self.tmp.name) / "edited.go"
        original = (ROOT / ALLOWED).read_text()
        edited.write_text(original.replace("package state\n", "package state\n// duodiscover inspection fixture\n", 1))
        diff = subprocess.run(
            ["git", "diff", "--no-index", "--", str(ROOT / ALLOWED), str(edited)],
            capture_output=True, text=True)
        lines = []
        for line in diff.stdout.splitlines(True):
            if line.startswith("diff --git "):
                lines.append(f"diff --git a/{ALLOWED} b/{ALLOWED}\n")
            elif line.startswith("--- "):
                lines.append(f"--- a/{ALLOWED}\n")
            elif line.startswith("+++ "):
                lines.append(f"+++ b/{ALLOWED}\n")
            else:
                lines.append(line)
        patch = self.write_patch("".join(lines), "valid.diff")
        result = duodiscover_round.inspect_patch(head, patch, {ALLOWED})
        self.assertEqual(result["status"], "ACCEPTED", result)
        self.assertEqual(result["paths"], [ALLOWED])
        relative = duodiscover_round.inspect_patch(head, Path("valid.diff"), {ALLOWED})
        # Relative resolution uses the process cwd; call from the temp dir.
        cwd = os.getcwd()
        try:
            os.chdir(self.tmp.name)
            relative = duodiscover_round.inspect_patch(head, "valid.diff", {ALLOWED})
        finally:
            os.chdir(cwd)
        self.assertEqual(relative["status"], "ACCEPTED", relative)

    def test_relative_patch_is_resolved_before_worktree(self):
        baseline = self.start_selected("relative-" + next(tempfile._get_candidate_names()))
        fake_bin = Path(self.tmp.name) / "bin-rel"
        fake_bin.mkdir()
        marker = Path(self.tmp.name) / "go-invoked-rel"
        go = fake_bin / "go"
        go.write_text("#!/bin/sh\necho invoked >> '%s'\nexit 99\n" % marker)
        go.chmod(go.stat().st_mode | stat.S_IEXEC)
        env = dict(self.env, PATH=str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
        patch = self.write_patch("", "relative.diff")
        result = self.run_round(
            "slow-loop", "--baseline", "HEAD", "--record-baseline", baseline,
            "--worktree", str(Path(self.tmp.name) / "wt-rel"),
            "--patch", "relative.diff", env=env, cwd=self.tmp.name)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(marker.exists())

    def test_even_sample_median_is_not_the_maximum(self):
        proc = subprocess.run(
            ["go", "run", str(ROOT / ".agents/skills/boxweave-duodiscover/scripts/ledger_measure.go"),
             "--boxes", "2", "--repeats", "2"],
            cwd=ROOT, env=dict(os.environ, CGO_ENABLED="1"), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(len(report["samples_ns"]), 2)
        expected = (report["samples_ns"][0] + report["samples_ns"][1]) // 2
        self.assertEqual(report["median_ns"], expected)
        self.assertEqual(report["warmup_semantic_digest"], report["semantic_digest"])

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
