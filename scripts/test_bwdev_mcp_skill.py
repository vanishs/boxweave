"""MCP development navigation and canonical references, not Agent activation."""
import argparse
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context


def discover(query, limit=8, paths=None):
    data, code = context.run(argparse.Namespace(
        path=paths or [], query=query, limit=limit, all=False, compact=True), ROOT)
    assert code == 0, data
    return [item["id"] for item in data["assets"]]


class MCPDevelopmentSkillTests(unittest.TestCase):
    def test_interface_engineering_intents(self):
        for query in (
            "Change a BoxWeave MCP tool response schema and keep generated catalog and tests in sync",
            "修改 MCP 参数兼容性与 typed refusal，验证客户端调用",
            "Review BoxWeave MCP response compatibility without editing code",
            "BoxWeave MCP change response schema to reduce output bytes",
            "Design an MCP typed error contract for BoxWeave",
            "评估 BoxWeave MCP 接口兼容性",
            "Modify the BoxWeave MCP tool input schema",
            "Change MCP tool parameters to support a new optional field",
            "修改 BoxWeave MCP 接口参数兼容性",
            "mcp-development",
        ):
            with self.subTest(query=query):
                self.assertIn("skill.mcp-development", context.route_scores(query))
                ids = discover(query)
                self.assertEqual(ids[0], "skill.mcp-development", ids)
                self.assertIn("knowledge.mcp-contracts", ids)
                self.assertNotIn("skill.bdh-optimize", ids)

    def test_lookup_diagnostics_and_other_work_are_not_interface_engineering(self):
        cases = (
            ("BoxWeave MCP client cached schema mismatch", "skill.boxweave-diagnostics"),
            ("MCP file contract", "knowledge.mcp-contracts"),
            ("当前 MCP 参数与客户端显示不一致", "knowledge.mcp-contracts"),
            ("What is BoxWeave able to do with MCP, and what are its limits?", "skill.boxweave-usage"),
            ("CI failure", "skill.verification"),
            ("BDH优化", "skill.bdh-optimize"),
            ("Change a database schema for my application", None),
            ("Plan a family calendar", None),
            ("Add a volume to my owned Box through MCP tools", "skill.boxweave-usage"),
            ("Change the MCP parameters for my Box to allocate more memory", "skill.boxweave-usage"),
            ("使用 MCP 工具新增我的 Box 独立卷", "skill.boxweave-usage"),
            ("BoxWeave MCP client schema changed after upgrade", None),
            ("What changed in the BoxWeave MCP schema?", "knowledge.mcp-contracts"),
        )
        for query, first in cases:
            with self.subTest(query=query):
                self.assertNotIn("skill.mcp-development", context.route_scores(query))
                ids = discover(query)
                if first:
                    self.assertEqual(ids[0], first, ids)
                self.assertNotIn("skill.mcp-development", ids)

    def test_canonical_developer_references_and_locator(self):
        name = "boxweave-mcp-development"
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
