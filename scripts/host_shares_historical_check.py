"""Exact v1.6.0 -> Layout 2 default Shares acceptance.

Run only on the dedicated disposable historical acceptance controller.
The reviewed install.sh Forward transaction is performed separately.
Keep the old Box, its data, and the original receipt. Never retrofit it.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from mcp_acceptance import LocalLease, status_identity
from mcp_testkit import LoopbackMCP

PROJECT = "user-1001"
OLD = "pr293-p45-old"
NEW = "pr293-p45-new"
ROOT = Path("/root/pr293-p45-history-evidence")
RELEASE = "7c9efce62d0a153e3ed16b9da7690a15cb56316c"
RELEASE_SHA = "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8"
MARKER = "pr293-history-retained"


def run(*args, check=True):
    return subprocess.run(args, capture_output=True, text=True, check=check, timeout=30)


def query(path):
    return json.loads(run("incus", "query", path).stdout)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def instance(name):
    return query("/1.0/instances/" + name + "?project=" + PROJECT)


def native_identity(name):
    i = instance(name)
    s = query("/1.0/instances/" + name + "/state?project=" + PROJECT)
    require(i["status"] == "Running" and s["pid"] > 0, "GUEST_NOT_RUNNING")
    return {"uuid": i["config"]["volatile.uuid"], "pid": s["pid"], "devices": i["devices"]}


def op(client, name, args, key):
    reply = client.call(name, dict(args, idempotency_key="pr293-p45-history-" + key)).structured
    original = reply["operation_id"]
    print(name, original, flush=True)
    final = client.poll_operation(original, seconds=180)
    (ROOT / (key + ".json")).write_text(json.dumps({"admission": reply, "final": final}))
    require(final["state"] == "SUCCEEDED", "ORIGINAL_NOT_SUCCESSFUL:" + key)
    return final


def create(client, name):
    final = op(client, "box_create", {"name": name, "cpu": 1, "memory_mib": 256,
               "disk_gib": 2, "internet": False, "start": True}, name + "-create")
    uuid = native_identity(name)["uuid"]
    require(final.get("box_id", final.get("box_uuid")) == uuid, "GENERATION_CHANGED")
    op(client, "box_wait_ready", {"box_id": uuid}, name + "-ready")
    return uuid


def guest(name, *args, check=True):
    return run("incus", "exec", name, "--project", PROJECT, "--", *args, check=check)


def marker_read(name, relative, expected):
    until = time.monotonic() + 25
    while time.monotonic() < until:
        got = guest(name, "cat", "/mnt/shares/" + relative, check=False)
        if got.returncode == 0 and got.stdout == expected:
            return
        time.sleep(0.5)
    raise ValueError("SHARES_CONTENT_UNVERIFIED")


def original_files(directory):
    # Compare the immutable original and receipt files by their moved inode
    # and content, not the pathname. No credential contents are emitted.
    return {str(p.relative_to(directory)): [p.stat().st_ino, hashlib.sha256(p.read_bytes()).hexdigest()]
            for p in sorted(directory.rglob("*")) if p.is_file() and not p.is_symlink()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify"))
    parser.add_argument("--commit", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() == 0, "ROOT_REQUIRED")
    mode = args.mode
    build = json.loads(run("/usr/local/bin/boxweave", "build-info").stdout)
    require(build["commit"] == args.commit, "BUILD_MISMATCH")
    p = query("/1.0/projects/" + PROJECT)
    names = query("/1.0/instances?recursion=1&project=" + PROJECT)
    if mode == "prepare":
        require(args.commit == RELEASE and args.sha256 == RELEASE_SHA and not names, "EXACT_EMPTY_RELEASE_REQUIRED")
        require(p["config"]["restricted.devices.disk"] == "managed", "LEGACY_POLICY_CHANGED")
        ROOT.mkdir()
    else:
        require(len(names) == 1 and names[0]["name"] == OLD, "OLD_ONLY_REQUIRED")
        before = json.loads((ROOT / "before.json").read_text())
        require(native_identity(OLD) == before["native"], "OLD_BOX_CHANGED")
        require(guest(OLD, "cat", "/root/pr293-proof").stdout == MARKER, "OLD_DATA_CHANGED")
        require(p["config"]["restricted.devices.disk"] == "allow" and
                p["config"]["restricted.devices.disk.paths"] == "/var/lib/boxweave/shares/views", "DEFAULT_POLICY_MISSING")
        require(original_files(Path("/var/lib/boxweave/scoped")) == before["originals"], "ROOT_ORIGINALS_CHANGED")
        require(Path("/var/lib/boxweave/state/ledger.sqlite").stat().st_ino == before["ledger_inode"], "SQLITE_INODE_CHANGED")
    lease_dir = ROOT / (mode + "-lease")
    lease_dir.mkdir()
    lease = LocalLease(lease_dir)
    ok = False
    try:
        token = lease.acquire()
        with LoopbackMCP(token=token, allow_mutations=True, timeout=60) as client:
            identity = status_identity(client.host_status())
            require(identity["commit"] == args.commit and identity["binary_sha256"] == args.sha256
                    and identity["owned"] == (0 if mode == "prepare" else 1), "INSTALLED_IDENTITY_CHANGED")
            if mode == "prepare":
                uuid = create(client, OLD)
                seed = op(client, "box_exec", {"box_id": uuid, "argv": ["sh", "-c",
                          "printf %s pr293-history-retained > /root/pr293-proof; cat /root/pr293-proof"]}, "seed")
                out = client.call("operation_output_get", {"operation_id": seed["operation_id"],
                                  "stream": "stdout", "format": "base64"}).structured
                require(out["command_success"] and out["exit_code"] == 0 and
                        base64.b64decode(out["content_base64"]).decode() == MARKER, "OLD_SEED_FAILED")
            else:
                uuid = create(client, NEW)
                old = native_identity(OLD)
                require(old == before["native"], "OLD_BOX_CHANGED")
                require("bw-host-shares" not in old["devices"], "OLD_BOX_RETROFITTED")
                require("bw-host-shares" in native_identity(NEW)["devices"], "NEW_DEFAULT_MISSING")
                folder = Path("/var/lib/boxweave/shares/input") / uuid
                (folder / "plain.txt").write_text("plain")
                (folder / "plain.txt").chmod(0o644)
                marker_read(NEW, "plain.txt", "plain")
                source = ROOT / "shared-source"
                source.mkdir(mode=0o755)
                source.chmod(0o755)
                ROOT.chmod(0o755)
                (source / "hello.txt").write_text("helloworld")
                (source / "hello.txt").chmod(0o644)
                target = folder / "bind"
                target.mkdir(mode=0o755)
                target.chmod(0o755)
                run("mount", "--bind", str(source), str(target))
                marker_read(NEW, "bind/hello.txt", "helloworld")
                deny = guest(NEW, "touch", "/mnt/shares/bind/denied", check=False)
                require(deny.returncode != 0 and "Read-only file system" in deny.stderr, "WRITE_NOT_REFUSED")
                require((source / "hello.txt").read_text() == "helloworld", "SOURCE_CHANGED")
                require(guest(OLD, "cat", "/root/pr293-proof").stdout == MARKER, "OLD_DATA_CHANGED")
        ok = True
    finally:
        revoked = lease.release()
        print(json.dumps({"mode": mode, "credential": revoked, "result": "PASS" if ok and revoked == "REVOKED" else "FAIL"}), flush=True)
    require(ok and revoked == "REVOKED", "ACCEPTANCE_OR_LEASE_FAILED")
    if mode == "prepare":
        witness = {"native": native_identity(OLD),
                   "originals": original_files(Path("/var/lib/boxweave-scoped-peer-v2")),
                   "ledger_inode": Path("/var/lib/boxweave/ledger.sqlite").stat().st_ino}
        (ROOT / "before.json").write_text(json.dumps(witness, sort_keys=True))
        print(json.dumps({"old_uuid": witness["native"]["uuid"], "old_pid": witness["native"]["pid"]}))
    else:
        print(json.dumps({"old_uuid": old["uuid"], "new_uuid": uuid,
                          "historical_continuity": "PASS", "default_shares": "PASS", "readonly_bind": "PASS"}))


if __name__ == "__main__":
    main()
