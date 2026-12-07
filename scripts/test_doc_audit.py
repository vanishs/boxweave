"""Offline regression fixtures for the optional advisory documentation audit."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
import doc_audit


class DocAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.put(doc_audit.SCHEMA, "const SchemaVersion = 8\n")
        self.put(doc_audit.SELECTOR, "v1.0.2\n")
        self.put(doc_audit.DISCOVERY, 'expected := []string{"box_create", "box_get"}\n')

    def put(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", "--", path], cwd=self.root, check=True)

    def run_audit(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = doc_audit.main(["--json", *args], root=self.root)
        self.assertEqual(result, 0)
        return json.loads(out.getvalue())

    def test_sources_catalog_and_current_claims(self):
        self.put(doc_audit.CATALOG,
                 "# Catalog\n\n## Public catalog — 3 tools\n"
                 "| `box_create` | Mutation | Create |\n"
                 "| `box_create` | Mutation | Duplicate |\n"
                 "| `box_fake` | Read | Unknown |\n")
        self.put("README.md",
                 "Current schema version: 7\n"
                 "Current stable release is v1.0.1\n"
                 "Current MCP inventory: 9 tools\n"
                 "Historical schema 6 was deployed.\n"
                 "Previous current schema 6 was observed.\n"
                 "Current stable release v1.0.0-rc.1 is a historical example.\n")
        result = self.run_audit()
        self.assertEqual(result["facts"], {"schema": "8", "stable": "v1.0.2", "tool_count": "2"})
        kinds = [r["kind"] for r in result["findings"]]
        self.assertEqual(kinds.count("fact_drift"), 4)
        self.assertIn("catalog_duplicate", kinds)
        self.assertIn("catalog_inventory", kinds)
        self.assertIn("catalog_count", kinds)
        self.assertFalse(result["unavailable_fact_sources"])

    def test_links_anchors_code_and_historical_scope(self):
        self.put("docs/current.md",
                 "# Same heading\n# Same heading\n"
                 "[valid](#same-heading-1) [bad](#missing)\n"
                 "[missing file](absent.md) [directory](history/)\n"
                 "[old anchor](history/old.md#old-heading)\n"
                 "[escaped](space%20name.md#hello-world)\n"
                 "[reference]: history/old.md#old-heading\n"
                 "[external](https://example.invalid/does-not-exist)\n"
                 "```md\n[example](no-file.md)\nCurrent schema 1\n```\n")
        self.put("docs/space name.md", "# Hello world\n")
        self.put("docs/history/old.md", "# Old heading\nCurrent schema 1\n[old broken](missing.md)\n")
        self.put("docs/history/unreferenced.md", "# Unreferenced\n")
        original = doc_audit.read
        read_paths = []

        def observe(root, path):
            read_paths.append(path)
            return original(root, path)

        with patch.object(doc_audit, "read", side_effect=observe):
            current = self.run_audit()
        self.assertEqual(current["documents_checked"], 2)
        self.assertEqual([x["kind"] for x in current["findings"]], ["missing_anchor", "missing_path"])
        self.assertIn("docs/history/old.md", read_paths)
        self.assertNotIn("docs/history/unreferenced.md", read_paths)
        full = self.run_audit("--include-history")
        self.assertEqual(full["documents_checked"], 4)
        self.assertEqual(len(full["findings"]), 3)
        self.assertFalse(any(x["kind"] == "fact_drift" for x in full["findings"]))
        only = self.run_audit("docs/history/old.md")
        self.assertEqual(only["documents_checked"], 1)
        self.assertEqual([x["kind"] for x in only["findings"]], ["missing_path"])

    def test_duplicates_against_current_docs_and_selected_report(self):
        paragraph = ("**Useful explanation:** " + "A reliable current contract needs clear ownership and matching evidence. " * 3).strip()
        self.put("README.md", paragraph + "\n")
        self.put("docs/guide.md", paragraph.replace(" matching ", " matching\n") + "\n")
        self.put("docs/history/old.md", paragraph + "\n")
        result = self.run_audit("README.md")
        self.assertEqual(result["documents_checked"], 1)
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["findings"][0]["kind"], "duplicate_prose")
        self.assertIn("docs/guide.md:1", result["findings"][0]["detail"])
        self.assertNotIn("history/", result["findings"][0]["detail"])
        self.assertEqual(len(self.run_audit()["findings"]), 2)

    def test_source_changes_and_unavailable_are_reported_not_guessed(self):
        self.put(doc_audit.SCHEMA, "const RenamedSchemaVersion = 99\n")
        self.put("README.md", "Current schema version: 7\n")
        result = self.run_audit()
        self.assertNotIn("schema", result["facts"])
        self.assertEqual(len(result["unavailable_fact_sources"]), 1)
        self.assertFalse(result["findings"])

    def test_retained_skills_and_archives_are_historical_but_explicitly_readable(self):
        retained = ["dev/skills/box-development/SKILL.md", "dev/skills/task-resume/SKILL.md",
                    "dev/skills/verification/SKILL.md", "dev/skills/continuous-learning/SKILL.md",
                    "dev/skills/harness-improver/SKILL.md", "dev/legacy/p9/README.md"]
        for path in retained:
            self.put(path, "# Original\n[old link](missing.md)\n")
        self.put(".agents/skills/boxweave-verification/SKILL.md", "# Canonical\n")
        original = doc_audit.read
        observed = []
        def read(root, path):
            observed.append(path)
            return original(root, path)
        with patch.object(doc_audit, "read", side_effect=read):
            current = self.run_audit()
        self.assertEqual(current["documents_checked"], 1)
        self.assertFalse(current["findings"])
        self.assertTrue(set(retained).isdisjoint(observed))
        for path in retained:
            result = self.run_audit(path)
            self.assertEqual(result["documents_checked"], 1)
            self.assertEqual([x["kind"] for x in result["findings"]], ["missing_path"])

    def test_invalid_scope_exit_two_and_no_mutation(self):
        self.put("README.md", "[broken](absent.md)\n")
        before = (self.root / "README.md").read_bytes()
        before_git = subprocess.check_output(["git", "status", "--porcelain"], cwd=self.root)
        self.assertEqual(len(self.run_audit()["findings"]), 1)
        self.assertEqual((self.root / "README.md").read_bytes(), before)
        self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=self.root), before_git)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            doc_audit.main(["not-tracked.md"], root=self.root)
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
