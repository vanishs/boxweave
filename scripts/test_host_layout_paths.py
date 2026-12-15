"""Keep the standalone Python wrappers and Go's fixed paths in agreement."""
import ast
from pathlib import Path
import re
import unittest

import install_core
import uninstall_core

ROOT = Path(__file__).resolve().parents[1]


def python_name(go_name):
    return "LAYOUT_" + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", go_name).upper()


class HostLayoutPathsTests(unittest.TestCase):
    def test_current_wrappers_use_v2_not_legacy(self):
        self.assertEqual(str(install_core.STATE_DIR), install_core.LAYOUT_V2_STATE_DIR)
        self.assertEqual(str(uninstall_core.STATE), uninstall_core.LAYOUT_V2_STATE_DIR)
        self.assertEqual(str(install_core.FORWARD_RECEIPT), install_core.LAYOUT_V2_FORWARD_FENCE)
        self.assertEqual(str(uninstall_core.FORWARD_UPGRADE_FENCE), uninstall_core.LAYOUT_V2_FORWARD_FENCE)
        self.assertNotEqual(install_core.LAYOUT_V1_LEDGER, install_core.LAYOUT_V2_LEDGER)

    def test_standalone_wrapper_constants_match_go(self):
        source = (ROOT / "internal/hostlayout/paths.go").read_text()
        pairs = re.findall(r'^\s*(V[12]\w+)\s*=\s*("[^"]+")\s*$', source, re.M)
        expected = {python_name(name): ast.literal_eval(value) for name, value in pairs}
        self.assertIn("LAYOUT_V1_STATE_DIR", expected)
        self.assertIn("LAYOUT_V2_STATE_DIR", expected)
        for name in ("install_core.py", "uninstall_core.py"):
            tree = ast.parse((ROOT / "scripts" / name).read_text())
            actual = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1:
                    target = node.targets[0]
                    if isinstance(target, ast.Name) and target.id.startswith("LAYOUT_"):
                        self.assertNotIn(target.id, actual)
                        actual[target.id] = ast.literal_eval(node.value)
            with self.subTest(wrapper=name):
                if name == "uninstall_core.py":
                    endpoint = (ROOT / "internal/endpoint/endpoint.go").read_text()
                    canonical = re.search(r'(?m)^\s*HostSocketDir\s*=\s*("[^"]+")', endpoint)[1]
                    self.assertEqual(actual.pop("LAYOUT_V2_ENDPOINT_DIR"), ast.literal_eval(canonical))
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
