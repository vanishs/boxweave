"""Keep the standalone Python wrappers and Go's fixed paths in agreement."""
import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def python_name(go_name):
    return "LAYOUT_" + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", go_name).upper()


class HostLayoutPathsTests(unittest.TestCase):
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
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
