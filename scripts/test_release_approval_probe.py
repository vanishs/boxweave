"""Hosted probe shares read verification but has no publication authority."""
from pathlib import Path
import copy
import hashlib
import json
import unittest
from unittest.mock import patch
import zipfile

from release_fixtures import pr225_native_approval_probe as probe
import release_native_approval as n
import release_artifact_fetch as fetch
from release_repository import PRODUCTION,Repository
import test_release_native_approval as fixture

class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.NativeReviewTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f
        self.scope=n.LAB_PROBE_READ
        target=self.scope.repository
        f.api.repository=target
        f.env.update(GITHUB_REPOSITORY=target.name,GITHUB_REPOSITORY_ID=str(target.id),
                     GITHUB_WORKFLOW_REF=target.name+"/"+self.scope.workflow+"@refs/heads/v1")
        f.run.update(path=self.scope.workflow,repository={"id":target.id},head_repository={"id":target.id})
        f.config["name"]=self.scope.environment
        f.review["environments"]=[{"id":f.config["id"],"name":self.scope.environment}]
        f.review["comment"]=n.PREFIX+" https://github.com/"+target.name+"/actions/runs/"+str(f.run["id"])
        f.api.get.side_effect=self.get
        # Real archive verification and job fixture; only git transport/remote
        # head is simulated. A hosted run must still exercise actual checks.
        self.git=patch.object(probe.p,"git",side_effect=self.git_read)
        self.git.start();self.addCleanup(self.git.stop)
    def git_read(self,root,*args):
        f=self.f
        if args==("rev-parse","HEAD"):return (f.run["head_sha"]+"\n").encode()
        if args==("rev-parse","HEAD^{tree}"):return b"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
        if args[:1]==("status",):return b""
        if args[:1]==("ls-remote",):return (f.run["head_sha"]+"\trefs/heads/v1\n").encode()
        raise AssertionError(args)
    def get(self,path):
        if path=="environments/"+self.scope.environment:
            return copy.deepcopy(self.f.config)
        return self.f.get(path)
    def packet(self,expected):
        f=self.f
        f.env["GITHUB_JOB"]="publication-review";f.history=[]
        result=probe.prepare(f.api,f.root,f.env,expected)
        f.package(result)
        f.meta["workflow_run"]["repository_id"]=self.scope.repository.id
        f.meta["workflow_run"]["head_repository_id"]=self.scope.repository.id
        return result
    def test_actual_readers_fixture_and_cross_scope(self):
        f=self.f
        packet=self.packet("approve")
        result=probe.verify(f.api,f.root,f.env,"approve")
        self.assertEqual(result["status"],"NATIVE_APPROVAL_READBACK_PASS")
        self.assertFalse(result["publication_authorized"])
        self.assertFalse(result["product_acceptance_verified"])
        self.assertFalse(packet["publication_authorized"])
        with self.assertRaises(ValueError):n.load_packet(f.api,f.env)
        with self.assertRaises(ValueError):n.verify_packet(f.api,f.f.row,f.root,f.env,f.f.api)
        f.env["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaises(ValueError):probe.verify(f.api,f.root,f.env,"approve")
    def test_negative_attestation_exact_error_and_no_false_pass(self):
        f=self.f;self.packet("reject-attestation")
        f.review["comment"]="Probe only"
        result=probe.verify(f.api,f.root,f.env,"reject-attestation")
        self.assertEqual(result["status"],"NEGATIVE_ATTESTATION_REJECTED")
        f.review["user"]["id"]=999
        with self.assertRaises(ValueError):probe.verify(f.api,f.root,f.env,"reject-attestation")
        f.review["user"]["id"]=8
        f.history=[]
        with self.assertRaises(ValueError):probe.verify(f.api,f.root,f.env,"reject-attestation")
    def test_repository_scoped_requests(self):
        target=self.scope.repository
        lab=fetch.Actions("fixture",repository=target)
        req=lab.request("environments/"+self.scope.environment)
        self.assertEqual(req.full_url,target.api+"environments/"+self.scope.environment)
        self.assertEqual(req.get_method(),"GET")
        with self.assertRaises(ValueError):fetch.Actions("fixture").request("environments/"+self.scope.environment)
        with self.assertRaises(ValueError):n.environment(fetch.Actions("fixture"),scope=self.scope)
    def test_fixture_packet_drift_and_no_writer_token(self):
        f=self.f;self.packet("approve")
        f.config["protection_rules"][0]["prevent_self_review"]=True
        with self.assertRaises(ValueError):probe.verify(f.api,f.root,f.env,"approve")
        f.config["protection_rules"][0]["prevent_self_review"]=False
        f.env["GH_TOKEN"]="should-not-be-present"
        with self.assertRaises(ValueError):probe.verify(f.api,f.root,f.env,"approve")
    def test_probe_template_has_no_writer_or_production_trigger(self):
        p=Path(__file__).parent/"release_fixtures/pr225-native-approval-probe.yml.example"
        raw=p.read_text()
        self.assertNotIn(": write",raw)
        self.assertNotIn("secrets.",raw)
        self.assertNotIn("create-github-app-token",raw)
        self.assertEqual(raw.count("ref: PR225_REVIEWED_COMMIT"),2)
        self.assertEqual(raw.count("github.repository_id == '1482746081'"),2)
        self.assertIn("name: pr225-native-approval-probe",raw)
        self.assertEqual(raw.count("persist-credentials: false"),4)
if __name__=="__main__":unittest.main()
