"""P6 installed witness for the explicit lab build on the clean hosted PR lane.

No production path, new fault hook, fabricated native receipt, or new
credential issuance. Use the N2 runner's original authorized actor and
the native lab's existing review/apply contract. Preserve private receipts
and stop on an uncertain result.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import bob_unknown_lab as lab
from bob_lifecycle import issue_review, doctor_issue_for_original
from bob_recovery_observe import inspect_views
from mcp_testkit import LoopbackMCP, MCPToolError, token_receipt_id
from n2_installed_lifecycle import op, pid, token
from pr178_n2_scoped_lifecycle import instance
from pr191_p2_offline import exact_fixture, closed_history
from pr191_scoped_ack_loss import native_idle, native_names, wait_poststate
from pr191_scoped_update_transport import wait_port
from pr191_scoped_lifecycle_recovery import rows
import uninstall_core as u

BIN = str(u.BINARY)
CTL = u.UNIT.name
ROOT = Path(__file__).resolve().parents[1]
CONFLICT = "idempotency key conflicts with original intent"
REVOKED = "actor credential revoked before dispatch"


def run(argv, *, raw=None, denied=None):
    p = subprocess.run(argv, input=raw, text=True, capture_output=True, timeout=125)
    if denied is not None:
        assert p.returncode != 0 and denied in p.stderr, (argv[1:3], p.returncode, p.stderr)
        return None
    assert p.returncode == 0, (argv[1:3], p.returncode, p.stderr)
    return p.stdout


def stop_controller():
    run(["systemctl", "stop", CTL])
    wait_port(18650,False)


def start_controller():
    run(["systemctl", "start", CTL])
    wait_port(18650,True)


def client_for(receipt, *, mutate=False):
    return LoopbackMCP(token=token(receipt), allow_mutations=mutate, timeout=60)


def native_args(project, actor, box, entry, key, reason):
    return [BIN, entry, "--project", project, "--actor", actor, "--box", box,
            "--action", "box_start", "--key", key, "--reason", reason]


def review(args):
    raw = run(args + ["--plan"])
    value = json.loads(raw)
    assert value["Entry"] == args[1] and value["Version"] == 1
    assert value["Scope"]["BoxUUID"] == args[args.index("--box")+1]
    assert value["KeySHA256"] == lab.sha_text(args[args.index("--key")+1])
    assert value["Reason"] == args[args.index("--reason")+1]
    lab.digest(value["ReviewSHA256"])
    return raw, value


def apply(args, planned, *, denied=None):
    raw, value = planned
    out = run(args + ["--apply", "--approve-local", "--confirm-review-sha256", value["ReviewSHA256"]],
              raw=raw, denied=denied)
    if denied is None:
        result = json.loads(out)
        assert result["verdict"] == "SYNTHETIC_UNKNOWN_RECORDED"
        assert result["review_sha256"] == value["ReviewSHA256"] and result["native_dispatched"] is False
        return result["operation"]
    return None


def cold_read(fn):
    with u.cold_sqlite_copy(u.STATE/"ledger.sqlite") as copy:
        with closing(sqlite3.connect(copy.as_uri()+"?mode=ro", uri=True)) as db:
            return fn(lambda sql, args=(): db.execute(sql,args).fetchall())


def ledger_snapshot(read):
    queries = {
        "operations": "SELECT * FROM operations ORDER BY id",
        "events": "SELECT * FROM operation_events ORDER BY seq",
        "claims": "SELECT * FROM operation_resource_claims ORDER BY operation_id,resource_key",
        "incidents": "SELECT * FROM unknown_incidents ORDER BY operation_id",
        "closures": "SELECT * FROM unknown_closures ORDER BY operation_id",
        "audit": "SELECT * FROM recovery_audit ORDER BY seq",
        "boxes": "SELECT * FROM owned_boxes ORDER BY uuid",
    }
    return {k: read(sql) for k,sql in queries.items()}


def assert_synthetic(read, original, project, actor, box, source, reason, *, retained=True):
    assert read("SELECT layer,actor_id,token_id,action,state,native_operation_id,box_uuid,incarnation,error_class "
                "FROM operations WHERE id=?", (original,)) == [
        (project,actor,actor,"box_start","UNKNOWN","",box,box,"SYNTHETIC_UNKNOWN_NO_DISPATCH")]
    assert read("SELECT source,reason,synthetic FROM unknown_incidents WHERE operation_id=?",(original,)) == [
        (source,reason,1)]
    claim = read("SELECT layer,resource_key FROM operation_resource_claims WHERE operation_id=?",(original,))
    assert len(claim)==1 and claim[0][0]==project and claim[0][1].startswith("box:")
    states = read("SELECT state FROM operation_events WHERE operation_id=? ORDER BY seq",(original,))
    assert states[:4]==[("ADMITTED",),("UNKNOWN",),("UNKNOWN",),("UNKNOWN",)]
    assert all(state in ("ADMITTED","UNKNOWN") for state, in states)
    if retained:
        assert len(states)==4 and not read("SELECT * FROM unknown_closures WHERE operation_id=?",(original,))
    return claim


def assert_retained(client, original, box, source, reason):
    view = client.call("operation_get",{"operation_id":original}).structured
    nav = view["recovery_navigation"]
    assert view["operation"]["operation_id"]==original and view["operation"]["box_uuid"]==box
    assert view["operation"]["state"]=="UNKNOWN" and not view["operation"].get("native_operation_id")
    assert nav["claim_protection"]=="RETAINED"
    assert nav["unknown_incident"]=={"unknown_source":source,"unknown_reason":reason,"synthetic":True}
    activity=client.activity("evidence",operation_id=original)
    assert activity["evidence"]["recovery_navigation"]["unknown_incident"]==nav["unknown_incident"]


def close_cli(project, original, receipt):
    p=subprocess.run([BIN,"doctor","-project",project,"--summary"],capture_output=True,text=True,timeout=60)
    assert p.returncode in (0,1)
    issue=doctor_issue_for_original(json.loads(p.stdout),project,original)
    raw=run([BIN,"recover","--plan","--issue",issue,"-project",project])
    native=issue_review(raw,{"project":project,"issue":issue,"original":original})
    assert native["leaf"]=="LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
    result=json.loads(run([BIN,"recover","--apply","--issue",issue,"-project",project,
                          "--approve-local","--reviewer","pr287-hosted-cli",
                          "--recovery-key","pr287-lab-cli-recovery-"+original,
                          "--confirm-review-sha256",native["review"]],raw=raw))
    recovery=result["recovery"]["operation"]["operation_id"]
    assert result["native_retried"] is False and result["recovery"]["disposition"]=="LOCAL_CLAIM_CLOSED"
    with client_for(receipt) as c:
        observed=inspect_views(project,original,recovery,native,
                    c.call("operation_get",{"operation_id":original}).structured,
                    c.call("operation_get",{"operation_id":recovery}).structured,
                    c.activity("evidence",operation_id=original))
    assert observed["verdict"]=="INDEPENDENT_DURABLE_RECOVERY_VERIFIED",observed
    return recovery


def main(project, receipt, digest):
    assert os.environ.get("N2_EVIDENCE_LANE")=="scoped-unknown-lab"
    work=exact_fixture(project,receipt,digest)
    assert json.loads(run([BIN,"build-info"]))["unknown_lab_enabled"] is True
    assert not rows("SELECT id FROM operations")
    actor=token_receipt_id(receipt)
    source=os.environ["N2_EXACT_HEAD"]
    incus_pid=pid("incus.service")
    evidence=work/"p6-unknown-lab"
    evidence.mkdir(mode=0o700)
    # P6.1b: use the native empty-scope enrollment via the actual BOB adapter.
    stop_controller()
    plan=lab.enroll_plan(ROOT,source,project,actor,evidence/"enrollment")
    assert plan["verdict"]=="PLAN_READY_FOR_EXPLICIT_REVIEW",plan["verdict"]
    enrollment=plan["receipt_sha256"]
    assert lab.apply_plan(evidence/"enrollment",enrollment,approve_local=True)["verdict"]=="DURABLE_LAB_RESULT_RECORDED"
    print("PR287_P6_ENROLLMENT=PASS",flush=True)
    start_controller()
    fixtures={}
    with client_for(receipt,mutate=True) as c:
        for slot in ("a","b","c"):
            f=lab.fixture_create(evidence/"enrollment",enrollment,slot,evidence/("fixture-"+slot),client=c,disposable=True)
            assert f["verdict"]=="FIXTURE_CREATED",f["verdict"]
            fixtures[slot]=f
    a,b,cbox=(fixtures[x]["box"] for x in ("a","b","c"))
    assert len({a,b,cbox})==3
    assert native_names()==["bw-unknown-fixture-a","bw-unknown-fixture-b","bw-unknown-fixture-c"]
    stop_controller()
    wait_poststate(lambda:native_idle(project))
    before_native={slot:instance(project,"bw-unknown-fixture-"+slot) for slot in fixtures}
    assert all(x["status"]=="Stopped" for x in before_native.values())
    cli=native_args(project,actor,a,"lab-unknown-inject","pr287-p6-cli-"+fixtures["a"]["create"],"P6_CLI")
    dev=native_args(project,actor,b,"lab-unknown-developer","pr287-p6-stale-"+fixtures["b"]["create"],"P6_DRIFT")
    stale=review(dev)
    cli_result=apply(cli,review(cli))
    oid_a=cli_result["operation_id"]
    assert cli_result["state"]=="UNKNOWN" and not cli_result.get("native_operation_id")
    cold_read(lambda read: assert_synthetic(read,oid_a,project,actor,a,"USER_CLI","P6_CLI"))
    print("PR287_P6_CLI_INJECTION=PASS",flush=True)

    # A real intervening admission changes the reviewed ledger. Reject
    # the old reviewed request, preserving every observed original row.
    baseline=cold_read(ledger_snapshot)
    apply(dev,stale,denied=CONFLICT)
    assert cold_read(ledger_snapshot)==baseline
    print("PR287_P6_DRIFT_REFUSED=PASS",flush=True)
    injection=lab.injection_plan(evidence/"fixture-b",fixtures["b"]["receipt_sha256"],
                                 "box_start","P6_DEV",evidence/"injection")
    assert injection["verdict"]=="PLAN_READY_FOR_EXPLICIT_REVIEW",injection["verdict"]
    injection_sha=injection["receipt_sha256"]
    applied=lab.apply_plan(evidence/"injection",injection_sha,approve_local=True)
    assert applied["verdict"]=="DURABLE_LAB_RESULT_RECORDED",applied["verdict"]
    oid_b=applied["original"]
    assert oid_a!=oid_b
    cold_read(lambda read: assert_synthetic(read,oid_b,project,actor,b,"DEV_TOOLS","P6_DEV"))
    print("PR287_P6_DEVELOPER_INJECTION=PASS",flush=True)

    # P6.2b needs the pre-closure, still-eligible fixture state. Do these
    # checks before new business work intentionally ends enrollment use.
    baseline=cold_read(ledger_snapshot)
    expires=review(cli)
    start_controller()
    with client_for(receipt) as observer:
        assert_retained(observer,oid_a,a,"USER_CLI","P6_CLI")
        assert_retained(observer,oid_b,b,"DEV_TOOLS","P6_DEV")
    stop_controller()
    assert cold_read(ledger_snapshot)==baseline
    dup=apply(cli,review(cli))
    assert dup["duplicate"] is True and dup["operation_id"]==oid_a and dup["tracking_id"]==cli_result["tracking_id"]
    bound,request,_,_=lab.applied_receipt(evidence/"injection",injection_sha)
    dev_replay=native_args(project,actor,b,"lab-unknown-developer",request["key"],request["reason"])
    dup_b=apply(dev_replay,review(dev_replay))
    assert dup_b["duplicate"] is True and dup_b["operation_id"]==oid_b
    for changed in (cli[:-1]+["P6_CHANGED"], [cli[0],"lab-unknown-developer",*cli[2:]]):
        apply(changed,review(changed),denied=CONFLICT)
    assert cold_read(ledger_snapshot)==baseline
    assert all(instance(project,"bw-unknown-fixture-"+slot)==before_native[slot] for slot in fixtures)
    print("PR287_P6_RESTART_REPLAY=PASS",flush=True)

    # Expire the actual signed review with real wall-clock progression.
    # Never edit the enrollment, database, machine clock or review bytes.
    deadline=expires[1]["IssuedNS"]+120*10**9
    remaining=(deadline-time.time_ns())/1e9
    assert remaining<=120
    if remaining>=0:
        time.sleep(remaining+0.2)
    apply(cli,expires,denied=CONFLICT)
    assert cold_read(ledger_snapshot)==baseline
    print("PR287_P6_EXPIRED_REFUSED=PASS",flush=True)

    start_controller()
    with client_for(receipt,mutate=True) as c:
        for original,box in ((oid_a,a),(oid_b,b)):
            try:
                c.call("box_start",{"box_id":box,"idempotency_key":"pr287-p6-competing-"+original})
            except MCPToolError as err:
                assert err.diagnostic.get("code")=="UNKNOWN_BLOCKER",err.diagnostic
                assert err.diagnostic["next_action"]["operation_id"]==original
            else:
                raise AssertionError("retained original failed to protect its fixture")
        assert_retained(c,oid_a,a,"USER_CLI","P6_CLI")
        assert_retained(c,oid_b,b,"DEV_TOOLS","P6_DEV")
        independent=op(c,"box_start",{"box_id":cbox},"pr287-p6-independent")
        assert independent["box_uuid"]==cbox and independent["native_operation_id"]
        assert instance(project,"bw-unknown-fixture-c")["status"]=="Running"
        op(c,"box_stop",{"box_id":cbox},"pr287-p6-independent-stop")
        assert instance(project,"bw-unknown-fixture-c")["status"]=="Stopped"
        assert_retained(c,oid_a,a,"USER_CLI","P6_CLI")
        assert_retained(c,oid_b,b,"DEV_TOOLS","P6_DEV")
    print("PR287_P6_CONFLICT_ISOLATED=PASS",flush=True)

    # P6.1c: actual BOB chain using the exact injection receipt, explicit
    # local recovery, independent MCP observation and a new native Start.
    rec_a=close_cli(project,oid_a,receipt)
    r=lab.recover_plan(evidence/"injection",injection_sha,evidence/"recovery")
    assert r["verdict"]=="PLAN_READY_FOR_EXPLICIT_REVIEW",r["verdict"]
    rec_sha=r["receipt_sha256"]
    result=lab.recover_apply(evidence/"recovery",rec_sha,evidence/"injection",injection_sha,
                             reviewer="pr287-hosted-bob",approve_local=True)
    assert result["verdict"]=="DURABLE_REVIEW_VERIFIED",result["verdict"]
    rec_b=result["verify"]["recovery_operation"]
    assert len({oid_a,oid_b,rec_a,rec_b})==4
    history_a=closed_history(rows,oid_a,rec_a)
    history_b=closed_history(rows,oid_b,rec_b)
    with client_for(receipt,mutate=True) as c:
        witness=lab.new_work(evidence/"injection",injection_sha,evidence/"recovery",rec_sha,
                             evidence/"new-work",client=c,disposable=True)
        assert witness["verdict"]=="FIXTURE_NEW_WORK_VERIFIED",witness
        assert instance(project,"bw-unknown-fixture-b")["status"]=="Running"
        op(c,"box_stop",{"box_id":b},"pr287-p6-bob-stop")
        op(c,"box_start",{"box_id":a},"pr287-p6-cli-new-work")
        assert instance(project,"bw-unknown-fixture-a")["status"]=="Running"
        op(c,"box_stop",{"box_id":a},"pr287-p6-cli-stop")
    assert closed_history(rows,oid_a,rec_a)==history_a
    assert closed_history(rows,oid_b,rec_b)==history_b
    print("PR287_P6_BOB_RECOVERY_NEW_WORK=PASS",flush=True)

    # Revocation is a separate actual credential change to this exact
    # disposable actor, after the authenticated witnesses are complete.
    run(["runuser","-u","boxweave","--",BIN,"token-revoke","-project",project,"-id",actor])
    stop_controller()
    before=cold_read(ledger_snapshot)
    run(cli+["--plan"],denied=REVOKED)
    assert cold_read(ledger_snapshot)==before
    assert pid("incus.service")==incus_pid
    assert all(instance(project,"bw-unknown-fixture-"+slot)["status"]=="Stopped" for slot in fixtures)
    print("PR287_P6_REVOKED_REFUSED=PASS",flush=True)
    assert len({oid_a,oid_b,rec_a,rec_b,witness["new_operation"]})==5
    print("PR287_P6_LAB_ORIGINALS",oid_a,oid_b,rec_a,rec_b,witness["new_operation"],flush=True)


if __name__=="__main__":
    main(*sys.argv[1:])
