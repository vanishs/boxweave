"""DuoDiscover explicit trigger, catalog, fidelity and counterexample checks."""
import argparse
import hashlib
import json
import os
import shutil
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
        "role": "baseline",
        "candidate_id": "baseline",
        "authoritative": True,
    }
    report.update(overrides)
    return report


class DuoDiscoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"
        self.env = dict(os.environ, DUODISCOVER_STATE_DIR=str(self.state),
                        DUODISCOVER_INVENTORY_SKIP_TESTS="1",
                        FIXTURE_MOCK_PACKAGES="1")

    def run_round(self, *args, env=None, cwd=None):
        command = [sys.executable, str(ROUND), *args]
        if (env or self.env).get("FIXTURE_MOCK_PACKAGES"):
            # Only this test process can replace the expensive package stage.
            fixture = """
import sys
sys.argv = sys.argv[1:]
sys.path.insert(0, __import__('os').path.dirname(sys.argv[0]))
import round as runner
runner.run_surrounding_package_tests = lambda _, contract, timeout: dict(
    correct=True, surrounding_ok=True, packages=runner.allowed_go_packages(contract), exit=0)
sys.exit(runner.main())
"""
            command[1:1] = ["-c", fixture]
        used = env or self.env
        if args and args[0] == "discover" and used.get("DUODISCOVER_INVENTORY_SKIP_TESTS") == "1":
            self.promote_fixture_skipped_suite()
        return subprocess.run(command, cwd=cwd or ROOT,
                              capture_output=True, text=True, env=used)

    def test_tool_setup_errors_do_not_confirm_oracles(self):
        for msg in ("Go: Unknown option: test", "go: cannot find main module",
                    "go: go.mod file not found"):
            payload = dict(correct=False, failure_kind="oracle", stderr_tail=msg)
            result = duodiscover_round.classify_python_check_failure(payload)
            self.assertEqual(result["failure_kind"], "harness")
        bad = subprocess.CompletedProcess([], 0, stdout="[]", stderr="")
        result = duodiscover_round.evaluation_object(bad)
        self.assertEqual(result["failure_kind"], "harness")
        self.assertIn("JSON object", result["error"])

    def test_decision_probe_can_promote_a_fifth_reader(self):
        from unittest.mock import patch
        r = duodiscover_round
        root = Path(self.tmp.name)
        origin = "internal/model/value.go"
        (root / origin).parent.mkdir(parents=True)
        (root / origin).write_text("package model\nfunc Allowed() bool { return true }\n")
        paths = ["internal/api/r%d.go" % i for i in range(5)]
        (root / paths[0]).parent.mkdir(parents=True)
        for path in paths:
            (root / path).write_text("package api\n// Allowed\n")
        (root / paths[-1]).write_text('package api\nimport "github.com/vanishs/boxweave/internal/model"\n'
                                      'func use() {\n if !model.Allowed() {\n return\n }\n}\n')
        with patch.object(r, "ROOT", root), patch.object(r, "git", return_value="\n".join(paths)), \
                patch.object(r, "touched_symbols", return_value=["Allowed"]):
            row = r.read_recent_product_files(paths=[origin])[0]
        self.assertEqual(row["decision_probe"]["caller"], paths[-1])
        self.assertEqual(row["sibling_readers"][0]["paths"][0], paths[-1])
        self.assertEqual(row["sibling_readers"][0]["omitted"], 1)

    def test_variant_sites_distinguish_methods_and_ignore_literals(self):
        sites = duodiscover_round.variant_sites
        py = ("class A:\n    def run(self): return gate()\n"
              "class B:\n    def run(self): return gate()\n# gate\nx = 'gate'\n")
        self.assertEqual(sites("a.py", py, "gate"), {"A.run": [2], "B.run": [4]})
        go = ("package p\n// gate\nfunc run() { gate() }\n"
              "var s = `gate`\nvar f = gate\n")
        self.assertEqual(sites("a.go", go, "gate"), {"func run": [3], "<package>": [5]})

    def test_variant_example_preserves_semantic_distinctions(self):
        shape = duodiscover_round.variant_shape
        for path, pattern in (("p.go", "if gate(x, x) == 0 {"), ("p.py", "if gate(x, x) == 0:")):
            base = shape(path, pattern, "gate")
            self.assertIsNotNone(base)
            self.assertEqual(base, shape(path, pattern.replace("x", "item"), "gate"))
            for changed in ("x, y", "x, x.value"):
                self.assertNotEqual(base, shape(path, pattern.replace("x, x", changed), "gate"))
            for changed in (pattern.replace("==", "!="), pattern.replace("0", "1")):
                self.assertNotEqual(base, shape(path, changed, "gate"))
        self.assertIsNone(shape("p.py", "# if gate(x, x) == 0:", "gate"))
        self.assertIsNone(shape("p.go", "// if gate(x, x) == 0 {", "gate"))

    def test_variants_compare_cross_file_sites_and_bound_history(self):
        root = Path(self.tmp.name) / "repo"
        runner = root / ROUND.relative_to(ROOT)
        runner.parent.mkdir(parents=True)
        shutil.copyfile(ROUND, runner)
        src = root / "scripts"
        src.mkdir()
        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
        git("init", "-q")
        for name in ("left", "right", "gone", "test_hidden"):
            (src / (name + ".py")).write_text("def reader(): return shared()\n")
        (src / "bad.py").write_text("def broken( shared\n")
        git("add", "scripts")
        git("-c", "user.name=fixture", "-c", "user.email=f@example.org", "commit", "-qm", "base")
        head = git("rev-parse", "HEAD")
        self.state.mkdir()
        for key in ("a", "b"):
            record = dict(round_key=key * 64, baseline=head)
            handoff = dict(record, outcome="NO_CHANGE", reason="old probe", retry="new input",
                           checked_blobs={"scripts/" + name + ".py": git("rev-parse", "HEAD:scripts/left.py")
                                          for name in ("left", "right")})
            if key == "b":
                handoff.update(baseline="wrong", reason="unrelated")
            (self.state / (key * 64 + ".json")).write_text(json.dumps(dict(record, handoff=handoff)))
        (src / "gone.py").unlink()
        (src / "left.py").write_text("def reader(): return shared() + 1\ndef extra(): return shared()\n")
        data = json.loads(subprocess.check_output(
            [sys.executable, str(runner), "variants", "shared"], env=self.env, cwd=root))
        rows = {row["path"]: row for row in data["rows"]}
        self.assertEqual(set(rows), {"scripts/left.py", "scripts/right.py", "scripts/gone.py"})
        self.assertEqual(rows["scripts/gone.py"]["sites"][0]["counts"], [1, 0])
        self.assertEqual(rows["scripts/left.py"]["sites"][0]["counts"], [0, 1])
        self.assertEqual(rows["scripts/left.py"]["previous"]["source"], "recheck")
        self.assertEqual(rows["scripts/right.py"]["previous"]["source"], "unchanged")
        self.assertEqual(rows["scripts/right.py"]["previous"]["reason"], "old probe")
        self.assertEqual(data["skipped"], ["scripts/bad.py"])
        self.assertEqual(data["test_hints"], ["scripts/test_hidden.py"])
        args = [sys.executable, str(runner), "variants", "shared", "--example"]
        data = json.loads(subprocess.check_output(args + ["scripts/left.py:1"], env=self.env, cwd=root))
        self.assertEqual(data["rows"][0]["path"], "scripts/right.py")
        matches = {r["path"]: r["example_matches"]["counts"] for r in data["rows"]}
        self.assertEqual(matches, {"scripts/left.py": [1, 0], "scripts/right.py": [1, 1],
                                   "scripts/gone.py": [1, 0]})
        for invalid in ("scripts/left.py:2", "../other.py:1"):
            self.assertNotEqual(subprocess.run(args + [invalid], env=self.env, cwd=root,
                                               capture_output=True).returncode, 0)

    def test_diagnostic_probe_is_read_only(self):
        src = Path(self.tmp.name) / "sample.py"
        src.write_text("raise RuntimeError()\ndef g(): return 1\ndef f(): return g()\ndef h(): return f()\n")
        proc = self.run_round("diagnostic", str(src), "f")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIsNone(data["verdict"])
        self.assertEqual(data["local_edges"], [["g", 2], ["h", 4]])
        self.assertEqual(data["source"], "def f(): return g()")
        self.assertNotEqual(self.run_round("diagnostic", str(src), "missing").returncode, 0)
        self.assertFalse(self.state.exists())

    def promote_fixture_skipped_suite(self):
        # Fixture rounds skip the broad suite for speed. Production focused
        # discovery uses a different skip note and must not inherit this pass.
        for name in ("last-inventory.json", "pending-inventory.json"):
            path = self.state / name
            if not path.is_file():
                continue
            payload = json.loads(path.read_text())
            output = payload.get("output") if isinstance(payload.get("output"), dict) else payload
            tests = ((output.get("defect_survey") or {}).get("source_tests")
                     or ((output.get("survey") or {}).get("defect_survey") or {}).get("source_tests")
                     or {})
            note = str(tests.get("note") or "")
            if tests.get("state") == "SKIPPED" and "skipped the source test run" in note:
                tests["state"] = "PASSED"
                tests["note"] = "Fixture suite promotion after an explicit test skip."
                path.write_text(json.dumps(payload))

    def start_selected(self, baseline="cli-fixture"):
        started = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                            "--baseline", baseline).stdout)
        self.assertEqual(started["status"], "STARTED")
        self.record_opportunity(baseline, "native ledger " + baseline,
                                family="source-latency", surface="state-reads")
        selected = json.loads(self.run_round(
            "select", "--baseline", baseline, "--task", "native-ledger-proven-create",
            "--reason", "fixture").stdout)
        self.assertEqual(selected["status"], "SELECTED")
        return baseline

    def write_patch(self, text, name="change.diff"):
        path = Path(self.tmp.name) / name
        path.write_text(text)
        return path

    def dry_run_contract(self, baseline, path):
        contract = json.loads(Path(path).read_text())
        if contract.get("evaluator") == "frozen-check" and not contract.get("repaired_behavior"):
            contract["repaired_behavior"] = (
                "The frozen check accepts the repaired behavior after the intended fix.")
            Path(path).write_text(json.dumps(contract))
        result = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def catalog_leads(self, chosen, family="correctness-reliability", surface="state-reads"):
        leads = [
            {
                "lead": chosen,
                "family": family,
                "surface": surface,
                "cost": chosen,
                "status": "candidate",
                "why": "chosen fixture lead compared createNameLineageOK and issuesRenameChainReaches",
            },
            {
                "lead": "unrelated helper",
                "family": "source-latency",
                "surface": "ci-tests",
                "cost": "unrelated helper",
                "status": "candidate",
                "why": "different family and surface",
            },
            {
                "lead": "recovery fixture",
                "family": "correctness-reliability",
                "surface": "recovery-unknown",
                "cost": "recovery fixture",
                "status": "skip",
                "why": "compared createNameLineageOK and issuesRenameChainReaches after reading internal/state/create_name_lineage.go; not this fixture",
            },
        ]
        last = self.state / "last-handoff.json"
        if last.is_file():
            previous = (json.loads(last.read_text()).get("opportunity") or {}).get("chosen")
            if previous and previous != chosen and previous not in [row["lead"] for row in leads]:
                leads.append({
                    "lead": previous,
                    "family": "source-latency",
                    "surface": "mcp-tools",
                    "cost": previous,
                    "status": "covered",
                    "why": "last handoff topic is not this fixture",
                })
        return leads

    def recent_source_files(self):
        files = list(duodiscover_round.recent_product_files())
        extras = [
            "internal/state/create_name_lineage.go",
            "internal/state/activity_network_issues.go",
        ]
        for path in extras:
            if path not in files and (ROOT / path).is_file():
                files.append(path)
        if not files:
            self.fail("recent source fixture needs at least one product file")
        return files[:2] if len(files) >= 2 else files

    def opportunity_payload(self, chosen="controlled fixture",
                            family="correctness-reliability", surface="state-reads"):
        source_files = self.recent_source_files()
        return {
            "chosen": chosen,
            "family": family,
            "surface": surface,
            "cost": chosen if chosen != "controlled fixture" else "controlled fixture",
            "reason": "controlled test opportunity",
            "leads": self.catalog_leads(chosen, family, surface),
            "surveyed_surfaces": [surface, "ci-tests", "recovery-unknown"],
            "rejected": [{
                "lead": "unrelated helper",
                "family": "source-latency",
                "surface": "ci-tests",
                "cost": "unrelated helper",
                "why": "not this fixture",
            }],
            "defect_inspection": {
                "checked": ["correctness-refusal", "recovery-unknown", "ci-tests", "recent_source"],
                "outcome": "none_found",
                "recent_source_files": source_files,
                "compared_readers": ["createNameLineageOK", "issuesRenameChainReaches"],
                "evidence": "read " + source_files[0] + " and compared createNameLineageOK with issuesRenameChainReaches",
            },
            "feasibility": "source checkout",
        }

    def closeout_payload(self, status="closed", remaining=None, family="correctness-reliability",
                         fact="controlled fixture"):
        remaining = list(remaining or [])
        readers = [
            {
                "reader": "createNameLineageOK",
                "agrees": "createNameLineageOK" not in remaining,
                "evidence": "createNameLineageOK remeasured on the confirmed candidate",
            },
            {
                "reader": "issuesRenameChainReaches",
                "agrees": "issuesRenameChainReaches" not in remaining,
                "evidence": "issuesRenameChainReaches remeasured on the confirmed candidate",
            },
        ]
        payload = {
            "fact": fact,
            "tree": "confirmed-candidate",
            "readers": readers,
            "remaining": remaining,
            "status": status,
            "stop_reason": (
                "sibling readers of the chosen fact agree"
                if status == "closed"
                else "remaining sibling readers still disagree"
                if status == "remaining"
                else "remaining sibling repair is blocked"
            ),
        }
        if family in {"source-latency", "engineering-efficiency", "maintainability"}:
            payload["remaining_gain"] = "material" if status == "remaining" else "within_noise"
        return payload

    def record_closeout(self, baseline, status="closed", remaining=None,
                        family="correctness-reliability", fact="controlled fixture"):
        payload = self.closeout_payload(status, remaining, family, fact)
        path = Path(self.tmp.name) / ("closeout-" + status + ".json")
        path.write_text(json.dumps(payload))
        recorded = self.run_round("closeout", "--baseline", baseline, "--evidence", str(path))
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        return json.loads(recorded.stdout)

    def record_opportunity(self, baseline, chosen="controlled fixture",
                           family="correctness-reliability", surface="state-reads"):
        payload = self.opportunity_payload(chosen, family=family, surface=surface)
        path = Path(self.tmp.name) / ("opportunity-" + baseline.replace("/", "_") + ".json")
        path.write_text(json.dumps(payload))
        recorded = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        return json.loads(recorded.stdout)

    def seed_noise(self, baseline, sigma=0.02):
        records = [path for path in self.state.glob("*.json")
                   if path.name not in {"pending-inventory.json", "last-inventory.json"}]
        self.assertTrue(records)
        path = max(records, key=lambda item: item.stat().st_mtime)
        record = json.loads(path.read_text())
        record["sigma_hat"] = sigma
        record["noise_model"] = "a1"
        record["noise_df"] = 2
        record["frozen_noise_ratio"] = max(2.0 * sigma, 0.01)
        record["phase"] = "SCREEN"
        path.write_text(json.dumps(record, indent=2) + "\n")
        return record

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

    def test_begin_read_only_and_focused_resume(self):
        for query in ("DuoDiscover status", "fix a known bug", "不要DuoDiscover"):
            view = json.loads(self.run_round("begin", "--query", query).stdout)
            self.assertEqual(view["status"], "NOT_STARTED")
        self.assertFalse(self.state.exists())
        args = ("begin", "--query", "DuoDiscover")
        first = json.loads(self.run_round(*args).stdout)
        self.assertEqual(first["route"], "focused")
        self.assertEqual(first["inventory"]["source_tests"], "SKIPPED")
        path = Path(first["inventory"]["details"])
        saved = path.read_bytes()
        resumed = json.loads(self.run_round(*args).stdout)
        self.assertEqual(resumed["route"], "resume")
        self.assertEqual(resumed["round_key"], first["round_key"])
        self.assertEqual(resumed["next_step"]["state"], "in_progress")
        self.assertNotIn("inventory", resumed)
        self.assertEqual(saved, path.read_bytes())

    def test_begin_keeps_full_recorded_trace(self):
        proc = self.run_round("begin", "--query", "DuoDiscover DuoDiscover")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        view = json.loads(proc.stdout)
        self.assertEqual(view["route"], "recorded")
        self.assertGreater(view["underlying_stdout_bytes"], len(proc.stdout.encode()))
        self.assertNotIn("survey", view["inventory"])
        path = self.state / view["round_key"] / "debug" / "events.jsonl"
        events = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual([e["step"] for e in events], ["start", "inventory"])
        self.assertIn("survey", events[1]["output"])
        self.assertFalse(events[1]["input"].get("focus"))
        self.assertEqual(events[1]["output"]["baseline"], view["baseline"])

    def test_begin_invalid_signals_preserves_start(self):
        args = ("begin", "--query", "DuoDiscover")
        signals = Path(self.tmp.name) / "signals.json"
        signals.write_text(json.dumps(dict(sha="stale", counts=[])))
        result = self.run_round(*args, "--signals", str(signals))
        self.assertNotEqual(result.returncode, 0)
        partial = json.loads(result.stdout)
        self.assertIn("error", partial)
        self.assertNotIn("inventory", partial)
        self.assertEqual(json.loads(self.run_round(*args).stdout)["round_key"], partial["round_key"])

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
        self.record_opportunity(baseline, "native-ledger-proven-create",
                                family="source-latency", surface="state-reads")
        self.run_round("select", "--baseline", baseline, "--task", "native-ledger-proven-create",
                       "--reason", "first")
        overwrite = self.run_round("select", "--baseline", baseline, "--task",
                                   "native-ledger-proven-create", "--reason", "second")
        self.assertNotEqual(overwrite.returncode, 0)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "fixture")
        second = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                           "--baseline", baseline).stdout)
        self.assertEqual(second["status"], "STARTED")
        self.assertNotEqual(second["round_key"], first["round_key"])

    def test_unsupported_task_is_unavailable_and_sqlite_refuses_it(self):
        baseline = "unsupported-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        contract = {
            "family": "installed-native",
            "title": "Installed native_network activity view",
            "workload": "installed native_network view",
            "primary_metric": "median wall time of the installed view",
            "correctness": ["Source SQLite timing is not installed evidence."],
            "allowed_paths": ["internal/control/network_native_activity.go"],
            "evaluator": "none",
            "unavailable_reason": "no matching installed candidate",
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 3600,
            },
        }
        path = Path(self.tmp.name) / "installed.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(baseline, "installed native view",
                                family="installed-native", surface="network-connectivity")
        selected = json.loads(self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "no lab").stdout)
        self.assertEqual(selected["status"], "UNAVAILABLE")
        finished = self.run_round("finish", "--baseline", baseline, "--outcome", "UNAVAILABLE",
                                  "--reason", "no lab", "--retry", "retry when the lab returns")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual(json.loads(finished.stdout)["handoff"]["retry"], "retry when the lab returns")
        measured = self.run_round("measure-ledger", "--baseline", baseline)
        self.assertNotEqual(measured.returncode, 0)

    def test_incomplete_reports_cannot_succeed(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps({"correct": True, "median_ns": 100}))
            candidate.write_text(json.dumps({"correct": True, "median_ns": 50}))
            result = json.loads(self.run_round(
                "compare", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate)).stdout)
            self.assertEqual(result["status"], "NON_AUTHORITATIVE")
            self.assertFalse(result["success"])
            verdict = self.run_round(
                "verdict", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate))
            self.assertNotEqual(verdict.returncode, 0)

    def test_faster_wrong_result_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            candidate = Path(tmp) / "candidate.json"
            baseline.write_text(json.dumps(complete_report()))
            candidate.write_text(json.dumps(complete_report(
                median_ns=100, samples_ns=[90, 110], min_ns=90, max_ns=110, correct=False)))
            result = json.loads(self.run_round(
                "compare", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate)).stdout)
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "NON_AUTHORITATIVE")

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
                "compare", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate)).stdout)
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
                "compare", "--baseline-json", str(baseline),
                "--candidate-json", str(candidate)).stdout)
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "NON_AUTHORITATIVE")

    def screening_fixture(self):
        budget = dict(wall_clock_seconds=600, true_evals=20, reserve_final_retests=2)
        full = dict(ns=20000000000, calls=2)
        fast = dict(ns=1000000000, calls=1)
        return dict(started_at=int(__import__("time").time()), phase="SCREEN", status="STARTED",
                    noise_model="a1", true_cost=full, usable_true_cost=full,
                    contract=dict(decision="performance", expensive_evaluation=True, budget=budget),
                    yardstick=dict(status="untested", cost=fast, usable_cost=fast, scores={}),
                    evaluations=[dict(candidate_id=str(i), median_ns=i+1, correct=True) for i in range(6)])

    def test_search_economics_reuse_and_strict_break_even(self):
        r = duodiscover_round
        record = self.screening_fixture()
        advice = r.search_advice(record)
        self.assertEqual(advice["action"], "calibrate")
        self.assertEqual(advice["rescore_existing"], list("012345"))
        self.assertEqual(advice["minimum_seconds"], 37)
        self.assertEqual(advice["reserve_seconds"], 20)
        # Four future probes plus six rescored states cost exactly one avoided call.
        tie = r.screen_projection(record, advice, (4, 1, 0))
        self.assertEqual(tie["minimum_skips"], 2)
        self.assertEqual(tie["action"], "direct")
        self.assertEqual(r.screen_projection(record, advice, (4, 2, 0))["action"], "calibrate")
        self.assertEqual(r.screen_projection(record, advice, (4, 2, 11))["action"], "direct")
        self.assertEqual(r.screen_projection(record, advice, (40, 2, 0))["action"], "reduce_scope")
        with self.assertRaises(SystemExit):
            r.screen_projection(record, advice, (4, 4, 0))
        record["evaluations"].append(dict(candidate_id="0", correct=False))
        advice = r.search_advice(record)
        self.assertNotIn("0", advice["rescore_existing"])
        self.assertEqual(advice["minimum_new_states"], 1)
        self.assertEqual(r.screen_projection(record, advice, (4, 2, 0))["action"], "direct")

    def test_search_economics_before_setup_and_cli(self):
        r = duodiscover_round
        record = self.screening_fixture()
        record.pop("yardstick")
        advice = r.search_advice(record)
        self.assertEqual(r.screen_projection(record, advice, (4, 2, 20))["action"], "direct")
        plan = r.screen_projection(record, advice, (4, 2, 5))
        self.assertTrue(plan["lower_bound_only"])
        self.assertEqual(plan["action"], "measure_costs")
        self.assertNotIn("proxy_seconds", plan)
        started = json.loads(self.run_round("start", "--baseline", "economics").stdout)
        path = self.state / (started["round_key"] + ".json")
        saved = path.read_bytes()
        status = self.run_round("status", "--brief", "--baseline", "economics", "--screen-plan", "4", "2", "5")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["projection"]["action"], "inspect")
        self.assertEqual(saved, path.read_bytes())

    def test_search_economics_preserves_time_and_slot_reserves(self):
        from unittest.mock import patch
        r = duodiscover_round
        record = self.screening_fixture()
        contract = record["contract"]
        record["round_budget"] = dict(contract["budget"], reserve_final_retests=3)
        with patch.object(r, "remaining_seconds", return_value=30):
            self.assertEqual(r.search_advice(record)["action"], "stop_screening")
            with self.assertRaisesRegex(SystemExit, "final retest time"):
                r.yardstick_timeout(record, contract)
        with patch.object(r, "remaining_seconds", return_value=50):
            self.assertEqual(r.yardstick_timeout(record, contract), 20)
        record["check_restarts"] = [dict(true_evals_used=17)]
        with self.assertRaisesRegex(SystemExit, "screening budget"):
            r.yardstick_timeout(record, contract)
        record["phase"] = "FINAL_RETEST"
        self.assertTrue(r.budget_remaining(record, contract, final_retest=True)[0])
        self.assertEqual(r.search_advice(record)["action"], "confirm")

    def test_search_economics_does_not_promote_untrusted_scores(self):
        r = duodiscover_round
        record = self.screening_fixture()
        yard = record["yardstick"]
        yard.update(scores={str(i): i for i in range(6)}, status="validated")
        self.assertEqual(r.search_advice(record)["action"], "proxy_screen")
        yard["failed_streak"] = 2
        self.assertEqual(r.search_advice(record)["action"], "direct")
        yard.update(failed_streak=0, status="invalidated")
        self.assertEqual(r.search_advice(record)["action"], "direct_or_rebuild")
        record["contract"]["decision"] = "correctness"
        self.assertEqual(r.search_advice(record)["action"], "direct")

    def test_proxy_rank_distortion_is_not_verified(self):
        pairs = {"pairs": [
            {"id": f"s{i}", "candidate_id": f"c{i}", "proxy": float(i),
             "true": float(10 - i), "correct": True}
            for i in range(8)
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        baseline = "fidelity-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.seed_noise(baseline)
        result = json.loads(self.run_round("fidelity", "--pairs", str(path),
                                           "--baseline", baseline).stdout)
        self.assertFalse(result["verified"])
        self.assertIn(result["status"], ("DRIFT", "UNVERIFIED"))

    def test_noise_restricted_kendall_matches_paper_example(self):
        pairs = {"pairs": [
            {"id": "a", "candidate_id": "ca", "proxy": 2, "true": 100, "correct": True},
            {"id": "b", "candidate_id": "cb", "proxy": 1, "true": 101, "correct": True},
            {"id": "c", "candidate_id": "cc", "proxy": 3, "true": 120, "correct": True},
            {"id": "d", "candidate_id": "cd", "proxy": 4, "true": 140, "correct": True},
            {"id": "e", "candidate_id": "ce", "proxy": 5, "true": 160, "correct": True},
            {"id": "f", "candidate_id": "cf", "proxy": 6, "true": 180, "correct": True},
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        baseline = "kendall-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.seed_noise(baseline, 0.002)
        result = json.loads(self.run_round("fidelity", "--pairs", str(path),
                                           "--baseline", baseline).stdout)
        self.assertEqual(result["compared_pairs"], 14)
        self.assertEqual(result["kendall_tau"], 1)
        self.assertEqual(result["distinguishable_states"], 6)

    def test_incorrect_controls_are_rejected_from_fidelity(self):
        pairs = {"pairs": [
            {"id": "a", "candidate_id": "ca", "proxy": 1, "true": 10, "correct": False, "control": True},
            {"id": "b", "candidate_id": "cb", "proxy": 2, "true": 20, "correct": True},
        ]}
        path = Path(self.tmp.name) / "pairs.json"
        path.write_text(json.dumps(pairs))
        baseline = "control-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.seed_noise(baseline)
        result = json.loads(self.run_round("fidelity", "--pairs", str(path),
                                           "--baseline", baseline).stdout)
        self.assertEqual(result["status"], "UNVERIFIED")

    def test_slow_loop_rejects_bad_patches_without_invoking_go(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        baseline = self.start_selected(head)
        fake_bin = Path(self.tmp.name) / "bin"
        fake_bin.mkdir()
        marker = Path(self.tmp.name) / "go-invoked"
        go = fake_bin / "go"
        go.write_text("#!/bin/sh\necho invoked >> '%s'\nexit 99\n" % marker)
        go.chmod(go.stat().st_mode | stat.S_IEXEC)
        env = dict(self.env, PATH=str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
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
                    "slow-loop", "--baseline", baseline,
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

    def test_applied_delta_is_checked_before_go(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        baseline = self.start_selected(head)
        fake_bin = Path(self.tmp.name) / "bin-delta"
        fake_bin.mkdir()
        marker = Path(self.tmp.name) / "go-invoked-delta"
        go = fake_bin / "go"
        go.write_text("#!/bin/sh\necho invoked >> '%s'\nexit 99\n" % marker)
        go.chmod(go.stat().st_mode | stat.S_IEXEC)
        env = dict(self.env, PATH=str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
        edited = Path(self.tmp.name) / "delta.go"
        original = (ROOT / ALLOWED).read_text()
        edited.write_text(original.replace("package state\n", "package state\n// applied delta fixture\n", 1))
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
        patch = self.write_patch("".join(lines), "delta.diff")
        result = self.run_round(
            "slow-loop", "--baseline", baseline,
            "--worktree", str(Path(self.tmp.name) / "wt-delta"),
            "--patch", str(patch), env=env)
        self.assertTrue(marker.exists(), result.stdout + result.stderr)
        self.assertNotEqual(json.loads(result.stdout).get("status"), "REFUSED")

    def test_relative_patch_is_resolved_before_worktree(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        baseline = self.start_selected(head)
        fake_bin = Path(self.tmp.name) / "bin-rel"
        fake_bin.mkdir()
        marker = Path(self.tmp.name) / "go-invoked-rel"
        go = fake_bin / "go"
        go.write_text("#!/bin/sh\necho invoked >> '%s'\nexit 99\n" % marker)
        go.chmod(go.stat().st_mode | stat.S_IEXEC)
        env = dict(self.env, PATH=str(fake_bin) + os.pathsep + os.environ.get("PATH", ""))
        patch = self.write_patch("", "relative.diff")
        result = self.run_round(
            "slow-loop", "--baseline", baseline,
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

    def seed_bound_round(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.start_selected(head)
        record = self.seed_noise(head, 0.04)
        record["evaluations"] = [
            {"role": "baseline", "candidate_id": "baseline", "median_ns": 1050,
             "min_ns": 1000, "max_ns": 1100, "correct": True},
            {"role": "candidate", "candidate_id": "cand", "median_ns": 500, "correct": True},
        ]
        path = self.state / (record["round_key"] + ".json")
        path.write_text(json.dumps(record, indent=2) + "\n")
        return head, record

    def bound_pair(self, record, **candidate_overrides):
        common = dict(
            round_key=record["round_key"], task=record["selected_task"],
            baseline=record["baseline"], harness_digest=record["harness_digest"],
            workload=record["workload"],
        )
        baseline = complete_report(role="baseline", candidate_id="baseline", **common)
        candidate = complete_report(role="candidate", candidate_id="cand",
                                    median_ns=500, samples_ns=[490, 510],
                                    min_ns=490, max_ns=510, **common)
        candidate.update(candidate_overrides)
        return baseline, candidate

    def final_pair(self, record, **candidate_overrides):
        baseline, candidate = self.bound_pair(record, **candidate_overrides)
        baseline["role"] = "final-baseline"
        candidate["role"] = "final-candidate"
        return baseline, candidate

    def record_reports(self, record, *reports):
        evaluations = []
        for report in reports:
            evaluations.append({
                "role": report["role"],
                "candidate_id": report["candidate_id"],
                "median_ns": report["median_ns"],
                "samples_ns": list(report["samples_ns"]),
                "correct": report["correct"],
                "report_digest": duodiscover_round.report_digest(report),
            })
        record["evaluations"] = evaluations
        record["evaluation_reports"] = list(reports)
        record["phase"] = "FINAL_RETEST"
        record["nominated_diff"] = reports[-1]["candidate_id"]
        path = self.state / (record["round_key"] + ".json")
        path.write_text(json.dumps(record, indent=2) + "\n")
        return record

    def test_authoritative_verdict_rejects_unbound_or_fabricated_evidence(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.bound_pair(record)
        cases = {
            "omitted-bindings": {k: v for k, v in candidate.items() if k not in {"round_key", "task", "harness_digest"}},
            "false-tests": dict(candidate, tests_ok=False),
            "false-tamper": dict(candidate, tamper_ok=False),
            "fabricated-median": dict(candidate, median_ns=50),
            "wrong-workload": dict(candidate, workload="other"),
        }
        for name, payload in cases.items():
            with self.subTest(name=name):
                base_path = Path(self.tmp.name) / f"{name}-base.json"
                cand_path = Path(self.tmp.name) / f"{name}-cand.json"
                base_path.write_text(json.dumps(baseline))
                cand_path.write_text(json.dumps(payload))
                result = json.loads(self.run_round(
                    "verdict", "--baseline", head, "--baseline-json", str(base_path),
                    "--candidate-json", str(cand_path)).stdout)
                self.assertFalse(result["success"])
                self.assertNotEqual(result["status"], "SUCCESS")

    def test_terminal_measure_repeated_finish_and_reserve_misuse(self):
        baseline = "life-" + next(tempfile._get_candidate_names())
        self.start_selected(baseline)
        finished = self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                                  "--reason", "fixture")
        self.assertEqual(finished.returncode, 0)
        again = self.run_round("finish", "--baseline", baseline, "--outcome", "FAILED",
                               "--reason", "again")
        self.assertNotEqual(again.returncode, 0)
        measured = self.run_round("measure-ledger", "--baseline", baseline)
        self.assertNotEqual(measured.returncode, 0)
        live = "reserve-" + next(tempfile._get_candidate_names())
        self.start_selected(live)
        reserved = self.run_round("measure-ledger", "--baseline", live, "--final-retest")
        self.assertNotEqual(reserved.returncode, 0)
        completed = self.run_round("finish", "--baseline", live, "--outcome", "COMPLETED",
                                   "--reason", "no evidence")
        self.assertNotEqual(completed.returncode, 0)

    def test_timeout_and_changed_harness_are_refused(self):
        baseline = "timeout-" + next(tempfile._get_candidate_names())
        self.start_selected(baseline)
        path = next(path for path in self.state.glob("*.json")
                    if path.name not in {"pending-inventory.json", "last-inventory.json"})
        record = json.loads(path.read_text())
        record["started_at"] = int(__import__("time").time()) - 10_000
        path.write_text(json.dumps(record, indent=2) + "\n")
        timed = self.run_round("measure-ledger", "--baseline", baseline)
        self.assertNotEqual(timed.returncode, 0)
        live = "harness-" + next(tempfile._get_candidate_names())
        self.start_selected(live)
        path = max((path for path in self.state.glob("*.json")
                    if path.name not in {"pending-inventory.json", "last-inventory.json"}),
                   key=lambda item: item.stat().st_mtime)
        record = json.loads(path.read_text())
        record["harness_digest"] = "changed"
        path.write_text(json.dumps(record, indent=2) + "\n")
        changed = self.run_round("measure-ledger", "--baseline", live)
        self.assertNotEqual(changed.returncode, 0)

    def test_dirty_checkout_does_not_replace_the_recorded_commit(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.start_selected(head)
        target = ROOT / ALLOWED
        original = target.read_text()
        self.addCleanup(lambda: target.write_text(original))
        target.write_text(original + "\n// dirty checkout fixture\n")
        dirty = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"], text=True)
        self.assertIn(ALLOWED, dirty)
        result = self.run_round("measure-ledger", "--baseline", head, "--explore")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["authoritative"])
        self.assertEqual(payload["role"], "exploratory")
        self.assertEqual(payload["boxes"], 1024)
        self.assertTrue(payload.get("tests_ok"), payload)
        self.assertTrue(payload["correct"], payload)

    def test_ledger_helper_state_suite_timeout_covers_slow_ci(self):
        self.assertGreaterEqual(duodiscover_round.STATE_TEST_TIMEOUT, 600)
        source = ROUND.read_text()
        self.assertIn('"-timeout", f"{STATE_TEST_TIMEOUT}s"', source)
        self.assertNotIn(
            '["go", "test", "-count=1", "./internal/state", "-timeout", "180s"]',
            source,
        )

    def test_patch_identity_is_the_inspected_bytes(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        edited = Path(self.tmp.name) / "identity.go"
        original = (ROOT / ALLOWED).read_text()
        edited.write_text(original.replace("package state\n", "package state\n// patch identity fixture\n", 1))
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
        patch = self.write_patch("".join(lines), "identity.diff")
        inspected = duodiscover_round.inspect_patch(head, patch, {ALLOWED})
        self.assertEqual(inspected["status"], "ACCEPTED", inspected)
        self.assertEqual(inspected["patch_digest"], __import__("hashlib").sha256(patch.read_bytes()).hexdigest())
        patch.write_text(patch.read_text() + "\n")
        changed = duodiscover_round.inspect_patch(head, patch, {ALLOWED})
        self.assertNotEqual(changed.get("patch_digest"), inspected["patch_digest"])

    def test_mismatched_candidate_baseline_is_refused(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.start_selected(head)
        patch = self.write_patch("", "mismatch.diff")
        result = self.run_round(
            "slow-loop", "--baseline", head, "--candidate-baseline", "0" * 40,
            "--worktree", str(Path(self.tmp.name) / "wt-mismatch"),
            "--patch", str(patch))
        self.assertNotEqual(result.returncode, 0)

    def test_families_are_boundaries_and_sqlite_is_only_a_helper(self):
        families = json.loads((ROOT / ".agents/skills/boxweave-duodiscover/references/families.json").read_text())
        ids = [family["id"] for family in families["families"]]
        self.assertGreaterEqual(len(ids), 5)
        self.assertIn("source-latency", ids)
        self.assertIn("mcp-usability", ids)
        mcp = next(family for family in families["families"] if family["id"] == "mcp-usability")
        self.assertEqual(mcp["kind"], "mcp")
        self.assertNotIn("inapplicable_when", mcp)
        self.assertIn("maintainability", ids)
        helper = next(item for item in families["helpers"] if item["id"] == "native-ledger-proven-create")
        self.assertEqual(helper["evaluator"], "sqlite-ledger")
        self.assertGreaterEqual(helper["budget"]["noise_repeats"], 2)
        self.assertTrue(helper["allowed_paths"])
        self.assertTrue(helper["correctness"])
        listed = json.loads(self.run_round("families").stdout)
        self.assertEqual([item["id"] for item in listed["families"]], ids)

    def test_discovered_contract_freezes_before_measurement(self):
        baseline = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        contract = {
            "family": "engineering-efficiency",
            "title": "Offline MCP scenario validation cost",
            "workload": "validate every tests/mcp/scenarios JSON file",
            "primary_metric": "median wall time of offline scenario validation",
            "correctness": ["Every scenario still validates.", "No live MCP mutation."],
            "allowed_paths": ["scripts/mcp_lab.py"],
            "evaluator": "direct",
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "direct.json"
        path.write_text(json.dumps(contract))
        missing = self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "cheap deterministic engineering check")
        self.assertNotEqual(missing.returncode, 0)
        self.record_opportunity(baseline, "offline scenario validation",
                                family="engineering-efficiency", surface="mcp-tools")
        refused_direct = self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "direct evaluator is not executable")
        self.assertNotEqual(refused_direct.returncode, 0)
        check = Path(self.tmp.name) / "direct_check.py"
        check.write_text(
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract["evaluator"] = "frozen-check"
        contract["decision"] = "correctness"
        contract["oracle_paths"] = ["scripts/test_bwdev_discovery.py"]
        contract["check"] = {"kind": "python", "source": str(check)}
        path.write_text(json.dumps(contract))
        self.dry_run_contract(baseline, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "cheap deterministic engineering check").stdout)
        self.assertEqual(frozen["status"], "SELECTED")
        self.assertEqual(frozen["contract"]["evaluator"], "frozen-check")
        self.assertEqual(frozen["search_mode"], "direct")
        overwrite = self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "second")
        self.assertNotEqual(overwrite.returncode, 0)
        measured = self.run_round("measure-ledger", "--baseline", baseline)
        self.assertNotEqual(measured.returncode, 0)
        missing_reason = self.run_round("restart-check", "--baseline", baseline)
        self.assertNotEqual(missing_reason.returncode, 0)
        restarted = json.loads(self.run_round(
            "restart-check", "--baseline", baseline,
            "--reason", "frozen check rejected the intended repaired behavior").stdout)
        self.assertEqual(restarted["status"], "STARTED")
        self.assertIsNone(restarted.get("contract"))
        self.assertEqual(restarted.get("true_evals_used"), 0)
        self.assertEqual(len(restarted.get("check_restarts") or []), 1)
        dry_again = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertEqual(dry_again.returncode, 0, dry_again.stdout + dry_again.stderr)
        frozen_again = json.loads(self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "revised frozen check after restart").stdout)
        self.assertEqual(frozen_again["status"], "SELECTED")

    def test_sqlite_contract_cannot_target_installed_family(self):
        baseline = "sqlite-family-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        contract = {
            "family": "installed-native",
            "title": "bad",
            "workload": "bad",
            "primary_metric": "bad",
            "correctness": ["keep refusal"],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "evaluator": "sqlite-ledger",
            "budget": {
                "boxes": 1024,
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "bad.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(baseline, "bad sqlite family",
                                family="installed-native", surface="state-reads")
        result = self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", "should refuse")
        self.assertNotEqual(result.returncode, 0)

    def test_inventory_does_not_advertise_a_removed_trace_path(self):
        inventory = json.loads(self.run_round("inventory").stdout)
        self.assertNotIn("atat", inventory)
        missing = self.run_round("atat-inventory")
        self.assertNotEqual(missing.returncode, 0)

    def test_second_start_in_the_same_second_is_the_active_round(self):
        baseline = "same-second-" + next(tempfile._get_candidate_names())
        first = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                          "--baseline", baseline).stdout)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "fixture")
        second = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                           "--baseline", baseline).stdout)
        self.assertEqual(second["status"], "STARTED")
        self.assertNotEqual(second["round_key"], first["round_key"])
        status = json.loads(self.run_round("status", "--baseline", baseline).stdout)
        self.assertEqual(status["round_key"], second["round_key"])
        self.assertEqual(status["status"], "STARTED")

    def test_screening_roles_cannot_authorize_success(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.bound_pair(record)
        self.record_reports(record, baseline, candidate)
        base_path = Path(self.tmp.name) / "screen-base.json"
        cand_path = Path(self.tmp.name) / "screen-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertNotEqual(result["status"], "SUCCESS")
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertFalse(status.get("candidate_success"))

    def test_mixed_screening_and_final_roles_cannot_succeed(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.bound_pair(record)
        final_base, final_cand = self.final_pair(record)
        self.record_reports(record, baseline, final_cand)
        base_path = Path(self.tmp.name) / "mixed-base.json"
        cand_path = Path(self.tmp.name) / "mixed-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(final_cand))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertNotEqual(result["status"], "SUCCESS")

    def test_altered_samples_with_recomputed_summaries_cannot_succeed(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.final_pair(record)
        self.record_reports(record, baseline, candidate)
        altered = dict(candidate, samples_ns=[480, 500], median_ns=490, min_ns=480, max_ns=500)
        base_path = Path(self.tmp.name) / "alter-base.json"
        cand_path = Path(self.tmp.name) / "alter-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(altered))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertNotEqual(result["status"], "SUCCESS")

    def test_screening_win_is_cleared_by_failed_final_retest(self):
        head, record = self.seed_bound_round()
        record["candidate_success"] = "cand"
        record["nominated_diff"] = "cand"
        path = self.state / (record["round_key"] + ".json")
        path.write_text(json.dumps(record, indent=2) + "\n")
        opened = self.run_round("open-retest", "--baseline", head)
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        baseline, candidate = self.final_pair(record, correct=False, tests_ok=False)
        self.record_reports(record, baseline, candidate)
        base_path = Path(self.tmp.name) / "regress-base.json"
        cand_path = Path(self.tmp.name) / "regress-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertFalse(status.get("candidate_success"))
        completed = self.run_round("finish", "--baseline", head, "--outcome", "COMPLETED",
                                   "--reason", "stale screening win")
        self.assertNotEqual(completed.returncode, 0)

    def test_valid_final_pair_can_authorize_completion(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.final_pair(record)
        self.record_reports(record, baseline, candidate)
        base_path = Path(self.tmp.name) / "final-base.json"
        cand_path = Path(self.tmp.name) / "final-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["status"], "SUCCESS")
        missing_closeout = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "final pair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertNotEqual(missing_closeout.returncode, 0)
        self.assertIn("topic closeout", missing_closeout.stderr)
        self.record_closeout(head, family="source-latency", fact="native ledger " + head)
        finished = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "final pair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)

    def test_non_sqlite_contract_can_complete_without_a_registered_task(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        check = Path(self.tmp.name) / "unseen_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/network_native_inventory.go').read_text()\n"
            "ok = 'DUODISCOVER_UNSEEN_TASK_MARKER' in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle',"
            " 'samples_ns': [1000, 1100], 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Unseen source check chosen at runtime",
            "workload": "frozen reproducer over ReadNativeNetworkLedger presence",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": ["The frozen reproducer comes from the baseline.", "Candidate cannot edit the oracle."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "unseen.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "unseen source check")
        self.dry_run_contract(head, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "runtime-chosen unseen check").stdout)
        self.assertEqual(frozen["status"], "SELECTED")
        self.assertEqual(frozen["contract"]["evaluator"], "frozen-check")
        self.assertNotIn("helper", frozen["contract"])
        measured = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        payload = json.loads(measured.stdout)
        self.assertFalse(payload["correct"])
        sqlite = self.run_round("measure-ledger", "--baseline", head)
        self.assertNotEqual(sqlite.returncode, 0)
        target = ROOT / "internal/state/network_native_inventory.go"
        original = target.read_text()
        patched = Path(self.tmp.name) / "positive.go"
        patched.write_text(original + "\n// controlled positive-control comment\n")
        diff = Path(self.tmp.name) / "positive.diff"
        raw = subprocess.run(
            ["git", "diff", "--no-index", "--",
             "internal/state/network_native_inventory.go", str(patched)],
            cwd=ROOT, capture_output=True, text=True,
        )
        diff.write_text(raw.stdout.replace("b" + str(patched), "b/internal/state/network_native_inventory.go")
                        .replace(str(patched), "internal/state/network_native_inventory.go"))
        inspected = json.loads(self.run_round(
            "inspect-patch", "--baseline", head, "--patch", str(diff)).stdout)
        self.assertEqual(inspected["status"], "ACCEPTED")
        candidate = self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff))
        self.assertFalse(json.loads(candidate.stdout)["correct"])

    def write_repo_diff(self, relpath, new_text, name):
        target = ROOT / relpath
        patched = Path(self.tmp.name) / name
        patched.write_text(new_text)
        raw = subprocess.run(
            ["git", "diff", "--no-index", "--", relpath, str(patched)],
            cwd=ROOT, capture_output=True, text=True,
        )
        diff = Path(self.tmp.name) / (name + ".diff")
        diff.write_text(raw.stdout.replace("b" + str(patched), "b/" + relpath)
                        .replace(str(patched), relpath))
        return diff

    def test_correctness_repair_can_complete_without_a_registered_task(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        marker = "DUODISCOVER_CONTROLLED_REPAIR_MARKER"
        check = Path(self.tmp.name) / "repair_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Controlled unseen repair chosen at runtime",
            "workload": "frozen reproducer over a missing credential-inventory marker",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": [
                "The baseline must fail the frozen reproducer.",
                "The candidate must pass the same frozen reproducer.",
                "The candidate cannot edit the oracle.",
            ],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 8,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "repair.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "controlled repair")
        self.dry_run_contract(head, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "runtime-chosen unseen repair").stdout)
        self.assertEqual(frozen["contract"]["evaluator"], "frozen-check")
        self.assertNotIn("helper", frozen["contract"])
        self.assertNotEqual(frozen.get("selected_task"), "native-ledger-proven-create")
        baseline = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(baseline["correct"])
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + f"\n// {marker}\n",
            "repair.go",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff)).stdout)
        self.assertTrue(candidate["correct"])
        base_path = Path(self.tmp.name) / "repair-base.json"
        cand_path = Path(self.tmp.name) / "repair-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        nominated = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(nominated["status"], "NOMINATED")
        self.assertFalse(nominated["success"])
        self.run_round("open-retest", "--baseline", head)
        final_base = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline", "--final-retest").stdout)
        final_cand = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), "--final-retest").stdout)
        base_path.write_text(json.dumps(final_base))
        cand_path.write_text(json.dumps(final_cand))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(verdict["success"], verdict)
        self.record_closeout(head, fact="controlled repair")
        finished = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "controlled repair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        handoff = json.loads(finished.stdout)["handoff"]
        self.assertEqual(handoff["product_evidence"]["evidence_tier"], "source")
        self.assertTrue(handoff["product_evidence"]["baseline_evaluate"])
        self.assertTrue(handoff["product_evidence"]["candidate_evaluate"])
        self.assertEqual(handoff["product_evidence"]["final_verdict"]["status"], "SUCCESS")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        self.assertEqual((ROOT / "internal/state/credential_inventory.go").read_text(), original)

    def test_oracle_edit_is_rejected_even_if_listed_as_allowed(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        check = Path(self.tmp.name) / "oracle_check.py"
        check.write_text(
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "correctness-reliability",
            "title": "Oracle must stay frozen",
            "workload": "reject candidate edits to the oracle",
            "primary_metric": "pass/fail",
            "correctness": ["Oracle files stay frozen."],
            "allowed_paths": [
                "internal/state/network_native_inventory.go",
                "internal/state/network_native_inventory_test.go",
            ],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "oracle.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "oracle freeze")
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "oracle listed as allowed")
        self.assertNotEqual(frozen.returncode, 0)
        contract["allowed_paths"] = ["internal/state/network_native_inventory.go"]
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        accepted = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "oracle stays frozen").stdout)
        self.assertEqual(accepted["status"], "SELECTED")
        oracle = ROOT / "internal/state/network_native_inventory_test.go"
        edited = Path(self.tmp.name) / "oracle_edit.go"
        edited.write_text(oracle.read_text() + "\n// oracle edit\n")
        diff = Path(self.tmp.name) / "oracle.diff"
        raw = subprocess.run(
            ["git", "diff", "--no-index", "--",
             "internal/state/network_native_inventory_test.go", str(edited)],
            cwd=ROOT, capture_output=True, text=True,
        )
        diff.write_text(raw.stdout.replace("b" + str(edited), "b/internal/state/network_native_inventory_test.go")
                        .replace(str(edited), "internal/state/network_native_inventory_test.go"))
        refused = self.run_round("inspect-patch", "--baseline", head, "--patch", str(diff))
        self.assertNotEqual(refused.returncode, 0)

    def passing_workload_oracle(self):
        oracle = Path(self.tmp.name) / "pass_workload.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "# got.History\n"
            "# NETWORK_ORPHAN_BINDING\n"
            "print('{\"correct\": true, \"exit\": 0, \"query_only_ok\": true, "
            "\"unfiltered_ok\": true, \"history_ok\": true, \"network_ok\": true}')\n"
        )
        return str(oracle)

    def debug_note_output(self, step):
        files = self.recent_source_files()
        payloads = {
            "source_ci_inspection": {
                "checked": ["ci-tests", "source_tests"],
                "evidence": "source tests and recent CI inspected on this baseline",
            },
            "recent_source_inspection": {
                "recent_source_files": files,
                "compared_readers": ["createNameLineageOK", "issuesRenameChainReaches"],
                "fact": "create-name lineage compared createNameLineageOK and issuesRenameChainReaches",
            },
            "related_skills": {
                "skills": ["boxweave-diagnostics", "boxweave-verification"],
            },
            "family_or_cost_comparison": {
                "families": ["correctness-reliability", "source-latency"],
            },
            "lead_catalog": {
                "leads": ["chosen fixture", "unrelated helper", "recovery fixture"],
            },
        }
        return json.dumps(payloads[step])

    def seed_frozen_performance_round(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        check = Path(self.tmp.name) / "perf_check.py"
        check.write_text(
            "import json\n"
            "print(json.dumps({'correct': True, 'samples_ns': [1000, 1100], 'exit': 0}))\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Controlled performance fixture",
            "workload": "frozen performance check",
            "primary_metric": "median_ns",
            "correctness": ["Both sides must pass the frozen oracle."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": self.passing_workload_oracle(),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 8,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "perf.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "controlled performance fixture",
                                family="source-latency", surface="state-reads")
        self.dry_run_contract(head, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "controlled performance fixture").stdout)
        frozen["sigma_hat"] = 0.04
        frozen["noise_model"] = "a1"
        frozen["frozen_noise_ratio"] = 0.08
        frozen["phase"] = "FINAL_RETEST"
        rec_path = self.state / (frozen["round_key"] + ".json")
        rec_path.write_text(json.dumps(frozen, indent=2) + "\n")
        return head, frozen

    def frozen_report(self, record, role, candidate_id, samples, **overrides):
        samples = list(samples)
        ordered = sorted(samples)
        n = len(ordered)
        median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) // 2
        report = {
            "role": role,
            "candidate_id": candidate_id,
            "round_key": record["round_key"],
            "baseline": record["baseline"],
            "harness_digest": record["harness_digest"],
            "workload": record["workload"],
            "evaluator": "frozen-check",
            "decision": record["contract"]["decision"],
            "check_digest": record["check_digest"],
            "correct": True,
            "tests_ok": True,
            "exit": 0,
            "samples_ns": samples,
            "median_ns": median,
            "min_ns": ordered[0],
            "max_ns": ordered[-1],
            "workload_ok": True,
            "query_only_ok": True,
            "unfiltered_ok": True,
        }
        report.update(overrides)
        report["report_digest"] = duodiscover_round.report_digest(report)
        return report

    def write_pair(self, baseline, candidate, prefix):
        base_path = Path(self.tmp.name) / f"{prefix}-base.json"
        cand_path = Path(self.tmp.name) / f"{prefix}-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        return base_path, cand_path

    def test_incorrect_performance_candidate_cannot_succeed(self):
        head, record = self.seed_frozen_performance_round()
        baseline = self.frozen_report(record, "final-baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(
            record, "final-candidate", "cand", [490, 510],
            correct=False, tests_ok=False, exit=1)
        self.record_reports(record, baseline, candidate)
        base_path, cand_path = self.write_pair(baseline, candidate, "bad-perf")
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "FAIL_CORRECTNESS")

    def test_failed_oracle_without_timings_is_a_correctness_verdict(self):
        head, record = self.seed_frozen_performance_round()
        baseline = self.frozen_report(record, "baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(
            record, "candidate", "cand", [490, 510],
            correct=False, tests_ok=False, exit=1, failure_kind="oracle",
            samples_ns=[], median_ns=None, min_ns=None, max_ns=None)
        candidate["report_digest"] = duodiscover_round.report_digest(candidate)
        self.record_reports(record, baseline, candidate)
        path = self.state / (record["round_key"] + ".json")
        saved = json.loads(path.read_text())
        saved["phase"] = "SCREEN"
        path.write_text(json.dumps(saved, indent=2) + "\n")
        base_path, cand_path = self.write_pair(baseline, candidate, "oracle-no-time")
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "FAIL_CORRECTNESS")

    def test_final_confirmation_requires_matching_nomination(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.final_pair(record)
        self.record_reports(record, baseline, candidate)
        path = self.state / (record["round_key"] + ".json")
        saved = json.loads(path.read_text())
        saved.pop("nominated_diff", None)
        path.write_text(json.dumps(saved, indent=2) + "\n")
        base_path, cand_path = self.write_pair(baseline, candidate, "no-nom")
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertNotEqual(result["status"], "SUCCESS")

    def test_hot_gain_cannot_hide_a_cold_regression(self):
        head, record = self.seed_frozen_performance_round()
        record["contract"]["guard_limits_pct"] = {"cold": 10}
        baseline = self.frozen_report(record, "final-baseline", "baseline", [1000, 1100],
                                      guard_medians_ns={"cold": 100})
        candidate = self.frozen_report(record, "final-candidate", "cand", [100, 110],
                                       guard_medians_ns={"cold": 130})
        self.record_reports(record, baseline, candidate)
        left, right = self.write_pair(baseline, candidate, "shift")
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(left),
            "--candidate-json", str(right)).stdout)
        self.assertFalse(verdict["success"])
        self.assertEqual(verdict["status"], "FAIL_RESOURCE")
        self.assertIn("cold", verdict["reason"])

    def test_material_slowdown_is_not_within_noise(self):
        head, record = self.seed_frozen_performance_round()
        baseline = self.frozen_report(record, "final-baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(record, "final-candidate", "cand", [2000, 2100])
        self.record_reports(record, baseline, candidate)
        base_path, cand_path = self.write_pair(baseline, candidate, "slow")
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "SLOWDOWN")

    def test_unrecorded_fidelity_pairs_cannot_verify(self):
        pairs = {"pairs": [
            {"id": f"s{i}", "candidate_id": f"c{i}", "proxy": float(i),
             "true": float(i + 1), "correct": True}
            for i in range(6)
        ]}
        path = Path(self.tmp.name) / "unrecorded-pairs.json"
        path.write_text(json.dumps(pairs))
        baseline = "fid-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.seed_noise(baseline, 0.04)
        result = json.loads(self.run_round(
            "fidelity", "--pairs", str(path), "--baseline", baseline).stdout)
        self.assertFalse(result["verified"])
        self.assertNotEqual(result["status"], "VERIFIED")
        self.assertFalse(result.get("promotes", False))

    def test_noop_candidate_cannot_complete(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        check = Path(self.tmp.name) / "noop_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            "ok = 'DUODISCOVER_CONTROLLED_REPAIR_MARKER' in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "No-op cannot repair",
            "workload": "frozen reproducer that the baseline fails",
            "primary_metric": "pass/fail",
            "correctness": ["A no-op must not win."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 8,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "noop.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "noop control")
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "noop control")
        baseline = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(baseline["correct"])
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + "\n// unrelated noop comment\n",
            "noop.go",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff)).stdout)
        self.assertFalse(candidate["correct"])
        base_path, cand_path = self.write_pair(baseline, candidate, "noop")
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertFalse(result["success"])
        completed = self.run_round("finish", "--baseline", head, "--outcome", "COMPLETED",
                                   "--reason", "noop")
        self.assertNotEqual(completed.returncode, 0)

    def test_evaluate_rejects_missing_performance_samples(self):
        head, record = self.seed_frozen_performance_round()
        check = Path(record["contract"]["check"]["frozen_path"])
        check.write_text("print('{\"correct\": true, \"exit\": 0}')\n")
        # digest changed, so rewrite digest to the new bytes for this negative path
        record["contract"]["check"]["digest"] = __import__("hashlib").sha256(check.read_bytes()).hexdigest()
        record["check_digest"] = record["contract"]["check"]["digest"]
        rec_path = self.state / (record["round_key"] + ".json")
        rec_path.write_text(json.dumps(record, indent=2) + "\n")
        result = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        self.assertNotEqual(result.returncode, 0)

    def test_fresh_cannot_replace_an_unfinished_round(self):
        baseline = "fresh-" + next(tempfile._get_candidate_names())
        first = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                          "--baseline", baseline).stdout)
        self.assertEqual(first["status"], "STARTED")
        refused = self.run_round("start", "--query", "DuoDiscover",
                                 "--baseline", baseline, "--fresh")
        self.assertNotEqual(refused.returncode, 0)
        resumed = json.loads(self.run_round("start", "--query", "DuoDiscover",
                                            "--baseline", baseline).stdout)
        self.assertEqual(resumed["status"], "RESUMED")
        self.assertEqual(resumed["round_key"], first["round_key"])

    def test_frozen_go_test_refuses_skip_without_opt_in(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "100k issues walk",
                                family="source-latency", surface="state-reads")
        contract = {
            "family": "source-latency",
            "title": "100k issues walk",
            "workload": "ReadActivity issues view over 100k history",
            "primary_metric": "P1_ISSUES_100K TOTAL_MS",
            "correctness": ["UNKNOWN issues remain visible.", "The opt-in environment is required."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_p1_stress_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "check": {
                "kind": "go-test",
                "package": "./internal/state",
                "run": "^TestActivityP1History100kOptIn$",
                "metric_key": "TOTAL_MS",
                "metric_selector": r"P1_ISSUES_100K_COUNT=[0-9]+ PAGES=[0-9]+ TOTAL_MS=([0-9]+)",
                "metric_unit": "ms",
                "repeats": 2,
                "workload_oracle": self.passing_workload_oracle(),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "issues.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "measure the named issues walk").stdout)
        self.assertEqual(frozen["status"], "SELECTED")
        result = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["correct"])
        self.assertEqual(payload["failure_kind"], "harness")
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertTrue(status.get("evaluations"))
        self.assertFalse(status["evaluations"][0]["correct"])

    def test_failed_oracle_without_timings_is_recorded(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "failed oracle without timings",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "fail_perf.py"
        check.write_text(
            "import json\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Failed oracle without timings",
            "workload": "correctness failure must not be dropped as missing timings",
            "primary_metric": "median_ns",
            "correctness": ["A failed oracle is a correctness failure."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": self.passing_workload_oracle(),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "fail-perf.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "record correctness failure")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        result = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["correct"])
        self.assertEqual(payload["failure_kind"], "oracle")
        self.assertNotEqual(payload.get("status"), "INVALID_EVIDENCE")
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(len(status.get("evaluations") or []), 1)
        self.assertFalse(status["evaluations"][0]["correct"])

    def test_finish_stores_handoff_and_retry(self):
        baseline = "handoff-" + next(tempfile._get_candidate_names())
        self.start_selected(baseline)
        finished = json.loads(self.run_round(
            "finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
            "--reason", "no net gain", "--retry", "retry after the lab returns").stdout)
        self.assertEqual(finished["handoff"]["outcome"], "NO_CHANGE")
        self.assertEqual(finished["handoff"]["retry"], "retry after the lab returns")
        self.assertTrue(finished["handoff"]["opportunity"])
        retrieved = json.loads(self.run_round("handoff").stdout)
        self.assertEqual(retrieved["outcome"], "NO_CHANGE")
        self.assertEqual(retrieved["retry"], "retry after the lab returns")
        self.assertTrue((self.state / "last-handoff.json").is_file())

    def test_inventory_is_discovery_evidence_and_does_not_start_a_round(self):
        inventory = json.loads(self.run_round("inventory").stdout)
        self.assertFalse(inventory["start_round"])
        self.assertEqual(inventory["baseline"], subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip())
        self.assertIn("correctness-reliability", inventory["families"])
        self.assertIn("source-latency", inventory["families"])
        ids = [row["id"] for row in inventory["related_skills"]]
        self.assertEqual(ids, [
            "boxweave-diagnostics",
            "boxweave-verification",
            "boxweave-dev-environment",
            "boxweave-mcp-development",
            "boxweave-ci-optimization",
        ])
        self.assertNotIn("atat", inventory)
        self.assertIsNone(inventory["last_handoff"])
        self.assertIn("catalog at least three leads from at least two families and two surfaces",
                      inventory["required_discovery"])
        self.assertIn("survey several BoxWeave surfaces on this baseline",
                      inventory["required_discovery"])
        self.assertIn("unobserved defect inspection is not none found",
                      inventory["required_discovery"])
        self.assertEqual(inventory["defect_survey"]["source_tests"]["state"], "SKIPPED")
        self.assertEqual(inventory["survey"]["defect_survey"]["recent_ci"]["state"], "UNOBSERVED")
        shallow_gap = bool(duodiscover_round.history_options() and not inventory["survey"]["recent_product_files"])
        self.assertEqual(inventory["defect_survey"]["recent_source"]["state"],
                         "UNOBSERVED" if shallow_gap else "READ")
        self.assertEqual(inventory["survey"]["recent_product_files"],
                         duodiscover_round.recent_product_files())
        if shallow_gap:
            self.assertTrue(inventory["outside_recent"])
        else:
            self.assertTrue(inventory["survey"]["recent_product_files"])
        identities = inventory["survey"]["recent_product_file_identities"]
        self.assertEqual([row["path"] for row in identities],
                         inventory["survey"]["recent_product_files"])
        self.assertTrue(all(row.get("sha256") and row.get("bytes") for row in identities))
        reads = inventory["survey"]["recent_product_file_reads"]
        self.assertEqual([row["path"] for row in reads],
                         inventory["survey"]["recent_product_files"])
        self.assertTrue(all(row.get("sha256") and row.get("bytes") and "functions" in row
                            for row in reads))
        if not shallow_gap:
            self.assertTrue(any(row.get("functions") for row in reads))
        self.assertTrue(duodiscover_round.is_recent_product_file("scripts/uninstall_core.py"))
        self.assertFalse(duodiscover_round.is_recent_product_file("scripts/test_maintenance_preview.py"))
        self.assertFalse(duodiscover_round.is_recent_product_file("internal/state/create_name_lineage_test.go"))
        walked = []
        seen = set()
        raw = subprocess.check_output(
            ["git", "-C", str(ROOT), "log", *duodiscover_round.history_options(),
             "--name-only", "--no-renames", "--pretty=format:",
             "-m", "--first-parent"],
            text=True)
        for line in raw.splitlines():
            path = line.strip()
            if not path or path in seen:
                continue
            if not duodiscover_round.is_recent_product_file(path):
                continue
            if not (ROOT / path).is_file():
                continue
            seen.add(path)
            walked.append(path)
            if len(walked) >= 8:
                break
        self.assertEqual(duodiscover_round.recent_product_files(), walked)
        self.assertEqual(bool(walked), not shallow_gap)
        self.assertIn("passing tests or CI are not none found",
                      inventory["required_discovery"])
        self.assertIn("state", inventory["survey"]["packages"])
        self.assertIn("box_create", inventory["survey"]["mcp_tools"])
        self.assertGreaterEqual(len(inventory["survey"]["search_surfaces"]), 6)
        self.assertIn("attention and the first issues page as optional live checks, not the default topic",
                      inventory["optional_live_checks"])
        round_records = [path for path in self.state.glob("*.json")
                         if path.name not in {"pending-inventory.json", "last-inventory.json"}]
        self.assertFalse(round_records)
        self.assertTrue((self.state / "pending-inventory.json").is_file())
        missing = self.run_round("handoff")
        self.assertNotEqual(missing.returncode, 0)
        entry = (ROOT / SKILL).read_text()
        self.assertIn("references/round-details.md", entry)
        self.assertLess(len(entry), 6000)
        skill = entry + (ROOT / SKILL).with_name("references").joinpath("round-details.md").read_text()
        self.assertIn("round.py inventory", skill)
        self.assertIn("start first, then inventory", skill)
        self.assertIn("boxweave-diagnostics", skill)
        self.assertIn("separate Draft PR", skill)
        self.assertIn("optional live checks", skill)
        self.assertIn("round.py dry-run --contract contract.json", skill)
        self.assertIn("failure_excerpt", skill)
        self.assertIn("repaired_behavior", skill)
        self.assertIn("DuoDiscover DuoDiscover", skill)
        self.assertIn("round.py self-review", skill)
        self.assertIn("process_ok", skill)
        self.assertIn("method_ok", skill)
        self.assertIn("Paper Table 3 and Table 16 numbers are reference only", skill)
        self.assertIn("not evidence that DuoDiscover itself needs no change", skill)
        self.assertIn("query-only diagnostic snapshot", skill)
        self.assertIn("query_only_ok", skill)
        self.assertIn("unfiltered_ok", skill)
        self.assertIn("history_ok", skill)
        self.assertIn("network_ok", skill)
        self.assertIn("orphan binding diagnosis", skill)
        self.assertIn("Blocked inspection is not none found", skill)
        self.assertIn("Evaluate the frozen performance baseline twice before the first screening verdict", skill)
        self.assertIn("pooled log residuals of every snapshot evaluated more than once", skill)
        self.assertIn("Final confirmation replays the frozen check and the surrounding workload oracle from scratch", skill)
        self.assertIn("candidate that edits a timer, fixture, test or oracle is refused", skill)
        self.assertIn("lead catalog", skill)
        self.assertIn("not the default next topic", skill)
        self.assertIn("references/boxweave-practice.md", skill)
        self.assertIn("does not edit the paper transcription", skill)
        paper = (ROOT / ".agents/skills/boxweave-duodiscover/references/duodiscover.md").read_text()
        practice = (ROOT / ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md").read_text()
        self.assertNotIn("## BoxWeave practice", paper)
        self.assertNotIn('<a id="boxweave-practice"></a>', paper)
        self.assertIn("boxweave-practice.md", paper)
        self.assertIn("## Decide before editing", practice)
        self.assertIn("Do not edit the paper transcription", practice)
        self.assertNotIn("DuoDiscover debug", skill)
        self.assertNotIn("a first issues page that hides the attention blocker", skill)
        self.assertNotIn("After #360", skill)
        self.assertNotIn("AT-AT", skill)
        self.assertNotIn("atat-inventory", skill)
        self.assertIn("Inventory reads the listed product files", skill)
        self.assertIn("runs the source test suite", skill)
        self.assertIn("correctness frozen check", skill)
        self.assertIn("`compared_readers` must be readers of the chosen fact", skill)
        self.assertIn("leftover create-time name after a later rename is one fact", skill)
        self.assertIn("unclosed remaining defect", skill)
        self.assertIn("name extra files", skill)

    def test_inventory_reads_listed_files_and_runs_the_source_suite(self):
        env = dict(self.env)
        env.pop("DUODISCOVER_INVENTORY_SKIP_TESTS", None)
        inventory = json.loads(self.run_round("inventory", env=env).stdout)
        reads = inventory["survey"]["recent_product_file_reads"]
        if not reads and duodiscover_round.history_options():
            self.assertEqual(inventory["defect_survey"]["recent_source"]["state"], "UNOBSERVED")
            self.assertTrue(inventory["outside_recent"])
        else:
            self.assertEqual(inventory["defect_survey"]["recent_source"]["state"], "READ")
            self.assertTrue(reads)
        self.assertTrue(all((ROOT / row["path"]).read_bytes() for row in reads))
        tests = inventory["defect_survey"]["source_tests"]
        self.assertIn(tests["state"], {"PASSED", "FAILED"})
        self.assertEqual(tests["go"], "go test -count=1 ./...")
        self.assertTrue(tests["runs"])
        self.assertEqual(tests["runs"][0]["command"][:4],
                         ["go", "test", "-count=1", "./..."])

    def test_discover_refuses_none_found_when_inventory_tests_failed(self):
        inventory = json.loads(self.run_round("inventory").stdout)
        inventory["defect_survey"]["source_tests"] = {
            "state": "FAILED",
            "note": "fixture failed suite",
        }
        inventory["survey"]["defect_survey"]["source_tests"] = inventory["defect_survey"]["source_tests"]
        pending = self.state / "pending-inventory.json"
        pending.write_text(json.dumps({
            "at_ns": __import__("time").time_ns(),
            "baseline": inventory["baseline"],
            "output": inventory,
        }))
        (self.state / "last-inventory.json").write_text(pending.read_text())
        baseline = "failed-suite-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        path = Path(self.tmp.name) / "failed-suite.json"
        path.write_text(json.dumps(self.opportunity_payload()))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("inventory source tests failed", refused.stderr)

    def test_debug_crash_is_diagnostic_and_never_a_product_claim(self):
        started = json.loads(self.run_round("start", "--query", "duodiscover duodiscover",
                                            "--baseline", "error-case").stdout)
        key = started["round_key"]
        failure = self.run_round("discover", "--baseline", "error-case",
                                 "--opportunity", str(Path(self.tmp.name) / "private-missing.json"))
        self.assertNotEqual(failure.returncode, 0)
        triage = self.run_round("self-review", "--triage", "--round-key", key)
        self.assertNotIn("private-missing", triage.stdout)
        row = json.loads(triage.stdout)["recent_failures"][-1]
        self.assertEqual(row["exception_type"], "FileNotFoundError")
        self.assertFalse(row["later_same_command_succeeded"])
        self.run_round("finish", "--baseline", "error-case", "--outcome", "NO_CHANGE",
                       "--reason", "missing fixture", "--retry", "supply the fixture")
        review = json.loads(self.run_round("self-review", "--round-key", key).stdout)
        self.assertEqual(review["product_outcome"], "NO_CHANGE")
        finding = next(x for x in review["findings"] if x["id"] == "trace_failure_review")
        self.assertFalse(finding["apply"])

    def test_double_resume_preserves_identity_and_triages_without_writes(self):
        start = json.loads(self.run_round("start", "--baseline", "resume-one").stdout)
        resumed = json.loads(self.run_round("start", "--query", "duodiscover duodiscover",
                                            "--baseline", "resume-one").stdout)["record"]
        key = start["round_key"]
        for field in ("round_key", "started_at_ns", "true_evals_used", "phase"):
            self.assertEqual(start[field], resumed[field])
        self.assertTrue(resumed["debug"])
        self.assertTrue(resumed["partial_trace"])
        refused = self.run_round("debug-note", "--round-key", key, "--step", "not_valid")
        self.assertNotEqual(refused.returncode, 0)

        def snapshot():
            return {p: p.read_bytes() for p in self.state.rglob("*") if p.is_file()}

        before = snapshot()
        triage = json.loads(self.run_round("self-review", "--triage", "--round-key", key).stdout)
        self.assertEqual(snapshot(), before)
        self.assertEqual(triage["recent_failures"][-1]["step"], "debug-note")
        self.assertEqual(triage["next_action"], "diagnose_then_resume")
        self.assertNotIn("process_ok", triage)
        self.assertNotEqual(self.run_round("self-review", "--round-key", key).returncode, 0)
        self.run_round("finish", "--baseline", "resume-one", "--outcome", "NO_CHANGE",
                       "--reason", "fixture", "--retry", "compare fresh measurements")
        review = json.loads(self.run_round("self-review", "--round-key", key).stdout)
        self.assertEqual(review["round_key"], key)
        self.assertTrue(review["trace_diagnostics"]["partial_trace"])
        self.assertFalse(review["process_ok"])

    def test_debug_trace_ignores_foreign_finish_and_pins_review(self):
        def start(baseline):
            return json.loads(self.run_round("start", "--query", "duodiscover duodiscover",
                                             "--baseline", baseline).stdout)["round_key"]

        first = start("trace-first")
        second = start("trace-second")
        latest = self.state / second / "debug" / "events.jsonl"
        before = latest.read_bytes()
        self.run_round("start", "--baseline", "ordinary")
        for baseline in ("ordinary", "trace-first"):
            done = self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                                  "--reason", "test", "--retry", "later")
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(before, latest.read_bytes())
        report = json.loads(self.run_round("debug-report", "--round-key", first).stdout)
        self.assertEqual(report["runner_steps"], ["start", "finish"])
        review = json.loads(self.run_round("self-review", "--round-key", first).stdout)
        self.assertEqual(review["round_key"], first)
        for invalid in ("../bad", "0" * 64):
            refused = self.run_round("self-review", "--round-key", invalid)
            self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(before, latest.read_bytes())

    def test_debug_round_records_process_and_writes_a_local_report(self):
        ordinary = json.loads(self.run_round("classify", "--query", "DuoDiscover").stdout)
        self.assertTrue(ordinary["start_round"])
        self.assertFalse(ordinary["debug"])
        debug = json.loads(self.run_round("classify", "--query", "DuoDiscover DuoDiscover").stdout)
        self.assertTrue(debug["start_round"])
        self.assertTrue(debug["debug"])
        self.assertTrue(debug["self_optimize"])
        discussed = json.loads(self.run_round("classify", "--query", "Please explain DuoDiscover DuoDiscover").stdout)
        self.assertFalse(discussed["start_round"])
        old = json.loads(self.run_round("classify", "--query", "DuoDiscover debug").stdout)
        self.assertFalse(old["start_round"])
        self.assertFalse(old["debug"])
        baseline = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline).stdout)
        self.assertTrue(started["debug"])
        self.run_round("inventory")
        for step in (
            "source_ci_inspection",
            "recent_source_inspection",
            "related_skills",
            "family_or_cost_comparison",
            "lead_catalog",
        ):
            noted = self.run_round(
                "debug-note", "--step", step,
                "--input", '{"token":"secret-value","sha":"abc"}',
                "--output", self.debug_note_output(step))
            self.assertEqual(noted.returncode, 0, noted.stdout + noted.stderr)
        opportunity = self.opportunity_payload(
            "debug fixture", family="installed-native", surface="network")
        opportunity["reason"] = "record the process"
        path = Path(self.tmp.name) / "debug-opportunity.json"
        path.write_text(json.dumps(opportunity))
        self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        contract = {
            "family": "installed-native",
            "title": "Debug fixture",
            "workload": "unmatched installed lab",
            "primary_metric": "none",
            "correctness": ["Unmatched installed evidence stays unavailable."],
            "allowed_paths": [],
            "evaluator": "none",
            "unavailable_reason": "debug fixture has no matching installed lab",
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        contract_path = Path(self.tmp.name) / "debug-contract.json"
        contract_path.write_text(json.dumps(contract))
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(contract_path),
            "--reason", "debug fixture").stdout)
        self.assertEqual(frozen["status"], "UNAVAILABLE")
        early_review = self.run_round("self-review", "--round-key", started["round_key"])
        self.assertNotEqual(early_review.returncode, 0)
        self.assertIn("finish the recorded round", early_review.stderr)
        finished = json.loads(self.run_round(
            "finish", "--baseline", baseline, "--outcome", "UNAVAILABLE",
            "--reason", "debug fixture", "--retry", "none").stdout)
        self.assertEqual(finished["status"], "UNAVAILABLE")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertTrue(report["worked_as_expected"], report)
        self.assertTrue(report["method_ok"], report)
        self.assertEqual(report["method_scorecard"]["paper_reference"]["table_3"]["swe_efficiency"]["tau"], 0.66)
        self.assertIn("reference context, not BoxWeave acceptance thresholds",
                      report["method_scorecard"]["paper_reference"]["note"])
        statuses = {row["name"]: row["status"] for row in report["method_scorecard"]["items"]}
        self.assertEqual(statuses["discovery_defect_inspection"], "met")
        self.assertEqual(statuses["dual_loop"], "not_applicable")
        self.assertIn("inventory", report["runner_steps"])
        self.assertIn("related_skills", report["agent_steps"])
        events = (self.state / started["round_key"] / "debug" / "events.jsonl").read_text()
        self.assertIn("<redacted>", events)
        self.assertNotIn("secret-value", events)
        self.assertTrue((self.state / started["round_key"] / "debug" / "debug-report.md").is_file())
        review = json.loads(self.run_round("self-review").stdout)
        self.assertFalse(review["optimize_duodiscover"], review)
        self.assertEqual(review["apply_count"], 0)
        self.assertTrue(review["method_ok"], review)
        self.assertTrue((self.state / started["round_key"] / "debug" / "self-review.md").is_file())

    def test_ordinary_round_does_not_write_a_debug_report(self):
        baseline = "plain-" + next(tempfile._get_candidate_names())
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover", "--baseline", baseline).stdout)
        self.assertFalse(started.get("debug"))
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "plain", "--retry", "none")
        self.assertFalse((self.state / started["round_key"] / "debug").exists())
        missing = self.run_round("debug-report")
        self.assertNotEqual(missing.returncode, 0)

    def test_debug_report_flags_missing_agent_steps(self):
        baseline = "debug-gap-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "skipped discovery", "--retry", "record the missing steps")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(report["worked_as_expected"])
        names = [row["name"] for row in report["gaps"]]
        self.assertIn("inventory_recorded", names)
        self.assertIn("agent_related_skills", names)
        self.assertIn("agent_lead_catalog", names)
        self.assertIn("opportunity_has_lead_catalog", names)
        self.assertIn("opportunity_has_defect_inspection", names)
        self.assertIn("opportunity_has_recent_source_inspection", names)
        early = self.run_round("self-review")
        self.assertEqual(early.returncode, 0, early.stdout + early.stderr)
        review = json.loads(early.stdout)
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertGreater(review["apply_count"], 0)

    def test_debug_report_records_inventory_run_before_start(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        inventory = json.loads(self.run_round("inventory").stdout)
        self.assertEqual(inventory["baseline"], head)
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover DuoDiscover", "--baseline", head).stdout)
        self.assertTrue(started["debug"])
        self.record_debug_notes()
        opportunity = self.opportunity_payload(
            "pre-start inventory", family="installed-native", surface="network")
        opportunity["reason"] = "debug trace must keep inventory that ran before start"
        path = Path(self.tmp.name) / "prestart-inventory.json"
        path.write_text(json.dumps(opportunity))
        self.run_round("discover", "--baseline", head, "--opportunity", str(path))
        contract = {
            "family": "installed-native",
            "title": "Pre-start inventory fixture",
            "workload": "unmatched installed lab",
            "primary_metric": "none",
            "correctness": ["Unmatched installed evidence stays unavailable."],
            "allowed_paths": [],
            "evaluator": "none",
            "unavailable_reason": "debug fixture has no matching installed lab",
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        contract_path = Path(self.tmp.name) / "prestart-inventory-contract.json"
        contract_path.write_text(json.dumps(contract))
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(contract_path),
            "--reason", "pre-start inventory").stdout)
        self.assertEqual(frozen["status"], "UNAVAILABLE")
        self.run_round("finish", "--baseline", head, "--outcome", "UNAVAILABLE",
                       "--reason", "pre-start inventory", "--retry", "none")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertTrue(report["worked_as_expected"], report)
        self.assertIn("inventory", report["runner_steps"])
        events = (self.state / started["round_key"] / "debug" / "events.jsonl").read_text()
        self.assertIn("captured_before_start", events)
        self.assertFalse((self.state / "pending-inventory.json").exists())

    def test_debug_start_ignores_inventory_for_another_baseline(self):
        self.run_round("inventory")
        baseline = "debug-other-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "mismatched inventory", "--retry", "inventory this baseline")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(report["worked_as_expected"], report)
        self.assertIn("inventory_recorded", [row["name"] for row in report["gaps"]])

    def record_debug_notes(self):
        for step in (
            "source_ci_inspection",
            "recent_source_inspection",
            "related_skills",
            "family_or_cost_comparison",
            "lead_catalog",
        ):
            noted = self.run_round(
                "debug-note", "--step", step,
                "--input", '{"ok":true}', "--output", self.debug_note_output(step))
            self.assertEqual(noted.returncode, 0, noted.stdout + noted.stderr)

    def freeze_debug_correctness(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        self.record_debug_notes()
        self.record_opportunity(baseline, title)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": title,
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        path.write_text(json.dumps(contract))
        self.dry_run_contract(baseline, path)
        frozen = self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", title)
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)

    def test_debug_report_flags_notes_recorded_after_freeze(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", head)
        self.run_round("inventory")
        self.record_opportunity(head, "late notes")
        check = Path(self.tmp.name) / "late_notes.py"
        check.write_text(
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "late notes",
            "workload": "late notes",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "late-notes.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path), "--reason", "late notes")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        self.record_debug_notes()
        measured = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(measured["correct"])
        self.assertTrue(measured.get("stdout_tail"))
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "notes after freeze", "--retry", "record notes first")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(report["worked_as_expected"], report)
        self.assertIn("discovery_notes_before_freeze", [row["name"] for row in report["gaps"]])

    def test_correctness_freeze_refuses_a_passing_baseline_dry_run(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "passing correctness baseline")
        check = Path(self.tmp.name) / "pass_check.py"
        check.write_text("print('{\"correct\": true, \"exit\": 0}')\n")
        contract = {
            "family": "correctness-reliability",
            "title": "Passing baseline is not a reproduced defect",
            "workload": "check already passes",
            "primary_metric": "pass/fail",
            "correctness": ["Baseline must fail."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The check accepts the repaired behavior.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "pass-baseline.json"
        path.write_text(json.dumps(contract))
        dry = self.dry_run_contract(head, path)
        self.assertTrue(dry["correct"])
        refused = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "passing baseline")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("fails with the intended oracle", refused.stderr)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertNotEqual(status.get("status"), "SELECTED")

    def test_debug_report_flags_unmeasured_correctness_baseline(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.freeze_debug_correctness(
            head,
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "unmeasured correctness",
        )
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "skipped measurement", "--retry", "measure baseline")
        skipped = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(skipped["worked_as_expected"], skipped)
        skipped_names = [row["name"] for row in skipped["gaps"]]
        self.assertIn("baseline_measured", skipped_names)
        self.assertIn("correctness_baseline_failed", skipped_names)

    def test_failed_evaluation_keeps_the_check_output_tail(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.freeze_debug_correctness(
            head,
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle',"
            " 'stdout_tail': 'first page hid the UNKNOWN', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "explained oracle failure",
        )
        measured = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(measured["correct"])
        self.assertEqual(measured["failure_kind"], "oracle")
        self.assertIn("first page hid the UNKNOWN", measured.get("stdout_tail", ""))
        self.assertIn("first page hid the UNKNOWN", measured.get("failure_excerpt", ""))
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "oracle failed", "--retry", "inspect the tail")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertTrue(report["worked_as_expected"], report)
        self.assertTrue(report["evaluations"])

    def test_refused_evaluate_is_not_a_failed_evaluation(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.freeze_debug_correctness(
            head,
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle',"
            " 'stdout_tail': 'first page hid the UNKNOWN', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "refused evaluate fixture",
        )
        measured = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(measured["correct"])
        refused = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("correctness screening already measured the baseline", refused.stderr)
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "oracle failed", "--retry", "inspect the tail")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertTrue(report["worked_as_expected"], report)
        names = {row["name"]: row["ok"] for row in report["checks"]}
        self.assertTrue(names["failed_evaluation_reason_recorded"], report)
        self.assertTrue(names["failed_evaluation_assertion_readable"], report)

    def test_debug_report_recomputes_instead_of_returning_a_finish_cache(self):
        baseline = "debug-cache-" + next(tempfile._get_candidate_names())
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline).stdout)
        self.run_round("inventory")
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "cache fixture", "--retry", "recompute the report")
        report_path = self.state / started["round_key"] / "debug" / "debug-report.json"
        stale = json.loads(report_path.read_text())
        stale["worked_as_expected"] = False
        stale["process_ok"] = False
        stale["gaps"] = [{"name": "stale_finish_cache", "ok": False, "detail": "cached"}]
        report_path.write_text(json.dumps(stale, indent=2) + "\n")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("stale_finish_cache", [row["name"] for row in report.get("gaps") or []])
        self.assertEqual(report["worked_as_expected"], report["process_ok"])
        rewritten = json.loads(report_path.read_text())
        self.assertEqual(rewritten["gaps"], report["gaps"])

    def test_empty_inventory_product_survey_is_a_process_gap(self):
        baseline = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline).stdout)
        self.run_round("inventory")
        events_path = self.state / started["round_key"] / "debug" / "events.jsonl"
        rows = []
        for line in events_path.read_text().splitlines():
            event = json.loads(line)
            if event.get("kind") == "runner" and event.get("step") == "inventory":
                survey = (event.get("output") or {}).setdefault("survey", {})
                survey["recent_product_files"] = []
            rows.append(json.dumps(event))
        events_path.write_text("\n".join(rows) + "\n")
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "empty survey fixture", "--retry", "walk product history")
        report = json.loads(self.run_round("debug-report").stdout)
        names = {row["name"]: row["ok"] for row in report["checks"]}
        self.assertFalse(names["inventory_listed_recent_product_files"], report)
        review = json.loads(self.run_round("self-review").stdout)
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertIn("inventory_listed_recent_product_files",
                      [item["id"] for item in review.get("findings") or []])

    def test_yardstick_is_rebuildable_and_fidelity_stays_diagnostic(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "yardstick fixture",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "yard_check.py"
        check.write_text(
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "source-latency",
            "title": "Yardstick after freeze",
            "workload": "register a rebuildable yardstick",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check stays authoritative."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "expensive_evaluation": True,
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "yard.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "freeze before yardstick")
        script = Path(self.tmp.name) / "yardstick.py"
        script.write_text(
            "import json\n"
            "print(json.dumps({'correct': True, 'score': 12.0}))\n"
        )
        registered = json.loads(self.run_round(
            "register-yardstick", "--baseline", head, "--script", str(script),
            "--target", "local issues scan").stdout)
        self.assertEqual(registered["status"], "untested")
        scored = json.loads(self.run_round("yardstick", "--baseline", head, "--side", "baseline").stdout)
        self.assertFalse(scored["promotes"])
        self.assertEqual(scored["score"], 12.0)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["search_mode"], "dual")
        self.assertEqual(status["yardstick"]["scores"]["baseline"], 12.0)
        pairs = {"pairs": [
            {"id": "a", "candidate_id": "baseline", "proxy": 12.0, "true": 1.0, "correct": True},
        ]}
        pairs_path = Path(self.tmp.name) / "yard-pairs.json"
        pairs_path.write_text(json.dumps(pairs))
        self.seed_noise(head, 0.02)
        fidelity = json.loads(self.run_round(
            "fidelity", "--pairs", str(pairs_path), "--baseline", head).stdout)
        self.assertFalse(fidelity["verified"])
        self.assertFalse(fidelity.get("promotes", False))
        self.assertGreater(scored.get("elapsed_ns") or 0, 0)
        script.write_text(script.read_text() + "raise SystemExit(1)\n")
        self.assertEqual(self.run_round("register-yardstick", "--baseline", head, "--script",
                                        str(script), "--target", "failed scorer").returncode, 0)
        bad = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)["status"], "INVALID_EVIDENCE")
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["scores"], {})

    def test_failed_or_timed_out_yardstick_drops_stale_validation(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "yardstick stale validation",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "yard_stale_check.py"
        check.write_text(
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "source-latency",
            "title": "Yardstick stale validation",
            "workload": "failed proxy rerun",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check stays authoritative."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "expensive_evaluation": True,
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "yard-stale.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "freeze before stale yardstick")
        script = Path(self.tmp.name) / "yardstick_stale.py"
        script.write_text(
            "import json\n"
            "print(json.dumps({'correct': True, 'score': 12.0}))\n"
        )
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "local issues scan")
        self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        record_path = next(item for item in self.state.glob("*.json")
                           if item.name not in {"pending-inventory.json", "last-inventory.json",
                                                "last-handoff.json"})
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        script.write_text(
            "import json, sys\n"
            "print(json.dumps({'correct': True, 'score': 12.0}))\n"
            "sys.exit(2)\n"
        )
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "failed rerun")
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record["yardstick"]["scores"] = {"baseline": 12.0}
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        failed = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(failed.returncode, 2)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["status"], "recheck")
        self.assertEqual(status["yardstick"]["scores"], {})
        script.write_text("import time\ntime.sleep(3)\n")
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "timeout rerun")
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record["yardstick"]["scores"] = {"baseline": 12.0}
        record["started_at"] = int(__import__("time").time()) - 1798
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        timed = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(timed.returncode, 2, timed.stdout + timed.stderr)
        self.assertEqual(json.loads(timed.stdout)["reason"], "yardstick timed out")
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["status"], "recheck")
        self.assertEqual(status["yardstick"]["scores"], {})

    def test_register_yardstick_refuses_cheap_true_evaluation(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "cheap yardstick fixture",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "cheap_check.py"
        check.write_text(
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "source-latency",
            "title": "Cheap evaluation stays direct",
            "workload": "refuse a yardstick on a cheap check",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check stays authoritative."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "cheap.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "freeze before cheap yardstick")
        script = Path(self.tmp.name) / "cheap-yardstick.py"
        script.write_text("import json\nprint(json.dumps({'correct': True, 'score': 1.0}))\n")
        refused = self.run_round(
            "register-yardstick", "--baseline", head, "--script", str(script),
            "--target", "local issues scan")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("expensive", refused.stderr + refused.stdout)

    def test_latency_fidelity_ranks_lower_median_as_better(self):
        pairs = [
            {"id": "a", "candidate_id": "ca", "proxy": 6, "true": 100, "correct": True},
            {"id": "b", "candidate_id": "cb", "proxy": 5, "true": 120, "correct": True},
            {"id": "c", "candidate_id": "cc", "proxy": 4, "true": 140, "correct": True},
            {"id": "d", "candidate_id": "cd", "proxy": 3, "true": 160, "correct": True},
            {"id": "e", "candidate_id": "ce", "proxy": 2, "true": 180, "correct": True},
            {"id": "f", "candidate_id": "cf", "proxy": 1, "true": 200, "correct": True},
        ]
        kept = duodiscover_round.eligible_pairs(pairs, 0.002)
        higher_true, _ = duodiscover_round.kendall_tau_pairs(kept)
        lower_true, compared = duodiscover_round.kendall_tau_pairs(
            kept, "lower-is-better", "higher-is-better",
        )
        self.assertEqual(compared, 15)
        self.assertEqual(higher_true, -1)
        self.assertEqual(lower_true, 1)

    def test_chi_square_bound_uses_actual_degrees_of_freedom(self):
        self.assertGreater(duodiscover_round.chi2_005(40), duodiscover_round.CHI2_005[30])
        sigma_small, df_small = duodiscover_round.estimate_sigma([[100.0, 101.0]] * 32)
        self.assertGreater(df_small, 30)
        self.assertIsNotNone(sigma_small)

    def test_validated_yardstick_needs_recheck_after_true_evaluation(self):
        record = {"yardstick": {"status": "validated", "last_elapsed_ns": 10}}
        duodiscover_round.note_true_evaluation(record, 100)
        self.assertEqual(record["yardstick"]["status"], "recheck")
        self.assertEqual(record["cost_ratio"], 10.0)

    def test_a1_pair_floor_and_sigma_from_repeated_samples(self):
        sigma, df = duodiscover_round.estimate_sigma([[100.0, 102.0], [101.0, 99.0]])
        self.assertGreater(df, 0)
        self.assertIsNotNone(sigma)
        self.assertFalse(duodiscover_round.pair_resolved(100, 100.5, 0.0))
        self.assertTrue(duodiscover_round.pair_resolved(100, 120, 0.0))

    def test_metric_never_accepts_a_numeric_prefix(self):
        parse = duodiscover_round.parse_metric
        for text in ("M=1,000", "M=1.5", "M=5ms", "M=2 M=bad", "otherM=2"):
            self.assertIsNone(parse(text, "M", "ns"), text)
        self.assertIsNone(parse("M=2.1", "M", "ns", r"M=(\d+)"))
        self.assertEqual(parse("M=42|OP=2", "M", "ns"), 42)

    def test_gamma_quantile_matches_even_degree_cdf(self):
        import math
        for df in (28, 32, 40, 100, 200):
            x = duodiscover_round.chi2_005(df) / 2
            cdf = 1 - math.exp(-x) * sum(x**j / math.factorial(j) for j in range(df // 2))
            self.assertAlmostEqual(cdf, 0.05, places=8)

    def test_guard_slowdown_and_missing_pairs_block_fast_path(self):
        runner = duodiscover_round
        contract = {"guard_limits_pct": {"cold": 10}, "budget": {"noise_repeats": 3}}
        def report(samples):
            medians = runner.guard_medians(contract, {"guard_samples_ns": {"cold": samples}})
            return {"guard_medians_ns": medians}
        base = report([100, 100, 100])
        self.assertIsNone(runner.guard_failure(contract, base, report([110, 110, 125])))
        self.assertTrue(runner.guard_failure(contract, base, report([1, 111, 112])))
        self.assertTrue(runner.guard_failure(contract, base, {}))
        for samples in ([1, 2], [1, 2, True], [1, 2, 0]):
            with self.assertRaises(SystemExit):
                report(samples)
        self.assertNotEqual(runner.report_digest(base), runner.report_digest(report([110] * 3)))

    def test_ambiguous_total_ms_matches_are_invalid_in_both_orders(self):
        issues = "P1_ISSUES_100K_COUNT=151 PAGES=4 TOTAL_MS=234"
        concurrent = "P1_CONCURRENT_100K_READS=64 TOTAL_MS=1342"
        for text in (issues + "\n" + concurrent, concurrent + "\n" + issues):
            self.assertIsNone(duodiscover_round.parse_metric(text, "TOTAL_MS", "ms"))
        self.assertEqual(
            duodiscover_round.parse_metric(issues, "TOTAL_MS", "ms"),
            234_000_000,
        )
        selector = r"P1_CONCURRENT_100K_READS=64 TOTAL_MS=([0-9]+)"
        self.assertEqual(
            duodiscover_round.parse_metric(issues + "\n" + concurrent, "TOTAL_MS", "ms", selector),
            1_342_000_000,
        )
        self.assertIsNone(
            duodiscover_round.parse_metric(concurrent + "\n" + concurrent, "TOTAL_MS", "ms", selector)
        )

    def test_between_run_baseline_drift_is_not_zero_noise(self):
        record = {
            "round_key": "noise-drift",
            "evaluations": [
                {"role": "baseline", "samples_ns": [100, 100]},
                {"role": "baseline", "samples_ns": [200, 200]},
            ]
        }
        duodiscover_round.freeze_noise(record)
        self.assertGreater(record.get("sigma_hat") or 0.0, 0.0)
        self.assertEqual(
            record.get("noise_sampling_unit"),
            "pooled log residuals of every snapshot evaluated more than once",
        )

    def test_open_retest_requires_a_nominated_diff(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        saved = json.loads(path.read_text())
        saved["phase"] = "SCREEN"
        saved.pop("nominated_diff", None)
        path.write_text(json.dumps(saved, indent=2) + "\n")
        refused = self.run_round("open-retest", "--baseline", head)
        self.assertNotEqual(refused.returncode, 0)
        saved["phase"] = "NOISE"
        path.write_text(json.dumps(saved, indent=2) + "\n")
        noise = self.run_round("open-retest", "--baseline", head)
        self.assertNotEqual(noise.returncode, 0)

    def test_unrelated_go_failure_is_harness_not_oracle(self):
        check = {
            "run": "^TestActivityP1History100kOptIn$",
            "oracle_fail": "failed to recover old UNKNOWN originals",
        }
        text = "--- FAIL: TestSomethingElse (0.00s)\n    other_test.go:12: boom\nFAIL\n"
        self.assertEqual(duodiscover_round.classify_go_failure(text, 1, check), "harness")
        intended = (
            "--- FAIL: TestActivityP1History100kOptIn (0.10s)\n"
            "    activity_p1_stress_test.go:94: failed to recover old UNKNOWN originals: only 0\n"
        )
        self.assertEqual(duodiscover_round.classify_go_failure(intended, 1, check), "oracle")

    def test_go_build_failure_is_harness_not_oracle(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "build failure is not a reproduced defect",
                                family="source-latency", surface="state-reads")
        contract = {
            "family": "source-latency",
            "title": "Build failure classification",
            "workload": "named go test must compile",
            "primary_metric": "P1_ISSUES_100K TOTAL_MS",
            "correctness": ["A compile error is not the intended oracle failure."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_p1_stress_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "check": {
                "kind": "go-test",
                "package": "./internal/state",
                "run": "^TestActivityP1History100kOptIn$",
                "metric_selector": r"P1_ISSUES_100K_COUNT=[0-9]+ PAGES=[0-9]+ TOTAL_MS=([0-9]+)",
                "metric_unit": "ms",
                "repeats": 2,
                "env": {"BOXWEAVE_ACTIVITY_P1_STRESS": "1"},
                "workload_oracle": self.passing_workload_oracle(),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "build.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "classify compile errors")
        original = (ROOT / "internal/state/activity_query.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/activity_query.go",
            original + "\nthis is not valid go\n",
            "broken.go",
        )
        result = self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff))
        payload = json.loads(result.stdout)
        self.assertFalse(payload["correct"])
        self.assertEqual(payload["failure_kind"], "harness")

    def test_unfiltered_empty_issues_candidate_is_rejected(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "unfiltered issues workload",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "concurrent_check.py"
        check.write_text(
            "import json, os, re, subprocess, sys\n"
            "root = os.environ['DUODISCOVER_WORKTREE']\n"
            "env = dict(os.environ, BOXWEAVE_ACTIVITY_P1_STRESS='1', CGO_ENABLED='1')\n"
            "proc = subprocess.run(['go','test','-count=1','-v','./internal/state',"
            "'-run','^TestActivityP1History100kOptIn$','-timeout','180s'],"
            " cwd=root, env=env, text=True, capture_output=True)\n"
            "text = proc.stdout + proc.stderr\n"
            "match = re.search(r'P1_CONCURRENT_100K_READS=64 TOTAL_MS=([0-9]+)', text)\n"
            "ok = proc.returncode == 0 and match is not None\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle',"
            " 'samples_ns': [int(match.group(1))*1000000] if match else [], 'exit': proc.returncode}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        oracle = Path(self.tmp.name) / "unfiltered_oracle.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "import json, os, pathlib, subprocess, sys, textwrap\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "target = root / 'internal/state/dd_unfiltered_oracle_test.go'\n"
            "target.write_text(textwrap.dedent('''\\\n"
            "package state\n"
            "import (\n"
            "\t\"context\"\n"
            "\t\"fmt\"\n"
            "\t\"path/filepath\"\n"
            "\t\"strings\"\n"
            "\t\"testing\"\n"
            "\t\"time\"\n"
            ")\n"
            "func TestDuoDiscoverUnfilteredIssues(t *testing.T) {\n"
            "\tctx := context.Background()\n"
            "\ts := newStore(t)\n"
            "\ttok := activityTestToken(t, s)\n"
            "\ttx, err := s.db.BeginTx(ctx, nil)\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tstmt, err := tx.PrepareContext(ctx, \"INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,work_ref,agent_ref,resource_key,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)\")\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tstart := time.Now().Add(-time.Hour).UnixNano()\n"
            "\tvar ids []string\n"
            "\tfor i := 0; i < 6; i++ {\n"
            "\t\tid := fmt.Sprintf(\"%032x\", i+1)\n"
            "\t\tstate := \"SUCCEEDED\"\n"
            "\t\tif i%2 == 1 { state = \"UNKNOWN\"; ids = append(ids, id) }\n"
            "\t\tif i == 0 { state = \"FAILED\" }\n"
            "\t\tif _, err = stmt.ExecContext(ctx, id, id, id, \"user-1001\", tok.ID, tok.ID, \"key-\"+id, \"box_exec\", id, []byte(\"{}\"), \"\", \"\", \"box:synthetic\", \"synthetic-box\", \"synthetic-gen\", state, start+int64(i), start+int64(i)); err != nil { t.Fatal(err) }\n"
            "\t}\n"
            "\tif err = stmt.Close(); err != nil { t.Fatal(err) }\n"
            "\tif err = tx.Commit(); err != nil { t.Fatal(err) }\n"
            "\tgot, err := s.ReadActivity(ctx, ActivityQuery{Layer: \"user-1001\", Requester: tok.ID, View: \"issues\", Limit: 2})\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tif len(got.Issues) != 2 || !got.Truncated || got.NextCursor == \"\" { t.Fatalf(\"unfiltered page: %+v\", got) }\n"
            "\tseen := map[string]bool{}\n"
            "\tvar order []string\n"
            "\tfor _, issue := range got.Issues {\n"
            "\t\tif issue.State != \"UNKNOWN\" || issue.Reason != \"UNRESOLVED_OPERATION\" { t.Fatalf(\"lost UNKNOWN: %+v\", issue) }\n"
            "\t\tif seen[issue.OperationID] { t.Fatal(\"duplicate unfiltered issue\") }\n"
            "\t\tseen[issue.OperationID] = true\n"
            "\t\torder = append(order, issue.OperationID)\n"
            "\t}\n"
            "\tnext, err := s.ReadActivity(ctx, ActivityQuery{Layer: \"user-1001\", Requester: tok.ID, View: \"issues\", Limit: 2, Cursor: got.NextCursor})\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tfor _, issue := range next.Issues {\n"
            "\t\tif seen[issue.OperationID] { t.Fatal(\"pagination duplicated an unfiltered issue\") }\n"
            "\t\tseen[issue.OperationID] = true\n"
            "\t}\n"
            "\tif len(seen) < 3 { t.Fatalf(\"unfiltered UNKNOWN visibility: %v\", seen) }\n"
            "\tforeign, err := s.ReadActivity(ctx, ActivityQuery{Layer: \"foreign-layer\", Requester: tok.ID, View: \"issues\", Limit: 2})\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tif len(foreign.Issues) != 0 { t.Fatalf(\"isolation failed: %+v\", foreign) }\n"
            "\treplay, err := s.ReadActivity(ctx, ActivityQuery{Layer: \"user-1001\", Requester: tok.ID, View: \"issues\", Limit: 2})\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tif len(replay.Issues) != 2 || replay.Issues[0].OperationID != order[0] || replay.Issues[1].OperationID != order[1] {\n"
            "\t\tt.Fatalf(\"unstable unfiltered order: %+v\", replay.Issues)\n"
            "\t}\n"
            "\tif len(got.History) == 0 { t.Fatal(\"missing History sample\") }\n"
            "\tif got.History[0].State != \"FAILED\" { t.Fatalf(\"History sample lost FAILED: %+v\", got.History) }\n"
            "\torphan := \"22222222-2222-4222-8222-000000000002\"\n"
            "\tif _, err = s.db.ExecContext(ctx, \"INSERT INTO network_bindings(project,box_uuid,incarnation,nic,bridge,acl,mac,ipv4,ipv6,state,observed_at) VALUES('user-1001',?,?,'eth0','bwbr0','bw-dd','02:16:3e:dd:00:01','10.24.18.201','fd43:18::c9','PINNED',1)\", orphan, orphan); err != nil { t.Fatal(err) }\n"
            "\torphanPage, err := s.ReadActivity(ctx, ActivityQuery{Layer: \"user-1001\", Requester: tok.ID, View: \"issues\", Limit: 50})\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tfoundOrphan := false\n"
            "\tfor _, issue := range orphanPage.Issues {\n"
            "\t\tif issue.Reason == \"NETWORK_ORPHAN_BINDING\" && issue.BoxUUID == orphan { foundOrphan = true }\n"
            "\t}\n"
            "\tif !foundOrphan { t.Fatalf(\"missing NETWORK_ORPHAN_BINDING: %+v\", orphanPage.Issues) }\n"
            "\tpath := strings.TrimSuffix(s.ExecArchiveDir(), \".exec-archive\")\n"
            "\tif path == \"\" || filepath.Base(path) != \"ledger.db\" { t.Fatal(path) }\n"
            "\tsnap, err := OpenDiagnosticSnapshot(ctx, path)\n"
            "\tif err != nil { t.Fatal(err) }\n"
            "\tdefer snap.Close()\n"
            "\tif _, err = snap.Schema(ctx); err != nil { t.Fatal(\"query-only diagnostic snapshot\", err) }\n"
            "}\n"
            "'''))\n"
            "try:\n"
            "    proc = subprocess.run(['go','test','-count=1','./internal/state',"
            "'-run','^TestDuoDiscoverUnfilteredIssues$','-timeout','180s'],"
            " cwd=root, env=dict(os.environ, CGO_ENABLED='1'), text=True, capture_output=True)\n"
            "finally:\n"
            "    if target.exists():\n"
            "        target.unlink()\n"
            "ok = proc.returncode == 0\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle',"
            " 'exit': proc.returncode, 'unfiltered_ok': ok, 'query_only_ok': ok,"
            " 'history_ok': ok, 'network_ok': ok,"
            " 'stdout_tail': (proc.stdout+proc.stderr)[-800:]}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Concurrent unfiltered activity reads",
            "workload": "64 mixed unfiltered ReadActivity calls",
            "primary_metric": "P1_CONCURRENT_100K_READS TOTAL_MS",
            "correctness": [
                "Unfiltered issues keep stable IDs, order, UNKNOWN visibility, pagination and isolation.",
            ],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_p1_stress_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 6,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "unfiltered.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "validate the timed unfiltered path")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        original = (ROOT / "internal/state/activity_query.go").read_text()
        needle = "\tcase \"issues\":\n\t\terr = readActivityIssues(ctx, tx, q, &result)\n"
        replacement = (
            "\tcase \"issues\":\n"
            "\t\tif q.WorkRef == \"\" {\n"
            "\t\t\tresult.Issues = nil\n"
            "\t\t\tbreak\n"
            "\t\t}\n"
            "\t\terr = readActivityIssues(ctx, tx, q, &result)\n"
        )
        self.assertIn(needle, original)
        diff = self.write_repo_diff(
            "internal/state/activity_query.go",
            original.replace(needle, replacement, 1),
            "empty-unfiltered.go",
        )
        result = self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff))
        payload = json.loads(result.stdout)
        self.assertFalse(payload["correct"])
        self.assertEqual(payload["failure_kind"], "oracle")

    def test_freeze_refuses_frozen_check_without_baseline_dry_run(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "missing dry-run")
        check = Path(self.tmp.name) / "missing_dry_run.py"
        check.write_text("print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "correctness-reliability",
            "title": "missing dry-run",
            "workload": "freeze must wait for a baseline dry-run",
            "primary_metric": "pass/fail",
            "correctness": ["Dry-run first."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-dry-run.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "freeze without dry-run")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("dry-run the discovered check", refused.stderr)

    def test_failed_go_dump_keeps_the_assertion_excerpt(self):
        dump = (
            "    activity_query_test.go:83: first issues page hid the attention UNKNOWN\n"
            + ("{Disposition:ACTIVE_DEPENDENCY_NOT_ERROR} " * 80)
            + "\nFAIL\n"
        )
        excerpt = duodiscover_round.failure_excerpt(dump)
        self.assertIn("first issues page hid the attention UNKNOWN", excerpt)
        self.assertNotIn("Disposition:ACTIVE_DEPENDENCY_NOT_ERROR", excerpt)

    def test_debug_report_flags_unknown_debug_note_and_separates_product_outcome(self):
        baseline = "debug-refuse-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        self.record_debug_notes()
        refused = self.run_round(
            "debug-note", "--step", "not_a_real_step",
            "--input", '{"ok":true}', "--output", '{"ok":true}')
        self.assertNotEqual(refused.returncode, 0)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "refused note", "--retry", "use a known step")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertEqual(report["product_outcome"], "NO_CHANGE")
        self.assertFalse(report["process_ok"], report)
        self.assertIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])

    def test_python_performance_evaluate_repeats_and_records_workload_ok(self):
        head, record = self.seed_frozen_performance_round()
        self.assertEqual(record["contract"]["check"]["repeats"], 2)
        measured = self.run_round("evaluate", "--baseline", head, "--side", "baseline")
        self.assertEqual(measured.returncode, 0, measured.stdout + measured.stderr)
        payload = json.loads(measured.stdout)
        self.assertTrue(payload["correct"])
        self.assertTrue(payload["workload_ok"])
        self.assertGreaterEqual(len(payload["samples_ns"]), 2)

    def test_performance_freeze_refuses_failing_workload_oracle_dry_run(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "failing workload oracle",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "pass_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "fail_workload.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Failing workload oracle",
            "workload": "baseline oracle must pass",
            "primary_metric": "median_ns",
            "correctness": ["The workload oracle covers the timed path."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "The timed path stays correct and the workload oracle still passes.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "fail-oracle.json"
        path.write_text(json.dumps(contract))
        dry = json.loads(self.run_round("dry-run", "--baseline", head, "--contract", str(path)).stdout)
        self.assertFalse(dry["correct"])
        self.assertFalse(dry["workload_ok"])
        refused = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "oracle failed on baseline")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("workload oracle", refused.stderr)

    def test_debug_report_flags_truncated_verdict_json(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "SELECTED"
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text("")
        baseline = self.frozen_report(record, "baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(record, "candidate", "cand", [900, 910])
        self.record_reports(record, baseline, candidate)
        record = json.loads(path.read_text())
        record["debug"] = True
        path.write_text(json.dumps(record, indent=2) + "\n")
        truncated = {
            "role": "baseline",
            "candidate_id": "baseline",
            "median_ns": baseline["median_ns"],
            "samples_ns": baseline["samples_ns"],
            "correct": True,
            "report_digest": baseline["report_digest"],
        }
        base_path = Path(self.tmp.name) / "truncated-base.json"
        cand_path = Path(self.tmp.name) / "truncated-cand.json"
        base_path.write_text(json.dumps(truncated))
        cand_path.write_text(json.dumps(candidate))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(verdict["status"], "INVALID_EVIDENCE")
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "truncated verdict", "--retry", "pass full evaluate JSON")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(report["process_ok"], report)
        self.assertIn("verdict_evidence_complete", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertIn("verdict_evidence_complete", [row["id"] for row in review["findings"]])

    def test_debug_report_recovers_an_earlier_invalid_verdict(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "SELECTED"
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text("")
        baseline = self.frozen_report(record, "baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(record, "candidate", "cand", [900, 910])
        self.record_reports(record, baseline, candidate)
        record = json.loads(path.read_text())
        record["debug"] = True
        path.write_text(json.dumps(record, indent=2) + "\n")
        truncated = {
            "role": "baseline",
            "candidate_id": "baseline",
            "median_ns": baseline["median_ns"],
            "samples_ns": baseline["samples_ns"],
            "correct": True,
            "report_digest": baseline["report_digest"],
        }
        base_path = Path(self.tmp.name) / "recover-truncated-base.json"
        cand_path = Path(self.tmp.name) / "recover-truncated-cand.json"
        base_path.write_text(json.dumps(truncated))
        cand_path.write_text(json.dumps(candidate))
        refused = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(refused["status"], "INVALID_EVIDENCE")
        full_base, full_cand = self.write_pair(baseline, candidate, "recover-full")
        recovered = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(full_base),
            "--candidate-json", str(full_cand)).stdout)
        self.assertNotEqual(recovered["status"], "INVALID_EVIDENCE")
        self.run_round("inventory")
        self.record_debug_notes()
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "recovered verdict", "--retry", "none")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("verdict_evidence_complete", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("recovered_invalid_verdict", [row["id"] for row in review["findings"]])

    def test_self_review_flags_screening_before_noise_is_frozen(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "SELECTED"
        record.pop("sigma_hat", None)
        record.pop("noise_model", None)
        record.pop("frozen_noise_ratio", None)
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text("")
        baseline = self.frozen_report(record, "baseline", "baseline", [1000, 1100])
        candidate = self.frozen_report(record, "candidate", "cand", [900, 910])
        self.record_reports(record, baseline, candidate)
        record = json.loads(path.read_text())
        record["debug"] = True
        record.pop("sigma_hat", None)
        record.pop("noise_model", None)
        record.pop("frozen_noise_ratio", None)
        path.write_text(json.dumps(record, indent=2) + "\n")
        base_path, cand_path = self.write_pair(baseline, candidate, "noise-unfrozen")
        refused = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(refused["status"], "INVALID_EVIDENCE")
        self.assertEqual(refused["reason"], "noise is not frozen")
        self.run_round("inventory")
        self.record_debug_notes()
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "noise was not frozen", "--retry", "evaluate baseline twice")
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("noise_not_frozen", [row["id"] for row in review["findings"]])
        self.assertTrue(review["optimize_duodiscover"], review)

    def malformed_allowed_patch(self, name="malformed.diff"):
        return self.write_patch(
            "--- a/internal/state/activity_query.go\t2026-12-24 00:00:00 +0000\n"
            "+++ internal/state/activity_query.go\t2026-12-24 00:00:01 +0000\n"
            "@@ -1,1 +1,2 @@\n"
            " package state\n"
            "+// malformed inspect-patch fixture\n",
            name,
        )

    def test_debug_report_flags_unrecovered_inspect_patch_refusal(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.freeze_debug_correctness(
            head,
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "unrecovered inspect patch",
        )
        refused = self.run_round(
            "inspect-patch", "--baseline", head, "--patch", str(self.malformed_allowed_patch()))
        self.assertNotEqual(refused.returncode, 0)
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "inspect-patch refused", "--retry", "write a git diff")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertFalse(report["process_ok"], report)
        self.assertIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])

    def test_debug_report_recovers_inspect_patch_after_a_later_success(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.freeze_debug_correctness(
            head,
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "recovered inspect patch",
        )
        refused = self.run_round(
            "inspect-patch", "--baseline", head, "--patch", str(self.malformed_allowed_patch("bad.diff")))
        self.assertNotEqual(refused.returncode, 0)
        original = (ROOT / "internal/state/activity_query.go").read_text()
        valid = self.write_repo_diff(
            "internal/state/activity_query.go",
            original.replace("package state\n", "package state\n// recovered inspect-patch fixture\n", 1),
            "recovered.go",
        )
        accepted = json.loads(self.run_round(
            "inspect-patch", "--baseline", head, "--patch", str(valid)).stdout)
        self.assertEqual(accepted["status"], "ACCEPTED", accepted)
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "recovered inspect-patch", "--retry", "write a git diff first")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("recovered_inspect_patch", [row["id"] for row in review["findings"]])
        self.assertTrue(review["optimize_duodiscover"], review)

    def test_self_review_refuses_an_unfinished_recorded_round(self):
        baseline = "self-review-live-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        refused = self.run_round("self-review")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("finish the recorded round", refused.stderr)

    def test_rejected_evaluate_does_not_consume_true_eval_budget(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "rejected patch budget")
        check = Path(self.tmp.name) / "budget_check.py"
        check.write_text(
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Rejected patch budget",
            "workload": "rejected evaluate must not spend a true evaluation",
            "primary_metric": "pass/fail",
            "correctness": ["A rejected patch is not a measurement."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "budget.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        frozen = json.loads(self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "rejected patch budget").stdout)
        self.assertEqual(frozen["true_evals_used"], 0)
        bad = Path(self.tmp.name) / "bad.diff"
        bad.write_text("this is not a patch\n")
        refused = self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(bad))
        self.assertNotEqual(refused.returncode, 0)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["true_evals_used"], 0)

    def test_completed_finish_requires_product_evidence(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        marker = "DUODISCOVER_CONTROLLED_REPAIR_MARKER"
        check = Path(self.tmp.name) / "complete_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Completed evidence",
            "workload": "controlled repair evidence",
            "primary_metric": "pass/fail",
            "correctness": ["COMPLETED needs retrievable evidence."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 8,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "complete.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "completed evidence")
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "completed evidence")
        baseline = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + f"\n// {marker}\n",
            "complete.go",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff)).stdout)
        base_path = Path(self.tmp.name) / "complete-base.json"
        cand_path = Path(self.tmp.name) / "complete-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        self.run_round("verdict", "--baseline", head, "--baseline-json", str(base_path),
                       "--candidate-json", str(cand_path))
        self.run_round("open-retest", "--baseline", head)
        final_base = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline", "--final-retest").stdout)
        final_cand = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), "--final-retest").stdout)
        base_path.write_text(json.dumps(final_base))
        cand_path.write_text(json.dumps(final_cand))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(verdict["success"], verdict)
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "missing product evidence")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("evidence tier", refused.stderr)
        missing_closeout = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "confirmed source gain",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertNotEqual(missing_closeout.returncode, 0)
        self.assertIn("topic closeout", missing_closeout.stderr)
        remaining = Path(self.tmp.name) / "remaining-closeout.json"
        remaining.write_text(json.dumps(self.closeout_payload(
            "remaining", ["issuesRenameChainReaches"], fact="completed evidence")))
        recorded_remaining = self.run_round(
            "closeout", "--baseline", head, "--evidence", str(remaining))
        self.assertEqual(recorded_remaining.returncode, 0, recorded_remaining.stdout + recorded_remaining.stderr)
        remaining_finish = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "confirmed source gain",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertNotEqual(remaining_finish.returncode, 0)
        self.assertIn("remaining sibling", remaining_finish.stderr)
        continued = self.run_round("continue-closure", "--baseline", head)
        self.assertEqual(continued.returncode, 0, continued.stdout + continued.stderr)
        unrelated = self.opportunity_payload(
            "closure unrelated lead", family="source-latency", surface="mcp-tools")
        unrelated_path = Path(self.tmp.name) / "unrelated-closure.json"
        unrelated_path.write_text(json.dumps(unrelated))
        refused_unrelated = self.run_round(
            "discover", "--baseline", head, "--opportunity", str(unrelated_path))
        self.assertNotEqual(refused_unrelated.returncode, 0)
        self.assertIn("unrelated topic", refused_unrelated.stderr)
        sibling = self.opportunity_payload("completed evidence")
        sibling["reason"] = "remaining sibling reader issuesRenameChainReaches still disagrees"
        sibling_path = Path(self.tmp.name) / "sibling-closure.json"
        sibling_path.write_text(json.dumps(sibling))
        rediscovered = self.run_round(
            "discover", "--baseline", head, "--opportunity", str(sibling_path))
        self.assertEqual(rediscovered.returncode, 0, rediscovered.stdout + rediscovered.stderr)
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "remaining sibling reader")
        baseline = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff)).stdout)
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        self.run_round("verdict", "--baseline", head, "--baseline-json", str(base_path),
                       "--candidate-json", str(cand_path))
        self.run_round("open-retest", "--baseline", head)
        final_base = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline", "--final-retest").stdout)
        final_cand = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), "--final-retest").stdout)
        base_path.write_text(json.dumps(final_base))
        cand_path.write_text(json.dumps(final_cand))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(verdict["success"], verdict)
        self.record_closeout(head, fact="completed evidence")
        mismatched = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "confirmed source gain",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0",
            "--product-paths", "internal/state/credential_inventory.go internal/native/forward.go")
        self.assertNotEqual(mismatched.returncode, 0)
        self.assertIn("nominated diff", mismatched.stderr)
        finished = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "confirmed source gain",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        evidence = json.loads(finished.stdout)["handoff"]["product_evidence"]
        self.assertEqual(evidence["baseline"], head)
        self.assertTrue(evidence["check_digest"])
        self.assertEqual(evidence["workload_oracle_digest"], evidence["check_digest"])
        self.assertEqual(evidence["baseline_evaluate"]["role"], "final-baseline")
        self.assertEqual(evidence["candidate_evaluate"]["role"], "final-candidate")
        self.assertEqual(evidence["product_pr"], "https://github.com/vanishs/boxweave/pull/0")
        self.assertEqual(evidence["nominated_paths"], ["internal/state/credential_inventory.go"])
        self.assertEqual(evidence["product_paths"], ["internal/state/credential_inventory.go"])

    def test_fidelity_permutation_shuffles_yardstick_scores(self):
        body = Path(ROUND).read_text().split("def permutation_p", 1)[1].split("\ndef ", 1)[0]
        self.assertIn('proxies = [item["proxy"] for item in pairs]', body)
        self.assertNotIn('truths = [item["true"] for item in pairs]', body)

    def test_freeze_refuses_missing_repaired_behavior(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "missing repaired behavior")
        check = Path(self.tmp.name) / "repair_behavior.py"
        check.write_text(
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Missing repaired behavior",
            "workload": "freeze must record accepted repaired behavior",
            "primary_metric": "pass/fail",
            "correctness": ["Record the repaired behavior."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-repair.json"
        path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        refused = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "missing repaired behavior")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("repaired behavior", refused.stderr)
        self.assertEqual(json.loads(dry.stdout)["freeze_blockers"], ["repaired_behavior"])
        for bad in ([], {}, True, "   "):
            self.assertFalse(duodiscover_round.has_repaired_behavior({"repaired_behavior": bad}))
        contract["repaired_behavior"] = "Accept the intended behavior only with the frozen control."
        path.write_text(json.dumps(contract))
        reused = self.run_round("freeze", "--baseline", head, "--contract", str(path),
                                "--reason", "supply only the missing acceptance description")
        self.assertEqual(reused.returncode, 0, reused.stderr)

    def test_discovery_stop_records_independent_control_or_reports_missing_evidence(self):
        for mode in ("missing", "checked", "blocked", "deferred"):
            self.state = Path(self.tmp.name) / mode
            self.env["DUODISCOVER_STATE_DIR"] = str(self.state)
            start = json.loads(self.run_round("start", "--query", "DuoDiscover DuoDiscover",
                                              "--baseline", mode).stdout)
            payload = self.opportunity_payload("socket identity")
            payload["leads"][2]["status"] = "candidate"
            path = Path(self.tmp.name) / "leads.json"
            args = ("discover", "--baseline", mode, "--opportunity", str(path), "--brief")
            path.write_text(json.dumps(payload))
            brief = json.loads(self.run_round(*args).stdout)
            hint = brief["advice"]["after_disproof"]
            self.assertEqual(hint["lead"], "recovery fixture")
            if mode != "missing":
                note = payload["follow_up"] = {"outcome": mode, "lead": hint["lead"]}
                path.write_text(json.dumps(payload))
                self.assertNotEqual(self.run_round(*args).returncode, 0)
                if mode == "checked":
                    note.update(observation="partial reply refused", control="complete reply accepted")
                else:
                    note.update(reason="missing installed build", retry="build matches HEAD")
                path.write_text(json.dumps(payload))
                self.assertNotIn("after_disproof", json.loads(self.run_round(*args).stdout)["advice"])
            done = json.loads(self.run_round("finish", "--baseline", mode, "--outcome", "NO_CHANGE",
                                             "--reason", "readers agree", "--retry", "new evidence").stdout)
            self.assertEqual(done["handoff"]["opportunity"].get("follow_up"), payload.get("follow_up"))
            review = json.loads(self.run_round("self-review", "--round-key", start["round_key"]).stdout)
            self.assertEqual("discovery_stop_review" in review["maintenance_guides"].get("D2", {}).get("notes", []),
                             mode == "missing")
            self.assertFalse(done["handoff"]["report"]["confirmed_gain"])

    def test_discovery_hint_skips_covered_and_frozen_paths(self):
        r = duodiscover_round
        op = self.opportunity_payload("socket")
        for lead in op["leads"][1:]:
            lead["status"] = "covered"
        self.assertIsNone(r.discovery_follow_up(op))
        op["leads"][1]["status"] = "candidate"
        self.assertIsNotNone(r.discovery_follow_up(op))
        for guard in ({"phase": "CLOSURE"}, {"contract": {"decision": "correctness"}},
                      {"check_restarts": [{}]}, {"status": "NO_CHANGE"}):
            self.assertNotIn("after_disproof", r.search_advice(dict(guard, opportunity=op)))

    def test_discovery_pivot_requires_fresh_proof_and_rebinds_closeout(self):
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        path = Path(self.tmp.name) / "pivot.json"
        first = self.opportunity_payload("old reader")
        first["target_share"] = 0.5
        path.write_text(json.dumps(first))
        args = ("discover", "--baseline", head, "--opportunity", str(path))
        self.assertEqual(self.run_round(*args).returncode, 0)
        contract = self.write_correctness_repair_contract("PIVOT_CHECK")
        self.dry_run_contract(head, contract)
        self.assertIn("baseline_dry_run", json.loads(self.run_round(*args).stdout))
        second = self.record_opportunity(head, "new reader")
        freeze = ("freeze", "--baseline", head, "--contract", str(contract), "--reason", "pivot")
        refused = self.run_round(*freeze)
        self.assertNotEqual(refused.returncode, 0, "stale proof accepted for new lead")
        self.assertIn("dry-run", refused.stderr)
        self.assertEqual(second["original_fact"], "new reader")
        for key in ("baseline_dry_run", "target_share", "amdahl_bound"):
            self.assertNotIn(key, second)
        self.assertEqual(second["discovery_history"][0]["chosen"], "old reader")
        self.dry_run_contract(head, contract)
        self.assertEqual(self.run_round(*freeze).returncode, 0)

    def test_discover_refuses_a_single_surface_catalog(self):
        baseline = "narrow-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("narrow fixture")
        for lead in payload["leads"]:
            lead["surface"] = "state-reads"
        payload["rejected"][0]["surface"] = "state-reads"
        payload["surveyed_surfaces"] = ["state-reads"]
        path = Path(self.tmp.name) / "narrow-opportunity.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("two surfaces", refused.stderr)

    def test_discover_refuses_reselecting_the_last_handoff_topic(self):
        first = "handoff-first-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", first)
        self.record_opportunity(first, "repeated ledger lead")
        self.run_round("finish", "--baseline", first, "--outcome", "NO_CHANGE",
                       "--reason", "first round", "--retry", "look elsewhere")
        second = "handoff-second-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", second)
        payload = self.opportunity_payload("repeated ledger lead")
        path = Path(self.tmp.name) / "repeat-opportunity.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", second, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("last handoff topic", refused.stderr)
        payload["remeasured_remaining_cost"] = True
        payload["reason"] = "remaining cost was remeasured on this baseline"
        path.write_text(json.dumps(payload))
        accepted = self.run_round("discover", "--baseline", second, "--opportunity", str(path))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

    def test_discover_requires_the_previous_topic_in_the_catalog(self):
        first = "catalog-first-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", first)
        self.record_opportunity(first, "previous catalog topic")
        self.run_round("finish", "--baseline", first, "--outcome", "NO_CHANGE",
                       "--reason", "first round", "--retry", "survey other surfaces")
        second = "catalog-second-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", second)
        payload = self.opportunity_payload("new surface lead")
        payload["leads"] = [row for row in payload["leads"] if row["lead"] != "previous catalog topic"]
        path = Path(self.tmp.name) / "missing-previous.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", second, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("last handoff topic", refused.stderr)

    def test_completed_closeout_requires_compared_reader_remeasurement(self):
        head, record = self.seed_bound_round()
        baseline, candidate = self.final_pair(record)
        self.record_reports(record, baseline, candidate)
        base_path = Path(self.tmp.name) / "closeout-base.json"
        cand_path = Path(self.tmp.name) / "closeout-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        result = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(result["success"], result)
        payload = self.closeout_payload(family="source-latency", fact="native ledger " + head)
        payload["readers"] = [
            payload["readers"][0],
            {
                "reader": "unrelatedReader",
                "agrees": True,
                "evidence": "this reader is not a compared reader of the chosen fact",
            },
        ]
        path = Path(self.tmp.name) / "narrow-closeout.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("closeout", "--baseline", head, "--evidence", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("compared readers", refused.stderr)

    def test_performance_freeze_refuses_state_oracle_without_query_only_reads(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "state read without query-only oracle",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "state_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "writable_only_oracle.py"
        oracle.write_text("print('{\"correct\": true, \"exit\": 0}')\n")
        contract = {
            "family": "source-latency",
            "title": "State read without query-only oracle",
            "workload": "changed state read",
            "primary_metric": "median_ns",
            "correctness": ["The timed path stays correct."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "The timed state read stays correct.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-query-only.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("query-only diagnostic snapshot", refused.stderr)

    def test_self_review_flags_sqlite_write_without_query_only_oracle(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["allowed_paths"] = ["internal/state/activity_query.go"]
        record["contract"]["decision"] = "performance"
        path.write_text(json.dumps(record, indent=2) + "\n")
        frozen_oracle = Path(record["contract"]["check"]["workload_oracle_path"])
        frozen_oracle.write_text("print('{\"correct\": true, \"exit\": 0}')\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "exit": 0,
            "input": {
                "cmd": "inspect-patch",
                "patch_contents": (
                    "diff --git a/internal/state/activity_query.go b/internal/state/activity_query.go\n"
                    "+func prepare() { _, _ = tx.Exec(`CREATE TEMP TABLE activity_name_lineage(id TEXT)`) }\n"
                ),
            },
            "output": {"status": "ACCEPTED"},
        }) + "\n")
        self.run_round("inventory")
        self.record_debug_notes()
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("oracle_missed_query_only_reads", ids)
        self.assertIn("candidate_write_without_query_only_oracle", ids)
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertGreater(review["apply_count"], 0)

        record["contract"]["allowed_paths"] = ["scripts/test_uninstall_core.py"]
        record["nominated_paths"] = ["scripts/test_uninstall_core.py"]
        path.write_text(json.dumps(record, indent=2) + "\n")
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "exit": 0,
            "input": {
                "cmd": "inspect-patch",
                "patch_contents": (
                    "diff --git a/scripts/test_uninstall_core.py b/scripts/test_uninstall_core.py\n"
                    "+        self.insert(\"INSERT INTO operations(id,layer) VALUES(?,?)\", (\"a\", self.project))\n"
                ),
            },
            "output": {"status": "ACCEPTED"},
        }) + "\n")
        fixture_review = json.loads(self.run_round("self-review").stdout)
        fixture_ids = [row["id"] for row in fixture_review["findings"]]
        self.assertNotIn("candidate_write_without_query_only_oracle", fixture_ids)

    def test_performance_dry_run_refuses_oracle_without_executed_query_only_flag(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "query-only comment without executed read",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "state_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "comment_only_oracle.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "print('{\"correct\": true, \"exit\": 0}')\n"
        )
        contract = {
            "family": "source-latency",
            "title": "State read without executed query-only flag",
            "workload": "changed state read",
            "primary_metric": "median_ns",
            "correctness": ["The timed path stays correct."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "The timed state read stays correct.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-query-only-flag.json"
        path.write_text(json.dumps(contract))
        dry = json.loads(self.run_round("dry-run", "--baseline", head, "--contract", str(path)).stdout)
        self.assertFalse(dry["correct"])
        self.assertFalse(dry["workload_ok"])
        refused = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "oracle omitted executed query-only evidence")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("workload oracle", refused.stderr)

    def test_issues_oracle_without_unfiltered_flag_is_rejected(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "issues oracle without unfiltered flag",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "issues_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "issues_oracle.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "# got.History\n"
            "# NETWORK_ORPHAN_BINDING\n"
            "print('{\"correct\": true, \"exit\": 0, \"query_only_ok\": true, "
            "\"history_ok\": true, \"network_ok\": true}')\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Unfiltered issues without executed flag",
            "workload": "unfiltered issues reads",
            "primary_metric": "median_ns",
            "correctness": ["Unfiltered issues stay visible."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "Unfiltered issues stay correct.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-unfiltered-flag.json"
        path.write_text(json.dumps(contract))
        dry = json.loads(self.run_round("dry-run", "--baseline", head, "--contract", str(path)).stdout)
        self.assertFalse(dry["correct"])
        self.assertFalse(dry["workload_ok"])

    def test_a1_noise_pools_every_repeated_snapshot(self):
        record = {
            "round_key": "noise-pool",
            "baseline": "abc",
            "evaluations": [
                {"role": "baseline", "median_ns": 100, "samples_ns": [100, 100], "correct": True},
                {"role": "baseline", "median_ns": 102, "samples_ns": [102, 102], "correct": True},
                {"role": "candidate", "candidate_id": "cand", "median_ns": 80, "samples_ns": [80, 80], "correct": True},
                {"role": "candidate", "candidate_id": "cand", "median_ns": 120, "samples_ns": [120, 120], "correct": True},
            ],
        }
        duodiscover_round.freeze_noise(record)
        self.assertGreater(record.get("sigma_hat") or 0.0, 0.0)
        self.assertIn("baseline:abc", record.get("noise_snapshots") or [])
        self.assertIn("candidate:cand", record.get("noise_snapshots") or [])

    def test_candidate_timer_or_fixture_edit_is_refused(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        check = Path(self.tmp.name) / "timer_check.py"
        check.write_text("print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "correctness-reliability",
            "title": "Timer and fixture stay frozen",
            "workload": "reject candidate edits to tests or fixtures",
            "primary_metric": "pass/fail",
            "correctness": ["Tests and fixtures stay frozen."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The frozen check accepts the repaired behavior.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "timer.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "timer freeze")
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path), "--reason", "timer stays frozen")
        oracle = ROOT / "internal/state/network_native_inventory_test.go"
        edited = Path(self.tmp.name) / "timer_edit.go"
        edited.write_text(oracle.read_text() + "\n// timer edit\n")
        diff = Path(self.tmp.name) / "timer.diff"
        raw = subprocess.run(
            ["git", "diff", "--no-index", "--",
             "internal/state/network_native_inventory_test.go", str(edited)],
            cwd=ROOT, capture_output=True, text=True,
        )
        diff.write_text(raw.stdout.replace("b" + str(edited), "b/internal/state/network_native_inventory_test.go")
                        .replace(str(edited), "internal/state/network_native_inventory_test.go"))
        refused = self.run_round("inspect-patch", "--baseline", head, "--patch", str(diff))
        self.assertNotEqual(refused.returncode, 0)
        payload = json.loads(refused.stdout)
        self.assertEqual(payload["status"], "REFUSED")
        self.assertEqual(payload["reason"], "candidate edits a timer, fixture, test or oracle")

    def test_missing_operation_metric_names_wall_time_refusal(self):
        check = {
            "kind": "go-test",
            "package": "./internal/state",
            "run": "^TestAdmissionIdempotencyAndRevocation$",
            "metric_key": "TOTAL_MS",
            "metric_unit": "ms",
            "repeats": 1,
        }
        payload = duodiscover_round.run_check_payload(
            check, "performance", ROOT, 120, frozen=True,
        )
        self.assertFalse(payload["correct"])
        self.assertEqual(payload.get("samples_ns") or [], [])
        self.assertEqual(payload.get("failure_kind"), "harness")
        self.assertIn("whole-command wall time is not a score", payload.get("reason") or "")

    def test_issues_network_oracle_without_orphan_coverage_is_rejected(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "issues network diagnosis without orphan coverage",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "issues_network_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "binding_only_oracle.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "# got.History\n"
            "# NETWORK_CREATE_LINEAGE_MISMATCH\n"
            "print('{\"correct\": true, \"exit\": 0, \"query_only_ok\": true, "
            "\"unfiltered_ok\": true, \"history_ok\": true, \"network_ok\": true}')\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Issues network diagnosis without orphan coverage",
            "workload": "unfiltered issues reads",
            "primary_metric": "median_ns",
            "correctness": ["Owned-Box binding diagnosis stays visible."],
            "allowed_paths": ["internal/state/activity_network_issues.go"],
            "oracle_paths": ["internal/state/activity_network_orphans_n3_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "Issues network diagnosis stays correct.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-orphan.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("orphan binding diagnosis", refused.stderr)

    def test_self_review_flags_issues_oracle_without_orphan_coverage(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["allowed_paths"] = ["internal/state/activity_network_issues.go"]
        record["contract"]["decision"] = "performance"
        path.write_text(json.dumps(record, indent=2) + "\n")
        frozen_oracle = Path(record["contract"]["check"]["workload_oracle_path"])
        frozen_oracle.write_text(
            "OpenDiagnosticSnapshot(ctx, path)\n"
            "got.History\n"
            "NETWORK_CREATE_LINEAGE_MISMATCH\n"
            "print('{\"correct\": true, \"exit\": 0, \"query_only_ok\": true, "
            "\"unfiltered_ok\": true, \"history_ok\": true, \"network_ok\": true}')\n"
        )
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "exit": 0,
            "input": {
                "cmd": "inspect-patch",
                "patch_contents": (
                    "diff --git a/internal/state/activity_network_issues.go "
                    "b/internal/state/activity_network_issues.go\n"
                    "+func activityOrphanNetworkBindings() {}\n"
                ),
            },
            "output": {"status": "ACCEPTED"},
        }) + "\n")
        self.run_round("inventory")
        self.record_debug_notes()
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("oracle_missed_orphan_bindings", ids)
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertGreater(review["apply_count"], 0)

    def test_discover_refuses_catalog_without_correctness_lead(self):
        baseline = "defect-catalog-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency only catalog",
                                           family="source-latency", surface="state-reads")
        for lead in payload["leads"]:
            if lead.get("family") == "correctness-reliability" or lead.get("surface") in {
                    "correctness-refusal", "recovery-unknown"}:
                lead["family"] = "engineering-efficiency"
                lead["surface"] = "install-upgrade"
        path = Path(self.tmp.name) / "no-correctness-lead.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("correctness or recovery lead", refused.stderr)

    def test_discover_refuses_missing_defect_inspection(self):
        baseline = "defect-missing-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency without defect inspection",
                                           family="source-latency", surface="state-reads")
        payload.pop("defect_inspection")
        path = Path(self.tmp.name) / "missing-defect.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("defect_inspection", refused.stderr)

    def test_discover_refuses_unobserved_defect_inspection(self):
        baseline = "defect-unobserved-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency after unobserved defects",
                                           family="source-latency", surface="state-reads")
        payload["defect_inspection"]["outcome"] = "unobserved"
        payload["defect_inspection"]["evidence"] = "tests and CI were not inspected"
        path = Path(self.tmp.name) / "unobserved-defect.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("unobserved", refused.stderr)

    def test_discover_refuses_latency_while_reproduced_defect_remains(self):
        baseline = "defect-latency-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("batch another issues scan",
                                           family="source-latency", surface="state-reads")
        payload["leads"].append({
            "lead": "UNKNOWN recovery defect",
            "family": "correctness-reliability",
            "surface": "recovery-unknown",
            "why": "reproduced wrong recovery behavior",
            "status": "candidate",
        })
        payload["defect_inspection"] = {
            "checked": ["correctness-refusal", "recovery-unknown", "ci-tests", "recent_source"],
            "outcome": "defect_found",
            "recent_source_files": self.recent_source_files(),
            "compared_readers": ["createNameLineageOK", "issuesRenameChainReaches"],
            "evidence": "recovery fixture reproduced the UNKNOWN defect after reading " + self.recent_source_files()[0],
        }
        path = Path(self.tmp.name) / "latency-over-defect.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("reproduced defect", refused.stderr)

    def test_discover_accepts_repair_when_defect_found(self):
        baseline = "defect-repair-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("UNKNOWN recovery defect",
                                           family="correctness-reliability",
                                           surface="recovery-unknown")
        payload["defect_inspection"] = {
            "checked": ["correctness-refusal", "recovery-unknown", "ci-tests", "recent_source"],
            "outcome": "defect_found",
            "recent_source_files": self.recent_source_files(),
            "compared_readers": ["createNameLineageOK", "issuesRenameChainReaches"],
            "evidence": "recovery fixture reproduced the UNKNOWN defect after reading " + self.recent_source_files()[0],
        }
        path = Path(self.tmp.name) / "repair-defect.json"
        path.write_text(json.dumps(payload))
        accepted = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

    def test_self_review_flags_missing_defect_inspection(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["opportunity"].pop("defect_inspection", None)
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text("")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("missing_defect_inspection", ids)
        self.assertIn("missing_defect_inspection", review["maintenance_guides"]["D1"]["proposals"])
        self.assertTrue(review["optimize_duodiscover"], review)
        self.assertIn(".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                      review["allowed_paths"])
        self.assertNotIn(".agents/skills/boxweave-duodiscover/references/duodiscover.md",
                         review["allowed_paths"])

    def test_select_refuses_without_discover_complete_opportunity(self):
        baseline = "select-bypass-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        refused = self.run_round(
            "select", "--baseline", baseline, "--task", "native-ledger-proven-create",
            "--reason", "helper without discover")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("compared opportunity", refused.stderr)

    def test_freeze_refuses_family_mismatch(self):
        baseline = "family-mismatch-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.record_opportunity(baseline, "controlled repair")
        contract = {
            "family": "source-latency",
            "title": "mismatched family",
            "workload": "freeze must keep the discovered family",
            "primary_metric": "median_ns",
            "correctness": ["The discovered family stays frozen."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "The timed path stays correct.",
            "check": {
                "kind": "python",
                "source": str(Path(self.tmp.name) / "mismatch.py"),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        Path(contract["check"]["source"]).write_text(
            "print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        path = Path(self.tmp.name) / "mismatch.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("family must match", refused.stderr)

    def test_discover_refuses_defect_inspection_without_ci_tests(self):
        baseline = "defect-ci-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency without CI inspection",
                                           family="source-latency", surface="state-reads")
        payload["defect_inspection"]["checked"] = ["correctness-refusal", "recovery-unknown"]
        path = Path(self.tmp.name) / "missing-ci.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("ci-tests", refused.stderr)

    def test_discover_refuses_none_found_without_recent_source(self):
        baseline = "defect-source-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency without recent source",
                                           family="source-latency", surface="state-reads")
        payload["defect_inspection"]["checked"] = ["correctness-refusal", "recovery-unknown", "ci-tests"]
        payload["defect_inspection"].pop("recent_source_files")
        payload["defect_inspection"].pop("compared_readers")
        payload["defect_inspection"]["evidence"] = "source tests passed and recent CI had no failures"
        path = Path(self.tmp.name) / "tests-only-none-found.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("recent_source", refused.stderr)

    def test_discover_refuses_skipping_correctness_lead_from_tests_only(self):
        baseline = "defect-skip-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency after tests-only skip",
                                           family="source-latency", surface="state-reads")
        for lead in payload["leads"]:
            if lead.get("surface") == "recovery-unknown":
                lead["why"] = "existing tests passed and no reproduced defect"
        path = Path(self.tmp.name) / "tests-only-skip.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("existing tests passed", refused.stderr)

    def test_self_review_flags_tests_only_none_found(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["opportunity"]["family"] = "source-latency"
        record["opportunity"]["defect_inspection"] = {
            "checked": ["correctness-refusal", "recovery-unknown", "ci-tests"],
            "outcome": "none_found",
            "evidence": "source tests passed and recent CI had no failures",
        }
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text("")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("missing_recent_source_inspection", ids)
        self.assertTrue(review["optimize_duodiscover"], review)

    def test_pilot_opportunity_matches_current_discover_schema(self):
        baseline = "pilot-opportunity-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        path = ROOT / ".agents/skills/boxweave-duodiscover/references/pilots/unfiltered-issues/opportunity.json"
        payload = json.loads(path.read_text())
        payload["defect_inspection"]["recent_source_files"] = self.recent_source_files()
        payload["defect_inspection"]["evidence"] = (
            "read " + self.recent_source_files()[0]
            + " and compared readActivityIssues with activityIssueRank on this replay baseline; remaining issues-read cost is still the chosen lead"
        )
        adapted = Path(self.tmp.name) / "pilot-opportunity.json"
        adapted.write_text(json.dumps(payload))
        accepted = self.run_round("discover", "--baseline", baseline, "--opportunity", str(adapted))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

    def test_method_scorecard_marks_cheap_direct_round_not_applicable(self):
        record = {
            "status": "NO_CHANGE",
            "search_mode": "direct",
            "opportunity": self.opportunity_payload("scorecard fixture"),
            "contract": {
                "evaluator": "frozen-check",
                "decision": "correctness",
            },
        }
        scorecard = duodiscover_round.evaluate_method_scorecard(record, [])
        statuses = {row["name"]: row["status"] for row in scorecard["items"]}
        self.assertTrue(scorecard["method_ok"], scorecard)
        self.assertEqual(statuses["dual_loop"], "not_applicable")
        self.assertEqual(statuses["noise_frozen"], "not_applicable")
        self.assertIn("reference context, not BoxWeave acceptance thresholds",
                      scorecard["paper_reference"]["note"])

    def test_method_scorecard_flags_yardstick_recheck_and_missing_cost_ratio(self):
        record = {
            "status": "NO_CHANGE",
            "search_mode": "dual",
            "opportunity": self.opportunity_payload(
                "expensive scorecard fixture", family="source-latency", surface="state-reads"),
            "contract": {
                "evaluator": "frozen-check",
                "decision": "performance",
                "expensive_evaluation": True,
            },
            "noise_model": "a1",
            "sigma_hat": 0.02,
            "noise_df": 2,
            "last_true_eval_ns": 100,
            "yardstick": {
                "status": "recheck",
                "score_direction": "higher-is-better",
                "last_elapsed_ns": 10,
                "scores": {"baseline": 1.0},
            },
            "last_fidelity": {
                "verified": True,
                "distinguishable_states": 6,
                "kendall_tau": 0.8,
                "p_value": 0.01,
            },
        }
        scorecard = duodiscover_round.evaluate_method_scorecard(record, [])
        statuses = {row["name"]: row["status"] for row in scorecard["items"]}
        self.assertFalse(scorecard["method_ok"], scorecard)
        self.assertEqual(statuses["fidelity_recheck_after_true_evaluation"], "missing")
        self.assertEqual(statuses["cost_ratio"], "missing")
        self.assertEqual(statuses["dual_loop"], "met")

    def test_discover_refuses_latency_after_blocked_inspection(self):
        baseline = "blocked-latency-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("latency after blocked inspection",
                                           family="source-latency", surface="state-reads")
        payload["defect_inspection"]["outcome"] = "blocked"
        payload["defect_inspection"]["blocked_reason"] = "matching installed lab is missing"
        path = Path(self.tmp.name) / "blocked-latency.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("blocked defect inspection is not none_found", refused.stderr)

    def test_debug_note_refuses_empty_acknowledgement(self):
        baseline = "empty-note-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        refused = self.run_round(
            "debug-note", "--step", "source_ci_inspection",
            "--input", '{"sha":"abc"}', "--output", '{"ok":true}')
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("source_ci_inspection", refused.stderr)

    def test_issues_oracle_without_history_coverage_is_rejected(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "issues oracle without History coverage",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "issues_history_perf.py"
        check.write_text("print('{\"correct\": true, \"samples_ns\": [1000, 1100], \"exit\": 0}')\n")
        oracle = Path(self.tmp.name) / "issues_without_history.py"
        oracle.write_text(
            "# OpenDiagnosticSnapshot(ctx, path)\n"
            "# NETWORK_ORPHAN_BINDING\n"
            "print('{\"correct\": true, \"exit\": 0, \"query_only_ok\": true, "
            "\"unfiltered_ok\": true, \"history_ok\": true, \"network_ok\": true}')\n"
        )
        contract = {
            "family": "source-latency",
            "title": "Unfiltered issues without History coverage",
            "workload": "unfiltered issues reads",
            "primary_metric": "median_ns",
            "correctness": ["Unfiltered issues stay visible."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query_test.go"],
            "evaluator": "frozen-check",
            "decision": "performance",
            "repaired_behavior": "Unfiltered issues stay correct.",
            "check": {
                "kind": "python",
                "source": str(check),
                "workload_oracle": str(oracle),
            },
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "missing-history.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("History sample rows", refused.stderr)


    def test_discover_refuses_compared_readers_from_another_fact(self):
        baseline = "mixed-readers-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.opportunity_payload("endpoint cleanup identity")
        payload["defect_inspection"]["compared_readers"] = [
            "inspectEndpointAt", "createNameLineageOK"]
        path = Path(self.tmp.name) / "mixed-readers.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("chosen fact", refused.stderr)

    def test_self_review_reads_correctness_frozen_check(self):
        check = Path(self.tmp.name) / "correctness_oracle.py"
        check.write_text("print('replacement socket removed using original observation')\n")
        record = {
            "contract": {
                "decision": "correctness",
                "check": {"kind": "python", "frozen_path": str(check), "source": str(check)},
            }
        }
        text = duodiscover_round.frozen_oracle_text(record)
        self.assertIn("replacement socket removed using original observation", text)

    def test_self_review_flags_correctness_oracle_missing_sibling_readers(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["allowed_paths"] = ["internal/hostlayout/endpoint_linux.go"]
        record["contract"]["oracle_paths"] = ["internal/hostlayout/endpoint_linux_test.go"]
        check = Path(self.tmp.name) / "endpoint_check.py"
        check.write_text("print('removeStaleEndpointAt')\n")
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/hostlayout/endpoint_linux.go b/internal/hostlayout/endpoint_linux.go\n"
            "--- a/internal/hostlayout/endpoint_linux.go\n"
            "+++ b/internal/hostlayout/endpoint_linux.go\n"
            "@@ -1,1 +1,2 @@\n"
            " package hostlayout\n"
            "+type EndpointIdentity struct { Handle string }\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("correctness_oracle_missed_sibling_readers", ids)
        self.assertTrue(review["optimize_duodiscover"], review)
        evidence = next(row["evidence"] for row in review["findings"]
                        if row["id"] == "correctness_oracle_missed_sibling_readers")
        self.assertIn("internal/native/forward.go", evidence)

    def test_private_method_review_distinguishes_namesakes_from_callers(self):
        from unittest.mock import patch
        r = duodiscover_round
        root = Path(self.tmp.name)
        files = {
            "state/operation.go": "func (q OperationQuery) normalize() {}\n"
                                  "func List(query OperationQuery) { query.normalize() }",
            "state/real.go": "func Read(query ActivityQuery) { query.normalize() }",
            "state/comment.go": 'func Noise() { /* normalize */ println("normalize", `normalize`) } // normalize',
            "install/other.go": "func Load(m Migration) { m.normalize() }",
            "control/public.go": "func ReadPublic() { state.ReadActivity() }",
        }
        for name, body in files.items():
            path = root / "internal" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("package " + path.parent.name + "\n" + body)
        contract = {"allowed_paths": ["internal/state/activity.go"]}
        delta = "@@ -3 +3 @@ func (q ActivityQuery) normalize() error {\n+ return ErrInvalid\n"
        with patch.object(r, "ROOT", root):
            hits = r.correctness_sibling_readers(contract, delta)
            self.assertEqual(sorted(row["path"] for row in hits),
                             ["internal/state/operation.go", "internal/state/real.go"])
            gaps, notes = r.sibling_review_gaps("", hits)
            self.assertEqual(gaps, ["internal/state/real.go"])
            self.assertEqual(notes, ["internal/state/operation.go"])
            self.assertEqual(r.sibling_review_gaps("Read()", hits), ([], notes))
            public = "@@ -2 +2 @@ func ReadActivity() {\n+ return\n"
            self.assertEqual(r.correctness_sibling_reader_files(contract, public), ["internal/control/public.go"])

    def test_self_review_ignores_generic_patch_names_for_sibling_readers(self):
        names = duodiscover_round.patch_changed_symbols(
            "diff --git a/internal/state/create_name_lineage.go b/internal/state/create_name_lineage.go\n"
            "--- a/internal/state/create_name_lineage.go\n"
            "+++ b/internal/state/create_name_lineage.go\n"
            "@@ -33,4 +33,2 @@ func (b NativeNetworkBox) CreateLineageCurrent() bool {\n"
            "-	if b.NameLineageOK {\n"
            "+	return b.NameLineageOK\n"
            "@@ -81,6 +79,3 @@ func createNameLineageOK(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName string) (bool, string, error) {\n"
            "-	if currentName == createName {\n"
            "+			return i == 0 && currentName == createName, createName, nil\n"
            " // leftover create-time Name after SUCCEEDED rename\n"
            "-	     OR (o.id IS NOT NULL AND (o.state!='SUCCEEDED' OR NOT EXISTS (\n"
        )
        self.assertIn("CreateLineageCurrent", names)
        self.assertIn("createNameLineageOK", names)
        self.assertNotIn("Name", names)
        self.assertNotIn("NameLineageOK", names)
        self.assertNotIn("SUCCEEDED", names)
        self.assertNotIn("EXISTS", names)
        self.assertNotIn("Handle", duodiscover_round.patch_changed_symbols(
            "+type EndpointIdentity struct { Handle string }\n"))
        receipt_patch = (
            "@@ -858,6 +858,8 @@ func (s *Store) admitScoped(ctx context.Context, a Admission, injection *unknown\n"
            " 		if !errors.Is(e, sql.ErrNoRows) {\n"
            " 			return Receipt{}, e\n"
            " 		}\n"
            "+		box, boxErr := readEnvironmentBox(ctx, tx, a.Layer, a.BoxUUID)\n"
            "+		if leftover {\n"
            "+			return Receipt{}, ErrNotFound\n"
            "+		}\n"
        )
        receipt_names = duodiscover_round.patch_changed_symbols(receipt_patch)
        self.assertIn("admitScoped", receipt_names)
        self.assertNotIn("Receipt", receipt_names)
        self.assertIn("leftoverOwnedCreateName", duodiscover_round.patch_changed_symbols(
            "+func leftoverOwnedCreateName(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName string) (bool, error) {\n"))
        siblings = duodiscover_round.correctness_sibling_reader_files(
            {"allowed_paths": ["internal/state/create_name_lineage.go"],
             "oracle_paths": ["internal/state/create_name_lineage_test.go"]},
            "@@ -33,4 +33,2 @@ func (b NativeNetworkBox) CreateLineageCurrent() bool {\n"
            "+	return b.NameLineageOK\n"
            "@@ -81,6 +79,3 @@ func createNameLineageOK(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName string) (bool, string, error) {\n"
            "+			return i == 0 && currentName == createName, createName, nil\n",
        )
        self.assertNotIn("cmd/boxweave/main.go", siblings)
        self.assertLess(len(siblings), 40)
        covered = duodiscover_round.oracle_covers_sibling_readers(
            "createNameLineageOK createNameLineageFromProject issuesRenameChainReaches "
            "CreateLineageCurrent ReadNativeNetworkLedger()",
            [{"path": "internal/state/network_native_inventory.go",
              "functions": ["ReadNativeNetworkLedger"]}],
        )
        self.assertEqual(covered, [])

    def freeze_lineage_contract(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.record_opportunity(baseline, title)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": "create-name lineage readers",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": [
                "internal/state/create_name_lineage.go",
                "internal/state/activity_network_issues.go",
                "internal/state/lifecycle_recovery_pin.go",
            ],
            "oracle_paths": ["internal/state/create_name_lineage_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The check accepts the repaired lineage behavior.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        return self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", title)

    def test_freeze_refuses_lineage_oracle_missing_sibling_readers(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing_pin = self.freeze_lineage_contract(
            head, "# createNameLineageOK\n" + failing, "thin lineage missing recovery pin")
        self.assertNotEqual(missing_pin.returncode, 0)
        self.assertIn("readLifecycleRecoveryPin", missing_pin.stderr)
        missing_native = self.freeze_lineage_contract(
            head,
            "# readLifecycleRecoveryPin createNameLineageOK\n" + failing,
            "thin lineage missing native inventory")
        self.assertNotEqual(missing_native.returncode, 0)
        self.assertIn("CreateLineageCurrent", missing_native.stderr)
        missing_issues = self.freeze_lineage_contract(
            head,
            "# readLifecycleRecoveryPin CreateLineageCurrent\n" + failing,
            "thin lineage missing issues diagnosis")
        self.assertNotEqual(missing_issues.returncode, 0)
        self.assertIn("issues network diagnosis", missing_issues.stderr)
        missing_historical = self.freeze_lineage_contract(
            head,
            "# readLifecycleRecoveryPin CreateLineageCurrent n3NetworkIssuesForBox leftover create-time name\n" + failing,
            "thin pin missing historical resource")
        self.assertNotEqual(missing_historical.returncode, 0)
        self.assertIn("leftover owned create-time names", missing_historical.stderr)

    def test_self_review_flags_lineage_oracle_missing_recovery_pin(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["allowed_paths"] = [
            "internal/state/create_name_lineage.go",
            "internal/state/activity_network_issues.go",
        ]
        record["contract"]["oracle_paths"] = ["internal/state/create_name_lineage_test.go"]
        check = Path(self.tmp.name) / "lineage_check.py"
        check.write_text(
            "createNameLineageOK createNameLineageFromProject issuesRenameChainReaches "
            "CreateLineageCurrent\n"
        )
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/state/create_name_lineage.go b/internal/state/create_name_lineage.go\n"
            "--- a/internal/state/create_name_lineage.go\n"
            "+++ b/internal/state/create_name_lineage.go\n"
            "@@ -81,6 +79,3 @@ func createNameLineageOK(ctx context.Context, q credentialRowQuery, project, uuid, incarnation, currentName string) (bool, string, error) {\n"
            "+			return i == 0 && currentName == createName, createName, nil\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("correctness_oracle_missed_sibling_readers", ids)
        evidence = next(row["evidence"] for row in review["findings"]
                        if row["id"] == "correctness_oracle_missed_sibling_readers")
        self.assertIn("internal/state/lifecycle_recovery_pin.go", evidence)

    def test_self_review_flags_recovery_pin_oracle_missing_historical_resource(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["allowed_paths"] = [
            "internal/state/lifecycle_recovery_pin.go",
        ]
        record["contract"]["oracle_paths"] = ["internal/state/create_name_lineage_test.go"]
        check = Path(self.tmp.name) / "pin_check.py"
        check.write_text("readLifecycleRecoveryPin leftover create-time name\n")
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/state/lifecycle_recovery_pin.go b/internal/state/lifecycle_recovery_pin.go\n"
            "--- a/internal/state/lifecycle_recovery_pin.go\n"
            "+++ b/internal/state/lifecycle_recovery_pin.go\n"
            "@@ -38,7 +38,8 @@ func readLifecycleRecoveryPin(ctx context.Context, q credentialRowQuery, t RecoveryTarget) (VerifiedCreateBinding, string, error) {\n"
            "+\t\tcurrent := strings.TrimPrefix(t.Resource, \"box:\")\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("recovery_pin_oracle_missed_historical_resource", ids)

    def test_debug_report_recovers_dry_run_after_a_later_success(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", head)
        self.run_round("inventory")
        self.record_debug_notes()
        self.record_opportunity(head, "recovered dry-run")
        check = Path(self.tmp.name) / "recovered_dry_run.py"
        check.write_text(
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "recovered dry-run",
            "workload": "recovered dry-run",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": ["internal/state/activity_query.go"],
            "oracle_paths": ["internal/state/activity_query.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The frozen check accepts the repaired behavior after the intended fix.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "recovered_dry_run.json"
        path.write_text(json.dumps(contract))
        refused = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("allowed paths cannot include the evaluator or oracle", refused.stderr)
        contract["oracle_paths"] = ["internal/state/activity_query_test.go"]
        path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "recovered dry-run")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        self.run_round("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                       "--reason", "recovered dry-run", "--retry", "keep oracle paths separate")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("recovered_dry_run", [row["id"] for row in review["findings"]])

    def test_round_limits_survive_refreeze(self):
        import time
        record = dict(started_at=int(time.time()), true_evals_used=1,
                      check_restarts=[dict(true_evals_used=2)],
                      closure_history=[dict(true_evals_used=1)],
                      round_budget=dict(true_evals=5, reserve_final_retests=1, wall_clock_seconds=10))
        task = dict(budget=dict(true_evals=50, reserve_final_retests=1, wall_clock_seconds=100))
        self.assertFalse(duodiscover_round.budget_remaining(record, task)[0])
        record["phase"] = "FINAL_RETEST"
        self.assertTrue(duodiscover_round.budget_remaining(record, task, True)[0])
        record["started_at"] -= 11
        with self.assertRaises(SystemExit):
            duodiscover_round.stage_timeout(record, task)

    def test_package_receipts_are_bound(self):
        contract = dict(decision="correctness", allowed_paths=[ALLOWED])
        good = dict(correct=True, surrounding_ok=True, surrounding_exit=0,
                    surrounding_packages=["./internal/state"])
        check = duodiscover_round.surrounding_evidence_complete
        digest = duodiscover_round.report_digest
        self.assertTrue(check(contract, good)[0])
        for change in (dict(surrounding_exit=False), dict(surrounding_exit=None),
                       dict(surrounding_exit=1), dict(surrounding_skipped=True),
                       dict(surrounding_packages=["./other"])):
            bad = dict(good, **change)
            self.assertFalse(check(contract, bad)[0])
            self.assertNotEqual(digest(good), digest(bad))

    def test_reader_mentions_are_not_calls(self):
        readers = [dict(path=ALLOWED, functions=["Reader"])]
        for source in (ALLOWED, "Reader", "# Reader()", "// Reader()", "/* Reader() */",
                       "func Reader() {}", 'print("Reader()")',
                       "if False:\n    Reader()\n",
                       "if false {\n    Reader()\n}\n",
                       "def Reader():\n    return True\nReader()\n",
                       "func Reader() { return }\nReader()\n"):
            self.assertEqual(duodiscover_round.oracle_covers_sibling_readers(source, readers), [ALLOWED])
        self.assertEqual(
            duodiscover_round.oracle_covers_sibling_readers("s.Reader()\n", readers),
            [],
        )
        self.assertEqual(
            duodiscover_round.oracle_covers_sibling_readers(
                "def helper():\n    s.Reader()\nhelper()\n", readers),
            [],
        )

    def test_uncalled_nested_function_is_not_coverage(self):
        readers = [dict(path=ALLOWED, functions=["Reader"])]
        self.assertEqual(
            duodiscover_round.oracle_covers_sibling_readers(
                "def unused():\n    s.Reader()\n", readers),
            [ALLOWED],
        )

    def test_call_after_sys_exit_is_not_coverage(self):
        readers = [dict(path=ALLOWED, functions=["Reader"])]
        self.assertEqual(
            duodiscover_round.oracle_covers_sibling_readers(
                "import sys\nsys.exit(1)\ns.Reader()\n", readers),
            [ALLOWED],
        )

    def test_blind_dispatch_binds_private_inputs_and_rehearsal(self):
        import paired
        root = Path(self.tmp.name)
        plan_file, manifest, packets = root / "plan", root / "manifest", root / "packets"
        manifest.write_bytes(b"locked acceptance")
        plan = dict(model="m", tools="t", environment="e", budget=10, wall_limit=10,
                    nonce="ab"*32, acceptance_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
                    tasks=[dict(id=str(i), kind="bug" if i != 1 else "optimization", family=str(i),
                                sha="a"*40, clean=i == 2, held_out=False, expensive=False,
                                goal="scope " + str(i)) for i in range(3)])

        def run(*args, code=0):
            plan_file.write_text(json.dumps(plan))
            proc = subprocess.run([sys.executable, str(ROUND.with_name("paired.py")), str(plan_file),
                                   "--rehearsal", "--acceptance", str(manifest), *map(str, args)],
                                  text=True, capture_output=True)
            self.assertEqual(proc.returncode, code, proc.stderr)
            return json.loads(proc.stdout) if proc.stdout else None

        plan["tasks"][1]["goal"] = "scope 0 "
        run("--preflight", code=2)
        plan["tasks"][1]["goal"] = "scope 1"
        preflight = run("--preflight")
        digest = preflight["plan_sha256"]
        self.assertTrue(preflight["sealed_inputs_checked"])
        self.assertNotEqual(set(paired.assignments(plan, digest)),
                            set(paired.assignments(dict(plan, nonce="cd"*32), digest)))
        args = ("--plan-sha256", digest)
        manifest.write_bytes(b"changed")
        run(*args, "--dispatch", packets, code=2)
        self.assertFalse(packets.exists())
        manifest.write_bytes(b"locked acceptance")
        run(*args, "--dispatch", packets)
        key = json.loads((packets / "coordinator.json").read_text())
        self.assertEqual(len(key), 6)
        rows = {}
        for label, job in key.items():
            packet = json.loads((packets / (label + ".json")).read_text())
            self.assertFalse({"nonce", "acceptance_sha256", "arm", "id"} & packet.keys())
            self.assertEqual(packet.pop("context"), "scope " + job["task"])
            packet.pop("request")
            rows[label] = dict(packet, replay=label, claimed=False, accepted=False, severe=False,
                               changed=False, cost=5, wall_seconds=1, review_seconds=1, tool_calls=0)
        blind = root / "blind"
        blind.write_text(json.dumps(rows))
        result = run(blind, *args, "--anonymous")
        self.assertEqual(result["stage"], "REHEARSAL_ONLY")
        self.assertIsNone(result["pilot_pass"])
        self.assertIsNone(result["gates"])
        manifest.write_bytes(b"changed")
        run(blind, *args, "--anonymous", code=2)
        manifest.write_bytes(b"locked acceptance")
        rows.pop(next(iter(rows)))
        blind.write_text(json.dumps(rows))
        run(blind, *args, "--anonymous", code=2)

    def test_pilot_thresholds_and_invalid_pairs(self):
        import paired
        plan = dict(model="m", tools="t", environment="pinned", budget=100, wall_limit=90, tasks=[])
        results = {}
        for i in range(12):
            key = str(i)
            plan["tasks"].append(dict(id=key, kind="bug" if i < 6 else "optimization",
                                      family=str(i % 3), sha="a"*40, clean=i >= 10,
                                      held_out=i == 0, expensive=i == 1))
            results[key] = {}
            for arm in ("duo", "ordinary"):
                win = i < (3 if arm == "duo" else 1)
                results[key][arm] = dict(sha="a"*40, model="m", tools="t", budget=100,
                                         environment="pinned", wall_limit=90, wall_seconds=61, tool_calls=8,
                                         replay=key+arm, claimed=win, accepted=win, severe=False,
                                         changed=win, root=key, cost=100, review_seconds=1)
        def passed():
            return paired.score(plan, results)["pilot_pass"]
        self.assertTrue(passed())
        diagnostic = paired.score(plan, results)
        self.assertEqual(diagnostic["comparisons"]["1"]["result"], "duo")
        self.assertEqual(diagnostic["comparisons"]["0"]["result"], "both")
        self.assertTrue(diagnostic["gates"]["yield_route"])
        results["1"]["duo"]["review_seconds"] += 1
        self.assertFalse(passed())
        self.assertFalse(paired.score(plan, results)["gates"]["review"])
        results["1"]["duo"]["review_seconds"] -= 1
        private = self.write_patch(json.dumps(plan), "named-plan")
        rows = self.write_patch(json.dumps(results), "named-rows")
        named = json.loads(subprocess.check_output(
            [sys.executable, str(ROUND.with_name("paired.py")), str(private), str(rows),
             "--plan-sha256", hashlib.sha256(private.read_bytes()).hexdigest()], text=True))
        self.assertTrue(named["threshold_met"])
        self.assertIsNone(named["pilot_pass"])
        manifest = self.write_patch("synthetic control", "acceptance")
        plan.update(nonce="ab"*32, acceptance_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
        for task in plan["tasks"]:
            task["goal"] = "synthetic scope " + task["id"]
        private.write_text(json.dumps(plan))
        digest = hashlib.sha256(private.read_bytes()).hexdigest()
        jobs = paired.assignments(plan, digest)
        rows.write_text(json.dumps({label: results[task["id"]][arm]
                                    for label, (task, arm) in jobs.items()}))
        command = [sys.executable, str(ROUND.with_name("paired.py")), str(private), str(rows),
                   "--anonymous", "--plan-sha256", digest]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)
        blind = json.loads(subprocess.check_output(command + ["--acceptance", str(manifest)], text=True))
        self.assertEqual(blind["stage"], "BLIND_PILOT")
        self.assertTrue(blind["pilot_pass"])
        self.assertEqual(blind["discordant"], {"ordinary": [], "duo": ["1", "2"]})
        self.assertEqual(blind["comparisons"], diagnostic["comparisons"])
        results["2"]["duo"]["root"] = "0"
        self.assertFalse(passed())
        results["1"]["duo"]["root"] = "0"
        for pair in results.values():
            pair["duo"]["cost"] = 80
        self.assertTrue(passed())
        self.assertTrue(paired.score(plan, results)["gates"]["efficiency_route"])
        results["0"]["duo"]["cost"] += 1
        self.assertFalse(passed())
        results["0"]["duo"]["cost"] -= 1
        results["10"]["duo"]["changed"] = True
        self.assertFalse(passed())
        results["10"]["duo"].update(changed=False, claimed=True)
        self.assertFalse(passed())
        results["10"]["duo"]["model"] = "other"
        with self.assertRaises(ValueError):
            passed()
        del results["10"]
        with self.assertRaises(ValueError):
            passed()

    def test_empty_package_suite_cannot_pass(self):
        from unittest.mock import patch
        import subprocess
        contract = dict(allowed_paths=[ALLOWED])
        package = json.dumps(dict(Package="pkg", Action="pass"))
        skipped = json.dumps(dict(Package="pkg", Test="TestA", Action="skip"))
        for summary in (package, skipped + "\n" + package, ""):
            with patch.object(duodiscover_round, "run_bounded", return_value=subprocess.CompletedProcess(
                    [], 0, stdout=summary, stderr="")) as run:
                receipt = duodiscover_round.run_surrounding_package_tests(".", contract, 1)
                self.assertFalse(receipt["correct"])
                self.assertEqual(receipt["failure_kind"], "harness")
                self.assertEqual(run.call_args.kwargs["env"]["GOFLAGS"], "")

        passed = skipped.replace("skip", "pass") + "\n" + package
        with patch.object(duodiscover_round, "run_bounded", return_value=subprocess.CompletedProcess(
                [], 0, stdout=passed, stderr="")):
            self.assertTrue(duodiscover_round.run_surrounding_package_tests(".", contract, 1)["correct"])

    def test_oracle_covers_exported_recovery_target_wrapper(self):
        covered = duodiscover_round.oracle_covers_sibling_readers(
            "got, err := s.ReadRecoveryTarget(ctx, a.Layer, stopID)\n"
            "RecoveryBoxResourceMatches(got)\n",
            [{"path": "internal/state/diagnostic_recovery.go",
              "functions": ["readDiagnosticOriginalTxAuthority"],
              "symbols": ["readRecoveryTarget"]}],
        )
        self.assertEqual(covered, [])

    def freeze_recovery_ownership_contract(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.record_opportunity(baseline, title)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": "recovery ownership leftover names",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": ["internal/state/operation_recover.go"],
            "oracle_paths": ["internal/state/create_name_lineage_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The check accepts the repaired recovery ownership behavior.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        return self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", title)

    def test_freeze_refuses_recovery_ownership_oracle_missing_legacy_never_renamed(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing_legacy = self.freeze_recovery_ownership_contract(
            head,
            "# RecoveryBoxResourceMatches leftover owned never-renamed historical "
            "readLifecycleRecoveryPin ReadRecoveryTarget RecoveryWitnessDigest\n" + failing,
            "thin ownership missing legacy never-renamed")
        self.assertNotEqual(missing_legacy.returncode, 0)
        self.assertIn("without a create original", missing_legacy.stderr)

    def test_freeze_refuses_recovery_ownership_oracle_missing_witness_digest(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing_digest = self.freeze_recovery_ownership_contract(
            head,
            "# RecoveryBoxResourceMatches leftover owned never-renamed historical "
            "without a create original readLifecycleRecoveryPin ReadRecoveryTarget\n" + failing,
            "thin ownership missing witness digest")
        self.assertNotEqual(missing_digest.returncode, 0)
        self.assertIn("RecoveryWitnessDigest", missing_digest.stderr)

    def test_self_review_flags_recovery_ownership_oracle_missing_legacy_never_renamed(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["allowed_paths"] = ["internal/state/operation_recover.go"]
        record["contract"]["oracle_paths"] = ["internal/state/create_name_lineage_test.go"]
        check = Path(self.tmp.name) / "ownership_check.py"
        check.write_text(
            "RecoveryBoxResourceMatches leftover owned never-renamed historical "
            "readLifecycleRecoveryPin ReadRecoveryTarget RecoveryWitnessDigest\n"
        )
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/state/operation_recover.go b/internal/state/operation_recover.go\n"
            "--- a/internal/state/operation_recover.go\n"
            "+++ b/internal/state/operation_recover.go\n"
            "@@ -616,7 +616,7 @@ func RecoveryBoxResourceMatches(t RecoveryTarget) bool {\n"
            "-\t\t\treturn true\n"
            "+\t\t\treturn !t.CurrentNameLineageChecked || t.CurrentNameLineageOK\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("recovery_ownership_oracle_missed_legacy_never_renamed", ids)

    def test_self_review_flags_recovery_ownership_oracle_missing_witness_digest(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["allowed_paths"] = ["internal/state/operation_recover.go"]
        record["contract"]["oracle_paths"] = ["internal/state/create_name_lineage_test.go"]
        check = Path(self.tmp.name) / "ownership_digest_check.py"
        check.write_text(
            "RecoveryBoxResourceMatches leftover owned never-renamed historical "
            "without a create original readLifecycleRecoveryPin ReadRecoveryTarget\n"
        )
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/state/operation_recover.go b/internal/state/operation_recover.go\n"
            "--- a/internal/state/operation_recover.go\n"
            "+++ b/internal/state/operation_recover.go\n"
            "@@ -15,6 +15,7 @@ type RecoveryTarget struct {\n"
            " \tNameLineageOK                                                          bool\n"
            "+\tLeftoverCreateName                                                     bool `json:\"-\"`\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("recovery_ownership_oracle_missed_legacy_never_renamed", ids)

    def freeze_create_pin_repair_contract(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        self.record_opportunity(baseline, title)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": "create pin repair leftover names",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": ["internal/state/network_pin_repair.go"],
            "oracle_paths": ["internal/state/network_pin_repair_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "The check accepts the repaired create-pin repair behavior.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", baseline, "--contract", str(path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        return self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(path),
            "--reason", title)

    def test_freeze_refuses_create_pin_repair_oracle_missing_postcheck(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing_postcheck = self.freeze_create_pin_repair_contract(
            head,
            "# CreatePinRepairStatus CheckCreatePinRepair leftover owned never-renamed "
            "readLifecycleRecoveryPin\n" + failing,
            "thin pin repair missing postcheck")
        self.assertNotEqual(missing_postcheck.returncode, 0)
        self.assertIn("reviewed recovery postcheck", missing_postcheck.stderr)

    def test_python_build_failure_is_harness_and_does_not_spend_screening_budget(self):
        payload = duodiscover_round.classify_python_check_failure({
            "correct": False,
            "failure_kind": "oracle",
            "stderr_tail": "FAIL\tgithub.com/vanishs/boxweave/internal/state [build failed]\n",
        })
        self.assertEqual(payload["failure_kind"], "harness")
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        check_body = (
            "import json, os, pathlib, subprocess, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "env = dict(os.environ, CGO_ENABLED='1')\n"
            "proc = subprocess.run(['go','test','-count=1','./internal/state',"
            "'-run','TestN3RepairMissingLedgerAtomicAndReplay','-timeout','60s'],"
            " cwd=root, env=env, text=True, capture_output=True)\n"
            "text = proc.stdout + proc.stderr\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1,"
            " 'stdout_tail': text[-1500:], 'stderr_tail': proc.stderr[-1500:]}))\n"
            "sys.exit(1)\n"
        )
        frozen = self.freeze_create_pin_repair_contract(
            head,
            "# CreatePinRepairStatus CheckCreatePinRepair leftover owned never-renamed "
            "readLifecycleRecoveryPin ReadReviewedRecoveryPostcheck\n" + check_body,
            "python build failure stays harness")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        original = (ROOT / "internal/state/network_pin_repair.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/network_pin_repair.go",
            original + "\nthis is not valid go\n",
            "broken_pin_repair.go",
        )
        before = json.loads(self.run_round("status", "--baseline", head).stdout)
        used_before = int(before.get("true_evals_used") or 0)
        result = self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff))
        payload = json.loads(result.stdout)
        self.assertFalse(payload["correct"])
        self.assertEqual(payload["failure_kind"], "harness")
        after = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(int(after.get("true_evals_used") or 0), used_before)

    def test_patch_changed_symbols_keeps_recovery_target_type_hunk(self):
        patch = (
            "@@ -15,6 +15,7 @@ type RecoveryTarget struct {\n"
            " \tNameLineageOK                                                          bool\n"
            "+\tLeftoverCreateName                                                     bool `json:\"-\"`\n"
        )
        self.assertIn("RecoveryTarget", duodiscover_round.patch_changed_symbols(patch))

    def leftover_rename_readers(self):
        return [
            "createNameLineageOK leftover current-name path",
            "readLifecycleRecoveryPin leftover pin path",
            "RecoveryBoxResourceMatches leftover recovery ownership path",
            "CreatePinRepairStatus leftover create-pin repair path",
            "ReadReviewedRecoveryPostcheck leftover reviewed postcheck path",
            "issuesRenameChainReaches leftover issues path",
            "CreateLineageCurrent leftover native path",
            "historical completed rename path",
            "never-renamed recovery path",
            "AdmitScoped leftover admission path",
            "AdmitFileTransfer leftover admission path",
            "AdmitScopedPeerSet leftover admission path",
            "box_create leftover rename-target name occupancy",
            "box_rename leftover rename-target occupancy",
        ]

    def leftover_rename_opportunity(self, chosen, readers=None):
        readers = list(readers or self.leftover_rename_readers())
        payload = self.opportunity_payload(
            chosen, family="correctness-reliability", surface="recovery-unknown")
        payload["defect_inspection"]["outcome"] = "defect_found"
        payload["defect_inspection"]["compared_readers"] = readers
        payload["defect_inspection"]["evidence"] = (
            "read leftover rename siblings: " + ", ".join(readers))
        payload["leads"][0]["why"] = (
            "chosen leftover rename lead compared " + ", ".join(readers))
        payload["leads"][2]["why"] = (
            "compared " + ", ".join(readers) + " after reading leftover rename siblings")
        return payload

    def test_discover_refuses_thin_leftover_rename_compared_readers(self):
        baseline = "leftover-discover-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.leftover_rename_opportunity(
            "RecoveryBoxResourceMatches accepts leftover owned create-time name after a later rename",
            ["RecoveryBoxResourceMatches leftover recovery ownership path",
             "createNameLineageOK leftover current-name path",
             "readLifecycleRecoveryPin leftover pin path"])
        path = Path(self.tmp.name) / "thin-leftover-opportunity.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("leftover rename compared_readers", refused.stderr)
        self.assertIn("CreatePinRepairStatus", refused.stderr)
        self.assertIn("AdmitFileTransfer", refused.stderr)

    def test_leftover_rename_closeout_requires_sibling_readers(self):
        record = {
            "confirmed_final": True,
            "last_verdict": {"status": "SUCCESS", "success": True},
            "opportunity": {
                "chosen": "RecoveryBoxResourceMatches accepts leftover owned create-time name after a later rename",
                "family": "correctness-reliability",
                "defect_inspection": {
                    "compared_readers": [
                        "RecoveryBoxResourceMatches leftover recovery ownership path",
                        "createNameLineageOK leftover current-name path",
                        "readLifecycleRecoveryPin leftover pin path",
                    ],
                },
            },
        }
        payload = {
            "fact": record["opportunity"]["chosen"],
            "tree": "confirmed-candidate",
            "readers": [
                {
                    "reader": reader,
                    "agrees": True,
                    "evidence": reader + " remeasured on the confirmed candidate",
                }
                for reader in record["opportunity"]["defect_inspection"]["compared_readers"]
            ],
            "remaining": [],
            "status": "closed",
            "stop_reason": "compared readers of leftover ownership now agree",
        }
        with self.assertRaises(SystemExit) as raised:
            duodiscover_round.require_topic_closeout(record, payload)
        self.assertIn("leftover rename closeout must remeasure sibling readers", str(raised.exception))
        self.assertIn("CreatePinRepairStatus", str(raised.exception))
        self.assertIn("AdmitFileTransfer", str(raised.exception))
        self.assertIn("box_rename leftover rename-target occupancy", str(raised.exception))
        payload["readers"].extend({
            "reader": reader,
            "agrees": True,
            "evidence": reader + " remeasured on the confirmed candidate",
        } for reader in self.leftover_rename_readers())
        closed = duodiscover_round.require_topic_closeout(record, payload)
        self.assertEqual(closed["status"], "closed")

    def test_unclosed_remaining_defect_cannot_be_covered_or_none_found(self):
        first = "remain-first-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", first)
        chosen = "CreatePinRepairStatus accepts leftover owned create-time name after a later rename"
        payload = self.leftover_rename_opportunity(chosen)
        path = Path(self.tmp.name) / "remain-opportunity.json"
        path.write_text(json.dumps(payload))
        recorded = self.run_round("discover", "--baseline", first, "--opportunity", str(path))
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        finished = self.run_round(
            "finish", "--baseline", first, "--outcome", "NO_CHANGE",
            "--reason", "reproduced leftover create-pin repair was not confirmed",
            "--retry", "remeasure leftover create-pin repair")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        handoff = json.loads((self.state / "last-handoff.json").read_text())
        self.assertEqual(handoff.get("remaining_defect"), chosen)
        second = "remain-second-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", second)
        covered = self.opportunity_payload("new surface lead")
        covered_path = Path(self.tmp.name) / "covered-remaining.json"
        covered_path.write_text(json.dumps(covered))
        refused = self.run_round("discover", "--baseline", second, "--opportunity", str(covered_path))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("unclosed remaining defect", refused.stderr)
        none_found = self.opportunity_payload("another surface lead")
        none_found["remeasured_remaining_cost"] = False
        none_path = Path(self.tmp.name) / "none-found-remaining.json"
        none_path.write_text(json.dumps(none_found))
        refused_none = self.run_round(
            "discover", "--baseline", second, "--opportunity", str(none_path))
        self.assertNotEqual(refused_none.returncode, 0)
        remasured = self.leftover_rename_opportunity(chosen)
        remasured["remeasured_remaining_cost"] = True
        remasured["reason"] = "remaining leftover create-pin repair was remeasured"
        remasured_path = Path(self.tmp.name) / "remeasured-remaining.json"
        remasured_path.write_text(json.dumps(remasured))
        accepted = self.run_round(
            "discover", "--baseline", second, "--opportunity", str(remasured_path))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)

    def test_correctness_surrounding_package_tests_are_required(self):
        ok, reason = duodiscover_round.surrounding_evidence_complete(
            {"decision": "correctness"},
            {"correct": True},
        )
        self.assertFalse(ok)
        self.assertIn("surrounding package tests", reason)
        ok, reason = duodiscover_round.surrounding_evidence_complete(
            {"decision": "correctness"},
            {"correct": True, "surrounding_ok": True},
        )
        self.assertFalse(ok, reason)
        ok, reason = duodiscover_round.surrounding_evidence_complete(
            {"decision": "correctness", "allowed_paths": ["internal/state/store.go"]},
            {"correct": True, "surrounding_ok": True, "surrounding_packages": ["./internal/state"],
             "surrounding_exit": 0},
        )
        self.assertTrue(ok, reason)
        self.assertEqual(
            duodiscover_round.allowed_go_packages({
                "allowed_paths": [
                    "internal/state/store.go",
                    "internal/state/environment_images.go",
                ],
            }),
            ["./internal/state"],
        )

    def test_correctness_evaluate_runs_surrounding_package_tests(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        marker = "DUODISCOVER_SURROUNDING_PACKAGE_MARKER"
        check = Path(self.tmp.name) / "surrounding_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Surrounding package tests stay required",
            "workload": "frozen reproducer plus existing package tests",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": ["The candidate must keep existing package tests."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "surrounding.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "surrounding package tests")
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "surrounding package tests")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + f"\n// {marker}\n",
            "surrounding.go",
        )
        env = dict(self.env)
        env.pop("FIXTURE_MOCK_PACKAGES", None)
        env["DUODISCOVER_SKIP_SURROUNDING_TESTS"] = "1"
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), env=env).stdout)
        self.assertTrue(candidate["correct"], candidate)
        self.assertTrue(candidate.get("surrounding_ok"), candidate)
        self.assertEqual(candidate["surrounding_exit"], 0)
        self.assertEqual(candidate.get("surrounding_packages"), ["./internal/state"])
        self.assertIsNot(candidate.get("surrounding_skipped"), True)

    def test_related_skills_accepts_skills_named_in_input(self):
        baseline = "related-skills-input-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        noted = self.run_round(
            "debug-note", "--step", "related_skills",
            "--input", '{"skills":["boxweave-verification","boxweave-diagnostics"]}',
            "--output", '{"used":["boxweave-verification"],"evidence":"verification inspected"}')
        self.assertEqual(noted.returncode, 0, noted.stdout + noted.stderr)

    def test_debug_report_recovers_debug_note_after_a_later_same_step_success(self):
        baseline = "debug-note-recover-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        refused = self.run_round(
            "debug-note", "--step", "related_skills",
            "--input", '{"ok":true}', "--output", '{"used":["boxweave-verification"]}')
        self.assertNotEqual(refused.returncode, 0)
        self.record_debug_notes()
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "recovered debug-note", "--retry", "name related skills")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        note = next(row for row in review["findings"] if row["id"] == "recovered_debug_note")
        self.assertFalse(note["apply"])
        self.assertIn("recovered_debug_note", review["maintenance_guides"]["D7"]["notes"])

    def test_recent_source_note_identifies_missing_reader(self):
        note = dict(recent_source_files=[ALLOWED], compared_readers=["writer", "consumer"],
                    fact="writer records the current state")
        with self.assertRaisesRegex(SystemExit, "Missing: consumer"):
            duodiscover_round.require_debug_note("recent_source_inspection", note)
        note["evidence"] = "consumer reads the same state"
        duodiscover_round.require_debug_note("recent_source_inspection", note)

    # Inspection-only rounds keep evidence even when there is no gain.
    def test_inspection_memory_includes_design_contracts_without_promoting_docs_to_source(self):
        runner = duodiscover_round
        head = runner.git("rev-parse", "HEAD")
        self.run_round("start", "--baseline", head, "--query", "DuoDiscover DuoDiscover")
        self.run_round("inventory")
        self.record_debug_notes()
        self.record_opportunity(head, "compare product and contract")
        args = ("finish", "--baseline", head, "--outcome", "NO_CHANGE",
                "--reason", "readers agree", "--retry", "changed contract")
        for bad in ("docs/design/../design/MCP_SCHEMA.json", "docs/design/missing.md", "AGENTS.md"):
            self.assertNotEqual(self.run_round(*args, "--checked", bad).returncode, 0)
        done = self.run_round(*args, "--checked", runner.MCP_PROSE, "--checked", runner.MCP_SCHEMA,
                              "--checked", ALLOWED)
        self.assertEqual(done.returncode, 0, done.stderr)
        handoff = json.loads(done.stdout)["handoff"]
        focus = json.loads(self.run_round("inventory", "--focus").stdout)
        for name in (runner.MCP_PROSE, runner.MCP_SCHEMA, ALLOWED):
            self.assertEqual(handoff["checked_blobs"][name], runner.git("rev-parse", head + ":" + name))
            self.assertEqual(focus["previous_files"][name], "unchanged")
        self.assertFalse(runner.is_recent_product_file(runner.MCP_PROSE))
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertEqual(report["recovered_checked_refusals"], 3)
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("recovered_checked_path", review["maintenance_guides"]["D7"]["notes"])
        self.assertGreaterEqual(review["trace_diagnostics"]["failure_count"], 3)
        self.assertNotIn("runner_commands_succeeded", [gap["name"] for gap in report["gaps"]])
        self.assertTrue(report["process_ok"], report["gaps"])
        self.assertTrue(report["method_ok"], report["method_scorecard"]["missing"])
        self.assertFalse(handoff["report"]["confirmed_gain"])

    def test_checked_retry_only_recovers_matching_no_change(self):
        from unittest.mock import patch
        runner = duodiscover_round
        bad = dict(kind="runner", step="finish", exit=1, input={"outcome": "NO_CHANGE", "checked": ["docs/a"]},
                   error="--checked needs a tracked baseline product file: docs/a")
        ok = dict(kind="runner", step="finish", exit=0, input={"outcome": "NO_CHANGE"})
        for events, expected in (([bad, ok], True), ([ok, bad], False), ([bad], False),
                                 ([dict(bad, error="missing retry"), ok], False),
                                 ([dict(bad, input={"outcome": "COMPLETED"}), ok], False),
                                 ([bad, dict(ok, input={"outcome": "COMPLETED"})], False)):
            with patch.object(runner, "load_debug_events", return_value=events):
                report = runner.evaluate_debug_round({"status": "NO_CHANGE"})
            self.assertEqual("runner_commands_succeeded" not in [g["name"] for g in report["gaps"]], expected)

    def test_unavailable_inspection_freeze_requires_reason_and_no_candidate(self):
        runner = duodiscover_round
        record = dict(status="UNAVAILABLE", terminal_reason="toolchain absent")
        self.assertEqual(runner.freeze_evidence(record, [])[0], "not_applicable")
        for changes in (dict(terminal_reason=""), dict(true_evals_used=1), dict(nominated_diff="abc")):
            self.assertEqual(runner.freeze_evidence(dict(record, **changes), [])[0], "missing")
        edit = dict(kind="runner", step="inspect-patch", input={"patch": "a.diff"}, exit=1)
        self.assertEqual(runner.freeze_evidence(record, [edit])[0], "missing")

    def test_inventory_missing_command_retains_failed_receipt(self):
        from unittest.mock import patch
        runner = duodiscover_round
        for error, code in ((FileNotFoundError(), 127), (PermissionError(), 126)):
            with patch.dict(os.environ, DUODISCOVER_INVENTORY_SKIP_TESTS="0"), patch.object(
                    runner, "inventory_python_commands", return_value=[]), patch.object(
                    runner.subprocess, "Popen", side_effect=error):
                report = runner.run_inventory_source_tests()
            self.assertEqual(report["state"], "FAILED")
            self.assertEqual(report["runs"][0]["exit"], code)
            self.assertEqual(report["runs"][0]["blocked"], "command_unavailable")

    def test_freeze_trace_needs_success_before_candidate_and_after_reset(self):
        from unittest.mock import patch
        runner = duodiscover_round
        freeze = dict(kind="runner", step="freeze", exit=0)
        edit = dict(kind="runner", step="evaluate", exit=0, input={"side": "candidate"})
        for events in ([dict(freeze, exit=1), edit], [edit, freeze],
                       [freeze, dict(freeze, step="restart-check"), edit]):
            with patch.object(runner, "load_debug_events", return_value=events):
                report = runner.evaluate_debug_round({"status": "NO_CHANGE"})
            self.assertIn("freeze_recorded", [g["name"] for g in report["gaps"]])
            self.assertIn("freeze_before_edit", [g["name"] for g in report["method_scorecard"]["missing"]])

    def test_no_change_without_candidate_does_not_require_freeze(self):
        baseline = "no-change-freeze-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        self.record_debug_notes()
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "nothing warranted freezing",
                       "--retry", "reproduce caller harm")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertEqual(report["product_outcome"], "NO_CHANGE")
        self.assertNotIn("freeze_recorded", [row["name"] for row in report["gaps"]])
        freeze = next(row for row in report["method_scorecard"]["items"]
                      if row["name"] == "freeze_before_edit")
        self.assertEqual(freeze["status"], "not_applicable")
        review = json.loads(self.run_round("self-review").stdout)
        self.assertNotIn("freeze_recorded", [row["id"] for row in review["findings"]])
        self.assertNotIn("method_freeze_before_edit", [row["id"] for row in review["findings"]])

    def test_candidate_patch_without_freeze_still_requires_freeze(self):
        from unittest.mock import patch
        events = [
            {"kind": "runner", "step": "start", "exit": 0},
            {"kind": "runner", "step": "inspect-patch", "exit": 0,
             "input": {"patch": "candidate.diff"}},
            {"kind": "runner", "step": "finish", "exit": 0},
        ]
        with patch.object(duodiscover_round, "load_debug_events", return_value=events):
            report = duodiscover_round.evaluate_debug_round({"status": "NO_CHANGE", "debug": True})
        self.assertIn("freeze_recorded", [gap["name"] for gap in report["gaps"]])
        freeze = next(row for row in report["method_scorecard"]["items"]
                      if row["name"] == "freeze_before_edit")
        self.assertEqual(freeze["status"], "missing")

    def test_debug_report_recovers_discover_after_a_later_success(self):
        baseline = "discover-recover-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        self.record_debug_notes()
        path = Path(self.tmp.name) / "thin-discover.json"
        path.write_text(json.dumps({"chosen": "recover discover"}))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertNotEqual(refused.returncode, 0)
        opportunity = self.opportunity_payload("recover discover")
        good = Path(self.tmp.name) / "good-discover.json"
        good.write_text(json.dumps(opportunity))
        accepted = self.run_round("discover", "--baseline", baseline, "--opportunity", str(good))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "recovered discover", "--retry", "include last handoff topic")
        report = json.loads(self.run_round("debug-report").stdout)
        self.assertNotIn("runner_commands_succeeded", [row["name"] for row in report["gaps"]])
        review = json.loads(self.run_round("self-review").stdout)
        finding = next(row for row in review["findings"] if row["id"] == "recovered_discover")
        self.assertFalse(finding["apply"])
        self.assertIn("opportunity needs chosen and reason", finding["evidence"])
        self.assertNotIn("last handoff topic", finding["proposal"])

    def test_recovered_discover_names_skip_correctness_refusal(self):
        baseline = "discover-skip-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline)
        self.run_round("inventory")
        self.record_debug_notes()
        opportunity = self.opportunity_payload("recover skip correctness")
        opportunity["leads"].append({
            "lead": "uninspected correctness skip",
            "family": "correctness-reliability",
            "surface": "correctness-refusal",
            "status": "skip",
            "why": "existing tests passed",
        })
        bad = Path(self.tmp.name) / "skip-correctness.json"
        bad.write_text(json.dumps(opportunity))
        refused = self.run_round("discover", "--baseline", baseline, "--opportunity", str(bad))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("do not skip a correctness or recovery lead only because existing tests passed",
                      refused.stderr + refused.stdout)
        good = Path(self.tmp.name) / "good-skip-correctness.json"
        good.write_text(json.dumps(self.opportunity_payload("recover skip correctness")))
        accepted = self.run_round("discover", "--baseline", baseline, "--opportunity", str(good))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.run_round("finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
                       "--reason", "recovered skip correctness",
                       "--retry", "cite inspected readers before skipping")
        review = json.loads(self.run_round("self-review").stdout)
        finding = next(row for row in review["findings"] if row["id"] == "recovered_discover")
        self.assertFalse(finding["apply"])
        self.assertIn("do not skip a correctness or recovery lead only because existing tests passed",
                      finding["evidence"])

    def test_recovered_discover_names_missing_last_handoff_topic(self):
        first = "handoff-recover-first-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover", "--baseline", first)
        self.record_opportunity(first, "previous catalog topic")
        self.run_round("finish", "--baseline", first, "--outcome", "NO_CHANGE",
                       "--reason", "first round", "--retry", "survey other surfaces")
        second = "handoff-recover-second-" + next(tempfile._get_candidate_names())
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", second)
        inventory = json.loads(self.run_round("inventory").stdout)
        self.assertEqual(inventory["catalog_reminder"]["topic"], "previous catalog topic")
        self.record_debug_notes()
        payload = self.opportunity_payload("new surface lead")
        payload["leads"] = [row for row in payload["leads"] if row["lead"] != "previous catalog topic"]
        bad = Path(self.tmp.name) / "missing-previous-debug.json"
        bad.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", second, "--opportunity", str(bad))
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("last handoff topic", refused.stderr)
        good = Path(self.tmp.name) / "good-previous-debug.json"
        good.write_text(json.dumps(self.opportunity_payload("new surface lead")))
        accepted = self.run_round("discover", "--baseline", second, "--opportunity", str(good))
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.run_round("finish", "--baseline", second, "--outcome", "NO_CHANGE",
                       "--reason", "recovered last handoff catalog",
                       "--retry", "keep the previous topic in the catalog")
        review = json.loads(self.run_round("self-review").stdout)
        finding = next(row for row in review["findings"] if row["id"] == "recovered_discover")
        self.assertFalse(finding["apply"])
        self.assertIn("last handoff topic", finding["evidence"])

    def freeze_leftover_admission_contract(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.leftover_rename_opportunity(title)
        path = Path(self.tmp.name) / (title.replace(" ", "_") + "-opportunity.json")
        path.write_text(json.dumps(payload))
        recorded = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": "leftover admission after a later rename",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": [
                "internal/state/store.go",
                "internal/state/environment_images.go",
                "internal/state/network_scoped_create.go",
            ],
            "oracle_paths": ["internal/state/replay_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "AdmitScoped refuses leftover owned create-time names after a later rename.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        contract_path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        contract_path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", baseline, "--contract", str(contract_path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        return self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(contract_path),
            "--reason", title)

    def test_freeze_refuses_leftover_admission_oracle_missing_file_transfer(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing = self.freeze_leftover_admission_contract(
            head,
            "# leftover owned never-renamed historical completed rename "
            "without a create original non-UUID AdmitScopedPeerSet "
            "readLifecycleRecoveryPin\n" + failing,
            "thin leftover admission missing file transfer")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("AdmitFileTransfer", missing.stderr)

    def test_freeze_refuses_comment_only_leftover_admission_file_transfer(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing = self.freeze_leftover_admission_contract(
            head,
            "class Store:\n"
            "    def AdmitScopedPeerSet(self):\n"
            "        return False\n"
            "    def readLifecycleRecoveryPin(self):\n"
            "        return False\n"
            "store = Store()\n"
            "store.AdmitScopedPeerSet()\n"
            "store.readLifecycleRecoveryPin()\n"
            "# leftover owned never-renamed historical completed rename "
            "without a create original non-UUID AdmitFileTransfer()\n" + failing,
            "comment only leftover admission file transfer")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("AdmitFileTransfer", missing.stderr)

    def test_self_review_flags_leftover_admission_oracle_missing_peer_set(self):
        head, record = self.seed_frozen_performance_round()
        path = self.state / (record["round_key"] + ".json")
        record = json.loads(path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["contract"]["decision"] = "correctness"
        record["contract"]["title"] = "AdmitScoped leftover admission after a later rename"
        record["contract"]["workload"] = "leftover admission"
        record["contract"]["repaired_behavior"] = "leftover admission refused"
        record["contract"]["allowed_paths"] = ["internal/state/store.go"]
        record["contract"]["oracle_paths"] = ["internal/state/replay_test.go"]
        check = Path(self.tmp.name) / "leftover_admission_thin_check.py"
        check.write_text(
            "AdmitScoped leftover owned never-renamed historical "
            "without a create original non-UUID AdmitFileTransfer "
            "readLifecycleRecoveryPin\n"
        )
        record["contract"]["check"] = {"kind": "python", "frozen_path": str(check)}
        path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        patch = (
            "diff --git a/internal/state/store.go b/internal/state/store.go\n"
            "--- a/internal/state/store.go\n"
            "+++ b/internal/state/store.go\n"
            "@@ -1,1 +1,2 @@\n"
            " package state\n"
            "+// leftover admission fixture\n"
        )
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": patch},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        ids = [row["id"] for row in review["findings"]]
        self.assertIn("leftover_admission_oracle_missed_sibling_readers", ids)

    def freeze_leftover_occupancy_contract(self, baseline, check_body, title):
        self.run_round("start", "--query", "DuoDiscover", "--baseline", baseline)
        payload = self.leftover_rename_opportunity(title)
        path = Path(self.tmp.name) / (title.replace(" ", "_") + "-opportunity.json")
        path.write_text(json.dumps(payload))
        recorded = self.run_round("discover", "--baseline", baseline, "--opportunity", str(path))
        self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
        check = Path(self.tmp.name) / (title.replace(" ", "_") + ".py")
        check.write_text(check_body)
        contract = {
            "family": "correctness-reliability",
            "title": title,
            "workload": "leftover rename-target occupancy after a later rename",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check is the true evaluation."],
            "allowed_paths": [
                "internal/state/store.go",
                "internal/state/environment_images.go",
            ],
            "oracle_paths": ["internal/state/replay_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "repaired_behavior": "leftover rename-target occupancy refuses create and rename after a later rename.",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        contract_path = Path(self.tmp.name) / (title.replace(" ", "_") + ".json")
        contract_path.write_text(json.dumps(contract))
        dry = self.run_round("dry-run", "--baseline", baseline, "--contract", str(contract_path))
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        return self.run_round(
            "freeze", "--baseline", baseline, "--contract", str(contract_path),
            "--reason", title)

    def test_freeze_refuses_leftover_occupancy_oracle_missing_rename(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing = self.freeze_leftover_occupancy_contract(
            head,
            "class Store:\n"
            "    def leftoverRenameTargetOccupied(self):\n"
            "        return False\n"
            "    def AdmitFileTransfer(self):\n"
            "        return False\n"
            "    def AdmitScopedPeerSet(self):\n"
            "        return False\n"
            "    def readLifecycleRecoveryPin(self):\n"
            "        return False\n"
            "store = Store()\n"
            "store.leftoverRenameTargetOccupied()\n"
            "store.AdmitFileTransfer()\n"
            "store.AdmitScopedPeerSet()\n"
            "store.readLifecycleRecoveryPin()\n"
            "# leftover owned never-renamed historical completed rename "
            "without a create original non-UUID\n"
            "import json, sys\n"
            "print(json.dumps({"
            "'correct': False, 'failure_kind': 'oracle', 'exit': 1, "
            "'create_occupancy_executed': True, "
            "'never_renamed_occupancy_executed': True, "
            "'historical_occupancy_executed': True}))\n"
            "sys.exit(1)\n",
            "thin leftover occupancy missing rename")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("execute create, rename, never-renamed and historical occupancy", missing.stderr)

    def test_freeze_refuses_vocabulary_only_leftover_occupancy(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        missing = self.freeze_leftover_occupancy_contract(
            head,
            "class Store:\n"
            "    def leftoverRenameTargetOccupied(self):\n"
            "        return False\n"
            "    def AdmitFileTransfer(self):\n"
            "        return False\n"
            "    def AdmitScopedPeerSet(self):\n"
            "        return False\n"
            "    def readLifecycleRecoveryPin(self):\n"
            "        return False\n"
            "store = Store()\n"
            "store.leftoverRenameTargetOccupied()\n"
            "store.AdmitFileTransfer()\n"
            "store.AdmitScopedPeerSet()\n"
            "store.readLifecycleRecoveryPin()\n"
            "# leftover owned never-renamed historical completed rename "
            "without a create original non-UUID "
            "box_create box_rename leftover rename-target occupancy\n"
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n",
            "vocabulary only leftover occupancy")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("execute create, rename, never-renamed and historical occupancy", missing.stderr)

    def test_freeze_refuses_comment_only_leftover_occupancy_helper(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        failing = (
            "import json, sys\n"
            "print(json.dumps({'correct': False, 'failure_kind': 'oracle', 'exit': 1}))\n"
            "sys.exit(1)\n"
        )
        missing = self.freeze_leftover_occupancy_contract(
            head,
            "class Store:\n"
            "    def AdmitFileTransfer(self):\n"
            "        return False\n"
            "    def AdmitScopedPeerSet(self):\n"
            "        return False\n"
            "    def readLifecycleRecoveryPin(self):\n"
            "        return False\n"
            "store = Store()\n"
            "store.AdmitFileTransfer()\n"
            "store.AdmitScopedPeerSet()\n"
            "store.readLifecycleRecoveryPin()\n"
            "# leftover owned never-renamed historical completed rename "
            "without a create original non-UUID box_create box_rename leftover rename-target occupancy "
            "leftoverRenameTargetOccupied()\n" + failing,
            "comment only leftover occupancy helper")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("leftoverRenameTargetOccupied", missing.stderr)

    def test_restart_and_closure_keep_the_original_eval_budget(self):
        import time
        record = dict(
            started_at=int(time.time()),
            true_evals_used=1,
            check_restarts=[dict(true_evals_used=2), dict(true_evals_used=1)],
            closure_history=[dict(true_evals_used=1)],
            round_budget=dict(true_evals=6, reserve_final_retests=1, wall_clock_seconds=30),
        )
        task = dict(budget=dict(true_evals=50, reserve_final_retests=1, wall_clock_seconds=300))
        self.assertEqual(duodiscover_round.total_evals(record), 5)
        self.assertFalse(duodiscover_round.budget_remaining(record, task)[0])
        record["phase"] = "FINAL_RETEST"
        self.assertTrue(duodiscover_round.budget_remaining(record, task, True)[0])
        record["true_evals_used"] = 2
        self.assertFalse(duodiscover_round.budget_remaining(record, task, True)[0])

    def test_legacy_correctness_receipt_without_package_exit_is_refused(self):
        ok, reason = duodiscover_round.surrounding_evidence_complete(
            {"decision": "correctness", "allowed_paths": ["internal/state/store.go"]},
            {"correct": True, "surrounding_ok": True, "surrounding_packages": ["./internal/state"]},
        )
        self.assertFalse(ok)
        self.assertIn("surrounding package tests", reason)

    def test_focus_inventory_preserves_failure_and_recalls_older_round(self):
        env = dict(self.env)
        env.pop("DUODISCOVER_INVENTORY_SKIP_TESTS", None)
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        self.state.mkdir()
        for key in ("a", "b"):
            handoff = dict(opportunity={"chosen": key}, outcome="NO_CHANGE", retry="recheck " + key)
            (self.state / (key * 64 + ".json")).write_text(json.dumps({"handoff": handoff}))
        failure = {"command": ["go", "test", "./..."], "exit": 1}
        old = {"baseline": head, "defect_survey": {"source_tests": {"state": "FAILED", "runs": [failure]}}}
        (self.state / "last-inventory.json").write_text(json.dumps(old))
        run = self.run_round("inventory", "--focus", env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        view = json.loads(run.stdout)
        self.assertFalse(view["start_round"])
        self.assertEqual(view["source_tests"], "FAILED")
        self.assertEqual({item["topic"] for item in view["recent_lessons"]}, {"a", "b"})
        self.assertEqual(view["failed_checks"], [failure])
        self.assertTrue(view["inspect"] or (view["history"] == "SHALLOW" and view["outside_recent"]))
        self.assertNotIn("survey", view)
        saved = json.loads(Path(view["details"]).read_text())["output"]
        self.assertTrue(saved["defect_survey"]["source_tests"]["retained_failure"])

    def test_decision_probe_follows_a_changed_guard_not_a_text_hit(self):
        from unittest.mock import patch
        runner = duodiscover_round
        origin = "internal/model/value.go"
        path = "internal/api/read.go"
        hits = [{"name": "Allowed", "paths": [path]}]
        header = 'package api\nimport "github.com/vanishs/boxweave/internal/model"\n'
        call = "if !model.Allowed(v) {\n return false\n}"
        with patch.object(runner, "ROOT", Path(self.tmp.name)):
            target = runner.ROOT / path
            target.parent.mkdir(parents=True)
            for text in (header + "/*\n" + call + "\n*/", header + "var msg = `\n" + call + "\n`",
                         header.replace("internal/model", "internal/other") + call,
                         header + call.replace("return", "log")):
                target.write_text(text)
                self.assertIsNone(runner.changed_decision_probe(origin, ["Allowed"], hits, {}))
            target.write_text(header + "func Read() bool {\n" + call + "\n}")
            self.assertIsNone(runner.changed_decision_probe(origin, ["Other"], hits, {}))
            self.assertEqual(runner.changed_decision_probe(origin, ["Allowed"], hits, {}),
                             {"symbol": "Allowed", "caller": path, "line": 4})

    def test_decision_probe_breaks_one_tie_not_signal_or_freshness_priority(self):
        runner = duodiscover_round
        paths = [f"internal/store/{n}.go" for n in range(6)]
        probe = dict(symbol="Read", caller="internal/api/use.go", line=10)
        survey = dict(recent_product_files=paths, recent_product_file_reads=[
            dict(path=p, decision_probe=probe) for p in paths[4:]])
        hints = dict(previous_files={}, outside_recent=[])
        def order(counts):
            return [x["source"] for x in runner.rank_signal_counts(counts, survey, hints)]
        self.assertEqual(order([]), [paths[4], *paths[:4], paths[5]])
        counts = [dict(source=paths[2], event="wrong_result", hits=1, total=100, tool=None)]
        hints["previous_files"] = {paths[3]: "changed", paths[4]: "unchanged"}
        self.assertEqual(order(counts), [paths[i] for i in (2, 3, 5, 0, 1, 4)])
        survey["recent_product_file_reads"] = []
        hints["previous_files"] = {}
        self.assertEqual(order([]), paths)

    def test_focus_inventory_prioritizes_change_after_first_twenty_functions(self):
        from unittest.mock import patch
        src = "".join(f"func Reader{i}() {{}}\n" for i in range(40))
        with patch.object(duodiscover_round, "git", return_value="@@ -35 +35 @@"):
            self.assertEqual(duodiscover_round.touched_symbols("internal/x.go", src), ["Reader34"])

    def test_fidelity_joins_all_current_scores_and_rejects_cherry_picking(self):
        runner = duodiscover_round
        baseline = "audit-join"
        self.run_round("start", "--baseline", baseline)
        record = self.seed_noise(baseline, 0.001)
        record["yardstick"] = {"status": "untested", "scores": {str(i): i for i in range(7)}}
        record["evaluations"] = [
            dict(candidate_id=str(i), correct=True, median_ns=100 + 10 * i) for i in range(7)]
        record["evaluations"].append(dict(candidate_id="6", correct=True, median_ns=200))
        path = self.state / (record["round_key"] + ".json")
        path.write_text(json.dumps(record))
        joined = runner.recorded_pairs(record)
        self.assertEqual(joined[-1]["true"], 200)
        partial = self.write_patch(json.dumps(joined[:-1]), "partial.json")
        result = json.loads(self.run_round("fidelity", "--baseline", baseline, "--pairs", str(partial)).stdout)
        self.assertFalse(result["verified"])
        self.assertEqual(result["missing_candidate_ids"], ["6"])
        result = json.loads(self.run_round("fidelity", "--baseline", baseline).stdout)
        self.assertTrue(result["verified"])
        self.assertEqual(result["pairs"], 7)
        self.assertFalse(result["promotes"])
        record["evaluations"].append(dict(candidate_id="6", correct=False))
        self.assertEqual(len(runner.recorded_pairs(record)), 6)
        for value in (False, -1, float("nan"), float("inf"), None):
            self.assertFalse(runner.valid_score(value))

    def test_paired_scorer_rejects_malformed_and_unfair_inputs(self):
        import paired
        plan = dict(model="m", tools="t", environment="pinned", budget=100, wall_limit=90, tasks=[])
        results = {}
        for i in range(12):
            key = str(i)
            plan["tasks"].append(dict(id=key, kind="bug" if i < 6 else "optimization",
                                      family=str(i % 3), sha="a"*40, clean=i >= 10,
                                      held_out=i == 0, expensive=i == 1))
            results[key] = {}
            for arm in ("duo", "ordinary"):
                win = i < (3 if arm == "duo" else 1)
                results[key][arm] = dict(sha="a"*40, model="m", tools="t", budget=100,
                                         environment="pinned", wall_limit=90, wall_seconds=61, tool_calls=8,
                                         replay=key+arm, claimed=win, accepted=win, severe=False,
                                         changed=win, root=key, cost=100, review_seconds=1)
        for key, value in (("wall_seconds", 91), ("environment", "other"),
                           ("tool_calls", -1), ("replay", " 0ordinary ")):
            broken = json.loads(json.dumps(results))
            broken["0"]["duo"][key] = value
            with self.assertRaises(ValueError):
                paired.score(plan, broken)
        plan_path = self.write_patch(json.dumps(plan), "plan.json")
        output = subprocess.check_output([sys.executable, str(ROUND.with_name("paired.py")),
                                          str(plan_path), "--preflight"], text=True)
        estimate = json.loads(output)
        self.assertEqual(estimate["max_tokens"], 2400)
        self.assertEqual(estimate["max_serial_seconds"], 2160)
        self.assertNotIn("pilot_pass", estimate)
        broken = json.loads(json.dumps(results))
        broken["0"]["duo"]["cost"] = 101
        with self.assertRaises(ValueError):
            paired.score(plan, broken)
        broken = json.loads(json.dumps(results))
        broken["0"]["duo"]["sha"] = "b"*40
        with self.assertRaises(ValueError):
            paired.score(plan, broken)
        broken = json.loads(json.dumps(results))
        broken["0"]["duo"]["accepted"] = True
        broken["0"]["duo"]["changed"] = False
        with self.assertRaises(ValueError):
            paired.score(plan, broken)
        zero = json.loads(json.dumps(results))
        for pair in zero.values():
            for arm in pair.values():
                arm.update(claimed=False, accepted=False, changed=False)
        self.assertFalse(paired.score(plan, zero)["pilot_pass"])

    def test_broken_sibling_fails_executed_occupancy_assertions(self):
        worktree = Path(tempfile.mkdtemp(prefix="dd-occupancy-"))
        self.addCleanup(lambda: subprocess.call(
            ["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        subprocess.check_call(
            ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), "HEAD"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        target = worktree / "internal/state/environment_images.go"
        original = target.read_text()
        helper = "func leftoverRenameTargetOccupied("
        self.assertIn(helper, original)
        broken = original.replace(
            "func leftoverRenameTargetOccupied(ctx context.Context, q leftoverOccupancyQuery, project, name string) (bool, error) {\n"
            "	if project == \"\" || name == \"\" {\n"
            "		return false, nil\n"
            "	}",
            "func leftoverRenameTargetOccupied(ctx context.Context, q leftoverOccupancyQuery, project, name string) (bool, error) {\n"
            "	return false, nil\n"
            "	if project == \"\" || name == \"\" {\n"
            "		return false, nil\n"
            "	}",
            1)
        self.assertNotEqual(broken, original)
        target.write_text(broken)
        failed = subprocess.run(
            ["go", "test", "-count=1", "./internal/state", "-run",
             "TestLeftoverRenameTargetOccupancyRejectsCreateAndRename|TestLeftoverRenameTargetOccupiedReturnsOnStoreHandle"],
            cwd=worktree, env=dict(os.environ, CGO_ENABLED="1"),
            text=True, capture_output=True)
        self.assertNotEqual(failed.returncode, 0, failed.stdout + failed.stderr)
        target.write_text(original)
        restored = subprocess.run(
            ["go", "test", "-count=1", "./internal/state", "-run",
             "TestLeftoverRenameTargetOccupancyRejectsCreateAndRename|TestLeftoverRenameTargetOccupiedReturnsOnStoreHandle"],
            cwd=worktree, env=dict(os.environ, CGO_ENABLED="1"),
            text=True, capture_output=True)
        self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)

    def test_verdict_and_self_review_refuse_skipped_or_legacy_surrounding_receipts(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover DuoDiscover", "--baseline", head)
        marker = "DUODISCOVER_SKIPPED_RECEIPT_MARKER"
        check = Path(self.tmp.name) / "skipped_receipt_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Skipped surrounding receipts stay refused",
            "workload": "frozen reproducer plus surrounding package receipts",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": ["Skipped surrounding tests are not confirmation."],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "skipped-receipt.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "skipped surrounding receipts")
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "skipped surrounding receipts")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        baseline = json.loads(self.run_round("evaluate", "--baseline", head, "--side", "baseline").stdout)
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + f"\n// {marker}\n",
            "skipped-receipt.go",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate", "--patch", str(diff)).stdout)
        self.assertTrue(candidate["correct"], candidate)
        base_path = Path(self.tmp.name) / "skipped-base.json"
        cand_path = Path(self.tmp.name) / "skipped-cand.json"
        base_path.write_text(json.dumps(baseline))
        tampered = dict(candidate, surrounding_skipped=True)
        tampered["report_digest"] = duodiscover_round.report_digest(tampered)
        cand_path.write_text(json.dumps(tampered))
        refused = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(refused["status"], "INVALID_EVIDENCE")
        record_path = next(item for item in self.state.glob("*.json")
                           if item.name not in {"pending-inventory.json", "last-inventory.json",
                                                "last-handoff.json"})
        record = json.loads(record_path.read_text())
        record["debug"] = True
        record["status"] = "COMPLETED"
        record["candidate_success"] = candidate["candidate_id"]
        record["evaluation_reports"] = [baseline, tampered]
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        debug_dir = self.state / record["round_key"] / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        (debug_dir / "events.jsonl").write_text(json.dumps({
            "kind": "runner",
            "step": "inspect-patch",
            "input": {"patch_contents": diff.read_text()},
        }) + "\n")
        review = json.loads(self.run_round("self-review").stdout)
        self.assertIn("correctness_candidate_missed_surrounding_package_tests",
                      [row["id"] for row in review["findings"]])
        legacy = dict(candidate)
        legacy.pop("surrounding_exit", None)
        ok, reason = duodiscover_round.surrounding_evidence_complete(contract, legacy)
        self.assertFalse(ok)
        self.assertIn("surrounding package tests", reason)

    def test_non_go_correctness_receipt_keeps_empty_package_list(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        marker = "DUODISCOVER_NON_GO_RECEIPT_MARKER"
        check = Path(self.tmp.name) / "non_go_receipt_check.py"
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'scripts/mcp_lab.py').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', 'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "engineering-efficiency",
            "title": "Non-Go correctness receipt",
            "workload": "frozen marker in a non-Go allowed path",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": ["A passing non-Go candidate keeps a bound empty package receipt."],
            "allowed_paths": ["scripts/mcp_lab.py"],
            "oracle_paths": ["scripts/test_bwdev_discovery.py"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "non-go-receipt.json"
        path.write_text(json.dumps(contract))
        self.record_opportunity(head, "non-go receipt", family="engineering-efficiency", surface="mcp-tools")
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "non-go receipt")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        env = dict(self.env)
        env.pop("FIXTURE_MOCK_PACKAGES", None)
        baseline = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline", env=env).stdout)
        original = (ROOT / "scripts/mcp_lab.py").read_text()
        diff = self.write_repo_diff(
            "scripts/mcp_lab.py",
            original + f"\n# {marker}\n",
            "non-go-receipt.py",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), env=env).stdout)
        self.assertTrue(candidate["correct"], candidate)
        self.assertEqual(candidate.get("surrounding_packages"), [])
        self.assertEqual(candidate.get("surrounding_exit"), 0)
        self.assertTrue(candidate.get("surrounding_ok"), candidate)
        base_path = Path(self.tmp.name) / "non-go-base.json"
        cand_path = Path(self.tmp.name) / "non-go-cand.json"
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(verdict["status"], "NOMINATED", verdict)

    def test_shallow_boundary_is_not_a_recent_change(self):
        from unittest.mock import patch
        root = Path(self.tmp.name) / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth=1", "--no-local",
                        str(ROOT), str(root)], check=True)
        runner = duodiscover_round
        original = runner.git
        def local(*args):
            return original(*args, cwd=root)
        with patch.object(runner, "ROOT", root), patch.object(runner, "git", local):
            self.assertEqual(runner.recent_product_files(), [])
            self.assertTrue(runner.exploration_hints(runner.product_tree("HEAD"), [], [])["outside_recent"])
            with (root / ALLOWED).open("a") as stream:
                stream.write("\n// changed after shallow boundary\n")
            local("-c", "user.name=Fixture", "-c", "user.email=fixture@example.org",
                  "commit", "-qm", "one real change", "--", ALLOWED)
            self.assertEqual(runner.recent_product_files(), [ALLOWED])

    def test_discovery_remembers_only_declared_product_files(self):
        head = duodiscover_round.git("rev-parse", "HEAD")
        self.run_round("start", "--baseline", head)
        self.record_opportunity(head, "inspection memory")
        self.assertFalse((self.state / "last-handoff.json").exists())
        done = self.run_round("finish", "--outcome", "NO_CHANGE", "--baseline", head)
        self.assertEqual(done.returncode, 0, done.stderr)
        handoff = json.loads(done.stdout)["handoff"]
        files = handoff["opportunity"]["defect_inspection"]["recent_source_files"]
        self.assertEqual(handoff["checked_blobs"], {
            path: duodiscover_round.git("rev-parse", "HEAD:" + path) for path in files})

    def test_no_change_inspection_survives_without_a_nomination(self):
        self.run_round("start")
        args = ["finish", "--outcome", "NO_CHANGE", "--reason", "both readers agreed"]
        for invalid in ("../external", "scripts/test_bwdev_duodiscover.py", "internal/absent.go"):
            self.assertNotEqual(self.run_round(*args, "--checked", invalid).returncode, 0)
        done = self.run_round(*args, "--checked", ALLOWED)
        self.assertEqual(done.returncode, 0, done.stderr)
        saved = json.loads(done.stdout)["handoff"]
        self.assertEqual(saved["checked_blobs"][ALLOWED], duodiscover_round.git("rev-parse", "HEAD:" + ALLOWED))
        self.assertFalse(saved["confirmed_final"])
        view = json.loads(self.run_round("inventory", "--focus").stdout)
        self.assertEqual(view["previous_files"][ALLOWED], "unchanged")
        self.assertEqual(view["source_tests"], "SKIPPED")

    def test_exploration_hints_rotate_packages_and_compare_latest_blob(self):
        runner = duodiscover_round
        tree = {"internal/a/a.go": "a", "internal/a/a_test.go": "t",
                "internal/b/b.go": "b", "internal/b/b_test.go": "t",
                "internal/c/c.go": "c", "internal/c/d.go": "d"}
        lessons = [{"checked_blobs": {"internal/a/a.go": "a", "internal/b/b.go": "old",
                                      "internal/z/gone.go": "z"}},
                   {"checked_blobs": {"internal/a/a.go": "older"}}]
        hints = runner.exploration_hints(tree, [], lessons)
        self.assertEqual(list(hints["previous_files"].values()), ["unchanged", "changed", "removed"])
        self.assertEqual([row["source"] for row in hints["outside_recent"]],
                         ["internal/b/b.go", "internal/c/c.go", "internal/a/a.go"])
        self.assertEqual(hints["outside_recent"][0]["test"], "internal/b/b_test.go")
        self.assertIsNone(hints["outside_recent"][1]["test"])
        self.assertEqual(runner.exploration_hints(tree, ["internal/b/b.go"], lessons)
                         ["outside_recent"][0]["source"], "internal/c/c.go")

    def test_successive_inventory_does_not_stick_to_inspected_directories(self):
        runner = duodiscover_round
        tree = {
            "internal/a/a.go": "a", "internal/a/a_test.go": "t",
            "internal/a/a2.go": "a2", "internal/a/a2_test.go": "t",
            "internal/b/b.go": "b", "internal/b/b_test.go": "t",
            "internal/c/c.go": "c",
            "internal/d/changed.go": "new",
        }
        lessons = [{"checked_blobs": {"internal/a/a.go": "a", "internal/d/changed.go": "old"}}]
        hints = runner.exploration_hints(tree, [], lessons)
        sources = [row["source"] for row in hints["outside_recent"]]
        self.assertEqual(sources[0], "internal/d/changed.go")
        self.assertNotIn("internal/a/a2.go", sources)
        self.assertEqual(sources[1:], ["internal/b/b.go", "internal/c/c.go"])
        self.assertIsNone(hints["outside_recent"][0]["test"])
        self.assertEqual(hints["previous_files"]["internal/a/a.go"], "unchanged")
        self.assertEqual(hints["previous_files"]["internal/d/changed.go"], "changed")

    def test_deleted_product_file_stays_visible_in_focused_inventory(self):
        root = Path(self.tmp.name) / "deleted"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(root)], check=True)
        for relative in (
            ".agents/skills/boxweave-duodiscover/scripts/round.py",
            ".agents/skills/boxweave-duodiscover/references/families.json",
        ):
            target = root / relative
            target.write_bytes((ROOT / relative).read_bytes())
        subprocess.check_call(["git", "-C", str(root), "config", "user.name", "Fixture"])
        subprocess.check_call(["git", "-C", str(root), "config", "user.email", "fixture@example.org"])
        victim = "internal/diagnostic/native.go"
        self.assertTrue((root / victim).is_file())
        subprocess.check_call(["git", "-C", str(root), "rm", "-q", victim])
        subprocess.check_call(["git", "-C", str(root), "commit", "-qm", "delete native diagnostic source"])
        env = dict(self.env, DUODISCOVER_STATE_DIR=str(Path(self.tmp.name) / "deleted-state"))
        run = subprocess.run(
            [sys.executable, str(root / ".agents/skills/boxweave-duodiscover/scripts/round.py"),
             "inventory", "--focus"],
            cwd=root, capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        view = json.loads(run.stdout)
        self.assertIn(victim, view["removed"])
        self.assertNotIn(victim, [row["path"] for row in view["inspect"]])

    def test_renamed_product_file_keeps_the_old_path_visible(self):
        root = Path(self.tmp.name) / "renamed"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(root)], check=True)
        for relative in (
            ".agents/skills/boxweave-duodiscover/scripts/round.py",
            ".agents/skills/boxweave-duodiscover/references/families.json",
        ):
            target = root / relative
            target.write_bytes((ROOT / relative).read_bytes())
        subprocess.check_call(["git", "-C", str(root), "config", "user.name", "Fixture"])
        subprocess.check_call(["git", "-C", str(root), "config", "user.email", "fixture@example.org"])
        old = "internal/diagnostic/native.go"
        new = "internal/diagnostic/native_moved.go"
        subprocess.check_call(["git", "-C", str(root), "mv", old, new])
        subprocess.check_call(["git", "-C", str(root), "commit", "-qm", "rename native diagnostic source"])
        env = dict(self.env, DUODISCOVER_STATE_DIR=str(Path(self.tmp.name) / "renamed-state"))
        run = subprocess.run(
            [sys.executable, str(root / ".agents/skills/boxweave-duodiscover/scripts/round.py"),
             "inventory", "--focus"],
            cwd=root, capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        view = json.loads(run.stdout)
        self.assertIn(old, view["removed"])
        self.assertIn(new, [row["path"] for row in view["inspect"]])
        self.assertNotIn(old, [row["path"] for row in view["inspect"]])

    def test_stale_pending_inventory_cannot_mask_current_failure(self):
        env = dict(self.env)
        env.pop("DUODISCOVER_INVENTORY_SKIP_TESTS", None)
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        parent = "0" * 40  # Stale survey also works in a depth-one checkout.
        self.state.mkdir()
        failed = {"baseline": head, "defect_survey": {"source_tests": {"state": "FAILED", "note": "current full failure"}}}
        (self.state / "last-inventory.json").write_text(json.dumps(failed))
        stale = {"baseline": parent, "output": {"baseline": parent, "defect_survey": {"source_tests": {"state": "PASSED"}}}}
        (self.state / "pending-inventory.json").write_text(json.dumps(stale))
        view = json.loads(self.run_round("inventory", "--focus", env=env).stdout)
        self.assertEqual(view["source_tests"], "FAILED")
        saved = json.loads(Path(view["details"]).read_text())["output"]
        self.assertTrue(saved["defect_survey"]["source_tests"]["retained_failure"])

    def test_focused_skip_cannot_support_none_found(self):
        env = dict(self.env)
        env.pop("DUODISCOVER_INVENTORY_SKIP_TESTS", None)
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head, env=env)
        view = json.loads(self.run_round("inventory", "--focus", env=env).stdout)
        self.assertEqual(view["source_tests"], "SKIPPED")
        path = Path(self.tmp.name) / "focused-none-found.json"
        path.write_text(json.dumps(self.opportunity_payload("focused skip none_found")))
        refused = self.run_round("discover", "--baseline", head, "--opportunity", str(path), env=env)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("skipped", refused.stderr)

    def test_yardstick_timeout_and_selective_failure_clear_validation(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.record_opportunity(head, "yardstick timeout fixture",
                                family="source-latency", surface="state-reads")
        check = Path(self.tmp.name) / "yard_timeout_check.py"
        check.write_text("print('{\"correct\": false, \"failure_kind\": \"oracle\", \"exit\": 1}')\n")
        contract = {
            "family": "source-latency",
            "title": "Yardstick timeout clears validation",
            "workload": "timeout must not keep a validated proxy",
            "primary_metric": "pass/fail",
            "correctness": ["The frozen check stays authoritative."],
            "allowed_paths": ["internal/state/network_native_inventory.go"],
            "oracle_paths": ["internal/state/network_native_inventory_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "expensive_evaluation": True,
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 4,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / "yard-timeout.json"
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        self.run_round("freeze", "--baseline", head, "--contract", str(path),
                       "--reason", "freeze before timeout yardstick")
        script = Path(self.tmp.name) / "yardstick-timeout.py"
        script.write_text("import json\nprint(json.dumps({'correct': True, 'score': 3.0}))\n")
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "timeout fixture", "--kind", "cost-model")
        scored = json.loads(self.run_round("yardstick", "--baseline", head, "--side", "baseline").stdout)
        self.assertEqual(scored["score"], 3.0)
        record_path = next(path for path in self.state.glob("*.json")
                           if path.name not in {"pending-inventory.json", "last-inventory.json", "last-handoff.json"})
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record_path.write_text(json.dumps(record))
        script.write_text("import json\nprint(json.dumps({'correct': False, 'score': 3.0}))\n")
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "selective failure", "--kind", "cost-model")
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record["yardstick"]["scores"] = {"baseline": 3.0}
        record_path.write_text(json.dumps(record))
        failed = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(failed.returncode, 2)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["status"], "recheck")
        self.assertEqual(status["yardstick"]["scores"], {})
        script.write_text("import time, json\ntime.sleep(5)\nprint(json.dumps({'correct': True, 'score': 3.0}))\n")
        self.run_round("register-yardstick", "--baseline", head, "--script", str(script),
                       "--target", "timeout", "--kind", "cost-model")
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record["yardstick"]["scores"] = {"baseline": 3.0}
        record["started_at"] = int(__import__("time").time()) - 1799
        record_path.write_text(json.dumps(record))
        timed = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(timed.returncode, 2, timed.stdout + timed.stderr)
        self.assertTrue("timed out" in timed.stdout or "wall clock budget exhausted" in timed.stdout,
                        timed.stdout + timed.stderr)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["status"], "recheck")
        self.assertNotEqual(status["yardstick"]["status"], "validated")
        record = json.loads(record_path.read_text())
        record["yardstick"]["status"] = "validated"
        record["yardstick"]["scores"] = {"baseline": 3.0}
        record["started_at"] = int(__import__("time").time()) - 1801
        record_path.write_text(json.dumps(record))
        exhausted = self.run_round("yardstick", "--baseline", head, "--side", "baseline")
        self.assertEqual(exhausted.returncode, 2, exhausted.stdout + exhausted.stderr)
        self.assertIn("wall clock budget exhausted", exhausted.stdout)
        status = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(status["yardstick"]["status"], "recheck")
        self.assertEqual(status["yardstick"]["scores"], {})

    def brief_report(self, baseline):
        payload = json.loads(self.run_round(
            "status", "--baseline", baseline, "--brief").stdout)
        self.assertIn("report", payload)
        return payload["report"]

    def write_correctness_repair_contract(self, marker):
        check = Path(self.tmp.name) / (marker + "_check.py")
        check.write_text(
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(os.environ['DUODISCOVER_WORKTREE'])\n"
            "text = (root / 'internal/state/credential_inventory.go').read_text()\n"
            f"ok = {marker!r} in text\n"
            "print(json.dumps({'correct': ok, 'failure_kind': None if ok else 'oracle', "
            "'exit': 0 if ok else 1}))\n"
            "sys.exit(0 if ok else 1)\n"
        )
        contract = {
            "family": "correctness-reliability",
            "title": "Controlled report-layer repair",
            "workload": "frozen reproducer over a missing credential-inventory marker",
            "primary_metric": "pass/fail of the frozen reproducer",
            "correctness": [
                "The baseline must fail the frozen reproducer.",
                "The candidate must pass the same frozen reproducer.",
                "The candidate cannot edit the oracle.",
            ],
            "allowed_paths": ["internal/state/credential_inventory.go"],
            "oracle_paths": ["internal/state/credential_inventory_scale_test.go"],
            "evaluator": "frozen-check",
            "decision": "correctness",
            "check": {"kind": "python", "source": str(check)},
            "budget": {
                "noise_repeats": 2,
                "true_evals": 8,
                "reserve_final_retests": 2,
                "wall_clock_seconds": 1800,
            },
        }
        path = Path(self.tmp.name) / (marker + ".json")
        path.write_text(json.dumps(contract))
        return path

    def drive_correctness_candidate(self, head, marker, *, final_retest=False, confirm=False,
                                    closeout=True):
        path = self.write_correctness_repair_contract(marker)
        self.record_opportunity(head, "controlled report " + marker)
        self.dry_run_contract(head, path)
        frozen = self.run_round(
            "freeze", "--baseline", head, "--contract", str(path),
            "--reason", "controlled report-layer repair")
        self.assertEqual(frozen.returncode, 0, frozen.stdout + frozen.stderr)
        baseline = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline").stdout)
        original = (ROOT / "internal/state/credential_inventory.go").read_text()
        diff = self.write_repo_diff(
            "internal/state/credential_inventory.go",
            original + f"\n// {marker}\n",
            marker + ".go",
        )
        candidate = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff)).stdout)
        base_path = Path(self.tmp.name) / (marker + "-base.json")
        cand_path = Path(self.tmp.name) / (marker + "-cand.json")
        base_path.write_text(json.dumps(baseline))
        cand_path.write_text(json.dumps(candidate))
        nominated = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertEqual(nominated["status"], "NOMINATED")
        if not final_retest and not confirm:
            return diff
        opened = self.run_round("open-retest", "--baseline", head)
        self.assertEqual(opened.returncode, 0, opened.stdout + opened.stderr)
        if not confirm:
            return diff
        final_base = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "baseline",
            "--final-retest").stdout)
        final_cand = json.loads(self.run_round(
            "evaluate", "--baseline", head, "--side", "candidate",
            "--patch", str(diff), "--final-retest").stdout)
        base_path.write_text(json.dumps(final_base))
        cand_path.write_text(json.dumps(final_cand))
        verdict = json.loads(self.run_round(
            "verdict", "--baseline", head, "--baseline-json", str(base_path),
            "--candidate-json", str(cand_path)).stdout)
        self.assertTrue(verdict["success"], verdict)
        if closeout:
            self.record_closeout(head, fact="controlled report " + marker)
        return verdict

    def test_recurring_paths_separate_commit_and_patch_counts(self):
        from unittest.mock import patch
        module = duodiscover_round
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("docs/contract.md", "internal/a.go", "internal/b.go"):
                (root / name).parent.mkdir(exist_ok=True)
                (root / name).touch()
            history = "docs/contract.md\0internal/b.go\0docs/contract.md\0"
            lessons = [{"delivery": {"paths": ["internal/a.go", "internal/b.go"] if k == "a"
                                     else ["internal/a.go"], "patch": k}} for k in "aab"]
            with patch.object(module, "ROOT", root), patch.object(module, "git", return_value=history):
                rows = module.recurring_paths("HEAD", lessons)
            self.assertEqual(rows, [
                {"path": "internal/a.go", "commits": 0, "distinct_local_patches": 2},
                {"path": "docs/contract.md", "commits": 2, "distinct_local_patches": 0},
            ])

    def test_repair_group_refuses_ambiguous_or_partial_observations(self):
        module = duodiscover_round
        group = {"rule": "document both outputs", "failures": ["a", "b"], "controls": ["c"]}
        contract = {"family": "mcp-usability", "check": {"kind": "python"}, "evaluator": "frozen-check",
                    "decision": "correctness", "repair_group": group}
        module.validate_repair_group(contract)
        for bad in (dict(group, failures=["a"]), dict(group, controls=["b"]), dict(group, controls=[])):
            with self.assertRaises(SystemExit):
                module.validate_repair_group(dict(contract, repair_group=bad))
        for side, cases in (("baseline", [False, True, True]), ("baseline", [False, False, False]),
                            ("candidate", [True, True]), ("candidate", [True, True, 1]),
                            ("candidate", [True, False, True]), ("candidate", [True, True, False])):
            payload = {"correct": True, "case_results": dict(zip("abc", cases))}
            module.check_repair_cases(contract, payload, side)
            self.assertFalse(payload["correct"], cases)
            self.assertIn(payload["failure_kind"], {"harness", "oracle"})

    def test_scope_requires_independent_population_and_user_impact(self):
        runner = duodiscover_round
        base = dict(allowed_paths=[runner.MCP_PROSE], decision="correctness", evaluator="frozen-check",
                    check={"kind": "python"})
        with self.assertRaisesRegex(SystemExit, "repair_scope"):
            runner.validate_scope(base)
        scope = dict(selector="mcp-results", impact="caller reads a stale result", prevention="schema comparison")
        with self.assertRaisesRegex(SystemExit, "field absence"):
            runner.validate_scope(dict(base, repair_scope=scope))
        scope.update(harm="misread_state", witness="box_get/attention/next_tool")
        contract = dict(base, repair_scope=scope)
        runner.validate_scope(contract)
        with self.assertRaisesRegex(SystemExit, "independent"):
            runner.validate_scope(dict(contract, allowed_paths=[runner.MCP_PROSE, runner.MCP_SCHEMA]))
        result = self.run_round("scope", "--selector", "mcp-results")
        self.assertEqual(result.returncode, 0, result.stderr)
        members = json.loads(result.stdout)["members"]
        digest = json.loads(result.stdout)["population_digest"]
        for expected, code in ((digest, 0), ("0" * 64, 1)):
            guard = self.run_round("scope", "--selector", "mcp-results", "--expect-digest", expected)
            self.assertEqual(guard.returncode, code, guard.stderr)
            self.assertEqual(json.loads(guard.stdout)["population_changed"], bool(code))
        for key in ("box_get/attention/next_tool", "host_status/attention/next_tool",
                    "box_list/boxes/@items/name", "box_log_read/log/consistency"):
            self.assertIn(key, members)
        values = dict.fromkeys(members, True)
        values["box_get/attention/next_tool"] = False
        values["host_status/attention/next_tool"] = "unknown:unavailable reader"
        values["box_list/boxes/@items/name"] = "exempt:unrelated identity"
        receipt = runner.scope_baseline(contract, "HEAD", {"scope_results": values})
        self.assertTrue(receipt["open"])
        with self.assertRaisesRegex(SystemExit, "witness"):
            runner.scope_baseline(dict(contract, repair_scope=dict(scope, witness="box_get/box/name")),
                                  "HEAD", {"scope_results": values})
        self.assertEqual(receipt["unknown"], 1)
        self.assertEqual(receipt["checked"], len(members) - 2)
        for key in ("box_list/boxes/@items/name", "host_status/attention/next_tool"):
            incomplete = dict(values)
            del incomplete[key]
            with self.assertRaisesRegex(SystemExit, "exact baseline"):
                runner.scope_baseline(contract, "HEAD", {"scope_results": incomplete})
        record = {"baseline_dry_run": {"coverage": receipt}}
        for side in ("baseline", "candidate"):
            attempt = {"correct": True, "scope_results": incomplete}
            runner.check_scope_results(record, attempt, side)
            self.assertFalse(attempt["correct"])
        self.assertFalse(runner.round_gain_confirmed(dict(record, status="COMPLETED", confirmed_final=True,
                          last_verdict={"status": "SUCCESS", "success": True})))

    def test_scope_keeps_union_branches_and_refuses_unresolved_references(self):
        runner = duodiscover_round
        branch = {"required": ["same"]}
        schema = {"tools": [{"name": "sample", "outputSchema": {"oneOf": [branch, branch]}}]}
        self.assertEqual(runner.required_result_members(schema), ["sample/@oneOf/0/same", "sample/@oneOf/1/same"])
        branch["$ref"] = "#/schema"
        with self.assertRaisesRegex(SystemExit, "references"):
            runner.required_result_members(schema)

    def test_scope_duplicate_reader_cannot_overwrite_a_disagreement(self):
        payload = self.closeout_payload()
        payload["readers"].insert(0, dict(payload["readers"][0], agrees=False))
        record = dict(confirmed_final=True, last_verdict={"status": "SUCCESS", "success": True})
        with self.assertRaisesRegex(SystemExit, "duplicate closeout"):
            duodiscover_round.require_topic_closeout(record, payload)

    def test_scope_partial_repair_cannot_claim_completion(self):
        self.run_scope_candidate(staged=True)

    def test_repair_group_requires_every_case_through_final_retest(self):
        self.run_scope_candidate(staged=False)

    def run_scope_candidate(self, staged):
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        self.run_round("start", "--query", "duodiscover duodiscover", "--baseline", head)
        self.record_opportunity(head)
        path = self.write_correctness_repair_contract("group")
        contract = json.loads(path.read_text())
        group = {"rule": "each output has a marker", "failures": ["first", "second"], "controls": ["existing"]}
        contract["repair_group"] = group
        selector = "literal:OAuthClientInventory"
        population = json.loads(self.run_round("scope", "--selector", selector).stdout)["members"]
        contract["repair_scope"] = dict(selector=selector, impact="caller needs both outputs",
                                        prevention="preserve both marker assertions")
        if staged:
            contract["repair_scope"]["deferred"] = {population[2]: "independent prerequisite unavailable"}
        source = "internal/state/credential_inventory.go"
        Path(contract["check"]["source"]).write_text(
            "import json, pathlib, sys\n"
            f"text = pathlib.Path({source!r}).read_text()\n"
            "cases = {'first': 'DD_ONE' in text, 'second': 'DD_TWO' in text, 'existing': 'package ' in text}\n"
            "ok = cases['first']  # deliberately optimistic aggregate\n"
            f"members = {population!r}\n"
            "scope = dict.fromkeys(members, cases['existing'])\n"
            "scope[members[0]] = cases['first']\n"
            "scope[members[1]] = cases['second']\n"
            f"scope[members[2]] = {not staged!r}\n"
            "print(json.dumps(dict(correct=ok, scope_results=scope, case_results=cases, "
            "failure_kind=None if ok else 'oracle')))\n"
            "sys.exit(0 if ok else 1)\n")
        path.write_text(json.dumps(contract))
        self.dry_run_contract(head, path)
        contract = json.loads(path.read_text())
        args = ("freeze", "--baseline", head, "--contract", str(path), "--reason", "one rule")
        path.write_text(json.dumps(dict(contract, repair_group=dict(group, rule="changed"))))
        self.assertIn("repair_group changed", self.run_round(*args).stderr)
        path.write_text(json.dumps(dict(contract, repair_scope=dict(contract["repair_scope"], impact="changed"))))
        self.assertIn("repair_scope changed", self.run_round(*args).stderr)
        path.write_text(json.dumps(contract))
        frozen = self.run_round(*args)
        self.assertEqual(frozen.returncode, 0, frozen.stderr)
        original = (ROOT / source).read_text()
        partial = self.write_repo_diff(source, original + "\n// DD_ONE\n", "partial.go")
        full = self.write_repo_diff(source, original + "\n// DD_ONE DD_TWO\n", "full.go")

        def evaluate(side, diff=None, final=False):
            args = ["evaluate", "--baseline", head, "--side", side]
            if diff:
                args.extend(["--patch", str(diff)])
            if final:
                args.append("--final-retest")
            result = self.run_round(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        for final in (False, True):
            base = evaluate("baseline", final=final)
            if not final:
                self.assertFalse(evaluate("candidate", partial)["correct"])
            candidate = evaluate("candidate", full, final)
            self.assertEqual(base["case_results"], {"first": False, "second": False, "existing": True})
            self.assertTrue(all(candidate["case_results"].values()))
            self.assertNotEqual(candidate["report_digest"],
                                duodiscover_round.report_digest(dict(candidate, case_results={})))
            files = [Path(self.tmp.name) / name for name in ("base.json", "candidate.json")]
            for file, report in zip(files, (base, candidate)):
                file.write_text(json.dumps(report))
            verdict = json.loads(self.run_round("verdict", "--baseline", head, "--baseline-json", str(files[0]),
                                                "--candidate-json", str(files[1])).stdout)
            self.assertEqual(verdict["status"], "SUCCESS" if final else "NOMINATED", verdict)
            if not final:
                self.run_round("open-retest", "--baseline", head)
        if staged:
            path.write_text(json.dumps(self.closeout_payload()))
            refused = self.run_round("closeout", "--baseline", head, "--evidence", str(path))
            self.assertIn("blocked closeout", refused.stderr)
            self.record_closeout(head, status="blocked")
            denied = self.run_round("finish", "--baseline", head, "--outcome", "COMPLETED", "--reason", "group",
                                    "--evidence-tier", "source", "--product-pr", "https://github.com/vanishs/boxweave/pull/123")
            self.assertIn("partial repair scope", denied.stderr)
            stop = ("finish", "--baseline", head, "--outcome", "NO_CHANGE", "--reason", "blocked")
            self.assertIn("retry condition", self.run_round(*stop).stderr)
            receipt = json.loads(self.run_round(*stop, "--retry", "when dependency returns").stdout)["handoff"]
            self.assertFalse(receipt["report"]["confirmed_gain"])
            self.assertEqual(receipt["report"]["repair_result"], "partial")
            self.assertIn(population[2], receipt["scope_remaining"])
            lesson = json.loads(self.run_round("inventory", "--focus").stdout)["recent_lessons"][0]
            self.assertEqual(lesson["scope_remaining_count"], len(receipt["scope_remaining"]))
            self.assertIn(population[2], lesson["scope_remaining_sample"])
            self.assertTrue(receipt["nominated_diff"])
            review = json.loads(self.run_round("self-review", "--round-key", receipt["round_key"]).stdout)
            self.assertIn("repair_population_review", review["maintenance_guides"]["D3"]["notes"])
            return
        self.record_closeout(head)
        finish = self.run_round("finish", "--baseline", head, "--outcome", "COMPLETED", "--reason", "group",
                                "--evidence-tier", "source", "--product-pr", "https://github.com/vanishs/boxweave/pull/123")
        self.assertEqual(finish.returncode, 0, finish.stderr)
        handoff = json.loads(finish.stdout)["handoff"]
        self.assertEqual(handoff["product_evidence"]["repair_group"], group)
        self.assertEqual(handoff["report"]["repair_result"], "scope_closed")
        self.assertFalse(handoff["report"]["prevention_verified"])
        with self.subTest("renamed topic"):
            self.run_round("start", "--baseline", head)
            self.record_opportunity(head, "different title")
            repeated = self.run_round("dry-run", "--baseline", head, "--contract", str(path))
            self.assertIn("repair_scope.revisit_reason", repeated.stderr)
            contract["repair_scope"]["revisit_reason"] = "new client uses both outputs"
            path.write_text(json.dumps(contract))
            self.assertIn(handoff["round_key"], self.dry_run_contract(head, path)["coverage"]["related_rounds"])

    def test_report_discovery_only_is_not_success(self):
        baseline = "report-discover-" + next(tempfile._get_candidate_names())
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover", "--baseline", baseline).stdout)
        self.assertEqual(started["phase"], "DISCOVER")
        report = self.brief_report(baseline)
        self.assertEqual(report["disposition"], "discovery_only")
        self.assertEqual(report["true_evals_used"], 0)
        self.assertIsNone(report["canonical_verdict"])
        self.assertFalse(report["confirmed_gain"])
        self.assertFalse(report["local_patch_confirms_round"])
        self.assertFalse(report["public_fixture_confirms_round"])
        finished = json.loads(self.run_round(
            "finish", "--baseline", baseline, "--outcome", "NO_CHANGE",
            "--reason", "local fixture passed", "--retry", "freeze a tracked oracle").stdout)
        handoff = finished["handoff"]["report"]
        self.assertEqual(handoff["disposition"], "terminal_no_change")
        self.assertEqual(handoff["phase"], "DISCOVER")
        self.assertFalse(handoff["confirmed_gain"])
        retrieved = json.loads(self.run_round("handoff").stdout)
        self.assertEqual(retrieved["report"]["disposition"], "terminal_no_change")
        self.assertEqual(retrieved["outcome"], "NO_CHANGE")

    def test_report_unconfirmed_final_retest_is_pending(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_UNCONFIRMED_RETEST_MARKER", final_retest=True)
        report = self.brief_report(head)
        self.assertEqual(report["disposition"], "unconfirmed_final_retest")
        self.assertEqual(report["phase"], "FINAL_RETEST")
        self.assertFalse(report["canonical_success"])
        self.assertFalse(report["confirmed_gain"])
        self.assertFalse(report["public_fixture_confirms_round"])
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "local fixture passed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("confirmed final candidate", refused.stderr)
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "final retest still unconfirmed",
            "--retry", "replay the nominated diff").stdout)
        self.assertEqual(finished["handoff"]["report"]["disposition"], "terminal_no_change")
        self.assertEqual(finished["handoff"]["report"]["phase"], "FINAL_RETEST")
        self.assertFalse(finished["handoff"]["report"]["confirmed_gain"])

    def test_report_terminal_no_change_after_confirmed_verdict(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_CONFIRMED_NO_PR_MARKER", confirm=True)
        live = self.brief_report(head)
        self.assertEqual(live["disposition"], "pending_evidence")
        self.assertTrue(live["canonical_success"])
        self.assertTrue(live["confirmed_final"])
        self.assertFalse(live["confirmed_gain"])
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "confirmed source repair",
            "--evidence-tier", "source")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Draft PR", refused.stderr)
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "confirmed repair, Draft PR unavailable",
            "--retry", "open a Draft PR for the nominated diff").stdout)
        report = finished["handoff"]["report"]
        self.assertEqual(report["disposition"], "terminal_no_change")
        self.assertTrue(report["canonical_success"])
        self.assertTrue(report["confirmed_final"])
        self.assertFalse(report["confirmed_gain"])
        self.assertEqual(finished["status"], "NO_CHANGE")
        self.assertEqual(
            (ROOT / "internal/state/credential_inventory.go").read_text().count(
                "DUODISCOVER_CONFIRMED_NO_PR_MARKER"),
            0)

    def test_current_handoff_does_not_reuse_history(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        started = self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.assertEqual(started.returncode, 0, started.stderr)
        stale = {"baseline": head, "round_key": "older", "outcome": "COMPLETED",
                 "report": {"confirmed_gain": True}}
        (self.state / "last-handoff.json").write_text(json.dumps(stale))
        self.assertEqual(json.loads(self.run_round("handoff").stdout), stale)
        current = self.run_round("handoff", "--current", "--baseline", head)
        self.assertNotEqual(current.returncode, 0)
        self.assertIn("no matching terminal handoff", current.stderr)

    def test_pending_handoff_is_visible_without_false_repair(self):
        args = ("--baseline", "live-probe")
        self.run_round("start", "--query", "duodiscover duodiscover", *args)
        refused = self.run_round("handoff", "--current", *args)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("bare handoff", refused.stderr)
        self.run_round("finish", *args, "--outcome", "NO_CHANGE", "--reason", "fixture")
        review = json.loads(self.run_round("self-review").stdout)
        self.assertEqual(review["trace_diagnostics"]["failure_count"], 1)
        self.assertNotIn("runner_commands_succeeded", [row["id"] for row in review["findings"]])
        self.assertIn("trace_failure_review", [row["id"] for row in review["findings"]])

    def test_missing_contract_field_dry_run_does_not_propose_oracle_repair(self):
        missing = {"kind": "runner", "step": "dry-run", "exit": 1,
                   "error": "contract missing fields: ['budget']",
                   "input": {"cmd": "dry-run"}}
        accepted = {"kind": "runner", "step": "dry-run", "exit": 0,
                    "input": {"cmd": "dry-run"}}
        self.assertEqual(duodiscover_round.recovered_dry_runs([missing, accepted]), [])
        oracle_fail = dict(missing, error="allowed paths cannot include the evaluator or oracle")
        self.assertEqual(
            duodiscover_round.recovered_dry_runs([oracle_fail, accepted]),
            [{"later_status": "DRY_RUN"}])
        self.assertEqual(
            duodiscover_round.recovered_dry_runs([missing, oracle_fail, accepted]),
            [{"later_status": "DRY_RUN"}])

    def test_baseline_mismatch_inspect_patch_does_not_propose_prefix_repair(self):
        mismatch = {"kind": "runner", "step": "inspect-patch", "exit": 1,
                    "error": duodiscover_round.NO_STARTED_ROUND,
                    "input": {"cmd": "inspect-patch"}}
        accepted = {"kind": "runner", "step": "inspect-patch", "exit": 0,
                    "input": {"cmd": "inspect-patch"}}
        self.assertEqual(duodiscover_round.recovered_inspect_patches([mismatch, accepted]), [])
        apply_fail = dict(mismatch, error="inspect-patch refuses a patch that does not apply")
        self.assertEqual(
            duodiscover_round.recovered_inspect_patches([apply_fail, accepted]),
            [{"later_status": "ACCEPTED"}])
        self.assertEqual(
            duodiscover_round.recovered_inspect_patches([mismatch, apply_fail, accepted]),
            [{"later_status": "ACCEPTED"}])

    def test_pending_handoff_exception_does_not_hide_other_refusals(self):
        from unittest.mock import patch
        event = {"kind": "runner", "step": "handoff", "exit": 1, "input": {"current": True},
                 "error": duodiscover_round.PENDING_HANDOFF}
        for bad in (dict(event, error="no matching terminal handoff for current round"),
                    dict(event, input={}), dict(event, exit=2)):
            with patch.object(duodiscover_round, "load_debug_events", return_value=[event, bad]):
                report = duodiscover_round.evaluate_debug_round({"status": "NO_CHANGE"})
            self.assertIn("runner_commands_succeeded", [gap["name"] for gap in report["gaps"]])

    def test_repeated_delivery_keeps_confirmation_and_requires_revisit_reason(self):
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        started = json.loads(self.run_round("start", "--query", "duodiscover duodiscover",
                                            "--baseline", head).stdout)
        marker = "DUODISCOVER_REPEAT_FIX"
        self.drive_correctness_candidate(head, marker, confirm=True)
        live = json.loads(self.run_round("status", "--baseline", head).stdout)
        key = "b" * 64
        link = "https://github.com/vanishs/boxweave/pull/384"
        previous = dict(live, baseline="previous", round_key=key, status="COMPLETED",
                        opportunity={"chosen": "earlier name"})
        prior = dict(previous, outcome="COMPLETED", product_evidence={"product_pr": link})
        previous["handoff"] = prior
        self.assertIsNone(duodiscover_round.delivered_patch(previous, prior, "a" * 64))
        self.assertIsNone(duodiscover_round.delivered_patch(previous, dict(prior, confirmed_final=False), key))
        (self.state / (key + ".json")).write_text(json.dumps(previous))
        finish = self.run_round("finish", "--baseline", head, "--outcome", "COMPLETED",
                                "--reason", "controlled replay", "--evidence-tier", "source",
                                "--product-pr", link)
        self.assertEqual(finish.returncode, 0, finish.stderr)
        report = json.loads(finish.stdout)["handoff"]["report"]
        self.assertTrue(report["confirmed_gain"])
        self.assertEqual(report["prior_confirmation"]["round_key"], key)
        repeated = json.loads(self.run_round("costs", "--round-key", started["round_key"]).stdout)
        self.assertEqual(repeated["rounds"][0]["quality"], "recheck")
        self.assertEqual(repeated["distinct_confirmed_patches"], 0)
        review = json.loads(self.run_round("self-review", "--round-key", started["round_key"]).stdout)
        self.assertIn("reconfirmed_patch", [row["id"] for row in review["findings"]])
        self.assertIn("reconfirmed_patch", review["maintenance_guides"]["D3"]["notes"])
        view = json.loads(self.run_round("inventory", "--focus").stdout)
        self.assertEqual(view["delivery_review"]["distinct_patches"], 1)
        self.assertEqual(view["delivery_review"]["confirmations"], 2)
        self.run_round("inventory")  # Refresh with the controlled suite fixture before discovery.
        self.run_round("start", "--query", "duodiscover duodiscover", "--baseline", head)
        payload = self.opportunity_payload(live["opportunity"]["chosen"])
        payload["remeasured_remaining_cost"] = True
        path = Path(self.tmp.name) / "revisit.json"
        path.write_text(json.dumps(payload))
        refused = self.run_round("discover", "--baseline", head, "--opportunity", str(path))
        self.assertIn("revisit_reason", refused.stderr)
        from unittest.mock import patch
        with patch.object(duodiscover_round, "last_handoff_payload",
                          return_value=json.loads(finish.stdout)["handoff"]):
            ordinary = duodiscover_round.require_lead_catalog(payload, payload["family"], {"debug": False})
            self.assertIsNone(ordinary["revisit_reason"])
        payload["revisit_reason"] = "verify changed ownership semantics"
        path.write_text(json.dumps(payload))
        result = self.run_round("discover", "--baseline", head, "--opportunity", str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["opportunity"]["revisit_reason"], payload["revisit_reason"])

    def test_brief_transition_preserves_grouped_evidence(self):
        row = measure_transition_output("group", brief=True)
        self.assertTrue(row["confirmed_gain"])
        self.assertEqual(row["true_evals"], 5)
        self.assertLess(row["transition_bytes"], row["saved_record_bytes"] // 2)

    def test_brief_transition_preserves_refusal_and_retry(self):
        row = measure_transition_output("blocked", brief=True)
        self.assertFalse(row["confirmed_gain"])
        self.assertIn(["finish", 1], row["commands"])
        self.assertEqual(row["outcome"], "NO_CHANGE")

    def test_report_genuine_confirmed_success(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_CONFIRMED_SUCCESS_MARKER", confirm=True)
        finished = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "controlled repair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        report = json.loads(finished.stdout)["handoff"]["report"]
        self.assertEqual(report["disposition"], "confirmed_success")
        self.assertTrue(report["confirmed_gain"])
        self.assertTrue(report["canonical_success"])
        self.assertFalse(report["local_patch_confirms_round"])
        brief = self.brief_report(head)
        self.assertEqual(brief["disposition"], "confirmed_success")
        self.assertTrue(brief["confirmed_gain"])
        current = self.run_round("handoff", "--current", "--baseline", head)
        self.assertEqual(current.returncode, 0, current.stderr)
        self.assertEqual(json.loads(current.stdout)["report"], brief)
        skill = (ROOT / SKILL).read_text()
        self.assertIn("does not confirm a round", skill)
        self.assertIn("Claim success only when `report.confirmed_gain` is true.", skill)
        self.assertIn("report.disposition", (ROOT / ".agents/skills/boxweave-duodiscover/references/round-details.md").read_text())

    def test_confirmed_closeout_before_finish_requires_finish(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        verdict = self.drive_correctness_candidate(
            head, "DUODISCOVER_READY_FINISH_MARKER", confirm=True, closeout=False)
        self.assertEqual(verdict["status"], "SUCCESS")
        self.assertEqual(verdict["next_step"]["state"], "unresolved_closeout")
        self.assertEqual(verdict["next_step"]["action"], "closeout")
        guidance = verdict["next_step"]["closeout_inputs"]
        self.assertEqual(guidance["fact"], "controlled report DUODISCOVER_READY_FINISH_MARKER")
        self.assertEqual(guidance["tree"], "confirmed-candidate")
        self.assertEqual(guidance["compared_readers"], ["createNameLineageOK", "issuesRenameChainReaches"])
        self.assertNotIn("agrees", guidance)
        closed = self.record_closeout(head, fact=guidance["fact"])
        self.assertEqual(closed["next_step"]["state"], "ready_for_finish")
        self.assertEqual(closed["next_step"]["action"], "finish")
        brief = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(brief["report"]["disposition"], "pending_evidence")
        self.assertTrue(brief["report"]["canonical_success"])
        self.assertFalse(brief["report"]["confirmed_gain"])
        self.assertEqual(brief["advice"]["action"], "finish")
        self.assertEqual(brief["next_step"]["state"], "ready_for_finish")
        self.assertEqual(brief["next_step"]["action"], "finish")
        self.assertTrue(brief["next_step"]["completed_requires_draft_pr"])
        unavailable = brief["next_step"]["if_draft_pr_unavailable"]
        self.assertEqual(unavailable["outcome"], "NO_CHANGE")
        self.assertTrue(unavailable["preserve_nominated_diff"])
        self.assertTrue(unavailable["do_not_discard_patch"])
        self.assertFalse(unavailable["confirmed_gain"])
        current = self.run_round("handoff", "--current", "--baseline", head)
        self.assertNotEqual(current.returncode, 0)
        self.assertIn("no matching terminal handoff", current.stderr)
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "local confirmation only",
            "--evidence-tier", "source")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Draft PR", refused.stderr)
        refused_unavailable = self.run_round(
            "finish", "--baseline", head, "--outcome", "UNAVAILABLE",
            "--reason", "confirmed repair, Draft PR unavailable",
            "--retry", "open a Draft PR for the nominated diff")
        self.assertNotEqual(refused_unavailable.returncode, 0)
        self.assertIn("UNAVAILABLE cannot finish a confirmed candidate", refused_unavailable.stderr)
        still_open = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(still_open["report"]["disposition"], "pending_evidence")
        self.assertTrue(still_open["report"]["confirmed_final"])
        self.assertEqual(still_open["next_step"]["state"], "ready_for_finish")
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "confirmed repair, Draft PR unavailable",
            "--retry", unavailable["retry"]).stdout)
        self.assertEqual(finished["handoff"]["nominated_diff"], brief["next_step"]["nominated_diff"])
        self.assertEqual(finished["handoff"]["report"]["disposition"], "terminal_no_change")
        self.assertEqual(finished["handoff"]["next_step"]["state"], "finished")
        self.assertFalse(finished["handoff"]["report"]["confirmed_gain"])
        skill = (ROOT / SKILL).read_text()
        self.assertIn("A confirmed candidate cannot finish `UNAVAILABLE`.", skill)

    def test_unresolved_sibling_next_step_is_continue_closure(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_REMAINING_SIBLING_MARKER", confirm=True, closeout=False)
        brief = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(brief["next_step"]["state"], "unresolved_closeout")
        self.assertEqual(brief["next_step"]["action"], "closeout")
        recorded = self.record_closeout(
            head, status="remaining", remaining=["issuesRenameChainReaches"],
            fact="controlled report DUODISCOVER_REMAINING_SIBLING_MARKER")
        self.assertEqual(recorded["next_step"]["state"], "unresolved_closeout")
        self.assertEqual(recorded["next_step"]["action"], "continue_closure")
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "sibling still open", "--retry", "continue closure")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("remaining sibling", refused.stderr)

    def test_blocked_closeout_recommends_no_change_and_refuses_completed(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_BLOCKED_CLOSEOUT_MARKER", confirm=True, closeout=False)
        recorded = self.record_closeout(
            head, status="blocked",
            fact="controlled report DUODISCOVER_BLOCKED_CLOSEOUT_MARKER")
        self.assertEqual(recorded["topic_closeout"]["status"], "blocked")
        self.assertEqual(recorded["topic_closeout"]["stop_reason"],
                         "remaining sibling repair is blocked")
        self.assertEqual(recorded["next_step"]["state"], "blocked_closeout")
        self.assertEqual(recorded["next_step"]["action"], "finish")
        self.assertEqual(recorded["next_step"]["recommended_outcome"], "NO_CHANGE")
        self.assertEqual(recorded["next_step"]["reason"],
                         "remaining sibling repair is blocked")
        self.assertTrue(recorded["next_step"]["preserve_nominated_diff"])
        self.assertFalse(recorded["next_step"]["confirmed_gain"])
        brief = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        full = json.loads(self.run_round("status", "--baseline", head).stdout)
        self.assertEqual(brief["next_step"], recorded["next_step"])
        self.assertEqual(full["next_step"], recorded["next_step"])
        self.assertEqual(brief["report"]["next_step"], brief["next_step"])
        self.assertEqual(brief["report"]["disposition"], "pending_evidence")
        self.assertFalse(brief["report"]["confirmed_gain"])
        self.assertEqual(brief["next_step"]["nominated_diff"],
                         recorded["nominated_diff"])
        current = self.run_round("handoff", "--current", "--baseline", head)
        self.assertNotEqual(current.returncode, 0)
        refused = self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "blocked topic with otherwise complete evidence",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("COMPLETED requires a closed topic closeout", refused.stderr)
        still_open = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(still_open["next_step"]["state"], "blocked_closeout")
        self.assertEqual(still_open["advice"]["recommended_outcome"], "NO_CHANGE")
        self.assertEqual(still_open["advice"]["reason"], still_open["next_step"]["reason"])
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "remaining sibling repair is blocked",
            "--retry", recorded["next_step"]["retry"]).stdout)
        self.assertEqual(finished["status"], "NO_CHANGE")
        self.assertEqual(finished["handoff"]["nominated_diff"],
                         recorded["nominated_diff"])
        self.assertEqual(finished["handoff"]["retry"],
                         recorded["next_step"]["retry"])
        self.assertEqual(finished["handoff"]["topic_closeout"]["status"], "blocked")
        self.assertFalse(finished["handoff"]["report"]["confirmed_gain"])
        retrieved = json.loads(self.run_round(
            "handoff", "--current", "--baseline", head).stdout)
        self.assertEqual(retrieved["nominated_diff"], recorded["nominated_diff"])
        self.assertEqual(retrieved["outcome"], "NO_CHANGE")

    def test_malformed_closeout_cannot_suggest_completion(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_BLOCKED_MALFORMED_MARKER", confirm=True, closeout=False)
        malformed = Path(self.tmp.name) / "malformed-closeout.json"
        payload = self.closeout_payload(
            "closed", fact="controlled report DUODISCOVER_BLOCKED_MALFORMED_MARKER")
        payload["status"] = "unknown"
        malformed.write_text(json.dumps(payload))
        refused_closeout = self.run_round(
            "closeout", "--baseline", head, "--evidence", str(malformed))
        self.assertNotEqual(refused_closeout.returncode, 0)
        self.assertIn("closed, remaining or blocked", refused_closeout.stderr)
        live = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(live["next_step"]["state"], "unresolved_closeout")
        self.assertNotEqual(live["next_step"]["state"], "ready_for_finish")
        held = {
            "status": "STARTED",
            "phase": "FINAL_RETEST",
            "confirmed_final": True,
            "last_verdict": {"status": "SUCCESS", "success": True},
            "nominated_diff": live["next_step"]["nominated_diff"],
            "topic_closeout": {"status": "unknown", "stop_reason": "held-back malformed"},
        }
        held_step = duodiscover_round.round_next_step(held)
        self.assertEqual(held_step["state"], "unresolved_closeout")
        self.assertEqual(held_step["action"], "closeout")
        self.assertNotEqual(held_step.get("recommended_outcome"), "COMPLETED")

    def test_round_key_refuses_citing_a_newer_success(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        first = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        first_key = first["round"]
        self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "first round inspected", "--retry", "start a new round")
        historical = json.loads(self.run_round("handoff").stdout)
        self.assertEqual(historical["round_key"], first_key)
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_NEWER_SUCCESS_MARKER", confirm=True)
        self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "second round confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        latest = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertNotEqual(latest["round"], first_key)
        self.assertEqual(latest["report"]["disposition"], "confirmed_success")
        pinned = self.run_round(
            "status", "--baseline", head, "--brief", "--round-key", first_key)
        self.assertNotEqual(pinned.returncode, 0)
        self.assertIn("round key does not match", pinned.stderr)
        current = self.run_round(
            "handoff", "--current", "--baseline", head, "--round-key", first_key)
        self.assertNotEqual(current.returncode, 0)
        self.assertIn("round key does not match", current.stderr)
        retrieved = json.loads(self.run_round("handoff").stdout)
        self.assertEqual(retrieved["round_key"], latest["round"])
        matched = self.run_round(
            "handoff", "--round-key", latest["round"])
        self.assertEqual(matched.returncode, 0, matched.stderr)
        skill = (ROOT / SKILL).read_text()
        self.assertIn("--round-key", skill)
        details = (ROOT / ".agents/skills/boxweave-duodiscover/references/round-details.md").read_text()
        self.assertIn("--round-key", details)
        self.assertIn("ready_for_finish", details)

    def gain_flags(self, payload):
        report = payload["report"]
        step = payload["next_step"]
        flags = [report["confirmed_gain"], report["next_step"]["confirmed_gain"],
                 step["confirmed_gain"]]
        self.assertTrue(all(type(flag) is bool for flag in flags), flags)
        self.assertEqual(flags[0], flags[1])
        self.assertEqual(flags[1], flags[2])
        return flags[0]

    def test_terminal_gain_flags_require_strict_evidence(self):
        success = {"status": "SUCCESS", "success": True}
        cases = {
            "missing_verdict": ({"status": "COMPLETED", "confirmed_final": True,
                                 "last_verdict": None}, False),
            "confirmed": ({"status": "COMPLETED", "confirmed_final": True,
                           "last_verdict": success}, True),
            "contradictory_verdict": ({"status": "COMPLETED", "confirmed_final": True,
                                       "last_verdict": dict(success, success=False)}, False),
            "wrong_status": ({"status": "COMPLETED", "confirmed_final": True,
                              "last_verdict": dict(success, status="NO_CHANGE")}, False),
            "malformed_flag": ({"status": "COMPLETED", "confirmed_final": "false",
                                "last_verdict": success}, False),
            "local_only": ({"status": "NO_CHANGE", "confirmed_final": True,
                            "last_verdict": success}, False),
            "failed": ({"status": "FAILED", "confirmed_final": False,
                        "last_verdict": None}, False),
        }
        for name, (record, expected) in cases.items():
            report = duodiscover_round.canonical_round_report(record)
            step = duodiscover_round.round_next_step(record)
            flags = [report["confirmed_gain"], report["next_step"]["confirmed_gain"],
                     step["confirmed_gain"]]
            self.assertEqual(flags, [expected] * 3, name)
            self.assertTrue(all(type(flag) is bool for flag in flags), name)
            scorecard = duodiscover_round.evaluate_method_scorecard(
                dict(record, evaluations=[]), [])
            row = next(item for item in scorecard["items"]
                       if item["name"] == "confirmation_uses_true_evaluation")
            if record["status"] != "COMPLETED":
                self.assertEqual(row["status"], "not_applicable", name)
            else:
                self.assertEqual(row["status"], "met" if expected else "missing", name)

    def test_live_malformed_confirmation_is_held_back(self):
        success = {"status": "SUCCESS", "success": True}
        live = {
            "status": "STARTED",
            "phase": "FINAL_RETEST",
            "confirmed_final": "false",
            "last_verdict": success,
            "topic_closeout": {"status": "closed"},
        }
        report = duodiscover_round.canonical_round_report(live)
        step = duodiscover_round.round_next_step(live)
        self.assertFalse(report["confirmed_final"])
        self.assertFalse(report["confirmed_gain"])
        self.assertEqual(report["disposition"], "unconfirmed_final_retest")
        self.assertNotEqual(step["state"], "ready_for_finish")
        self.assertNotEqual(step.get("action"), "finish")
        missing = dict(live, confirmed_final=True, last_verdict=None)
        missing_step = duodiscover_round.round_next_step(missing)
        self.assertNotEqual(missing_step["state"], "ready_for_finish")
        confirmed = dict(live, confirmed_final=True)
        self.assertEqual(duodiscover_round.round_next_step(confirmed)["state"],
                         "ready_for_finish")

    def test_status_handoff_finish_keep_three_gain_flags(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_GAIN_FLAGS_PENDING_MARKER", confirm=True, closeout=False)
        pending = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(pending["report"]["disposition"], "pending_evidence")
        self.assertTrue(pending["report"]["canonical_success"])
        self.assertTrue(pending["report"]["confirmed_final"])
        self.assertFalse(pending["report"]["confirmed_gain"])
        self.assertEqual(pending["next_step"]["state"], "unresolved_closeout")
        self.assertNotIn("confirmed_gain", pending["next_step"])
        self.record_closeout(head, fact="controlled report DUODISCOVER_GAIN_FLAGS_PENDING_MARKER")
        ready = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertEqual(ready["next_step"]["state"], "ready_for_finish")
        self.assertFalse(ready["report"]["confirmed_gain"])
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "controlled repair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0").stdout)
        self.assertTrue(self.gain_flags(finished["handoff"]))
        brief = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertTrue(self.gain_flags(brief))
        current = json.loads(self.run_round(
            "handoff", "--current", "--baseline", head).stdout)
        self.assertTrue(self.gain_flags(current))
        stored = json.loads(self.run_round("handoff").stdout)
        self.assertTrue(self.gain_flags(stored))
        self.assertEqual(stored["report"], brief["report"])

        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_GAIN_FLAGS_NO_CHANGE_MARKER", confirm=True)
        no_change = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "NO_CHANGE",
            "--reason", "confirmed repair, Draft PR unavailable",
            "--retry", "open a Draft PR for the nominated diff").stdout)
        self.assertFalse(self.gain_flags(no_change["handoff"]))
        self.assertEqual(no_change["handoff"]["report"]["disposition"], "terminal_no_change")
        current = json.loads(self.run_round(
            "handoff", "--current", "--baseline", head).stdout)
        self.assertFalse(self.gain_flags(current))

    def test_old_completed_receipt_still_reports_gain(self):
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        self.run_round("start", "--query", "DuoDiscover", "--baseline", head)
        self.drive_correctness_candidate(
            head, "DUODISCOVER_OLD_RECEIPT_MARKER", confirm=True)
        finished = json.loads(self.run_round(
            "finish", "--baseline", head, "--outcome", "COMPLETED",
            "--reason", "controlled repair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0").stdout)
        receipt = finished["handoff"]
        self.assertIs(receipt["confirmed_final"], True)
        self.assertTrue(self.gain_flags(receipt))
        path = self.state / "last-handoff.json"
        stored = json.loads(path.read_text())
        stored["next_step"]["confirmed_gain"] = False
        stored["report"]["confirmed_gain"] = False
        stored["report"]["next_step"]["confirmed_gain"] = False
        path.write_text(json.dumps(stored, indent=2) + "\n")
        historical = json.loads(self.run_round("handoff").stdout)
        self.assertFalse(historical["report"]["confirmed_gain"])
        current = json.loads(self.run_round(
            "handoff", "--current", "--baseline", head).stdout)
        self.assertTrue(self.gain_flags(current))
        brief = json.loads(self.run_round(
            "status", "--baseline", head, "--brief").stdout)
        self.assertTrue(self.gain_flags(brief))

    def test_self_review_scorecard_requires_strict_confirmation(self):
        baseline = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        started = json.loads(self.run_round(
            "start", "--query", "DuoDiscover DuoDiscover", "--baseline", baseline).stdout)
        self.drive_correctness_candidate(
            baseline, "DUODISCOVER_SELF_REVIEW_GAIN_MARKER", confirm=True)
        finished = self.run_round(
            "finish", "--baseline", baseline, "--outcome", "COMPLETED",
            "--reason", "controlled repair confirmed",
            "--evidence-tier", "source",
            "--product-pr", "https://github.com/vanishs/boxweave/pull/0")
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        review = json.loads(self.run_round("self-review").stdout)
        statuses = {row["name"]: row["status"]
                    for row in review["method_scorecard"]["items"]}
        self.assertEqual(statuses["confirmation_uses_true_evaluation"], "met")
        record_path = self.state / (started["round_key"] + ".json")
        record = json.loads(record_path.read_text())
        record["confirmed_final"] = "false"
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        held = json.loads(self.run_round("self-review").stdout)
        held_statuses = {row["name"]: row["status"]
                         for row in held["method_scorecard"]["items"]}
        self.assertEqual(held_statuses["confirmation_uses_true_evaluation"], "missing")
        brief = json.loads(self.run_round(
            "status", "--baseline", baseline, "--brief").stdout)
        self.assertFalse(self.gain_flags(brief))

    def _init_replay_repo(self, base_runner, candidate_runner):
        folder = Path(tempfile.mkdtemp(prefix="duo-replay-repo-"))
        self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
        runner = folder / ".agents/skills/boxweave-duodiscover/scripts/round.py"
        driver = folder / ".agents/skills/boxweave-duodiscover/scripts/matched_replay.py"
        runner.parent.mkdir(parents=True)
        env = dict(os.environ, GIT_AUTHOR_NAME="replay", GIT_AUTHOR_EMAIL="replay@example.test",
                   GIT_COMMITTER_NAME="replay", GIT_COMMITTER_EMAIL="replay@example.test")
        subprocess.check_call(["git", "init", "-b", "main"], cwd=folder,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call(["git", "config", "user.name", "replay"], cwd=folder)
        subprocess.check_call(["git", "config", "user.email", "replay@example.test"], cwd=folder)
        runner.write_text(base_runner)
        subprocess.check_call(["git", "add", "."], cwd=folder)
        subprocess.check_call(["git", "commit", "-m", "base"], cwd=folder, env=env,
                              stdout=subprocess.DEVNULL)
        base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        runner.write_text(candidate_runner)
        driver.write_bytes((ROOT / ".agents/skills/boxweave-duodiscover/scripts/matched_replay.py").read_bytes())
        subprocess.check_call(["git", "add", "."], cwd=folder)
        subprocess.check_call(["git", "commit", "-m", "candidate"], cwd=folder, env=env,
                              stdout=subprocess.DEVNULL)
        candidate = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        return folder, driver, base, candidate

    def _run_replay(self, folder, driver, base, candidate, suite=None):
        command = [sys.executable, str(driver), base, candidate]
        if suite:
            command.extend(["--suite", suite])
        return subprocess.run(command, cwd=folder, capture_output=True, text=True)

    def test_matched_replay_driver_fixed_tie_and_regression(self):
        current = (ROOT / ".agents/skills/boxweave-duodiscover/scripts/round.py").read_text()
        # Model the old truthiness bug without requiring PR history in a shallow checkout.
        old = current + """
def round_gain_confirmed(record):
    return record.get("status") == "COMPLETED" and bool(record.get("confirmed_final"))
"""
        live_state = ROOT / ".tmp" / "duodiscover"
        before = live_state.exists() and hashlib.sha256(
            b"".join(sorted(p.read_bytes() for p in live_state.rglob("*") if p.is_file()))
        ).hexdigest()
        folder, driver, base, candidate = self._init_replay_repo(old, current)
        marker = folder / ".tmp" / "duodiscover"
        marker.mkdir(parents=True)
        (marker / "live.json").write_text("live-round-state\n")
        fixed = self._run_replay(folder, driver, base, candidate)
        self.assertEqual(fixed.returncode, 0, fixed.stdout + fixed.stderr)
        payload = json.loads(fixed.stdout)
        self.assertEqual(payload["outcomes"]["confirmed"], "preserved")
        self.assertEqual(payload["outcomes"]["missing_verdict"], "fixed")
        self.assertEqual(payload["outcomes"]["malformed_flag"], "fixed")
        self.assertTrue(payload["candidate_matches_checkout"])
        self.assertEqual(payload["candidate"]["commit"], candidate)
        self.assertEqual(
            payload["driver_sha256"],
            hashlib.sha256(driver.read_bytes()).hexdigest())
        self.assertEqual((marker / "live.json").read_text(), "live-round-state\n")
        tie_folder, tie_driver, tie_base, tie_candidate = self._init_replay_repo(
            current, current)
        tied = self._run_replay(tie_folder, tie_driver, tie_base, tie_candidate)
        self.assertEqual(tied.returncode, 0, tied.stdout + tied.stderr)
        tied_payload = json.loads(tied.stdout)
        self.assertTrue(all(value == "preserved" for value in tied_payload["outcomes"].values()))
        mismatch = self._run_replay(folder, driver, candidate, base)
        self.assertEqual(mismatch.returncode, 2, mismatch.stdout + mismatch.stderr)
        folder, driver, base, candidate = self._init_replay_repo(current, old)
        regressed = self._run_replay(folder, driver, base, candidate)
        self.assertEqual(regressed.returncode, 1, regressed.stdout + regressed.stderr)
        self.assertIn("regressed", json.loads(regressed.stdout)["outcomes"].values())
        missing = self._run_replay(folder, driver, "missing-revision", candidate)
        self.assertEqual(missing.returncode, 2, missing.stdout + missing.stderr)
        identical = self._run_replay(folder, driver, candidate, candidate)
        self.assertEqual(identical.returncode, 2, identical.stdout + identical.stderr)
        broken = folder / ".agents/skills/boxweave-duodiscover/scripts/round.py"
        broken.write_text("def canonical_round_report(record):\n    return {}\n")
        subprocess.check_call(["git", "add", "."], cwd=folder)
        subprocess.check_call(
            ["git", "-c", "user.name=replay", "-c", "user.email=replay@example.test",
             "commit", "-m", "broken"],
            cwd=folder, stdout=subprocess.DEVNULL)
        broken_head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        incompatible = self._run_replay(folder, driver, candidate, broken_head)
        self.assertEqual(incompatible.returncode, 2, incompatible.stdout + incompatible.stderr)
        after = live_state.exists() and hashlib.sha256(
            b"".join(sorted(p.read_bytes() for p in live_state.rglob("*") if p.is_file()))
        ).hexdigest()
        self.assertEqual(before, after)
        default = self._run_replay(tie_folder, tie_driver, tie_base, tie_candidate)
        explicit = self._run_replay(
            tie_folder, tie_driver, tie_base, tie_candidate, suite="terminal")
        self.assertEqual(default.returncode, 0, default.stdout + default.stderr)
        default_payload = json.loads(default.stdout)
        explicit_payload = json.loads(explicit.stdout)
        self.assertEqual(default_payload["suite"], "terminal")
        self.assertEqual(default_payload["scope"], "terminal_reporting_only")
        self.assertEqual(default_payload["candidate"]["rows"],
                         explicit_payload["candidate"]["rows"])

    def test_external_termination_cleans_up_live_check(self):
        import time
        marker = Path(self.tmp.name) / "late"
        ready = marker.with_name("ready")
        child = ("from pathlib import Path;import time;"
                 f"Path({str(ready)!r}).touch();time.sleep(1);Path({str(marker)!r}).touch()")
        wrapper = ("import sys;sys.path.insert(0,sys.argv[1]);import round as runner;"
                   "runner.run_inventory_command([sys.executable,'-c',sys.argv[2]],10)")
        with subprocess.Popen([sys.executable, "-c", wrapper, str(ROUND.parent), child]) as proc:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            proc.terminate()
            self.assertNotEqual(proc.wait(timeout=3), 0)
        time.sleep(1.1)
        self.assertFalse(marker.exists())

    def test_inventory_outcomes_are_separate_from_runner_exit(self):
        r = duodiscover_round
        suite = {"state": "FAILED", "runs": [{"exit": 124, "tail": "private output"},
                 {"exit": 1}, {"exit": None, "blocked": "inventory_deadline"}]}
        event = {"kind": "runner", "step": "inventory", "exit": 0,
                 "output": {"defect_survey": {"source_tests": suite}}}
        result = r.trace_diagnostics({}, [event])
        self.assertEqual(result["failure_count"], 0)
        self.assertEqual(result["inventory_failures"],
                         [{"failed": 1, "timed_out": 1, "not_started": 1}])
        self.assertNotIn("private output", str(result))
        suite["state"] = "PASSED"
        self.assertFalse(r.trace_diagnostics({}, [event]).get("inventory_failures"))

    def test_timeout_stops_nested_inventory_writer(self):
        import time
        marker = Path(self.tmp.name) / "late"
        child = f"import time,pathlib;time.sleep(.8);pathlib.Path({str(marker)!r}).touch()"
        parent = ("import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',"
                  + repr(child) + "]);print('spawned',flush=True);time.sleep(10)")
        row = duodiscover_round.run_inventory_command([sys.executable, "-c", parent], .5)
        self.assertEqual(row["exit"], 124)
        self.assertIn("spawned", row["tail"])
        time.sleep(.9)
        self.assertFalse(marker.exists())

    def test_check_output_requires_object_across_evaluators(self):
        for raw in ("[]", "null", "false", "1", "invalid"):
            proc = subprocess.CompletedProcess([], 0, stdout=raw, stderr="")
            result = duodiscover_round.evaluation_object(proc)
            self.assertFalse(result["correct"])
            self.assertEqual(result["failure_kind"], "harness")

    def test_costs_include_unsuccessful_rounds_and_deduplicate(self):
        self.state.mkdir()
        keys = [char * 64 for char in "abcd"]
        args = ["costs"]
        usage = []
        for i, key in enumerate(keys):
            row = dict(round_key=key, baseline="head", status="NO_CHANGE" if i == 1 else "COMPLETED",
                       started_at=1, finished_at=9, nominated_diff="9" * 64, confirmed_final=True,
                       last_verdict=dict(status="SUCCESS", success=True),
                       topic_closeout=dict(status="closed", remaining=[]))
            if i == 3:
                row.update(nominated_diff="8" * 64, prior_confirmation={"round_key": "0" * 64})
            row["handoff"] = dict(row, outcome=row["status"],
                                  product_evidence={"product_pr": "https://github.com/vanishs/boxweave/pull/1"})
            (self.state / (key + ".json")).write_text(json.dumps(row))
            args.extend(["--round-key", key])
            usage.append(dict(scope="whole_round", round_key=key, baseline="head", tokens=10 + i))
        counters = Path(self.tmp.name) / "usage.json"
        counters.write_text(json.dumps(usage))
        result = self.run_round(*args, "--usage", str(counters))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([r["quality"] for r in data["rounds"]],
                         ["confirmed_delivery", "terminal_no_change", "recheck", "recheck"])
        self.assertEqual(data["distinct_confirmed_patches"], 1)
        self.assertEqual(data["usage_per_confirmed_patch"]["tokens"], 46)
        self.assertEqual(data["recheck_usage"]["tokens"], 25)
        self.assertEqual(data["sum_round_seconds"], 32)
        self.assertEqual(data["missing_rounds"]["tokens"], 0)
        self.assertIsNone(data["reported_usage"]["billed_usd_micros"])
        self.assertFalse(data["savings_proven"])
        counters.write_text(json.dumps(usage[:-1]))
        partial = json.loads(self.run_round(*args, "--usage", str(counters)).stdout)
        self.assertIsNone(partial["reported_usage"]["tokens"])
        self.assertEqual(partial["missing_rounds"]["tokens"], 1)
        self.assertIsNone(partial["recheck_usage"]["tokens"])
        self.assertNotEqual(self.run_round(*args, "--round-key", keys[0]).returncode, 0)
        for change in (dict(baseline="stale"), dict(scope="one_step"), dict(tokens=True),
                       dict(tokens=-1), dict(raw_prompt="forbidden")):
            counters.write_text(json.dumps([dict(usage[0], **change)]))
            self.assertNotEqual(self.run_round(*args, "--usage", str(counters)).returncode, 0)

    def test_costs_pin_entry_and_no_change_without_false_savings(self):
        first = json.loads(self.run_round("begin", "--query", "DuoDiscover").stdout)
        key = first["round_key"]
        self.assertNotEqual(self.run_round("costs", "--round-key", key).returncode, 0)
        self.run_round("begin", "--query", "DuoDiscover")
        result = self.run_round("finish", "--outcome", "NO_CHANGE", "--reason", "fixture", "--retry", "new lead")
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)["handoff"]["report"]["costs"]
        self.assertEqual(receipt["entry"]["calls"], 2)
        self.assertEqual(receipt["entry"]["resumes"], 1)
        self.assertGreater(receipt["entry"]["stdout_bytes"], 0)
        data = json.loads(self.run_round("costs", "--round-key", key).stdout)
        self.assertEqual(data["rounds"][0]["costs"], receipt)
        self.assertEqual(data["distinct_confirmed_patches"], 0)
        self.assertTrue(all(v is None for v in data["usage_per_confirmed_patch"].values()))
        self.assertIsNone(data["rounds"][0]["usage"])

    def test_costs_keep_unusable_and_untimed_after_restart(self):
        r = duodiscover_round
        row = dict(meter={"true_started": 3}, check_restarts=[{"true_evals_used": 1}],
                   true_evals_used=1, started_at=1, finished_at=12)
        r.note_true_evaluation(row, 500, usable=False)
        r.archive_measurement_cost(row)
        for key in r.CLOSURE_RESET_KEYS:
            row.pop(key, None)
        r.note_true_evaluation(row, 100)
        receipt = r.cost_receipt(row)
        self.assertEqual(receipt["timed_true"], dict(calls=2, ns=600))
        self.assertEqual(receipt["unusable_true"], dict(calls=1, ns=500))
        self.assertEqual(receipt["untimed_true"], 1)
        self.assertEqual(receipt["true_slots"], 2)
        self.assertEqual(receipt["elapsed_seconds"], 11)
        self.assertIsNone(r.cost_receipt({})["unusable_proxy"])

    def test_restart_archives_cost_but_discards_calibration(self):
        r = duodiscover_round
        record = {"true_cost": {"calls": 1, "ns": 200}, "usable_true_cost": {"calls": 1, "ns": 200},
                  "yardstick": {"cost": {"calls": 2, "ns": 100}}}
        r.archive_measurement_cost(record, proxy_only=True)
        record["yardstick"] = {"cost": {"calls": 1, "ns": 20}}
        r.archive_measurement_cost(record)
        for key in r.CLOSURE_RESET_KEYS:
            record.pop(key, None)
        self.assertNotIn("usable_true_cost", record)
        r.note_true_evaluation(record, 30)
        self.assertEqual(r.round_cost(record, "true_cost"), {"calls": 2, "ns": 230})
        self.assertEqual(r.round_cost(record, "proxy_cost"), {"calls": 3, "ns": 120})
        self.assertEqual(record["usable_true_cost"]["ns"], 30)

    def test_starting_retest_drops_stale_confirmation_before_program_runs(self):
        from unittest.mock import patch
        import time
        r = duodiscover_round
        record = dict(started_at=int(time.time()), phase="FINAL_RETEST", confirmed_final=True,
                      candidate_success="prior", harness_digest=r.harness_digest(), last_true_eval_ns=30,
                      cost_ratio=3, yardstick={"status": "validated", "cost_ratio": 3})
        task = dict(budget=dict(wall_clock_seconds=30, true_evals=5, reserve_final_retests=2))
        with patch.object(r, "save_record"):
            r.consume_eval(record, task, final_retest=True)
        self.assertNotIn("confirmed_final", record)
        self.assertNotIn("candidate_success", record)
        self.assertNotIn("cost_ratio", record)
        self.assertEqual(record["yardstick"]["status"], "recheck")

    def test_failed_measurement_is_cost_not_speedup(self):
        runner = duodiscover_round
        record = {"yardstick": {"status": "validated", "last_elapsed_ns": 10}}
        runner.note_true_evaluation(record, 100)
        self.assertEqual(record["cost_ratio"], 10)
        runner.note_true_evaluation(record, 200, usable=False)
        self.assertNotIn("cost_ratio", record)
        self.assertNotIn("cost_ratio", record["yardstick"])
        self.assertEqual(record["true_cost"], {"calls": 2, "ns": 300})
        self.assertEqual(record["usable_true_cost"], {"calls": 1, "ns": 100})
        self.assertEqual(record["yardstick"]["status"], "recheck")
        self.assertIsNone(runner.update_cost_ratio(record))

    def test_inventory_shared_deadline_preserves_partial_results(self):
        from unittest.mock import patch
        runner = duodiscover_round
        with patch.dict(os.environ, DUODISCOVER_INVENTORY_SKIP_TESTS="0", DUODISCOVER_INVENTORY_SECONDS="9"), \
                patch.object(runner, "inventory_python_commands", return_value=[["first"], ["last"]]), \
                patch.object(runner.time, "monotonic", side_effect=[0, 0, 7, 10]), \
                patch.object(runner, "run_inventory_command", side_effect=[{"exit": 0}, {"exit": 124}]) as run:
            result = runner.run_inventory_source_tests()
        self.assertEqual([call.args[1] for call in run.call_args_list], [9, 2])
        self.assertEqual([r["exit"] for r in result["runs"]], [0, 124, None])
        self.assertEqual(result["runs"][-1]["blocked"], "inventory_deadline")
        self.assertEqual(result["state"], "FAILED")

    def test_inventory_rechecks_current_suite_and_walks_history_once(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        runner = duodiscover_round
        with patch.object(runner, "STATE_DIR", self.state), patch.object(runner, "recent_product_walk",
                return_value=([], ["internal/gone.go"])) as walk, patch.object(
                runner, "inventory_python_commands", return_value=[]), patch.object(
                runner, "run_inventory_command", side_effect=[{"exit": 0}, {"exit": 1}]) as run, patch.dict(
                os.environ, {"DUODISCOVER_INVENTORY_SKIP_TESTS": "0"}):
            for expected in ("PASSED", "FAILED"):
                stream = StringIO()
                with redirect_stdout(stream):
                    runner.cmd_inventory(argparse.Namespace(focus=False, signals=None))
                result = json.loads(stream.getvalue())
                self.assertEqual(result["removed"], ["internal/gone.go"])
                self.assertEqual(result["defect_survey"]["source_tests"]["state"], expected)
            self.assertEqual(walk.call_count, 2)
            self.assertEqual(run.call_count, 2)

    def test_inventory_rejects_bad_signals_before_suite_and_keeps_previous_evidence(self):
        from unittest.mock import patch
        runner = duodiscover_round
        self.state.mkdir(exist_ok=True)
        receipt = self.state / "last-inventory.json"
        receipt.write_text("previous")
        signals = self.state / "signals.json"
        signals.write_text('{"sha":"stale","counts":[]}')
        with patch.object(runner, "STATE_DIR", self.state), patch.object(runner, "run_inventory_source_tests") as run:
            with self.assertRaisesRegex(SystemExit, "invalid aggregate"):
                runner.cmd_inventory(argparse.Namespace(focus=False, signals=str(signals)))
            run.assert_not_called()
        self.assertEqual(receipt.read_text(), "previous")

    def test_inventory_rotates_only_a_redundant_unsignaled_cutoff(self):
        runner = duodiscover_round
        recent = [f"internal/api/{i}.go" for i in range(4)]
        alternate = "internal/queue/item.go"
        tree = dict.fromkeys(recent + [alternate], "new")
        history = [{"checked_blobs": ["bad"]}, {"checked_blobs": {alternate: "new"}}]
        survey = {"recent_product_files": recent, "mcp_tools": []}
        for lessons, expected in (([], alternate), (history, recent[-1])):
            hints = runner.exploration_hints(tree, recent, lessons)
            ranked = runner.ranked_opportunities(None, "fixture", tree, survey, hints)
            view = runner.focused_opportunities(ranked)
            self.assertEqual([row["source"] for row in view], recent[:3] + [expected])
            self.assertEqual([row["source"] for row in ranked], recent + [alternate])
            if not lessons:
                self.assertEqual(view[-1]["displaced_source"], recent[-1])
            ranked[0]["signals"] = [{"event": "wrong_result"}]
            mixed = runner.focused_opportunities(ranked)
            self.assertEqual(mixed[:3], ranked[:3])
            self.assertEqual(mixed[-1]["source"], expected)
            self.assertEqual(runner.after_disproof(mixed), None if lessons else
                             {"source": alternate, "reason": "different_directory"})

    def test_after_disproof_keeps_evidence_and_avoids_stale_fallback(self):
        probe = duodiscover_round.after_disproof
        first = dict(source="internal/a/x.go", signals=[], last_inspection="unrecorded")
        other = dict(first, source="internal/b/z.go")
        near = dict(first, source="internal/a/y.go")
        for rows in ([], [first], [first, near], [first, dict(other, last_inspection="unchanged")]):
            self.assertIsNone(probe(rows))
        for row, reason in ((dict(near, signals=[{"event": "failure"}]), "next_observation"),
                            (dict(near, last_inspection="changed"), "changed_source")):
            self.assertEqual(probe([first, row, other]), {"source": near["source"], "reason": reason})

    def test_maintenance_guides_distinguish_notes_and_keep_calibration_private(self):
        runner = duodiscover_round
        keys = ["tests_only_none_found", "agent_lead_catalog", "reconfirmed_patch", "verdict_evidence_complete",
                "method_cost_ratio", "agent_source_ci_inspection_evidence", "method_fidelity_thresholds"]
        findings = [{"id": key, "apply": i != 2} for i, key in enumerate(keys)]
        routes = runner.maintenance_guides(findings)
        self.assertEqual(set(routes), {f"D{i}" for i in range(1, 8)})
        self.assertEqual(routes["D3"]["proposals"], [])
        self.assertEqual(routes["D3"]["notes"], ["reconfirmed_patch"])
        self.assertEqual(runner.maintenance_guides([]), {})
        for dim, row in routes.items():
            guide = (ROOT / SKILL).parent / row["guide"]
            self.assertTrue(guide.read_text().startswith("# " + dim + " "))
            self.assertIn("(" + guide.name + ")", (guide.parent / "improvement.md").read_text())

    def test_focused_signals_preserve_full_evidence_and_reject_stale_input(self):
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                       text=True).strip()
        tree = duodiscover_round.product_tree(head)
        paths = sorted(p for p in tree if p.startswith("internal/state/")
                       and p.endswith(".go") and not p.endswith("_test.go"))[:4]
        other = "internal/diagnostic/native.go"
        counts = [dict(source=p, tool=None, event="failure", hits=10, total=100) for p in paths]
        counts.append(dict(source=other, tool=None, event="failure", hits=5, total=10))
        signals = Path(self.tmp.name) / "counts.json"
        signals.write_text(json.dumps(dict(sha=head, counts=counts)))
        result = self.run_round("inventory", "--focus", "--signals", str(signals))
        self.assertEqual(result.returncode, 0, result.stderr)
        view = json.loads(result.stdout)
        full = json.loads(Path(view["details"]).read_text())["output"]["ranked"]
        self.assertEqual(view["ranked"][:3], full[:3])
        self.assertEqual(view["ranked"][3]["source"], other)
        self.assertEqual(view["ranked"][3]["displaced_source"], full[3]["source"])
        self.assertEqual(full[4]["source"], other)
        self.assertNotIn("focus_reason", full[4])
        self.assertEqual(json.loads(Path(view["details"]).read_text())["output"]["shortlist"], view["ranked"])
        wide = json.loads(self.run_round("inventory", "--signals", str(signals)).stdout)
        self.assertEqual(wide["shortlist"], view["ranked"])
        self.assertEqual(wide["after_disproof"], view["after_disproof"])
        self.assertEqual(view["after_disproof"]["source"], full[1]["source"])
        self.assertEqual(wide["ranked"], full)
        signals.write_text(json.dumps(dict(sha="0" * 40, counts=counts)))
        stale = self.run_round("inventory", "--focus", "--signals", str(signals))
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("invalid aggregate signals", stale.stderr)
        self.assertEqual(json.loads(Path(view["details"]).read_text())["output"]["ranked"], full)

    def test_focus_diversifies_without_mutating_rank_or_weakening_history(self):
        def lead(path, previous="unrecorded", hits=10):
            return dict(source=path, last_inspection=previous,
                        signals=[dict(event="failure", hits=hits, total=20), dict(event="retry")])

        cluster = [lead("internal/core/" + name + ".go") for name in "abcd"]
        other = lead("internal/network/read.go", hits=8)
        other["signals"][0]["total"] = 10
        stale = lead("internal/old/read.go", "unchanged", 9)
        stale["signals"][0]["total"] = 10
        dominated = lead("internal/low/read.go", hits=9)
        self.assertEqual(duodiscover_round.focused_opportunities(cluster + [dominated])[-1]["source"],
                         cluster[-1]["source"])
        ranked = cluster + [stale, other]
        before = json.dumps(ranked)
        focus = duodiscover_round.focused_opportunities
        view = focus(ranked)
        self.assertEqual([x["source"] for x in view],
                         [x["source"] for x in cluster[:3] + [other]])
        self.assertEqual(view[-1]["displaced_source"], cluster[-1]["source"])
        self.assertEqual(len(view[-1]["signals"]), 1)
        self.assertEqual(json.dumps(ranked), before)
        cluster[-1]["last_inspection"] = "changed"
        self.assertEqual(focus(ranked)[-1]["source"], cluster[-1]["source"])
        for row in ranked:
            row["signals"] = []
        self.assertEqual(focus(ranked), cluster)
        self.assertEqual(focus([]), [])

    def test_matched_replay_discovery_order_and_controls(self):
        current = ROUND.read_text()
        old = current + """
_rank = ranked_opportunities


def ranked_opportunities(*args):
    rows = _rank(*args)
    if len(rows) == 5 and all(row["signals"] and row["signals"][0]["event"] == "retry" for row in rows):
        return rows[::-1]
    return rows
"""
        folder, driver, base, candidate = self._init_replay_repo(old, current)
        replay = self._run_replay(folder, driver, base, candidate, suite="discovery")
        self.assertEqual(replay.returncode, 0, replay.stdout + replay.stderr)
        payload = json.loads(replay.stdout)
        self.assertEqual(payload["outcomes"]["reverse"], "fixed")
        self.assertEqual(payload["outcomes"]["rare_wrong_result"], "preserved")
        rows = payload["candidate"]["rows"]
        self.assertEqual(rows["forward"], rows["reverse"])
        self.assertEqual(rows["tool_tie"], ["internal/a.go@a"])
        self.assertEqual(rows["rate"][0], "internal/b.go")

    def test_matched_replay_closeout_suite_and_shallow_history(self):
        current = (ROOT / ".agents/skills/boxweave-duodiscover/scripts/round.py").read_text()
        old = current + """
_original_step = round_next_step


def round_next_step(record):
    step = _original_step(record)
    if record.get("topic_closeout", {}).get("status") in {"blocked", "unknown"}:
        step.update(state="ready_for_finish", action="finish")
        step.pop("recommended_outcome", None)
    return step
"""
        folder, driver, base, candidate = self._init_replay_repo(old, current)
        closeout = self._run_replay(folder, driver, base, candidate, suite="closeout")
        self.assertEqual(closeout.returncode, 0, closeout.stdout + closeout.stderr)
        payload = json.loads(closeout.stdout)
        self.assertEqual(payload["suite"], "closeout")
        self.assertEqual(payload["outcomes"]["blocked"], "fixed")
        self.assertEqual(payload["outcomes"]["unknown_status"], "fixed")
        self.assertEqual(payload["outcomes"]["closed"], "preserved")
        self.assertEqual(payload["outcomes"]["open_sibling"], "preserved")
        self.assertEqual(payload["candidate"]["rows"]["blocked"][0], "blocked_closeout")
        self.assertEqual(payload["candidate"]["rows"]["blocked"][2], "NO_CHANGE")
        self.assertEqual(payload["base"]["rows"]["blocked"][0], "ready_for_finish")
        terminal = self._run_replay(folder, driver, base, candidate, suite="terminal")
        self.assertEqual(terminal.returncode, 0, terminal.stdout + terminal.stderr)
        self.assertTrue(all(value == "preserved"
                            for value in json.loads(terminal.stdout)["outcomes"].values()))
        reversed_folder, reversed_driver, reversed_base, reversed_candidate = (
            self._init_replay_repo(current, old))
        reversed_run = self._run_replay(
            reversed_folder, reversed_driver, reversed_base, reversed_candidate,
            suite="closeout")
        self.assertEqual(reversed_run.returncode, 1, reversed_run.stdout + reversed_run.stderr)
        self.assertIn("regressed", json.loads(reversed_run.stdout)["outcomes"].values())
        shallow = Path(tempfile.mkdtemp(prefix="duo-replay-shallow-"))
        self.addCleanup(lambda: shutil.rmtree(shallow, ignore_errors=True))
        subprocess.check_call(
            ["git", "clone", "--no-local", "--depth", "1", str(folder), str(shallow)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shallow_driver = shallow / ".agents/skills/boxweave-duodiscover/scripts/matched_replay.py"
        missing_history = subprocess.run(
            [sys.executable, str(shallow_driver), base, candidate, "--suite", "closeout"],
            cwd=shallow, capture_output=True, text=True)
        self.assertEqual(missing_history.returncode, 2, missing_history.stdout + missing_history.stderr)
        broken = folder / ".agents/skills/boxweave-duodiscover/scripts/round.py"
        broken.write_text(
            "def canonical_round_report(record):\n"
            "    return {'confirmed_gain': False, 'next_step': {}}\n")
        subprocess.check_call(["git", "add", "."], cwd=folder)
        subprocess.check_call(
            ["git", "-c", "user.name=replay", "-c", "user.email=replay@example.test",
             "commit", "-m", "missing-fields"],
            cwd=folder, stdout=subprocess.DEVNULL)
        broken_head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        missing_fields = self._run_replay(
            folder, driver, candidate, broken_head, suite="closeout")
        self.assertEqual(missing_fields.returncode, 2, missing_fields.stdout + missing_fields.stderr)


# Coordinator-only cost diagnostic. Reuse the same fixture assertions in both modes.
OUTPUT_CASES = {
    "single": "test_report_genuine_confirmed_success",
    "group": "test_repair_group_requires_every_case_through_final_retest",
    "no_pr": "test_report_terminal_no_change_after_confirmed_verdict",
    "blocked": "test_blocked_closeout_recommends_no_change_and_refuses_completed",
}


def measure_transition_output(case, brief=False):
    """Count visible bytes through finish. Fixture package checks are stubbed in run_round."""
    rows = []
    saved_bytes = transition_bytes = 0
    terminal = {}
    commands = ("discover", "freeze", "open-retest", "closeout", "finish")

    class Probe(DuoDiscoverTests):
        def run_round(self, *args, **kwargs):
            nonlocal saved_bytes, transition_bytes
            cmd = args[0]
            if brief and cmd in commands:
                args += ("--brief",)
            result = super().run_round(*args, **kwargs)
            if terminal:
                return result
            size = len(result.stdout.encode("utf-8"))
            rows.append((cmd, result.returncode, size))
            if result.returncode or cmd not in commands:
                return result
            view = json.loads(result.stdout)
            path = self.state / (view["round_key"] + ".json")
            saved = json.loads(path.read_text())
            saved_bytes += path.stat().st_size
            transition_bytes += size
            self.assertEqual(view["baseline"], saved["baseline"])
            self.assertEqual(view["status"], saved["status"])
            if brief:
                self.assertTrue(view["brief"])
                self.assertNotIn("evaluation_reports", view)
                self.assertEqual(view["report"], duodiscover_round.canonical_round_report(saved))
                self.assertEqual(view["next_step"], view["report"]["next_step"])
            if cmd == "finish":
                full = saved["handoff"]
                self.assertEqual(view["handoff"]["report"], full["report"])
                if case == "group":
                    for side in ("baseline_evaluate", "candidate_evaluate"):
                        evidence = full["product_evidence"][side]
                        self.assertEqual(view["handoff"]["product_evidence"][side]["case_results"],
                                         evidence["case_results"])
                        self.assertEqual(duodiscover_round.report_digest(evidence), evidence["report_digest"])
                    events = (self.state / view["round_key"] / "debug" / "events.jsonl").read_text()
                    finish = [event for event in map(json.loads, events.splitlines()) if event.get("step") == "finish"]
                    self.assertIn("evaluation_reports", finish[-1]["output"])
                terminal.update(outcome=full["outcome"], confirmed_gain=full["report"]["confirmed_gain"],
                                true_evals=full["total_true_evals"])
            return result

    probe = Probe(OUTPUT_CASES[case])
    try:
        probe.setUp()
        getattr(probe, OUTPUT_CASES[case])()
        probe.assertTrue(terminal)
    finally:
        probe.doCleanups()
    return dict(terminal, commands=[[name, code] for name, code, _ in rows],
                stdout_bytes=sum(size for _, _, size in rows), transition_bytes=transition_bytes,
                saved_record_bytes=saved_bytes)


if __name__ == "__main__":
    unittest.main()
