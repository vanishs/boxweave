#!/usr/bin/env python3
"""Interrupt empty v1.7.1 -> candidate upgrade at LAN record publication.

Runs the original apply under strace so the unpublished temp window can be
frozen. Records temp identity and prefix, then resumes only the original
review. Does not erase a suspect file to obtain PASS.
"""
from __future__ import annotations

import hashlib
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
TRACE = Path("/tmp/pr333-lan-publish.strace")


def inspect_tmp() -> dict:
    st = TMP.lstat()
    raw = TMP.read_bytes()
    return {
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "nlink": st.st_nlink,
        "size": st.st_size,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "raw": raw,
    }


def trace_mentions_tmp() -> bool:
    if not TRACE.exists():
        return False
    text = TRACE.read_text(errors="replace")
    return ".lan-boundary.json.tmp" in text


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_a9_lan_publish_interrupt_r2.py --exact-empty-v171-lab")
    cand = Path("/root/pr333/candidate-4dbe")
    wrapper = cand / "install.sh"
    binary = cand / "boxweave"
    expect = "46dfac8c65a6d32b1fe1abfadb075fe1002d4e52965db1ff122e274873b64a13"
    if not Path("/usr/bin/strace").is_file():
        raise SystemExit("strace missing")
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    if digest != expect:
        raise SystemExit(f"candidate digest {digest} != {expect}")
    info = subprocess.check_output(["/usr/local/bin/boxweave", "build-info"], text=True)
    if '"version":"1.7.1"' not in info:
        raise SystemExit(f"lab is not v1.7.1: {info}")
    if FINAL.exists() or TMP.exists():
        raise SystemExit("LAN record or tmp already present before upgrade")

    plan = subprocess.check_output(
        [
            str(wrapper),
            "--upgrade",
            "--plan",
            "--lan-uplink",
            "@default",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            expect,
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

    if TRACE.exists():
        TRACE.unlink()
    apply = subprocess.Popen(
        [
            "/usr/bin/strace",
            "-f",
            "-o",
            str(TRACE),
            "-e",
            "trace=openat,open,creat,write,renameat2,unlinkat",
            str(wrapper),
            "--upgrade",
            "--apply",
            "--project",
            PROJECT,
            "--lan-uplink",
            "@default",
            "--lan-protected",
            PROTECTED,
            "--local-binary",
            str(binary),
            "--sha256",
            expect,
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
    caught = False
    while time.time() < deadline:
        if TMP.exists() or trace_mentions_tmp():
            os.killpg(apply.pid, signal.SIGSTOP)
            caught = True
            break
        if apply.poll() is not None:
            break
        time.sleep(0.001)
    if not caught:
        apply.wait(timeout=180)
        raise SystemExit("LAN tmp window missed; original apply finished without observed tmp")
    time.sleep(0.05)
    status = subprocess.run([str(wrapper), "--upgrade-status"], text=True, capture_output=True)
    print("STATUS_WHILE_FROZEN", flush=True)
    print(status.stdout, status.stderr, flush=True)
    if TMP.exists():
        seen = inspect_tmp()
        print(
            "TMP_SEEN",
            f"uid={seen['uid']}",
            f"mode={seen['mode']}",
            f"nlink={seen['nlink']}",
            f"size={seen['size']}",
            f"sha256={seen['sha256']}",
            flush=True,
        )
        if FINAL.exists():
            os.killpg(apply.pid, signal.SIGCONT)
            raise SystemExit("final LAN record appeared together with tmp")
        if seen["uid"] != 0 or seen["mode"] != "0o600" or seen["nlink"] != 1:
            os.killpg(apply.pid, signal.SIGCONT)
            raise SystemExit("tmp identity is not the approved publication inode")
        frozen = seen["raw"]
    elif FINAL.exists():
        os.killpg(apply.pid, signal.SIGCONT)
        apply.wait(timeout=180)
        raise SystemExit("tmp already published before freeze; window missed")
    else:
        os.killpg(apply.pid, signal.SIGCONT)
        raise SystemExit("trace mentioned tmp but neither tmp nor final exists")

    os.killpg(apply.pid, signal.SIGKILL)
    apply.wait(timeout=30)
    after = subprocess.run([str(wrapper), "--upgrade-status"], text=True, capture_output=True)
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after.stdout, after.stderr, flush=True)
    if '"phase": "IDLE"' in after.stdout or '"phase": "IDLE"' in after.stderr:
        raise SystemExit("original transaction completed; interrupt did not hold")
    if TMP.exists():
        leftover = inspect_tmp()
        print("TMP_AFTER_KILL", f"size={leftover['size']}", f"sha256={leftover['sha256']}", flush=True)
        if leftover["raw"] != frozen:
            raise SystemExit("tmp bytes changed after interrupt")
    elif FINAL.exists():
        print("FINAL_PRESENT_AFTER_KILL", hashlib.sha256(FINAL.read_bytes()).hexdigest(), flush=True)
    else:
        print("NO_TMP_NO_FINAL_AFTER_KILL", flush=True)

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
    if '"commit":"4dbe513d03130175fc2133583f5504571b58abbf"' not in info:
        raise SystemExit("resume did not install 4dbe513d")
    if TMP.exists():
        raise SystemExit("tmp remained after successful resume")
    if not FINAL.exists():
        raise SystemExit("final LAN record missing after resume")
    print("FINAL_SHA", hashlib.sha256(FINAL.read_bytes()).hexdigest(), flush=True)
    print("PR333_A9_LAN_PUBLISH_INTERRUPT=PASS", flush=True)


if __name__ == "__main__":
    main()
