"""Offline tests for the one-command entry point; no credentials or real effects."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from mcp_acceptance import LocalLease, ENDPOINT, inspect_run, run_local, status_identity
from mcp_suite_profiles import cases_for

HEAD = "a" * 40
STATUS = {"ready": True, "mcp_ready": True, "native": {"ready": True, "project": "user-1001"},
          "commit": HEAD, "version": "1.0.0-test", "binary_sha256": "b" * 64, "schema_version": 8,
          "project_capacity": {"owned": 3, "pending_creates": 0},
          "scoped_peer_capacity": {"active_directions": 2}}


class LocalTests(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(status_identity(STATUS)["owned"], 3)
        with self.assertRaises(ValueError):
            status_identity(dict(STATUS, ready=False))

    def test_lease_receipt_and_revoke(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch("mcp_acceptance.pwd.getpwnam", return_value=Mock(pw_uid=1001)), \
                 patch("mcp_acceptance.os.geteuid", return_value=1001), \
                 patch("mcp_acceptance.Path.is_file", return_value=True):
                lease = LocalLease(root)
            fake = "synthetic-offline-marker"
            actor = "1" * 32
            with patch.object(lease, "command", side_effect=[
                    Mock(returncode=0, stdout="id=" + actor + " expires=2030-01-01T00:00:00Z\ntoken=" + fake + "\n"),
                    Mock(returncode=0)]) as command:
                self.assertEqual(lease.acquire(), fake)
                self.assertEqual(lease.release(), "REVOKED")
                self.assertEqual(command.call_args.args[-1], actor)
            self.assertNotIn(fake, "".join(p.read_text() for p in root.iterdir()))

    def test_issuance_uncertain_no_replay(self):
        with tempfile.TemporaryDirectory() as d:
            lease = LocalLease.__new__(LocalLease)
            lease.root, lease.project = Path(d), "user-1001"
            lease.actor_id, lease.state = None, "NOT_STARTED"
            with patch.object(lease, "command", return_value=Mock(returncode=1, stdout="")) as command:
                with self.assertRaises(ValueError):
                    lease.acquire()
                self.assertEqual(lease.release(), "ISSUANCE_UNCERTAIN")
                self.assertEqual(command.call_count, 1)

    def test_supplied_token_not_revoked_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            args = argparse.Namespace(profile="smoke", token_file=None, token_env="TEST_TOKEN",
                                      url=ENDPOINT, expected_head=HEAD)
            with patch.dict(os.environ, {"TEST_TOKEN": "synthetic-offline-marker"}), \
                 patch("mcp_acceptance.LoopbackMCP") as conn, \
                 patch("mcp_acceptance.LocalLease") as lease, \
                 patch("mcp_acceptance.execute") as execute:
                conn.return_value.__enter__.return_value.host_status.return_value = STATUS
                execute.return_value = {"verdict": "PASS", "stages": []}
                root = Path(d) / "run"
                result = run_local(args, cases_for("smoke"), root)
                self.assertEqual(result["verdict"], "PASS")
                self.assertEqual(result["credential"], "SUPPLIED_NOT_REVOKED")
                lease.assert_not_called()
                self.assertFalse(conn.call_args.kwargs["allow_mutations"])
                verify = execute.call_args.kwargs["status_check"]
                verify(STATUS)
                with self.assertRaises(ValueError):
                    verify(dict(STATUS, project_capacity={"owned": 4, "pending_creates": 0}))
                self.assertTrue(inspect_run(root)["final_index_present"])
                self.assertNotIn("synthetic-offline-marker", (root / "index.json").read_text())

    def test_auto_release_on_failure_and_revoke_failure(self):
        for body, revoked in (("FAIL", "REVOKED"), ("PASS", "REVOCATION_UNCERTAIN"),
                              ("INTERRUPTED", "REVOKED")):
            with self.subTest(body=body, revoked=revoked), tempfile.TemporaryDirectory() as d:
                args = argparse.Namespace(profile="full", token_file=None, token_env=None,
                                          url=ENDPOINT, expected_head=None)
                with patch.dict(os.environ, {}, clear=True), patch("mcp_acceptance.LocalLease") as lease, \
                     patch("mcp_acceptance.LoopbackMCP") as conn, patch("mcp_acceptance.execute") as execute:
                    lease.return_value.project = "user-1001"
                    lease.return_value.acquire.return_value = "synthetic-offline-marker"
                    lease.return_value.release.return_value = revoked
                    conn.return_value.__enter__.return_value.host_status.return_value = STATUS
                    execute.return_value = {"verdict": body, "stages": []}
                    result = run_local(args, cases_for("full"), Path(d) / "run")
                    self.assertEqual(result["verdict"], "ERROR" if body == "PASS" else body)
                    lease.return_value.release.assert_called_once()
                    self.assertTrue(conn.call_args.kwargs["allow_mutations"])


if __name__ == "__main__":
    unittest.main()
