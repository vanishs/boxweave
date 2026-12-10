"""Typed workflow composition tests; no real mutation or credential."""
import copy
import hashlib
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_suite import resolve
from mcp_transfer import execute
from mcp_workflow import compile_workflow, compact_result, catalog
from test_mcp_transfer import A, B, SOURCE, DEST, DATA, DIGEST, Client

HEAD = "a"*40
PROJECT = "user-1001"


def manifest():
    return {"schema_version": 1, "project": PROJECT, "expected_commit": HEAD,
            "stages": [
                {"id": "upload", "kind": "upload", "source_file": "/tmp/synthetic-source",
                 "destination": SOURCE, "size": len(DATA), "sha256": DIGEST, "chunk_bytes": 5},
                {"id": "seal", "kind": "seal", "source": SOURCE,
                 "size": len(DATA), "sha256": DIGEST},
                {"id": "publish", "kind": "publish", "artifact_from": "seal",
                 "destination": DEST, "size": len(DATA), "sha256": DIGEST},
                {"id": "copy", "kind": "copy", "source": DEST,
                 "destination": {"box_id": A, "path": "/tmp/final"}, "sha256": DIGEST}]}


class WorkflowTests(unittest.TestCase):
    def compile(self, value):
        return compile_workflow(value, source_reader=lambda _: DATA)

    def test_compile_deterministic_and_link_capture(self):
        case, plan = self.compile(manifest())
        self.assertEqual(plan, self.compile(manifest())[1])
        self.assertEqual(plan["step_count"], len(case["steps"]))
        self.assertEqual(case["steps"][0]["id"], "verify-controller")
        seal = next(s for s in case["steps"] if s["id"] == "seal-seal")
        self.assertEqual(seal["capture"], {"seal_artifact": "/operation/artifact_id"})
        publish = next(s for s in case["steps"] if s["id"] == "publish-publish")
        self.assertEqual(publish["args"]["artifact_id"], "${seal_artifact}")
        self.assertEqual(resolve(publish["args"]["artifact_id"], {"seal_artifact":"b"*32}), "b"*32)
        keys = [s["args"]["idempotency_key"] for s in case["steps"] if "idempotency_key" in s["args"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn("content_base64", str(plan))
        self.assertEqual(plan["stages"][0]["destination"], SOURCE)
        changed = manifest()
        changed["stages"][0]["source_file"] = "/tmp/another-source"
        _, next_plan = self.compile(changed)
        self.assertEqual(plan["scenario_sha256"], next_plan["scenario_sha256"])
        self.assertNotEqual(plan["plan_sha256"], next_plan["plan_sha256"])
        self.assertEqual({x["kind"] for x in catalog()["stages"]},
                         {"upload", "copy", "seal", "publish"})

    def test_reject_invalid_compositions(self):
        for transform in (
            lambda m: m["stages"][0].update(sha256="0"*64),
            lambda m: m["stages"][2].update(artifact_from="future"),
            lambda m: m["stages"][2].update(size=0),
            lambda m: m["stages"][2].update(destination=SOURCE),
            lambda m: m["stages"][2].update(extra="unexpected"),
            lambda m: m["stages"][0].update(kind="exec"),
            lambda m: m["stages"][3].update(id="upload"),
            lambda m: m.update(expected_commit="unbound"),
        ):
            m = manifest()
            transform(m)
            with self.assertRaises(ValueError):
                self.compile(m)

    def test_controller_mismatch_stops_before_effects(self):
        class WrongController(Client):
            def all_tools(self):
                result = super().all_tools()
                result.update(host_status={"annotations":{"readOnlyHint":True}},
                              artifact_apply={"annotations":{"readOnlyHint":False}},
                              artifact_read={"annotations":{"readOnlyHint":True}})
                return result

            def call(self, tool, args):
                if tool == "host_status":
                    self.calls.append((tool, args))
                    return SimpleNamespace(structured={"native":{"project":"wrong"},
                        "commit": HEAD, "ready": True, "mcp_ready": True})
                return super().call(tool, args)

        case, plan = self.compile(manifest())
        client = WrongController()
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp)/"journal.jsonl"
            report = execute(client, case, journal, "workflow-regression-01")
            self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual({name for name, _ in client.calls}, {"host_status"})
            self.assertTrue(all(s["verdict"] == "NOT_PASSED" for s in compact_result(report, plan, journal)["stages"]))

    def test_cli_plan_does_not_connect_and_run_needs_opt_in(self):
        import json
        from mcp_lab import main
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"source"
            source.write_bytes(DATA)
            path = Path(tmp)/"manifest.json"
            m = manifest()
            m["stages"][0]["source_file"] = str(source)
            path.write_text(json.dumps(m))
            with patch("mcp_lab.LoopbackMCP") as connect:
                self.assertEqual(main(["workflow-catalog"]), 0)
                self.assertEqual(main(["workflow-plan", str(path)]), 0)
                self.assertNotEqual(main(["workflow-run", str(path), "--plan-sha256", "0"*64,
                                         "--journal", str(Path(tmp)/"j")]), 0)
                self.assertNotEqual(main(["--allow-mutations", "--ack-disposable", "workflow-run",
                                         str(path), "--plan-sha256", "0"*64, "--journal",
                                         str(Path(tmp)/"j")]), 0)
                connect.assert_not_called()
