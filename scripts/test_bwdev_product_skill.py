"""Product skill routing and standalone package structure (not Agent activation)."""
import argparse
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


class ProductSkillTests(unittest.TestCase):
    def test_product_intents_and_unrelated_controls(self):
        cases = (
            ("Create a persistent Linux workspace for my application, not to develop BoxWeave",
             "skill.boxweave-usage"),
            ("选择 Volume、Snapshot、Backup 来保护我自己的项目数据", "skill.boxweave-usage"),
            ("What is BoxWeave able to do with MCP, and what are its limits?", "skill.boxweave-usage"),
            ("使用 BoxWeave 管理我的应用", "skill.boxweave-usage"),
            ("Choose a snapshot or backup for application data in my Box", "skill.boxweave-usage"),
            ("Develop BoxWeave using a nested controller and transfer the source", "skill.box-development"),
            ("Diagnose CI failure and first failed job step", "skill.verification"),
            ("Resume a dirty workspace and recover an original Operation", "skill.task-resume"),
            ("BDH优化", "skill.bdh-optimize"),
            ("Explain BDH optimization without making changes", None),
            ("Plan a family calendar", None),
            ("Optimize a Python function in an unrelated project", None),
        )
        for query, expected in cases:
            with self.subTest(query=query):
                result, code = context.run(argparse.Namespace(
                    path=[], query=query, limit=3, all=False, compact=True), ROOT)
                self.assertEqual(code, 0)
                ids = [item["id"] for item in result["assets"]]
                self.assertEqual(ids[:1] if expected else ids, [expected] if expected else [])
                if expected != "skill.bdh-optimize":
                    self.assertNotIn("skill.bdh-optimize", ids)

    def test_canonical_identity_and_portable_references(self):
        asset_id = "skill.boxweave-usage"
        path = ".agents/skills/boxweave-usage/SKILL.md"
        rows = [item for item in context.assets(ROOT) if item["id"] == asset_id]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["canonical_path"], path)
        self.assertEqual(rows[0]["paths"], [path])
        self.assertIn(path, (ROOT / ".claude/skills/boxweave-usage/SKILL.md").read_text())
        source = ROOT / ".agents/skills/boxweave-usage"
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / source.name
            shutil.copytree(source, package, symlinks=True)
            self.assertEqual(context.skill_header(package / "SKILL.md")[0], source.name)
            files = [p for p in package.rglob("*") if p.is_file()]
            self.assertTrue(files)
            for p in package.rglob("*"):
                self.assertFalse(p.is_symlink(), p)
            for p in files:
                if p.suffix != ".md":
                    continue
                for link in context.LINK.findall(p.read_text(encoding="utf-8")):
                    target = urlsplit(link)
                    if target.scheme or target.netloc or not target.path:
                        continue
                    resolved = (p.parent / unquote(target.path)).resolve()
                    self.assertTrue(resolved.is_relative_to(package.resolve()), link)
                    self.assertTrue(resolved.is_file(), link)


if __name__ == "__main__":
    unittest.main()
