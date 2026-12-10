"""Durable exact-release publication controller (adapter boundary).

No production transport or workflow enablement here. Caller must be a trusted,
exclusive authorized writer and independently verify all additional applicable
product gates. A candidate core report alone never authorizes publication.
"""
from __future__ import annotations

import copy
import time

import release_acceptance as acceptance
import release_candidate as candidate
import release_intent as intents
import release_notes
import release_version_plan as policy
from release_repository import PRODUCTION, require_plan

STAGES=("TAG_PENDING","DRAFT_PENDING","UPLOAD_PENDING","VISIBILITY_PENDING","PUBLISHED")


class ObservationPending(ValueError):
    """A known post-effect observation is not yet established; no write retry."""


class LatestDisagreement(ValueError):
    def __init__(self, authenticated, public):
        super().__init__("Latest readback disagreement")
        self.ids = (authenticated, public)


def observe(read):
    """Retry only explicit pending readback, never conflicts or mutations."""
    for delay in (1, 2, 4, 8, None):
        try:
            return read()
        except ObservationPending:
            if delay is None:
                raise
            print("RELEASE_READBACK_WAIT","seconds="+str(delay),flush=True)
            time.sleep(delay)


def observed(value, message):
    if value is None:
        raise ObservationPending(message)
    return value


def checked_report(row, report):
    require_plan(row["plan"],PRODUCTION)
    from release_rc_distribution import enabled,checked_report as rc_report
    if enabled(row):
        return rc_report(row,report)
    claim=row.get("candidate_build")
    policy.require(claim is not None and report.get("claim")==claim,"wrong accepted candidate")
    rebuilt=acceptance.report(claim,report["candidate"],report["native"],report["quality"])
    policy.require(rebuilt==report,"candidate acceptance report differs from verified core")
    policy.require(row["merged_source"]==claim["source"] and row["plan"]["tag"]==claim["tag"],
                   "wrong prepared source")
    from release_seal_journal import verify
    verify(report["candidate"],row.get("candidate_seal_sha256"))
    return report["candidate"]


def capsule(row, report, pull_requests, approval, latest):
    seal=checked_report(row,report)
    # Approval is supplied only by a separately trusted authorization adapter,
    # not by a dispatch input or the candidate report. It binds all extra gates.
    from release_rc_distribution import approval_ok
    policy.require(approval.get("intent_id")==row["intent_id"]
                   and approval.get("acceptance_sha256")==policy.fingerprint(report)
                   and approval.get("plan_sha256")==row["plan_sha256"]
                   and approval_ok(row,approval)
                   and isinstance(approval.get("evidence"),list) and bool(approval["evidence"])
                   and all(isinstance(s,str) and s.strip() for s in approval["evidence"])
                   and isinstance(approval.get("approved_by"),str) and approval["approved_by"],
                   "separate publication approval required")
    tag=seal["assets"]["tag"]
    _,rc=policy.parse_tag(tag)
    policy.require(type(latest) is int and latest>0 and latest==row["plan"]["stable_baseline"]["id"],
                   "stable Latest differs from planned baseline; reconcile")
    notes=release_notes.render(row,seal,pull_requests)
    return {"format":1,"intent_id":row["intent_id"],"source":seal["assets"]["source"],
            "tag":tag,"prerelease":bool(rc),"previous_latest_id":latest,
            "plan_sha256":row["plan_sha256"],"acceptance_sha256":policy.fingerprint(report),
            "seal_sha256":policy.fingerprint(seal),"files":copy.deepcopy(seal["assets"]["files"]),
            "original_artifact_id":seal["original"]["artifact_id"],
            "manifest_sha256":seal["assets"]["manifest_sha256"],
            "checksums_sha256":seal["assets"]["checksums_sha256"],
            "notes":notes,"notes_sha256":candidate.sha(notes.encode()),
            "approval_sha256":policy.fingerprint(approval),"approval":copy.deepcopy(approval)}


def validate_capsule(row):
    require_plan(row["plan"],PRODUCTION)
    value=row["publication"]
    policy.require(value.get("format")==1 and value["intent_id"]==row["intent_id"]
                   and value["source"]==row["merged_source"] and value["tag"]==row["plan"]["tag"]
                   and value["plan_sha256"]==row["plan_sha256"]
                   and candidate.sha(value["notes"].encode())==value["notes_sha256"]
                   and policy.fingerprint(value)==row["publication_sha256"]
                   and policy.fingerprint(value["approval"])==value["approval_sha256"],"publication intent changed")
    _,rc=policy.parse_tag(value["tag"])
    limits=candidate.candidate_inventory(value["tag"],value["files"])
    policy.require(value["prerelease"] is bool(rc)
                   and candidate.positive(value["original_artifact_id"])
                   and value["files"]["release.json"]["sha256"]==value["manifest_sha256"]
                   and value["files"]["SHA256SUMS"]["sha256"]==value["checksums_sha256"],
                   "publication asset identity mismatch")
    for name,limit in limits.items():
        entry=value["files"][name]
        policy.require(candidate.positive(entry["size"]) and entry["size"]<=limit
                       and policy.DIGEST.fullmatch(entry["sha256"]),"invalid publication asset identity")
    from release_rc_distribution import enabled,approval_ok
    if enabled(row):
        policy.require(value["prerelease"] and approval_ok(row,value["approval"]),
                       "RC publication capsule lacks distribution-only approval")
    else:
        policy.require(not value["approval"].get("distribution_only_verified"),"RC approval cannot qualify Stable")
    policy.require(row["publication_stage"] in STAGES,"invalid publication stage")
    return value


def begin(store, api, row, report, pull_requests, approval, directory, root, *, guard=None):
    """Reserve publication identity before the first tag mutation."""
    intents.validate_intent(row)
    policy.require(store.get(row["intent_id"])==row,"stale publication record")
    policy.require(row["state"]=="SOURCE_READY" and "publication" not in row,"publication already reserved")
    api.require_authorized(approval)
    seal=checked_report(row,report)
    # The trusted adapter must reacquire the original archive and provenance;
    # self-consistent JSON alone is not evidence of actual CI acceptance.
    api.verify_accepted_candidate(report,directory,root)
    a=seal["assets"]
    policy.require(policy.git(root,"rev-parse","HEAD").decode().strip()==a["source"],
                   "publication source checkout mismatch")
    options={"source_version":row["plan"]["source_version"]} if row["plan"].get("version_mode")=="rc-tag-only-v1" else {}
    policy.require(candidate.asset_identity(directory,a["tag"],a["source"],root,**options)==a,
                   "local accepted assets differ")
    if guard is None:
        api.require_candidate_source(a["source"])
    else:
        guard.check(a["source"])
    policy.require(api.find_release(a["tag"]) is None and api.read_tag(a["tag"]) is None,
                   "foreign pre-existing tag or release; do not adopt")
    value=capsule(row,report,pull_requests,approval,api.authenticated_latest_id())
    facts=guard.facts(row,approval) if guard is not None else {}
    return intents.transition(store,row,"PUBLISHING",publication=value,
                              publication_sha256=policy.fingerprint(value),
                              publication_stage="TAG_PENDING",**facts)


def inventory(release, value, *, draft, tag_source, known_id=None):
    # GitHub ignores target_commitish when the tag already exists. Source
    # authority is the independently resolved, direct tag, never that field.
    policy.require(tag_source==value["source"],"tag/source mismatch")
    policy.require(isinstance(release,dict) and candidate.positive(release.get("id")),
                   "missing release identity")
    for name,expected in (("tag_name",value["tag"]),("name","BoxWeave "+value["tag"]),
                          ("body",value["notes"])):
        policy.require(release.get(name)==expected,"foreign or changed release: "+name)
    policy.require(known_id is None or release["id"]==known_id,"foreign or changed release: id")
    policy.require(release.get("draft") is draft,"foreign or changed release: draft")
    policy.require(release.get("prerelease") is value["prerelease"],"foreign or changed release: prerelease")
    if release.get("target_commitish")!=value["source"]:
        print("RELEASE_TARGET_COMMITISH_INFORMATIONAL: exact direct tag independently verified")
    result={}
    ids=set()
    for asset in release["assets"]:
        name=asset["name"]
        aid=asset["id"]
        policy.require(name in value["files"] and name not in result
                       and candidate.positive(aid) and aid not in ids,"foreign or duplicate asset")
        ids.add(aid)
        result[name]=asset
    return result


def verify_assets(api, inv, value, *, public=False, allow_starter=False):
    starters=set()
    for name,asset in inv.items():
        expected=value["files"][name]
        if allow_starter and asset.get("state")=="starter" and asset.get("size")==0:
            starters.add(name)
            continue
        policy.require(asset.get("state")=="uploaded" and asset.get("size")==expected["size"]
                       and asset.get("digest") in (None,"sha256:"+expected["sha256"]),
                       "remote asset metadata mismatch: "+name)
        if not public and callable(getattr(type(api),"verify_authenticated_asset",None)):
            api.verify_authenticated_asset(asset,expected)
        else:
            raw=(api.public_bytes(value["tag"],name) if public else api.asset_bytes(asset["id"]))
            policy.require(len(raw)==expected["size"] and candidate.sha(raw)==expected["sha256"],
                           "remote asset bytes mismatch: "+name)
    return starters


def verify_latest(api, row, value, *, public=True):
    if row["state"]=="PUBLISHED":
        return
    expected=value["previous_latest_id"] if value["prerelease"] else row["release_id"]
    old=value["previous_latest_id"]
    def check():
        try:
            actual=api.latest_id() if public else api.authenticated_latest_id()
        except LatestDisagreement as exc:
            if old!=expected and set(exc.ids)=={old,expected}:
                raise ObservationPending("Latest policy readback pending") from None
            raise
        if actual==old and old!=expected:
            raise ObservationPending("Latest policy readback pending")
        policy.require(actual==expected,"Latest policy readback mismatch")
    observe(check)


def readback(api, row, value, release):
    """Independent public readback; no current-head or local artifact dependency."""
    rid=row.get("release_id")
    policy.require(candidate.positive(rid) and release["id"]==rid,"unbound public release")
    ref=api.read_tag(value["tag"])
    auth=inventory(release,value,draft=False,known_id=rid,tag_source=ref)
    policy.require(set(auth)==set(value["files"]),"incomplete published inventory")
    # Check authenticated Latest before transferring bytes. Independently
    # establish the public tag and Latest once, at the end of verification.
    verify_latest(api,row,value,public=False)
    def public_inventory():
        public=observed(api.public_release(value["tag"]),"public release readback pending")
        # The exact bound draft can briefly remain in a cached observation.
        if public.get("draft") is True:
            inventory(public,value,draft=True,known_id=rid,tag_source=ref)
            raise ObservationPending("public release readback pending")
        pub=inventory(public,value,draft=False,known_id=rid,tag_source=ref)
        policy.require(set(pub)==set(auth) and all(pub[k]["id"]==auth[k]["id"] for k in auth),
                       "independent public inventory differs")
        return pub
    pub=observe(public_inventory)
    for name,asset in auth.items():
        expected=value["files"][name]
        policy.require(asset.get("state")=="uploaded" and asset.get("size")==expected["size"]
                       and asset.get("digest") in (None,"sha256:"+expected["sha256"]),
                       "remote asset metadata mismatch: "+name)
        # Identical public asset IDs and independent public bytes prove
        # the same content. An absent server digest still needs auth bytes.
        if asset.get("digest") is None:
            verify_assets(api,{name:asset},value)
    verify_assets(api,pub,value,public=True)
    # Byte verification cannot substitute for final independent identity.
    source=observe(lambda: observed(api.public_tag(value["tag"]),"public tag readback pending"))
    policy.require(source==value["source"],"public tag/source mismatch")
    verify_latest(api,row,value)
    return {"publication":"PUBLISHED_EXACT_READBACK","release_id":rid,
            "source":value["source"],"tag":value["tag"],"seal_sha256":value["seal_sha256"],
            "original_artifact_id":value["original_artifact_id"],
            "release_json_sha256":value["manifest_sha256"],"sha256sums_sha256":value["checksums_sha256"],
            "assets":{k:{"id":v["id"],**value["files"][k]} for k,v in sorted(pub.items())}}


def recorded_receipt(row):
    """Validate the immutable result of the original independent public proof."""
    intents.validate_intent(row)
    value=validate_capsule(row)
    receipt=row["publication_receipt"]
    policy.require(row["state"]=="PUBLISHED" and row["publication_stage"]=="PUBLISHED"
                   and receipt["publication"]=="PUBLISHED_EXACT_READBACK"
                   and candidate.positive(row["release_id"]) and receipt["release_id"]==row["release_id"]
                   and all(receipt[k]==value[k] for k in
                           ("tag","source","seal_sha256","original_artifact_id"))
                   and receipt["release_json_sha256"]==value["manifest_sha256"]
                   and receipt["sha256sums_sha256"]==value["checksums_sha256"]
                   and set(receipt["assets"])==set(value["files"]),
                   "published receipt mismatch")
    ids=set()
    for name,item in receipt["assets"].items():
        policy.require(candidate.positive(item["id"]) and item["id"] not in ids
                       and {k:item[k] for k in ("size","sha256")}==value["files"][name],
                       "published receipt asset mismatch")
        ids.add(item["id"])
    return receipt


def verify_recorded_publication(api,row):
    """Recheck current identity, not repeat already completed public proof.

    Only after journal PUBLISHED: direct authenticated release and tag reads
    bind the original public receipt. A missing server digest requires fresh
    authenticated bytes. Changed IDs, metadata or digests are conflicts.
    No assertion of newly observed anonymous visibility is made here.
    """
    receipt=recorded_receipt(row)
    value=validate_capsule(row)
    release=api.release_by_id(receipt["release_id"])
    inv=inventory(release,value,draft=False,known_id=receipt["release_id"],
                  tag_source=api.recorded_tag(value["tag"]))
    policy.require(set(inv)==set(receipt["assets"]),"incomplete published inventory")
    for name,asset in inv.items():
        expected=receipt["assets"][name]
        policy.require(asset["id"]==expected["id"]
                       and asset.get("state")=="uploaded" and asset.get("size")==expected["size"]
                       and asset.get("digest") in (None,"sha256:"+expected["sha256"]),
                       "recorded publication asset changed")
        if asset.get("digest") is None:
            verify_assets(api,{name:asset},value)
    return receipt


def original_release(api,row,value):
    """Before binding an ID, establish inventory absence; afterwards read
    the exact bound ID. A failed known-ID read is never treated as absence.
    """
    rid=row.get("release_id")
    if rid is None:
        return api.find_release(value["tag"])
    policy.require(candidate.positive(rid),"invalid recorded release ID")
    release=api.release_by_id(rid)
    policy.require(isinstance(release,dict) and release.get("id")==rid
                   and release.get("tag_name")==value["tag"],"foreign or changed release: id")
    return release


def reconcile(store, api, row):
    """Read-only remote reconciliation (journal receipt only); never publish."""
    value=validate_capsule(row)
    policy.require(store.get(row["intent_id"])==row,"stale publication record")
    policy.require(row["publication_stage"] in ("VISIBILITY_PENDING","PUBLISHED"),
                   "public release appeared before visibility intent")
    def visible():
        release=observed(original_release(api,row,value),"release visibility readback pending")
        if release.get("draft") is True:
            inventory(release,value,draft=True,known_id=row["release_id"],tag_source=api.read_tag(value["tag"]))
            raise ObservationPending("release visibility readback pending")
        policy.require(release.get("draft") is False,"public result not established")
        return release
    if row["state"]=="PUBLISHED":
        verify_recorded_publication(api,row)
        return row
    release=observe(visible)
    receipt=readback(api,row,value,release)
    facts={}
    if row["plan"].get("version_mode")=="rc-tag-only-v1":
        facts["closeout"]={"format":1,"stage":"COMPLETE","scope":"RC_NO_STABLE_MUTATION"}
    return intents.transition(store,row,"PUBLISHED",publication_stage="PUBLISHED",publication_receipt=receipt,**facts)


def advance(store, api, row, directory, root, approval, *, guard=None):
    """One stage/effect per call; observe original identity before retry.

    The adapter must serialize writers and establish authoritative absence.
    Writes are never retried by the transport. Re-read after uncertain results.
    """
    value=validate_capsule(row)
    policy.require(store.get(row["intent_id"])==row,"stale publication record")
    stage=row["publication_stage"]
    tag,source=value["tag"],value["source"]
    release=original_release(api,row,value)
    if release is not None and release.get("draft") is False:
        return reconcile(store,api,row)
    policy.require(row["state"]=="PUBLISHING" and stage!="PUBLISHED","published result no longer available")
    api.require_authorized(approval)
    policy.require(policy.fingerprint(approval)==value["approval_sha256"],"publication approval changed")
    if guard is None:
        api.require_candidate_source(source)
    else:
        guard.bind(store,row)
        guard.check(source)
        guard.require_record(row)
    policy.require(policy.git(root,"rev-parse","HEAD").decode().strip()==source,
                   "publication source checkout mismatch")
    options={"source_version":row["plan"]["source_version"]} if row["plan"].get("version_mode")=="rc-tag-only-v1" else {}
    actual=candidate.asset_identity(directory,tag,source,root,**options)
    policy.require(actual["files"]==value["files"],"accepted asset bytes changed")
    policy.require(api.authenticated_latest_id()==value["previous_latest_id"],"stable Latest changed before visibility")
    ref=api.read_tag(tag)
    if stage=="TAG_PENDING":
        policy.require(release is None,"unexpected release before draft intent")
        if ref is None:
            if guard is not None: guard.before_effect(source)
            api.create_tag(tag,source)
            ref=observe(lambda: observed(api.read_tag(tag),"tag creation readback pending"))
        policy.require(ref==source,"tag/source mismatch")
        return intents.transition(store,row,"PUBLISHING",publication_stage="DRAFT_PENDING")
    policy.require(ref==source,"tag/source mismatch")
    if stage=="DRAFT_PENDING":
        if release is None:
            if guard is not None: guard.before_effect(source)
            api.create_draft(tag,source,value["notes"],value["prerelease"])
            release=observe(lambda: observed(api.find_release(tag),"draft creation readback pending"))
        inv=inventory(release,value,draft=True,tag_source=api.read_tag(tag))
        policy.require(not inv,"unexpected assets before upload intent")
        return intents.transition(store,row,"PUBLISHING",publication_stage="UPLOAD_PENDING",
                                  release_id=release["id"])
    inv=inventory(release,value,draft=True,known_id=row["release_id"],tag_source=ref)
    starters=verify_assets(api,inv,value,allow_starter=stage=="UPLOAD_PENDING")
    if stage=="UPLOAD_PENDING":
        if starters:
            name=sorted(starters)[0]
            if guard is not None: guard.before_effect(source)
            starters_before=inv[name]
            api.delete_starter(row["release_id"],inv[name]["id"])
            def deleted():
                inv=inventory(original_release(api,row,value),value,draft=True,known_id=row["release_id"],tag_source=api.read_tag(tag))
                if name in inv:
                    policy.require(inv[name]==starters_before,"starter deletion identity changed")
                    raise ObservationPending("starter deletion readback pending")
            observe(deleted)
            return row
        missing=sorted(set(value["files"])-set(inv))
        if missing:
            name=missing[0]
            if guard is not None: guard.before_effect(source)
            api.upload(row["release_id"],directory/name)
            def uploaded():
                inv=inventory(original_release(api,row,value),value,draft=True,known_id=row["release_id"],tag_source=api.read_tag(tag))
                if name not in inv:
                    raise ObservationPending("asset upload readback pending")
                return inv[name]
            verify_assets(api,{name:observe(uploaded)},value)
            return row
        return intents.transition(store,row,"PUBLISHING",publication_stage="VISIBILITY_PENDING")
    policy.require(stage=="VISIBILITY_PENDING" and set(inv)==set(value["files"]),"incomplete final draft")
    # Revalidate the head immediately before the visibility transition.
    if guard is not None:
        guard.before_effect(source)
    if guard is None:
        api.require_candidate_source(source)
    policy.require(api.read_tag(tag)==source and api.authenticated_latest_id()==value["previous_latest_id"],
                   "protected source or tag changed before visibility")
    api.publish_draft(row["release_id"],make_latest=not value["prerelease"])
    return reconcile(store,api,row)
