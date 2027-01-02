"""Coverage, timing and isolation checks for the offline CI runner."""

import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import ci_python_groups as runner


def cases(cls):
    return unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(cls)])


class GroupTests(unittest.TestCase):
    def test_large_independent_fixture_and_shared_fallback(self):
        name = "test_bwdev_duodiscover"
        module = types.ModuleType(name)
        cls = type("DuoDiscoverTests", (unittest.TestCase,), {
            "__module__": name, **{f"test_{i}": lambda self: None for i in range(8)}})
        suite = unittest.TestSuite([cases(cls)])
        with patch.dict(sys.modules, {name: module}):
            units = runner.tasks(suite, 3)
            self.assertEqual([g.countTestCases() for g, _, _ in units], [3, 3, 2])
            self.assertCountEqual([t.id() for group, _, _ in units for t in group],
                                  [t.id() for t in next(iter(next(iter(suite))))])
            module.setUpModule = lambda: None
            self.assertIs(runner.tasks(suite, 3)[0][0], next(iter(suite)))
            self.assertEqual(len(runner.tasks(suite, 3)), 1)
            del module.setUpModule
            cls.setUpClass = classmethod(lambda cls: None)
            self.assertEqual(len(runner.tasks(suite, 3)), 1)
            cls.setUpClass = staticmethod(lambda: None)
            self.assertEqual(len(runner.tasks(suite, 3)), 1)

    def test_inherited_fixture_prevents_splitting(self):
        name = "test_bwdev_duodiscover"
        class Parent(unittest.TestCase):
            @classmethod
            def tearDownClass(cls):
                pass
        cls = type("DuoDiscoverTests", (Parent,), {
            "__module__": name, "test_a": lambda self: None, "test_b": lambda self: None})
        with patch.dict(sys.modules, {name: types.ModuleType(name)}):
            self.assertEqual(len(runner.tasks(unittest.TestSuite([cases(cls)]), 4)), 1)

    def test_regular_module_and_custom_suite_stay_intact(self):
        module = cases(GroupTests)
        class Custom(unittest.TestSuite):
            pass
        custom = Custom([module])
        units = runner.tasks(unittest.TestSuite([module, custom]), 4)
        self.assertIs(units[0][0], module)
        self.assertIs(units[1][0], custom)
        self.assertIsNone(units[1][2])

    def test_history_prioritizes_expensive_modules_and_cold_count_fallback(self):
        large = unittest.TestSuite([unittest.FunctionTestCase(lambda: None) for _ in range(8)])
        small = unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])
        units = [(large, "large", "a"), (small, "small", "b")]
        self.assertEqual(runner.ordered_tasks(units, {})[0][1], "large")
        self.assertEqual(runner.ordered_tasks(units, {"a": 1, "b": 100})[0][1], "small")
        self.assertEqual(runner.ordered_tasks(units, {"b": 0.1})[0][1], "large")

    def test_timing_history_is_bounded_optional_and_validated(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "timings.json"
            self.assertEqual(runner.load_timings(path), {})
            for raw in ("not json", "[]", '{"schema":2}', "x" * (runner.TIMING_LIMIT + 1)):
                path.write_text(raw, encoding="utf-8")
                self.assertEqual(runner.load_timings(path), {})
            path.write_text(json.dumps({"schema": 1, "seconds": {
                "a" * 64: 2.5, "b" * 64: -1, "c" * 64: float("nan"),
                "d" * 64: True, "e" * 64: "1", "f" * 64: 3601}}), encoding="utf-8")
            self.assertEqual(runner.load_timings(path), {"a" * 64: 2.5})

    @unittest.skipUnless(sys.platform == "linux", "CI uses Linux fork")
    def test_parallel_complete_and_shared_class_fixture(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "timings.json"
            marker = Path(directory) / "fixture"
            class Shared(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    marker.write_text("setup\n", encoding="utf-8")

                def test_a(self):
                    with marker.open("a", encoding="utf-8") as handle:
                        handle.write("a\n")

                def test_b(self):
                    with marker.open("a", encoding="utf-8") as handle:
                        handle.write("b\n")

                @classmethod
                def tearDownClass(cls):
                    with marker.open("a", encoding="utf-8") as handle:
                        handle.write("teardown\n")
            class Other(unittest.TestCase):
                def test_other(self):
                    pass
            suite = unittest.TestSuite([cases(Shared), cases(Other)])
            self.assertEqual(runner.run_parallel(suite, 3, 4, path), 0)
            self.assertEqual(marker.read_text().splitlines(), ["setup", "a", "b", "teardown"])
            self.assertEqual(len(runner.load_timings(path)), 2)

    @unittest.skipUnless(sys.platform == "linux", "CI uses Linux fork")
    def test_failure_count_mismatch_and_worker_crash_do_not_save_history(self):
        class Failing(unittest.TestCase):
            def test_fail(self):
                self.fail("expected negative-path fixture")
        class Crash(unittest.TestCase):
            def test_crash(self):
                os._exit(7)
        class Incomplete(unittest.TestSuite):
            def run(self, result, debug=False):
                return result
        class Good(unittest.TestCase):
            def test_good(self):
                pass
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            path = Path(directory) / "timings.json"
            for module in (cases(Failing), cases(Crash), Incomplete([cases(Good)])):
                suite = unittest.TestSuite([module, cases(Good)])
                self.assertEqual(runner.run_parallel(suite, 2, 2, path), 1)
                self.assertFalse(path.exists())
            self.assertEqual(runner.run_parallel(unittest.TestSuite([cases(Good)]), 2, 4, path), 1)
