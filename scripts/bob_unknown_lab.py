"""Typed BOB adapters for a separately built and enrolled disposable lab.

Native enrollment/Apply remains an explicit local review boundary. Never
issue credentials, choose arbitrary operations, or retry uncertain effects.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from bob_maintenance import INSTALLED, PROJECT, observed_json
from bob_lifecycle import ORIGINAL, digest, exact_text, review as recovery_review
from bob_workspace import (absolute, file_record, invoke, new_directory,
                           read_reviewed_object, source_identity, write_json)

ENROLLMENT = Path("/run/boxweave-unknown-lab-v1.json")
BOX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
REASON = re.compile(r"[A-Za-z0-9_.-]{1,64}")
ENTRIES = {"enroll": "lab-unknown-enroll", "inject": "lab-unknown-developer"}
POWER = ("box_start", "box_stop", "box_restart")


def read_record(path, sha):
    return read_reviewed_object(absolute(path), sha, limit=65536)


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def binding(root, commit, project):
    source = source_identity(root, commit)
    if not PROJECT.fullmatch(project):
        raise ValueError("exact enrolled Project required")
    binary = file_record(INSTALLED)
    info = json.loads(subprocess.check_output([binary["path"], "build-info"], timeout=30))
    status = json.loads(subprocess.check_output(
        [binary["path"], "install-status", "-project", project], timeout=30))
    if (info.get("commit") != commit or info.get("state_schema") != 10 or info.get("unknown_lab_enabled") is not True
            or status.get("build_commit") != commit or status.get("native_project") != project
            or status.get("binary_sha256") != binary["sha256"]
            or status.get("restart_required") is not False):
        raise ValueError("installed lab identity differs")
    return {"source": source, "project": project, "binary": binary}


def validate_native(value, bound, request):
    scope = value["Scope"]
    if (value.get("Version") != 1 or value.get("Entry") != ENTRIES[request["kind"]]
            or scope.get("Project") != bound["project"]
            or scope.get("ActorID") != request["actor"] or scope.get("TokenID") != request["actor"]
            or value.get("Identity", {}).get("Binary") != bound["binary"]["sha256"]
            or not ORIGINAL.fullmatch(request["actor"])):
        raise ValueError("native lab plan identity differs")
    digest(value["ReviewSHA256"])
    digest(value["NativeSHA256"])
    digest(scope["LedgerSHA256"])
    if request["kind"] == "enroll":
        if (scope.get("BoxUUID") or scope.get("CreateID") or scope.get("EnrolledNS") != 0
                or value.get("Action") or value.get("KeySHA256") or value.get("Reason")):
            raise ValueError("not an empty lab enrollment plan")
    else:
        if (scope.get("BoxUUID") != request["box"] or scope.get("CreateID") != request["create"]
                or scope.get("EnrollmentSHA256") != request["enrollment_sha256"]
                or value.get("Action") != request["action"] or value.get("Reason") != request["reason"]
                or value.get("KeySHA256") != sha_text(request["key"])):
            raise ValueError("native lab injection scope differs")
    return value


def args_for(bound, request, mode):
    argv = [bound["binary"]["path"], ENTRIES[request["kind"]], "--"+mode,
            "--project", bound["project"], "--actor", request["actor"]]
    if request["kind"] == "inject":
        argv += ["--box", request["box"], "--action", request["action"],
                 "--key", request["key"], "--reason", request["reason"]]
    return argv


def check_binding(bound):
    if binding(bound["source"]["root"], bound["source"]["commit"], bound["project"]) != bound:
        raise ValueError("original source or installed candidate differs")


def load_review(directory, sha):
    directory = absolute(directory)
    value = read_record(directory/"review.json", sha)
    if (value.get("scope") != "LOCAL_UNKNOWN_LAB_REVIEW" or
            value.get("verdict") != "PLAN_READY_FOR_EXPLICIT_REVIEW" or
            value.get("approval_granted") is not False):
        raise ValueError("review required")
    bound, request = value["binding"], value["request"]
    check_binding(bound)
    record = value["native_plan"]
    if record["path"] != str(directory/"native.stdout.json"):
        raise ValueError("native plan path differs")
    raw = exact_text(record)
    native = validate_native(json.loads(raw), bound, request)
    return directory, bound, request, native, raw


def enrollment_current(bound, native):
    # The tagged native CLI exclusively creates this root-owned record.
    # Read it, never write or repair it from the developer transport.
    st = ENROLLMENT.lstat()
    if (st.st_uid != 0 or st.st_nlink != 1 or not stat.S_ISREG(st.st_mode)
            or stat.S_IMODE(st.st_mode) != 0o600):
        raise ValueError("unverified native enrollment")
    record = file_record(ENROLLMENT, 65536)
    current = read_record(ENROLLMENT, record["sha256"])
    enrolled = current.get("EnrolledNS")
    if (current.get("Review") != native or native.get("Entry") != ENTRIES["enroll"]
            or type(enrolled) is not int or not 0 <= time.time_ns()-enrolled < 3600*10**9
            or native["Identity"]["Binary"] != bound["binary"]["sha256"]):
        raise ValueError("native enrollment differs or expired")
    return record["sha256"]


def make_plan(bound, request, output_dir):
    check_binding(bound)
    directory = new_directory(output_dir, outside=bound["source"]["root"])
    row, value = observed_json(Path(bound["source"]["root"]), args_for(bound, request, "plan"),
                              directory, "native")
    result = {"scope": "LOCAL_UNKNOWN_LAB_REVIEW", "binding": bound, "request": request,
              "verdict": "REVIEW_REQUIRED", "approval_granted": False}
    if row["verdict"] == "OBSERVED":
        validate_native(value, bound, request)
        result.update(verdict="PLAN_READY_FOR_EXPLICIT_REVIEW",
                      native_plan=file_record(directory/"native.stdout.json", 65536),
                      review_sha256=value["ReviewSHA256"])
    write_json(directory/"review.json", result)
    return {**result, "receipt_sha256": file_record(directory/"review.json")["sha256"]}


def enroll_plan(root, commit, project, actor, output_dir):
    if not isinstance(actor, str) or not ORIGINAL.fullmatch(actor):
        raise ValueError("existing direct actor ID required")
    return make_plan(binding(root, commit, project), {"kind":"enroll","actor":actor}, output_dir)


def applied_receipt(directory, sha):
    directory, bound, request, native, _ = load_review(directory, sha)
    index_path = directory/"apply/index.json"
    index = read_record(index_path, file_record(index_path)["sha256"])
    intent_path = directory/"apply/intent.json"
    intent = read_record(intent_path, file_record(intent_path)["sha256"])
    if (intent != {"receipt_sha256":sha,"review_sha256":native["ReviewSHA256"],"request":request}
            or index.get("scope") != "LOCAL_UNKNOWN_LAB_APPLY" or index.get("receipt_sha256") != sha
            or index.get("verdict") != "DURABLE_LAB_RESULT_RECORDED"
            or index.get("apply",{}).get("exit_code") != 0):
        raise ValueError("original reviewed dispatch requires inspection")
    record = index["native_result"]
    if record["path"] != str(directory/"apply/apply.log"):
        raise ValueError("native result path differs")
    result = json.loads(exact_text(record))
    validate_result(result, bound, request, native)
    return bound, request, native, result


def validate_result(result, bound, request, native):
    if result.get("review_sha256") != native["ReviewSHA256"]:
        raise ValueError("native review digest differs")
    if request["kind"] == "enroll":
        if result.get("verdict") != "DISPOSABLE_LAB_ENROLLED" or result.get("project") != bound["project"]:
            raise ValueError("native enrollment not recorded")
    else:
        op = result.get("operation", {})
        if (result.get("verdict") != "SYNTHETIC_UNKNOWN_RECORDED" or result.get("native_dispatched") is not False
                or op.get("state") != "UNKNOWN" or op.get("native_operation_id")
                or op.get("error_class") != "SYNTHETIC_UNKNOWN_NO_DISPATCH"
                or op.get("box_uuid") != request["box"] or op.get("action") != request["action"]
                or not ORIGINAL.fullmatch(op.get("operation_id", "")) or not ORIGINAL.fullmatch(op.get("tracking_id", ""))):
            raise ValueError("synthetic UNKNOWN result not established")
    return result


def apply_plan(directory, sha, *, approve_local=False):
    if approve_local is not True:
        raise ValueError("explicit local approval required")
    directory, bound, request, native, raw = load_review(directory, sha)
    issued = native.get("IssuedNS")
    if type(issued) is not int or not 0 <= time.time_ns()-issued < 120*10**9:
        raise ValueError("native review expired")
    applied = new_directory(directory/"apply")
    write_json(applied/"intent.json", {"receipt_sha256":sha,"review_sha256":native["ReviewSHA256"],"request":request})
    argv = args_for(bound, request, "apply")+["--approve-local","--confirm-review-sha256",native["ReviewSHA256"]]
    row = invoke(Path(bound["source"]["root"]), argv, applied/"apply.log", timeout=120, input_bytes=raw.encode())
    index = {"scope":"LOCAL_UNKNOWN_LAB_APPLY","receipt_sha256":sha,"apply":row,"verdict":"REVIEW_REQUIRED"}
    if row["exit_code"] == 0:
        record = file_record(applied/"apply.log",65536)
        result = validate_result(json.loads(exact_text(record)),bound,request,native)
        if request["kind"] == "enroll":
            enrollment_current(bound,native)
        index.update(verdict="DURABLE_LAB_RESULT_RECORDED",native_result=record)
        if request["kind"] == "inject":
            index["original"] = result["operation"]["operation_id"]
    write_json(applied/"index.json",index)
    return index


def verify_client(client,bound,*,mutating):
    if mutating and not client.allow_mutations:
        raise ValueError("explicit authorized disposable client required")
    status = client.host_status()
    if (status.get("commit") != bound["source"]["commit"] or status.get("schema_version") != 10
            or status.get("native",{}).get("project") != bound["project"]
            or status.get("ready") is not True or status.get("mcp_ready") is not True):
        raise ValueError("MCP lab identity differs")


def fixture_create(enrollment_dir, enrollment_receipt_sha, slot, output_dir, *, client, disposable=False):
    if disposable is not True or slot not in ("a","b","c"):
        raise ValueError("explicit disposable fixture slot required")
    bound,request,native,_ = applied_receipt(enrollment_dir,enrollment_receipt_sha)
    if request["kind"] != "enroll":
        raise ValueError("native lab enrollment required")
    enrolled_sha = enrollment_current(bound,native)
    verify_client(client,bound,mutating=True)
    directory = new_directory(output_dir,outside=bound["source"]["root"])
    name = "bw-unknown-fixture-"+slot
    args = {"name":name,"cpu":1,"memory_mib":256,"disk_gib":2,
            "image":"local:boxweave-ubuntu-24.04","start":False,"internet":False,
            "idempotency_key":"unknown-lab-"+enrolled_sha[:32]+"-"+slot,
            "work_ref":"lab/unknown-fixture"}
    write_json(directory/"intent.json",{"binding":bound,"enrollment_sha256":enrolled_sha,"args":args})
    admitted=client.call("box_create",args).structured
    write_json(directory/"admission.json",admitted)
    oid=admitted.get("operation_id","")
    if not ORIGINAL.fullmatch(oid):
        raise ValueError("missing original Create receipt")
    op=client.poll_operation(oid,seconds=150)
    write_json(directory/"operation.json",op)
    result={"scope":"LOCAL_UNKNOWN_LAB_FIXTURE","binding":bound,"actor":request["actor"],
            "enrollment_dir":str(absolute(enrollment_dir)),"enrollment_receipt_sha256":enrollment_receipt_sha,
            "enrollment_sha256":enrolled_sha,"slot":slot,"verdict":"REVIEW_REQUIRED"}
    box=op.get("box_uuid","")
    if (op.get("operation_id")==oid and op.get("state")=="SUCCEEDED"
            and op.get("action")=="box_create" and op.get("native_operation_id") and BOX.fullmatch(box)
            and ORIGINAL.fullmatch(op.get("tracking_id",""))):
        live=client.call("box_get",{"box_id":box}).structured["box"]
        write_json(directory/"box.json",live)
        if live.get("box_id")==box and live.get("name")==name and live.get("native_state")=="Stopped":
            result.update(verdict="FIXTURE_CREATED",box=box,create=oid,tracking_id=op["tracking_id"])
    write_json(directory/"fixture.json",result)
    return {**result,"receipt_sha256":file_record(directory/"fixture.json")["sha256"]}


def injection_plan(fixture_dir, fixture_sha, action, reason, output_dir):
    f=read_record(absolute(fixture_dir)/"fixture.json",fixture_sha)
    if (f.get("scope")!="LOCAL_UNKNOWN_LAB_FIXTURE" or f.get("verdict")!="FIXTURE_CREATED"
            or action not in POWER or not REASON.fullmatch(reason)
            or not BOX.fullmatch(f.get("box","")) or not ORIGINAL.fullmatch(f.get("create",""))):
        raise ValueError("exact successful fixture receipt required")
    bound,request,native,_=applied_receipt(f["enrollment_dir"],f["enrollment_receipt_sha256"])
    if (bound!=f["binding"] or request["actor"]!=f["actor"]
            or enrollment_current(bound,native)!=f["enrollment_sha256"]):
        raise ValueError("fixture enrollment differs")
    return make_plan(bound,{"kind":"inject","actor":f["actor"],"box":f["box"],"create":f["create"],
                            "enrollment_sha256":f["enrollment_sha256"],"action":action,"reason":reason,
                            "key":"unknown-lab-inject-"+f["create"]},output_dir)


def recover_plan(injection_dir, injection_sha, output_dir):
    bound,request,_,result=applied_receipt(injection_dir,injection_sha)
    if request["kind"]!="inject":
        raise ValueError("recorded injection required")
    return recovery_review(bound["source"]["root"],bound["source"]["commit"],output_dir,
                           action="recover-issue",project=bound["project"],
                           original=result["operation"]["operation_id"])


def recover_apply(directory, receipt_sha, injection_dir, injection_sha, *, reviewer, approve_local=False):
    """Forward the exact existing lifecycle review, deriving its stable key."""
    from bob_lifecycle import apply as lifecycle_apply
    if approve_local is not True:
        raise ValueError("explicit local recovery approval required")
    directory=absolute(directory)
    receipt=read_record(directory/"review.json",receipt_sha)
    bound=receipt["binding"]
    if (receipt.get("scope")!="LOCAL_LIFECYCLE_REVIEW" or
            bound.get("action")!="recover-issue" or not ORIGINAL.fullmatch(bound.get("original",""))):
        raise ValueError("exact original recovery review required")
    lab_bound,request,_,injected=applied_receipt(injection_dir,injection_sha)
    if (request["kind"]!="inject" or lab_bound["source"]!=bound["source"]
            or lab_bound["project"]!=bound["project"] or lab_bound["binary"]!=bound["binary"]
            or injected["operation"]["operation_id"]!=bound["original"]):
        raise ValueError("reviewed lab injection and original differ")
    return lifecycle_apply(bound["source"]["root"],bound["source"]["commit"],directory,
                           receipt_sha=receipt_sha,action="recover-issue",project=bound["project"],
                           approve_local=True,reviewer=reviewer,recovery_key="unknown-lab-recovery-"+bound["original"])


def new_work(injection_dir,injection_sha,recovery_dir,recovery_sha,output_dir,*,client,disposable=False):
    """One explicitly authorized Start after independently verified closure.

    Never reissue the historical operation/key; a new directory owns the
    original admission evidence and an uncertain result stops the flow.
    """
    from bob_recovery_observe import observe_recovery
    if disposable is not True:
        raise ValueError("explicit disposable new-work authorization required")
    bound,request,_,result=applied_receipt(injection_dir,injection_sha)
    if request["kind"]!="inject":
        raise ValueError("recorded injection required")
    original=result["operation"]["operation_id"]
    box=request["box"]
    verify_client(client,bound,mutating=True)
    st=ENROLLMENT.lstat()
    if st.st_uid!=0 or st.st_nlink!=1 or not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode)!=0o600:
        raise ValueError("unverified native enrollment")
    enrollment_record=file_record(ENROLLMENT,65536)
    enrolled=read_record(ENROLLMENT,enrollment_record["sha256"])
    if (enrollment_record["sha256"]!=request["enrollment_sha256"]
            or type(enrolled.get("EnrolledNS")) is not int
            or not 0<=time.time_ns()-enrolled["EnrolledNS"]<3600*10**9):
        raise ValueError("current native fixture enrollment required")
    directory=new_directory(output_dir,outside=bound["source"]["root"])
    before=observe_recovery(recovery_dir,recovery_sha,directory/"recovery-before",client=client)
    if (before["verdict"]!="INDEPENDENT_DURABLE_RECOVERY_VERIFIED" or before["original"]!=original
            or before["expected_original_state"]!="UNKNOWN"
            or before["expected_claim_protection"]!="REVIEWED_RELEASED"):
        raise ValueError("independent exact local closure required")
    create=client.operation_get(request["create"])
    live=client.call("box_get",{"box_id":box}).structured["box"]
    if (create.get("operation_id")!=request["create"] or create.get("action")!="box_create"
            or create.get("state")!="SUCCEEDED" or create.get("box_uuid")!=box
            or live.get("box_id")!=box or live.get("native_state")!="Stopped"):
        raise ValueError("original stopped fixture identity differs")
    args={"box_id":box,"idempotency_key":"unknown-lab-new-work-"+original,"work_ref":"lab/unknown-new-work"}
    write_json(directory/"intent.json",{"original":original,"recovery":before["recovery_operation"],"args":args})
    admission=client.call("box_start",args).structured
    write_json(directory/"admission.json",admission)
    oid=admission.get("operation_id","")
    if not ORIGINAL.fullmatch(oid) or oid in (original,request["create"],before["recovery_operation"]):
        raise ValueError("separate new work receipt required")
    op=client.poll_operation(oid,seconds=150)
    write_json(directory/"operation.json",op)
    final={"scope":"LOCAL_UNKNOWN_LAB_NEW_WORK","verdict":"REVIEW_REQUIRED","original":original,
           "new_operation":oid,"native_live_verified":False,"operability_verified":False}
    if (op.get("operation_id")==oid and op.get("state")=="SUCCEEDED"
            and op.get("action")=="box_start" and op.get("box_uuid")==box and op.get("native_operation_id")):
        live_after=client.call("box_get",{"box_id":box}).structured["box"]
        write_json(directory/"box.json",live_after)
        after=observe_recovery(recovery_dir,recovery_sha,directory/"recovery-after",client=client)
        if (live_after.get("box_id")==box and live_after.get("native_state")=="Running"
                and after["verdict"]=="INDEPENDENT_DURABLE_RECOVERY_VERIFIED"
                and after["original"]==original and after["recovery_operation"]==before["recovery_operation"]
                and after["expected_original_state"]=="UNKNOWN"
                and after["expected_claim_protection"]=="REVIEWED_RELEASED"):
            final.update(verdict="FIXTURE_NEW_WORK_VERIFIED",native_live_verified=True,operability_verified=True)
    write_json(directory/"index.json",final)
    return final
