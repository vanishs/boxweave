import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import runtime_health as health
else:
    import runtime_health as health


class RuntimeTests(unittest.TestCase):
    def test_missing_and_reset(self):
        for before, after in [(None, 1), (5, 1), (-1, 2), (1, None)]:
            self.assertIsNone(health.rate(before, after, 1))
        self.assertEqual(health.rate(2, 8, 2), 3)

    def test_watchdog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "sys/class/watchdog/watchdog0"
            path.mkdir(parents=True)
            (path / "identity").write_text("Softdog\n")
            info = health.host(root)["watchdogs"]["watchdog0"]
            self.assertEqual(info["identity"], "Softdog")
            self.assertIsNone(info["state"])

    @patch.object(health, "query")
    def test_restart(self, query):
        query.return_value = {"status": "Running", "pid": 4, "cpu": {"usage": 0}}
        first = health.sample("demo")
        query.return_value["pid"] = 5
        last = health.sample("demo")
        self.assertNotIn("cpu_cores", health.summarize(first, last)["box"])

    @patch.object(health, "query")
    def test_running(self, query):
        query.return_value = {"status": "Running", "pid": 4, "cpu": {"usage": 0},
                              "network": {"eth0": {"counters": {"bytes_sent": 5}}}}
        first = health.sample("demo")
        last = health.sample("demo")
        last["time"] = first["time"] + 2
        last["box"]["cpu_ns"] = 3000000000
        result = health.summarize(first, last)["box"]
        self.assertEqual(result["cpu_cores"], 1.5)
        self.assertEqual(result["interfaces"]["eth0"]["per_second"]["bytes_sent"], 0)

    def test_manager_plan_refuses_unknown_active_and_nowayout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "sys/class/watchdog/watchdog0"
            (path / "device").mkdir(parents=True)
            (path / "identity").write_text("hardware")
            for state, flag in [("active", "0"), ("inactive", "1"), ("", "0")]:
                (path / "state").write_text(state)
                (path / "nowayout").write_text(flag)
                with self.assertRaises(ValueError):
                    health.watchdog_plan(0, root)
            (path / "state").write_text("inactive")
            plan = health.watchdog_plan(0, root)
            self.assertIn("WatchdogDevice=/dev/watchdog0", plan)
            self.assertFalse((root / "etc").exists())
            (path / "identity").write_text("Software Watchdog")
            with self.assertRaises(ValueError):
                health.watchdog_plan(0, root)
