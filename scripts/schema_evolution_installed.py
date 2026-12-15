"""Independent installed migration scenario, only on the guarded hosted VM."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
from contextlib import closing
import subprocess
import sys
import tempfile
import time

from mcp_testkit import LoopbackMCP, MCPToolError, token_from_receipt
from install_core import HISTORICAL_PREPARATION, decode_forward_admission, DOWNGRADE_COORDINATOR, DOWNGRADE_HANDOFF
from layout_v1_rejection import verify_legacy_refusal
from install_core import LAYOUT_V2_FORWARD_FENCE, LAYOUT_V2_FORWARD_CANDIDATE, LAYOUT_V2_LEDGER

INSTALLED = Path("/usr/local/bin/boxweave")
FENCE = Path("/var/lib/boxweave-forward-upgrade-v1.json")
STAGED = Path("/var/lib/boxweave-forward-candidate-v1")
LEDGER = Path("/var/lib/boxweave/ledger.sqlite")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(args, timeout=240):
    return subprocess.check_output([str(a) for a in args], text=True, timeout=timeout)


def call_op(client, action, args, key):
    result = client.call(action, dict(args, idempotency_key="schema-evolution-" + key)).structured
    original = client.poll_operation(result["operation_id"], seconds=180)
    assert original["state"] == "SUCCEEDED", (action, original["state"])
    return original


def receipt_identity(receipt):
    return tuple(receipt.get(k) for k in ("operation_id", "tracking_id", "native_operation_id", "state"))


def guest_output(client, original, expected):
    value = client.call("operation_output_get", {
        "operation_id": original["operation_id"], "stream": "stdout", "format": "base64",
    }).structured
    assert value["exit_code"] == 0 and value["command_success"] is True
    assert base64.b64decode(value["content_base64"], validate=True) == expected


def peer_policy_history(project, root=Path("/var/lib/boxweave/scoped")):
    """Independent read-only Root wire and chain witness on the disposable VM."""
    history = []
    for sequence, path in enumerate(sorted(root.glob("policy-*.json")), 1):
        assert path.name == f"policy-{sequence:08d}.json"
        st = path.lstat()
        assert stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600
        assert st.st_uid == 0 and st.st_nlink == 1
        wire = path.read_bytes()
        value = json.loads(wire)
        assert wire.endswith(b"\n")
        assert value["Schema"] == 2 and value["Sequence"] == sequence
        assert value["Project"] == project
        chain = hashlib.sha256(b'"scoped-peer-boot-policy-v2"\n' + wire).hexdigest()
        if history:
            assert value["PreviousSHA256"] == history[-1][2]
        history.append((st.st_ino, wire, chain))
    return history


def peer_transition(client, project, source, target, allow, key, previous):
    original = call_op(client, "box_peer_set", {
        "source_box_id": source, "target_box_id": target, "allow": allow,
    }, key)
    history = peer_policy_history(project)
    assert len(history) == len(previous) + 1 and history[:-1] == previous
    value = json.loads(history[-1][1])
    assert value["OriginalID"] == original["operation_id"]
    assert value["SourceUUID"] == source and value["TargetUUID"] == target and value["Allow"] is allow
    with closing(sqlite3.connect(LEDGER.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT status, desired FROM peer_grants WHERE source_uuid=? AND target_uuid=?",
                         (source, target)).fetchall()
        assert row == [("CONFIRMED", 1) if allow else ("REVOKED", 0)]
    return original, history


def review(candidate, sha, project, downgrade=False):
    coordinator = INSTALLED if downgrade else candidate
    args = [coordinator, "upgrade-plan", "-project", project, "-source-binary", candidate, "-expect-sha256", sha]
    if downgrade:
        args.append("-allow-schema-downgrade")
    p = subprocess.run([str(x) for x in args], text=True, capture_output=True, timeout=180)
    if not p.stdout.strip():
        raise RuntimeError("upgrade plan unavailable: " + p.stderr[:1000])
    value = json.loads(p.stdout)
    assert value["target"]["sha256"] == sha and value["project"] == project
    assert re.fullmatch("[a-f0-9]{64}", value["review_sha256"])
    if p.returncode and value.get("blockers") != [HISTORICAL_PREPARATION]:
        raise RuntimeError("upgrade refused: " + str(value.get("blockers")))
    return value


def wrapper_host_digest(output):
    matches = re.findall(r"^host_machine_id_sha256=([a-f0-9]{64})$", output, re.MULTILINE)
    assert len(matches) == 1, "wrapper host binding unavailable"
    return matches[0]


def wrapped_upgrade(candidate, sha, project, planned, wrapper="install.sh", downgrade=False):
    assert planned["ready"] and not planned["blockers"]
    direction = "--downgrade" if downgrade else "--upgrade"
    preview = command(["sh", wrapper, direction, "--plan", "--project", project,
                       "--local-binary", candidate, "--sha256", sha])
    assert "upgrade_review_sha256=" + planned["review_sha256"] in preview.splitlines()
    host = wrapper_host_digest(preview)
    print(command(["sh", wrapper, direction, "--apply", "--project", project,
                   "--local-binary", candidate, "--sha256", sha,
                   "--confirm-host-sha256", host,
                   "--upgrade-review-sha256", planned["review_sha256"]], timeout=360))


def interrupt_same_schema_downgrade(candidate, sha, project, planned, folder, wrapper):
    # Exercise the real newer coordinator across an interruption after the
    # older exact target has been installed but before fence release.
    preview = command(["sh", wrapper, "--downgrade", "--plan", "--project", project,
                       "--local-binary", candidate, "--sha256", sha])
    assert "upgrade_review_sha256=" + planned["review_sha256"] in preview.splitlines()
    host = wrapper_host_digest(preview)
    args = [INSTALLED, "upgrade-apply", "-project", project, "-source-binary", candidate,
            "-expect-sha256", sha, "-allow-schema-downgrade",
            "-upgrade-review-sha256", planned["review_sha256"], "-approve-local"]
    with (folder / "downgrade-interrupted.log").open("w") as output:
        proc = subprocess.Popen([str(x) for x in args], stdout=output, stderr=output)
        try:
            deadline = time.monotonic() + 120
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    h, _ = decode_forward_admission(json.loads(FENCE.read_bytes()))
                except FileNotFoundError:
                    time.sleep(0.005)
                    continue
                assert h["review_sha256"] == planned["review_sha256"]
                if h["phase"] == "STARTING":
                    proc.kill()
                    assert proc.wait(timeout=30) == -signal.SIGKILL
                    break
                time.sleep(0.005)
            else:
                raise AssertionError("durable reverse STARTING cut not observed")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=30)
    assert digest(INSTALLED) == sha
    assert digest(DOWNGRADE_COORDINATOR) == planned["source"]["sha256"]
    assert digest(STAGED) == sha
    original_wire = FENCE.read_bytes()
    refused = subprocess.run([str(INSTALLED), "upgrade-status", "-project", project],
                             text=True, capture_output=True, timeout=60)
    assert refused.returncode != 0 and "UPGRADE_EXACT_COORDINATOR_REQUIRED" in refused.stderr
    status = command(["sh", wrapper, "--upgrade-status", "--project", project])
    assert wrapper_host_digest(status) == host
    observed = [json.loads(line) for line in status.splitlines() if line.startswith("{")][-1]
    assert observed["phase"] == "STARTING" and observed["review"] == planned
    assert FENCE.read_bytes() == original_wire
    print(command(["sh", wrapper, "--upgrade-resume", "--project", project,
                   "--confirm-host-sha256", host,
                   "--upgrade-review-sha256", planned["review_sha256"]], timeout=360))
    assert not FENCE.exists() and not STAGED.exists() and not DOWNGRADE_COORDINATOR.exists()
    print("E3A_INSTALLED_REVERSE_RESUME=PASS", os.environ["SCHEMA_SOURCE"], os.environ["SCHEMA_HEAD"], flush=True)


def interrupt_migration(candidate, sha, project, planned, folder, wrapper="install.sh"):
    # External process cut on the actual published durable MIGRATING phase.
    # No test hook, receipt edit, service override or synthetic acknowledgement.
    assert planned["ready"] and not planned["blockers"] and not FENCE.exists() and not STAGED.exists()
    args = [candidate, "upgrade-apply", "-project", project, "-source-binary", candidate,
            "-expect-sha256", sha, "-upgrade-review-sha256", planned["review_sha256"], "-approve-local"]
    with (folder / "interrupted.log").open("w") as output:
        proc = subprocess.Popen([str(x) for x in args], stdout=output, stderr=output)
        deadline = time.monotonic() + 180
        observed = False
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                original = json.loads(decode_forward_admission(json.loads(FENCE.read_bytes()))[1])
            except FileNotFoundError:
                time.sleep(0.005)
                continue
            assert original["review"]["review_sha256"] == planned["review_sha256"]
            if original["phase"] == "MIGRATING":
                proc.send_signal(signal.SIGKILL)
                observed = True
                break
            time.sleep(0.005)
        # If the cut was missed, report incomplete evidence, not a fake crash.
        if not observed:
            proc.wait(timeout=180)
            raise RuntimeError("durable MIGRATING cut not observed; inspect original, do not replay")
        assert proc.wait(timeout=30) == -signal.SIGKILL
    original = json.loads(decode_forward_admission(json.loads(FENCE.read_bytes()))[1])
    assert original["review"]["review_sha256"] == planned["review_sha256"]
    assert original["phase"] in ("MIGRATING", "ACTIVATING", "STARTING", "COMPLETE")
    print("E3A_INSTALLED_REAL_COORDINATOR_CUT", original["phase"], flush=True)
    status = command(["sh", wrapper, "--upgrade-status", "--project", project])
    host = wrapper_host_digest(status)
    print(status)
    print(command(["sh", wrapper, "--upgrade-resume", "--project", project,
                   "--confirm-host-sha256", host,
                   "--upgrade-review-sha256", planned["review_sha256"]], timeout=360))


def verify(client, project, version, schema, box_id, original, create_args, native_pid):
    status = client.host_status()
    assert status["schema_version"] == schema and status["version"] == version
    assert status["ready"] and status["mcp_ready"] and status["native"]["project"] == project
    actual = client.call("box_get", {"box_id": box_id}).structured["box"]
    assert actual["box_id"] == box_id and actual["native_state"] == "Running"
    assert receipt_identity(client.operation_get(original["operation_id"])) == receipt_identity(original)
    duplicate = client.call("box_create", dict(create_args, idempotency_key="schema-evolution-create")).structured
    assert duplicate["operation_id"] == original["operation_id"]
    assert pid(project, actual["name"]) == native_pid
    print("E3A_INSTALLED_MCP_CONTINUITY", version, schema, flush=True)


def pid(project, name):
    data = json.loads(command(["incus", "list", "--project", project, "--format", "json"]))
    matched = [x for x in data if x["name"] == name]
    assert len(matched) == 1 and matched[0]["state"]["pid"] > 0
    return matched[0]["state"]["pid"]


def verify_native_labels(client, project, source_id, source_name, source_pid):
    """Real normal candidate proof; no SQL label fixture or native mock."""
    prefix = "user."

    def step(step_name, tool, **args):
        return call_op(client, tool, args, "labels-" + step_name)

    def actual(box_id, name, expected):
        box = client.call("box_get", {"box_id": box_id}).structured["box"]
        assert box["box_id"] == box_id and box["name"] == name
        assert box["user_metadata"] == expected and not box.get("user_metadata_coverage")
        raw = json.loads(command(["incus", "query", "/1.0/instances/" + name + "?project=" + project]))
        assert raw["config"]["volatile.uuid"] == box_id
        local = {key[len(prefix):]: value for key, value in raw["config"].items()
                 if key.startswith(prefix) and not key.startswith("user.boxweave.")
                 and key not in ("user.network-config", "user.user-data", "user.vendor-data", "user.meta-data", "user.boxweave")}
        assert local == expected
        return raw

    def created_id(receipt):
        return receipt.get("box_uuid") or receipt["box_id"]

    def refused(tool, args):
        try:
            client.call(tool, args)
        except MCPToolError:
            return
        raise AssertionError("invalid label request accepted: " + tool)

    actual(source_id, source_name, {})
    args = {"box_id": source_id, "user_metadata": {"set": {"topic": "ci.v1", "old": "drop", "project": "BW"}},
            "idempotency_key": "schema-evolution-labels-live-update"}
    first = client.call("box_update", args).structured
    original = client.poll_operation(first["operation_id"], seconds=180)
    assert original["state"] == "SUCCEEDED"
    before = actual(source_id, source_name, {"topic": "ci.v1", "old": "drop", "project": "BW"})
    assert pid(project, source_name) == source_pid
    assert client.call("box_update", args).structured["operation_id"] == original["operation_id"]
    refused("box_update", dict(args, user_metadata={"set": {"topic": "different"}}))
    step("patch", "box_update", box_id=source_id,
         user_metadata={"set": {"topic": "ci.v1", "note": "空 格"}, "remove": ["old"]})
    expected = {"topic": "ci.v1", "project": "BW", "note": "空 格"}
    after = actual(source_id, source_name, expected)
    assert pid(project, source_name) == source_pid
    assert all(after["config"].get(key) == before["config"].get(key)
               for key in ("volatile.uuid", "user.boxweave.create_operation", "limits.cpu", "limits.memory"))
    refused("box_update", {"box_id": source_id, "user_metadata": {"set": {"bad key": "v"}},
                           "idempotency_key": "schema-evolution-labels-invalid"})
    for key in ("boxweave.create_operation", "boxweave.gpu", "user-data", "vendor-data", "network-config"):
        refused("box_update", {"box_id": source_id, "user_metadata": {"set": {key: "forbidden"}},
                               "idempotency_key": "schema-evolution-reserved-" + key})
    actual(source_id, source_name, expected)

    options = {"cpu": 1, "memory_mib": 256, "disk_gib": 2, "internet": False, "start": False}
    other_name = "schema-labels-other"
    other = created_id(step("create", "box_create", name=other_name, user_metadata={"topic": "ciXv1"}, **options))
    actual(other, other_name, {"topic": "ciXv1"})
    cursor = ""
    matched = []
    scanned = 0
    for _ in range(3):
        query = {"user_metadata_filter": {"topic": "ci.v1", "project": ""}, "limit": 1}
        if cursor:
            query["cursor"] = cursor
        page = client.call("box_list", query).structured
        matched.extend(b["box_id"] for b in page["boxes"])
        scanned += page["scanned"]
        cursor = page.get("next_cursor", "")
        if not cursor:
            break
        refused("box_list", {"user_metadata_filter": {"topic": "ciXv1"}, "cursor": cursor})
    assert not cursor and scanned == 2 and matched == [source_id]

    # Product Clone and Import project root files through a private Image;
    # they are not native config Copy. Initial labels are explicit.
    step("stop", "box_stop", box_id=source_id)
    snapshot = step("snapshot", "box_snapshot_apply", action="create", box_id=source_id)["snapshot_id"]
    step("after-snapshot", "box_update", box_id=source_id, user_metadata={"set": {"topic": "after"}})
    expected["topic"] = "after"
    step("restore", "box_snapshot_apply", action="restore", box_id=source_id, snapshot_id=snapshot)
    actual(source_id, source_name, expected)
    step("snapshot-delete", "box_snapshot_apply", action="delete", box_id=source_id, snapshot_id=snapshot)
    clone_name = "schema-labels-clone"
    clone = step("clone", "box_clone", source_box_id=source_id, name=clone_name,
                 user_metadata={"origin": "explicit"}, **options)
    clone_id = created_id(clone)
    actual(clone_id, clone_name, {"origin": "explicit"})
    step("clone-delete", "box_delete", box_id=clone_id)
    step("clone-image-delete", "image_apply", action="delete", image_id=clone["operation_id"])
    backup = step("backup", "box_backup_apply", action="create", box_id=source_id)["backup_id"]
    artifact = step("export", "box_backup_apply", action="export", box_id=source_id,
                    backup_id=backup)["artifact_id"]
    step("backup-delete", "box_backup_apply", action="delete", box_id=source_id, backup_id=backup)
    import_name = "schema-labels-import"
    imported = step("import", "box_import", artifact_id=artifact, name=import_name,
                    user_metadata={"origin": "import"}, **options)
    imported_id = created_id(imported)
    actual(imported_id, import_name, {"origin": "import"})
    step("import-delete", "box_delete", box_id=imported_id)
    step("import-image-delete", "image_apply", action="delete", image_id=imported["operation_id"])
    step("artifact-delete", "artifact_apply", action="delete", artifact_id=artifact)
    step("rebuild", "box_rebuild", box_id=other, image="local:boxweave-ubuntu-24.04")
    actual(other, other_name, {"topic": "ciXv1"})
    step("other-delete", "box_delete", box_id=other)
    refused("box_get", {"box_id": other})
    names = command(["incus", "list", "--project", project, "-c", "n", "-f", "csv"]).splitlines()
    assert other_name not in names and clone_name not in names and import_name not in names
    step("start", "box_start", box_id=source_id)
    actual(source_id, source_name, expected)
    print("P19_INSTALLED_NATIVE_METADATA=PASS", os.environ["SCHEMA_HEAD"], flush=True)

def main(project, source_dir, source_sha, first, second):
    assert os.geteuid() == 0 and os.environ.get("GITHUB_ACTIONS") == "true"
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    source = os.environ["SCHEMA_SOURCE"]
    assert source in ("1.0.0", "1.1.0", "1.2.0", "1.3.2", "fresh-v10")
    global FENCE, STAGED, LEDGER
    if source == "fresh-v10":
        FENCE, STAGED, LEDGER = map(Path, (LAYOUT_V2_FORWARD_FENCE, LAYOUT_V2_FORWARD_CANDIDATE, LAYOUT_V2_LEDGER))
    target_schema = 10
    first_version, second_version = ("1.6.1-rc.1", "1.6.1-rc.2")
    wrapper = "install.sh"
    assert project == "user-" + command(["id", "-u", "boxweave"]).strip()
    assert digest(INSTALLED) == source_sha and not FENCE.exists() and not STAGED.exists()
    assert all(re.fullmatch("[a-f0-9]{64}", x) for x in (source_sha, first, second))
    # Root-owned, exact candidate copies for the direct reviewed coordinator.
    with tempfile.TemporaryDirectory(prefix="bw-schema-proof-", dir="/var/tmp") as tmp:
        folder = Path(tmp)
        a, b = folder / "candidate-a", folder / "candidate-b"
        for name, target, expected in (("candidate-a", a, first), ("candidate-b", b, second)):
            subprocess.run(["install", "-m", "0555", str(Path(source_dir) / name), str(target)], check=True)
            assert digest(target) == expected
        actor = folder / "actor.receipt"
        with actor.open("x") as output:
            actor.chmod(0o600)
            subprocess.run(["runuser", "-u", "boxweave", "--", str(INSTALLED), "token-create",
                            "-project", project, "-ttl", "45m"], stdout=output, check=True)
        token = token_from_receipt(actor)
        create_args = {"name": "schema-evolution-owned", "cpu": 1, "memory_mib": 256,
                       "disk_gib": 2, "internet": False, "start": True,
                       "image": "local:boxweave-ubuntu-24.04"}
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            status = client.host_status()
            assert status["ready"] and status["schema_version"] == (10 if source == "fresh-v10" else 8)
            original = call_op(client, "box_create", create_args, "create")
            box_id = original["box_uuid"]
            call_op(client, "box_wait_ready", {"box_id": box_id}, "ready")
            native_pid = pid(project, create_args["name"])
            seed = call_op(client, "box_exec", {"box_id": box_id, "argv": ["sh", "-c",
                "printf 'schema-evolution-proof' > /tmp/schema-evolution-proof; cat /tmp/schema-evolution-proof"]}, "seed")
            guest_output(client, seed, b"schema-evolution-proof")
            if source == "fresh-v10":
                peer_args = dict(create_args, name="schema-evolution-peer")
                peer_original = call_op(client, "box_create", peer_args, "peer-create")
                peer_id = peer_original["box_uuid"]
                call_op(client, "box_wait_ready", {"box_id": peer_id}, "peer-ready")
                peer_pid = pid(project, peer_args["name"])
                assert peer_id != box_id
                assert peer_policy_history(project) == []
                grant, a_history = peer_transition(client, project, box_id, peer_id, True, "peer-grant", [])
        # Read the actual restricted Project, independently of Go's plan.
        def project_config():
            return json.loads(command(["incus", "query", "/1.0/projects/" + project]))["config"]
        old_project = project_config()
        old_inode = LEDGER.stat().st_ino
        if source != "fresh-v10":
            verify_legacy_refusal(a, first, project, wrapper)
            assert digest(INSTALLED) == source_sha and LEDGER.stat().st_ino == old_inode
            assert project_config() == old_project and pid(project, create_args["name"]) == native_pid
            with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
                assert client.host_status()["schema_version"] == 8
                assert receipt_identity(client.operation_get(original["operation_id"])) == receipt_identity(original)
                guest_output(client, seed, b"schema-evolution-proof")
                read = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-proof"]}, "read-after-refusal")
                guest_output(client, read, b"schema-evolution-proof")
            print("LAYOUT_V1_INSTALLED_REFUSAL=PASS", source, os.environ["SCHEMA_HEAD"], flush=True)
            return
        assert digest(INSTALLED) == first and LEDGER.stat().st_ino == old_inode
        assert not FENCE.exists() and not STAGED.exists()
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            verify(client, project, first_version, target_schema, box_id, original, create_args, native_pid)
            guest_output(client, seed, b"schema-evolution-proof")
            read = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-proof"]}, "read-after-v8")
            guest_output(client, read, b"schema-evolution-proof")
        planned = review(b, second, project)
        assert not planned.get("schema_route") and planned["source"]["build"]["state_schema"] == target_schema
        wrapped_upgrade(b, second, project, planned, wrapper)
        assert digest(INSTALLED) == second and LEDGER.stat().st_ino == old_inode
        assert project_config() == old_project
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            verify(client, project, second_version, target_schema, box_id, original, create_args, native_pid)
            read = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-proof"]}, "read-after-same-schema")
            guest_output(client, read, b"schema-evolution-proof")
            new_original = call_op(client, "box_exec", {"box_id": box_id, "argv": ["sh", "-c",
                "printf 'newer-state' > /tmp/schema-evolution-newer; cat /tmp/schema-evolution-newer"]}, "newer-write")
            guest_output(client, new_original, b"newer-state")
            assert peer_policy_history(project) == a_history
            assert pid(project, peer_args["name"]) == peer_pid
            assert receipt_identity(client.operation_get(peer_original["operation_id"])) == receipt_identity(peer_original)
            assert receipt_identity(client.operation_get(grant["operation_id"])) == receipt_identity(grant)
            revoke, b_history = peer_transition(client, project, box_id, peer_id, False, "peer-revoke", a_history)
        assert not FENCE.exists() and not STAGED.exists()
        reverse = review(a, first, project, downgrade=True)
        assert reverse["transition"] == "DOWNGRADE" and not reverse.get("schema_route")
        interrupt_same_schema_downgrade(a, first, project, reverse, folder, wrapper)
        assert digest(INSTALLED) == first and LEDGER.stat().st_ino == old_inode
        assert project_config() == old_project and pid(project, create_args["name"]) == native_pid
        assert not FENCE.exists() and not STAGED.exists()
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            verify(client, project, first_version, target_schema, box_id, original, create_args, native_pid)
            read = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-proof"]}, "read-after-downgrade")
            guest_output(client, read, b"schema-evolution-proof")
            guest_output(client, new_original, b"newer-state")
            new_read = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-newer"]}, "newer-read-after-downgrade")
            guest_output(client, new_read, b"newer-state")
            assert peer_policy_history(project) == b_history
            assert pid(project, peer_args["name"]) == peer_pid
            for saved in (peer_original, grant, revoke):
                assert receipt_identity(client.operation_get(saved["operation_id"])) == receipt_identity(saved)
            # A must be able to append to the Root chain produced by B.
            regrant, reverse_history = peer_transition(client, project, box_id, peer_id, True,
                                                      "peer-regrant-on-a", b_history)
        print("E3A_INSTALLED_SAME_SCHEMA_DOWNGRADE=PASS", source, os.environ["SCHEMA_HEAD"], flush=True)
        # The completed reverse handoff is retained until the next approved
        # transition; the onward plan must be read-only and cleanup exact.
        handoff_wire = DOWNGRADE_HANDOFF.read_bytes()
        admission, _ = decode_forward_admission(json.loads(handoff_wire))
        assert admission["phase"] == "COMPLETE" and admission["target_sha256"] == first
        assert admission["source_sha256"] == second and admission["coordinator_sha256"] == second
        onward = review(b, second, project)
        assert onward["ready"] and onward["source"]["sha256"] == first
        assert admission["target_manifest_sha256"] == onward["manifest_sha256"]
        assert DOWNGRADE_HANDOFF.read_bytes() == handoff_wire
        wrapped_upgrade(b, second, project, onward, wrapper)
        assert not any(p.exists() for p in (FENCE, STAGED, DOWNGRADE_COORDINATOR, DOWNGRADE_HANDOFF))
        assert digest(INSTALLED) == second and LEDGER.stat().st_ino == old_inode
        assert project_config() == old_project and peer_policy_history(project) == reverse_history
        assert pid(project, peer_args["name"]) == peer_pid
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            verify(client, project, second_version, target_schema, box_id, original, create_args, native_pid)
            for saved in (peer_original, grant, revoke, regrant):
                assert receipt_identity(client.operation_get(saved["operation_id"])) == receipt_identity(saved)
            guest_output(client, new_original, b"newer-state")
            latest = call_op(client, "box_exec", {"box_id": box_id, "argv": ["cat", "/tmp/schema-evolution-newer"]}, "onward-read")
            guest_output(client, latest, b"newer-state")
        command(["systemctl", "is-active", "--quiet", "boxweave.service",
                 "boxweave-scoped-guard.service", "boxweave-scoped-lifecycle.service"])
        print("P7_INSTALLED_RECORD_ROUNDTRIP=PASS", source, os.environ["SCHEMA_HEAD"], flush=True)
        # Independent SQLite observation after actual coordinator completion.
        with closing(sqlite3.connect(LEDGER.as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("SELECT version FROM schema_version").fetchall() == [(target_schema,)]
            n = db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='box_labels'").fetchone()
            assert n == (0,)
            for table in ("unknown_incidents", "unknown_closures"):
                assert db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() == (1,)
        print("E3A_INSTALLED_SCHEMA_EVOLUTION=PASS", source, os.environ["SCHEMA_HEAD"], flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
