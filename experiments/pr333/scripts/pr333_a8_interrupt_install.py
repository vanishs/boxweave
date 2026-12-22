#!/usr/bin/env python3
"""PR #333 A8 interrupt a fresh LAN install after a durable phase.

Starts the reviewed apply in a new session. For STAGE, waits until the
immutable install-stage intent exists, then kills that process group.
Later phases interrupt after INSTALL_PHASE is printed. Recovery uses
install-status, recover --install-stage, or install-activate.
Requires a nested lab with no completed controller.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time

PHASES = (
    "STAGE",
    "ACTIVATE",
    "INSTALLED_STATUS",
    "CONTROLLER_DOCTOR",
)
PROJECT = "user-1001"
SOCKET = "/var/lib/incus/unix.socket.user"


def run(argv: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, check=check, text=True, capture_output=True)


def field(text: str, name: str) -> str:
    prefix = name + "="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"missing {name}")


def main() -> None:
    if os.geteuid() != 0 or len(sys.argv) != 6 or sys.argv[1] != "--exact-empty-lab":
        raise SystemExit(
            "usage: pr333_a8_interrupt_install.py --exact-empty-lab CANDDIR SHA UPLINK PHASE"
        )
    cand, sha, uplink, phase = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
    if phase not in PHASES:
        raise SystemExit(f"unsupported phase: {phase}")
    protected = "10.249.1.0/24,fd42:13bd:c9f1:24a3::/64"
    wrapper = os.path.join(cand, "install.sh")
    binary = os.path.join(cand, "boxweave")
    if os.path.exists("/usr/local/bin/boxweave"):
        raise SystemExit("controller already installed")
    plan = run(
        [
            wrapper,
            "--plan",
            "--fresh",
            "--lan-uplink",
            uplink,
            "--lan-protected",
            protected,
            "--local-binary",
            binary,
            "--sha256",
            sha,
        ]
    ).stdout
    print(plan, flush=True)
    host = field(plan, "host_machine_id_sha256")
    review = field(plan, "scoped_fresh_review_sha256")
    apply = subprocess.Popen(
        [
            wrapper,
            "--apply",
            "--fresh",
            "--project",
            PROJECT,
            "--lan-uplink",
            uplink,
            "--lan-protected",
            protected,
            "--local-binary",
            binary,
            "--sha256",
            sha,
            "--confirm-host-sha256",
            host,
            "--scoped-fresh-review-sha256",
            review,
        ],
        start_new_session=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=False,
        bufsize=0,
    )
    observed = ""
    interrupted = False
    saw_phase = False
    intent = "/var/lib/boxweave/scoped/install-stage-intent.json"
    deadline = time.time() + 180
    if apply.stdout is not None:
        os.set_blocking(apply.stdout.fileno(), False)

    def drain() -> str:
        if apply.stdout is None:
            return ""
        chunks: list[bytes] = []
        while True:
            try:
                piece = apply.stdout.read(4096)
            except BlockingIOError:
                break
            if not piece:
                break
            chunks.append(piece)
        return b"".join(chunks).decode("utf-8", "replace")

    while time.time() < deadline:
        chunk = drain()
        if chunk:
            observed += chunk
            print(chunk, end="", flush=True)
            if f"INSTALL_PHASE={phase}" in observed:
                saw_phase = True
        ready = False
        if phase == "STAGE":
            ready = saw_phase and os.path.exists(intent) and apply.poll() is None
        else:
            ready = saw_phase
        if ready:
            os.killpg(apply.pid, signal.SIGTERM)
            time.sleep(0.3)
            try:
                os.killpg(apply.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            apply.wait(timeout=10)
            leftover = drain()
            if leftover:
                observed += leftover
                print(leftover, end="", flush=True)
            interrupted = True
            break
        if apply.poll() is not None:
            rest = drain()
            raise SystemExit(f"apply exited before interrupt\n{observed}{rest}")
        time.sleep(0.05)
    if not interrupted:
        try:
            os.killpg(apply.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        raise SystemExit("interrupt window missed")
    print("STATUS_AFTER_INTERRUPT", flush=True)
    installed = "/usr/local/bin/boxweave"
    rescue = installed if os.path.exists(installed) else binary
    status = run(
        [
            rescue,
            "install-status",
            "-project",
            PROJECT,
            "-service-user",
            "boxweave",
            "-incus-socket",
            SOCKET,
        ],
        check=False,
    )
    print("INSTALL_STATUS_RC", status.returncode, flush=True)
    print(status.stdout, status.stderr, flush=True)
    staged = False
    for step in range(16):
        plan_cmd = [
            rescue if os.path.exists(rescue) else binary,
            "recover",
            "--install-stage",
            "--plan",
            "-project",
            PROJECT,
        ]
        if not os.path.exists(installed):
            plan_cmd.extend(["--source-binary", binary])
        recover = run(plan_cmd, check=False)
        print(f"RECOVER_PLAN_RC step={step}", recover.returncode, flush=True)
        print(recover.stdout, recover.stderr, flush=True)
        payload = {}
        if recover.stdout.strip():
            try:
                payload = json.loads(recover.stdout)
            except json.JSONDecodeError:
                payload = {}
        state = payload.get("state")
        if state == "STAGED":
            staged = True
            break
        if state != "REVIEW_READY":
            if status.returncode == 0:
                try:
                    installed_status = json.loads(status.stdout)
                    staged = installed_status.get("service_active") is True
                except json.JSONDecodeError:
                    staged = False
            if staged:
                break
            raise SystemExit(
                f"interrupted install recovery blocked: state={state} reason={payload.get('reason')}"
            )
        review = payload.get("review_sha256") or ""
        if len(review) != 64:
            raise SystemExit("stage recovery review digest missing")
        apply_cmd = [
            rescue if os.path.exists(rescue) else binary,
            "recover",
            "--install-stage",
            "--apply",
            "-project",
            PROJECT,
            "--confirm-review-sha256",
            review,
            "--approve-local",
        ]
        if not os.path.exists(installed):
            apply_cmd.extend(["--source-binary", binary])
        applied = run(apply_cmd, check=False)
        print(f"RECOVER_APPLY_RC step={step}", applied.returncode, flush=True)
        print(applied.stdout, applied.stderr, flush=True)
        if applied.returncode != 0:
            raise SystemExit(f"stage recovery apply failed: {applied.returncode}")
        rescue = installed if os.path.exists(installed) else binary
        status = run(
            [
                rescue,
                "install-status",
                "-project",
                PROJECT,
                "-service-user",
                "boxweave",
                "-incus-socket",
                SOCKET,
            ],
            check=False,
        )
        print("INSTALL_STATUS_RC", status.returncode, flush=True)
        print(status.stdout, status.stderr, flush=True)
    if not staged:
        raise SystemExit("stage recovery did not reach STAGED")
    if status.returncode == 0:
        try:
            installed_status = json.loads(status.stdout)
            already_active = (
                installed_status.get("service_active") is True
                and installed_status.get("restart_required") is False
            )
        except json.JSONDecodeError:
            already_active = False
    else:
        already_active = False
    if not already_active:
        activate = run(
            [
                installed if os.path.exists(installed) else binary,
                "install-activate",
                "-project",
                PROJECT,
                "-service-user",
                "boxweave",
                "-incus-socket",
                SOCKET,
                "-approve-local",
            ],
            check=False,
        )
        print("ACTIVATE_RC", activate.returncode, flush=True)
        print(activate.stdout, activate.stderr, flush=True)
        if activate.returncode != 0:
            raise SystemExit(f"install-activate failed: {activate.returncode}")
    doctor = run(
        [
            "runuser",
            "-u",
            "boxweave",
            "--",
            installed,
            "doctor",
            "--summary",
            "-project",
            PROJECT,
        ],
        check=False,
    )
    print("DOCTOR_RC", doctor.returncode, flush=True)
    print(doctor.stdout, doctor.stderr, flush=True)
    if doctor.returncode != 0:
        raise SystemExit(f"doctor failed after recovery: {doctor.returncode}")
    print(run([installed, "build-info"]).stdout, flush=True)
    print(f"PR333_A8_INTERRUPT_INSTALL=PASS phase={phase}", flush=True)


if __name__ == "__main__":
    main()
