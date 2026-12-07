"""Cross-skill navigation, independent identity and distribution regressions."""
import argparse
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


def discover(query, paths=None, limit=3):
    result, code = context.run(argparse.Namespace(
        path=paths or [], query=query, limit=limit, all=False, compact=True), ROOT)
    if code:
        raise AssertionError(result)
    return [item["id"] for item in result["assets"]]


class SkillIntegrationTests(unittest.TestCase):
    def test_weak_unrelated_free_text(self):
        for query in (
            "Optimize a Python function that runs in CI",
            "inspect the network of my home router",
            "debug a failed Docker build in my own app",
            "read a cardboard box label",
            "compare backup options for a personal laptop",
        ):
            with self.subTest(query=query):
                self.assertEqual(discover(query), [])

    def test_task_subject_distinguishes_product_transfer(self):
        cases = (
            ("Use my owned Box to transfer application files via MCP", "skill.boxweave-usage"),
            ("我的 Box 文件上传失败，先排查", "skill.boxweave-diagnostics"),
            ("Move a source patch to my Box for BoxWeave development", "skill.box-development"),
            ("Use BoxWeave to run my own CI pipeline", "skill.boxweave-usage"),
            ("BoxWeave product usage", "skill.boxweave-usage"),
        )
        for query, first in cases:
            with self.subTest(query=query):
                ids = discover(query, limit=8)
                self.assertEqual(ids[0], first, ids)
                if first != "skill.box-development":
                    self.assertNotIn("skill.box-development", ids)
                self.assertNotIn("skill.bdh-optimize", ids)

    def test_distribution_is_a_lookup_not_activation(self):
        for query in ("list the BoxWeave skills", "Check whether a new BoxWeave Skill copy is out of date",
                      "BoxWeave 技能安装"):
            with self.subTest(query=query):
                self.assertEqual(discover(query), ["knowledge.skill-distribution"])
        self.assertEqual(discover("BDH优化"), ["skill.bdh-optimize"])
        self.assertNotIn("skill.ci-optimization",
                         discover("explain BDH optimization in the context of CI performance"))

    def test_all_current_canonical_identities_and_compatibility_locators(self):
        rows = {a["id"]: a for a in context.assets(ROOT)}
        skills = sorted((ROOT / ".agents/skills").glob("*/SKILL.md"))
        self.assertTrue(skills)
        for path in skills:
            name = path.parent.name
            rel = path.relative_to(ROOT).as_posix()
            with self.subTest(skill=name):
                row = rows["skill." + name]
                self.assertEqual(row["canonical_path"], rel)
                self.assertEqual(context.skill_header(path)[0], name)
                self.assertIn(rel, (ROOT / f".claude/skills/{name}/SKILL.md").read_text())
                self.assertEqual(row["paths"].count(rel), 1)

    def test_current_skill_description_plain_scalar_is_portable(self):
        # The optional locator reads a small metadata subset, not full YAML.
        # Keep current single-line metadata valid for independent YAML parsers.
        for directory in (".agents/skills", ".claude/skills"):
            for path in (ROOT / directory).glob("*/SKILL.md"):
                with self.subTest(path=path.relative_to(ROOT)):
                    header = path.read_text(encoding="utf-8").split("---", 2)[1]
                    raw = next(line[len("description: "):] for line in header.splitlines()
                               if line.startswith("description: "))
                    name, desc = context.skill_header(path)
                    self.assertEqual(name, path.parent.name)
                    self.assertTrue(1 <= len(desc) <= 1024)
                    if raw.startswith('"'):
                        import json
                        self.assertEqual(json.loads(raw), desc)
                    elif raw.startswith("'"):
                        self.assertTrue(raw.endswith("'"))
                        self.assertEqual(raw[1:-1].replace("''", "'"), desc)
                    else:
                        self.assertNotIn(": ", raw)
                        self.assertNotIn(" #", raw)

    def test_existing_direct_and_mixed_routes(self):
        for query, first in (
            ("CI failure", "skill.verification"),
            ("MCP file contract", "knowledge.mcp-contracts"),
            ("Change the BoxWeave MCP response schema and optimize CI cost", "skill.mcp-development"),
        ):
            with self.subTest(query=query):
                self.assertEqual(discover(query)[0], first)
        self.assertIn("skill.ci-optimization", discover(
            "Change the BoxWeave MCP response schema and optimize CI cost"))
        # A failed CI after an interface edit is not itself a live
        # controller/schema mismatch. Generic failure must not add that route.
        ids = discover("CI failure after changing the BoxWeave MCP schema", limit=8)
        self.assertEqual(ids[0], "skill.verification", ids)
        self.assertNotIn("skill.boxweave-diagnostics", ids)
        self.assertIn("knowledge.mcp-contracts", ids)
        self.assertTrue(discover("MCP"))
        self.assertTrue(discover("", paths=["internal/control/server.go"]))


if __name__ == "__main__":
    unittest.main()
