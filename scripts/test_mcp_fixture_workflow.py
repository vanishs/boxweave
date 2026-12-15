"""Shared BOB/acceptance workflows: mocked installed identity, no credentials."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mcp_acceptance import ENDPOINT, run_local
from mcp_suite_profiles import cases_for
from test_bob_fixture_handoff import client_fixture, BOX, HEAD, ORIGINAL


class WorkflowTests(unittest.TestCase):
    def test_one_session_provision_and_acceptance(self):
        for verdict in ("PASS","BLOCKED_UNKNOWN"):
            with self.subTest(verdict=verdict), tempfile.TemporaryDirectory() as d:
                root=Path(d)
                request=root/"fixture.json"
                request.write_text(json.dumps({"name":"fixture-a","image":"local-image"}))
                client=client_fixture()
                status=client.host_status.return_value
                # Use the same immutable controller identity but account for
                # the one new fixture in the observed capacity.
                before=dict(status,project_capacity=dict(status["project_capacity"],owned=0))
                client.host_status.side_effect=[before]+[status]*12
                args=argparse.Namespace(profile="affected",token_file=None,token_env=None,
                      url=ENDPOINT,expected_head=HEAD,ack_disposable=True,
                      fixture_request=[request],fixture_handoff=None)
                cases=cases_for("affected",case_ids=["exec-idempotency"])

                def provision(_client,requests,*,project,commit,output_dir,disposable):
                    self.assertIs(_client,client)
                    output_dir.mkdir()
                    receipts=[{"slot":"a","original":ORIGINAL,"state":"SUCCEEDED","verdict":"PASS","box_id":BOX}]
                    if verdict=="PASS":
                        from bob_fixture_handoff import controller_identity, SCOPE
                        (output_dir/"fixture-handoff.json").write_text(json.dumps(
                           {"schema_version":1,"scope":SCOPE,"controller":controller_identity(status),
                            "fixtures":[{"original":ORIGINAL,"box_id":BOX,
                                         "name":client.call.return_value.structured["box"]["name"]}]}))
                    return {"verdict":verdict,"recorded_create_receipts":receipts}

                with patch.dict("os.environ",{},clear=True), \
                     patch("mcp_acceptance.LocalLease") as lease, \
                     patch("mcp_acceptance.LoopbackMCP") as conn, \
                     patch("mcp_acceptance.provision_fixtures",side_effect=provision) as provisioned, \
                     patch("mcp_acceptance.execute") as run:
                    conn.return_value.__enter__.return_value=client
                    run.return_value={"verdict":"PASS","stages":[],"fixture_ids":[BOX]}
                    result=run_local(args,cases,root/"run",supplied_token="synthetic-test")
                    self.assertEqual(result["verdict"],verdict)
                    self.assertEqual(result["fixture_ownership"],"CREATED_CALLER_CLEANUP")
                    lease.assert_not_called()
                    conn.assert_called_once()
                    provisioned.assert_called_once()
                    self.assertEqual(run.call_count,1 if verdict=="PASS" else 0)
                    if verdict=="PASS":
                        self.assertEqual(run.call_args.kwargs["borrowed_ids"],[BOX])
                    self.assertTrue((root/"run"/"index.json").exists())

    def test_bob_delegates_same_cli(self):
        from bob_local import main
        with patch("mcp_acceptance.main",return_value=7) as acceptance:
            result=main(["fixture-acceptance","--args-file","fixture.json",
                         "--case","exec-idempotency","--commit",HEAD,"--output-dir","report",
                         "--token-env","AUTHORIZED_TEST","--ack-disposable","--endpoint-matrix"])
            self.assertEqual(result,7)
            argv=acceptance.call_args.args[0]
            self.assertIn("--fixture-request",argv)
            self.assertIn("--endpoint-matrix",argv)
            self.assertIn("AUTHORIZED_TEST",argv)


if __name__=="__main__":
    unittest.main()
