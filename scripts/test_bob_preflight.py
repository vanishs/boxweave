"""Composition verifies the build receipt before invoking native review."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from bob_preflight import reviewed_candidate, preflight
from bob_workspace import file_record

HEAD="a"*40
TREE="b"*40


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"source"
        self.source.mkdir()
        self.binary=self.root/"candidate"
        self.binary.write_bytes(b"synthetic candidate")
        (self.source/"install.sh").write_bytes(b"synthetic wrapper")
        self.receipt=self.root/"index.json"
        self.identity={"commit":HEAD,"tree":TREE,"root":str(self.source)}
        self.data={"scope":"LOCAL_SOURCE_DEVELOPMENT_ONLY","verdict":"PASS",
                   "source":self.identity,"stages":[{"id":"build","verdict":"PASS"}],
                   "candidate":{**file_record(self.binary),"commit":HEAD,
                                "wrapper":file_record(self.source/"install.sh")}}
        self.receipt.write_text(json.dumps(self.data))

    def test_receipt_and_bytes(self):
        with patch("bob_preflight.source_identity",return_value=self.identity):
            self.assertEqual(reviewed_candidate(self.receipt,self.source,HEAD),file_record(self.binary))
            self.binary.write_bytes(b"different bytes")
            with self.assertRaises(ValueError):
                reviewed_candidate(self.receipt,self.source,HEAD)

    def test_wrong_tree_and_incomplete_build(self):
        with patch("bob_preflight.source_identity",return_value=self.identity):
            for field,value in (("source",{"commit":HEAD,"tree":"c"*40}),("stages",[])):
                self.receipt.write_text(json.dumps({**self.data,field:value}))
                with self.assertRaises(ValueError):
                    reviewed_candidate(self.receipt,self.source,HEAD)

    def test_install_plan_never_claims_acceptance(self):
        with patch("bob_preflight.source_identity",return_value=self.identity), patch(
                "bob_preflight.plan",return_value={"verdict":"PLAN_RETURNED_REVIEW_REQUIRED",
                                                    "diagnostic":{"readiness":"REPORTED_READY"}}) as call:
            result=preflight(self.source,HEAD,self.root/"evidence",project="user-1001",
                             build_receipt=self.receipt,action="install")
            self.assertEqual(result["verdict"],"REVIEW_REQUIRED")
            self.assertEqual(call.call_args.kwargs["digest"],file_record(self.binary)["sha256"])
            self.assertEqual(json.loads((self.root/"evidence"/"index.json").read_text()),result)
