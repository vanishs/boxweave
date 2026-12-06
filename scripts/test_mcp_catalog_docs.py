"""Offline tests for exact MCP metadata and deterministic documentation."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mcp_catalog_docs as docs


def sample():
    return {
        "initialize": {"protocolVersion": "2025-11-25",
                       "serverInfo": {"name": "boxweave", "version": "fixture"},
                       "capabilities": {"tools": {}, "resources": {}}},
        "tools": [
            {"name": "zeta", "description": "A | B < C", "annotations": {"readOnlyHint": False},
             "inputSchema": {"type": "object", "properties": {
                 "mode": {"enum": ["z", "a"]}, "nested": {"$ref": "#/$defs/value"}},
                 "$defs": {"value": {"type": "string", "maxLength": 12}},
                 "oneOf": [{"required": ["mode"]}, {"required": ["nested"]}],
                 "additionalProperties": {"not": {}}},
             "outputSchema": {"type": "object"}, "_meta": {"unknown": [2, 1]}},
            {"name": "alpha", "inputSchema": {"type": "object"}},
        ],
        "resources": [],
        "resourceTemplates": [{"uriTemplate": "boxweave://{id}", "name": "example"}],
    }


class CatalogDocsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / docs.MARKDOWN).parent.mkdir(parents=True)
        (self.root / docs.MARKDOWN).write_text(
            f"# Intro\n\n{docs.BEGIN}\nold\n{docs.END}\n\nKeep this prose.\n",
            encoding="utf-8",
        )

    def test_exact_nested_metadata_and_stable_order(self):
        raw = sample()
        expected = copy.deepcopy(raw["tools"][0])
        data = docs.reference(raw)
        self.assertEqual(data["tools"][1], expected)
        self.assertEqual(data["tools"][0], raw["tools"][1])
        self.assertNotIn("outputSchema", data["tools"][0])
        self.assertNotIn("annotations", data["tools"][0])
        self.assertNotIn("serverInfo", data)
        raw["tools"].reverse()
        self.assertEqual(docs.json_reference(data), docs.json_reference(docs.reference(raw)))
        self.assertEqual(json.loads(docs.json_reference(data)), data)

    def test_drift_and_generation_do_not_touch_prose(self):
        data = docs.reference(sample())
        path = self.root / docs.MARKDOWN
        old = path.read_bytes()
        self.assertEqual(docs.synchronize(self.root, data, True), [docs.MARKDOWN, docs.REFERENCE])
        self.assertEqual(path.read_bytes(), old)
        self.assertFalse((self.root / docs.REFERENCE).exists())
        docs.synchronize(self.root, data, False)
        self.assertEqual(docs.synchronize(self.root, data, True), [])
        text = path.read_text()
        self.assertIn("Public catalog — 2 tools", text)
        self.assertIn("A &#124; B &lt; C", text)
        self.assertIn("Not advertised", text)
        self.assertIn("Keep this prose.", text)
        self.assertEqual(docs.synchronize(self.root, data, False), [])

    def test_independent_changes_are_detected(self):
        original = docs.reference(sample())
        docs.synchronize(self.root, original, False)
        for change in (
            lambda x: x["tools"].append({"name": "new_tool", "inputSchema": {}}),
            lambda x: x["tools"][0].update(description="different"),
            lambda x: x["tools"][0]["inputSchema"]["properties"]["mode"]["enum"].append("b"),
            lambda x: x["tools"][0]["inputSchema"]["oneOf"][0]["required"].append("nested"),
            lambda x: x["tools"][0]["inputSchema"]["$defs"]["value"].update(maxLength=13),
            lambda x: x["tools"][0]["annotations"].update(readOnlyHint=True),
            lambda x: x["tools"][0]["outputSchema"].update(required=["result"]),
        ):
            with self.subTest(change=change):
                raw = sample()
                change(raw)
                self.assertIn(docs.REFERENCE, docs.synchronize(self.root, docs.reference(raw), True))

    def test_invalid_and_partial_snapshots_fail_closed(self):
        for change in (
            lambda x: x.pop("initialize"),
            lambda x: x["initialize"].update(protocolVersion="wrong"),
            lambda x: x["initialize"]["capabilities"].pop("tools"),
            lambda x: x.update(tools=[]),
            lambda x: x["tools"].append(x["tools"][0]),
            lambda x: x["tools"][0].pop("inputSchema"),
            lambda x: x["tools"][0].update(outputSchema=None),
            lambda x: x["tools"][0]["annotations"].update(readOnlyHint="false"),
            lambda x: x.pop("resourceTemplates"),
            lambda x: x.pop("resources"),
            lambda x: x["resources"].append({"uri": "boxweave://private"}),
            lambda x: x["initialize"]["capabilities"].update(prompts={}),
        ):
            with self.subTest(change=change):
                raw = sample()
                change(raw)
                with self.assertRaises(ValueError):
                    docs.reference(raw)

    def test_duplicate_json_keys_and_nonfinite_values_fail_closed(self):
        for raw in (b'{"tools": [], "tools": []}', b'{"tools": NaN}'):
            with self.assertRaises(ValueError):
                docs.load_json(raw)

    def test_malformed_regions_fail_closed(self):
        for text in ("no markers", docs.END + docs.BEGIN,
                     docs.BEGIN + docs.BEGIN + docs.END):
            with self.assertRaises(ValueError):
                docs.replace_region(text, "generated")

    def test_capture_collision_and_failure_do_not_generate(self):
        fixture = self.root / docs.FIXTURE
        fixture.parent.mkdir(parents=True)
        fixture.write_text("fixture")
        target = self.root / docs.TARGET
        target.parent.mkdir(parents=True)
        target.write_text("existing")
        with self.assertRaisesRegex(ValueError, "collision"):
            docs.capture(self.root, "go")
        target.unlink()
        with patch.object(docs.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"no output"
            with self.assertRaisesRegex(ValueError, "discovery failed"):
                docs.capture(self.root, "go")


if __name__ == "__main__":
    unittest.main()
