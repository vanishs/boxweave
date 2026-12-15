"""Recover original successful crosswalk artifact and revalidate every producer.

Only same candidate seal, source, native invocation and original archive are
eligible. The authoritative crosswalk job had already verified each lane ZIP.
Re-read all current immutable metadata, but do not re-download the 30 ZIPs.
An expired or changed original is not a PASS.
"""
from datetime import datetime,timezone
from pathlib import Path
import tempfile

import release_acceptance as accept
import release_artifact_fetch as fetch
import release_candidate as candidate
import release_prepared_evidence as native
import release_version_plan as policy
from release_plan import load_json

MAX_REPORT=2*1024*1024


def original_report(api,claim,run_id,attempt,dispatch_source,*,allow_reconstruction=False,with_origin=False):
    prefix=f"actions/runs/{run_id}/attempts/{attempt}"
    jobs=fetch.inventory(api, prefix+"/jobs?per_page=100", "jobs")
    matching=[j for j in jobs if j.get("name")=="prepared-exact-native-crosswalk"]
    if allow_reconstruction and (run_id,attempt,dispatch_source)==(claim.get("run_id"),claim.get("attempt"),claim.get("dispatch_source")):
        # Only a settled original invocation with a failed/cancelled summary
        # and no retained report may be reconstructed. A successful but
        # missing/corrupt report, ambiguous metadata or expired producer is
        # not silently replaced by a convenient PASS.
        if len(matching)==1 and matching[0].get("status")=="completed" and matching[0].get("conclusion") in ("failure","cancelled","skipped"):
            job=matching[0]
            run=api.get(prefix)
            policy.require(job.get("run_id")==run_id and job.get("run_attempt")==attempt
                           and job.get("head_sha")==dispatch_source and candidate.positive(job.get("id"))
                           and run.get("id")==run_id and run.get("run_attempt")==attempt
                           and run.get("head_sha")==dispatch_source and run.get("status")=="completed"
                           and run.get("event")=="workflow_dispatch" and run.get("head_branch")=="v1"
                           and run.get("path","").split("@",1)[0]==native.WORKFLOW
                           and run.get("repository",{}).get("id")==candidate.REPO_ID
                           and run.get("head_repository",{}).get("id")==candidate.REPO_ID,
                           "original failed crosswalk invocation not established")
            arts=fetch.inventory(api,f"actions/runs/{run_id}/artifacts?per_page=100","artifacts")
            policy.require(not any(a.get("name")==f"prepared-native-crosswalk-{run_id}-{attempt}" for a in arts),
                           "original crosswalk artifact exists; investigate original report")
            return None
    policy.require(len(matching)==1 and matching[0].get("status")=="completed"
                   and matching[0].get("conclusion")=="success"
                   and matching[0].get("run_id")==run_id
                   and matching[0].get("run_attempt")==attempt
                   and matching[0].get("head_sha")==dispatch_source,
                   "original successful crosswalk job not established")
    job=matching[0]
    run=api.get(prefix)
    policy.require(run.get("id")==run_id and run.get("run_attempt")==attempt
                   and run.get("head_sha")==dispatch_source and run.get("event")=="workflow_dispatch"
                   and run.get("head_branch")=="v1" and run.get("path","").split("@",1)[0]==native.WORKFLOW,
                   "wrong original crosswalk run")
    for step in ("Reacquire immutable candidate and collect original CI evidence","Retain verified acceptance report"):
        policy.require(sum(x.get("name")==step and x.get("status")=="completed"
                           and x.get("conclusion")=="success" for x in job.get("steps",[]))==1,
                       "original crosswalk assertion or upload not verified")
    arts=fetch.inventory(api, f"actions/runs/{run_id}/artifacts?per_page=100", "artifacts")
    name=f"prepared-native-crosswalk-{run_id}-{attempt}"
    matches=[a for a in arts if a.get("name")==name]
    policy.require(len(matches)==1,"missing or ambiguous original crosswalk artifact")
    meta=fetch.read_artifact_metadata(api, matches[0], reason="crosswalk artifact metadata drift")
    original=candidate.archive_identity(meta,run,attempt,job,claim["source"],datetime.now(timezone.utc),
                                       dispatch_source=dispatch_source,max_archive=MAX_REPORT)
    with tempfile.TemporaryDirectory(prefix="boxweave-original-crosswalk-") as tmp:
        archive=Path(tmp)/"original.zip"
        api.archive(original["artifact_id"],archive)
        fetch.extract_verified(archive,original,Path(tmp)/"data",claim["tag"],
                               names={"native-crosswalk.json":MAX_REPORT})
        report=load_json((Path(tmp)/"data/native-crosswalk.json").read_bytes())
    policy.require(report["claim"]==claim and accept.report(claim,report["candidate"],report["native"],report["quality"])==report,
                   "original crosswalk report changed")
    from release_native_recovery import report_invocation,invocation_tuple
    policy.require(invocation_tuple(report_invocation(report))==(run_id,attempt,dispatch_source),
                   "original report producer invocation differs")
    return (report,original) if with_origin else report


def revalidate_native(api,claim,seal,retained):
    from release_native_recovery import report_invocation,invocation_tuple,collect
    producer=report_invocation(retained)
    if retained["format"]==2:
        # Mixed-run acceptance re-verifies actual lane ZIP bytes, not an
        # untrusted external cache or a relabeled original invocation.
        crosswalk=collect(api,claim,seal,retained["native"]["selection"],producer)
    else:
        crosswalk=native.collect(api,claim,seal,*invocation_tuple(producer),cached=retained["native"])
    policy.require(crosswalk==retained["native"],"retained native acceptance changed")
    return crosswalk


def exact_report(api,claim,root,directory,run_id,attempt,dispatch_source,*,allow_reconstruction=False,bound_digest=None,reference=None):
    if reference is not None:
        retained,original=original_report(api,claim,run_id,attempt,dispatch_source,with_origin=True)
        policy.require(original==reference["original"] and policy.fingerprint(retained)==reference["report_sha256"]
                       and bound_digest==reference["seal_sha256"],"bound acceptance artifact changed")
    else:
        retained=original_report(api,claim,run_id,attempt,dispatch_source,allow_reconstruction=allow_reconstruction)
    from release_seal_journal import verify
    if bound_digest is not None:
        policy.require(isinstance(bound_digest,str) and policy.DIGEST.fullmatch(bound_digest),
                       "invalid bound candidate seal digest")
        if retained is not None:
            verify(retained["candidate"],bound_digest)
    # The journal or already accepted publication capsule supplies the
    # durable digest, never the downloaded crosswalk itself. Preserve full
    # archive acquisition for historical callers without a bound digest.
    seal=fetch.acquire_prepared(api,claim,root,directory,bound_digest=bound_digest)
    if bound_digest is not None:
        verify(seal,bound_digest)
    if retained is not None:
        policy.require(seal==retained["candidate"],"original crosswalk candidate seal differs")
    if retained is not None:
        crosswalk=revalidate_native(api,claim,seal,retained)
    else:
        crosswalk=native.collect(api,claim,seal,run_id,attempt,dispatch_source)
    checks=fetch.quality_checks(api,claim["source"])
    result=accept.report(claim,seal,crosswalk,accept.quality_check(checks,claim["source"]))
    if reference is not None:
        policy.require(policy.fingerprint(result)==reference["report_sha256"],"bound acceptance readback changed")
    if retained is None:
        print("ORIGINAL_NATIVE_CROSSWALK_RECONSTRUCTED: exact retained producers reverified; no new build or native run")
    return result
