"""Coverage and isolation checks for the offline CI runner."""
import sys
import types
import unittest
from unittest.mock import patch

import ci_python_groups as runner


class GroupTests(unittest.TestCase):
    def test_large_independent_fixture_and_shared_fallback(self):
        name = "test_bwdev_duodiscover"
        module = types.ModuleType(name)
        cls = type("DuoDiscoverTests", (unittest.TestCase,), {
            "__module__": name, **{f"test_{i}": lambda self: None for i in range(8)}})
        suite = unittest.TestSuite([unittest.TestSuite([
            unittest.defaultTestLoader.loadTestsFromTestCase(cls)])])
        with patch.dict(sys.modules, {name: module}):
            groups = runner.partition(suite, 3)
            self.assertEqual([g.countTestCases() for g in groups], [3, 3, 2])
            self.assertCountEqual([t.id() for group in groups for t in group],
                                  [t.id() for t in next(iter(next(iter(suite))))])
            module.setUpModule = lambda: None
            self.assertEqual(len(runner.partition(suite, 3)), 1)
            del module.setUpModule
            cls.setUpClass = classmethod(lambda cls: None)
            self.assertEqual(len(runner.partition(suite, 3)), 1)

    def test_regular_module_stays_together(self):
        suite = unittest.TestSuite([unittest.TestSuite([
            unittest.defaultTestLoader.loadTestsFromTestCase(GroupTests)])])
        self.assertEqual(len(runner.partition(suite, 3)), 1)
