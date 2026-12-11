"""Disposable hosted stable-to-candidate compression policy migration.

Only the existing reviewed installation, historical preparation, forward
upgrade and retirement entrypoints may change native state.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from mcp_testkit import LoopbackMCP, token_from_receipt, token_receipt_id
from n2_installed_lifecycle import op, tty_run

assert os.environ.get("GITHUB_ACTIONS") == "true"
assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
assert os.environ.get("GITHUB_REPOSITORY") == "vanishs/boxweave"
mode = os.environ.get("FORWARD_INSTALL_MODE")
assert mode in {"compression-upgrade", "interception-upgrade"}
assert os.geteuid() != 0
work, project, target_sha = sys.argv[1:]
work = Path(work)
assert str(work).startswith("/tmp/bw-forward-install.")
assert re.fullmatch(r"user-[0-9]+", project)
assert re.fullmatch(r"[0-9a-f]{64}", target_sha)
candidate = str(work / "candidate")
stable = str(work / "stable")
installed = "/usr/local/bin/boxweave"
stable_sha = "7721f6ae5a7e9e5e2160beaad1c351b923a8018b63af207839ab7c34eb453cb4"
backup_key = "backups.compression_algorithm"
image_key = "images.compression_algorithm"
interception_key = "restricted.containers.interception"


def run(*args, timeout=90):
    return subprocess.check_output(["sudo", *args], text=True, timeout=timeout).strip()


def cli(binary, *args):
    return json.loads(run(binary, *args, timeout=320))


def native():
    pr = json.loads(run("incus", "query", "/1.0/projects/"+project))
    pf = json.loads(run("incus", "query", "/1.0/profiles/default?project="+project))
    return {"project": {k: pr[k] for k in ("config", "description")},
            "profile": {k: pf[k] for k in ("config", "description", "devices")}}


def copy(value):
    return json.loads(json.dumps(value))


def sha(path):
    return run("sha256sum", path).split()[0]


def pid(unit):
    value = int(run("systemctl", "show", unit, "-p", "MainPID", "--value"))
    assert value > 1
    return value


assert sha(stable) == stable_sha and sha(candidate) == target_sha
# Forward review requires a root-owned regular candidate. Build output in
# the runner's directory is intentionally not an acceptable upgrade source.
# Stage the same reviewed bytes in a separate root-owned directory.
protected = Path(run("mktemp", "-d", "/tmp/bw-compression-upgrade.XXXXXX"))
run("chmod", "0755", str(protected))
run("install", "-o", "root", "-g", "root", "-m", "0555", candidate, str(protected / "candidate"))
candidate = str(protected / "candidate")
assert sha(candidate) == target_sha
assert run("stat", "-c", "%u:%g:%a:%h", candidate) == "0:0:555:1"
assert not Path(installed).exists()
assert run("incus", "list", "--all-projects", "--format", "csv", "-c", "n") == ""
assert run("incus", "project", "get", project, "restricted") == "true"
assert backup_key not in native()["project"]["config"]
run("incus", "project", "set", project,
    "images.remote_cache_expiry=17", "images.auto_update_cached=false")
if mode == "compression-upgrade":
    run("incus", "project", "set", project, image_key+"=gzip", interception_key+"=block")
before = native()
if mode == "compression-upgrade":
    assert before["project"]["config"][interception_key] == "block"
    assert before["project"]["config"][image_key] == "gzip"
else:
    assert interception_key not in before["project"]["config"]
    assert image_key not in before["project"]["config"]
assert backup_key not in before["project"]["config"]

tty_run(["sudo", "sh", str(work / "stable-install.sh"), "--interactive",
         "--scoped-peer-fresh", "--project", project, "--local-binary", stable,
         "--sha256", stable_sha],
        [(b"to approve this exact plan:", "INSTALL SCOPED "+project),
         (b"Configure a new OAuth approval password?", "N")])
assert sha(installed) == stable_sha
assert cli(installed, "build-info")["version"] == "1.2.0"
run("systemctl", "is-active", "boxweave.service", "boxweave-scoped-guard.service",
    "boxweave-scoped-lifecycle.service")
old = native()
assert backup_key not in old["project"]["config"]
for key in (image_key, "images.remote_cache_expiry", "images.auto_update_cached"):
    assert (key in old["project"]["config"]) == (key in before["project"]["config"])
    assert old["project"]["config"].get(key) == before["project"]["config"].get(key)
assert (interception_key in old["project"]["config"]) == (interception_key in before["project"]["config"])
assert old["project"]["config"].get(interception_key) == before["project"]["config"].get(interception_key)
guard_epoch = run("systemctl", "show", "boxweave-scoped-guard.service", "-p", "ActiveEnterTimestampMonotonic", "--value")
incus_pid = pid("incus.service")

# The all-absent-default lane uses real owned inventory and the original
# authenticated client. Preserve source receipts and native process identity.
fixtures = {}
originals = []
receipt = work / "historical-actor.receipt"
marker = "historical upgrade continuity"
marker_path = "/tmp/boxweave-historical-marker"


def native_instances():
    observed = {}
    for name, uuid in fixtures.items():
        raw = json.loads(run("incus", "query", "/1.0/instances/"+name+"?project="+project))
        status = json.loads(run("incus", "query", "/1.0/instances/"+name+"/state?project="+project))
        assert raw["config"]["volatile.uuid"] == uuid
        observed[name] = (uuid, raw["config"]["user.boxweave.create_operation"],
                          status["status"], status["pid"])
    return observed


if mode == "interception-upgrade":
    run("incus", "image", "copy", "images:ubuntu/24.04", "local:",
        "--target-project", project, "--alias", "boxweave-ubuntu-24.04", timeout=240)
    with os.fdopen(os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        subprocess.run(["sudo", "runuser", "-u", "boxweave", "--", installed,
                        "token-create", "-project", project, "-ttl", "30m"],
                       stdout=out, check=True, timeout=90)
    actor = token_from_receipt(receipt)
    with LoopbackMCP(token=actor, allow_mutations=True, timeout=60) as m:
        source_status = m.host_status()
        assert source_status["ready"] and source_status["binary_sha256"] == stable_sha
        for name, start in (("bw-historical-running", True), ("bw-historical-stopped", False)):
            result = op(m, "box_create", dict(name=name, cpu=1, memory_mib=256,
                                             disk_gib=2, start=start, internet=False), name)
            fixtures[name] = result["box_uuid"]
            originals.append(result)
        running = fixtures["bw-historical-running"]
        originals.append(op(m, "box_wait_ready", dict(box_id=running,
                            checks=["running", "exec", "ipv4"], timeout_seconds=120), "historical-ready"))
        wrote = op(m, "box_exec", dict(box_id=running, argv=["/bin/sh", "-ec",
                   "printf '%s' 'historical upgrade continuity' > /tmp/boxweave-historical-marker"]),
                   "historical-marker")
        originals.append(wrote)
        assert m.operation_output(wrote["operation_id"])["exit_code"] == 0
        assert m.call("box_file_read", dict(mode="text", box_id=running, path=marker_path)).structured["text"] == marker
    assert native() == old
native_before = native_instances()
if fixtures:
    assert native_before["bw-historical-running"][2] == "Running"
    assert native_before["bw-historical-running"][3] > 0
    assert native_before["bw-historical-stopped"][2] == "Stopped"

# Independently reproduce the old coordinator's refusal on the exact
# published v1.3.0 bytes, before exercising the fixed candidate.
if mode == "interception-upgrade":
    old_target_sha = "c8ad167b12a44d762d2135d78fc5522bcecc502779e0726b88b345fd35a575b2"
    old_target = str(protected / "v130")
    run("install", "-o", "root", "-g", "root", "-m", "0555", str(work / "v130"), old_target)
    assert sha(old_target) == old_target_sha
    p = subprocess.run(["sudo", old_target, "upgrade-plan", "-project", project,
                        "-source-binary", old_target, "-expect-sha256", old_target_sha],
                       text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=320, check=False)
    assert p.returncode != 0, p.stdout
    denied = json.loads(p.stdout)
    assert denied["blockers"] == ["UPGRADE_NATIVE_QUARANTINE_UNVERIFIED"], denied
    assert denied["owned_boxes"] == len(fixtures) and denied["pending_originals"] == 0
    assert native() == old and native_instances() == native_before and sha(installed) == stable_sha
    run("rm", "--", old_target)
    print("PROJECT_HISTORICAL_PUBLISHED_V130_REFUSAL_REPRODUCED=PASS", flush=True)

# The current coordinator (E3c) incorporates the exact Project change in
# the forward review, then applies it under the original maintenance fence.
# The old published v1.3.0 refusal above remains an independent historical
# witness, but the current wrapper must no longer demand offline repair.
wrapper = ["sudo", "sh", "install.sh", "--upgrade", "--project", project,
           "--local-binary", candidate, "--sha256", target_sha]
common = ["-project", project, "-source-binary", candidate, "-expect-sha256", target_sha]
before_pid = pid("boxweave.service")
manifest_before = sha("/var/lib/boxweave/install-manifest.json")
planned = cli(candidate, "upgrade-plan", *common)
assert planned["ready"] and planned["blockers"] == [] and planned["transition"] == "FORWARD", planned
assert planned["source"]["sha256"] == stable_sha and planned["target"]["sha256"] == target_sha
assert planned["owned_boxes"] == len(fixtures) and planned["pending_originals"] == 0
evolution = planned["project_evolution"]
defaults = {backup_key: "zstd"}
if mode == "interception-upgrade":
    defaults[image_key] = "zstd"
    defaults[interception_key] = "allow"
changes = evolution["changes"]
assert len(changes) == len(defaults)
assert all(row["repairable"] and not row["present"] and row["actual"] == "" for row in changes)
assert {row["key"]: row["expected"] for row in changes} == defaults
assert all(re.fullmatch(r"[a-f0-9]{64}", evolution[key]) for key in ("source_sha256", "target_sha256"))
assert evolution["source_sha256"] != evolution["target_sha256"]
review_sha = planned["review_sha256"]
assert re.fullmatch(r"[a-f0-9]{64}", review_sha)
preview = subprocess.check_output([*wrapper, "--plan"], text=True, timeout=320)
assert "upgrade_review_sha256=" + review_sha in preview.splitlines()
hosts = re.findall(r"(?m)^host_machine_id_sha256=([a-f0-9]{64})$", preview)
assert len(hosts) == 1
assert "PLAN_ONLY: no persistent host changes" in preview


def unchanged_source():
    assert native() == old and native_instances() == native_before
    assert sha(installed) == stable_sha and pid("boxweave.service") == before_pid
    assert sha("/var/lib/boxweave/install-manifest.json") == manifest_before
    assert run("systemctl", "is-active", "boxweave.service") == "active"


unchanged_source()
print("PROJECT_HISTORICAL_WRAPPER_PLAN_NO_EFFECT=PASS", flush=True)

# The negative checks exercise the real integrated review, not the
# superseded separate cold-preparation route. Refuse stale authorization
# at both wrapper and coordinator boundaries without changing source state.
stale = subprocess.run([*wrapper, "--apply", "--confirm-host-sha256", hosts[0],
                        "--upgrade-review-sha256", "0"*64], text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=320, check=False)
assert stale.returncode != 0 and "UPGRADE_REVIEW_CHANGED_OR_BLOCKED" in stale.stdout, stale.stdout
unchanged_source()
stale = subprocess.run(["sudo", candidate, "upgrade-apply", *common,
                        "-upgrade-review-sha256", "0"*64, "-approve-local"], text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=320, check=False)
assert stale.returncode != 0
unchanged_source()
print("PROJECT_HISTORICAL_STALE_EVOLUTION_NO_EFFECT=PASS", flush=True)

expected = copy(old)
expected["project"]["config"].update(defaults)
target_version = cli(candidate, "build-info")["version"]
if mode == "interception-upgrade":
    tty_run([*wrapper, "--interactive"],
            [(b"to approve this exact plan:", "NO")], expected_exit=1)
    unchanged_source()
    print("PROJECT_HISTORICAL_DECLINED_EVOLUTION_SOURCE_UNCHANGED=PASS", flush=True)
tty_run([*wrapper, "--interactive"],
        [(b"to approve this exact plan:", "UPGRADE "+project+" TO "+target_version)])
assert sha(installed) == target_sha and native() == expected
assert native_instances() == native_before
print("PROJECT_HISTORICAL_WRAPPER_INTERACTIVE_UPGRADE=PASS", flush=True)
if fixtures:
    with LoopbackMCP(token=actor, allow_mutations=True, timeout=60) as m:
        target_status = m.host_status()
        assert target_status["ready"] and target_status["binary_sha256"] == target_sha
        for original in originals:
            recovered = m.operation_get(original["operation_id"])
            for field in ("operation_id", "state", "native_operation_id", "box_uuid"):
                assert recovered.get(field) == original.get(field), field
        assert m.call("box_file_read", dict(mode="text", box_id=running, path=marker_path)).structured["text"] == marker
    print("PROJECT_HISTORICAL_OWNED_DATA_RECEIPT_AND_CLIENT_CONTINUITY=PASS", flush=True)
assert run("systemctl", "show", "boxweave-scoped-guard.service", "-p", "ActiveEnterTimestampMonotonic", "--value") == guard_epoch
assert pid("incus.service") == incus_pid
assert "HEALTHY_OBSERVED" in json.dumps(cli(installed, "doctor", "--summary"))
assert cli(installed, "recover", "--project-repair", "--plan",
           "-project", project)["state"] == "MATCH"
before_pid = pid("boxweave.service")
manifest_sha = sha("/var/lib/boxweave/install-manifest.json")
noop = cli(candidate, "upgrade-plan", *common)
assert noop["ready"] and noop["transition"] == "EXACT_NOOP"
result = cli(candidate, "upgrade-apply", *common, "-upgrade-review-sha256",
             noop["review_sha256"], "-approve-local")
assert result["phase"] == "EXACT_NOOP", result
assert native() == expected and pid("boxweave.service") == before_pid
assert sha("/var/lib/boxweave/install-manifest.json") == manifest_sha
print("PROJECT_COMPRESSION_HISTORICAL_UPGRADE=PASS", flush=True)
print("PROJECT_INTERCEPTION_HISTORICAL_" + ("DEFAULT" if mode == "interception-upgrade" else "EXPLICIT_BLOCK") + "=PASS", flush=True)

if fixtures:
    with LoopbackMCP(token=actor, allow_mutations=True, timeout=60) as m:
        op(m, "box_stop", dict(box_id=running), "historical-clean-stop")
        for name, uuid in fixtures.items():
            op(m, "box_delete", dict(box_id=uuid), name+"-delete")
    run("runuser", "-u", "boxweave", "--", installed, "token-revoke", "-project", project,
        "-id", token_receipt_id(receipt))
    receipt.unlink()

retire = json.loads(run("sh", "uninstall.sh", "--scoped", "--plan", "--project", project))
assert retire["ready"] and retire["mode"] == "SCOPED_PEER_FRESH_V2", retire
tty_run(["sudo", "sh", "uninstall.sh", "--scoped", "--full", "--project", project],
        [(("Type REMOVE SCOPED "+project).encode(), "REMOVE SCOPED "+project)])
assert native() == before and not Path(installed).exists()
assert run("systemctl", "is-active", "incus.service") == "active"
assert run("incus", "list", "--all-projects", "--format", "csv", "-c", "n") == ""
run("rm", "--", candidate)
run("rmdir", str(protected))
print("PROJECT_COMPRESSION_HISTORICAL_RETIREMENT=PASS", flush=True)
