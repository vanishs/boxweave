from copy import deepcopy
import unittest

from mcp_catalog_diff import compare
from test_mcp_catalog_docs import sample


class CatalogDiffTests(unittest.TestCase):
    def setUp(self):
        self.before = dict(sample(), source="a" * 40)
        self.after = dict(deepcopy(self.before), source="b" * 40)

    def test_only_prose(self):
        self.assertEqual(compare(self.before, self.after)["verdict"], "UNCHANGED")
        self.after["initialize"]["instructions"] = "中文\nmore"
        self.after["tools"][0]["inputSchema"]["$defs"]["value"]["description"] = "new"
        self.after["resourceTemplates"][0]["description"] = "new"
        report = compare(self.before, self.after)
        self.assertEqual(report["verdict"], "WORDING_ONLY")
        self.assertEqual(report["changed_tools"], ["zeta"])
        self.assertEqual(report["after"]["instructions_first_paragraph_bytes"], 6)

    def test_only_schema_keywords_are_prose(self):
        for key in ("const", "default", "properties", "examples", "enum"):
            with self.subTest(key=key):
                after = deepcopy(self.after)
                after["tools"][0]["outputSchema"][key] = {"description": "data"}
                report = compare(self.before, after)
                self.assertEqual(report["verdict"], "STRUCTURAL")
                self.assertEqual(report["structural_tools"], ["zeta"])

    def test_wire_metadata_and_order_are_not_prose(self):
        for mutate in (lambda s: s["tools"][0]["_meta"].update(unknown=[2, True]),
                       lambda s: s["tools"][0]["inputSchema"]["oneOf"].reverse(),
                       lambda s: s["initialize"]["serverInfo"].update(version="next"),
                       lambda s: s["resourceTemplates"][0].update(name="renamed")):
            after = deepcopy(self.after)
            mutate(after)
            self.assertEqual(compare(self.before, after)["verdict"], "STRUCTURAL")
        self.after["tools"] = []
        with self.assertRaises(ValueError):
            compare(self.before, self.after)
