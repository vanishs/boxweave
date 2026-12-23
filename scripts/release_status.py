"""Bounded, redacted operator-facing release status; never authorization."""
from pathlib import Path
import os
import json
import re

import release_version_plan as policy

REPO_URL="https://github.com/vanishs/boxweave"
WORKFLOW_URL=REPO_URL+"/actions/workflows/v1-release-orchestration.yml"
# Exact internal messages only. Never expose arbitrary exception text, HTTP
# bodies, user comments, paths, credentials, or signed download URLs.
REASONS={
    **{message:("EFFECT_UNCERTAIN","The original effect was dispatched but bounded readback did not establish completion.")
       for message in ("tag creation readback pending","draft creation readback pending",
                       "starter deletion readback pending","asset upload readback pending",
                       "release visibility readback pending","public release readback pending",
                       "public tag readback pending","Latest policy readback pending")},
    **{message:("EFFECT_UNCERTAIN",reason) for message,reason in (
        ("version branch readback pending","The original version branch is not yet observable after creation."),
        ("version PR readback pending","The original version PR is not yet observable after creation."),
        ("version merge PR readback pending","The original version PR merge is not yet observable."),
        ("version merge head readback pending","Protected v1 has not yet exposed the original version merge."),
        ("metadata branch readback pending","The original metadata branch is not yet observable after creation."),
        ("metadata PR readback pending","The original metadata PR is not yet observable after creation."),
        ("metadata merge PR readback pending","The original metadata PR merge is not yet observable."),
        ("metadata merge head readback pending","Protected v1 has not yet exposed the original metadata merge."),
        ("metadata public files readback pending","Public metadata still shows known prior contents."),
        ("journal ref readback pending","The journal ref still shows its known previous commit after a write."))},
    **{message:("CONFLICT",reason) for message,reason in (
        ("branch contains unexpected changes","The observed version branch does not match the exact VERSION-only plan."),
        ("foreign or changed version PR","The observed version PR does not match the original identity."),
        ("version PR not open or base changed","The original version PR state or protected base changed."),
        ("merge PR identity changed","The observed merge PR differs from the original PR."),
        ("v1 advanced after merge; replan required","Protected v1 does not match the original version merge."),
        ("foreign metadata branch","The observed metadata branch does not match the exact metadata plan."),
        ("foreign metadata PR identity","The observed metadata PR does not match the original identity."),
        ("metadata PR changed","The original metadata PR identity or source changed."),
        ("metadata merge/public readback mismatch","The authenticated merge or public metadata differs from the exact plan."))},
    "pinned RC source is missing or outside verified v1 lineage":("VALIDATION_FAILED","The pinned RC commit or its complete v1 ancestry could not be verified. Inspect the controller checkout and exact source history."),
    "capture RC origin mismatch":("VALIDATION_FAILED","The independently resolved RC source differs from the original capture. Capture the intended unchanged PR or branch again."),
    "requested RC source changed":("VALIDATION_FAILED","The selected RC source no longer matches the optional expected commit. Review the current PR head before a new request."),
    "RC PR and branch head differ":("VALIDATION_FAILED","The PR and its source branch report different commits. Recheck source identity."),
    "public verification quota unavailable":("RATE_LIMITED","The anonymous public verification quota is unavailable within the short pre-mint wait budget. This preflight attempted no publication effects. Inspect the reported reset/wait, then resume the original intent after recovery."),
    "public Git tag observation unavailable":("READ_UNAVAILABLE","The independent credential-free public Git ref observation failed. Preserve the original publication and resume its readback."),
    "invalid public Git tag observation":("VALIDATION_FAILED","The public Git ref observation was malformed; no source identity was established."),
    "ambiguous or missing public Git tag observation":("VALIDATION_FAILED","The exact public Git ref was not established."),
    "non-direct public release tag":("VALIDATION_FAILED","The public Git tag is annotated rather than a direct commit reference."),
    "missing release identity":("VALIDATION_FAILED","Expected release identity was not established."),
    "Latest readback disagreement":("VALIDATION_FAILED","Authenticated and public Latest observations disagree."),
    "Latest policy readback mismatch":("CONFLICT","Observed Latest differs from the exact planned release policy."),
    "independent public inventory differs":("CONFLICT","Authenticated and public asset identities differ."),
    "public tag/source mismatch":("CONFLICT","The public tag does not point to the original candidate."),
    "tag/source mismatch":("CONFLICT","The tag does not point to the original candidate."),
    "published receipt mismatch":("CONFLICT","The persisted public receipt differs from the original publication capsule."),
    "published receipt asset mismatch":("CONFLICT","The persisted asset identities differ from the sealed candidate."),
    "recorded publication asset changed":("CONFLICT","Current authenticated asset identity differs from the original public receipt."),
    "recorded tag identity changed":("CONFLICT","The authenticated tag differs from the recorded direct commit."),
    "incomplete published inventory":("VALIDATION_FAILED","The published asset inventory is incomplete."),
    "remote asset metadata mismatch":("CONFLICT","Remote asset metadata differs from the sealed candidate."),
    "remote asset bytes mismatch":("CONFLICT","Remote asset bytes differ from the sealed candidate."),
    "foreign or changed release":("CONFLICT","The observed release identity or content differs from the original capsule."),
    "approval does not bind original intent":("AUTHORIZATION_REJECTED","The configured approval belongs to a different intent."),
    "approval acceptance identity changed":("AUTHORIZATION_REJECTED","The approved acceptance digest differs from the verified report."),
    "publication authorization missing or changed":("AUTHORIZATION_REJECTED","The original publication authorization is missing or changed."),
    "original approval changed":("AUTHORIZATION_REJECTED","The original approval changed; preserve its immutable capsule."),
    "missing or ambiguous native publication approval":("AUTHORIZATION_REJECTED","No unique native approval for this invocation was established."),
    "explicit additional gate attestation required":("AUTHORIZATION_REJECTED","The reviewer must explicitly attest additional applicable gates and limitations."),
    "publication reviewer not authorized":("AUTHORIZATION_REJECTED","The reviewer is not in the verified required reviewer rule."),
    "publication environment protection changed":("AUTHORIZATION_REJECTED","Environment protection changed after the review packet."),
    "native approval requires fresh protected dispatch attempt 1":("AUTHORIZATION_REJECTED","Native approval requires a fresh dispatch, not a rerun."),
    "native publication approval changed":("AUTHORIZATION_REJECTED","Native approval no longer matches the observed review."),
    "publication review denied or not approved":("AUTHORIZATION_REJECTED","The publication review was not approved."),
    "native publication review packet changed":("VALIDATION_FAILED","The immutable review packet no longer matches the original transaction."),
    "original artifact expired":("ORIGINAL_EVIDENCE_UNAVAILABLE","Original artifact metadata indicates expiration."),
    "original artifact download failed":("READ_UNAVAILABLE","The original archive could not be downloaded; absence is not established."),
    "incomplete Actions inventory":("READ_UNAVAILABLE","The Actions inventory is incomplete; no proof may be inferred."),
    "required exact-source quality-gate not passed":("VALIDATION_FAILED","The latest required exact-source quality check is not successful."),
    "required exact-source quality-gate still pending":("VALIDATION_FAILED","The required exact-source quality check did not finish within the wait budget."),
    "protected v1 advanced; no new publication effects":("VALIDATION_FAILED","Protected v1 changed; review compatible controller recovery."),
    "prepared source changed":("VALIDATION_FAILED","The prepared source no longer matches the protected controller."),
    "protected controller or candidate source changed":("VALIDATION_FAILED","Controller or candidate identity changed."),
    "foreign pre-existing tag or release; do not adopt":("CONFLICT","An existing tag or release conflicts with this original intent."),
    "stale publication record":("CONFLICT","The journal revision changed; reconcile the original record."),
    "publication observation budget exhausted; reconcile original":("EFFECT_UNCERTAIN","The bounded publication observation budget ended; reconcile original effects."),
    "journal write readback mismatch":("EFFECT_UNCERTAIN","Journal write readback did not establish the result."),
    "another intent is pending; resume its original identity":("ORIGINAL_INTENT_PENDING","Another durable intent must be reconciled first."),
    "review packet changed; obtain current capture":("VALIDATION_FAILED","The version review comparison changed; capture current evidence."),
    "publication environment protection unavailable":("AUTHORIZATION_REJECTED","Environment reviewer protection could not be established."),
    "publication environment identity missing":("AUTHORIZATION_REJECTED","The configured publication Environment identity is missing."),
    "publication environment must restrict deployment to protected branches":("AUTHORIZATION_REJECTED","The publication Environment must restrict deployment to protected branches."),
    "native publication requires required reviewers":("AUTHORIZATION_REJECTED","The Stable publication Environment must have a required-reviewer rule."),
    "invalid publication reviewer configuration":("AUTHORIZATION_REJECTED","The publication reviewer configuration is invalid."),
    "native publication requires explicit user reviewers":("AUTHORIZATION_REJECTED","The required-reviewer rule must identify explicit supported user reviewers."),
    "duplicate publication reviewers":("AUTHORIZATION_REJECTED","The required-reviewer rule contains duplicate reviewers."),
}
ACTIONS={
    "AUTHORIZATION_REJECTED":"Review authorization for this exact original intent. Do not replace its approval or infer PASS from environment admission.",
    "ORIGINAL_EVIDENCE_UNAVAILABLE":"Inspect original artifact metadata. If confirmed unavailable before publication, consider reviewed retirement; never rebuild under the original claim.",
    "READ_UNAVAILABLE":"Read failed or inventory was incomplete. Inspect the original run and retry the read only after the service recovers; do not infer absence.",
    "RATE_LIMITED":"A bounded API read was rate limited. Observe the limit/reset in the job log; resume the original transaction after recovery, not a competing release.",
    "EFFECT_UNCERTAIN":"Read back the original journal and external effects before any further mutation. Never blindly retry a write.",
    "CONFLICT":"Inspect original tag, release, assets and journal. Do not adopt, overwrite or delete conflicting resources.",
    "VALIDATION_FAILED":"Inspect the exact evidence and current protected source; fix the validation failure without bypassing required gates.",
    "ORIGINAL_INTENT_PENDING":"Inspect the listed original intent. Resume its correct route or use retire_intent and retire_reason for an eligible unpublished candidate; never replace a published or uncertain effect.",
    "FAILED_UNCLASSIFIED":"Inspect the original job and journal; outcome is not established. Do not blindly rerun or create a competing release.",
}

class PendingIntent(ValueError):
    def __init__(self,rows):
        super().__init__("another intent is pending; resume its original identity")
        self.intents=[{"intent_id":r["intent_id"],"state":r["state"],"tag":r["plan"].get("tag")}
                      for r in rows[:20]]

def env_identity(env):
    from release_plan import load_json
    ids={}
    for k in ("BW_PUBLICATION_RESUME","BW_INTENT_ID","INTENT"):
        val=env.get(k,"")
        if isinstance(val,str) and policy.DIGEST.fullmatch(val):
            ids["intent_id"]=val;break
    raw=env.get("BW_BUILD_CLAIM","")
    if raw and len(raw)<=16000:
        try:
            from release_build_claim import validate
            claim=validate(load_json(raw))
            if "intent_id" not in ids or ids["intent_id"]==claim["intent_id"]:
                ids.update(intent_id=claim["intent_id"],tag=claim["tag"],source=claim["source"],
                           build_run_id=claim["run_id"],build_attempt=claim["attempt"])
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
    for field,key in (("GITHUB_RUN_ID","run_id"),("GITHUB_RUN_ATTEMPT","attempt")):
        v=env.get(field,"")
        if isinstance(v,str) and re.fullmatch(r"[1-9][0-9]{0,19}",v):
            ids[key]=int(v)
    return ids

def failure(exc,stage,env=None,*,identity=None):
    from release_plan import PlannerReadFailure
    from release_intent_http import RequestFailed
    from release_publication_http import HttpFailure
    env=os.environ if env is None else env
    message=str(exc)
    # Match fixed categories only; never echo a dynamic suffix or exception text.
    known=message
    for prefix in ("foreign or changed release","remote asset metadata mismatch","remote asset bytes mismatch"):
        if message.startswith(prefix+": "):
            known=prefix
            break
    category,reason=REASONS.get(known,("FAILED_UNCLASSIFIED","A release step failed; exact outcome is not established."))
    # Only known exception classes/methods. A generic 403 is not evidence
    # of rate limiting; a write failure is always reconciled, never replayed.
    method=getattr(exc,"method",None)
    status=getattr(exc,"status",None)
    if isinstance(exc,(PlannerReadFailure,RequestFailed,HttpFailure)):
        is_read=isinstance(exc,PlannerReadFailure) or method=="GET"
        if not is_read:
            category,reason="EFFECT_UNCERTAIN","A remote mutation did not return verified success."
        elif status==429 or getattr(exc,"rate_limited",False):
            category,reason="RATE_LIMITED","The bounded API read exhausted its rate-limit budget."
        elif status==401:
            category,reason="AUTHORIZATION_REJECTED","Read authorization was rejected."
        elif status==403:
            category,reason="READ_UNAVAILABLE","Read permission or rate-limit status is unresolved; consult numeric API headers."
        else:
            category,reason="READ_UNAVAILABLE","A remote read did not return verified metadata."
    elif message in ("GitHub GET transport outcome unverified","Actions inventory changed during pagination","incomplete counted inventory","incomplete Actions inventory","inventory count drift","inventory changed during pagination","incomplete Actions inventory: snapshot retry budget"):
        category,reason="READ_UNAVAILABLE","A bounded remote read failed."
    elif message in ("release transport outcome unverified","GitHub POST transport outcome unverified",
                      "GitHub PATCH transport outcome unverified","GitHub PUT transport outcome unverified"):
        category,reason="EFFECT_UNCERTAIN","A remote transport result is unverified; inspect original effects."
    elif isinstance(exc,ValueError) and category=="FAILED_UNCLASSIFIED":
        category,reason="VALIDATION_FAILED","A validation check rejected the request. No authorization or success is implied."
    result={"scope":"OPERATOR_GUIDANCE_NOT_VERIFICATION","stage":stage,"status":category,
            "reason":reason,"next_action":ACTIONS[category],**env_identity(env)}
    if stage=="pre-native-publication-preflight":
        result["next_action"]="Inspect the Stable publication Environment and read authorization. After the original run settles and the configuration is corrected, resume the original intent; do not create a competing release or rebuild its reserved candidate."
    if type(status) is int and 100<=status<=599:
        result["http_status"]=status
    if identity:
        for key,val in identity.items():
            if key=="intent_id" and isinstance(val,str) and policy.DIGEST.fullmatch(val):
                result[key]=val
    if isinstance(exc,PendingIntent):
        result["pending_intents"]=exc.intents
    return result

def write_summary(result,env=None):
    """Best-effort UI output cannot change a durable effect or mask its result."""
    env=os.environ if env is None else env
    path=env.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines=["## Release status — "+result["status"],"",result.get("reason",""),""]
    for k,label in (("intent_id","Original intent"),("tag","Tag"),("source","Source"),
                    ("preparation_state","Preparation state"),("channel","Channel"),
                    ("revision","Journal revision"),("build_attempt","Original build attempt"),
                    ("publication_stage","Publication stage"),("closeout_stage","Metadata stage")):
        val=result.get(k)
        if val is not None:
            lines.append(f"- {label}: `{val}`")
    for k,label in (("run_id","This run"),("build_run_id","Original build run"),
                    ("acceptance_run_id","Original acceptance run")):
        val=result.get(k)
        if type(val) is int and val>0:
            lines.append(f"- [{label}]({REPO_URL}/actions/runs/{val})")
    for row in result.get("pending_intents",[]):
        lines.append(f"- Pending {row['state']} ({row['tag']}): `{row['intent_id']}`")
    if result.get("release_id") and result.get("tag"):
        lines.append(f"- [Release]({REPO_URL}/releases/tag/{result['tag']})")
    if result.get("metadata_pr"):
        lines.append(f"- [Metadata PR]({REPO_URL}/pull/{result['metadata_pr']})")
    if result.get("version_pr"):
        lines.append(f"- [Version PR]({REPO_URL}/pull/{result['version_pr']})")
    waiting=result.get("wait_observation")
    if waiting:
        lines.append(f"- Last observation: quality-gate={waiting['quality_gate']}; mergeable={waiting['mergeable']}; merge_state={waiting['merge_state']}.")
    observations=result.get("observations",{})
    for run in observations.get("original_runs",[]):
        lines.append(f"- [Original invocation]({REPO_URL}/actions/runs/{run['run_id']}) attempt {run['attempt']}: {run['status']} / {run.get('conclusion','unknown')}")
        for role,artifact in sorted(run.get("artifacts",{}).items()):
            lines.append(f"  - {role}: {artifact['status']}; ID {artifact.get('artifact_id','not observed')}; expiration {artifact.get('expires_at','not observed')}")
    if observations.get("public_release"):
        lines.append("- Public release metadata: "+observations["public_release"]["status"])
    if observations:
        lines.append("- Metadata only: no fresh archive-byte verification or acceptance; later resume runs are not inferred.")
    lines.extend(["",result.get("next_action",""),"",f"[Open release workflow]({WORKFLOW_URL})",
                  "", "This status is not additional-gate approval or host deployment evidence.",""])
    try:
        with Path(path).open("a",encoding="utf-8") as out:out.write("\n".join(lines))
    except OSError:
        print("RELEASE_STATUS_SUMMARY_UNAVAILABLE")

def emit_failure(exc,stage,env=None,*,identity=None):
    result=failure(exc,stage,env,identity=identity)
    write_summary(result,env)
    print(json.dumps(result,sort_keys=True),flush=True)
    return result["status"]

def prepared(result,env=None):
    state=result["state"]
    status,reason,action={
        "REVIEW":("VERSION_REVIEW_REQUIRED","The authenticated planner did not establish a safe version proposal.",
                  "Review the capture artifact and choose a source-bound decision only when justified; conflicts require reconciliation."),
        "SOURCE_READY":("SOURCE_PREPARED","The original prepared source and build claim are recorded.",
                        "Follow the original build and acceptance jobs. Existing claims must reuse their original artifacts."),
        "NO_RELEASE":("NO_RELEASE","No new release is planned.","No build or publication required."),
        "BLOCKED":("VALIDATION_FAILED","The original preparation is blocked.","Inspect original journal and required checks; do not admit a competing version."),
        "PR_READY":("PREPARATION_PENDING","The bounded wait ended before the original version PR was ready to merge. No candidate build or publication occurred.",
                    "Inspect the original PR/checks. After this invocation settles, use a fresh protected dispatch with resume set to the original intent and the same channel."),
        "MERGE_PENDING":("PREPARATION_PENDING","The bounded wait ended before the original version merge was reconciled. No candidate build or publication occurred.",
                         "Inspect the original PR/merge and journal. After this invocation settles, use a fresh protected dispatch with resume set to the original intent and the same channel."),
    }.get(state,("VALIDATION_FAILED","Preparation did not reach a recognized handoff state.",
                  "Inspect the original journal before taking further action."))
    out={**env_identity(os.environ if env is None else env),"status":status,"reason":reason,"next_action":action,
         "scope":"RECORDED_PREPARATION_NOT_PUBLICATION"}
    out.update({k:result[k] for k in ("intent_id","tag","revision","version_pr","channel") if k in result})
    out["preparation_state"]=state
    if status=="PREPARATION_PENDING" and "wait_observation" in result:
        out["wait_observation"]=result["wait_observation"]
    out["source"]=result.get("prepared_source") or result.get("source") or (result.get("plan") or {}).get("candidate_source")
    claim=result.get("build_claim")
    if claim:
        out.update(build_run_id=claim["run_id"],build_attempt=claim["attempt"])
    write_summary(out,env)
    return out
