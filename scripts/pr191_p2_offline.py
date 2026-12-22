#!/usr/bin/env python3
"""Exact-candidate offline lifecycle on a fresh disposable hosted N2 VM.

Never run on a developer or operator Host. The existing N2 bootstrap
owns clean-runner checks. No production hook or synthetic Native receipt.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import sqlite3
import subprocess
import sys
import time

import uninstall_core as u
from mcp_testkit import LoopbackMCP
from n2_installed_lifecycle import op, pid, token, tty_run
from pr188_scoped_roundtrip import second_install
from pr191_scoped_ack_loss import native_names, QUARANTINE
from pr178_n2_scoped_lifecycle import acls, instance
from pr191_scoped_lifecycle_recovery import rows
from bob_lifecycle import doctor_issue_for_original, issue_review, normal_drain_review, drain_archive_matches
from bob_recovery_observe import inspect_views


def run(*args):
    return subprocess.check_output(args, text=True, timeout=140).strip()


def plan(project, action="--offline-plan"):
    p = subprocess.run(["sh", "uninstall.sh", action, "--project", project],
                       capture_output=True, text=True, timeout=140)
    try:
        result = json.loads(p.stdout)
    except ValueError:
        result = None
    return p, result


def unchanged(before, *, volatile_shm=False, empty_preview=False):
    after = u.cold_sqlite_files(u.STATE / "ledger.sqlite", volatile_shm=volatile_shm)
    if empty_preview and before.get("-shm") and after.get("-shm"):
        # Independently verify every field except volatile WAL-index bytes.
        # No exemption for file creation, replacement, resize or mode changes.
        if before["-shm"]["sha256"] != after["-shm"]["sha256"]:
            print("N2_EMPTY_PREVIEW_SHM_READ_MARK_CHANGE=OBSERVED", flush=True)
        def comparable(files):
            return {**files, "-shm": {k: v for k, v in files["-shm"].items() if k != "sha256"}}

        assert comparable(before) == comparable(after), "durable SQLite data or SHM identity changed"
    else:
        assert after == before, [k or "database" for k in before if before[k] != after.get(k)]
    assert not any(os.path.lexists(p) for p in (u.AUDIT, u.SCOPED_DRAIN, u.SCOPED_FENCE, u.RETIRED))


def exact_fixture(project, receipt, digest, empty=True):
    assert os.geteuid() == 0 and os.environ.get("GITHUB_ACTIONS") == "true"
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    assert project == "user-" + str(pwd.getpwnam("boxweave").pw_uid)
    assert run("git", "rev-parse", "HEAD") == os.environ["N2_EXACT_HEAD"]
    work = Path(receipt).parent
    assert work.parent == Path("/tmp") and work.name.startswith("bw-n2-installed.")
    assert Path(receipt).name == "actor.receipt" and not Path(receipt).stat().st_mode & 0o077
    for path in (u.BINARY, work / "candidate-a"):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    if empty:
        assert not native_names() and acls() == {QUARANTINE}
    assert not any(os.path.lexists(p) for p in (u.AUDIT, u.SCOPED_DRAIN, u.SCOPED_FENCE, u.RETIRED))
    return work


def seed(project, receipt):
    with LoopbackMCP(token=token(receipt), allow_mutations=True, timeout=60) as c:
        assert c.host_status()["peer_mode"] == "SCOPED_V2"
        box = op(c, "box_create", {"name": "d4-a", "cpu": 1, "memory_mib": 256,
                 "disk_gib": 2, "image": "local:boxweave-ubuntu-24.04",
                 "start": True, "internet": True}, "p2-r3-offline-create")["box_uuid"]
    assert native_names() == ["d4-a"] and instance(project, "d4-a")["config"]["volatile.uuid"] == box
    return box


def stage_original(project, testbin, box):
    staged = run("runuser", "-u", "boxweave", "--", "env",
                 "GITHUB_ACTIONS="+os.environ["GITHUB_ACTIONS"], "RUNNER_ENVIRONMENT="+os.environ["RUNNER_ENVIRONMENT"],
                 "BOXWEAVE_PR177_D4_LAB=disposable-installed-v1", "D4_TEST_PROJECT="+project,
                 "D4_TEST_MODE=SCOPED_POWER", "D4_TEST_PHASE=stage", str(testbin),
                 "-test.run", "^TestPR177D4InstalledCompletedOriginal$", "-test.v", "-test.timeout", "100s")
    original = re.search(r"PR177_D4_COMPLETED_ORIGINAL=([0-9a-f]{32})", staged).group(1)
    assert instance(project, "d4-a")["status"] == "Stopped"
    run("systemctl", "start", u.UNIT.name)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        observed = subprocess.run([str(u.BINARY), "doctor", "-maintenance", "-project", project],
                                  capture_output=True, text=True, timeout=60)
        result = json.loads(observed.stdout)
        matches = [x for x in (result.get("ledger") or {}).get("nonterminal_or_unknown_originals", [])
                   if x["id"] == original]
        if observed.returncode == 0 and result["coverage"] == "BOUNDED_SOURCES_OBSERVED" and matches and matches[0]["state"] == "UNKNOWN":
            assert len(matches) == 1
            assert matches[0]["box_uuid"] == box and matches[0]["native_receipt"] is True
            assert matches[0]["claim_protection"] == "RETAINED" and matches[0]["recorded_claims"] == 1
            break
        time.sleep(1)
    else:
        raise AssertionError("original UNKNOWN and Native receipt not independently observed")
    run("systemctl", "stop", u.UNIT.name)
    return original


def cold_original(db, original):
    with u.cold_sqlite_copy(db) as copied:
        with closing(sqlite3.connect(copied.as_uri()+"?mode=ro", uri=True)) as conn:
            row = conn.execute("SELECT id,tracking_id,action,state,native_operation_id,box_uuid,incarnation "
                               "FROM operations WHERE id=?", (original,)).fetchone()
            claims = conn.execute("SELECT layer,resource_key FROM operation_resource_claims "
                                  "WHERE operation_id=? ORDER BY layer,resource_key", (original,)).fetchall()
            all_ops = conn.execute("SELECT id,action,state,native_operation_id FROM operations ORDER BY id").fetchall()
            return row, claims, all_ops


def lan_retirement_witness(project):
    """Independent kernel/receipt checks around this disposable installed run."""
    record = json.loads((u.SCOPED_JOURNAL / "lan-boundary.json").read_text())
    boundary = record["Boundary"]
    assert boundary["Project"] == project
    owner = boundary["Owner"]
    uplink, = boundary["Uplinks"]
    assert (owner["Group"], uplink["Group"]) == (31415, 31416)
    assert re.fullmatch(r"[0-9a-f]{64}", record["Digest"])
    receipt = Path("/run/boxweave-lan-" + record["Digest"])
    table = "bw_lan_" + hashlib.sha256((project + "\0" + owner["Name"]).encode()).hexdigest()[:16]

    def check(active):
        tables = json.loads(run("/usr/sbin/nft", "-j", "-a", "list", "tables", "inet"))["nftables"]
        assert tables and "metainfo" in tables[0]
        matches = [obj["table"]["handle"] for obj in tables[1:]
                   if obj["table"]["family"] == "inet" and obj["table"]["name"] == table]
        if active:
            handle, = matches
            assert handle > 0 and re.fullmatch(str(handle) + r" [a-f0-9]{64}\n", receipt.read_text())
        else:
            assert not matches and not os.path.lexists(receipt)
        for link in (owner, uplink):
            assert re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", link["Name"]) and link["Name"] not in (".", "..")
            path = Path("/sys/class/net") / link["Name"]
            assert int((path / "netdev_group").read_text()) == (link["Group"] if active else 0)
        if not active:
            print("P2_LAN_TABLE_RECEIPT_MARKERS_REMOVED=PASS", flush=True)

    check(True)
    return check


def verify_complete(project, incus_pid):
    record = u.scoped_audit(project)
    assert record["status"] == "COMPLETE" and record["scoped_plan"]["offline_entry"] is True
    archive, _ = u.scoped_archive_proof(record)
    u.scoped_postcheck(record["scoped_plan"], archive)
    assert not any(os.path.lexists(p) for p in (u.STATE, u.BINARY, u.UNIT, u.SCOPED_JOURNAL,
                                              u.SCOPED_FENCE, u.SCOPED_DRAIN, u.SCOPED_SOCKET))
    assert not native_names() and pid("incus.service") == incus_pid
    return record, archive


def interrupt_prefix(project, receipt, digest):
    exact_fixture(project, receipt, digest, empty=False)
    assert native_names() == ["d4-a"]
    original = u.scoped_offline_progress

    def step(plan, effect=False):
        progress = original(plan, effect)
        if effect and progress["completed"] == 1:
            raise InterruptedError("P2_R3_TEST_VERIFIED_PREFIX")
        return progress

    u.scoped_offline_progress = step
    try:
        u.main(["--offline-full", "--project", project])
    except InterruptedError as exc:
        assert str(exc) == "P2_R3_TEST_VERIFIED_PREFIX"
        record = u.scoped_audit(project)
        assert record["phase"] == "ARCHIVED" and record["status"] == "STARTED"
        return
    raise AssertionError("verified-prefix interruption not reached")


def interrupt_cleanup(project):
    assert os.geteuid() == 0 and os.environ.get("GITHUB_ACTIONS") == "true"
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    assert run("git", "rev-parse", "HEAD") == os.environ["N2_EXACT_HEAD"]
    record = u.scoped_audit(project)
    assert record["phase"] == "ARCHIVED" and record["scoped_plan"].get("offline_archive")
    sync = u.scoped_sync_dir

    def after_sync(path):
        sync(path)
        if not u.UNIT.exists() and u.BINARY.exists():
            current = u.scoped_audit(project)
            if current["phase"] == "CLEANUP_STARTED":
                raise InterruptedError("P2_R3_TEST_POSTNATIVE_CLEANUP")

    u.scoped_sync_dir = after_sync
    try:
        u.main(["--offline-resume", "--project", project])
    except InterruptedError as exc:
        assert str(exc) == "P2_R3_TEST_POSTNATIVE_CLEANUP"
        return
    raise AssertionError("post-native cleanup interruption not reached")


def quiesce_shared_archive_reader(project):
    """Exceptional archive, unlike ordinary drain planning, seals all source bytes."""
    policy = run("incus", "project", "get", project, "restricted.devices.disk.paths")
    if policy != u.LAYOUT_V2_SHARES_DIR + "/views":
        return False
    denied = subprocess.run([str(u.BINARY), "native-scoped-offline-review", "-project", project],
                            capture_output=True, text=True, timeout=140)
    assert denied.returncode != 0 and "SHARES_EXCEPTIONAL_OFFLINE_REQUIRES_LIFECYCLE_STOPPED" in denied.stderr, denied.stderr
    run("systemctl", "stop", u.SCOPED_LIFECYCLE_UNIT.name)
    u.scoped_inactive(u.SCOPED_LIFECYCLE_UNIT.name)
    print("P52_EXCEPTIONAL_ACTIVE_SHARES_READER_REFUSED=PASS", flush=True)
    return True


def exceptional(project, receipt, digest, work, box, check_lan):
    original = stage_original(project, work / "p2-offline-original.test", box)
    shared = quiesce_shared_archive_reader(project)
    marker = None
    marker_proof = None
    if shared:
        generation = Path(u.LAYOUT_V2_SHARES_DIR) / "input" / box
        marker = generation / "p52-exceptional-retained.txt"
        with marker.open("x") as f:
            f.write("operator-owned Shares input\n")
        marker_proof = u.file_fingerprint(marker)
        assert (Path(u.LAYOUT_V2_SHARES_DIR) / "views" / box).is_dir()
    db = u.STATE / "ledger.sqlite"
    before = u.cold_sqlite_files(db)
    witness = cold_original(db, original)
    row, claims, _ = witness
    assert row[2:4] == ("box_stop", "UNKNOWN") and u.VALID_UUID.fullmatch(row[4])
    assert row[5:] == (box, box) and claims == [(project, "box:d4-a")]
    incus_pid = pid("incus.service")
    p, reviewed = plan(project)
    assert p.returncode == 0 and reviewed and reviewed["ready"], (p.stderr, reviewed)
    assert [x["id"] for x in reviewed["offline_archive"]["originals"]] == [original]
    assert [t["uuid"] for t in reviewed["offline_archive"]["targets"]] == [box]
    assert bool(reviewed["offline_archive"]["targets"][0].get("shares")) == shared
    unchanged(before)
    print("P2_R3_SCOPED_OFFLINE_EXACT_UNKNOWN_REVIEW=PASS", flush=True)
    # Exact disposable sentinel, not an operator resource.
    run("incus", "network", "acl", "create", "p2-r3-foreign", "--project", "default")
    foreign = run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default")
    accepted, scoped = plan(project)
    assert accepted.returncode == 0 and scoped and scoped["ready"], (accepted.stderr, scoped)
    assert scoped["offline_archive"]["originals"] == reviewed["offline_archive"]["originals"]
    assert scoped["offline_archive"]["targets"] == reviewed["offline_archive"]["targets"]
    assert run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default") == foreign
    unchanged(before)
    assert cold_original(db, original) == witness and pid("incus.service") == incus_pid
    print("P1_SCOPED_OFFLINE_UNRELATED_ACL_PLAN_NO_EFFECT=PASS", flush=True)
    conflict = "bw-pr203-offline-conflict"
    run("incus", "network", "acl", "create", conflict, "--project", "default")
    conflict_before = run("incus", "query", "/1.0/network-acls/" + conflict + "?project=default")
    try:
        denied, bad = plan(project)
        assert denied.returncode == 2 and bad and not bad["ready"], (denied.stderr, bad)
        assert any("SCOPED_OFFLINE_ARCHIVE_PROOF_UNVERIFIED" in x or "DRAIN_ROOT_ACL_INVENTORY_NOT_EXCLUSIVE" in x
                   for x in bad["blockers"]), bad["blockers"]
        assert run("incus", "query", "/1.0/network-acls/" + conflict + "?project=default") == conflict_before
        assert run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default") == foreign
        unchanged(before)
        assert cold_original(db, original) == witness and pid("incus.service") == incus_pid
        assert instance(project, "d4-a")["config"]["volatile.uuid"] == box
        print("P2_R3_SCOPED_OFFLINE_FOREIGN_REFUSED_NO_EFFECT=PASS", flush=True)
    finally:
        assert run("incus", "query", "/1.0/network-acls/" + conflict + "?project=default") == conflict_before
        run("incus", "network", "acl", "delete", conflict, "--project", "default")
    run("incus", "project", "create", "p2-r3-foreign")
    foreign_project = run("incus", "project", "show", "p2-r3-foreign")
    approval = "REMOVE SCOPED OFFLINE " + project
    tty_run([sys.executable, __file__, "--interrupt-prefix", project, receipt, digest],
            [(("Type " + approval).encode(), approval)])
    record = u.scoped_audit(project)
    archive = Path(record["archive"])
    assert record["phase"] == "ARCHIVED" and u.SCOPED_FENCE.exists()
    assert not native_names()
    if shared:
        assert not os.path.lexists(Path(u.LAYOUT_V2_SHARES_DIR) / "views" / box)
        assert u.file_fingerprint(marker) == marker_proof
        print("P52_EXCEPTIONAL_WITHDRAW_AFTER_NATIVE_ABSENCE=PASS", flush=True)
    assert cold_original(db, original) == witness
    assert u.cold_sqlite_files(db) == before
    p, resume = plan(project, "--offline-resume-plan")
    assert p.returncode == 0 and resume["native_observation"]["completed"] == 1, (p.stderr, resume)
    assert resume["review_sha256"] == record["review_sha256"]
    assert resume == plan(project, "--offline-resume-plan")[1]
    prompt = "RESUME SCOPED OFFLINE " + project
    tty_run([sys.executable, __file__, "--interrupt-cleanup", project],
            [(("Type " + prompt).encode(), prompt)])
    p, cleanup = plan(project, "--offline-resume-plan")
    assert p.returncode == 0 and cleanup["phase"] == "CLEANUP_STARTED"
    assert cleanup["review_sha256"] == record["review_sha256"] and cleanup["archive"] == str(archive)
    assert run("incus", "project", "show", "p2-r3-foreign") == foreign_project
    assert run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default") == foreign
    tty_run(["sh", "uninstall.sh", "--offline-resume", "--project", project],
            [(("Type " + prompt).encode(), prompt)])
    done, final_archive = verify_complete(project, incus_pid)
    check_lan(False)
    assert archive == final_archive
    assert run("incus", "project", "show", "p2-r3-foreign") == foreign_project
    assert run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default") == foreign
    assert done["result"]["business_operations_replayed"] is False
    assert done["result"]["operation_outcome_changed"] is False
    archived_db = archive / "state-ledger.sqlite"
    assert cold_original(archived_db, original) == witness
    for suffix, proof in before.items():
        target = Path(str(archived_db) + suffix)
        assert (hashlib.sha256(target.read_bytes()).hexdigest() == proof["sha256"]) if proof else not target.exists()
    print("P2_R3_SCOPED_OFFLINE_PREFIX_RESUMED=PASS", flush=True)
    print("P2_R3_SCOPED_OFFLINE_ARCHIVED_UNKNOWN_UNCHANGED=PASS", flush=True)
    print("P2_R3_SCOPED_OFFLINE_NATIVE_RETIRED=PASS", flush=True)
    print("P2_R3_SCOPED_OFFLINE_ORIGINAL", original, row[4], row[1], box, flush=True)
    subprocess.run([sys.executable, "scripts/pr188_h2c_purge.py", project], check=True, timeout=360)
    print("P2_R3_SCOPED_OFFLINE_PURGE=PASS", flush=True)
    assert run("incus", "project", "show", "p2-r3-foreign") == foreign_project
    assert run("incus", "query", "/1.0/network-acls/p2-r3-foreign?project=default") == foreign
    print("P1_SCOPED_OFFLINE_UNRELATED_ACL_RETAINED_THROUGH_PURGE=PASS", flush=True)
    print("P2_R3_SCOPED_OFFLINE_FOREIGN_UNCHANGED=PASS", flush=True)
    print("P2_R3_SCOPED_OFFLINE_POSTNATIVE_RESUMED=PASS", flush=True)
    # Only the exact empty and unattached sentinels created by this job.
    run("incus", "network", "acl", "delete", "p2-r3-foreign", "--project", "default")
    run("incus", "project", "delete", "p2-r3-foreign")
    second_install(project, receipt, str(work / "candidate-a"), digest, (box,), incus_pid)
    if shared:
        assert u.file_fingerprint(marker) == marker_proof
        assert not os.path.lexists(Path(u.LAYOUT_V2_SHARES_DIR) / "views" / box)
        print("P52_EXCEPTIONAL_INPUT_RETAINED_THROUGH_REINSTALL=PASS", flush=True)


def decline(project, receipt, digest):
    exact_fixture(project, receipt, digest)
    try:
        u.main(["--offline-full", "--project", project])
    except u.UninstallError as exc:
        assert "OPERATOR_APPROVAL_REQUIRED" in str(exc)
        return
    raise AssertionError("declined offline retirement unexpectedly succeeded")


def missing_ack_review_matches(reviewed, project, original, box):
    """Exceptional archive proof, not settlement or ordinary Drain."""
    if not (isinstance(reviewed, dict) and reviewed.get("ready") is True
            and reviewed.get("blockers") == [] and reviewed.get("offline_entry") is True
            and reviewed.get("snapshot_action") == "offline-full"
            and reviewed.get("mode") == u.SCOPED_MODE and reviewed.get("project") == project
            and reviewed.get("allowlist") == [box]):
        return False
    archive = reviewed.get("offline_archive")
    if not isinstance(archive, dict) or archive.get("project") != project:
        return False
    originals, targets = archive.get("originals"), archive.get("targets")
    if not isinstance(originals, list) or len(originals) != 1 or not isinstance(originals[0], dict):
        return False
    if originals[0] != {"id": original, "action": "box_stop", "state": "UNKNOWN",
                       "box_uuid": box, "incarnation": box, "native_receipt": False,
                       "recorded_claims": 1, "claim_protection": "RETAINED",
                       "retirement_scope": "EXACT_OWNED_LOCAL_MISSING_ACK_ORIGINAL"}:
        return False
    if not isinstance(targets, list) or len(targets) != 1 or not isinstance(targets[0], dict):
        return False
    target = targets[0]
    return (target.get("uuid") == box and target.get("name") == "bw-s2-p1-stop-110p"
            and all(u.VALID_SHA.fullmatch(target.get(k) or "") for k in ("acl_sha256", "instance_sha256"))
            and all(u.VALID_SHA.fullmatch(archive.get(k) or "") for k in ("ledger_sha256", "review_sha256")))


def closed_history(read, original, recovery):
    """Complete immutable rows, not just counts or the original status."""
    result = {
        "original": read("SELECT * FROM operations WHERE id=?", (original,)),
        "recovery": read("SELECT * FROM operations WHERE id=?", (recovery,)),
        "events": read("SELECT * FROM operation_events WHERE operation_id IN (?,?) ORDER BY seq",
                       (original, recovery)),
        "claims": read("SELECT * FROM operation_resource_claims WHERE operation_id IN (?,?) ORDER BY operation_id,resource_key",
                       (original, recovery)),
        "audits": read("SELECT * FROM recovery_audit WHERE operation_id IN (?,?) ORDER BY seq",
                       (original, recovery)),
        "incident": read("SELECT * FROM unknown_incidents WHERE operation_id=?", (original,)),
        "closure": read("SELECT * FROM unknown_closures WHERE operation_id=?", (original,)),
    }
    assert all(result.values())
    assert all(len(result[k]) == 1 for k in ("original", "recovery", "claims", "incident", "closure"))
    return result


def closed_drain_matches(value, box, original):
    """Require only the exact typed closed history and two fresh effects."""
    if not isinstance(value, dict) or not isinstance(value.get("capture"), dict):
        return False
    scope = value["capture"].get("scope")
    if not isinstance(scope, dict):
        return False
    boxes, history = scope.get("boxes"), scope.get("reviewed_updates")
    return (isinstance(boxes, list) and len(boxes) == 1
            and isinstance(boxes[0], dict) and boxes[0].get("uuid") == box and boxes[0].get("incarnation") == box
            and boxes[0].get("create_proof") is True and boxes[0].get("binding_state") == "PINNED"
            and scope.get("power") == {box: "Stopped"}
            and scope.get("peers") == [] and scope.get("forwards") == []
            and isinstance(history, list) and len(history) == 1
            and isinstance(history[0], dict) and history[0].get("id") == original and history[0].get("box_uuid") == box
            and history[0].get("typed_local") is True
            and isinstance(history[0].get("proof"), str)
            and u.VALID_SHA.fullmatch(history[0]["proof"]) is not None
            and value.get("steps") == [{"action": "box_stop", "box": box},
                                       {"action": "box_delete", "box": box}])


def reviewed_closed_drain(project, receipt, digest, original, box, native_before, incus_pid):
    """Continue the existing authorized hosted Stop ACK fixture, not an operator Host."""
    exact_fixture(project, receipt, digest, empty=False)
    name = "bw-s2-p1-stop-110p"
    assert native_names() == [name]
    # No new credential, fault hook, native operation ID or reissue of the
    # lost Stop. The existing hosted fixture has a genuine missing ACK.
    def original_preimage(read):
        return (
            read("SELECT id,tracking_id,action,state,native_operation_id,box_uuid,incarnation,error_class "
                 "FROM operations WHERE id=?", (original,)),
            read("SELECT * FROM unknown_incidents WHERE operation_id=?", (original,)),
            read("SELECT * FROM operation_events WHERE operation_id=? ORDER BY seq", (original,)),
        )
    with u.cold_sqlite_copy(u.STATE/"ledger.sqlite") as copied:
        with closing(sqlite3.connect(copied.as_uri()+"?mode=ro", uri=True)) as conn:
            prior, incident, prefix = original_preimage(lambda sql, params: conn.execute(sql, params).fetchall())
    assert len(prior) == 1 and prior[0][2:7] == ("box_stop", "UNKNOWN", "", box, box)
    assert len(incident) == 1
    run("systemctl", "start", u.UNIT.name)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        doctor = subprocess.run([str(u.BINARY), "doctor", "-project", project, "--summary"],
                                capture_output=True, text=True, timeout=60)
        try:
            assert doctor.returncode in (0, 1)
            issue = doctor_issue_for_original(json.loads(doctor.stdout), project, original)
            break
        except (ValueError, AssertionError):
            time.sleep(1)
    else:
        raise AssertionError("exact retained original unavailable in scoped Doctor")
    raw = run(str(u.BINARY), "recover", "--plan", "--issue", issue, "-project", project)
    review = issue_review(raw, {"project": project, "issue": issue, "original": original})
    assert review["leaf"] == "LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY"
    result = subprocess.run([str(u.BINARY), "recover", "--apply", "--issue", issue, "-project", project,
                             "--approve-local", "--reviewer", "pr287-hosted-stop-ack",
                             "--recovery-key", "pr287-p4-closed-history-" + original,
                             "--confirm-review-sha256", review["review"]],
                            input=raw, text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr
    applied = json.loads(result.stdout)
    rec = applied["recovery"]
    recovery = rec["operation"]["operation_id"]
    assert (applied["review_sha256"] == review["review"] and applied["native_retried"] is False
            and rec["disposition"] == "LOCAL_CLAIM_CLOSED" and rec["original_operation_id"] == original
            and recovery != original and rec["operation"]["state"] == "SUCCEEDED"
            and applied["postcheck"]["state"] == "DURABLE_ORIGINAL_POSTSTATE_VERIFIED"
            and applied["postcheck"]["original_state"] == "UNKNOWN"
            and applied["postcheck"]["original_protection"] == "REVIEWED_RELEASED")
    with LoopbackMCP(token=token(receipt), timeout=60) as client:
        observed = inspect_views(project, original, recovery, review,
                                 client.call("operation_get", {"operation_id": original}).structured,
                                 client.call("operation_get", {"operation_id": recovery}).structured,
                                 client.activity("evidence", operation_id=original))
        assert observed["verdict"] == "INDEPENDENT_DURABLE_RECOVERY_VERIFIED", observed
    assert rows("SELECT id,tracking_id,action,state,native_operation_id,box_uuid,incarnation,error_class "
                "FROM operations WHERE id=?", (original,)) == prior
    assert rows("SELECT * FROM unknown_incidents WHERE operation_id=?", (original,)) == incident
    assert rows("SELECT * FROM operation_events WHERE operation_id=? ORDER BY seq", (original,))[:len(prefix)] == prefix
    current = instance(project, name)
    assert current["status"] == "Stopped" and current["config"] == native_before["config"]
    assert current["expanded_devices"] == native_before["expanded_devices"]
    assert pid("incus.service") == incus_pid
    witness = closed_history(rows, original, recovery)
    print("PR287_P4_TYPED_LOCAL_CLOSURE_NO_REPLAY=PASS", flush=True)

    # P6 genuine missing-ACK original: after local claim closure, perform
    # new business work on the same incarnation with distinct stable keys.
    # The original and its recovery must remain byte-for-byte durable.
    prior_ids = {r[0] for r in rows("SELECT id FROM operations")}
    with LoopbackMCP(token=token(receipt), allow_mutations=True, timeout=60) as client:
        start = op(client, "box_start", {"box_id": box}, "pr287-p6-new-start-"+original)
        assert start["box_uuid"] == box and start["native_operation_id"]
        assert instance(project, name)["status"] == "Running"
        execute = op(client, "box_exec", {"box_id": box, "argv": ["/bin/echo", "pr287-p6-new-work"]},
                     "pr287-p6-new-exec-"+original)
        out = client.call("operation_output_get", {"operation_id": execute["operation_id"],
                                                   "stream": "stdout", "format": "text"}).structured
        assert execute["box_uuid"] == box and execute["native_operation_id"]
        assert out["exit_code"] == 0 and out["text"] == "pr287-p6-new-work\n"
        stop = op(client, "box_stop", {"box_id": box}, "pr287-p6-new-stop-"+original)
        assert stop["box_uuid"] == box and stop["native_operation_id"]
        fresh = [start["operation_id"], execute["operation_id"], stop["operation_id"]]
        assert len(set(fresh)) == 3 and not set(fresh) & prior_ids
        assert instance(project, name)["status"] == "Stopped"
        assert instance(project, name)["config"]["volatile.uuid"] == box
        assert closed_history(rows, original, recovery) == witness
        observed = inspect_views(project, original, recovery, review,
                                 client.call("operation_get", {"operation_id": original}).structured,
                                 client.call("operation_get", {"operation_id": recovery}).structured,
                                 client.activity("evidence", operation_id=original))
        assert observed["verdict"] == "INDEPENDENT_DURABLE_RECOVERY_VERIFIED", observed
        assert observed["expected_original_state"] == "UNKNOWN"
        assert observed["expected_claim_protection"] == "REVIEWED_RELEASED"
    assert {r[0] for r in rows("SELECT id FROM operations")} == prior_ids | set(fresh)
    assert pid("incus.service") == incus_pid
    print("PR287_P6_REAL_CLOSED_HISTORY_NEW_WORK=PASS", flush=True)
    print("PR287_P6_REAL_NEW_WORK_ORIGINAL", original, recovery, box, *fresh, flush=True)
    all_before = rows("SELECT id,action,state,native_operation_id,tracking_id FROM operations ORDER BY id")

    p = subprocess.run(["sh", "uninstall.sh", "--scoped", "--plan", "--project", project],
                       capture_output=True, text=True, timeout=140)
    assert p.returncode == 0, (p.stderr, p.stdout)
    reviewed = json.loads(p.stdout)
    native = normal_drain_review(reviewed, project, digest)
    assert closed_drain_matches(reviewed, box, original)
    assert closed_history(rows, original, recovery) == witness
    # Keep the exact reviewed original and distinct Drain admission set.
    approved = subprocess.run(["sh", "uninstall.sh", "--scoped", "--full", "--project", project,
                               "--approve-local", "--confirm-host-sha256", native["host"],
                               "--confirm-review-sha256", native["review"],
                               "--expect-snapshot-sha256", native["snapshot"]],
                              capture_output=True, text=True, timeout=300)
    assert approved.returncode == 0, (approved.stderr, approved.stdout)
    done = u.scoped_audit(project)
    assert done["status"] == "COMPLETE" and done["result"]["outcome"] == "COMPLETE"
    archive, _ = u.scoped_archive_proof(done)
    assert drain_archive_matches(archive, done["result"], native,
                                 {"project": project, "binary": {"sha256": digest}})
    u.scoped_postcheck(done["scoped_plan"], archive)
    assert not native_names() and pid("incus.service") == incus_pid
    assert not any(os.path.lexists(path) for path in (u.BINARY, u.STATE, u.UNIT, u.SCOPED_FENCE, u.SCOPED_DRAIN))
    drain = json.loads((archive/"drain-receipt.json").read_text())
    ids = [x["id"] for x in drain["completed"]]
    assert len(ids) == len(set(ids)) == 2 and not set(ids) & {original, recovery}
    # Read only a private copy; preserve the actual archive and its hashes.
    with u.cold_sqlite_copy(archive/"state-ledger.sqlite") as copied:
        with closing(sqlite3.connect(copied.as_uri()+"?mode=ro", uri=True)) as conn:
            def read(sql, params=()):
                return conn.execute(sql, params).fetchall()
            assert read("PRAGMA integrity_check") == [("ok",)]
            assert read("PRAGMA foreign_key_check") == []
            assert read("SELECT version FROM schema_version") == [(10,)]
            assert closed_history(read, original, recovery) == witness
            assert read("SELECT id FROM operations WHERE state='UNKNOWN'") == [(original,)]
            assert read("SELECT uuid,incarnation,state,deleted_by_operation_id FROM owned_boxes WHERE uuid=?",
                        (box,)) == [(box, box, "DELETED", ids[1])]
            all_after = read("SELECT id,action,state,native_operation_id,tracking_id FROM operations ORDER BY id")
            assert [x for x in all_after if x[0] not in ids] == all_before
            for oid, action in zip(ids, ("box_stop", "box_delete")):
                assert read("SELECT action,state,box_uuid,incarnation FROM operations WHERE id=?", (oid,)) == [
                    (action, "SUCCEEDED", box, box)]
    u.scoped_archive_proof(done)
    print("PR287_P4_REVIEWED_CLOSED_HISTORY_DRAIN_COMPLETE=PASS", flush=True)
    print("PR287_P4_REVIEWED_CLOSED_HISTORY_ARCHIVE_EXACT=PASS", flush=True)
    print("PR287_P4_CLOSED_HISTORY_ORIGINAL", original, recovery, box, *ids, flush=True)
    # Do not purge this fixture: existing independent hosted lanes already
    # exercise the exact Purge contract. Preserve this archive until VM teardown.


def missing_ack(project, receipt, digest):
    exact_fixture(project, receipt, digest, empty=False)
    name = "bw-s2-p1-stop-110p"
    assert native_names() == [name]
    controller_pid = pid(u.UNIT.name)
    incus_pid = pid("incus.service")
    denied = subprocess.run(["sh", "uninstall.sh", "--scoped", "--plan", "--project", project],
                            capture_output=True, text=True, timeout=140)
    ordinary = json.loads(denied.stdout)
    assert denied.returncode == 2 and ordinary["mode"] == u.DRAIN_MODE and ordinary["ready"] is False
    assert any(x.startswith("ORIGINAL_UNKNOWN:") or x == "DRAIN_UNSETTLED_ORIGINALS"
               or x.startswith("DRAIN_OPERATION_UNKNOWN:") for x in ordinary["blockers"]), ordinary["blockers"]
    assert pid(u.UNIT.name) == controller_pid and pid("incus.service") == incus_pid
    assert not any(os.path.lexists(p) for p in (u.AUDIT, u.SCOPED_DRAIN, u.SCOPED_FENCE, u.RETIRED))
    print("P2_R3_SCOPED_NORMAL_DRAIN_MISSING_ACK_REFUSED=PASS", flush=True)
    run("systemctl", "stop", u.UNIT.name)
    quiesce_shared_archive_reader(project)
    db = u.STATE / "ledger.sqlite"
    before = u.cold_sqlite_files(db)
    with u.cold_sqlite_copy(db) as copied:
        with closing(sqlite3.connect(copied.as_uri()+"?mode=ro", uri=True)) as conn:
            originals = conn.execute("SELECT id,box_uuid,native_operation_id FROM operations "
                                     "WHERE state='UNKNOWN' AND action='box_stop'").fetchall()
    assert len(originals) == 1 and originals[0][2] == ""
    original, box, _ = originals[0]
    witness = cold_original(db, original)
    assert witness[0][3:] == ("UNKNOWN", "", box, box)
    assert witness[1] == [(project, "box:" + name)]
    native_before = instance(project, name)
    assert native_before["status"] == "Stopped" and native_before["config"]["volatile.uuid"] == box
    p, reviewed = plan(project)
    assert p.returncode == 0 and missing_ack_review_matches(reviewed, project, original, box), (p.stderr, reviewed)
    unchanged(before)
    assert cold_original(db, original) == witness
    assert instance(project, name) == native_before and pid("incus.service") == incus_pid
    print("P2_R3_SCOPED_OFFLINE_MISSING_ACK_EXACT_REVIEW_NO_EFFECT=PASS", flush=True)
    reviewed_closed_drain(project, receipt, digest, original, box, native_before, incus_pid)


def main(project, receipt, digest, mode):
    work = exact_fixture(project, receipt, digest)
    assert mode in ("empty", "settled", "original")
    check_lan = lan_retirement_witness(project)
    active_pid = pid(u.UNIT.name)
    denied, _ = plan(project)
    assert denied.returncode == 1 and "owned service not proven inactive: " + u.UNIT.name in denied.stderr
    assert pid(u.UNIT.name) == active_pid and not native_names()
    assert not any(os.path.lexists(p) for p in (u.AUDIT, u.SCOPED_DRAIN, u.SCOPED_FENCE, u.RETIRED))
    print("P2_R3_SCOPED_OFFLINE_ACTIVE_REFUSED=PASS", flush=True)
    box = seed(project, receipt) if mode != "empty" else None
    run("systemctl", "stop", u.UNIT.name)
    if mode == "original":
        exceptional(project, receipt, digest, work, box, check_lan)
        return
    # Settled offline drain keeps the Root lifecycle observer active.
    # Its query-only SQLite reads may rebuild SHM, not durable data.
    volatile_shm = mode == "settled"
    before = u.cold_sqlite_files(u.STATE / "ledger.sqlite", volatile_shm=volatile_shm)
    incus_pid = pid("incus.service")
    p, reviewed = plan(project)
    assert p.returncode == 0 and reviewed["ready"] and reviewed["offline_entry"] is True, (p.stderr, reviewed)
    assert reviewed["mode"] == (u.SCOPED_MODE if mode == "empty" else u.DRAIN_MODE)
    unchanged(before, volatile_shm=volatile_shm, empty_preview=mode == "empty")
    approval = "REMOVE SCOPED OFFLINE " + project
    if mode == "empty":
        tty_run([sys.executable, __file__, "--decline", project, receipt, digest],
                [(("Type " + approval).encode(), "DECLINE")])
        unchanged(before, empty_preview=True)
        print("P2_R3_SCOPED_OFFLINE_DECLINED_NO_EFFECT=PASS", flush=True)
    else:
        assert [x["action"] for x in reviewed["steps"]] == ["box_stop", "box_delete"]
        assert {x["box"] for x in reviewed["steps"]} == {box}
    tty_run(["sh", "uninstall.sh", "--offline-full", "--project", project],
            [(("Type " + approval).encode(), approval)])
    record, archive = verify_complete(project, incus_pid)
    check_lan(False)
    if mode == "settled":
        drain = u.read_json(archive / "drain-receipt.json")
        assert drain["phase"] == "DRAINED" and drain["index"] == len(drain["steps"]) == 2
        assert len({x["id"] for x in drain["completed"]}) == 2
    print("P2_R3_SCOPED_OFFLINE_" + mode.upper() + "_COMPLETE=PASS", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--interrupt-prefix":
        interrupt_prefix(*sys.argv[2:])
    elif sys.argv[1] == "--interrupt-cleanup":
        interrupt_cleanup(*sys.argv[2:])
    elif sys.argv[1] == "--decline":
        decline(*sys.argv[2:])
    elif sys.argv[1] == "--missing-ack":
        missing_ack(*sys.argv[2:])
    else:
        main(*sys.argv[1:])
