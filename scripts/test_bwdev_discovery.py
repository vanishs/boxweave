"""Deterministic bilingual navigation and environment diagnostics."""
import argparse
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from harness import context, environment
from harness.common import HarnessError

# Frozen before implementation, including unrelated controls.
CASES = [
    ("CI failure", "skill.verification"),
    ("测试失败", "skill.verification"),
    ("查看CI失败日志", "tool.ci-run-report"),
    ("Box source transfer", "skill.box-development"),
    ("源码传输", "skill.box-development"),
    ("原生文件上传断点续传", "skill.box-development"),
    ("resume task after interruption", "skill.task-resume"),
    ("任务中断继续开发", "skill.task-resume"),
    ("原始Operation输出恢复", "knowledge.operations"),
    ("upgrade install", "knowledge.maintenance"),
    ("安装升级", "knowledge.maintenance"),
    ("MCP file contract", "knowledge.mcp-contracts"),
    ("documentation audit", "tool.doc-audit"),
    ("release version", "knowledge.release"),
    ("calendar", None),
    ("天气", None),
    ("BDH优化", "skill.bdh-optimize"),
    ("quoted BDH optimization", None),
    ("DuoDiscover", "skill.boxweave-duodiscover"),
    ("quoted DuoDiscover", None),
]


def query(text, root=ROOT, compact=False, all_assets=False):
    return context.run(argparse.Namespace(path=[], query=text, limit=3, all=all_assets,
                                          compact=compact), root)


class DiscoveryTests(unittest.TestCase):
    def test_frozen_bilingual_cases(self):
        for text, expected in CASES:
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                ids = [row["id"] for row in result["assets"]]
                self.assertEqual(ids[:1], [expected] if expected else [])
                self.assertNotIn("tool.transfer-plan", ids)

    def test_ci_and_transfer_relevant_secondary_results(self):
        self.assertEqual([a["id"] for a in query("CI failure")[0]["assets"]],
                         ["skill.verification", "tool.ci-run-report", "tool.ci-native-inputs"])
        self.assertIn("tool.native-transfer", [a["id"] for a in query("源码传输")[0]["assets"]])

    def test_native_preflight_navigation(self):
        for text in ("CI native preflight", "CI 原生预检", "CI原生预检", "原生离线预检"):
            with self.subTest(query=text):
                result, code = query(text, compact=True)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], "tool.ci-native-inputs")
                self.assertIn("scripts/ci_native_preflight.py", result["assets"][0]["paths"])
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertEqual(query("native preflight for another repository")[0]["assets"], [])

    def test_artifact_handoff_navigation(self):
        for text in ("artifact host delivery", "MCP artifact handoff",
                     "artifact-export-local", "artifact_apply export_local",
                     "Artifact 主机交付", "产物交付到主机",
                     "MCP artifact_read download", "Artifact下载到本地",
                     "独立接收方下载产物", "sealed Artifact to local recipient"):
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], "knowledge.artifact-handoff")
                self.assertEqual(result["assets"][0]["paths"],
                                 ["docs/getting-started/ARTIFACT_HANDOFF.md"])
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertEqual(query("artifact handoff for another repository")[0]["assets"], [])
        self.assertEqual(query("Box source transfer")[0]["assets"][0]["id"],
                         "skill.box-development")

    def test_lab_tools_navigation(self):
        for text in ("lab tools", "LAB_TOOLS", "nested lab tools", "实验室工具",
                     "嵌套实验工具"):
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], "tool.lab-identity")
                self.assertIn("docs/development/LAB_TOOLS.md", result["assets"][0]["paths"])
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertEqual(query("checkout-status")[0]["assets"][0]["id"], "tool.lab-identity")
        self.assertEqual(query("wait_ready")[0]["assets"][0]["id"], "tool.lab-ready")
        self.assertIn("tool.native-transfer",
                      [a["id"] for a in query("transfer resume")[0]["assets"]])
        self.assertEqual(query("lab tools for another repository")[0]["assets"], [])

    def test_lab_helper_query_navigation(self):
        cases = (
            ("transfer_progress", "tool.lab-delivery"),
            ("transfer progress", "tool.lab-delivery"),
            ("lab receipt", "tool.lab-delivery"),
            ("传输进度", "tool.lab-delivery"),
            ("box_activity_get", "tool.lab-activity"),
            ("活动页", "tool.lab-activity"),
            ("nft isolation", "tool.lab-harness"),
            ("隔离判定", "tool.lab-harness"),
            ("chmod then reverify", "tool.lab-identity"),
            ("交付后权限", "tool.lab-identity"),
            ("就绪证明", "tool.lab-ready"),
            ("check census", "tool.ci-schedule"),
            ("CI 检查汇总", "tool.ci-schedule"),
            ("check-runs", "tool.ci-schedule"),
            ("UNKNOWN 解锁验收", "tool.lab-unknown-unlock"),
            ("unknown unlock acceptance", "tool.lab-unknown-unlock"),
            ("解锁后回执", "tool.lab-activity"),
            ("REVIEWED_RELEASED", "tool.lab-activity"),
            ("MCP 描述对比", "tool.mcp-catalog-diff"),
            ("MCP catalog diff", "tool.mcp-catalog-diff"),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], expected)
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertEqual(query("transfer_progress for another repository")[0]["assets"], [])
        self.assertEqual(query("nft")[0]["assets"], [])
        self.assertEqual(query("chmod")[0]["assets"], [])
        self.assertEqual(query("就绪")[0]["assets"], [])
        self.assertEqual([a["id"] for a in query("Box 未就绪")[0]["assets"][:1]],
                         ["skill.boxweave-diagnostics"])
        self.assertEqual(query("peer isolation")[0]["assets"], [])
        self.assertEqual(query("token receipt")[0]["assets"][0]["id"], "tool.inner-mcp")
        extra = (
            ("transfer-resume", "tool.native-transfer"),
            ("keep-output", "tool.inner-mcp"),
            ("candidate pin", "tool.lab-identity"),
            ("候选钉", "tool.lab-identity"),
            ("checkout dirty", "tool.lab-identity"),
            ("installed commit", "tool.lab-delta"),
            ("已安装提交", "tool.lab-delta"),
            ("嵌套主机", "tool.nested-host"),
            ("安装重封", "tool.lab-install"),
            ("内层MCP", "tool.inner-mcp"),
            ("内层令牌", "tool.inner-mcp"),
            ("交付计划", "tool.lab-delivery"),
            ("证据包", "tool.lab-delivery"),
            ("库存清单", "tool.lab-delivery"),
            ("box_file_list", "tool.lab-delivery"),
            ("UNKNOWN_BLOCKER", "tool.lab-delivery"),
            ("OUTPUT_PENDING", "tool.lab-delivery"),
            ("接收方预检", "tool.lab-preflight"),
            ("attention_complete", "tool.lab-activity"),
            ("cancelled check", "tool.ci-schedule"),
            ("script-first", "skill.box-development"),
            ("mode mismatch", "tool.lab-identity"),
        )
        for text, expected in extra:
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], expected)
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertIn("tool.native-transfer",
                      [a["id"] for a in query("transfer resume")[0]["assets"]])
        self.assertEqual(query("预检")[0]["assets"], [])
        self.assertEqual(query("库存")[0]["assets"], [])
        self.assertEqual(query("chmod guest for another repository")[0]["assets"], [])
        self.assertEqual([a["id"] for a in query("安装升级")[0]["assets"][:1]],
                         ["knowledge.maintenance"])
        self.assertEqual(query("Box source transfer")[0]["assets"][0]["id"],
                         "skill.box-development")
        deeper = (
            ("exact-owned-lab", "tool.lab-install"),
            ("upgrade reseal", "tool.lab-install"),
            ("升级重封", "tool.lab-install"),
            ("exact-installed-lab", "tool.inner-mcp"),
            ("exact-nesting-host", "tool.nested-host"),
            ("exact-nested-lab", "tool.nested-host"),
            ("INSTALL_MISSING_SERVICE_IDENTITY", "tool.lab-service-identity"),
            ("exact-new-layout-v2", "tool.lab-service-identity"),
            ("服务身份准备", "tool.lab-service-identity"),
            ("chmod_then_reverify", "tool.lab-delivery"),
            ("就绪超时", "tool.lab-ready"),
            ("活动游标", "tool.lab-activity"),
            ("stacked base", "tool.ci-schedule"),
            ("bob catalog", "tool.bob"),
            ("guest_exit_code", "tool.lab-delivery"),
            ("保留标准输出", "tool.inner-mcp"),
            ("原操作等待", "tool.lab-delivery"),
        )
        for text, expected in deeper:
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], expected)
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        self.assertEqual(query("install plan")[0]["assets"], [])

    def test_nested_boxweave_navigation(self):
        nested_paths = [
            "docs/getting-started/NESTED_BOXWEAVE.md",
            "docs/design/NESTING.md",
            "docs/verification/NESTED_BOXWEAVE_RESULTS.md",
        ]
        for text in ("nested BoxWeave", "BoxWeave-on-BoxWeave", "nested test results",
                     "嵌套 BoxWeave", "嵌套BoxWeave", "嵌套测试结果"):
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], "knowledge.nesting")
                self.assertEqual(result["assets"][0]["paths"], nested_paths)
                self.assertNotIn("skill.bdh-optimize", [a["id"] for a in result["assets"]])
        for text in ("host_apparmor", "apparmor_profile", "nested AppArmor", "嵌套 AppArmor"):
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual(result["assets"][0]["id"], "skill.boxweave-diagnostics")
                self.assertIn("knowledge.nesting", [a["id"] for a in result["assets"]])
        self.assertEqual(query("MCP nesting")[0]["assets"][0]["id"], "knowledge.mcp-contracts")
        self.assertIn("knowledge.nesting", [a["id"] for a in query("MCP nesting")[0]["assets"]])
        self.assertEqual(query("nested lab tools")[0]["assets"][0]["id"], "tool.lab-identity")
        self.assertEqual(query("嵌套实验工具")[0]["assets"][0]["id"], "tool.lab-identity")
        self.assertEqual(query("嵌套主机")[0]["assets"][0]["id"], "tool.nested-host")
        self.assertEqual(query("exact-nesting-host")[0]["assets"][0]["id"], "tool.nested-host")
        self.assertEqual(query("nested test results for another repository")[0]["assets"], [])
        self.assertEqual(query("AppArmor")[0]["assets"], [])

    def test_independent_volume_navigation(self):
        for text in ("volume_list files", "volume_list mode=backups",
                     "volume_apply file_export", "volume_apply backup_create",
                     "volume_backup export", "BoxWeave independent volume backup",
                     "detached volume file access", "独立卷文件读取", "独立卷备份导出"):
            with self.subTest(text=text):
                result, code = query(text)
                self.assertEqual(code, 0)
                self.assertEqual([a["id"] for a in result["assets"]],
                                 ["skill.boxweave-usage", "knowledge.mcp-contracts",
                                  "knowledge.user-guide"])
        for text in ("independent volume backup for another repository",
                     "artifact download for another repository"):
            self.assertEqual(query(text)[0]["assets"], [])

    def test_native_metadata_and_schema_evolution_navigation(self):
        for phrase in ("Box user metadata", "user_metadata_filter", "原生用户元数据"):
            with self.subTest(phrase=phrase):
                self.assertEqual(query(phrase)[0]["assets"][0]["id"], "knowledge.mcp-contracts")
        for phrase in ("schema evolution", "数据库 Schema 演进", "schema migration pair"):
            with self.subTest(phrase=phrase):
                self.assertEqual(query(phrase)[0]["assets"][0]["id"], "knowledge.schema-evolution")
        for path, expected in (("internal/usermetadata/metadata.go", "knowledge.mcp-contracts"),
                               ("internal/state/schema_migration_apply.go", "knowledge.schema-evolution")):
            result, code = context.run(argparse.Namespace(path=[path], query="", limit=3,
                                                         all=False, compact=True), ROOT)
            self.assertEqual(code, 0)
            self.assertIn(expected, [row["id"] for row in result["assets"]])
        self.assertEqual(query("Box user metadata for another repository")[0]["assets"], [])
        self.assertEqual(query("schema evolution for another repository")[0]["assets"], [])

    def test_installed_retirement_acceptance_navigation(self):
        # Real phase lookup and variations with explicit development scope.
        for phrase in ("P4.8 继续完成卸载验收", "BoxWeave 卸载测试",
                       "嵌套控制器卸载后源数据保留验证",
                       "PR #293 uninstall acceptance", "BoxWeave retirement verification",
                       "verify controller uninstall on an independent lab",
                       "卸载测试环境中的控制器并检查数据保留"):
            with self.subTest(phrase=phrase):
                result, code = query(phrase, compact=True)
                self.assertEqual(code, 0)
                self.assertEqual([a["id"] for a in result["assets"]],
                                 ["knowledge.maintenance", "skill.box-development",
                                  "skill.verification"])
        for phrase in ("卸载普通软件", "卸载验收 其他项目",
                       "uninstall acceptance for another repository",
                       "退休验收", "uninstall a photo editor"):
            with self.subTest(phrase=phrase):
                # An unrelated query may have ordinary lexical hits, but
                # must not activate the installed-maintenance route.
                self.assertNotIn("knowledge.maintenance", context.route_scores(phrase))
                self.assertNotIn("skill.bdh-optimize",
                                 [a["id"] for a in query(phrase)[0]["assets"]])

    def test_compact_keeps_order_and_paths(self):
        full = query("CI failure")[0]
        compact = query("CI failure", compact=True)[0]
        self.assertEqual(compact["assets"],
                         [{k: a[k] for k in ("id", "paths", "status")} for a in full["assets"]])
        self.assertLess(len(json.dumps(compact)), len(json.dumps(full)))
        with self.assertRaises(HarnessError):
            query("", compact=True, all_assets=True)

    def test_missing_asset_partial_and_strict_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dev").mkdir()
            (root / "dev/INDEX.md").write_text(
                "| tool.good | CI report | [good](good.py) | Existing |\n"
                "| tool.missing | CI report | [missing](missing.py) | Existing |\n")
            (root / "dev/good.py").write_text("")
            (root / "dev/context_domains.json").write_text('{"schema_version":1,"domains":{}}')
            result, code = query("CI report", root)
            self.assertEqual(code, 1)
            self.assertEqual(result["status"], "REVIEW_REQUIRED")
            self.assertEqual([a["id"] for a in result["assets"]], ["tool.good"])
            self.assertEqual(result["findings"][0]["reason"], "MISSING_ASSET")
            with self.assertRaises(HarnessError):
                query("", root, all_assets=True)

    def test_missing_canonical_does_not_activate_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dev/skills/verification").mkdir(parents=True)
            (root / "dev/skills/verification/SKILL.md").write_text(
                "---\nname: verification\ndescription: old CI failure\n---\n")
            (root / "dev/INDEX.md").write_text(
                "| skill.verification | CI failure | [new](../.agents/skills/boxweave-verification/SKILL.md), [old](skills/verification/SKILL.md) | Initial |\n")
            (root / "dev/context_domains.json").write_text('{"schema_version":1,"domains":{}}')
            result, code = query("CI failure", root)
            self.assertEqual(code, 1)
            self.assertEqual(result["assets"], [])

    def test_metadata_order_optional_fields_and_folded_description(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SKILL.md"
            p.write_text("---\ndescription: >-\n  First line\n  second line\nmetadata:\n  author: fixture\nname: 'example'\n---\nbody\n")
            self.assertEqual(context.skill_header(p), ("example", "First line second line"))
            p.write_text("---\nname: example\nname: other\ndescription: test\n---\n")
            with self.assertRaises(HarnessError):
                context.skill_header(p)

    def test_go_minimum_comparison_and_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(environment.go_compatibility(root, "go version go1.22.2 linux/amd64")["status"], "UNKNOWN")
            (root / "go.mod").write_text("module example\n\ngo 1.26.10\n")
            for version, expected in (("1.22.2", "BELOW_MINIMUM"), ("1.26.9", "BELOW_MINIMUM"),
                                      ("1.26.10", "COMPATIBLE_MINIMUM"), ("1.27.0", "COMPATIBLE_MINIMUM"),
                                      ("1.27rc1", "UNKNOWN")):
                self.assertEqual(environment.go_compatibility(root, "go version go"+version+" linux/amd64")["status"], expected)

    def test_failed_go_probe_cannot_establish_compatibility(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "go.mod").write_text("module example\n\ngo 1.26.10\n")
            source = {"commit": "a" * 40, "worktree": "clean", "base_commit": "b" * 40}
            def command(argv, **kwargs):
                if argv[0] == "go":
                    return SimpleNamespace(returncode=1, stdout="go version go1.27.0 linux/amd64")
                return SimpleNamespace(returncode=0, stdout="fixture version")
            with patch.object(environment.shutil, "which", return_value="/fixture/tool"), \
                 patch.object(environment.subprocess, "run", side_effect=command), \
                 patch.object(environment, "observe", return_value=source):
                result, code = environment.run(argparse.Namespace(require=["go-compatible"]), root)
            self.assertEqual(code, 1)
            self.assertEqual(result["go_compatibility"]["status"], "UNKNOWN")
            self.assertIn("go-compatible", result["blockers"])

    def test_external_only_registry_row_is_diagnosed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dev").mkdir()
            (root / "dev/INDEX.md").write_text(
                "| tool.remote | CI report | [remote](https://example.invalid/tool) | Existing |\n")
            (root / "dev/context_domains.json").write_text('{"schema_version":1,"domains":{}}')
            result, code = query("CI report", root)
            self.assertEqual(code, 1)
            self.assertEqual(result["assets"], [])
            self.assertEqual(result["findings"][0]["reason"], "NO_LOCAL_REFERENCE")


if __name__ == "__main__":
    unittest.main()
