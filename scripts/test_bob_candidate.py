"""Candidate relocation preserves exact reviewed build identity, not local build proof."""
import hashlib
import json
from pathlib import Path
import platform
import tempfile
import unittest
from unittest.mock import patch

from bob_candidate import export_candidate, import_candidate, validate_import
from bob_preflight import reviewed_candidate
from bob_workspace import file_record

HEAD="a"*40
TREE="b"*40


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.source=self.base/"source"
        self.source.mkdir()
        (self.source/"VERSION").write_text("1.3.1")
        (self.source/"install.sh").write_bytes(b"synthetic wrapper")
        self.binary=self.base/"candidate"
        self.binary.write_bytes(b"synthetic candidate")
        self.identity={"root":str(self.source),"commit":HEAD,"tree":TREE}
        self.receipt=self.base/"build.json"
        self.receipt.write_text(json.dumps({"scope":"LOCAL_SOURCE_DEVELOPMENT_ONLY",
            "verdict":"PASS","source":self.identity,"stages":[{"id":"build","verdict":"PASS"}],
            "candidate":{**file_record(self.binary),"commit":HEAD,"architecture":"amd64",
                "version":"1.3.1","wrapper":file_record(self.source/"install.sh")}}))
        for mod in ("bob_candidate","bob_preflight","bob_pipeline"):
            patcher=patch(mod+".source_identity",return_value=self.identity)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name,val in (("system","Linux"),("machine","x86_64")):
            patcher=patch("bob_candidate.platform."+name,return_value=val)
            patcher.start()
            self.addCleanup(patcher.stop)

    def portable(self):
        export_candidate(self.source,HEAD,self.receipt,file_record(self.receipt)["sha256"],self.base/"export")
        path=self.base/"export/index.json"
        return path,file_record(path)["sha256"]

    def test_relocated_candidate_and_distinct_evidence(self):
        path,digest=self.portable()
        moved=self.base/"relocated"
        moved.write_bytes(self.binary.read_bytes())
        result=import_candidate(self.source,HEAD,path,digest,moved,self.base/"import")
        self.assertEqual(result["scope"],"RECEIVED_CANDIDATE_VERIFIED_BYTES")
        self.assertNotIn("stages",result)
        local=self.base/"import/index.json"
        self.assertEqual(reviewed_candidate(local,self.source,HEAD,received=True)["sha256"],
                         file_record(self.binary)["sha256"])
        with self.assertRaises(ValueError):
            reviewed_candidate(local,self.source,HEAD)

    def test_changed_bytes_wrong_receipt_or_arch(self):
        path,digest=self.portable()
        for bad in ("0"*64,):
            with self.assertRaises(ValueError):
                import_candidate(self.source,HEAD,path,bad,self.binary,self.base/"bad")
        with patch("bob_candidate.platform.machine",return_value="aarch64"):
            with self.assertRaises(ValueError):
                validate_import(self.source,HEAD,path,digest,self.binary)
        self.binary.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            import_candidate(self.source,HEAD,path,digest,self.binary,self.base/"bad")
        self.assertFalse((self.base/"bad").exists())

    def test_pipeline_import_plan_binds_received_bytes(self):
        from bob_pipeline import compile_pipeline,run_pipeline,inspect_pipeline
        from bob_workspace import write_json
        path,digest=self.portable()
        manifest={"schema_version":1,"source":{"root":str(self.source),"commit":HEAD},"stages":[
          {"id":"receive","kind":"candidate-import","receipt":str(path),"receipt_sha256":digest,"binary":str(self.binary)},
          {"id":"review","kind":"maintenance-preflight","build_from":"receive","project":"user-1001",
            "action":"install","installed_source":None}]}
        plan,_=compile_pipeline(manifest)
        def preflight(root,commit,directory,**kwargs):
            self.assertTrue(kwargs["received"])
            self.assertEqual(kwargs["build_receipt"],self.base/"run/receive/index.json")
            directory.mkdir()
            result={"verdict":"REVIEW_REQUIRED"}
            write_json(directory/"index.json",result)
            return result
        with patch("bob_pipeline.preflight",side_effect=preflight):
            result=run_pipeline(manifest,plan["plan_sha256"],self.base/"run")
        self.assertEqual([s["verdict"] for s in result["stages"]],["PASS","REVIEW_REQUIRED"])
        self.assertEqual(inspect_pipeline(self.base/"run",plan["plan_sha256"])["verdict"],"REVIEW_REQUIRED")
        self.binary.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            compile_pipeline(manifest)
