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
        self.assertEqual({p.parent.name for p in skills},
                         {p.parent.name for p in (ROOT / ".claude/skills").glob("*/SKILL.md")})
        self.assertEqual(len(skills), len({context.skill_asset_id(p.parent.name) for p in skills}))
        self.assertTrue(all(p.parent.name.startswith("boxweave-") for p in skills))
        for path in skills:
            name = path.parent.name
            rel = path.relative_to(ROOT).as_posix()
            with self.subTest(skill=name):
                row = rows[context.skill_asset_id(name)]
                self.assertEqual(row["canonical_path"], rel)
                self.assertEqual(context.skill_header(path)[0], name)
                self.assertIn(rel, (ROOT / f".claude/skills/{name}/SKILL.md").read_text())
                self.assertEqual(row["paths"].count(rel), 1)

    def test_renamed_client_names_preserve_stable_ids_and_old_path_lookup(self):
        rows = {a["id"]: a for a in context.assets(ROOT)}
        expected = {
            "box-development": "boxweave-dev-environment",
            "mcp-development": "boxweave-mcp-development",
            "verification": "boxweave-verification",
            "ci-optimization": "boxweave-ci-optimization",
            "task-resume": "boxweave-task-resume",
            "bdh-optimize": "boxweave-bdh-optimization",
        }
        self.assertEqual(context.SKILL_RENAMES, expected)
        for old, new in expected.items():
            with self.subTest(old=old, new=new):
                self.assertEqual(context.skill_asset_id(new), "skill." + old)
                old_path = f".agents/skills/{old}/SKILL.md"
                new_path = f".agents/skills/{new}/SKILL.md"
                self.assertEqual(rows["skill." + old]["canonical_path"], new_path)
                self.assertFalse((ROOT / old_path).exists())
                self.assertFalse((ROOT / f".claude/skills/{old}/SKILL.md").exists())
                self.assertEqual(context.current_skill_path(old_path), new_path)
                self.assertEqual(context.current_skill_path(f"dev/skills/{old}/SKILL.md"),
                                 f"dev/skills/{old}/SKILL.md")
                self.assertEqual(discover("", paths=[old_path]), discover("", paths=[new_path]))
                if old != "bdh-optimize":
                    self.assertEqual(discover(old)[0], "skill." + old)
                    self.assertEqual(discover(new)[0], "skill." + old)
                else:
                    for query in (old, new, "explain " + new):
                        self.assertNotIn("skill.bdh-optimize", discover(query))
        self.assertEqual(discover("BDH优化"), ["skill.bdh-optimize"])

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

    def test_explicit_foreign_target_and_local_scope(self):
        for query in (
            "Design a new MCP schema for a completely different server, not BoxWeave",
            "Optimize GitHub Actions runner costs for an unrelated repository, not BoxWeave",
            "Diagnose networking on my physical home router, not a BoxWeave controller",
            "修改另一个项目的 MCP 接口兼容性，与 BoxWeave 无关",
            "change MCP tool schema for another unrelated server",
        ):
            with self.subTest(query=query):
                self.assertEqual(discover(query), [])
        self.assertTrue(discover("MCP schema for another server", paths=["internal/control/server.go"]))
        self.assertEqual(discover(
            "Create a persistent Linux workspace for my application, not to develop BoxWeave")[0],
            "skill.boxweave-usage")
        self.assertEqual(discover("Use BoxWeave to run my own CI pipeline")[0],
                         "skill.boxweave-usage")

    def test_p6_observed_lookup_and_mixed_misses(self):
        for query, first in (
            ("Provision a durable Linux environment in BoxWeave for our web service", "skill.boxweave-usage"),
            ("查看 CI 执行时间是多少，不修改工作流", "tool.ci-run-report"),
            ("How can I find the source revision of a copied BoxWeave skill?", "knowledge.skill-distribution"),
            ("BoxWeave PR acceptance verification", "skill.verification"),
        ):
            with self.subTest(query=query):
                self.assertEqual(discover(query)[0], first)
        self.assertEqual(discover("Where is the exact BoxWeave MCP schema and tool contract?"),
                         ["knowledge.mcp-contracts", "knowledge.mcp-connect"])
        ids = discover("Develop BoxWeave MCP interface compatibility and reduce CI runner costs")
        self.assertIn("skill.mcp-development", ids)
        self.assertIn("skill.ci-optimization", ids)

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
