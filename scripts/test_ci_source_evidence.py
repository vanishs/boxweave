"""Real Git input closures and synthetic authenticated Actions evidence."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import ci_source_evidence as ci
from ci_test_git import new_repo
import release_artifact_fetch as fetch

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
ENV = "d" * 64


def page(key, items):
    return {"total_count": len(items), key: items}


class GitInputs(unittest.TestCase):
    def setUp(self):
        self.root = new_repo(self)
        for path, value in (("VERSION", "1.0.0\n"), ("V1_PUBLISHED_RELEASE", "UNPUBLISHED\n"),
                            ("scripts/check.sh", "echo ok\n"), ("fixture.yml", "a: b\n"),
                            ("go.mod", "module example.invalid/fixture\n"),
                            (".gitignore", "*.ignored\n__pycache__/\n")):
            self.write(path, value)
        self.base = self.commit("base")
        # The synthetic DAG deliberately supplies a reviewed fixture recipe.
        # Production pins are separately checked against the actual checkout.
        patcher = patch.object(ci, "reviewed_groups", return_value=set(ci.GROUPS))
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, stderr=subprocess.DEVNULL, text=True).strip()

    def write(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "--allow-empty", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def plan(self, head, base=None, stage="protected"):
        return ci.plan(self.root, base or self.base, head, stage)

    def test_same_tree_different_commit(self):
        head = self.commit("new commit same tree")
        p = self.plan(head)
        self.assertNotEqual(head, self.base)
        self.assertTrue(p["same_tree"])
        self.assertEqual(set(p["static"].values()), {"VERIFY_ORIGINAL"})
        self.assertIn("go-race", p["execute_or_require_exact"])
        self.assertIn("native-lanes", p["execute_or_require_exact"])
        self.assertEqual(set(self.plan(head, stage="release")["static"].values()), {"REQUIRE_PROTECTED_QUALITY"})

    def test_version_and_selector_only_narrow_static_closure(self):
        self.write("VERSION", "1.0.1\n")
        self.write("V1_PUBLISHED_RELEASE", "v1.0.0\n")
        head = self.commit("metadata")
        p = self.plan(head)
        self.assertTrue(p["metadata_only"])
        self.assertEqual({k for k, v in p["static"].items() if v == "VERIFY_ORIGINAL"}, {"yaml", "shell"})
        self.assertIn("metadata-validation", p["execute_or_require_exact"])
        self.assertIn("exact-release-assets", p["execute_or_require_exact"])

    def test_source_fixture_workflow_toolchain_changes_execute(self):
        for path in ("scripts/check.sh", "fixture.yml", "go.mod", ".github/workflows/test.yml", "README.md"):
            with self.subTest(path=path):
                self.git("checkout", "--detach", self.base)
                self.write(path, "changed\n")
                head = self.commit(path)
                p = self.plan(head)
                self.assertEqual(set(p["static"].values()), {"EXECUTE"})

    def test_rename_delete_and_mode_change_do_not_narrow(self):
        for operation in ("rename", "delete", "mode"):
            with self.subTest(operation=operation):
                self.git("checkout", "--detach", self.base)
                if operation == "rename":
                    (self.root / "VERSION").rename(self.root / "renamed")
                elif operation == "delete":
                    (self.root / "VERSION").unlink()
                else:
                    (self.root / "VERSION").chmod(0o755)
                head = self.commit(operation)
                p = self.plan(head)
                self.assertFalse(p["metadata_only"])
                self.assertEqual(set(p["static"].values()), {"EXECUTE"})

    def test_dirty_ignored_missing_identity_and_nonregular(self):
        head = self.commit("same")
        self.write("temp.ignored", "ignored source input\n")
        self.assertEqual(set(self.plan(head)["static"].values()), {"EXECUTE"})
        (self.root / "temp.ignored").unlink()
        self.write("__pycache__/fixture.pyc", "bytecode fixture")
        self.assertTrue(self.plan(head)["clean_exact_checkout"])
        self.write("VERSION", "dirty")
        self.assertFalse(self.plan(head)["clean_exact_checkout"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.plan(head, base="a"*40)
        self.git("checkout", "--", "VERSION")
        (self.root / "link").symlink_to("VERSION")
        head = self.commit("nonregular")
        with self.assertRaises(ValueError):
            self.plan(head)

    def test_first_parent_and_no_older_fallback(self):
        self.write("VERSION", "1.0.1\n")
        pr = self.commit("pr")
        tree = self.git("write-tree")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", pr, "-m", "merge")
        self.git("checkout", "--detach", merge)
        self.assertEqual(ci.producer_candidates(self.root, merge, self.base), [(pr, "pull_request", self.base)])
        with self.assertRaises(ValueError):
            ci.producer_candidates(self.root, merge, pr)
        self.assertEqual(ci.producer_candidates(self.root, pr, self.base), [(self.base, "push", None)])

    def test_unreviewed_recipe_means_execute_not_failure(self):
        head = self.commit("same")
        with patch.object(ci, "reviewed_groups", return_value=set()):
            p = self.plan(head)
            self.assertEqual(set(p["static"].values()), {"EXECUTE"})
            with self.assertRaisesRegex(ValueError, "unreviewed"):
                ci.inputs(self.root, head, {})

    def test_environment_and_tree_bound_fingerprints(self):
        head = self.commit("same")
        with patch.object(ci, "environment", return_value=ENV):
            before = ci.inputs(self.root, head, {})
            self.write("VERSION", "1.0.1\n")
            changed = self.commit("version")
            after = ci.inputs(self.root, changed, {})
        self.assertEqual(before["groups"]["yaml"], after["groups"]["yaml"])
        self.assertNotEqual(before["groups"]["vet"], after["groups"]["vet"])
        self.assertNotEqual(before["groups"]["format"], after["groups"]["format"])
        with patch.object(ci, "environment", return_value="e"*64):
            different = ci.inputs(self.root, changed, {})
        self.assertTrue(all(after["groups"][k] != different["groups"][k] for k in ci.GROUPS))


class OriginalEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = "a"*40
        self.base = "b"*40
        self.tree = "c"*40
        repo = {"id": ci.REPO_ID}
        self.run = {"id": 11, "workflow_id": 42, "run_attempt": 1, "head_sha": self.source,
                    "event": "pull_request", "path": ci.WORKFLOW, "head_branch": "topic",
                    "repository": repo, "head_repository": repo, "status": "completed", "conclusion": "success",
                    "pull_requests": [{"number": 224, "head": {"sha": self.source, "repo": repo},
                                       "base": {"sha": self.base, "ref": "v1", "repo": repo}}]}
        self.job = {"id": 12, "name": "quality-gate", "run_id": 11, "run_attempt": 1,
                    "head_sha": self.source, "status": "completed", "conclusion": "success",
                    "started_at": (NOW-timedelta(minutes=2)).isoformat(),
                    "completed_at": (NOW-timedelta(seconds=10)).isoformat(),
                    "steps": [{"name": name, "status": "completed", "conclusion": "success"}
                              for name in ("Verify exact candidate source", ci.RECORD_STEP, ci.UPLOAD_STEP, *ci.GROUPS.values())]}
        self.receipt = {"format": 1, "source": self.source, "tree": self.tree, "environment": ENV,
                        "groups": {k: ci.digest(k) for k in ci.GROUPS}, "executed": list(ci.GROUPS),
                        "run_id": 11, "attempt": 1, "repository_id": ci.REPO_ID}
        self.meta = {"id": 13, "name": "static-source-evidence-11-1",
                     "expired": False, "expires_at": (NOW+timedelta(days=7)).isoformat(),
                     "created_at": (NOW-timedelta(minutes=1)).isoformat(),
                     "workflow_run": {"id": 11, "head_sha": self.source,
                                      "repository_id": ci.REPO_ID, "head_repository_id": ci.REPO_ID}}
        self.archive = self.root / "fixture.zip"
        self.seal()
        self.query = ("actions/workflows/quality-gate.yml/runs?event=pull_request&head_sha="
                      + self.source + "&per_page=100")
        self.api = Mock()
        self.data = {self.query: page("workflow_runs", [self.run]),
                     "actions/runs/11": self.run,
                     "actions/runs/11/attempts/1/jobs?per_page=100": page("jobs", [self.job]),
                     "actions/runs/11/artifacts?per_page=100": page("artifacts", [self.meta]),
                     "actions/artifacts/13": self.meta}
        self.api.get.side_effect = lambda path: deepcopy(self.data[path])
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(self.archive.read_bytes())

    def seal(self):
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr("static-source.json", json.dumps(self.receipt))
        raw = self.archive.read_bytes()
        self.meta.update(digest="sha256:"+hashlib.sha256(raw).hexdigest(), size_in_bytes=len(raw))

    def read(self):
        run = ci.producer_run(self.api, self.source, "pull_request", self.base)
        return ci.read_original(self.api, run, NOW)

    def verify(self, expected=None, eligible=None):
        record, job, identity = self.read()
        return ci.verify_receipt(record, job, identity, expected or self.receipt,
                                 eligible or {k: "VERIFY_ORIGINAL" for k in ci.GROUPS})

    def test_verified_original_and_scope_limit(self):
        result = self.verify()
        self.assertEqual(set(result), set(ci.GROUPS))
        self.assertEqual(result["vet"]["artifact_id"], 13)
        self.assertNotIn("go-race", result)
        self.assertEqual(self.api.archive.call_args.args[0], 13)

    def test_stale_base_foreign_repo_pending_failure_rerun_duplicate(self):
        cases = (("head_repository", {"id": 999}), ("repository", {"id": 999}),
                 ("run_attempt", 2), ("status", "in_progress"), ("conclusion", "failure"),
                 ("path", ".github/workflows/foreign.yml"))
        for key, value in cases:
            with self.subTest(key=key):
                old = self.run[key]
                self.run[key] = value
                with self.assertRaises(ValueError):
                    self.read()
                self.run[key] = old
        with self.assertRaises(ValueError):
            ci.producer_run(self.api, self.source, "pull_request", "e"*40)
        self.data[self.query] = page("workflow_runs", [self.run, {**self.run, "id": 999, "conclusion": "failure"}])
        with self.assertRaises(ValueError):
            self.read()
        self.api.archive.assert_not_called()

    def test_exact_merged_pr_fallback_only_for_empty_run_association(self):
        merged = "e"*40
        path = "commits/" + merged + "/pulls?per_page=100"
        pr = {**self.run["pull_requests"][0], "id": 888, "state": "closed",
              "merged_at": "2026-12-11T09:33:09Z", "merge_commit_sha": merged}
        pr["head"]["ref"] = "topic"
        self.run["pull_requests"] = []
        self.data[path] = [pr]
        selected = ci.producer_run(self.api, self.source, "pull_request", self.base,
                                   merged_source=merged)
        self.assertEqual(selected.pop("_merged_pr_identity"), {
            "id": 888, "number": 224, "merged_at": pr["merged_at"], "merge_commit_sha": merged})
        self.assertEqual(selected, self.run)
        with self.assertRaises(ValueError):
            ci.producer_run(self.api, self.source, "pull_request", self.base)
        for field, value in (
                ("merge_commit_sha", "f"*40), ("state", "open"), ("merged_at", None),
                ("head", {**pr["head"], "ref": "foreign"}),
                ("head", {**pr["head"], "sha": "f"*40}),
                ("head", {**pr["head"], "repo": {"id": 999}}),
                ("base", {**pr["base"], "sha": "f"*40}),
                ("base", {**pr["base"], "repo": {"id": 999}}),
                ("base", {**pr["base"], "ref": "other"})):
            self.data[path] = [{**pr, field: value}]
            with self.subTest(field=field), self.assertRaises(ValueError):
                ci.producer_run(self.api, self.source, "pull_request", self.base, merged_source=merged)
        for rows in ([], [pr, {**pr, "id": 999, "number": 225}]):
            self.data[path] = rows
            with self.assertRaises(ValueError):
                ci.producer_run(self.api, self.source, "pull_request", self.base, merged_source=merged)
        self.data[path] = [pr]
        for association in (None, {}, [{**pr, "base": {**pr["base"], "sha": "f"*40}}]):
            self.run["pull_requests"] = association
            self.api.reset_mock()
            with self.assertRaises(ValueError):
                ci.producer_run(self.api, self.source, "pull_request", self.base, merged_source=merged)
            self.assertNotIn(path, [call.args[0] for call in self.api.get.call_args_list])

    def test_incomplete_inventory(self):
        self.data[self.query] = {"total_count": 2, "workflow_runs": [self.run]}
        with self.assertRaises(ValueError):
            self.read()

    def test_wrong_attempt_job_or_expired_or_drift(self):
        self.job["run_attempt"] = 2
        with self.assertRaises(ValueError):
            self.read()
        self.job["run_attempt"] = 1
        self.meta["expired"] = True
        with self.assertRaises(ValueError):
            self.read()
        self.meta["expired"] = False
        self.data["actions/artifacts/13"] = {**self.meta, "digest": "sha256:"+"f"*64}
        with self.assertRaises(ValueError):
            self.read()
        self.api.archive.assert_not_called()

    def test_archive_tamper_and_latest_attempt_drift(self):
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.read()
        self.api.archive.side_effect = lambda aid, dest: dest.write_bytes(self.archive.read_bytes())
        self.data["actions/runs/11"] = {**self.run, "run_attempt": 2}
        with self.assertRaises(ValueError):
            self.read()

    def test_changed_environment_group_and_unexecuted_not_reusable(self):
        expected = deepcopy(self.receipt)
        expected["environment"] = "e"*64
        self.assertEqual(self.verify(expected), {})
        expected = deepcopy(self.receipt)
        expected["groups"]["vet"] = "f"*64
        self.receipt["executed"].remove("format")
        next(s for s in self.job["steps"] if s["name"] == ci.GROUPS["shell"])["conclusion"] = "skipped"
        self.seal()
        self.assertEqual(set(self.verify(expected)), {"yaml"})

    def test_foreign_receipt_and_metadata_only_groups(self):
        expected = deepcopy(self.receipt)
        expected["tree"] = "e"*40
        self.assertEqual(set(self.verify(expected)), {"yaml", "shell"})
        self.receipt["source"] = "f"*40
        self.seal()
        with self.assertRaises(ValueError):
            self.verify()

    def test_actions_endpoint_is_exact_read_only(self):
        api = fetch.Actions("fixture-token")
        self.assertIn(self.query, api.request(self.query).full_url)
        self.assertIn("&page=2", api.request(self.query + "&page=2").full_url)
        merged_path = "commits/" + "e"*40 + "/pulls?per_page=100"
        self.assertTrue(api.request(merged_path).full_url.endswith(merged_path))
        self.assertTrue(api.request(merged_path + "&page=2").full_url.endswith("&page=2"))
        for path in (merged_path.replace("per_page=100", "per_page=1"), merged_path + "&page=101",
                     "commits/main/pulls?per_page=100", "pulls/224"):
            with self.assertRaises(ValueError):
                api.request(path)
        for path in (self.query.replace("quality-gate", "other"),
                     self.query.replace("pull_request", "workflow_dispatch"),
                     self.query + "&unexpected=1", self.query + "&page=101"):
            with self.assertRaises(ValueError):
                api.request(path)


class IntegratedReuse(unittest.TestCase):
    setUp = GitInputs.setUp
    git = GitInputs.git
    write = GitInputs.write
    commit = GitInputs.commit
    plan = GitInputs.plan

    def original(self, source, base, event="pull_request"):
        original = OriginalEvidence()
        original.setUp()
        self.addCleanup(original.doCleanups)
        original.source, original.base = source, base
        original.run.update(head_sha=source, event=event, head_branch="topic" if event == "pull_request" else "v1",
                            pull_requests=[{"number": 224,
                                            "head": {"sha": source, "repo": {"id": ci.REPO_ID}},
                                            "base": {"sha": base, "ref": "v1", "repo": {"id": ci.REPO_ID}}}]
                            if event == "pull_request" else [])
        original.job["head_sha"] = source
        original.meta["workflow_run"]["head_sha"] = source
        with patch.object(ci, "environment", return_value=ENV):
            original.receipt.update(ci.inputs(self.root, source, {}))
        original.seal()
        original.query = ("actions/workflows/quality-gate.yml/runs?event=" + event
                          + "&head_sha=" + source + "&per_page=100")
        original.data[original.query] = page("workflow_runs", [original.run])
        return original

    def test_actual_merge_dag_accepts_only_verified_source_groups(self):
        pr = self.commit("pr")
        original = self.original(pr, self.base)
        tree = self.git("write-tree")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", pr, "-m", "merge")
        self.git("checkout", "--detach", merge)
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, merge, {})
        reused = ci.reuse(self.root, original.api, expected, self.base, NOW)
        self.assertEqual(set(reused), set(ci.GROUPS))
        self.assertEqual(reused["vet"]["source"], pr)
        self.assertNotIn("go-race", reused)
        # A second run appears after transport. No older success accepted.
        normal_get = original.api.get.side_effect
        count = 0
        def changed(path):
            nonlocal count
            if path == original.query:
                count += 1
                if count == 2:
                    return page("workflow_runs", [original.run, {**original.run, "id": 99, "conclusion": "failure"}])
            return normal_get(path)
        original.api.get.side_effect = changed
        self.assertEqual(ci.reuse(self.root, original.api, expected, self.base, NOW), {})

    def test_integrated_merge_with_erased_association_and_drift(self):
        pr = self.commit("pr")
        original = self.original(pr, self.base)
        tree = self.git("write-tree")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", pr, "-m", "merge")
        self.git("checkout", "--detach", merge)
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, merge, {})
        row = {**original.run["pull_requests"][0], "id": 888, "state": "closed",
               "merged_at": "2026-12-11T09:33:09Z", "merge_commit_sha": merge}
        row["head"]["ref"] = "topic"
        original.run["pull_requests"] = []
        path = "commits/" + merge + "/pulls?per_page=100"
        original.data[path] = [row]
        self.assertEqual(set(ci.reuse(self.root, original.api, expected, self.base, NOW)),
                         set(ci.GROUPS))
        normal_get = original.api.get.side_effect
        for drift in ({"merge_commit_sha": "f"*40}, {"id": 999, "number": 225}):
            count = 0
            def changed(query):
                nonlocal count
                if query == path:
                    count += 1
                    if count == 2:
                        return [{**row, **drift}]
                return normal_get(query)
            original.api.get.side_effect = changed
            self.assertEqual(ci.reuse(self.root, original.api, expected, self.base, NOW), {})

    def test_squash_merge_reuses_only_exact_original_static_groups(self):
        self.write("feature.go", "package fixture\n")
        pr = self.commit("pr")
        original = self.original(pr, self.base)
        tree = self.git("write-tree")
        merge = self.git("commit-tree", tree, "-p", self.base, "-m", "squash")
        self.git("checkout", "--detach", merge)
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, merge, {})
        row = {**original.run["pull_requests"][0], "id": 888, "state": "closed",
               "merged_at": "2026-12-11T09:33:09Z", "merge_commit_sha": merge}
        row["head"]["ref"] = "topic"
        path = "commits/" + merge + "/pulls?per_page=100"
        original.data[path] = [row]
        for erased in (False, True):
            original.run["pull_requests"] = [] if erased else [{
                "number": row["number"], "head": row["head"], "base": row["base"]}]
            result = ci.reuse(self.root, original.api, expected, self.base, NOW)
            self.assertEqual(set(result), set(ci.GROUPS))
            self.assertEqual(result["vet"]["source"], pr)
        original.run["pull_requests"] = [{"number": row["number"], "head": row["head"], "base": row["base"]}]
        for rows in ([{**row, "merge_commit_sha": "f"*40}],
                     [{**row, "base": {**row["base"], "sha": "f"*40}}],
                     [{**row, "head": {**row["head"], "sha": self.base}}],
                     [row, {**row, "number": 225}]):
            original.data[path] = rows
            original.api.reset_mock()
            self.assertEqual(ci.reuse(self.root, original.api, expected, self.base, NOW), {})
            original.api.archive.assert_not_called()
        original.data[path] = [row]
        normal = original.api.get.side_effect
        count = 0
        def changed(query):
            nonlocal count
            if query == path:
                count += 1
                if count == 2:
                    return [{**row, "id": 999}]
            return normal(query)
        original.api.get.side_effect = changed
        self.assertEqual(ci.reuse(self.root, original.api, expected, self.base, NOW), {})

    def test_metadata_only_push_uses_only_narrow_static_scope(self):
        original = self.original(self.base, None, "push")
        self.write("V1_PUBLISHED_RELEASE", "v1.0.0\n")
        source = self.commit("selector")
        original.data["commits/" + source + "/pulls?per_page=100"] = []
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, source, {})
        reused = ci.reuse(self.root, original.api, expected, self.base, NOW)
        self.assertEqual(set(reused), {"yaml", "shell"})
        self.assertEqual(reused["shell"]["source"], self.base)

    def test_current_base_metadata_pr_and_stale_base(self):
        original = self.original(self.base, None, "push")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("VERSION", "1.0.1\n")
        source = self.commit("version")
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, source, {})
        self.assertEqual(set(ci.reuse_metadata_pr(self.root, original.api, expected, self.base, NOW)),
                         {"yaml", "shell"})
        original.api.reset_mock()
        self.git("update-ref", "refs/remotes/origin/v1", source)
        self.assertEqual(ci.reuse_metadata_pr(self.root, original.api, expected, self.base, NOW), {})
        original.api.get.assert_not_called()

    def test_metadata_pr_reads_same_tree_original_not_transitive_receipt(self):
        original_head = self.commit("original feature")
        tree = self.git("write-tree")
        base = self.git("commit-tree", tree, "-p", self.base, "-p", original_head, "-m", "merge")
        self.git("checkout", "--detach", base)
        self.git("update-ref", "refs/remotes/origin/v1", base)
        self.write("VERSION", "1.0.1\n")
        source = self.commit("version")
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, source, {})
        api = Mock()
        proof = {"yaml": {"source": original_head}, "shell": {"source": original_head}}
        def acquire(root, api, expected, producer, event, parent, now, stage, **kw):
            if producer == base:
                raise ValueError("protected push has no executed receipt")
            self.assertEqual((producer, event, parent), (original_head, "pull_request", self.base))
            self.assertTrue(kw["metadata_only"])
            return proof
        with patch.object(ci, "producer_run", return_value={"id": 11, "run_attempt": 1}), \
                patch.object(ci, "reuse_one", side_effect=acquire) as reads:
            self.assertEqual(ci.reuse_metadata_pr(self.root, api, expected, base, NOW), proof)
            self.assertEqual(reads.call_count, 2)
        with patch.object(ci, "producer_run", side_effect=[{"id": 11}, {"id": 12}, {"id": 12}]), \
                patch.object(ci, "reuse_one", side_effect=acquire):
            self.assertEqual(ci.reuse_metadata_pr(self.root, api, expected, base, NOW), {})
        with patch.object(ci, "producer_run", side_effect=ValueError("protected run failed")), \
                patch.object(ci, "reuse_one") as reads:
            self.assertEqual(ci.reuse_metadata_pr(self.root, api, expected, base, NOW), {})
            reads.assert_not_called()

    def test_optional_read_budget_restores_signal_handler(self):
        import signal
        handler = signal.getsignal(signal.SIGALRM)
        self.assertEqual(ci.bounded_read(lambda: {"yaml": "proof"}), {"yaml": "proof"})
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)
        self.assertEqual(signal.alarm(0), 0)
        with self.assertRaises(ValueError):
            ci.bounded_read(lambda: (_ for _ in ()).throw(ValueError("fixture")))
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)

    def test_changed_source_and_failed_newer_run_execute(self):
        pr = self.commit("pr")
        original = self.original(pr, self.base)
        self.write("new.yml", "changed\n")
        self.git("add", ".")
        tree = self.git("write-tree")
        merge = self.git("commit-tree", tree, "-p", self.base, "-p", pr, "-m", "different merge")
        self.git("checkout", "--detach", merge)
        with patch.object(ci, "environment", return_value=ENV):
            expected = ci.inputs(self.root, merge, {})
        self.assertEqual(ci.reuse(self.root, original.api, expected, self.base, NOW), {})
        original.api.get.assert_not_called()

    def test_no_local_authority_and_no_transitive_reuse_receipt(self):
        source = self.commit("pr")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "proof"
            output = Path(tmp) / "outputs"
            env = {"GITHUB_OUTPUT": str(output), "GITHUB_RUN_ID": "11"}
            ci.prepare(self.root, source, directory, env, None)
            self.assertTrue(all(f"{key}_reused=false" in output.read_text() for key in ci.GROUPS))
            self.assertFalse((directory / "inputs.json").exists())
            with patch.object(ci, "hosted_context", return_value=("pull_request", {})), \
                    patch.object(ci, "environment", return_value=ENV):
                ci.prepare(self.root, source, Path(tmp) / "fixture", env, None)
                env["EXECUTED_YAML"] = "success"
                env["EXECUTED_SHELL"] = "skipped"
                ci.record(self.root, source, Path(tmp) / "fixture", env)
            receipt = json.loads((Path(tmp) / "fixture/static-source.json").read_text())
            self.assertEqual(receipt["executed"], ["yaml"])


class WorkflowContract(unittest.TestCase):
    def test_reviewed_recipe_independent_checker_inputs(self):
        source = "a"*40
        files = {}
        for group in ci.REVIEWED_RECIPES.values():
            files.update(group)
        # Each reviewed checker has independent dependency pins.
        def git_fixture(root, *args):
            path = args[-1].split(":", 1)[1]
            return files[path].encode()
        with patch.object(ci, "git", side_effect=git_fixture), \
                patch.object(ci, "reviewed_workflow", return_value=True):
            self.assertEqual(ci.reviewed_groups(ROOT, source), set(ci.GROUPS))
            files["scripts/check_yaml.go"] = "f"*40
            self.assertEqual(ci.reviewed_groups(ROOT, source), {"format", "shell", "vet"})
            files["scripts/ci_source_checks.py"] = "e"*40
            self.assertEqual(ci.reviewed_groups(ROOT, source), {"format", "vet"})
            # No Makefile lookup at all: the workflow uses exact direct commands.

    def test_workflow_prefix_and_later_context(self):
        source = ci.git(ROOT, "rev-parse", "HEAD").decode().strip()
        # A reviewed fixture remains valid even after an intentional future
        # production recipe edit. Such an edit must execute, not fail CI.
        prefix = ("jobs:\n  quality-gate:\n    runs-on: ubuntu-24.04\n"
                  "    steps:\n      - name: Static Go vet\n        run: go vet ./...\n"
                  "      - name: Record executed static source checks\n        run: record\n")
        tail = "        run: git diff --check\n      - name: Later\n        run: make ci-race\n  source-s1:\n    runs-on: ubuntu-24.04\n"
        raw = prefix + ci.STATIC_PREFIX_END + tail
        reviewed_digest = hashlib.sha256(prefix.encode()).hexdigest()
        def reviewed(value):
            with patch.object(ci, "git", return_value=value.encode()), \
                    patch.object(ci, "REVIEWED_STATIC_PREFIX", reviewed_digest):
                return ci.reviewed_workflow(ROOT, source)
        self.assertTrue(reviewed(raw))
        self.assertTrue(reviewed(raw.replace("run: make ci-race", "run: make ci-race  # later assertion")))
        self.assertTrue(reviewed(raw + "\n  unrelated-job:\n    runs-on: ubuntu-24.04\n"))
        for changed in (
            raw.replace("run: go vet ./...", "run: echo skipped"),
            raw.replace("runs-on: ubuntu-24.04", "runs-on: ubuntu-latest", 1),
            raw.replace("      - name: Record executed static source checks", "      - name: Record other checks"),
            prefix + ci.STATIC_PREFIX_END + tail.replace("  source-s1:", "    env: {}\n  source-s1:", 1),
            raw + "\nenv: {}\n",
            raw + "\n  quality-gate:\n    runs-on: ubuntu-latest\n",
        ):
            self.assertFalse(reviewed(changed))
        with patch.object(ci, "git", return_value=b"unreviewed"):
            output = io.StringIO()
            with redirect_stdout(output):
                ci.recipe_diagnostics(ROOT, source)
            self.assertIn(ci.WORKFLOW, output.getvalue())

    def test_p2_workflow_prefix_reviewed_without_relaxing_recipe(self):
        current = (ROOT / ci.WORKFLOW).read_text()
        new_block = ("    # Quality and its distribution artifacts can be consumed by a live\n"
                     "    # exact-source RC/Stable route. Never coalesce them across runs here.\n")
        old_block = ("    # Coalesce the source check without cancelling read-only candidate work.\n"
                     "    concurrency:\n"
                     "      group: v1-quality-${{ github.workflow }}-${{ github.ref }}\n"
                     "      cancel-in-progress: true\n")
        self.assertEqual(current.count(new_block), 1)
        original = current.replace(
            " || steps.scope.outputs.python == 'true'\n        uses: actions/setup-go@v5",
            "\n        uses: actions/setup-go@v5")
        for key in ("yaml", "shell"):
            original = original.replace(
                "if: (steps.scope.outputs.full == 'true' || steps.scope.outputs.python == 'true') && (steps.static_plan.outcome != 'success' || steps.static_plan.outputs." + key + "_reused != 'true')",
                "if: steps.scope.outputs.full == 'true' && (steps.static_plan.outcome != 'success' || steps.static_plan.outputs." + key + "_reused != 'true')")
        original = original.replace(
            "id: static_plan\n        if: steps.scope.outputs.full == 'true' && steps.scope.outputs.reason != 'SOURCE_FORCED_FULL'",
            "id: static_plan\n        if: steps.scope.outputs.full == 'true'")
        p6a = original.replace("    types: [opened, synchronize, reopened]\n",
                              "    types: [opened, synchronize, reopened, ready_for_review]\n")
        self.assertNotEqual(current, p6a)
        p3 = original.replace("    types: [opened, synchronize, reopened]\n", "").replace(
            "          BW_SOURCE_FORCE_FULL: ${{ vars.BOXWEAVE_PR_SOURCE_FULL }}\n", "")
        self.assertNotEqual(current, p3)
        p2 = p3.replace(
            "      pull-requests: read # exact merged PR association for optional static evidence\n", "")
        self.assertNotEqual(current, p2)
        historical = p2.replace(new_block, old_block)
        for content in (current, original, p6a, p3, p2, historical):
            with patch.object(ci, "git", return_value=content.encode()):
                self.assertTrue(ci.reviewed_workflow(ROOT, "a"*40))
            for changed in (content.replace("run: go vet ./...", "run: echo skipped"),
                            content.replace("runs-on: ubuntu-24.04", "runs-on: ubuntu-latest", 1)):
                with patch.object(ci, "git", return_value=changed.encode()):
                    self.assertFalse(ci.reviewed_workflow(ROOT, "a"*40))

    def test_reviewed_go_closure_accepts_only_explicit_reviewed_corpora(self):
        from unittest.mock import patch
        with patch.object(ci, "git", return_value=b"workflow"), \
                patch.object(ci, "REVIEWED_REGRESSION_WORKFLOW", ci.hashlib.sha256(b"workflow").hexdigest()), \
                patch.object(ci, "recipe_mismatches", return_value=[]), \
                patch.object(ci, "go_closure") as closure:
            for digest in (ci.REVIEWED_GO_CLOSURE, ci.REVIEWED_GO_CLOSURE_MCP_DESCRIPTIONS, "f"*64):
                closure.return_value = digest
                self.assertEqual(ci.reviewed_regression(ROOT, "a"*40), digest != "f"*64)

    def test_python_timing_recipe_keeps_exact_go_reuse_boundary(self):
        current = (ROOT / ci.WORKFLOW).read_bytes()
        if hashlib.sha256(current).hexdigest() != ci.REVIEWED_REGRESSION_WORKFLOW_PYTHON_TIMINGS:
            self.skipTest("workflow recipe changed; optional reuse must be reviewed again")
        with patch.object(ci, "recipe_mismatches", return_value=[]), \
                patch.object(ci, "go_closure", return_value=ci.REVIEWED_GO_CLOSURE):
            for raw, expected in ((current, True),
                                  (current.replace(b"run: make ci-race", b"run: echo skipped"), False)):
                with patch.object(ci, "git", return_value=raw):
                    self.assertEqual(ci.reviewed_regression(ROOT, "a"*40), expected)

    def test_regression_reuse_requires_actual_step_and_unchanged_inputs(self):
        receipt = {"tree": "a"*40, "environment": ENV}
        expected = {"tree": "a"*40, "environment": ENV, "source": "b"*40}
        identity = {"source": "c"*40, "run_id": 11}
        steps = [{"name": name, "status": "completed", "conclusion": "success"}
                 for name in (*ci.REGRESSION_STEPS.values(), ci.REGRESSION_INPUT_STEP)]
        job = {"steps": steps}
        with patch.object(ci, "reviewed_regression", return_value=True):
            proof = ci.regression_reuse(ROOT, receipt, job, identity, expected, same_tree=True)
            self.assertEqual(set(proof), {"model", "race"})
            self.assertEqual(proof["race"]["source"], identity["source"])
            self.assertEqual(ci.regression_reuse(ROOT, receipt, job, identity, expected, same_tree=False), {})
            self.assertEqual(ci.regression_reuse(ROOT, receipt, job, identity,
                                                 {**expected, "environment": "f"*64}, same_tree=True), {})
            steps[-1]["conclusion"] = "failure"
            self.assertEqual(ci.regression_reuse(ROOT, receipt, job, identity, expected, same_tree=True), {})
            steps[-1]["conclusion"] = "success"
            steps[1]["conclusion"] = "skipped"
            self.assertEqual(set(ci.regression_reuse(ROOT, receipt, job, identity, expected, same_tree=True)), {"model"})
        with patch.object(ci, "reviewed_regression", return_value=False):
            self.assertEqual(ci.regression_reuse(ROOT, receipt, job, identity, expected, same_tree=True), {})

    def test_optional_static_adapter_never_skips_other_assertions(self):
        workflow = (ROOT / ci.WORKFLOW).read_text()
        for name in ("ci-module", "ci-build"):
            self.assertIn("if: steps.scope.outputs.full == 'true'\n        run: make " + name, workflow)
        self.assertIn("if: steps.scope.outputs.full == 'true' || steps.scope.outputs.python == 'true'\n        run: make ci-python", workflow)
        for key, name in (("model", "ci-model"), ("race", "ci-race")):
            self.assertIn("if: steps.scope.outputs.full == 'true' && (steps.static_plan.outcome != 'success' || steps.static_plan.outputs." + key + "_reused != 'true')\n        run: make " + name, workflow)
        self.assertIn(ci.REGRESSION_INPUT_STEP, workflow)
        self.assertIn("if: steps.regression_inputs.outcome == 'success'", workflow)
        self.assertIn("steps.scope.outputs.reason != 'SOURCE_FORCED_FULL'", workflow)
        self.assertIn("types: [opened, synchronize, reopened]", workflow)
        self.assertNotIn("ready_for_review", workflow)
        self.assertIn("BW_SOURCE_FORCE_FULL: ${{ vars.BOXWEAVE_PR_SOURCE_FULL }}", workflow)
        self.assertNotIn("Draft source feedback is not final acceptance", workflow)
        self.assertNotIn("draft_feedback", workflow)
        self.assertIn("needs: quality-gate", workflow)
        self.assertIn("needs: [quality-gate, distribution-build]", workflow)
        self.assertIn("steps.static_plan.outcome != 'success'", workflow)
        self.assertIn("steps.static_record.outcome == 'success'", workflow)
        self.assertIn("name: quality-gate", workflow)
        self.assertIn("name: Complete offline Python regression (clean runner)", workflow)



if __name__ == "__main__":
    unittest.main()
