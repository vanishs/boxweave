#!/usr/bin/env python3
"""Interrupt an empty v1.7.1 to d1f5 hop at mid-write LAN publication.

Binds to /root/pr333/candidate and a fresh work directory. Requires no
pre-existing LAN record. Freezes on the first unpublished tmp whose size
is a prefix of the approved record. Complete tmp after write is reported
separately and is not credited as mid-write. Resumes only the original
review. Does not erase residue.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

SCOPED = Path("/var/lib/boxweave/scoped")
TMP = SCOPED / ".lan-boundary.json.tmp"
FINAL = SCOPED / "lan-boundary.json"
PROTECTED = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
PROJECT = "user-1001"
CAND = Path("/root/pr333/candidate")
EXPECT = "95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65"
COMMIT = "d1f5cb76c3268ced87fc08b10eb4992e11df0924"


def inspect_tmp() -> dict:
    st = TMP.lstat()
    raw = TMP.read_bytes()
    complete = False
    try:
        json.loads(raw.decode("utf-8"))
        complete = True
    except (UnicodeDecodeError, json.JSONDecodeError):
        complete = False
    return {
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "nlink": st.st_nlink,
        "size": st.st_size,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "complete_json": complete,
        "raw": raw,
    }


def phase_of(text: str) -> str:
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("{") and "phase" in stripped:
            return json.loads(stripped).get("phase", "")
    return ""


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 3 or sys.argv[1] != "--exact-empty-v171-lab":
        raise SystemExit("usage: pr333_d1f5_a9_publish_midwrite.py --exact-empty-v171-lab WORKDIR")
    work = Path(sys.argv[2])
    if not work.is_absolute() or work.exists():
        raise SystemExit("fresh absolute work directory required")
    work.mkdir(mode=0o700)
    wrapper = CAND / "install.sh"
    binary = CAND / "boxweave"
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    if digest != EXPECT:
        raise SystemExit(f"candidate digest {digest} != {EXPECT}")
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print("INSTALLED", info, flush=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit(f"lab is not v1.7.1: {info}")
    if FINAL.exists() or TMP.exists():
        raise SystemExit("LAN record or tmp already present before upgrade")
    print("RECORD_BEFORE final", FINAL.exists(), "tmp", TMP.exists(), flush=True)

    plan = subprocess.check_output(
        [
            str(wrapper),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            "eth0",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            EXPECT,
        ],
        text=True,
    )
    print(plan, flush=True)
    host = ""
    review = ""
    for line in plan.splitlines():
        if line.startswith("host_machine_id_sha256="):
            host = line.split("=", 1)[1]
        if line.startswith("upgrade_review_sha256="):
            review = line.split("=", 1)[1]
    if len(host) != 64 or len(review) != 64:
        raise SystemExit("plan missing host or review digest")
    (work / "plan.txt").write_text(plan)

    apply = subprocess.Popen(
        [
            str(wrapper),
            "--upgrade",
            "--apply",
            "--project",
            PROJECT,
            "--lan-uplink",
            "eth0",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            EXPECT,
            "--confirm-host-sha256",
            host,
            "--upgrade-review-sha256",
            review,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        text=True,
    )
    deadline = time.time() + 180
    caught = None
    while time.time() < deadline:
        if TMP.exists():
            os.killpg(apply.pid, signal.SIGSTOP)
            caught = inspect_tmp()
            break
        if apply.poll() is not None:
            break
    if caught is None:
        out, err = apply.communicate(timeout=30)
        print(out, err, flush=True)
        raise SystemExit("publication tmp window missed")
    print(
        "TMP_SEEN",
        f"uid={caught['uid']}",
        f"mode={caught['mode']}",
        f"nlink={caught['nlink']}",
        f"size={caught['size']}",
        f"sha256={caught['sha256']}",
        f"complete_json={caught['complete_json']}",
        flush=True,
    )
    if caught["uid"] != 0 or caught["mode"] != "0o600" or caught["nlink"] != 1:
        os.killpg(apply.pid, signal.SIGCONT)
        raise SystemExit("tmp identity is not the approved publication inode")
    status = subprocess.run([str(wrapper), "--upgrade-status"], text=True, capture_output=True)
    print("STATUS_WHILE_FROZEN", flush=True)
    print(status.stdout, status.stderr, flush=True)
    frozen = caught["raw"]
    (work / "tmp-frozen.bin").write_bytes(frozen)
    os.killpg(apply.pid, signal.SIGKILL)
    apply.wait(timeout=30)
    after = subprocess.run([str(wrapper), "--upgrade-status"], text=True, capture_output=True)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after.stdout, after.stderr, flush=True)
    phase = phase_of(after.stdout)
    print("PHASE_AFTER", phase, flush=True)
    if phase in ("", "IDLE"):
        raise SystemExit("original transaction completed; interrupt did not hold")
    if not TMP.exists():
        raise SystemExit("tmp missing after interrupt")
    leftover = inspect_tmp()
    print("TMP_AFTER_KILL", f"size={leftover['size']}", f"sha256={leftover['sha256']}", flush=True)
    if leftover["raw"] != frozen:
        raise SystemExit("tmp bytes changed after interrupt")
    if FINAL.exists():
        raise SystemExit("final LAN record appeared after interrupt")
    midwrite = leftover["size"] > 0 and not leftover["complete_json"]
    print("MIDWRITE_PREFIX", midwrite, flush=True)

    resume = subprocess.run(
        [
            str(wrapper),
            "--upgrade-resume",
            "--project",
            PROJECT,
            "--confirm-host-sha256",
            host,
            "--upgrade-review-sha256",
            review,
        ],
        text=True,
        capture_output=True,
    )
    print(resume.stdout, resume.stderr, flush=True)
    if resume.returncode != 0:
        raise SystemExit(f"resume failed rc={resume.returncode}")
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    print(info, flush=True)
    if f'"commit":"{COMMIT}"' not in info:
        raise SystemExit("resume did not install d1f5cb76")
    if TMP.exists():
        raise SystemExit("tmp remained after successful resume")
    if not FINAL.exists():
        raise SystemExit("final LAN record missing after resume")
    print("FINAL_SHA", hashlib.sha256(FINAL.read_bytes()).hexdigest(), flush=True)
    if midwrite:
        print("PR333_A9_LAN_MIDWRITE_D1F5=PASS review=" + review, flush=True)
    else:
        print("PR333_A9_LAN_MIDWRITE_D1F5=OPEN complete_tmp_only review=" + review, flush=True)


if __name__ == "__main__":
    main()
