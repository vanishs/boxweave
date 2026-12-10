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
    def test_tracked_wrapper_is_exact_deterministic_render(self):
        core = (ROOT / generator.CORE).read_bytes()
        expected = generator.render(core)
        self.assertEqual(expected, generator.render(core))
        self.assertEqual(expected, (ROOT / generator.WRAPPER).read_bytes())
        generator.generate(ROOT, check=True)

    def test_missing_core_and_wrapper_and_independent_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = root / generator.CORE
            core.parent.mkdir()
            wrapper = root / generator.WRAPPER
            with self.assertRaises(FileNotFoundError):
                generator.generate(root, check=True)
            core.write_bytes(b"print('fixture')\n")
            with self.assertRaisesRegex(ValueError, "regenerate"):
                generator.generate(root, check=True)
            self.assertFalse(wrapper.exists())
            generator.generate(root)
            original = wrapper.read_bytes()
            self.assertEqual(stat.S_IMODE(wrapper.stat().st_mode), 0o755)
            generator.generate(root, check=True)
            generator.generate(root)
            self.assertEqual(wrapper.read_bytes(), original)
            wrapper.write_bytes(original + b"# drift\n")
            with self.assertRaisesRegex(ValueError, "regenerate"):
                generator.generate(root, check=True)
            self.assertEqual(wrapper.read_bytes(), original + b"# drift\n")
            wrapper.write_bytes(original)
            core.write_bytes(b"print('different')\n")
            with self.assertRaisesRegex(ValueError, "regenerate"):
                generator.generate(root, check=True)
            self.assertEqual(wrapper.read_bytes(), original)
            generator.generate(root)
            generator.generate(root, check=True)
            core.unlink()
            with self.assertRaises(FileNotFoundError):
                generator.generate(root, check=True)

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
