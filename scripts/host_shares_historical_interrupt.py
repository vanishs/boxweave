"""Interrupt the exact historical Shares Forward after the supplement is durable.

Only run on a disposable v1.6.0 fixture prepared by
host_shares_historical_check.py. This tests loss of the original coordinator
acknowledgement, not mutation of the receipt or native Project by the probe.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

from host_shares_historical_check import ROOT, OLD, PROJECT, RELEASE_SHA, native_identity, require, query

FENCE = Path("/var/lib/boxweave-forward-upgrade-v1.json")
STAGED = Path("/var/lib/boxweave-forward-candidate-v1")
SUPPLEMENT = Path("/var/lib/boxweave/shares/default-policy-v1.json")
INSTALLED = Path("/usr/local/bin/boxweave")
CANDIDATE = Path("/root/boxweave-pr293-eb67524")
TARGET_SHA = "78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(argv, timeout=180):
    return subprocess.check_output([str(a) for a in argv], text=True, timeout=timeout)


def field(raw, key):
    found = re.findall(r"^" + re.escape(key) + "=([0-9a-f]{64})$", raw, re.M)
    require(len(found) == 1, "REVIEW_FIELD_UNVERIFIED:" + key)
    return found[0]


def main():
    require(os.geteuid() == 0 and digest(INSTALLED) == RELEASE_SHA and digest(CANDIDATE) == TARGET_SHA,
            "EXACT_HISTORICAL_FIXTURE_REQUIRED")
    before = json.loads((ROOT / "before.json").read_text())
    require(native_identity(OLD) == before["native"], "OLD_IDENTITY_CHANGED")
    require(not any(p.exists() for p in (FENCE, STAGED, SUPPLEMENT)), "ORIGINAL_ALREADY_PRESENT")
    require(not (ROOT / "policy-cut.json").exists(), "CUT_ALREADY_RECORDED")
    wrapper = Path.cwd() / "install.sh"
    preview = command(["sh", wrapper, "--upgrade", "--plan", "--project", PROJECT,
                       "--local-binary", CANDIDATE, "--sha256", TARGET_SHA])
    (ROOT / "policy-plan.log").write_text(preview)
    review = field(preview, "upgrade_review_sha256")
    host = field(preview, "host_machine_id_sha256")
    reviewed = [json.loads(line) for line in preview.splitlines() if line.startswith("{")]
    require(len(reviewed) == 1 and reviewed[0]["layout_upgrade"]["shares_default"]["contract"]
            == "fixed-generation-readonly-v1", "EXACT_SHARES_REVIEW_REQUIRED")
    argv = [CANDIDATE, "upgrade-apply", "-project", PROJECT, "-source-binary", CANDIDATE,
            "-expect-sha256", TARGET_SHA, "-upgrade-review-sha256", review, "-approve-local"]
    cut = None
    with (ROOT / "policy-apply.log").open("x") as log:
        proc = subprocess.Popen([str(a) for a in argv], stdout=log, stderr=subprocess.STDOUT)
        stopped = False
        try:
            deadline = time.monotonic() + 100
            while time.monotonic() < deadline and proc.poll() is None:
                # The native write, exact double-read and supplemental
                # file+directory fsync have settled before the final
                # migration continuity check and ACTIVATING receipt.
                if SUPPLEMENT.is_file():
                    os.kill(proc.pid, signal.SIGSTOP)
                    pid, status = os.waitpid(proc.pid, os.WUNTRACED)
                    require(pid == proc.pid and os.WIFSTOPPED(status), "COORDINATOR_NOT_STOPPED")
                    stopped = True
                    candidate = json.loads(FENCE.read_bytes())
                    if candidate["phase"] != "MIGRATING" or candidate["layout_move"]["step"] != 7:
                        os.kill(proc.pid, signal.SIGCONT)
                        stopped = False
                        break
                    require(candidate["review"]["review_sha256"] == review and digest(STAGED) == TARGET_SHA,
                            "ORIGINAL_CHANGED")
                    require(json.loads(SUPPLEMENT.read_bytes()) == candidate["review"], "SUPPLEMENT_CHANGED")
                    # Read-only exact native endpoint proof while stopped.
                    project = query("/1.0/projects/" + PROJECT)["config"]
                    require(project["restricted.devices.disk"] == "allow" and
                            project["restricted.devices.disk.paths"] == "/var/lib/boxweave/shares/views",
                            "TARGET_POLICY_UNVERIFIED")
                    require(native_identity(OLD) == before["native"], "OLD_BOX_CHANGED")
                    cut = candidate
                    os.kill(proc.pid, signal.SIGKILL)
                    require(proc.wait(timeout=10) == -signal.SIGKILL, "REAL_CUT_UNVERIFIED")
                    stopped = False
                    break
                time.sleep(0.001)
        finally:
            if stopped and proc.poll() is None:
                os.kill(proc.pid, signal.SIGCONT)
            if cut is None and proc.poll() is None:
                proc.wait(timeout=180)
    require(cut is not None, "NO_POLICY_MIGRATION_CUT_OBSERVED")
    (ROOT / "policy-cut.json").write_text(json.dumps(cut))
    supplement_sha = digest(SUPPLEMENT)
    print("REAL_POLICY_MIGRATION_CUT", cut["phase"], cut["layout_move"]["step"], flush=True)
    status = command(["sh", wrapper, "--upgrade-status", "--project", PROJECT])
    (ROOT / "policy-status.log").write_text(status)
    require(any(json.loads(line).get("layout_move") == cut["layout_move"]
                for line in status.splitlines() if line.startswith("{")), "STATUS_CHANGED")
    base = ["sh", str(wrapper), "--upgrade-resume", "--project", PROJECT,
            "--confirm-host-sha256", host, "--upgrade-review-sha256"]
    wrong = "f" * 64 if review != "f" * 64 else "e" * 64
    bad = subprocess.run(base + [wrong], capture_output=True, text=True, timeout=60)
    require(bad.returncode != 0 and "UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED" in bad.stderr,
            "WRONG_REVIEW_NOT_REFUSED")
    require(json.loads(FENCE.read_bytes()) == cut and digest(STAGED) == TARGET_SHA
            and digest(SUPPLEMENT) == supplement_sha, "REJECTED_RESUME_CHANGED_ORIGINAL")
    resumed = command(base + [review], timeout=240)
    (ROOT / "policy-resume.log").write_text(resumed)
    require("UPGRADE_COMPLETE" in resumed and digest(INSTALLED) == TARGET_SHA
            and not FENCE.exists() and not STAGED.exists(), "RESUME_NOT_COMPLETE")
    require(digest(SUPPLEMENT) == supplement_sha and native_identity(OLD) == before["native"],
            "RESUME_CHANGED_ORIGINAL")
    print("P45_POLICY_INTERRUPTION_RESUME_PASS", flush=True)


if __name__ == "__main__":
    main()
