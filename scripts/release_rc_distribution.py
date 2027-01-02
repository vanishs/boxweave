"""Exact lightweight RC distribution evidence, never a Stable qualification.

Candidate code only runs on the original read-only build workers. Privileged
publication reads a small regular-file snapshot of the pinned source using
the protected controller, and never imports or executes candidate scripts.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile

import release_candidate as candidate
import release_version_plan as policy
import release_artifact_fetch as fetch
from release_build_claim import validate
from release_rc_source import ensure_retained
from release_seal_journal import verify
from release_plan import load_json

SCOPE=["Exact original RC distribution and source identity",
       "Native lifecycle, full regression and additional product gates NOT_RUN",
       "Experimental prerelease, no Stable promotion or host qualification"]
POLICY="RC_DISTRIBUTION_ONLY_V1"
COVERAGE={"distribution_architectures":"amd64,arm64",
          "build_identity_cgo_sqlite_license":"PASS",
          "exact_asset_inventory_and_checksums":"PASS",
          "full_source_regression":"NOT_RUN",
          "native_lifecycle_n2_s25":"NOT_RUN",
          "additional_product_evidence":"NOT_RUN",
          "public_wan":"NOT_RUN",
          "stable_qualification":"NOT_RUN"}
MAX_SEAL=256*1024


def enabled(row):
    return row.get("plan",{}).get("version_mode")=="rc-tag-only-v1"


def report(claim,seal):
    validate(claim)
    policy.require(claim["format"]==2 and seal.get("format")==1
                   and seal.get("build_claim")==claim and seal.get("intent_id")==claim["intent_id"]
                   and seal["assets"]["tag"]==claim["tag"] and seal["assets"]["source"]==claim["source"],
                   "invalid original RC distribution seal")
    assets=seal["assets"]
    limits=candidate.candidate_inventory(claim["tag"],assets["files"])
    policy.require(candidate.LICENSE_ASSET in limits and
                   set(seal["architecture_origins"])=={"amd64","arm64"},
                   "missing RC architecture or license provenance")
    for name,entry in assets["files"].items():
        policy.require(candidate.positive(entry["size"]) and entry["size"]<=limits[name]
                       and policy.DIGEST.fullmatch(entry["sha256"]),"invalid RC asset identity")
    policy.require(assets["files"]["release.json"]["sha256"]==assets["manifest_sha256"]
                   and assets["files"]["SHA256SUMS"]["sha256"]==assets["checksums_sha256"],
                   "RC manifest or checksum digest differs")
    origins=[seal["original"],*seal["architecture_origins"].values()]
    for original in origins:
        policy.require(original["source"]==claim["source"]
                       and original["dispatch_source"]==claim["dispatch_source"]
                       and original["run_id"]==claim["run_id"] and original["attempt"]==claim["attempt"]
                       and candidate.positive(original["artifact_id"]) and candidate.positive(original["job_id"])
                       and policy.DIGEST.fullmatch(original["archive_sha256"]),
                       "RC original producer identity changed")
    for key in ("job_id","artifact_id"):
        policy.require(len({o[key] for o in origins})==3,"reused RC producer identity")
    for arch,origin in seal["architecture_origins"].items():
        policy.require(origin["binary"]==assets["files"][f"boxweave-{claim['tag']}-linux-{arch}"],
                       "RC packaged binary differs from original")
    return {"format":1,"state":"RC_DISTRIBUTION_PASS","claim":claim,"candidate":seal,
            "candidate_sha256":policy.fingerprint(seal),"coverage":dict(COVERAGE),
            "publication_authorized":False}


def checked_report(row,value):
    policy.require(enabled(row) and isinstance(value,dict) and value.get("state")=="RC_DISTRIBUTION_PASS"
                   and value.get("claim")==row.get("candidate_build"),
                   "tag-only RC requires its own distribution evidence contract")
    rebuilt=report(row["candidate_build"],value["candidate"])
    policy.require(rebuilt==value,"RC distribution report changed")
    verify(value["candidate"],row["candidate_seal_sha256"])
    return value["candidate"]


def approval_ok(row,approval):
    if not enabled(row):
        proof=approval.get("native_review",{})
        if isinstance(proof,dict) and proof.get("format")==5:
            from release_native_approval import CORE_POLICY,validate_proof
            validate_proof(proof)
            return (approval.get("approved_by")==CORE_POLICY
                    and approval.get("additional_gates_verified") is False
                    and not approval.get("distribution_only_verified"))
        return approval.get("additional_gates_verified") is True and not approval.get("distribution_only_verified")
    proof=approval.get("native_review",{})
    return (approval.get("distribution_only_verified") is True
            and approval.get("additional_gates_verified") is False
            and proof.get("format") in (2,4))


def auto_decision(row):
    policy.require(enabled(row),"not a lightweight RC")
    claim=validate(row["candidate_build"])
    policy.require(claim["format"]==2 and policy.DIGEST.fullmatch(row["candidate_seal_sha256"]),
                   "unsealed lightweight RC")
    return {"policy":POLICY,"source":claim["source"],"origin_sha256":policy.fingerprint(claim["rc_origin"]),
            "claim_sha256":policy.fingerprint(claim),"seal_sha256":row["candidate_seal_sha256"],
            "limitations":["FULL_REGRESSION_NOT_RUN","NATIVE_LIFECYCLE_NOT_RUN","ADDITIONAL_PRODUCT_GATES_NOT_RUN",
                           "PUBLIC_WAN_NOT_RUN","STABLE_QUALIFICATION_NOT_RUN"]}


def controller_context(root,row,env,reader):
    """Bind a protected controller, not the topic candidate, to authorization."""
    from release_controller_recovery import head,independent_advance,delta,verify_resume_controller
    origin=row["plan"]["rc_origin"]
    ensure_retained(root,origin)
    controller=env.get("GITHUB_SHA","")
    policy.require(head(root)==controller and env.get("GITHUB_WORKFLOW_SHA")==controller,
                   "RC controller checkout is not the protected dispatch source")
    independent_advance(root,controller,reader.protected_head())
    changes=delta(root,origin["controller_source"],controller) if controller!=origin["controller_source"] else []
    return {"controller":controller,"controller_delta_sha256":policy.fingerprint(changes)}


def regular_blob(root,source,path,limit):
    raw=policy.git(root,"ls-tree",source,"--",path).decode("utf-8").strip()
    metadata,actual=raw.split("\t",1)
    mode,kind,blob=metadata.split()
    policy.require(actual==path and mode in ("100644","100755") and kind=="blob"
                   and policy.SHA.fullmatch(blob),"invalid RC source data entry")
    size=int(policy.git(root,"cat-file","-s",blob))
    policy.require(0<size<=limit,"RC source data exceeds bound")
    data=policy.git(root,"cat-file","blob",blob)
    policy.require(len(data)==size,"RC source blob size mismatch")
    return data


@contextmanager
def candidate_data(root,row,reader,env):
    """Detached no-checkout worktree containing only exact approved data paths."""
    controller_context(root,row,env,reader)
    source=row["merged_source"]
    from v1_release_manifest import MAX_SCRIPT_ASSET_BYTES
    from generate_install_wrapper import SOURCE_LAUNCHER
    from release_licenses import MAX_LICENSE
    paths={"VERSION":128,"go.mod":256*1024,"LICENSE":MAX_LICENSE,
           "install.sh":MAX_SCRIPT_ASSET_BYTES,"scripts/uninstall_core.py":MAX_SCRIPT_ASSET_BYTES,
           "release-licenses/LICENSES.txt":MAX_LICENSE,"release-licenses/inventory.json":256*1024}
    with tempfile.TemporaryDirectory(prefix="boxweave-rc-data-") as tmp:
        data=Path(tmp)/"source"
        args=["git","-C",str(root),"-c","core.hooksPath=/dev/null","worktree"]
        subprocess.run([*args,"add","--detach","--no-checkout","--quiet",str(data),source],
                       check=True,timeout=120)
        try:
            for path,limit in paths.items():
                target=data/path
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(regular_blob(root,source,path,limit))
            if (data/"install.sh").read_bytes() == SOURCE_LAUNCHER:
                (data/"scripts/install_core.py").write_bytes(
                    regular_blob(root, source, "scripts/install_core.py", MAX_SCRIPT_ASSET_BYTES))
            policy.require((data/"VERSION").read_bytes()==(row["plan"]["source_version"]+"\n").encode(),
                           "RC tracked VERSION differs")
            yield data
        finally:
            subprocess.run([*args,"remove","--force",str(data)],check=True,timeout=90)


def original_seal(api,row):
    """Reuse the small original verified seal before requesting package bytes."""
    claim=validate(row["candidate_build"])
    run,jobs,arts=fetch.prepared_snapshot(api,claim)
    policy.require(run.get("id")==claim["run_id"] and run.get("run_attempt")==claim["attempt"]
                   and run.get("head_branch")=="v1" and run.get("event")=="workflow_dispatch"
                   and run.get("path","").split("@",1)[0]==".github/workflows/v1-release-orchestration.yml",
                   "RC seal producer run mismatch")
    jobs=[j for j in jobs if j.get("name")=="verify-original-prepared-candidate"]
    name=f"prepared-candidate-seal-{claim['run_id']}-{claim['attempt']}"
    arts=[a for a in arts if a.get("name")==name]
    policy.require(len(jobs)==len(arts)==1,"original RC seal artifact not retained")
    job=jobs[0]
    from ci_source_evidence import success_step
    policy.require(success_step(job,"Verify original package and both architecture producer archives"),
                   "original RC seal verification not successful")
    meta=fetch.read_artifact_metadata(api, arts[0], reason="RC seal metadata drift")
    identity=candidate.archive_identity(meta,run,claim["attempt"],job,claim["source"],datetime.now(timezone.utc),
                dispatch_source=claim["dispatch_source"],max_archive=MAX_SEAL)
    with tempfile.TemporaryDirectory(prefix="boxweave-rc-seal-") as tmp:
        root=Path(tmp)
        archive=root/"seal.zip"
        api.archive(identity["artifact_id"],archive)
        fetch.extract_verified(archive,identity,root/"data","",names={"prepared-seal.json":MAX_SEAL})
        seal=load_json((root/"data/prepared-seal.json").read_bytes())
    verify(seal,row["candidate_seal_sha256"])
    return seal


def review_report(api,row,root,reader,env):
    from ci_source_evidence import FAILURES
    try:
        seal=original_seal(api,row)
        print("RC_REVIEW_SOURCE=ORIGINAL_SEAL",flush=True)
    except FAILURES:
        # A resumed preparation may have sealed the original package in
        # another invocation. Reconstruct only its durably bound digest.
        with candidate_data(root,row,reader,env) as data, tempfile.TemporaryDirectory() as tmp:
            seal=fetch.acquire_prepared(api,row["candidate_build"],data,Path(tmp)/"assets",
                                       bound_digest=row["candidate_seal_sha256"])
        print("RC_REVIEW_SOURCE=BOUND_PACKAGE",flush=True)
    result=report(row["candidate_build"],seal)
    checked_report(row,result)
    return result


def exact_report(api,row,data,output):
    seal=fetch.acquire_prepared(api,row["candidate_build"],data,output,
                               bound_digest=row["candidate_seal_sha256"])
    value=report(row["candidate_build"],seal)
    checked_report(row,value)
    return value
