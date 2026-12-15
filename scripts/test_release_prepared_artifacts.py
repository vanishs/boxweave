"""Exercise original architecture ZIPs, package recovery and source drift."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import zipfile

import release_artifact_fetch as f
import release_build_claim as b
import release_candidate as c
import release_prepared_build as build
import test_release_candidate as fixture


class PreparedArtifactTests(unittest.TestCase):
    def setUp(self):
        x=fixture.CandidateTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        self.x=x
        self.claim={"format":1,"intent_id":"d"*64,"plan_sha256":"e"*64,
                    "tag":x.tag,"source":fixture.SOURCE,"dispatch_source":"c"*40,
                    "run_id":11,"attempt":1}
        self.run={"id":11,"run_attempt":1,"head_sha":"c"*40,"workflow_id":12345,
                  "path":".github/workflows/v1-release-orchestration.yml","event":"workflow_dispatch",
                  "head_branch":"v1","repository":{"id":c.REPO_ID},"head_repository":{"id":c.REPO_ID}}
        self.jobs=[]
        self.artifacts=[]
        self.archives={}
        for i,arch in enumerate(("amd64","arm64",None),1):
            name="prepared-candidate-package" if arch is None else "prepared-candidate-build-"+arch
            path=x.d/f"prepared-{i}.zip"
            with zipfile.ZipFile(path,"w") as z:
                for file in x.assets.iterdir():
                    if arch is None or file.name==f"boxweave-{x.tag}-linux-{arch}":
                        z.write(file,file.name)
            self.add(i,arch,path,name)
        self.api=Mock()
        self.api.get.side_effect=self.get
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(self.archives[aid].read_bytes())

    def add(self,i,arch,path,name):
        now=datetime.now(timezone.utc)
        self.jobs.append({"name":name,"id":100+i,"run_id":11,"run_attempt":1,"head_sha":"c"*40,
                          "status":"completed","conclusion":"success",
                          "started_at":(now-timedelta(minutes=2)).isoformat(),
                          "completed_at":(now-timedelta(seconds=5)).isoformat(),
                          "steps":[{"name":"Package exact prepared candidate" if arch is None else "Build original prepared candidate",
                                    "status":"completed","conclusion":"success"}]})
        self.archives[200+i]=path
        self.artifacts.append({"id":200+i,"name":b.artifact_name(self.claim,arch),
                               "size_in_bytes":path.stat().st_size,"digest":"sha256:"+c.sha(path.read_bytes()),
                               "expired":False,"created_at":(now-timedelta(minutes=1)).isoformat(),
                               "expires_at":(now+timedelta(days=7)).isoformat(),
                               "workflow_run":{"id":11,"head_sha":"c"*40,
                                               "repository_id":c.REPO_ID,"head_repository_id":c.REPO_ID}})

    def get(self,path):
        if path=="actions/runs/11/attempts/1":
            return self.run
        if path=="actions/runs/11/attempts/1/jobs?per_page=100":
            return {"total_count":len(self.jobs),"jobs":self.jobs}
        if path=="actions/runs/11/artifacts?per_page=100":
            return {"total_count":len(self.artifacts),"artifacts":self.artifacts}
        if path.startswith("actions/jobs/"):
            return next(x for x in self.jobs if str(x["id"])==path.rsplit("/",1)[1])
        if path.startswith("actions/artifacts/"):
            return next(x for x in self.artifacts if str(x["id"])==path.rsplit("/",1)[1])
        raise AssertionError(path)

    def acquire(self,name="acquired"):
        return f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/name)

    def test_exact_two_archives_and_recovery(self):
        first=self.acquire()
        second=self.acquire("resume")
        self.assertEqual(first,second)
        self.assertEqual(first["original"]["artifact_id"],203)
        self.assertEqual(first["architecture_origins"]["amd64"]["artifact_id"],201)
        self.assertEqual(first["architecture_origins"]["arm64"]["artifact_id"],202)
        self.assertEqual(first["original"]["dispatch_source"],"c"*40)
        self.assertEqual(first["assets"]["source"],fixture.SOURCE)

    def test_six_metadata_reads_three_archives_and_bound_one_archive(self):
        first=self.acquire()
        self.assertEqual(self.api.get.call_count,6)
        self.assertEqual(self.api.archive.call_count,3)
        self.assertEqual(len({x.args[0] for x in self.api.get.call_args_list}),6)
        self.api.reset_mock()
        digest=f.policy.fingerprint(first)
        bound=f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/"bound",bound_digest=digest)
        self.assertEqual(bound,first)
        self.assertEqual(self.api.get.call_count,6)
        self.api.archive.assert_called_once()
        self.assertEqual(self.api.archive.call_args.args[0],203)
        print("P5_PREPARED_COUNTS baseline_get=12 optimized_get=6 full_zip=3 bound_zip=1")

    def test_bound_exact_ids_reconstruct_same_seal_without_mutable_census(self):
        import json
        first = self.acquire()
        digest = f.policy.fingerprint(first)
        self.api.reset_mock()
        self.api.get.side_effect = lambda path: (self.fail("unexpected mutable census: " + path)
                                                 if "per_page" in path else self.get(path))
        # The full seal is non-authorizing input, canonical digest is checked
        # before metadata acquisition, and actual package bytes reconstruct it.
        actual = f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/"exact",
                                    bound_digest=digest,bound_index=deepcopy(first))
        self.assertEqual(actual, first)
        self.assertEqual(self.api.get.call_count, 7)
        self.api.archive.assert_called_once()
        self.assertEqual(self.api.archive.call_args.args[0],203)
        self.assertEqual({x.args[0] for x in self.api.get.call_args_list},
                         {"actions/runs/11/attempts/1", *("actions/jobs/"+str(x) for x in (101,102,103)),
                          *("actions/artifacts/"+str(x) for x in (201,202,203))})
        # Model the 44 jobs / 34 artifacts observed in the original run.
        # Compare metadata response bytes, excluding HTTP overhead and ZIPs.
        self.jobs.extend({"id":1000+i,"name":"native-lane","steps":[{"name":"test","status":"completed","conclusion":"success"}]*20}
                         for i in range(41))
        self.artifacts.extend({"id":2000+i,"name":"native-receipt","digest":"sha256:"+"a"*64,
                               "size_in_bytes":100,"expired":False}
                              for i in range(31))
        exact_paths=[x.args[0] for x in self.api.get.call_args_list]
        census_paths=["actions/runs/11/attempts/1","actions/runs/11/attempts/1/jobs?per_page=100",
                      "actions/runs/11/artifacts?per_page=100",*("actions/artifacts/"+str(x) for x in (201,202,203))]
        size=lambda paths: sum(len(json.dumps(self.get(p),separators=(",",":")).encode()) for p in paths)
        self.assertLess(size(exact_paths),size(census_paths))
        print(f"P2_BOUND_ID_COUNTS census_get=6 exact_get=7 census_bytes={size(census_paths)} exact_bytes={size(exact_paths)} package_zip=1")

    def test_bound_exact_ids_reject_wrong_index_before_metadata(self):
        first=self.acquire()
        digest=f.policy.fingerprint(first)
        cases=[(None,first),("a"*64,first)]
        foreign=deepcopy(first)
        foreign["build_claim"]["source"]="f"*40
        cases.append((f.policy.fingerprint(foreign),foreign))
        duplicate=deepcopy(first)
        duplicate["architecture_origins"]["amd64"]["job_id"]=duplicate["original"]["job_id"]
        cases.append((f.policy.fingerprint(duplicate),duplicate))
        for n,(bound,index) in enumerate(cases):
            with self.subTest(n=n), self.assertRaises(ValueError):
                self.api.reset_mock()
                f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/f"invalid-index-{n}",
                                   bound_digest=bound,bound_index=index)
            self.api.get.assert_not_called()
            self.api.archive.assert_not_called()

    def test_bound_exact_ids_fail_closed_without_census_fallback(self):
        first=self.acquire()
        digest=f.policy.fingerprint(first)
        for n,(path,field,value) in enumerate((
                ("actions/jobs/101","run_attempt",2),
                ("actions/jobs/101","id",999),
                ("actions/jobs/101","conclusion","failure"),
                ("actions/artifacts/201","expired",True),
                ("actions/artifacts/201","digest","sha256:"+"f"*64),
                ("actions/artifacts/201","id",999),
                ("actions/runs/11/attempts/1","run_attempt",2))):
            def get(p):
                if "per_page" in p:
                    self.fail("invalid indexed identity must not fall back")
                data=deepcopy(self.get(p))
                if p==path:
                    data[field]=value
                return data
            self.api.reset_mock()
            self.api.get.side_effect=get
            with self.subTest(field=field),self.assertRaises(ValueError):
                f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/f"invalid-exact-{n}",
                                   bound_digest=digest,bound_index=first)
            self.api.archive.assert_not_called()
        self.api.get.side_effect=lambda path: (_ for _ in ()).throw(f.PlannerReadFailure("Actions metadata",404)) if path=="actions/artifacts/201" else self.get(path)
        self.api.reset_mock()
        with self.assertRaises(f.PlannerReadFailure):
            f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/"missing-exact",
                               bound_digest=digest,bound_index=first)
        self.api.archive.assert_not_called()
        self.assertFalse(any("per_page" in x.args[0] for x in self.api.get.call_args_list))

    def test_bound_exact_index_env_and_corrupt_package(self):
        import json
        self.assertIsNone(f.bound_index_from_env({}))
        for raw in ("null","[]","{"," "*65537,'{"a":1,"a":2}'):
            with self.subTest(raw=raw[:20]),self.assertRaises(ValueError):
                f.bound_index_from_env({"BW_CANDIDATE_SEAL_INDEX":raw})
        first=self.acquire()
        index=f.bound_index_from_env({"BW_CANDIDATE_SEAL_INDEX":json.dumps(first)})
        self.assertEqual(index,first)
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"archive digest/size"):
            f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/"bad-exact-package",
                               bound_digest=f.policy.fingerprint(first),bound_index=index)

    def test_bound_readback_rejects_changed_original_arch_identity_without_arch_download(self):
        first=self.acquire()
        digest=f.policy.fingerprint(first)
        for field, value in (("digest","sha256:"+"f"*64),("expired",True),("id",999)):
            original=deepcopy(self.artifacts[0])
            self.artifacts[0][field]=value
            self.api.reset_mock()
            with self.subTest(field=field),self.assertRaises(ValueError):
                f.acquire_prepared(self.api,self.claim,fixture.ROOT,self.x.d/("bad-"+field),
                                   bound_digest=digest)
            self.assertNotIn(201,[call.args[0] for call in self.api.archive.call_args_list])
            self.assertNotIn(202,[call.args[0] for call in self.api.archive.call_args_list])
            self.artifacts[0]=original

    def test_package_architecture_pair_shares_one_inventory(self):
        root=self.x.d/"package-input"
        root.mkdir()
        old={arch:f.acquire_arch(self.api,self.claim,arch,root/arch)
             for arch in ("amd64","arm64")}
        self.assertEqual(self.api.get.call_count,8)
        self.assertEqual(self.api.archive.call_count,2)
        self.api.reset_mock()
        output=self.x.d/"shared-input"
        output.mkdir()
        actual=f.acquire_arch_pair(self.api,self.claim,output)
        self.assertEqual(actual,old)
        self.assertEqual(self.api.get.call_count,5)
        self.assertEqual(self.api.archive.call_count,2)
        print("P2_PACKAGE_PAIR_COUNTS baseline_get=8 optimized_get=5 zip=2")

    def test_package_pair_rejects_missing_or_duplicate_before_zip(self):
        root=self.x.d/"invalid-package"
        root.mkdir()
        self.artifacts[1]["id"]=self.artifacts[0]["id"]
        with self.assertRaises(ValueError):
            f.acquire_arch_pair(self.api,self.claim,root)
        self.api.archive.assert_not_called()
        self.artifacts.pop(1)
        with self.assertRaises(ValueError):
            f.acquire_arch_pair(self.api,self.claim,root)
        self.api.archive.assert_not_called()

    def test_multipage_shared_census_and_drift(self):
        # Simulate a large original run: two complete page scans for each
        # multi-page collection, not three repeated censuses per architecture.
        real=self.get
        self.jobs.extend({"id":1000+i,"name":"unrelated-"+str(i)} for i in range(100))
        self.artifacts.extend({"id":2000+i,"name":"unrelated-"+str(i)} for i in range(100))
        def get(path):
            for key,rows in (("jobs",self.jobs),("artifacts",self.artifacts)):
                if "/"+key+"?per_page=100" in path:
                    page=int(path.rsplit("&page=",1)[1]) if "&page=" in path else 1
                    return {"total_count":len(rows),key:deepcopy(rows[(page-1)*100:page*100])}
            return deepcopy(real(path))
        self.api.get.side_effect=get
        self.acquire()
        self.assertEqual(self.api.get.call_count,12)
        self.assertEqual(self.api.archive.call_count,3)
        self.api.reset_mock()
        calls=0
        def drift(path):
            nonlocal calls
            result=get(path)
            if "/jobs?per_page=100" in path:
                calls+=1
                if calls==4:
                    result["jobs"][-1]["name"]="changed"
            return result
        self.api.get.side_effect=drift
        with self.assertRaisesRegex(ValueError,"changed during pagination"):
            self.acquire("drift")
        self.api.archive.assert_not_called()

    def test_independent_row_drift_and_duplicate_fail_before_zip(self):
        real=self.get
        self.api.get.side_effect=lambda path: ({**deepcopy(real(path)),"digest":"sha256:"+"f"*64}
                                              if path=="actions/artifacts/201" else deepcopy(real(path)))
        with self.assertRaisesRegex(ValueError,"metadata drift"):
            self.acquire()
        self.api.archive.assert_not_called()
        self.api.get.side_effect=real
        self.artifacts.append({**self.artifacts[0],"id":999})
        with self.assertRaisesRegex(ValueError,"missing or ambiguous reserved artifact"):
            self.acquire("duplicate")
        self.api.archive.assert_not_called()

    def test_expired_architecture_and_corrupt_zip(self):
        self.artifacts[0]["expired"]=True
        with self.assertRaisesRegex(ValueError,"expired"):
            self.acquire()
        self.api.archive.assert_not_called()
        self.artifacts[0]["expired"]=False
        self.api.archive.side_effect=lambda aid,path:path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"archive digest/size"):
            self.acquire("bad")

    def test_refuse_build_if_original_exists(self):
        for arch in ("amd64","arm64",None):
            with self.assertRaisesRegex(ValueError,"original artifact already exists"):
                build.refuse_existing(self.api,self.claim,arch)

    def test_architecture_bytes_not_substituted(self):
        path=self.archives[201]
        name=f"boxweave-{self.x.tag}-linux-amd64"
        data=(self.x.assets/name).read_bytes()+b"changed"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr(name,data)
        self.artifacts[0].update(size_in_bytes=path.stat().st_size,digest="sha256:"+c.sha(path.read_bytes()))
        with self.assertRaisesRegex(ValueError,"differs from original architecture"):
            self.acquire()

    def test_wrong_producer_attempt_and_missing_arch(self):
        self.jobs[0]["run_attempt"]=2
        with self.assertRaises(ValueError):
            self.acquire()
        self.jobs[0]["run_attempt"]=1
        self.artifacts.pop(0)
        with self.assertRaisesRegex(ValueError,"missing or ambiguous reserved artifact"):
            self.acquire("other")

    def test_wrong_dispatch_sha(self):
        self.run["head_sha"]="b"*40
        with self.assertRaises(ValueError):
            self.acquire()


if __name__=="__main__":
    unittest.main()
