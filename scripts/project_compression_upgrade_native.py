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

from n2_installed_lifecycle import tty_run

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
run("incus", "project", "set", project, image_key+"=gzip",
    "images.remote_cache_expiry=17", "images.auto_update_cached=false")
if mode == "compression-upgrade":
    run("incus", "project", "set", project, interception_key+"=block")
before = native()
if mode == "compression-upgrade":
    assert before["project"]["config"][interception_key] == "block"
else:
    assert interception_key not in before["project"]["config"]
assert backup_key not in before["project"]["config"]
assert before["project"]["config"][image_key] == "gzip"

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
    assert old["project"]["config"][key] == before["project"]["config"][key]
assert (interception_key in old["project"]["config"]) == (interception_key in before["project"]["config"])
assert old["project"]["config"].get(interception_key) == before["project"]["config"].get(interception_key)
guard_epoch = run("systemctl", "show", "boxweave-scoped-guard.service", "-p", "ActiveEnterTimestampMonotonic", "--value")
incus_pid = pid("incus.service")

# Read-only wrapper preflight must identify the exact predecessor without
# pausing the controller or applying the new defaults.
wrapper = ["sudo", "sh", "install.sh", "--upgrade", "--project", project,
           "--local-binary", candidate, "--sha256", target_sha]
before_pid = pid("boxweave.service")
blocked = subprocess.run([*wrapper, "--plan"], text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=320, check=False)
assert blocked.returncode != 0 and "UPGRADE_HISTORICAL_PROJECT_PREPARATION_REQUIRED" in blocked.stdout, blocked.stdout
assert native() == old and sha(installed) == stable_sha and pid("boxweave.service") == before_pid
print("PROJECT_HISTORICAL_WRAPPER_PLAN_NO_EFFECT=PASS", flush=True)

# Inspect the cold review without changing it, then restore the old runtime
# so the normal interactive wrapper owns the actual preparation and upgrade.
run("systemctl", "stop", "boxweave.service")
common = ["-project", project, "-source-binary", candidate, "-expect-sha256", target_sha]
repair = ["recover", "--project-repair", "--prepare-upgrade"]
plan = cli(candidate, *repair, "--plan", *common)
print("PROJECT_COMPRESSION_HISTORICAL_REVIEW="+json.dumps(plan, sort_keys=True), flush=True)
assert plan["project"] == project and plan["state"] == "DRIFT" and plan["repairable"], plan
changes = [row for row in plan["settings"] if row["repairable"]]
defaults = {backup_key: "zstd"}
if mode == "interception-upgrade":
    defaults[interception_key] = "allow"
assert len(changes) == len(defaults) and all(not row["present"] for row in changes)
assert {row["key"]: row["expected"] for row in changes} == defaults
assert re.fullmatch(r"[a-f0-9]{64}", plan["review_sha256"])
assert native() == old
expected = copy(old)
expected["project"]["config"].update(defaults)
assert native() == old
run("systemctl", "start", "boxweave.service")
target_version = cli(candidate, "build-info")["version"]
tty_run([*wrapper, "--interactive"],
        [(b"to approve the controller pause:", "STOP "+project+" FOR "+target_version),
         (b"to approve this exact historical Project review:", "PREPARE "+project+" FOR "+target_version),
         (b"to approve this exact plan:", "UPGRADE "+project+" TO "+target_version)])
assert sha(installed) == target_sha and native() == expected
print("PROJECT_HISTORICAL_WRAPPER_INTERACTIVE_UPGRADE=PASS", flush=True)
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
