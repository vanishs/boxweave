#!/usr/bin/env python3
"""Self-contained temporary-Git regression checks for the CI change-scope decision."""
from __future__ import annotations

import copy
import json
import os
from contextlib import chdir
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import ci_change_scope as scope
from ci_test_git import new_repo
from release_version_plan import fingerprint
from ci_change_scope import docs_only

CHECKER = Path(__file__).with_name("ci_change_scope.py")


class ChangeScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = new_repo(self, name="CI Test", email="ci@example.invalid")
        self.write("README.md", "baseline\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True).strip()

    def write(self, path: str, content: str) -> None:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def commit(self, path: str) -> None:
        self.git("add", path)
        self.git("commit", "-qm", "test change")

    def classify(self, event: str = "push", ref: str = "refs/heads/feat/v1-test",
                 before: str | None = None, base_ref: str = "") -> dict[str, str]:
        result = self.repo / "output.txt"
        result.write_text("", encoding="utf-8")
        env = dict(os.environ, CI_EVENT_NAME=event, CI_REF=ref,
                   CI_BEFORE_SHA=self.base if before is None else before,
                   CI_BASE_REF=base_ref, GITHUB_OUTPUT=str(result))
        if event == "pull_request":
            event_file = self.repo / ".git" / "quality-event.json"
            event_file.write_text(json.dumps(self.native_event()))
            env.update(GITHUB_EVENT_NAME=event, GITHUB_REF=ref,
                       GITHUB_EVENT_PATH=str(event_file), GITHUB_RUN_ATTEMPT="1",
                       BW_SOURCE_FORCE_FULL="")
        proc = subprocess.run([sys.executable, str(CHECKER)], cwd=self.repo,
                              env=env, text=True, capture_output=True, check=True)
        self.assertIn("CI_CHANGE_SCOPE=", proc.stdout)
        return dict(line.split("=", 1) for line in result.read_text().splitlines())

    def test_docs_directory_non_document_inputs_require_full(self) -> None:
        for name in ("docs/example.py", "docs/policy.json", "docs/image.svg"):
            with self.subTest(name=name):
                self.write(name, "not textual documentation\n")
                self.commit(name)
                self.assertEqual(self.classify()["full"], "true")

    def test_source_to_document_rename_requires_full(self) -> None:
        self.write("old.go", "package demo\n")
        self.commit("old.go")
        before = self.git("rev-parse", "HEAD")
        self.git("mv", "old.go", "new.md")
        self.git("commit", "-qm", "rename")
        self.assertEqual(self.classify(before=before)["full"], "true")

    def test_shared_local_classifier(self) -> None:
        self.assertTrue(docs_only(["README.md", "docs/manual.rst"]))
        self.assertFalse(docs_only([]))
        self.assertFalse(docs_only(["docs/image.svg"]))
        self.assertFalse(docs_only([".github/guide.md"]))

    def test_markdown_and_docs_skip_expensive_jobs(self) -> None:
        self.write("docs/acceptance.md", "PASS scoped\n")
        self.commit("docs/acceptance.md")
        self.assertEqual(self.classify()["full"], "false")

    def test_readme_only_skips_expensive_jobs(self) -> None:
        self.write("README.md", "updated\n")
        self.commit("README.md")
        self.assertEqual(self.classify()["reason"], "DOCS_ONLY")
        self.assertEqual(self.classify()["catalog"], "false")

    def test_catalog_markdown_requires_capture_but_not_full(self) -> None:
        self.write("docs/design/MCP_TOOLS.md", "manual edit\n")
        self.commit("docs/design/MCP_TOOLS.md")
        result = self.classify()
        self.assertEqual(result["full"], "false")
        self.assertEqual(result["catalog"], "true")

    def test_generated_json_requires_full_and_capture(self) -> None:
        self.write("docs/design/MCP_SCHEMA.json", "{}\n")
        self.commit("docs/design/MCP_SCHEMA.json")
        result = self.classify()
        self.assertEqual(result["full"], "true")
        self.assertEqual(result["catalog"], "true")

    def test_source_change_requires_full(self) -> None:
        self.write("internal/new.go", "package internal\n")
        self.commit("internal/new.go")
        self.assertEqual(self.classify()["full"], "true")

    def test_workflow_change_requires_full(self) -> None:
        self.write(".github/workflows/ci.yml", "name: CI\n")
        self.commit(".github/workflows/ci.yml")
        self.assertEqual(self.classify()["full"], "true")

    def test_missing_push_base_fails_closed(self) -> None:
        self.write("README.md", "updated\n")
        self.commit("README.md")
        self.assertEqual(self.classify(before="0" * 40)["full"], "true")
        self.assertEqual(self.classify(before="0" * 40)["catalog"], "true")

    def test_protected_branch_runs_full_even_for_docs(self) -> None:
        self.write("README.md", "updated\n")
        self.commit("README.md")
        self.assertEqual(self.classify(ref="refs/heads/v1")["full"], "true")

    def metadata_merge(self):
        # Real Git objects; isolate receipt validation/rendering in this scope
        # unit test. The release closeout suite tests those shared routines.
        self.write("VERSION", "1.2.0\n")
        self.write("V1_PUBLISHED_RELEASE", "v1.1.0\n")
        self.write("CURRENT_STABLE_RELEASE.md", "previous\n")
        self.git("add", ".")
        self.git("commit", "-qm", "released source")
        base = self.git("rev-parse", "HEAD")
        self.git("tag", "v1.2.0", base)
        self.git("checkout", "-qb", "metadata")
        before = {"V1_PUBLISHED_RELEASE": "v1.1.0\n", "CURRENT_STABLE_RELEASE.md": "previous\n"}
        files = {"V1_PUBLISHED_RELEASE": "v1.2.0\n", "CURRENT_STABLE_RELEASE.md": "published receipt\n"}
        for name, content in files.items():
            self.write(name, content)
        self.git("add", ".")
        self.git("commit", "-qm", "metadata")
        branch = self.git("rev-parse", "HEAD")
        self.git("checkout", "--detach", base)
        self.git("merge", "--no-ff", "-qm", "metadata merge", branch)
        head = self.git("rev-parse", "HEAD")
        intent = "a" * 64
        key = fingerprint({"intent": intent, "base": base, "generation": 1, "files": files})
        spec = {"stage": "COMPLETE", "base": base, "branch_sha": branch,
                "merged_source": head, "generation": 1, "files": files,
                "before": before, "key": key, "branch": "release-intent/" + key}
        row = {"intent_id": intent, "state": "PUBLISHED", "merged_source": base,
               "plan": {"tag": "v1.2.0"}, "closeout": spec}
        return base, head, row, files

    def journal(self, row):
        # Store a genuine local Git commit at the read-only journal ref.
        self.git("checkout", "-q", "--orphan", "journal-fixture")
        self.git("rm", "-qrf", ".")
        self.write("journal.json", json.dumps({"format": 1, "intents": {row["intent_id"]: row}}))
        self.git("add", "journal.json")
        self.git("commit", "-qm", "journal")
        self.git("update-ref", "refs/remotes/origin/release-intent-journal", self.git("rev-parse", "HEAD"))
        self.git("checkout", "-q", "--detach", row["closeout"]["merged_source"])
        self.git("branch", "-D", "journal-fixture")

    def test_exact_stable_closeout_push_and_missing_or_wrong_receipt(self):
        base, head, row, files = self.metadata_merge()
        env = {"CI_EVENT_NAME": "push", "CI_REF": "refs/heads/v1", "CI_BEFORE_SHA": base}
        with chdir(self.repo), patch.dict(os.environ, env), \
                patch("release_intent.validate_intent", side_effect=lambda value: value), \
                patch("release_closeout.render", return_value=files):
            self.assertTrue(scope.classify()[0])  # absent journal
            self.journal(row)
            self.assertEqual(scope.classify(), (False, "STABLE_METADATA_CLOSEOUT", False))
            pending = copy.deepcopy(row)
            pending["closeout"]["stage"] = "MERGE_PENDING"
            self.journal(pending)
            self.assertEqual(scope.classify(), (False, "STABLE_METADATA_CLOSEOUT", False))
            for field, value in (("branch_sha", "b"*40), ("base", "c"*40),
                                 ("key", "d"*64), ("stage", "PR_PENDING"),
                                 ("before", {}), ("files", {})):
                bad = copy.deepcopy(row)
                bad["closeout"][field] = value
                self.journal(bad)
                self.assertTrue(scope.classify()[0], field)
            self.journal(row)
            with patch("release_intent.validate_intent", side_effect=ValueError("invalid receipt")):
                self.assertTrue(scope.classify()[0])
            with patch("release_closeout.render", return_value={}):
                self.assertTrue(scope.classify()[0])
            with patch.dict(os.environ, {"CI_EVENT_NAME": "workflow_dispatch"}):
                self.assertTrue(scope.classify()[0])
            with patch.dict(os.environ, {"CI_BEFORE_SHA": self.base}):
                self.assertTrue(scope.classify()[0])
            # Unrelated push or manual merge cannot use the original receipt.
            self.write("internal/product.go", "package internal\n")
            self.commit("internal/product.go")
            self.assertTrue(scope.classify()[0])
            self.git("checkout", "--detach", head)
            self.git("tag", "-d", "v1.2.0")
            self.assertTrue(scope.classify()[0])

    def test_exact_metadata_pr_and_event_identity(self):
        from release_repository import PRODUCTION
        base, head, row, files = self.metadata_merge()
        branch = row["closeout"]["branch_sha"]
        row["closeout"]["pr_number"] = 42
        repo = {"id": PRODUCTION.id}
        pr = {"number": 42, "state": "open", "draft": False,
              "body": "BoxWeave release intent: " + row["closeout"]["key"],
              "head": {"sha": branch, "ref": row["closeout"]["branch"], "repo": repo},
              "base": {"sha": base, "ref": "v1", "repo": repo}}
        event = {"repository": repo, "pull_request": pr}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps(event))
            env = {"CI_EVENT_NAME": "pull_request", "CI_REF": "refs/pull/42/merge",
                   "CI_BASE_REF": "v1", "GITHUB_EVENT_PATH": str(path)}
            with chdir(self.repo), patch.dict(os.environ, env), \
                    patch("release_intent.validate_intent", side_effect=lambda value: value), \
                    patch("release_closeout.render", return_value=files):
                self.git("update-ref", "refs/remotes/origin/v1", base)
                for stage in ("PR_PENDING", "MERGE_PENDING", "COMPLETE"):
                    current = copy.deepcopy(row)
                    current["closeout"]["stage"] = stage
                    self.journal(current)
                    self.git("checkout", "--detach", branch)
                    self.assertEqual(scope.classify(), (False, "STABLE_METADATA_CLOSEOUT", False), stage)
                # Finalize can observe the exact already-merged event.
                self.git("update-ref", "refs/remotes/origin/v1", head)
                self.assertEqual(scope.classify(), (False, "STABLE_METADATA_CLOSEOUT", False))
                for field, value in (("body", "foreign"), ("number", 43), ("draft", True),
                                     ("state", "closed"), ("head", {**pr["head"], "repo": {"id": 99}}),
                                     ("base", {**pr["base"], "sha": head})):
                    bad = copy.deepcopy(event)
                    bad["pull_request"][field] = value
                    path.write_text(json.dumps(bad))
                    self.assertTrue(scope.classify()[0], field)
                path.write_text(json.dumps(event))
                self.git("update-ref", "refs/remotes/origin/v1", base)
                self.write("VERSION", "1.2.1\n")
                self.commit("VERSION")
                self.assertTrue(scope.classify()[0])
                self.git("checkout", "--detach", branch)
                self.git("update-ref", "-d", "refs/remotes/origin/release-intent-journal")
                self.assertTrue(scope.classify()[0])

    def test_stable_version_pr_defer_only_exact_original(self):
        from release_intent import new_intent, apply_event
        from release_repository import PRODUCTION
        from test_release_intent import plan
        self.write("VERSION", "1.0.0\n")
        self.commit("VERSION")
        base = self.git("rev-parse", "HEAD")
        self.write("VERSION", "1.0.1\n")
        self.commit("VERSION")
        head = self.git("rev-parse", "HEAD")
        def intent(tag="v1.0.1"):
            row = new_intent(plan(base, tag), run_id=11, actor="fixture")
            for state, facts in (("BRANCH_PENDING", {}), ("BRANCH_READY", {"branch_sha": head}),
                                 ("PR_PENDING", {}), ("PR_READY", {"pr_number": 42})):
                row = apply_event(row, state, facts)
            return row
        def journal(row):
            def git_input(data, *args):
                return subprocess.check_output(["git", *args], cwd=self.repo, input=data).decode().strip()
            blob = git_input(json.dumps({"format": 1, "intents": {row["intent_id"]: row}}).encode(),
                             "hash-object", "-w", "--stdin")
            tree = git_input(f"100644 blob {blob}\\tjournal.json\\n".encode().replace(b"\\t", b"\t").replace(b"\\n", b"\n"), "mktree")
            commit = self.git("commit-tree", tree, "-m", "journal")
            self.git("update-ref", "refs/remotes/origin/release-intent-journal", commit)
        row = intent()
        repo = {"id": PRODUCTION.id}
        def event(row):
            return {"repository": repo, "pull_request": {
                "number": 42, "state": "open", "draft": False,
                "body": "BoxWeave release intent: " + row["intent_id"],
                "head": {"sha": head, "ref": row["branch"], "repo": repo},
                "base": {"sha": base, "ref": "v1", "repo": repo}}}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"event.json"
            file.write_text(json.dumps(event(row)))
            env = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": str(file),
                   "CI_EVENT_NAME": "pull_request", "CI_BASE_REF": "v1", "CI_REF": "refs/pull/42/merge"}
            with chdir(self.repo), patch.dict(os.environ, env):
                self.git("update-ref", "refs/remotes/origin/v1", base)
                self.assertFalse(scope.stable_version_preparation_pr())
                journal(row)
                self.assertTrue(scope.stable_version_preparation_pr())
                self.assertTrue(scope.classify()[0])  # required quality remains full
                output=Path(tmp)/"outputs"
                with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), \
                        patch.object(sys, "argv", [str(CHECKER), "--distribution"]):
                    scope.main()
                values=dict(line.split("=",1) for line in output.read_text().splitlines())
                self.assertEqual((values["full"], values["build"]), ("true","false"))
                for key, value in (("number", 43), ("body", "foreign"), ("draft", True),
                                   ("head", {**event(row)["pull_request"]["head"], "repo": {"id": 99}})):
                    bad = event(row)
                    bad["pull_request"][key] = value
                    file.write_text(json.dumps(bad))
                    self.assertFalse(scope.stable_version_preparation_pr(), key)
                rc = intent("v1.0.1-rc.1")
                journal(rc)
                file.write_text(json.dumps(event(rc)))
                self.assertFalse(scope.stable_version_preparation_pr())
                journal(row)
                file.write_text(json.dumps(event(row)))
                self.git("update-ref", "refs/remotes/origin/v1", head)
                self.assertFalse(scope.stable_version_preparation_pr())  # not an exact merge
                self.git("update-ref", "refs/remotes/origin/v1", base)
                self.write("README.md", "product delta\n")
                self.commit("README.md")
                self.assertFalse(scope.stable_version_preparation_pr())
                self.git("checkout", "--detach", head)
                self.assertTrue(scope.stable_version_preparation_pr())
                self.git("update-ref", "-d", "refs/remotes/origin/release-intent-journal")
                self.assertFalse(scope.stable_version_preparation_pr())

    def test_stable_version_merge_defers_only_speculative_build(self):
        from release_intent import new_intent, apply_event
        from release_repository import PRODUCTION
        from test_release_intent import plan
        self.write("VERSION", "1.0.0\n")
        self.commit("VERSION")
        base = self.git("rev-parse", "HEAD")
        self.write("VERSION", "1.0.1\n")
        self.commit("VERSION")
        branch = self.git("rev-parse", "HEAD")
        tree = self.git("rev-parse", branch + "^{tree}")
        merged = self.git("commit-tree", tree, "-p", base, "-p", branch, "-m", "merge VERSION")
        self.git("checkout", "--detach", merged)
        self.git("update-ref", "refs/remotes/origin/v1", merged)
        row = new_intent(plan(base, "v1.0.1"), run_id=11, actor="fixture")
        for state, facts in (("BRANCH_PENDING", {}), ("BRANCH_READY", {"branch_sha": branch}),
                             ("PR_PENDING", {}), ("PR_READY", {"pr_number": 42})):
            row = apply_event(row, state, facts)

        def journal(*rows):
            def git_input(data, *args):
                return subprocess.check_output(["git", *args], cwd=self.repo, input=data).decode().strip()
            blob = git_input(json.dumps({"format": 1, "intents": dict(rows)}).encode(),
                             "hash-object", "-w", "--stdin")
            tree = git_input(f"100644 blob {blob}\tjournal.json\n".encode(), "mktree")
            commit = self.git("commit-tree", tree, "-m", "journal")
            self.git("update-ref", "refs/remotes/origin/release-intent-journal", commit)

        event = {"repository": {"id": PRODUCTION.id}, "ref": "refs/heads/v1",
                 "before": base, "after": merged, "forced": False,
                 "created": False, "deleted": False}
        with tempfile.TemporaryDirectory() as tmp, chdir(self.repo):
            event_file = Path(tmp) / "event.json"
            event_file.write_text(json.dumps(event))
            output = Path(tmp) / "output"
            env = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/v1",
                   "GITHUB_REF_PROTECTED": "true", "GITHUB_RUN_ATTEMPT": "1",
                   "GITHUB_SHA": merged, "GITHUB_EVENT_PATH": str(event_file),
                   "CI_EVENT_NAME": "push", "CI_REF": "refs/heads/v1",
                   "CI_BEFORE_SHA": base, "GITHUB_OUTPUT": str(output)}
            with patch.dict(os.environ, env):
                self.assertFalse(scope.stable_version_preparation_push())
                journal((row["intent_id"], row))
                self.assertFalse(scope.stable_version_preparation_push())  # not authorized to merge
                pending = apply_event(row, "MERGE_PENDING", {})
                journal((row["intent_id"], pending))
                self.assertTrue(scope.stable_version_preparation_push())  # merge readback can lag
                ready = apply_event(pending, "SOURCE_READY", {"merged_source": merged})
                journal((row["intent_id"], ready))
                self.assertTrue(scope.stable_version_preparation_push())
                self.assertEqual(scope.classify(), (True, "PROTECTED_OR_RELEASE_FULL", True))
                with patch.object(sys, "argv", [str(CHECKER), "--distribution"]):
                    scope.main()
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual((values["full"], values["catalog"], values["build"]), ("true", "true", "false"))
                for key, value in (("forced", True), ("created", True), ("deleted", True),
                                   ("before", branch), ("after", branch), ("ref", "refs/heads/other"),
                                   ("repository", {"id": 99})):
                    event_file.write_text(json.dumps({**event, key: value}))
                    self.assertFalse(scope.stable_version_preparation_push(), key)
                event_file.write_text(json.dumps(event))
                for key, value in (("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_REF_PROTECTED", "false"),
                                   ("GITHUB_EVENT_NAME", "workflow_dispatch"), ("GITHUB_SHA", branch)):
                    with patch.dict(os.environ, {key: value}):
                        self.assertFalse(scope.stable_version_preparation_push(), key)
                wrong = apply_event(pending, "SOURCE_READY", {"merged_source": branch})
                journal((row["intent_id"], wrong))
                self.assertFalse(scope.stable_version_preparation_push())
                journal((row["intent_id"], ready), ("f"*64, ready))
                self.assertFalse(scope.stable_version_preparation_push())
                journal((row["intent_id"], ready))
                self.git("update-ref", "refs/remotes/origin/v1", branch)
                self.assertFalse(scope.stable_version_preparation_push())
                self.git("update-ref", "refs/remotes/origin/v1", merged)
                self.git("checkout", "--detach", branch)
                self.assertFalse(scope.stable_version_preparation_push())
                self.git("checkout", "--detach", merged)
                self.git("update-ref", "-d", "refs/remotes/origin/release-intent-journal")
                output.unlink()
                with patch.object(sys, "argv", [str(CHECKER), "--distribution"]):
                    scope.main()
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual((values["full"], values["build"]), ("true", "true"))

    def native_event(self, **changes):
        from release_repository import PRODUCTION
        repo = {"id": PRODUCTION.id}
        return {"action": "synchronize", "repository": repo, "pull_request": {
            "number": 42, "state": "open",
            "base": {"sha": self.base, "ref": "v1", "repo": repo},
            "head": {"sha": self.git("rev-parse", "HEAD"), "ref": "fix/fixture", "repo": repo},
            **changes}}

    def native_result(self, *, specialty=False, event=None, **env):
        event_file = self.repo / ".git" / "event.json"
        event_file.write_text(json.dumps(self.native_event() if event is None else event))
        values = {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_REF": "refs/pull/42/merge",
                  "GITHUB_EVENT_PATH": str(event_file), "GITHUB_RUN_ATTEMPT": "1",
                  "BW_NATIVE_FORCE_FULL": "", "BW_SOURCE_FORCE_FULL": "", **env}
        with chdir(self.repo), patch.dict(os.environ, values):
            return scope.native_impact(specialty=specialty)

    def test_draft_and_ready_execute_same_applicable_native_suite(self):
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("internal/native/fixture.go", "package native")
        self.commit("internal/native/fixture.go")
        for specialty in (False, True):
            for draft in (True, False):
                for action in ("opened", "synchronize", "reopened"):
                    event = {**self.native_event(draft=draft), "action": action}
                    self.assertEqual(self.native_result(specialty=specialty, event=event),
                                     "EXECUTE_IMPACT_OR_UNKNOWN")
                    self.assertEqual(self.native_result(specialty=specialty, event=event,
                                                        GITHUB_RUN_ATTEMPT="2"),
                                     "EXECUTE_RERUN_OR_UNKNOWN")
                    self.assertEqual(self.native_result(specialty=specialty, event=event,
                                                        BW_NATIVE_FORCE_FULL="1"),
                                     "EXECUTE_FORCED")
            # Status-only events are not scheduled; if an unexpected event
            # reaches the classifier, it cannot obtain a scope exclusion.
            ready_event = {**self.native_event(draft=False), "action": "ready_for_review"}
            self.assertEqual(self.native_result(specialty=specialty, event=ready_event),
                             "EXECUTE_UNVERIFIABLE")
            bad = self.native_event(draft=True)
            bad["pull_request"]["head"]["repo"] = {"id": 99}
            self.assertEqual(self.native_result(specialty=specialty, event=bad),
                             "EXECUTE_UNVERIFIABLE")
        self.git("update-ref", "refs/remotes/origin/v1", self.git("rev-parse", "HEAD"))
        self.assertEqual(self.native_result(event=self.native_event(draft=True)),
                         "EXECUTE_UNVERIFIABLE")

    def test_native_draft_docs_keep_existing_scope(self):
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("docs/example.md", "documentation")
        self.commit("docs/example.md")
        for specialty in (False, True):
            self.assertEqual(self.native_result(specialty=specialty, event=self.native_event(draft=True)),
                             "DEFERRED_DOCS_ONLY")
            self.assertEqual(self.native_result(specialty=specialty, event={
                **self.native_event(draft=False), "action": "synchronize"}), "DEFERRED_DOCS_ONLY")
            self.assertEqual(self.native_result(specialty=specialty, event={
                **self.native_event(draft=False), "action": "ready_for_review"}), "EXECUTE_UNVERIFIABLE")
        self.write("internal/native/fixture.md", "unreviewed native input")
        self.commit("internal/native/fixture.md")
        for specialty in (False, True):
            self.assertEqual(self.native_result(specialty=specialty, event=self.native_event(draft=True)),
                             "EXECUTE_IMPACT_OR_UNKNOWN")

    def test_native_whole_pr_and_safe_deferral(self):
        offline = "scripts/release_dry_run.py"
        shared = "scripts/release_plan.py"
        for name in (offline, shared):
            self.write(name, "baseline")
        self.git("add", ".")
        self.git("commit", "-qm", "native baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("docs/example.md", "new document")
        self.commit("docs/example.md")
        self.assertEqual(self.native_result(), "DEFERRED_DOCS_ONLY")
        self.write(offline, "changed")
        self.commit(offline)
        self.assertEqual(self.native_result(), "DEFERRED_RELEASE_CONTROL_ONLY")
        self.assertEqual(self.native_result(specialty=True), "DEFERRED_RELEASE_CONTROL_ONLY")
        self.assertEqual(self.native_result(BW_NATIVE_FORCE_FULL="1"), "EXECUTE_FORCED")
        self.assertEqual(self.native_result(GITHUB_RUN_ATTEMPT="2"), "EXECUTE_RERUN_OR_UNKNOWN")
        self.write(shared, "changed")
        self.commit(shared)
        self.assertEqual(self.native_result(), "EXECUTE_IMPACT_OR_UNKNOWN")
        self.assertEqual(self.native_result(specialty=True), "DEFERRED_RELEASE_CONTROL_ONLY")
        self.write("internal/native/new.go", "package native")
        self.commit("internal/native/new.go")
        for specialty in (False, True):
            self.assertEqual(self.native_result(specialty=specialty), "EXECUTE_IMPACT_OR_UNKNOWN")
        self.write("docs/later.md", "later")
        self.commit("docs/later.md")
        self.assertEqual(self.native_result(), "EXECUTE_IMPACT_OR_UNKNOWN")

    def test_native_unknown_and_exact_identity_fallback(self):
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("docs/example.md", "document")
        self.commit("docs/example.md")
        event = self.native_event()
        for field, value in (("number", 43), ("state", "closed"),
                             ("head", {**event["pull_request"]["head"], "repo": {"id": 99}}),
                             ("head", {**event["pull_request"]["head"], "sha": self.base}),
                             ("head", {**event["pull_request"]["head"], "ref": "release/v1.4.0-rc.1"})):
            bad = self.native_event(**{field: value})
            self.assertEqual(self.native_result(event=bad), "EXECUTE_UNVERIFIABLE", field)
        self.assertEqual(self.native_result(GITHUB_EVENT_NAME="workflow_dispatch"), "EXECUTE_UNVERIFIABLE")
        self.git("update-ref", "refs/remotes/origin/v1", self.git("rev-parse", "HEAD"))
        self.assertEqual(self.native_result(), "EXECUTE_UNVERIFIABLE")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("scripts/release_unknown.py", "new controller")
        self.commit("scripts/release_unknown.py")
        self.assertEqual(self.native_result(), "EXECUTE_IMPACT_OR_UNKNOWN")
        self.assertEqual(self.native_result(specialty=True), "EXECUTE_IMPACT_OR_UNKNOWN")

    def test_native_workflow_fixture_mode_and_symlink_are_full(self):
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        for name in (".github/workflows/quality-gate.yml", "scripts/release_licenses.py",
                     "scripts/mcp_testkit.py", "go.sum", "VERSION", "scripts/ci_change_scope.py"):
            with self.subTest(name=name):
                self.git("reset", "--hard", self.base)
                self.write(name, "changed")
                self.commit(name)
                for specialty in (False, True):
                    self.assertEqual(self.native_result(specialty=specialty), "EXECUTE_IMPACT_OR_UNKNOWN")
        self.git("reset", "--hard", self.base)
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs/link.md").symlink_to("../README.md")
        self.commit("docs/link.md")
        self.assertEqual(self.native_result(), "EXECUTE_UNVERIFIABLE")
        self.git("reset", "--hard", self.base)
        (self.repo / "README.md").chmod(0o755)
        self.commit("README.md")
        self.assertEqual(self.native_result(), "EXECUTE_UNVERIFIABLE")

    def test_shared_independent_python_plan_and_whole_pr_obligations(self):
        offline = "scripts/release_dry_run.py"
        developer = "dev/doc_audit.py"
        skill = ".agents/skills/boxweave-verification/SKILL.md"
        for name in (offline, developer, skill):
            self.write(name, "baseline\n")
        self.git("add", ".")
        self.git("commit", "-qm", "independent baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        def result():
            return self.classify(event="pull_request", ref="refs/pull/42/merge", base_ref="v1")
        for name in (offline, developer, skill):
            self.write(name, "changed\n")
            self.commit(name)
            self.assertEqual(result()["reason"], "INDEPENDENT_PYTHON")
            self.assertEqual((result()["full"], result()["python"], result()["catalog"]),
                             ("false", "true", "false"))
        for specialty in (False, True):
            self.assertEqual(self.native_result(specialty=specialty), "DEFERRED_INDEPENDENT_PYTHON")
        self.write("internal/state/fixture.go", "package state\n")
        self.commit("internal/state/fixture.go")
        self.write(developer, "second edit\n")
        self.commit(developer)
        self.assertEqual((result()["full"], result()["python"]), ("true", "true"))
        self.assertEqual(self.native_result(), "EXECUTE_IMPACT_OR_UNKNOWN")

    def test_independent_scope_new_deleted_shared_and_forced_are_full(self):
        name = "dev/doc_audit.py"
        self.write(name, "baseline\n")
        self.commit(name)
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        def result():
            return self.classify(event="pull_request", ref="refs/pull/42/merge", base_ref="v1")
        self.write(name, "changed\n")
        self.commit(name)
        self.assertEqual(result()["full"], "false")
        event_file = self.repo / ".git" / "event.json"
        event_file.write_text(json.dumps(self.native_event()))
        env = {"CI_EVENT_NAME": "pull_request", "CI_REF": "refs/pull/42/merge",
               "CI_BASE_REF": "v1", "GITHUB_EVENT_NAME": "pull_request",
               "GITHUB_REF": "refs/pull/42/merge", "GITHUB_EVENT_PATH": str(event_file),
               "GITHUB_RUN_ATTEMPT": "1", "BW_SOURCE_FORCE_FULL": "1"}
        with chdir(self.repo), patch.dict(os.environ, env):
            self.assertEqual(scope.classify(), (True, "SOURCE_FORCED_FULL", True))
        for path in ("scripts/new.py", "scripts/release_licenses.py",
                     "scripts/ci_change_scope.py", "internal/native/fixture.md",
                     ".github/workflows/quality-gate.yml", "VERSION"):
            self.git("reset", "--hard", self.base)
            self.write(path, "new input\n")
            self.commit(path)
            self.assertEqual(result()["full"], "true", path)
        self.git("reset", "--hard", self.base)
        self.git("rm", name)
        self.git("commit", "-qm", "delete independent code")
        self.assertEqual(result()["full"], "true")
        self.git("reset", "--hard", self.base)
        self.write(name, "changed\n")
        self.commit(name)
        self.git("update-ref", "refs/remotes/origin/v1", self.git("rev-parse", "HEAD"))
        self.assertEqual(result()["full"], "true")

    def test_native_workflow_routes_and_independent_schema(self):
        root = CHECKER.resolve().parents[1] / ".github/workflows"
        for name in ("v1-s2-native.yml", "v1-forward-install-policy.yml", "v1-schema-evolution-installed.yml"):
            body = (root / name).read_text()
            pr = body.split("  pull_request:", 1)[1].split("concurrency:", 1)[0]
            self.assertNotIn("    paths:", pr)
            self.assertIn("types: [opened, synchronize, reopened]", pr)
            self.assertNotIn("ready_for_review", pr)
            self.assertIn("github.run_attempt == '1'", body)
            self.assertIn("github.event.before != github.event.after", body)
            self.assertIn("github.event.after == github.event.pull_request.head.sha", body)
            self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", body)
            self.assertIn("!startsWith(github.event.pull_request.head.ref, 'release-intent/')", body)
            self.assertIn("!startsWith(github.event.pull_request.head.ref, 'release/')", body)
            self.assertIn("format('run-{0}-{1}', github.run_id, github.run_attempt)", body)
            self.assertIn("BW_NATIVE_FORCE_FULL", body)
            self.assertNotIn("BW_SOURCE_FORCE_FULL", body)
        schema = (root / "v1-schema-evolution-installed.yml").read_text()
        self.assertEqual(schema.count("needs: impact-scope"), 1)
        self.assertIn("source: ['fresh-v10']", schema)
        self.assertNotIn("SCHEMA_SOURCE: demo-v9", schema)
        self.assertNotIn("needs: upgrade_", schema)
        for version in ("1.2.0", "1.1.0", "1.0.0", "1.3.2"):
            self.assertNotIn(version, schema)
        self.assertNotIn("LAYOUT_V1_INSTALLED_REFUSAL=PASS", schema)
        self.assertIn("E3A_INSTALLED_SCHEMA_EVOLUTION=PASS", schema)
        self.assertIn("E3A_INSTALLED_SAME_SCHEMA_DOWNGRADE=PASS", schema)
        forward = (root / "v1-forward-install-policy.yml").read_text()
        self.assertIn("mode: [fresh]", forward)
        self.assertNotIn("compression-upgrade", forward)
        self.assertNotIn("interception-upgrade", forward)
        self.assertIn("FORWARD_INSTALL_INCOMPATIBLE_SCHEMA_PRESERVED", forward)
        quality = (root / "quality-gate.yml").read_text()
        pr = quality.split("  pull_request:", 1)[1].split("  workflow_dispatch:", 1)[0]
        self.assertIn("types: [opened, synchronize, reopened]", pr)
        self.assertNotIn("ready_for_review", pr)
        self.assertNotIn("    paths:", pr)
        self.assertNotIn("cancel-in-progress: true", quality)
        self.assertIn("cancel-in-progress: false", (root / "v1-release-orchestration.yml").read_text())

    def test_release_branch_runs_full_even_for_docs(self) -> None:
        self.write("README.md", "updated\n")
        self.commit("README.md")
        self.assertEqual(self.classify(ref="refs/heads/release/v1.0.0-rc.8")["full"], "true")

    def test_manual_dispatch_runs_full(self) -> None:
        self.write("README.md", "updated\n")
        self.commit("README.md")
        self.assertEqual(self.classify(event="workflow_dispatch")["full"], "true")

    def test_pull_request_includes_entire_diff_not_last_commit(self) -> None:
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("internal/changed.go", "package internal\n")
        self.commit("internal/changed.go")
        self.write("README.md", "last commit is docs\n")
        self.commit("README.md")
        self.assertEqual(self.classify(event="pull_request", ref="refs/pull/42/merge",
                                       base_ref="v1")["full"], "true")

    def test_pull_request_docs_only_is_light(self) -> None:
        self.git("update-ref", "refs/remotes/origin/v1", self.base)
        self.write("README.md", "changed docs\n")
        self.commit("README.md")
        self.assertEqual(self.classify(event="pull_request", ref="refs/pull/42/merge",
                                       base_ref="v1")["full"], "false")


if __name__ == "__main__":
    unittest.main()
