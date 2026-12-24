"""Current Scoped install wrapper surface; no actual host writes."""
import contextlib
import io
import json
import subprocess
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "install.sh"
import install_core

NS = vars(install_core)


class CurrentInstallCLIContract(unittest.TestCase):
    def test_help_advertises_only_current_inputs(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["install.sh", "--help"]), contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit:
                NS["main"]()
        self.assertEqual(exit.exception.code, 0)
        for name in ("--guided-fresh-plan", "--pool", "--network", "--acl"):
            self.assertNotIn(name, output.getvalue())
        for name in ("--plan", "--apply", "--interactive", "--scoped-fresh-review-sha256",
                     "--upgrade", "--fresh", "--upgrade-status", "--upgrade-resume",
                     "--upgrade-review-sha256", "--confirm-host-prep-sha256", "--install-python"):
            self.assertIn(name, output.getvalue())

    def test_no_args_prints_help_without_host_action(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["install.sh"]), contextlib.redirect_stdout(output):
            NS["main"]()
        self.assertIn("--interactive", output.getvalue())
        self.assertIn("--confirm-host-prep-sha256", output.getvalue())

    def test_obsolete_selectors_refuse_before_candidate_access(self):
        selectors = [
            (["--guided-fresh-plan"], "legacy installation and upgrade unsupported"),
            (["--pool", "irrelevant"], "native scope is derived"),
            (["--network", "irrelevant"], "native scope is derived"),
            (["--acl", "irrelevant"], "native scope is derived"),
        ]
        # Invalid selectors are independent of privilege and candidate source.
        for uid in (0, 1000):
            for args, message in selectors:
                for candidate in (["--version", "v1.1.0"],
                                  ["--local-binary", "/unused/candidate", "--sha256", "a" * 64]):
                    with self.subTest(uid=uid, args=args, candidate=candidate), \
                            patch.object(sys, "argv", ["install.sh", *args, *candidate]), \
                            patch.object(NS["os"], "geteuid", return_value=uid), \
                            patch.dict(NS, {"get_bytes": lambda *a: self.fail("release accessed"),
                                            "Path": lambda *a: self.fail("local path accessed")}):
                        with self.assertRaisesRegex(NS["InstallError"], message):
                            NS["main"]()

    def test_valid_plan_still_requires_root(self):
        with patch.object(sys, "argv", ["install.sh", "--plan", "--version", "v1.1.0"]), \
                patch.object(NS["os"], "geteuid", return_value=1000), \
                patch.dict(NS, {"get_bytes": lambda *a: self.fail("candidate accessed")}):
            with self.assertRaisesRegex(NS["InstallError"], "local root required"):
                NS["main"]()


class DoctorPostflightTests(unittest.TestCase):
    def incomplete(self, mode="UNVERIFIED", reason="LOCAL_MCP_UNAVAILABLE", foreign=0):
        d = {"schema_version": 10, "ready": False, "diagnostic": {
            "installation": {"mode": mode, "candidate": "SCOPED_V2", "manifest": "VERIFIED",
                             "installed_identity": "VERIFIED", "service_unit": "ACTIVE"},
            "database": {"state": "OBSERVED"}, "ledger": {"foreign_rows": foreign},
            "native": {"state": "OBSERVED"},
            "mcp": {"state": "UNVERIFIED", "reason": reason},
            "private": "SENTINEL_NOT_LOGGED"}}
        return subprocess.CalledProcessError(1, ["doctor"], output=json.dumps(d))

    def test_transient_reobserves_only_same_doctor(self):
        from unittest.mock import Mock, call
        cmd = ["exact", "doctor"]
        observation = Mock(side_effect=[self.incomplete(), {"ready": True}])
        err = io.StringIO()
        with patch.dict(NS, {"command_json": observation}), patch.object(NS["time"], "sleep") as sleep:
            with contextlib.redirect_stderr(err):
                self.assertEqual(NS["doctor_postflight"](cmd), {"ready": True})
        self.assertEqual(observation.call_args_list, [call(cmd), call(cmd)])
        sleep.assert_called_once_with(1)
        self.assertIn("LOCAL_MCP_UNAVAILABLE", err.getvalue())
        self.assertNotIn("SENTINEL_NOT_LOGGED", err.getvalue())

    def test_conflict_foreign_and_exhaustion_never_succeed(self):
        from unittest.mock import Mock
        for failure, count in [(self.incomplete(mode="CONFLICT"), 1),
                               (self.incomplete(foreign=1), 1),
                               (self.incomplete(reason="LOCAL_MCP_UNEXPECTED_RESPONSE"), 1),
                               (self.incomplete(), 3)]:
            observation = Mock(side_effect=failure)
            with patch.dict(NS, {"command_json": observation}), patch.object(NS["time"], "sleep"):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaisesRegex(NS["InstallError"], "INSTALL_PHASE_UNVERIFIED: CONTROLLER_DOCTOR"):
                        NS["doctor_postflight"](["exact", "doctor"])
            self.assertEqual(observation.call_count, count)
