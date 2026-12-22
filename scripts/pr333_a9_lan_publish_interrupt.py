#!/usr/bin/env python3
"""Interrupt empty v1.7.1 -> candidate upgrade at LAN record publication.

Watches the unpublished LAN temp file, freezes the original apply, records
the temp identity and prefix, then resumes only the original review.
Does not erase a suspect file to obtain PASS.
"""
from __future__ import annotations

import ctypes
import ctypes.util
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
IN_CREATE = 0x00000100
IN_MODIFY = 0x00000002
IN_CLOSE_WRITE = 0x00000008


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_tmp() -> dict:
    st = TMP.lstat()
    raw = TMP.read_bytes()
    return {
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "nlink": st.st_nlink,
        "size": st.st_size,
        "sha256": sha256_bytes(raw),
        "prefix": raw[:32],
        "raw": raw,
    }


def wait_tmp(timeout: float) -> bool:
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0:
        raise SystemExit("inotify_init1 failed")
    wd = libc.inotify_add_watch(fd, str(SCOPED).encode(), IN_CREATE | IN_MODIFY | IN_CLOSE_WRITE)
    if wd < 0:
        raise SystemExit("inotify_add_watch failed")
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            if TMP.exists():
                return True
            remaining = max(0.05, deadline - time.time())
            os.set_blocking(fd, False)
            try:
                os.read(fd, 4096)
            except BlockingIOError:
                time.sleep(min(0.01, remaining))
        return TMP.exists()
    finally:
        os.close(fd)


def main() -> None:
    if os.geteuid() != 0 or sys.argv[1:] != ["--exact-empty-v171-lab"]:
        raise SystemExit("usage: pr333_a9_lan_publish_interrupt.py --exact-empty-v171-lab")
    cand = Path("/root/pr333/candidate-4dbe")
    wrapper = cand / "install.sh"
    binary = cand / "boxweave"
    expect = "46dfac8c65a6d32b1fe1abfadb075fe1002d4e52965db1ff122e274873b64a13"
    if not wrapper.is_file() or not binary.is_file():
        raise SystemExit("candidate-4dbe missing")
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

    apply = subprocess.Popen(
        [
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
    deadline = time.time() + 120
    caught = False
    while time.time() < deadline:
        if TMP.exists():
            caught = True
            break
        if apply.poll() is not None:
            break
        if wait_tmp(0.2):
            caught = True
            break
    if not caught:
        apply.wait(timeout=180)
        raise SystemExit("LAN tmp window missed; original apply finished without observed tmp")
    os.killpg(apply.pid, signal.SIGSTOP)
    time.sleep(0.05)
    if not TMP.exists():
        os.killpg(apply.pid, signal.SIGCONT)
        apply.wait(timeout=180)
        raise SystemExit("tmp disappeared before freeze; window missed")
    if FINAL.exists():
        os.killpg(apply.pid, signal.SIGCONT)
        apply.wait(timeout=180)
        raise SystemExit("final LAN record appeared together with tmp")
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
    if seen["uid"] != 0 or seen["mode"] != "0o600" or seen["nlink"] != 1:
        os.killpg(apply.pid, signal.SIGCONT)
        raise SystemExit("tmp identity is not the approved publication inode")
    status = subprocess.run(
        [str(wrapper), "--upgrade-status"],
        text=True,
        capture_output=True,
    )
    print("STATUS_WHILE_FROZEN", flush=True)
    print(status.stdout, status.stderr, flush=True)
    os.killpg(apply.pid, signal.SIGKILL)
    apply.wait(timeout=30)
    after = subprocess.run(
        [str(wrapper), "--upgrade-status"],
        text=True,
        capture_output=True,
    )
    print("STATUS_AFTER_INTERRUPT", flush=True)
    print(after.stdout, after.stderr, flush=True)
    if '"phase": "IDLE"' in after.stdout or '"phase": "IDLE"' in after.stderr:
        raise SystemExit("original transaction completed; interrupt did not hold")
    if TMP.exists():
        leftover = inspect_tmp()
        print(
            "TMP_AFTER_KILL",
            f"size={leftover['size']}",
            f"sha256={leftover['sha256']}",
            flush=True,
        )
        if leftover["raw"] != seen["raw"] and not leftover["raw"].startswith(seen["raw"]) and not seen["raw"].startswith(leftover["raw"]):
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
