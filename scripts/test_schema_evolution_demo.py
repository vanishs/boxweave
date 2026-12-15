"""Source isolation and installed fixture regression checks."""
from pathlib import Path
import shutil
import tempfile
import unittest

import schema_evolution_demo as demo
from generate_install_wrapper import render

ROOT = Path(__file__).resolve().parents[1]


class SchemaDemoTests(unittest.TestCase):
    def test_installed_python_syntax(self):
        for name in ("schema_evolution_installed.py", "schema_evolution_demo.py"):
            compile((ROOT / "scripts" / name).read_bytes(), name, "exec")

    @unittest.skip("Pre-baseline migration fixture; reproduce at the recorded historical checkout")
    def test_overlay_uses_copy_and_does_not_change_normal_registry(self):
        paths = [
            "internal/state/schema_v9_test.go",
            "internal/state/migration_v8_v9_test.go",
            "internal/state/schema_migration_registry.go",
            "internal/state/schema_migration_pair.go",
            "internal/state/store.go",
            "internal/install/forward_upgrade_plan.go",
            "internal/install/forward_schema_protocol.go",
            "scripts/install_core.py",
            "install.sh",
        ]
        paths += [p.relative_to(ROOT).as_posix()
                  for p in (ROOT / "tests/schema_evolution").glob("*.go.demo")]
        before = {p: (ROOT / p).read_bytes() for p in paths}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for p in paths:
                dst = root / p
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / p, dst)
            demo.overlay(root)
            self.assertIn("const SchemaVersion = 9", (root / "internal/state/store.go").read_text())
            self.assertIn("exampleV8V9Pair()", (root / "internal/state/schema_migration_pair.go").read_text())
            self.assertEqual((root / "demo-install.sh").read_bytes(),
                             render((root / "scripts/install_core.py").read_bytes()))
            self.assertIn(demo.DEMO, (root / "scripts/install_core.py").read_text())
            for name in ("schema_v9", "migration_v8_v9"):
                self.assertFalse((root / "internal/state" / (name + "_test.go")).exists())
                self.assertEqual((root / "internal/state" / (name + "_demo.go")).read_bytes(),
                                 before["internal/state/" + name + "_test.go"])
            with self.assertRaises((FileNotFoundError, ValueError)):
                demo.overlay(root)
        self.assertEqual(before, {p: (ROOT / p).read_bytes() for p in paths})
        self.assertIn("const SchemaVersion = 9", (ROOT / "internal/state/store.go").read_text())
        self.assertIn("unknownV8V9Pair()", (ROOT / "internal/state/schema_migration_pair.go").read_text())

    def test_anchor_drift_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "source"
            for content in ("unknown", "anchor anchor"):
                p.write_text(content)
                with self.assertRaisesRegex(ValueError, "anchor changed"):
                    demo.replace(root, "source", "anchor", "replacement")
                self.assertEqual(p.read_text(), content)


if __name__ == "__main__":
    unittest.main()
