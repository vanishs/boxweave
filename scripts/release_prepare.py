"""Trusted release preparation: separate capture from remote write authority.

This stage stops at the exact prepared source. It cannot publish or upload
release assets. The enabling configuration must remain disabled until isolated
GitHub authorization and cancellation/merge tests have passed.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import time

import release_intent as intent
import release_closeout as closeout
import release_build_claim as build_claim
import release_plan as planner
import release_version_plan as policy
from release_intent_github import GithubIntentAPI
from release_intent_http import Transport, RequestFailed
from release_intent_remote_store import RemoteStore

MAX_BUNDLE = 64 * 1024 * 1024
PREPARATION_WAIT_SECONDS = 1800
PREPARATION_POLL_SECONDS = 30
TERMINAL = {"SOURCE_READY", "NO_RELEASE", "BLOCKED", "PUBLISHING", "PUBLISHED", "RETIRED"}
WAITING_STATES = frozenset(("PR_READY", "MERGE_PENDING"))


def preparation_exit_code(state):
    """A bounded waiting handoff is successful preparation control, not release."""
    return 0 if state in WAITING_STATES or state in ("SOURCE_READY", "NO_RELEASE") else 2


def bounded_json(path):
    with path.open("rb") as f:
        raw = f.read(MAX_BUNDLE + 1)
    policy.require(len(raw) <= MAX_BUNDLE, "oversized preparation input")
    return planner.load_json(raw)


def workflow_context(env, root):
    policy.require(env.get("GITHUB_ACTIONS") == "true"
                   and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                   and env.get("GITHUB_REPOSITORY") == planner.REPO
                   and env.get("GITHUB_REF") == "refs/heads/v1"
                   and env.get("GITHUB_REF_PROTECTED") == "true",
                   "requires explicit protected v1 workflow dispatch")
    source = env.get("GITHUB_SHA", "")
    policy.require(policy.SHA.fullmatch(source)
                   and planner.run_git(root, "rev-parse", "HEAD") == source,
                   "workflow checkout identity mismatch")
    run_id = env.get("GITHUB_RUN_ID", "")
    actor = env.get("GITHUB_ACTOR", "")
    policy.require(run_id.isdecimal() and int(run_id) > 0 and bool(actor), "missing workflow invocation")
    return source, int(run_id), actor


def capture_bundle(root, source, run_id, channel, *, read_token=None, attempt=1,
                   stable_choice="automatic", rc_choice="automatic", review_run="",
                   review_attempt="1", stable_reason="", rc_reason="", capture_only=False, actor="",
                   rc_origin=None, journal=None):
    from release_review_choice import validate_choices,load_original,reviews_from_packet,selected_choices
    choice=validate_choices(stable_choice,rc_choice,review_run,review_attempt,
                            stable_reason,rc_reason,capture_only=capture_only)
    policy.require(type(attempt) is int and attempt>0,"invalid capture attempt")
    policy.require(choice is None or choice[0]!=run_id,"review must reference an earlier capture invocation")
    records = {}
    reviews = {}
    api=planner.Github(read_token)
    original=None
    candidate=source
    options={}
    if journal is not None:
        options["journal"]=journal
    if rc_origin is not None:
        from release_rc_source import verify_pinned_objects
        origin=verify_pinned_objects(root,rc_origin)
        policy.require(channel=="rc" and origin["controller_source"]==source and journal is not None,
                       "RC capture controller/origin mismatch")
        candidate=origin["source"]
        options["rc_origin"]=origin
    if choice is not None:
        policy.require(bool(read_token),"explicit review requires authenticated capture metadata")
        from release_artifact_fetch import Actions
        prior,origin=load_original(Actions(read_token),source,channel,*choice)
        policy.require(prior.get("rc_origin")==rc_origin,"review capture RC origin changed")
        captured=prior.get("captures")
        policy.require(isinstance(captured,dict),"missing original capture")
        def existing(_root,sha):
            policy.require(sha in captured,"review baseline changed; obtain current capture")
            return captured[sha]
        unresolved=planner.plan(root,candidate,api,[],channel,{},public_audit=True,
                                capture_source=existing,capture_record=records,**options)
        decisions=selected_choices(stable_choice,rc_choice,stable_reason,rc_reason)
        preflight=prior.get("capture_only",False)
        reviews=reviews_from_packet(prior["audit"],unresolved,decisions,origin,actor,capture_only=preflight)
        audit=planner.plan(root,candidate,api,[],channel,reviews,public_audit=True,
                           capture_source=existing,capture_record=records,**options)
        original={**origin,"format":2,"decisions":decisions,"actor":actor,"capture_only":preflight}
    else:
        audit = planner.plan(root, candidate, api, [], channel, reviews,
                             public_audit=True, capture_record=records, **options)
    bundle={"format": 1, "run_id": run_id,"attempt":attempt, "source": source, "channel": channel,
            "captures": records, "audit": audit, "reviews": reviews,"review_origin":original,
            "capture_only":capture_only}
    if rc_origin is not None:
        bundle["rc_origin"]=rc_origin
    return bundle


def plan_from_bundle(root, source, run_id, channel, bundle, api, reservations, *,
                     rc_origin=None, journal=None):
    policy.require(bundle.get("format") == 1 and bundle.get("run_id") == run_id
                   and bundle.get("source") == source and bundle.get("channel") == channel,
                   "capture bundle invocation mismatch")
    policy.require(bundle.get("capture_only",False) is False,"capture-only cannot enter protected preparation")
    captures = bundle.get("captures")
    policy.require(isinstance(captures, dict), "missing source capture bundle")
    reviews=bundle.get("reviews",{})
    origin=bundle.get("review_origin")
    policy.require(isinstance(reviews,dict) and bool(reviews)==(origin is not None),
                   "manual review records require retained verified comparison decisions")

    def existing_capture(_root, sha):
        policy.require(sha in captures, "authenticated baseline differs from capture; replan")
        return captures[sha]

    # A captured origin alone cannot grant a different checkout to the
    # protected writer. The caller independently resolves the selected origin.
    policy.require(bundle.get("rc_origin")==rc_origin,"capture RC origin mismatch")
    candidate=source
    options={}
    if journal is not None:
        options["journal"]=journal
    if rc_origin is not None:
        from release_rc_source import verify_pinned_objects
        selected=verify_pinned_objects(root,rc_origin)
        policy.require(channel=="rc" and selected["controller_source"]==source
                       and journal is not None,
                       "RC preparation controller/origin mismatch")
        candidate=selected["source"]
        options["rc_origin"]=selected
    # The public audit verdict is never used as authority. Re-evaluate using
    # actual draft-visible inventory, exact refs, manifests, path delta and reviews.
    result=planner.plan(root, candidate, api, reservations, channel,
                        reviews, capture_source=existing_capture, **options)
    if origin is not None:
        from release_review_choice import validate_origin
        validate_origin(origin,reviews,bundle.get("audit",{}),result,run_id)
        result["review_origin"]=origin
    return result


def original(store, run_id, resume_id, channel):
    from release_status import PendingIntent
    _, data = store.read()
    rows = list(data["intents"].values())
    pending = [row for row in rows if row["state"] not in {"NO_RELEASE","BLOCKED","PUBLISHED","RETIRED"}
               or closeout.pending(row)
               or (row["state"]=="BLOCKED" and row.get("blocked_from")!="PLANNED")]
    if resume_id:
        policy.require(policy.DIGEST.fullmatch(resume_id), "invalid resume identity")
        row = data["intents"].get(resume_id)
        policy.require(row is not None, "unknown original intent")
        other=[x for x in pending if x["intent_id"]!=resume_id]
        if other: raise PendingIntent(other)
        return row
    matches = [row for row in rows if row["run_id"] == run_id]
    policy.require(len(matches) <= 1, "ambiguous original invocation")
    if matches:
        other=[x for x in pending if x["intent_id"]!=matches[0]["intent_id"]]
        if other: raise PendingIntent(other)
        return matches[0]
    # SOURCE_READY remains a live release reservation until P4 records
    # final publication or an explicitly reviewed retirement.
    # One active preparation across channels: do not admit a competing intent.
    if pending: raise PendingIntent(pending)
    return None


def prepare(root, source, run_id, actor, channel, store, api, inventory_api,
            bundle=None, resume_id=None, wait_seconds=PREPARATION_WAIT_SECONDS, *,
            rc_origin=None, journal_aware=False):
    # A new source selection belongs only to a new journal-aware RC
    # admission, never to recovery of a pinned original intent.
    policy.require(rc_origin is None or (channel=="rc" and not resume_id and journal_aware),
                   "new RC source selection cannot replace a resumed intent")
    row = original(store, run_id, resume_id, channel)
    if row is None:
        policy.require(bundle is not None, "missing read-only capture bundle")
        options={}
        if journal_aware:
            _,journal=store.read()
            reservations=sorted(row["plan"]["tag"] for row in journal["intents"].values()
                                if row["state"]!="RETIRED" and "tag" in row["plan"])
            options["journal"]=journal
        else:
            reservations=store.reserved_tags()
        if rc_origin is not None:
            options["rc_origin"]=rc_origin
        plan = plan_from_bundle(root, source, run_id, channel, bundle, inventory_api,
                                reservations,**options)
        if plan.get("status") == "review":
            return {"state": "REVIEW", "plan": plan}
        if rc_origin is not None:
            policy.require(plan.get("rc_origin")==rc_origin,"RC plan changed the selected origin")
            api.verify_rc_preparation(plan)
        if plan.get("tag"):
            _,data=store.read()
            predecessors=sorted(x["intent_id"] for x in data["intents"].values()
                                if x["state"]=="RETIRED" and x["plan"].get("tag")==plan["tag"])
            if predecessors:
                plan={**plan,"retired_predecessors":predecessors}
        row = intent.admit(store, plan, run_id=run_id, actor=actor)
    else:
        policy.require(row["state"] not in ("PUBLISHING","PUBLISHED","RETIRED"), "resume original publication via publication reconciliation")
        policy.require(row["plan"].get("channel", channel) == channel,
                       "resume channel does not match original intent")
        policy.require(rc_origin is None or rc_origin==row["plan"].get("rc_origin"),
                       "original RC source selection changed")
    # Reconcile the original record after cancellation/lost replies. A completed
    # source remains pinned; only verified independent v1 advancement may
    # occur before downstream handoff.
    if resume_id and row["state"]=="BLOCKED" and row.get("reason")=="Required quality-gate failed":
        row=intent.recover_failed_check(store,api,row)
    deadline = time.monotonic() + wait_seconds
    last_wait = None

    def report_wait(observation):
        nonlocal last_wait
        if observation != last_wait:
            print("RELEASE_PREPARATION_WAIT=" + json.dumps(observation, sort_keys=True), flush=True)
            last_wait = observation

    while row["state"] not in TERMINAL:
        previous = row["revision"]
        try:
            row = intent.advance(store, api, row, observe_wait=report_wait)
        except intent.ObservationPending as exc:
            exc.intent_id = row["intent_id"]
            raise
        if row["revision"] == previous:
            if time.monotonic() >= deadline:
                break
            time.sleep(min(PREPARATION_POLL_SECONDS, max(0, deadline-time.monotonic())))
    controller_recovery=False
    if row["state"] == "SOURCE_READY":
        if row["plan"].get("version_mode")=="rc-tag-only-v1":
            api.verify_rc_preparation(row["plan"])
        else:
            from release_controller_recovery import preparation_controller
            controller_recovery=preparation_controller(root,row,source,api)
    result = {"state": row["state"], "intent_id": row["intent_id"],
              "revision": row["revision"], "source": row["source"],
              "prepared_source": row.get("merged_source"), "tag": row["plan"].get("tag"),
              "plan_sha256": row["plan_sha256"],"version_pr":row.get("pr_number"),
              "channel": channel,"controller_recovery":controller_recovery}
    if row["state"] in WAITING_STATES:
        policy.require(last_wait is not None, "preparation stopped without a waiting observation")
        result["wait_observation"] = last_wait
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("capture", "prepare"))
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    p.add_argument("--channel", choices=("stable", "rc"), default="stable")
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--resume", default="")
    args = p.parse_args()
    try:
        source, run_id, actor = workflow_context(os.environ, args.root)
        if args.stage == "capture":
            policy.require(not os.environ.get("GH_TOKEN") and not os.environ.get("GITHUB_TOKEN"),
                           "capture must not receive writer token variables")
            # Only the workflow's contents:read token is supplied here. It is
            # not an App credential, and the catalog subprocess environment
            # excludes it. The capture verdict remains advisory.
            read_token = os.environ.get("CAPTURE_READ_TOKEN")
            if read_token:
                policy.require(os.environ.get("GITHUB_JOB") == "capture"
                               and os.environ.get("GITHUB_WORKFLOW_REF") ==
                               "vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1",
                               "read credential outside protected capture job")
            capture_only=os.environ.get("REVIEW_CAPTURE_ONLY","false")
            policy.require(capture_only in ("true","false"),"invalid capture-only mode")
            from release_rc_source import journal_from_checkout,select_dispatch_origin
            journal=journal_from_checkout(args.root)
            selector=os.environ.get("RC_SOURCE","")
            expected=os.environ.get("RC_EXPECTED_SOURCE","")
            policy.require(args.channel=="rc" or not (selector or expected),"Stable cannot select a topic source")
            rc_origin=select_dispatch_origin(planner.Github(read_token),args.root,source,selector,expected) if args.channel=="rc" else None
            from ci_candidate_build import source_contract
            source_contract(args.root,rc_origin["source"] if rc_origin else source)
            bundle = capture_bundle(args.root, source, run_id, args.channel,
                                    read_token=read_token,attempt=int(os.environ.get("GITHUB_RUN_ATTEMPT","1")),
                                    stable_choice=os.environ.get("STABLE_REVIEW_DECISION","automatic"),
                                    rc_choice=os.environ.get("RC_REVIEW_DECISION","automatic"),
                                    review_run=os.environ.get("REVIEW_RUN_ID",""),
                                    review_attempt=os.environ.get("REVIEW_ATTEMPT","1"),
                                    stable_reason=os.environ.get("STABLE_REVIEW_REASON",""),
                                    rc_reason=os.environ.get("RC_REVIEW_REASON",""),
                                    capture_only=capture_only=="true",actor=actor,
                                    rc_origin=rc_origin,journal=journal)
            raw = policy.json_bytes(bundle)
            policy.require(len(raw) <= MAX_BUNDLE, "capture bundle too large")
            args.bundle.write_bytes(raw)
            audit=bundle["audit"]
            print("CAPTURE_ONLY", audit["advisory_status"])
            if os.environ.get("GITHUB_STEP_SUMMARY"):
                with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a",encoding="utf-8") as out:
                    out.write("## Release version evidence (read-only)\n\n")
                    out.write(f"Source: `{source}`\n\nChannel: {args.channel}\n\n")
                    out.write(f"Classification: {audit['classification']} — {audit['advisory_status']}\n\n")
                    out.write(audit["reason"]+"\n\n")
                    if audit.get("tag"):out.write("Proposed tag: "+audit["tag"]+"\n\n")
                    from release_review_choice import summary
                    out.write(summary(audit))
                    if bundle["capture_only"]:
                        out.write("Capture-only: protected preparation and publication are disabled.\n\n")
                    if bundle["review_origin"]:
                        review_origin=bundle["review_origin"]
                        out.write(f"Reviewed original capture run {review_origin['run_id']}, attempt {review_origin['attempt']}. ")
                        out.write("If further behavioral review is needed, reference that original automatic capture, not this reviewed run.\n\n")
                    elif audit["advisory_status"]=="review" or bundle["capture_only"]:
                        out.write(f"Original capture: review_run_id={run_id}, review_attempt={bundle['attempt']}.\n\n")
                        from release_review_choice import behavioral_review_roles
                        roles=behavioral_review_roles(audit)
                        if roles:
                            out.write("Unresolved comparisons: "+", ".join(roles)+". Select each justified classification independently.\n\n")
                        elif audit["advisory_status"]=="review":
                            out.write("No unresolved behavioral comparison: reconcile VERSION, tag or inventory conflicts instead of overriding classification.\n\n")
                        else:
                            out.write("Deliberate read-only preflight: an applicable resolved comparison can be reviewed using its own decision and reason.\n\n")
                        out.write("Use a new dispatch with the same source/channel, stable_review_decision and/or rc_review_decision and corresponding reasons; leave other choices automatic. Never combine review with recovery routes.\n\n")
                    out.write("This capture is not release approval.\n")
            return 0
        policy.require(os.environ.get("REVIEW_CAPTURE_ONLY","false")=="false",
                       "capture-only cannot enter protected preparation")
        policy.require(os.environ.get("BOXWEAVE_RELEASE_ROUTE") == "unified"
                       and os.environ.get("BOXWEAVE_RELEASE_PREPARATION_ENABLED") == "true",
                       "remote preparation not enabled")
        policy.require(os.environ.get("GITHUB_WORKFLOW_REF") ==
                       "vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1"
                       and os.environ.get("GITHUB_JOB")=="prepare","not the protected preparation job")
        token = os.environ.get("GH_TOKEN")
        transport = Transport(token,installation=True)
        transport.require_write_access()
        store = RemoteStore(transport)
        from release_rc_source import V1_LINEAGE_ANCHOR,ensure_retained,select_dispatch_origin
        inventory_api=planner.Github(token,installation_proof=transport)
        selector=os.environ.get("RC_SOURCE","")
        expected=os.environ.get("RC_EXPECTED_SOURCE","")
        policy.require(args.channel=="rc" or not (selector or expected),"Stable cannot select a topic source")
        policy.require(not args.resume or not (selector or expected),"resume cannot replace original source")
        from release_status import PendingIntent
        from ci_candidate_build import source_contract
        api=GithubIntentAPI(transport,rc_root=args.root,rc_lineage_anchor=V1_LINEAGE_ANCHOR)
        bundle=bounded_json(args.bundle) if args.bundle.is_file() else None
        pending=None
        try:
            prior=original(store,run_id,args.resume,args.channel)
        except PendingIntent as exc:
            if args.resume or os.environ.get("GITHUB_RUN_ATTEMPT")!="1" or len(exc.intents)!=1:
                raise
            pending=exc
            prior=None
        rc_origin=None
        if prior is not None and prior["plan"].get("rc_origin") is not None:
            ensure_retained(args.root,prior["plan"]["rc_origin"])
        elif prior is None:
            if args.channel=="rc":
                rc_origin=select_dispatch_origin(inventory_api,args.root,source,selector,expected)
            # Independent protected preflight; no candidate script or binary
            # runs with the App token. The capture must describe this request.
            source_contract(args.root,rc_origin["source"] if rc_origin else source)
            policy.require(bundle is not None and bundle.get("format")==1
                           and bundle.get("run_id")==run_id and bundle.get("source")==source
                           and bundle.get("channel")==args.channel and bundle.get("rc_origin")==rc_origin
                           and bundle.get("capture_only",False) is False,
                           "capture bundle invocation mismatch")
        if pending is not None:
            if bundle.get("audit",{}).get("advisory_status")!="proposed":
                raise pending
            from release_retire import automatic_review, retire
            import release_publication_http as pub
            import release_artifact_fetch as fetch
            key=pending.intents[0]["intent_id"]
            row=store.get(key)
            policy.require(row is not None and api.protected_head()==source,
                           "pending intent or protected source changed")
            actions=fetch.Actions(os.environ["ACTIONS_READ_TOKEN"])
            approval=automatic_review(row,actions,actor,run_id)
            if approval is None:
                raise pending
            retired=retire(store,api,pub.Publisher(pub.HTTP(token),None,None),actions,
                           planner.remote_refs,key,approval,run_id,automatic=True)
            print("RELEASE_AUTOMATIC_RETIREMENT="+json.dumps({
                "intent_id":key,"revision":retired["revision"],"state":retired["state"],
                "tag":retired["plan"]["tag"],"reason":approval["reason"]},sort_keys=True),flush=True)
        result = prepare(args.root, source, run_id, actor, args.channel,
                         store, api, inventory_api,bundle,args.resume,
                         rc_origin=rc_origin,journal_aware=True)
        if result["state"] == "SOURCE_READY":
            if result.get("controller_recovery"):
                policy.require(os.environ.get("GITHUB_WORKFLOW_SHA")==source,
                               "recovery requires exact protected workflow dispatch")
            attempt = os.environ.get("GITHUB_RUN_ATTEMPT","")
            policy.require(attempt.isdecimal() and int(attempt)>0,"missing run attempt")
            claim,new = build_claim.bind(store,result,run_id,int(attempt),source)
            build_claim.write_outputs(result,claim,new)
            result.update(build_claim=claim,build_new=new)
        else:
            build_claim.write_outputs(result)
        from release_status import prepared
        status = prepared(result)
        print("RELEASE_PREPARATION_STATUS=" + json.dumps(status, sort_keys=True), flush=True)
        print(json.dumps(result, sort_keys=True), flush=True)
        if result["state"] in WAITING_STATES:
            print("::notice title=Preparation pending::No candidate build or publication. Resume the original intent after its PR/checks settle.")
        return preparation_exit_code(result["state"])
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RuntimeError,
            subprocess.SubprocessError) as exc:
        from release_status import emit_failure
        key = getattr(exc,"intent_id",None) if isinstance(exc,intent.ObservationPending) else None
        if not key:
            key = args.resume
        emit_failure(exc,args.stage,identity={"intent_id":key} if policy.DIGEST.fullmatch(key) else None)
        return 2


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    raise SystemExit(main())
