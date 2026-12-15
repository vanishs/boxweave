"""Offline tests; no installed credentials or native effects."""
import argparse
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bob_fixture_handoff import create_handoff, verify_handoff, fixture_create_case, provision_fixtures
from mcp_acceptance import ENDPOINT, run_local
from mcp_suite_ci import execute, setup_case
from mcp_suite_profiles import cases_for
from mcp_suite import validate

HEAD = "a" * 40
ORIGINAL = "1" * 32
BOX = "11111111-2222-4333-8444-555555555555"
STATUS = {"ready": True, "mcp_ready": True, "native": {"ready": True, "project": "user-1001"},
          "commit": HEAD, "version": "test", "binary_sha256": "b" * 64, "schema_version": 10,
          "project_capacity": {"owned": 1, "pending_creates": 0},
          "scoped_peer_capacity": {"active_directions": 0}}


def client_fixture():
    client = Mock()
    client.host_status.return_value = copy.deepcopy(STATUS)
    client.operation_get.return_value = {"operation_id": ORIGINAL, "action": "box_create",
        "state": "SUCCEEDED", "box_id": BOX, "resources": [{"type": "box", "role": "created", "id": BOX}]}
    client.call.return_value.structured = {"box": {"box_id": BOX, "project": "user-1001",
                                                  "native_state": "Running", "name": "fixture-a"}}
    return client


class HandoffTests(unittest.TestCase):
    def test_original_and_live_identity(self):
        with tempfile.TemporaryDirectory() as d:
            client = client_fixture()
            root = Path(d) / "handoff"
            manifest = create_handoff(client, [ORIGINAL], project="user-1001", commit=HEAD, output_dir=root)
            self.assertEqual(json.loads((root / "fixture-handoff.json").read_text()), manifest)
            self.assertEqual(verify_handoff(client, manifest, count=1), [BOX])
            for altered in (
                dict(manifest, controller=dict(manifest["controller"], project="foreign")),
                dict(manifest, fixtures=[dict(manifest["fixtures"][0], name="different")]),
                dict(manifest, fixtures=manifest["fixtures"] * 2),
            ):
                with self.assertRaises(ValueError):
                    verify_handoff(client, altered, count=1)
            for state in ("UNKNOWN", "FAILED", "VERIFYING"):
                client.operation_get.return_value["state"] = state
                with self.assertRaises(ValueError):
                    verify_handoff(client, manifest, count=1)
            client.operation_get.return_value["state"] = "SUCCEEDED"
            client.call.return_value.structured["box"]["native_state"] = "Stopped"
            with self.assertRaises(ValueError):
                verify_handoff(client, manifest, count=1)
            self.assertTrue(all(c.args[0] == "box_get" for c in client.call.call_args_list))

    def test_borrowed_setup_and_no_teardown(self):
        cases = cases_for("affected", case_ids=["exec-idempotency"])
        for body in ("PASS", "FAIL", "BLOCKED_UNKNOWN"):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as d:
                client = client_fixture()
                with patch("mcp_suite_ci.run_many", side_effect=[
                    {"verdict": "PASS", "elapsed_seconds": 0, "tool_calls": 1},
                    {"verdict": body, "elapsed_seconds": 0, "tool_calls": 1},
                ]) as run:
                    result = execute(client, cases, Path(d) / "suite", profile="affected", head=HEAD,
                                     status_check=lambda _: None, borrowed_ids=[BOX])
                self.assertEqual(result["verdict"], body)
                self.assertEqual(result["fixture_ownership"], "BORROWED_CALLER_CLEANUP")
                self.assertEqual(run.call_count, 2)
                setup = run.call_args_list[0].args[0][0]
                validate(setup)
                self.assertEqual([s["tool"] for s in setup["steps"]], ["box_wait_ready"])
                self.assertEqual(setup["steps"][0]["args"]["box_id"], BOX)
                self.assertEqual(run.call_args_list[1].kwargs["inputs"]["exec-idempotency"], {"box": BOX})
        self.assertEqual([s["tool"] for s in setup_case(2)["steps"]],
                         ["box_create", "box_wait_ready", "box_create", "box_wait_ready"])

    def test_provision_records_handoff_and_preserves_nonpass(self):
        requests = [{"name": "fixture-a", "image": "local-image"}]
        setup = fixture_create_case(requests)
        validate(setup)
        self.assertEqual([s["tool"] for s in setup["steps"]],
                         ["box_create", "box_start", "box_wait_ready"])
        self.assertEqual(setup["steps"][0]["args"]["image"], "local-image")
        self.assertIs(setup["steps"][0]["args"]["start"], False)
        self.assertEqual(setup["steps"][1]["args"]["box_id"], "${a}")
        self.assertNotEqual(setup["steps"][0]["args"]["idempotency_key"],
                            setup["steps"][1]["args"]["idempotency_key"])
        two = fixture_create_case(requests + [{"name": "fixture-b"}])
        validate(two)
        self.assertEqual([s["tool"] for s in two["steps"]],
                         ["box_create", "box_start", "box_wait_ready"] * 2)
        for invalid in ([], [{"name": "x", "security.privileged": True}],
                        [{"name": "x", "idempotency_key": "foreign-key"}],
                        [{"name": "x", "start": False}], [{"name": "x", "internet": True}],
                        [{"name": "x", "lxc.apparmor.profile": "unconfined"}],
                        [{"name": "x"}, {"name": "x"}]):
            with self.assertRaises(ValueError):
                fixture_create_case(invalid)
        for verdict in ("PASS", "FAIL", "BLOCKED_UNKNOWN"):
            with self.subTest(verdict=verdict), tempfile.TemporaryDirectory() as d:
                root = Path(d) / "create"
                client = client_fixture()
                client.allow_mutations = True

                def run(cases, _client, *, inputs, output_dir, evidence_kind):
                    output_dir.mkdir()
                    (output_dir / "bob-fixture-create.json").write_text(json.dumps({
                        "records": [{"step": "create-a", "verdict": "PASS",
                                     "receipt": {"operation_id": ORIGINAL, "state": "SUCCEEDED", "box_id": BOX}},
                                    {"step": "start-a", "verdict": verdict},
                                    {"step": "ready-a", "verdict": "PASS" if verdict == "PASS" else "SKIP"}]}))
                    return {"verdict": verdict}

                with patch("mcp_suite_batch.run_many", side_effect=run) as runner:
                    result = provision_fixtures(client, requests, project="user-1001", commit=HEAD,
                                                output_dir=root, disposable=True)
                    runner.assert_called_once()
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["recorded_create_receipts"],
                                 [{"slot": "a", "original": ORIGINAL, "verdict": "PASS",
                                   "state": "SUCCEEDED", "box_id": BOX}])
                self.assertTrue((root / "index.json").exists())
                self.assertEqual((root / "fixture-handoff.json").exists(), verdict == "PASS")
                if verdict == "PASS":
                    self.assertEqual(verify_handoff(client, json.loads(
                        (root / "fixture-handoff.json").read_text()), count=1), [BOX])

    def test_unknown_create_never_claims_box_or_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "create"
            client = client_fixture()
            client.allow_mutations = True

            def run(cases, _client, *, inputs, output_dir, evidence_kind):
                output_dir.mkdir()
                (output_dir / "bob-fixture-create.json").write_text(json.dumps({
                    "records": [{"step": "create-a", "verdict": "BLOCKED_UNKNOWN",
                                 "receipt": {"operation_id": ORIGINAL, "state": "UNKNOWN"}},
                                {"step": "start-a", "verdict": "SKIP"},
                                {"step": "ready-a", "verdict": "SKIP"}]}))
                return {"verdict": "BLOCKED_UNKNOWN"}

            with patch("mcp_suite_batch.run_many", side_effect=run) as runner:
                result = provision_fixtures(client, [{"name": "fixture-a"}], project="user-1001",
                                            commit=HEAD, output_dir=root, disposable=True)
            runner.assert_called_once()
            self.assertEqual(result["verdict"], "BLOCKED_UNKNOWN")
            self.assertEqual(result["recorded_create_receipts"],
                             [{"slot": "a", "original": ORIGINAL, "verdict": "BLOCKED_UNKNOWN",
                               "state": "UNKNOWN"}])
            self.assertFalse((root / "fixture-handoff.json").exists())
            client.operation_get.assert_not_called()

    def test_local_runner_borrows_existing_client_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            client = client_fixture()
            create_handoff(client, [ORIGINAL], project="user-1001", commit=HEAD, output_dir=root / "handoff")
            args = argparse.Namespace(profile="affected", token_file=None, token_env=None,
                                      url=ENDPOINT, expected_head=HEAD, ack_disposable=True,
                                      fixture_handoff=root / "handoff/fixture-handoff.json")
            cases = cases_for("affected", case_ids=["exec-idempotency"])
            with patch.dict("os.environ", {}, clear=True), patch("mcp_acceptance.LocalLease") as lease:
                result = run_local(args, cases, root / "no-client")
                self.assertEqual(result["verdict"], "ERROR")
                lease.assert_not_called()
                with patch("mcp_acceptance.LoopbackMCP") as conn, patch("mcp_acceptance.execute") as run:
                    conn.return_value.__enter__.return_value = client
                    run.return_value = {"verdict": "PASS", "stages": [], "fixture_ids": [BOX]}
                    result = run_local(args, cases, root / "borrow", supplied_token="synthetic-test")
                    self.assertEqual(result["verdict"], "PASS")
                    self.assertEqual(result["fixture_ownership"], "BORROWED_CALLER_CLEANUP")
                    self.assertEqual(run.call_args.kwargs["borrowed_ids"], [BOX])
                    lease.assert_not_called()
                    for invalid in (None, [], {"schema_version": 1}):
                        args.fixture_handoff = root / "invalid.json"
                        args.fixture_handoff.write_text(json.dumps(invalid))
                        outcome = run_local(args, cases, root / ("invalid-" + str(type(invalid).__name__)),
                                            supplied_token="synthetic-test")
                        self.assertEqual(outcome["verdict"], "ERROR")
                    self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
