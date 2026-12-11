"""Offline installer source/package parity; never apply host changes."""
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

import generate_install_wrapper as generator

ROOT = Path(__file__).resolve().parents[1]


class InstallWrapperGenerationTests(unittest.TestCase):
    def test_tracked_launcher_and_deterministic_standalone(self):
        core = (ROOT / generator.CORE).read_bytes()
        expected = generator.render(core)
        self.assertEqual(expected, generator.render(core))
        self.assertEqual(generator.SOURCE_LAUNCHER, (ROOT / generator.WRAPPER).read_bytes())
        generator.generate(ROOT, check=True)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "install.sh"
            generator.generate(ROOT, output=out)
            self.assertEqual(expected, out.read_bytes())
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o755)

    def test_missing_core_and_wrapper_and_independent_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = root / generator.CORE
            core.parent.mkdir()
            wrapper = root / generator.WRAPPER
            with self.assertRaises(FileNotFoundError):
                generator.generate(root, check=True)
            core.write_bytes(b"print('fixture')\n")
            with self.assertRaises(FileNotFoundError):
                generator.generate(root, check=True)
            wrapper.write_bytes(generator.SOURCE_LAUNCHER)
            generator.generate(root, check=True)
            with self.assertRaises(ValueError):
                generator.generate(root, output=wrapper)
            out = root / "standalone.sh"
            generator.generate(root, output=out)
            original = out.read_bytes()
            core.write_bytes(b"print('different')\n")
            generator.generate(root, output=out)
            self.assertNotEqual(out.read_bytes(), original)
            self.assertEqual(wrapper.read_bytes(), generator.SOURCE_LAUNCHER)
            wrapper.write_bytes(generator.SOURCE_LAUNCHER + b"# drift\n")
            with self.assertRaisesRegex(ValueError, "canonical"):
                generator.generate(root, check=True)
            with self.assertRaises(ValueError):
                generator.package_source(wrapper.read_bytes(), core.read_bytes)
            self.assertEqual(generator.package_source(original, lambda: self.fail("historical core read")), original)

    def test_reject_invalid_source_and_heredoc_collision(self):
        for bad in (b"", b"pass", b"pass\r\n", b"'''\nPY_BOXWEAVE_INSTALL\n'''\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generator.render(bad)
        with self.assertRaises(SyntaxError):
            generator.render(b"def bad(:\n")

    def test_import_is_inert(self):
        result = subprocess.run(
            [sys.executable, "-c", "import install_core; assert callable(install_core.main)"],
            cwd=ROOT / "scripts", capture_output=True, text=True, timeout=5)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
