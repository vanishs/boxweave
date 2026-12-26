"""CI optimization intent, failure precedence and canonical reference tests."""
import argparse
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


def discover(query, limit=3):
    result, code = context.run(argparse.Namespace(
        path=[], query=query, limit=limit, all=False, compact=True), ROOT)
    if code:
        raise AssertionError(result)
    return [item["id"] for item in result["assets"]]


class CIOptimizationSkillTests(unittest.TestCase):
    def test_performance_intent(self):
        for query in (
            "Reduce PR CI queue time and repeated native builds without weakening acceptance",
            "优化 CI/CD 耗时与 GitHub API 调用成本",
            "Compare GitHub Actions runner minutes before and after build reuse",
            "分析持续集成的排队瓶颈",
            "Why is the build pipeline so slow?",
            "CI optimization",
            "CI/CD 优化",
            "CI 太慢",
        ):
            with self.subTest(query=query):
                ids = discover(query)
                self.assertEqual(ids[0], "skill.ci-optimization", ids)
                self.assertIn("tool.ci-run-report", ids)

    def test_distinct_and_mixed_intents(self):
        for query in (
            "Diagnose CI failure and first failed job step",
            "Inspect a failed CI job log",
            "Why did the CI job time out?",
            "CI failure due to cache miss",
            "Optimize a Python function that runs in CI",
            "Run required CI checks",
            "Optimize a Python function in an unrelated project",
            "Improve a personal workflow's efficiency",
            "Reduce data pipeline latency",
            "BoxWeave MCP change response schema to reduce output bytes",
            "BDH优化",
            "DuoDiscover",
        ):
            with self.subTest(query=query):
                self.assertNotIn("skill.ci-optimization", discover(query, limit=8))
        for query in (
            "Diagnose CI failure and reduce CI execution time",
            "CI 失败，定位错误并优化构建耗时",
        ):
            with self.subTest(query=query):
                ids = discover(query)
                self.assertEqual(ids[0], "skill.verification", ids)
                self.assertIn("skill.ci-optimization", ids)
                self.assertIn("tool.ci-run-report", ids)
        self.assertEqual(discover("CI failure")[0], "skill.verification")
        self.assertIn(discover("Why did the CI job time out?")[0],
                      ("skill.verification", "tool.ci-run-report"))
        self.assertEqual(discover("BDH优化"), ["skill.bdh-optimize"])

    def test_direct_observation_is_not_a_new_optimization_task(self):
        for query, first in (
            ("How much time did CI take?", "tool.ci-run-report"),
            ("What is the CI critical path?", "tool.ci-run-report"),
            ("GitHub Actions API rate limit", "tool.ci-run-report"),
            ("Review CI cache correctness", "skill.verification"),
        ):
            with self.subTest(query=query):
                ids = discover(query)
                self.assertEqual(ids[0], first, ids)
                self.assertNotIn("skill.ci-optimization", ids)
        ids = discover("Explain CI optimization without making changes")
        self.assertEqual(ids[0], "skill.ci-optimization", ids)

    def test_canonical_identity_and_references(self):
        name = "boxweave-ci-optimization"
        folder = ROOT / ".agents/skills" / name
        path = (folder / "SKILL.md").relative_to(ROOT).as_posix()
        rows = [row for row in context.assets(ROOT) if row["id"] == context.skill_asset_id(name)]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["canonical_path"], path)
        self.assertEqual(rows[0]["paths"], [path])
        self.assertIn(path, (ROOT / f".claude/skills/{name}/SKILL.md").read_text())
        self.assertEqual(context.skill_header(folder / "SKILL.md")[0], name)
        for document in folder.rglob("*.md"):
            for link in context.LINK.findall(document.read_text(encoding="utf-8")):
                target = urlsplit(link)
                if target.scheme or target.netloc or not target.path:
                    continue
                resolved = (document.parent / unquote(target.path)).resolve()
                self.assertTrue(resolved.is_relative_to(ROOT.resolve()), link)
                self.assertTrue(resolved.exists(), link)


if __name__ == "__main__":
    unittest.main()
