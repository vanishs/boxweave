"""Exact settled native evidence selection and mixed-run crosswalk.

The only automatic reuse source is the immutable original build invocation.
A supplied plan is scheduling data, not proof. The crosswalk independently
re-reads each selected producer, metadata and receipt from its exact invocation.
"""
from datetime import datetime,timezone
from pathlib import Path
import json
import os
import tempfile
import zipfile

import release_artifact_fetch as fetch
import release_build_claim as claims
import release_candidate as candidate
import release_prepared_evidence as native
import release_version_plan as policy
from release_plan import load_json

MAX_PLAN=65536


def invocation(run_id,attempt,dispatch_source):
    policy.require(candidate.positive(run_id) and candidate.positive(attempt)
                   and isinstance(dispatch_source,str) and policy.SHA.fullmatch(dispatch_source),
                   "invalid native invocation identity")
    return {"run_id":run_id,"attempt":attempt,"dispatch_source":dispatch_source}


def original_invocation(claim):
    return invocation(*(claim[k] for k in ("run_id","attempt","dispatch_source")))


def current_invocation(env):
    from release_native_approval import invocation as protected
    run,dispatch=protected(env)
    return invocation(run,1,dispatch)


def invocation_tuple(value):
    return tuple(value[k] for k in ("run_id","attempt","dispatch_source"))


def snapshot(api,origin,*,settled):
    rid,attempt,dispatch=invocation_tuple(origin)
    prefix=f"actions/runs/{rid}/attempts/{attempt}"
    run=api.get(prefix)
    policy.require(run.get("id")==rid and run.get("run_attempt")==attempt
                   and run.get("head_sha")==dispatch and run.get("head_branch")=="v1"
                   and run.get("event")=="workflow_dispatch"
                   and run.get("path","").split("@",1)[0]==native.WORKFLOW
                   and run.get("repository",{}).get("id")==candidate.REPO_ID
                   and run.get("head_repository",{}).get("id")==candidate.REPO_ID
                   and candidate.positive(run.get("workflow_id")),
                   "foreign native reuse invocation")
    if settled:
        policy.require(run.get("status")=="completed","native reuse invocation not settled")
    jobs=fetch.inventory(api,prefix+"/jobs?per_page=100","jobs")
    arts=fetch.inventory(api,f"actions/runs/{rid}/artifacts?per_page=100","artifacts")
    return run,jobs,arts


def lane_proof(api,claim,seal,lane,origin,snap):
    run,jobs,arts=snap
    rid,attempt,dispatch=invocation_tuple(origin)
    name="prepared-native-s25" if lane=="s25" else f"prepared-native-n2-{lane}"
    matching=[j for j in jobs if j.get("name")==name]
    policy.require(len(matching)==1,"missing or ambiguous native reuse job")
    job=matching[0]
    required=("Acquire exact prepared candidate","Retain exact native receipt",
              "Require original S25 assertions" if lane=="s25" else "Require original installed lane assertions")
    for step in required:
        policy.require(sum(x.get("name")==step and x.get("status")=="completed" and x.get("conclusion")=="success"
                           for x in job.get("steps",[]))==1,"missing original native assertion")
    expected=native.native_name(claim,lane,rid,attempt)
    matching=[a for a in arts if a.get("name")==expected]
    policy.require(len(matching)==1,"missing or ambiguous native reuse receipt")
    meta=fetch.read_artifact_metadata(api,matching[0],reason="native reuse metadata drift")
    original=candidate.archive_identity(meta,run,attempt,job,claim["source"],datetime.now(timezone.utc),
                                        dispatch_source=dispatch,max_archive=native.MAX_RECEIPT)
    with tempfile.TemporaryDirectory(prefix="boxweave-native-reuse-") as tmp:
        archive=Path(tmp)/"receipt.zip"
        api.archive(original["artifact_id"],archive)
        fetch.extract_verified(archive,original,Path(tmp)/"receipt",claim["tag"],
                               names={"native.json":native.MAX_RECEIPT})
        receipt=load_json((Path(tmp)/"receipt/native.json").read_bytes())
    native.validate_receipt(receipt,claim,seal,lane,run,attempt)
    return {"lane":lane,"original":original,"receipt":receipt}


def selected(proof):
    return {"lane":proof["lane"],"original":proof["original"],
            "receipt_sha256":policy.fingerprint(proof["receipt"])}


def unique(proofs):
    for key in ("job_id","artifact_id"):
        policy.require(len({p["original"][key] for p in proofs})==len(proofs),"duplicate native reuse "+key)
    policy.require(len({p["receipt"]["report"]["transcript_sha256"] for p in proofs})==len(proofs),
                   "duplicate native reuse transcript")


def validate_plan(plan,claim,seal,aggregate):
    claims.validate(claim)
    policy.require(claim["format"]==1 and isinstance(plan,dict)
                   and set(plan)=={"format","claim_sha256","seal_sha256","aggregate","reuse","fresh"}
                   and type(plan["format"]) is int and plan["format"]==1
                   and plan["claim_sha256"]==policy.fingerprint(claim)
                   and plan["seal_sha256"]==policy.fingerprint(seal)
                   and plan["aggregate"]==aggregate and invocation(*invocation_tuple(aggregate))==aggregate,
                   "native selection plan identity mismatch")
    reused=plan["reuse"]
    fresh=plan["fresh"]
    policy.require(isinstance(reused,list) and isinstance(fresh,list)
                   and len(reused)+len(fresh)==30 and sorted([x["lane"] for x in reused]+fresh)==native.required_lanes()
                   and [x["lane"] for x in reused]==sorted(x["lane"] for x in reused) and fresh==sorted(fresh),
                   "incomplete native selection partition")
    origin=original_invocation(claim)
    policy.require(not reused or origin["run_id"]!=aggregate["run_id"],"cannot reuse current native invocation")
    for entry in reused:
        original=entry["original"]
        policy.require(set(entry)=={"lane","original","receipt_sha256"}
                       and policy.DIGEST.fullmatch(entry["receipt_sha256"])
                       and original["run_id"]==origin["run_id"] and original["attempt"]==origin["attempt"]
                       and original["source"]==claim["source"]
                       and original["name"]==native.native_name(claim,entry["lane"],origin["run_id"],origin["attempt"])
                       and candidate.positive(original["job_id"]) and candidate.positive(original["artifact_id"])
                       and policy.DIGEST.fullmatch(original["archive_sha256"]),
                       "foreign native selection provenance")
    for key in ("job_id","artifact_id"):
        policy.require(len({x["original"][key] for x in reused})==len(reused),"duplicate selected native "+key)
    policy.require(len(policy.json_bytes(plan))<=MAX_PLAN,"native plan exceeds bound")
    return plan


def plan(api,claim,seal,aggregate,*,force_fresh=False):
    original=original_invocation(claim)
    proofs=[]
    if not force_fresh and original["run_id"]!=aggregate["run_id"]:
        try:
            snap=snapshot(api,original,settled=True)
        except (ValueError,KeyError,TypeError):
            # No complete, eligible original census: safe full replay.
            print("NATIVE_REUSE_ORIGINAL_UNAVAILABLE: full exact-candidate replay",flush=True)
        else:
            for lane in native.required_lanes():
                try:
                    proofs.append(lane_proof(api,claim,seal,lane,original,snap))
                except (ValueError,KeyError,TypeError,zipfile.BadZipFile):
                    # An invalid receipt never supplies a PASS. A fresh job
                    # may supply its own independent proof for this lane.
                    print("NATIVE_REUSE_LANE_UNAVAILABLE",lane,flush=True)
            try:
                unique(proofs)
            except ValueError:
                proofs=[]
                print("NATIVE_REUSE_DUPLICATE_PROVENANCE: full replay",flush=True)
    result={"format":1,"claim_sha256":policy.fingerprint(claim),"seal_sha256":policy.fingerprint(seal),
            "aggregate":aggregate,"reuse":[selected(p) for p in proofs],
            "fresh":sorted(set(native.required_lanes())-{p["lane"] for p in proofs})}
    return validate_plan(result,claim,seal,aggregate)


def validate_mixed(crosswalk,claim,seal):
    policy.require(crosswalk.get("format")==2 and set(crosswalk)=={
        "format","state","claim","seal_sha256","lanes","mapped_markers","scope","public_wan","selection"},
        "invalid mixed native crosswalk")
    selection=crosswalk["selection"]
    aggregate=selection["aggregate"]
    validate_plan(selection,claim,seal,aggregate)
    policy.require(bool(selection["reuse"]) and sorted(p["lane"] for p in crosswalk["lanes"])==native.required_lanes()
                   and crosswalk["claim"]==claim and crosswalk["seal_sha256"]==policy.fingerprint(seal)
                   and crosswalk["mapped_markers"]==72,"mixed report requires complete original reused lanes")
    reused={x["lane"]:x for x in selection["reuse"]}
    for proof in crosswalk["lanes"]:
        lane=proof["lane"]
        origin=original_invocation(claim) if lane in reused else aggregate
        ci=proof["receipt"]["ci"]
        policy.require((proof["original"]["run_id"],proof["original"]["attempt"],ci["dispatch_source"])
                       ==invocation_tuple(origin),"mixed native invocation relabeled")
        if lane in reused:
            policy.require(selected(proof)==reused[lane],"mixed reused proof changed")
    unique(crosswalk["lanes"])
    return aggregate


def collect(api,claim,seal,selection,aggregate):
    validate_plan(selection,claim,seal,aggregate)
    if not selection["reuse"]:
        return native.collect(api,claim,seal,*invocation_tuple(aggregate))
    origin=original_invocation(claim)
    snap=snapshot(api,origin,settled=True)
    fresh_snapshot=snapshot(api,aggregate,settled=False) if selection["fresh"] else None
    proofs=[]
    for entry in selection["reuse"]:
        proof=lane_proof(api,claim,seal,entry["lane"],origin,snap)
        policy.require(selected(proof)==entry,"selected original native evidence changed")
        proofs.append(proof)
    for lane in selection["fresh"]:
        proofs.append(lane_proof(api,claim,seal,lane,aggregate,fresh_snapshot))
    unique(proofs)
    result={"format":2,"state":"EXACT_NATIVE_CROSSWALK_PASS","claim":claim,
            "seal_sha256":policy.fingerprint(seal),"lanes":sorted(proofs,key=lambda p:p["lane"]),
            "mapped_markers":72,"scope":"EXACT_AMD64_CANDIDATE_NATIVE_ONLY",
            "public_wan":"SEPARATE_C04_GATE_NOT_INFERRED","selection":selection}
    validate_mixed(result,claim,seal)
    return result


def report_invocation(report):
    if report["format"]==2:
        return validate_mixed(report["native"],report["claim"],report["candidate"])
    policy.require(report["format"]==1 and report["native"]["format"]==1,"unsupported native acceptance format")
    values={(p["original"]["run_id"],p["original"]["attempt"],p["receipt"]["ci"]["dispatch_source"])
            for p in report["native"]["lanes"]}
    policy.require(len(values)==1,"review requires one original native acceptance")
    return invocation(*next(iter(values)))


def plan_main():
    from release_intent_http import Transport
    from release_intent_remote_store import RemoteStore
    from release_intent_github import GithubIntentAPI
    from release_controller_recovery import ordinary_recovery,verify_prepared_controller,head,independent_advance
    from release_seal_journal import verify
    from release_acceptance_reference import current_reference,require_supersession
    env=os.environ
    policy.require(env.get("GITHUB_JOB")=="native-plan","not native selection job")
    aggregate=current_invocation(env)
    claim=claims.validate(load_json(env["BW_BUILD_CLAIM"]))
    token=env["GH_TOKEN"]
    transport=Transport(token)
    api=fetch.Actions(token)
    row=RemoteStore(transport).get(claim["intent_id"])
    policy.require(row and row["state"]=="SOURCE_READY" and row["candidate_build"]==claim,
                   "native selection journal claim changed")
    seal=fetch.bound_index_from_env()
    verify(seal,row["candidate_seal_sha256"])
    policy.require(seal["build_claim"]==claim,"native selection seal claim mismatch")
    root=Path.cwd()
    reader=GithubIntentAPI(transport)
    if ordinary_recovery(env):
        verify_prepared_controller(root,row,reader,api,env)
    else:
        policy.require(head(root)==claim["source"],"native selection source changed")
        independent_advance(root,claim["source"],reader.protected_head())
    from release_acceptance import wait_quality_check
    wait_quality_check(lambda: fetch.quality_checks(api,claim["source"]),claim["source"])
    # Do not silently replace an accepted report. Explicit digest-pinned
    # supersession requires invalid old evidence and a new full acceptance.
    previous=current_reference(row)
    require_supersession(api,row,env.get("BW_SUPERSEDE_ACCEPTANCE",""),env.get("BW_RESUME_INTENT",""))
    result=plan(api,claim,seal,aggregate,force_fresh=previous is not None)
    modes=[lane for lane in result["fresh"] if lane!="s25"]
    outputs={"selection":json.dumps(result,sort_keys=True,separators=(",",":")),
             "n2_modes":json.dumps(modes,separators=(",",":")),
             "n2_needed":str(bool(modes)).lower(),"s25_needed":str("s25" in result["fresh"]).lower()}
    with Path(env["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:
        for key,value in outputs.items():
            out.write(key+"="+value+"\n")
    print(f"NATIVE_SELECTION reused={len(result['reuse'])} fresh={len(result['fresh'])}",flush=True)


if __name__=="__main__":
    from ci_read_metrics import GLOBAL
    try:
        plan_main()
    finally:
        GLOBAL.emit()
