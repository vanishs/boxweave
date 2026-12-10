"""One typed, receipt-driven development pipeline over existing adapters.

Plans never connect. Runs use only an explicitly supplied authorized client.
Maintenance review is a terminal boundary, not an approval or effect.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
import re
import subprocess
import uuid

from bob_workspace import CHECKS, absolute, file_record, source_identity, new_directory, write_json, workspace, export_bundle, import_bundle_receipt
from bob_preflight import preflight, reviewed_candidate
from bob_candidate import export_candidate, import_candidate, validate_import
from bob_maintenance import PROJECT
from bob_lifecycle import (ACTIONS as LIFECYCLE_ACTIONS, ISSUE, ORIGINAL,
                           review as lifecycle_review, exact_text)
from bob_artifact import target as artifact_target, receive as receive_artifact, checked_copy
from bob_triage import read_object
from mcp_suite import digest, unique_object
from mcp_transfer import read_source, execute
from mcp_workflow import compile_workflow, compact_result
from mcp_continue import review
from mcp_testkit import MCPError
from ci_native_modes import describe

LABEL = re.compile(r"[a-z][a-z0-9_]{0,15}")
FIELDS = {
    "workspace": {"id", "kind", "checks", "build"},
    "workspace-from-source": {"id", "kind", "checks", "build", "source_from"},
    "source-bundle": {"id", "kind"},
    "candidate-export": {"id","kind","build_from"},
    "candidate-import": {"id","kind","receipt","receipt_sha256","binary"},
    "source-prepare": {"id", "kind", "bundle_from"},
    "mcp-workflow": {"id", "kind", "manifest"},
    "artifact-handoff": {"id", "kind", "project", "expected_commit", "artifact_id", "size", "sha256"},
    "continue-review": {"id", "kind", "workflow_from"},
    "maintenance-preflight": {"id", "kind", "build_from", "project", "action",
                              "installed_source"},
    "lifecycle-review": {"id", "kind", "action", "project", "build_from",
                         "installed_commit", "issue", "original"},
    "native-lane-plan": {"id", "kind", "lane"},
}
SUCCESS = {
    "workspace": "PASS",
    "workspace-from-source": "PASS",
    "source-bundle": "PASS",
    "candidate-export": "PASS",
    "candidate-import": "PASS",
    "source-prepare": "PASS",
    "mcp-workflow": "PASS",
    "artifact-handoff": "PASS",
    "lifecycle-review": "NO_CHANGE_REQUIRED",
    "continue-review": "RECORDED_COMPLETE",
    "native-lane-plan": "PLAN_ONLY",
}


def catalog():
    return {"schema_version": 1, "scope": "OFFLINE_PIPELINE_CATALOG",
            "manifest_fields": ["schema_version", "source", "stages"],
            "source_fields": ["root", "commit"], "max_stages": 8,
            "stages": [{"kind": k, "fields": sorted(v)} for k,v in FIELDS.items()],
            "maintenance_preflight": "terminal review; no apply",
            "lifecycle_review": "terminal native review receipt; explicit lifecycle-apply is separate",
            "mcp_workflow": "explicit authorized client and disposable-fixture opt-in",
            "artifact_handoff": "reviewed sealed file; explicit authorized recipient client; read only",
            "native_lane": "describe existing development CI lane only",
            "continuation": "explicit successful stage pause; exact unstarted suffix only"}


def read_manifest(path):
    raw = read_source(path)
    if len(raw)>65536:
        raise ValueError("pipeline manifest exceeds bound")
    return json.loads(raw, object_pairs_hook=unique_object)


def source(value):
    if not isinstance(value,dict) or set(value)!={"root","commit"}:
        raise ValueError("exact source object required")
    return source_identity(value["root"],value["commit"])


def compile_pipeline(manifest):
    if (not isinstance(manifest,dict) or set(manifest)!={"schema_version","source","stages"}
            or type(manifest["schema_version"]) is not int or manifest["schema_version"]!=1
            or not isinstance(manifest["stages"],list) or not 1<=len(manifest["stages"])<=8):
        raise ValueError("invalid pipeline")
    identity=source(manifest["source"])
    prior, prepared, summaries = {}, {}, []
    controller=None
    for i,stage in enumerate(manifest["stages"]):
        if not isinstance(stage,dict):
            raise ValueError("invalid stage")
        kind,label=stage.get("kind"),stage.get("id")
        if (not isinstance(kind,str) or kind not in FIELDS or set(stage)!=FIELDS[kind]
                or not isinstance(label,str) or not LABEL.fullmatch(label) or label in prior):
            raise ValueError("invalid typed stage fields")
        summary={"id":label,"kind":kind}
        if kind in ("workspace","workspace-from-source"):
            if kind=="workspace-from-source":
                ref=stage["source_from"]
                if not isinstance(ref,str) or prior.get(ref,{}).get("kind")!="source-prepare":
                    raise ValueError("workspace requires earlier prepared source")
                summary["source_from"]=ref
            checks,build=stage["checks"],stage["build"]
            if (not isinstance(checks,list) or not all(isinstance(x,str) for x in checks)
                    or len(set(checks))!=len(checks) or not set(checks)<=CHECKS.keys()
                    or type(build) is not bool or not (checks or build)):
                raise ValueError("invalid workspace selection")
            summary.update(checks=checks,build=build)
        elif kind=="candidate-export":
            ref=stage["build_from"]
            if not isinstance(ref,str) or prior.get(ref,{}).get("kind") not in ("workspace","workspace-from-source") or prior[ref]["build"] is not True:
                raise ValueError("candidate export requires earlier build")
            summary["build_from"]=ref
        elif kind=="candidate-import":
            _,_,actual,_=validate_import(identity["root"],identity["commit"],
                stage["receipt"],stage["receipt_sha256"],stage["binary"])
            summary.update(receipt=stage["receipt"],receipt_sha256=stage["receipt_sha256"],candidate=actual)
        elif kind=="source-bundle":
            pass
        elif kind=="source-prepare":
            ref=stage["bundle_from"]
            if not isinstance(ref,str) or prior.get(ref,{}).get("kind")!="source-bundle":
                raise ValueError("source preparation requires earlier bundle")
            summary["bundle_from"]=ref
        elif kind=="mcp-workflow":
            case,plan=compile_workflow(stage["manifest"])
            target=(plan["project"],plan["expected_commit"])
            if controller is not None and controller!=target:
                raise ValueError("one explicit MCP controller per pipeline")
            controller=target
            prepared[label]=(case,plan)
            summary.update(project=target[0],expected_commit=target[1],
                           plan_sha256=plan["plan_sha256"],step_count=plan["step_count"],
                           stages=plan["stages"])
        elif kind=="artifact-handoff":
            reviewed=artifact_target(stage["project"],stage["expected_commit"],stage["artifact_id"],
                                     stage["size"],stage["sha256"])
            target=(reviewed["project"],reviewed["expected_commit"])
            if controller is not None and controller!=target:
                raise ValueError("one explicit MCP controller per pipeline")
            controller=target
            prepared[label]=reviewed
            summary.update(reviewed)
        elif kind=="continue-review":
            ref=stage["workflow_from"]
            if not isinstance(ref,str) or prior.get(ref,{}).get("kind")!="mcp-workflow":
                raise ValueError("continuation requires earlier workflow")
            summary["workflow_from"]=ref
        elif kind=="lifecycle-review":
            action,ref=stage["action"],stage["build_from"]
            if (i!=len(manifest["stages"])-1 or action not in LIFECYCLE_ACTIONS
                    or not isinstance(stage["project"],str) or not PROJECT.fullmatch(stage["project"])):
                raise ValueError("terminal exact lifecycle review required")
            if action in ("install","upgrade"):
                if (not isinstance(ref,str) or (prior.get(ref,{}).get("kind")!="candidate-import" and
                        (prior.get(ref,{}).get("kind") not in ("workspace","workspace-from-source")
                         or prior[ref]["build"] is not True))):
                    raise ValueError("lifecycle review requires earlier exact candidate")
            elif ref is not None:
                raise ValueError("installed lifecycle review must not select a new candidate")
            predecessor=stage["installed_commit"]
            if action=="upgrade":
                if not isinstance(predecessor,str) or not re.fullmatch(r"[0-9a-f]{40}",predecessor) or predecessor==identity["commit"]:
                    raise ValueError("exact distinct upgrade predecessor required")
            elif predecessor is not None:
                raise ValueError("unexpected installed predecessor")
            issue,original=stage["issue"],stage["original"]
            if action=="recover-issue":
                if not isinstance(issue,str) or not ISSUE.fullmatch(issue) or not isinstance(original,str) or not ORIGINAL.fullmatch(original):
                    raise ValueError("exact issue and original required")
            elif issue is not None or original is not None:
                raise ValueError("unexpected issue context")
            summary.update(action=action,project=stage["project"],build_from=ref,
                           installed_commit=predecessor,issue=issue,original=original)
        elif kind=="native-lane-plan":
            if not isinstance(stage["lane"],str):
                raise ValueError("exact lane required")
            lane=describe(stage["lane"],"development")
            prepared[label]=lane
            summary.update(lane=lane["lane"],host=lane["host"],proof=lane["proof"])
        else:
            ref=stage["build_from"]
            if (i!=len(manifest["stages"])-1 or not isinstance(ref,str)
                    or (prior.get(ref,{}).get("kind")!="candidate-import" and
                        (prior.get(ref,{}).get("kind") not in ("workspace","workspace-from-source")
                         or prior[ref]["build"] is not True))):
                raise ValueError("maintenance preflight must be terminal and depend on a build")
            if not isinstance(stage["project"],str) or not PROJECT.fullmatch(stage["project"]):
                raise ValueError("exact maintenance Project required")
            action=stage["action"]
            if action in ("upgrade","upgrade-preparation"):
                installed=source(stage["installed_source"])
                if action=="upgrade-preparation" and installed["commit"]==identity["commit"]:
                    raise ValueError("distinct historical installed source required")
            elif action=="install" and stage["installed_source"] is None:
                installed=None
            else:
                raise ValueError("invalid installed context")
            summary.update(build_from=ref,project=stage["project"],action=action,
                           installed_source=installed)
        prior[label]=stage
        summaries.append(summary)
    plan={"schema_version":1,"scope":"OFFLINE_PIPELINE_PLAN_NOT_EXECUTED",
          "source":identity,"stages":summaries,"manifest_sha256":digest(manifest),
          "requires_mcp":controller is not None}
    # Preserve prior plan hashes for workflows without the new recipient stage.
    if any(s["kind"]=="artifact-handoff" for s in manifest["stages"]):
        plan["requires_mcp_mutations"]=any(s["kind"]=="mcp-workflow" for s in manifest["stages"])
    plan["plan_sha256"]=digest(plan)
    return plan,prepared


@contextmanager
def directory_lock(directory, *, shared=False):
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,(fcntl.LOCK_SH if shared else fcntl.LOCK_EX)|fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


def durable_record(path, value, directory_fd):
    write_json(path,value)
    os.fsync(directory_fd)


def run_pipeline(manifest, expected_plan, directory, *, client=None, disposable=False,
                 stop_after=None, resume=False):
    plan,prepared=compile_pipeline(manifest)
    if plan["plan_sha256"]!=expected_plan:
        raise ValueError("pipeline plan changed")
    if plan.get("requires_mcp_mutations",plan["requires_mcp"]):
        if client is None or not disposable or getattr(client,"allow_mutations",False) is not True:
            raise ValueError("authorized disposable MCP client required")
    elif plan["requires_mcp"]:
        if client is None or disposable or getattr(client,"allow_mutations",False):
            raise ValueError("explicit read-only recipient client required")
    elif client is not None or disposable:
        raise ValueError("unexpected MCP authority for local-only pipeline")
    labels=[s["id"] for s in manifest["stages"]]
    if stop_after is not None and stop_after not in labels[:-1]:
        raise ValueError("pause requires a nonfinal stage")
    root=plan["source"]["root"]
    directory=absolute(directory)
    if directory.is_relative_to(absolute(root)):
        raise ValueError("evidence must be outside source checkout")
    if not resume:
        directory=new_directory(directory,outside=root)
    with directory_lock(directory) as fd:
        if not resume:
            durable_record(directory/"plan.json",plan,fd)
            rows,outcomes=[],{}
        else:
            stored=read_object(directory/"plan.json")
            if stored!=plan or (directory/"index.json").exists():
                raise ValueError("no matching open paused pipeline")
            inspection=_inspect_pipeline(directory,expected_plan)
            if inspection["verdict"]!="PAUSED":
                raise ValueError("no verified explicit pause boundary")
            count=inspection["completed_count"]
            rows=[read_object(directory/(label+".result.json")) for label in labels[:count]]
            outcomes={label:read_object(directory/label/"index.json") for label in labels[:count]}
            # A missing intent alone does not authorize resumption. The stored
            # explicit pause binds the completed prefix and exact remaining plan.
            if any((directory/label).exists() for label in labels[count:]):
                raise ValueError("unstarted suffix contains stage evidence")
            if stop_after is not None and labels.index(stop_after)<count:
                raise ValueError("pause target already completed")
        return _execute_suffix(manifest,plan,prepared,directory,fd,rows,outcomes,
                               client=client,stop_after=stop_after)


def checked_workflow_journal(stage_dir, value):
    path=stage_dir/"workflow.jsonl"
    if value.get("journal")!=str(path):
        raise ValueError("workflow journal path mismatch")
    observed=file_record(path,limit=64*1024*1024)
    if value.get("journal_record")!=observed:
        raise ValueError("workflow journal bytes differ or are unbound")
    return path


def _execute_suffix(manifest,plan,prepared,directory,fd,rows,outcomes,*,client,stop_after):
    expected_plan=plan["plan_sha256"]
    root,commit=plan["source"]["root"],plan["source"]["commit"]
    result={"scope":"DEVELOPMENT_PIPELINE","plan_sha256":expected_plan,
            "stages":list(rows),"verdict":"PASS"}
    for stage in manifest["stages"][len(rows):]:
        label,kind=stage["id"],stage["kind"]
        stage_dir=directory/label
        durable_record(directory/(label+".intent.json"),{"id":label,"kind":kind,
                   "plan_sha256":expected_plan},fd)
        try:
            source_identity(root,commit)
            if kind in ("workspace","workspace-from-source"):
                build_root=root
                if kind=="workspace-from-source":
                    prepared_source=outcomes[stage["source_from"]]["source"]
                    build_root=str(directory/stage["source_from"]/"checkout")
                    if source_identity(build_root,commit)!=prepared_source or prepared_source["tree"]!=plan["source"]["tree"]:
                        raise ValueError("prepared source identity mismatch")
                value=workspace(build_root,commit,stage_dir,checks=stage["checks"],build=stage["build"])
            elif kind=="candidate-export":
                ref=stage["build_from"]
                build_stage=next(s for s in manifest["stages"] if s["id"]==ref)
                build_root=(str(directory/build_stage["source_from"]/"checkout")
                            if build_stage["kind"]=="workspace-from-source" else root)
                record=next(r for r in result["stages"] if r["id"]==ref)
                value=export_candidate(build_root,commit,directory/ref/"index.json",
                                       record["receipt"]["sha256"],stage_dir)
            elif kind=="candidate-import":
                value=import_candidate(root,commit,stage["receipt"],stage["receipt_sha256"],
                                       stage["binary"],stage_dir)
            elif kind=="source-bundle":
                value=export_bundle(root,commit,stage_dir)
            elif kind=="source-prepare":
                ref=stage["bundle_from"]
                record=next(r for r in result["stages"] if r["id"]==ref)
                value=import_bundle_receipt(directory/ref/"index.json",record["receipt"]["sha256"],
                                            directory/ref/"source.bundle",stage_dir,commit)
            elif kind=="mcp-workflow":
                stage_dir.mkdir(mode=0o700,exist_ok=False)
                case,native_plan=prepared[label]
                journal=stage_dir/"workflow.jsonl"
                value=compact_result(execute(client,case,journal,uuid.uuid4().hex),native_plan,journal)
                value["journal_record"]=file_record(journal,limit=64*1024*1024)
                write_json(stage_dir/"index.json",value)
            elif kind=="artifact-handoff":
                value=receive_artifact(client,stage_dir,prepared[label])
            elif kind=="continue-review":
                ref=stage["workflow_from"]
                previous=outcomes[ref]
                journal=checked_workflow_journal(directory/ref,previous)
                stage_dir.mkdir(mode=0o700,exist_ok=False)
                value=review(journal,expected_run=previous["run_id"])
                checked_workflow_journal(directory/ref,previous)
                write_json(stage_dir/"index.json",value)
            elif kind=="lifecycle-review":
                ref=stage["build_from"]
                build_root=root
                options={}
                if ref is not None:
                    build_stage=next(s for s in manifest["stages"] if s["id"]==ref)
                    if build_stage["kind"]=="workspace-from-source":
                        build_root=str(directory/build_stage["source_from"]/"checkout")
                    if source_identity(build_root,commit)["tree"]!=plan["source"]["tree"]:
                        raise ValueError("build source tree mismatch")
                    record=next(r for r in result["stages"] if r["id"]==ref)
                    if file_record(directory/ref/"index.json",limit=8*1024*1024)!=record["receipt"]:
                        raise ValueError("candidate stage receipt changed")
                    candidate=reviewed_candidate(directory/ref/"index.json",build_root,commit,
                                                  received=build_stage["kind"]=="candidate-import",
                                                  receipt_sha=record["receipt"]["sha256"])
                    options.update(candidate=candidate["path"],candidate_sha=candidate["sha256"])
                value=lifecycle_review(build_root,commit,stage_dir,project=stage["project"],
                                       action=stage["action"],installed_commit=stage["installed_commit"],
                                       issue=stage["issue"],original=stage["original"],**options)
                write_json(stage_dir/"index.json",value)
            elif kind=="native-lane-plan":
                stage_dir.mkdir(mode=0o700,exist_ok=False)
                value={**prepared[label],"verdict":"PLAN_ONLY"}
                write_json(stage_dir/"index.json",value)
            else:
                installed=stage["installed_source"] or {}
                build_stage=next(s for s in manifest["stages"] if s["id"]==stage["build_from"])
                build_root=(str(directory/build_stage["source_from"]/"checkout")
                            if build_stage["kind"]=="workspace-from-source" else root)
                if source_identity(build_root,commit)["tree"]!=plan["source"]["tree"]:
                    raise ValueError("build source tree mismatch")
                ref=stage["build_from"]
                record=next(r for r in result["stages"] if r["id"]==ref)
                if file_record(directory/ref/"index.json",limit=8*1024*1024)!=record["receipt"]:
                    raise ValueError("candidate stage receipt changed")
                value=preflight(build_root,commit,stage_dir,project=stage["project"],
                                build_receipt=directory/ref/"index.json",
                                build_receipt_sha=record["receipt"]["sha256"],
                                action=stage["action"],installed_root=installed.get("root"),
                                installed_commit=installed.get("commit"),
                                received=build_stage["kind"]=="candidate-import")
            receipt=file_record(stage_dir/"index.json",limit=8*1024*1024)
            row={"id":label,"kind":kind,"verdict":value["verdict"],"receipt":receipt}
            durable_record(directory/(label+".result.json"),row,fd)
        except (MCPError,ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
            # A partial effect remains inspectable through the original stage evidence.
            result["stages"].append({"id":label,"kind":kind,"verdict":"INCOMPLETE",
                                     "error_type":type(exc).__name__})
            result["verdict"]="REVIEW_REQUIRED"
            break
        outcomes[label]=value
        result["stages"].append(row)
        if value["verdict"]!=SUCCESS.get(kind):
            result["verdict"]="REVIEW_REQUIRED"
            break
        if label==stop_after:
            count=len(result["stages"])
            result["remaining"]=[s["id"] for s in manifest["stages"][count:]]
            result["verdict"]="PAUSED"
            durable_record(directory/("pause-%02d.json"%count),
                           pause_record(expected_plan,result["stages"],result["remaining"]),fd)
            return result
    if len(result["stages"])!=len(manifest["stages"]):
        result["remaining"]=[s["id"] for s in manifest["stages"][len(result["stages"]):]]
    durable_record(directory/"index.json",result,fd)
    return result


def pause_record(expected_plan, rows, remaining):
    return {"scope":"EXPLICIT_STAGE_BOUNDARY","plan_sha256":expected_plan,
            "completed_count":len(rows),"prefix_sha256":digest(rows),"remaining":remaining}


def inspect_pipeline(directory, expected_plan):
    """Inspect a bounded exact checkpoint; never rerun even a missing result."""
    directory=absolute(directory)
    with directory_lock(directory,shared=True):
        return _inspect_pipeline(directory,expected_plan)


def recorded_lifecycle_execution(directory, plan, stage, review):
    """Project existing local records only, without re-running any phase.

    The independently reviewed plan hash binds the original intent. Historical
    Apply indexes are not signed attestations; this is not live verification.
    """
    output = directory / "apply"
    scope = "RECORDED_LOCAL_EXECUTION_NOT_LIVE_PROOF"
    if not output.exists():
        return {"scope": scope, "state": "NO_RECORDED_EXECUTION"}
    absolute(output)
    if not (output / "intent.json").is_file() or not (output / "index.json").is_file():
        return {"scope": scope, "state": "ORIGINAL_OUTCOME_UNVERIFIED",
                "next_check": "INSPECT_NATIVE_ORIGINAL"}
    intent = read_object(output / "intent.json")
    result = read_object(output / "index.json")
    action, project = stage["action"], stage["project"]
    if (review.get("verdict") != "PLAN_READY_FOR_EXPLICIT_REVIEW"
            or review.get("approval_granted") is not False
            or intent.get("action") != action or intent.get("project") != project
            or intent.get("source_commit") != plan["source"]["commit"]
            or intent.get("receipt_sha256") != file_record(directory / "review.json")["sha256"]
            or result.get("scope") != "LOCAL_LIFECYCLE_EXECUTION"
            or result.get("action") != action or result.get("project") != project):
        raise ValueError("lifecycle execution record identity mismatch")
    row = result.get("apply")
    verification = result.get("verify")
    verdict = result.get("verdict")
    if (not isinstance(row, dict) or row.get("log") != str(output / "apply.log")
            or verdict not in ("PASS", "DURABLE_REVIEW_VERIFIED", "REVIEW_REQUIRED")):
        raise ValueError("invalid recorded lifecycle execution")
    if verdict != "REVIEW_REQUIRED":
        checks = verification.get("checks") if isinstance(verification, dict) else None
        if (row.get("verdict") != "PASS" or type(row.get("exit_code")) is not int
                or row["exit_code"] != 0 or not isinstance(checks, dict) or not checks
                or not all(value is True for value in checks.values())
                or verification.get("verdict") != verdict
                or (verdict == "DURABLE_REVIEW_VERIFIED") != (action == "recover-issue")):
            raise ValueError("inconsistent recorded lifecycle outcome")
        file_record(output / "apply.log", limit=8*1024*1024)
    return {"scope": scope, "state": "RECORDED_EXECUTION",
            "action": action, "project": project, "verdict": verdict,
            "native_exit_code": row.get("exit_code"),
            "recorded_checks": verification.get("checks", {}) if isinstance(verification, dict) else {}}


def _inspect_pipeline(directory, expected_plan):
    plan=read_object(directory/"plan.json")
    if plan.get("plan_sha256")!=expected_plan or digest({k:v for k,v in plan.items() if k!="plan_sha256"})!=expected_plan:
        raise ValueError("pipeline plan identity mismatch")
    stages=plan["stages"]
    if not isinstance(stages,list) or not 1<=len(stages)<=8:
        raise ValueError("invalid stored stages")
    rows=[]
    seen=set()
    for stage in stages:
        label,kind=stage["id"],stage["kind"]
        if not isinstance(label,str) or not LABEL.fullmatch(label) or label in seen or kind not in FIELDS:
            raise ValueError("invalid stored stage")
        seen.add(label)
        intent_path=directory/(label+".intent.json")
        result_path=directory/(label+".result.json")
        if not intent_path.exists():
            if result_path.exists():
                raise ValueError("result without intent")
            rows.append({"id":label,"kind":kind,"state":"NO_RECORDED_INTENT"})
            continue
        if read_object(intent_path)!={"id":label,"kind":kind,"plan_sha256":expected_plan}:
            raise ValueError("stage intent identity mismatch")
        if not result_path.exists():
            rows.append({"id":label,"kind":kind,"state":"INTENT_WITHOUT_RESULT",
                         "next_check":"INSPECT_ORIGINAL_STAGE_EVIDENCE"})
            continue
        row=read_object(result_path)
        if row.get("id")!=label or row.get("kind")!=kind or row.get("receipt")!=file_record(directory/label/"index.json",limit=8*1024*1024):
            raise ValueError("stage receipt identity mismatch")
        value=read_object(directory/label/"index.json")
        if value.get("verdict")!=row.get("verdict"):
            raise ValueError("stage verdict mismatch")
        if kind=="mcp-workflow":
            checked_workflow_journal(directory/label,value)
        elif kind=="artifact-handoff" and value.get("verdict")=="PASS":
            expected={k:stage[k] for k in ("project","expected_commit","artifact_id","size","sha256")}
            if value.get("target")!=expected or checked_copy(directory/label,expected,value["copy"])!=value.get("file"):
                raise ValueError("Artifact checkpoint bytes differ")
        elif kind=="lifecycle-review":
            expected=file_record(directory/label/"review.json")
            if value.get("receipt_sha256")!=expected["sha256"]:
                raise ValueError("lifecycle review receipt changed")
            recorded=read_object(directory/label/"review.json")
            if recorded!={k:v for k,v in value.items() if k!="receipt_sha256"}:
                raise ValueError("lifecycle review projection differs")
            if recorded.get("native_plan"):
                exact_text(recorded["native_plan"])
        projected = {"id":label,"kind":kind,"state":"RECORDED_RESULT","verdict":row["verdict"]}
        if kind=="lifecycle-review":
            projected["lifecycle_execution"] = recorded_lifecycle_execution(directory/label,plan,stage,recorded)
        rows.append(projected)
    complete=all(row["state"]=="RECORDED_RESULT" for row in rows)
    result={"scope":"LOCAL_PIPELINE_CHECKPOINT_NOT_LIVE_PROOF","plan_sha256":expected_plan,
            "stages":rows,"verdict":"RECORDED_COMPLETE" if complete and all(
                r["verdict"]==SUCCESS.get(r["kind"]) for r in rows) else "REVIEW_REQUIRED",
            "safe_to_retry_unknown":False}
    count=0
    for row in rows:
        if row["state"]!="RECORDED_RESULT" or row["verdict"]!=SUCCESS.get(row["kind"]):
            break
        count+=1
    if (0<count<len(rows) and not (directory/"index.json").exists()
            and all(r["state"]=="NO_RECORDED_INTENT" and not (directory/r["id"]).exists()
                    for r in rows[count:])):
        marker=directory/("pause-%02d.json"%count)
        if marker.exists():
            prefix=[read_object(directory/(r["id"]+".result.json")) for r in rows[:count]]
            remaining=[r["id"] for r in rows[count:]]
            if read_object(marker)!=pause_record(expected_plan,prefix,remaining):
                raise ValueError("pause evidence mismatch")
            result.update(verdict="PAUSED",completed_count=count,remaining=remaining)
    return result
