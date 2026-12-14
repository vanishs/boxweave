"""Installed Shares lifecycle acceptance using disposable generations only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from mcp_acceptance import LocalLease, status_identity
from mcp_testkit import LoopbackMCP

PROJECT = "user-1001"
SHARES = Path("/var/lib/boxweave/shares")
ROOT = Path("/root/pr293-p467-evidence")
SOURCE = Path("/root/pr293-p467-source")
NAMES = ("pr293-p46-a", "pr293-p46-b")
RETAINED = {"pr293-p45-old": "80b03bfd-84c1-4e86-958f-2323b4818ecd",
            "pr293-p45-new": "229879a8-3e5f-4476-baa3-d080f8d6d9f3"}
COMMIT = "eb675242cd151804536471e7193dc17fa0007767"
SHA = "78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*argv, check=True):
    return subprocess.run(argv, check=check, capture_output=True, text=True, timeout=60)


def query(path):
    return json.loads(run("incus", "query", path).stdout)


def instance(name):
    return query("/1.0/instances/" + name + "?project=" + PROJECT)


def inventory():
    return {x["name"]: x["config"]["volatile.uuid"]
            for x in query("/1.0/instances?recursion=1&project=" + PROJECT)}


def guest(name, uuid, *argv, check=True):
    require(instance(name)["config"]["volatile.uuid"] == uuid, "GENERATION_CHANGED")
    return run("incus", "exec", name, "--project", PROJECT, "--", *argv, check=check)


def check_device(name, uuid):
    inst = instance(name)
    d = inst["devices"]["bw-host-shares"]
    require(inst["config"]["volatile.uuid"] == uuid and
            d["source"] == str(SHARES / "views" / uuid) and
            d["path"] == "/mnt/shares" and d["recursive"] == "true" and
            d["propagation"] == "rslave", "GENERATION_DEVICE_MISMATCH")
    require(inst["expanded_devices"]["bw-host-shares"] == d, "EXPANDED_DEVICE_MISMATCH")


def wait_read(name, uuid, rel, expected):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        path = "/mnt/shares/" + rel
        result = guest(name, uuid, "cat", path, check=False)
        if expected is None:
            if guest(name, uuid, "test", "!", "-e", path, check=False).returncode == 0:
                return
        elif result.returncode == 0 and result.stdout == expected:
            return
        time.sleep(0.5)
    raise ValueError("SHARE_READ_TIMEOUT:" + name + ":" + rel)


def readonly(name, uuid, rel):
    out = guest(name, uuid, "touch", "/mnt/shares/" + rel, check=False)
    require(out.returncode != 0 and "Read-only file system" in out.stderr, "WRITE_NOT_REFUSED")


class Operations:
    def __init__(self, client, root, prefix):
        self.client, self.root, self.prefix = client, root, prefix

    def admit(self, tool, key, **args):
        result = self.client.call(tool, dict(args, idempotency_key=self.prefix + "-" + key)).structured
        original = result["operation_id"]
        (self.root / (key + "-admission.json")).write_text(json.dumps(result))
        print(tool, key, original, flush=True)
        return original

    def settle(self, original, key):
        result = self.client.poll_operation(original, seconds=180)
        (self.root / (key + "-final.json")).write_text(json.dumps(result))
        require(result["state"] == "SUCCEEDED", "ORIGINAL_NOT_SUCCESSFUL:" + key + ":" + result["state"])
        return result

    def op(self, tool, key, **args):
        return self.settle(self.admit(tool, key, **args), key)

    def create(self, name, key, tool="box_create", **args):
        res = self.op(tool, key, name=name, cpu=1, memory_mib=256, disk_gib=2,
                      internet=False, start=True, **args)
        uuid = instance(name)["config"]["volatile.uuid"]
        require(res.get("box_id", res.get("box_uuid")) == uuid, "CREATE_ID_MISMATCH")
        self.op("box_wait_ready", key + "-ready", box_id=uuid)
        check_device(name, uuid)
        return uuid


def fixture(name, uuid, suffix):
    folder = SHARES / "input" / uuid
    require(not list(folder.iterdir()), "NONEMPTY_NEW_GENERATION")
    source = SOURCE / suffix
    source.mkdir(mode=0o755)
    source.chmod(0o755)
    (source / "marker").write_text(suffix)
    (source / "marker").chmod(0o644)
    (folder / "plain").write_text(suffix)
    (folder / "plain").chmod(0o644)
    target = folder / "bind"
    target.mkdir(mode=0o755)
    target.chmod(0o755)
    run("mount", "--bind", str(source), str(target))
    wait_read(name, uuid, "bind/marker", suffix)
    readonly(name, uuid, "bind/denied")
    return source, target


def lifecycle(ops):
    a,b = NAMES
    ua = ops.create(a, "create-a")
    ub = ops.create(b, "create-b")
    sa,ta = fixture(a, ua, "old-a")
    sb,tb = fixture(b, ub, "old-b")
    wait_read(a, ua, "plain", "old-a")
    wait_read(b, ub, "plain", "old-b")
    # Overlap a real native power operation with a sibling source change.
    stop = ops.admit("box_stop", "stop-a", box_id=ua)
    (sb / "marker").write_text("b-during-stop")
    ops.settle(stop, "stop-a")
    require(instance(a)["status"] == "Stopped", "STOP_NOT_OBSERVED")
    # While stopped, add a new submount and leave the original in place.
    other = SOURCE / "stopped-a"
    other.mkdir(mode=0o755)
    other.chmod(0o755)
    (other / "marker").write_text("stopped-a")
    (other / "marker").chmod(0o644)
    second = SHARES / "input" / ua / "while-stopped"
    second.mkdir(mode=0o755)
    second.chmod(0o755)
    run("mount", "--bind", str(other), str(second))
    deadline = time.monotonic() + 30
    while not (SHARES / "views" / ua / "while-stopped" / "marker").is_file():
        require(time.monotonic() < deadline, "STOPPED_SYNC_TIMEOUT")
        time.sleep(0.5)
    ops.op("box_start", "start-a", box_id=ua)
    ops.op("box_wait_ready", "start-a-ready", box_id=ua)
    wait_read(a, ua, "while-stopped/marker", "stopped-a")
    wait_read(a, ua, "bind/marker", "old-a")
    wait_read(b, ub, "bind/marker", "b-during-stop")
    restart = ops.admit("box_start", "restart-a", box_id=ua, mode="restart")
    # New topology in B while A's lifecycle operation is in progress.
    run("umount", str(tb))
    ops.settle(restart, "restart-a")
    ops.op("box_wait_ready", "restart-a-ready", box_id=ua)
    wait_read(b, ub, "bind/marker", None)
    run("mount", "--bind", str(sb), str(tb))
    wait_read(b, ub, "bind/marker", "b-during-stop")
    wait_read(a, ua, "while-stopped/marker", "stopped-a")
    readonly(a, ua, "while-stopped/denied")
    ops.op("box_stop", "delete-stop-a", box_id=ua)
    ops.op("box_delete", "delete-a", box_id=ua)
    require(a not in inventory() and not (SHARES / "views" / ua).exists(), "RETIRED_VIEW_PRESENT")
    require((ta / "marker").read_text() == "old-a" and (second / "marker").read_text() == "stopped-a"
            and (sa / "marker").read_text() == "old-a", "OPERATOR_SOURCE_CHANGED")
    require(run("mountpoint", "-q", str(ta), check=False).returncode == 0, "INPUT_MOUNT_WITHDRAWN")
    wait_read(b, ub, "bind/marker", "b-during-stop")
    new = ops.create(a, "recreate-a")
    require(new != ua and not list((SHARES / "input" / new).iterdir()), "OLD_GENERATION_REUSED")
    wait_read(a, new, "plain", None)
    wait_read(a, new, "bind/marker", None)
    fixture(a, new, "new-a")
    wait_read(b, ub, "bind/marker", "b-during-stop")
    require(all(inventory().get(n) == u for n,u in RETAINED.items()), "RETAINED_FIXTURE_CHANGED")
    return {"old_a": ua, "a": new, "b": ub, "lifecycle": "PASS",
            "same_name_isolation": "PASS", "retired_source_retained": "PASS",
            "sibling_sync_during_power": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default=COMMIT)
    parser.add_argument("--sha256", default=SHA)
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() == 0 and inventory() == RETAINED, "EXACT_RETAINED_LAB_REQUIRED")
    ROOT.mkdir()
    SOURCE.mkdir(mode=0o755)
    SOURCE.chmod(0o755)
    lease_dir = ROOT / "lifecycle-lease"
    lease_dir.mkdir()
    lease = LocalLease(lease_dir)
    ok = False
    try:
        token = lease.acquire()
        with LoopbackMCP(token=token, timeout=60, allow_mutations=True) as client:
            status = status_identity(client.host_status())
            require(status["commit"] == args.commit and status["binary_sha256"] == args.sha256
                    and status["owned"] == 2 and status["pending_creates"] == 0, "BUILD_OR_LEDGER_MISMATCH")
            result = lifecycle(Operations(client, ROOT, "pr293-p46"))
            (ROOT / "lifecycle.json").write_text(json.dumps(result, sort_keys=True))
            print(json.dumps(result, sort_keys=True), flush=True)
            ok = True
    finally:
        revoked = lease.release()
        print(json.dumps({"credential": revoked, "result": "PASS" if ok and revoked == "REVOKED" else "FAIL"}))
    require(ok and revoked == "REVOKED", "ACCEPTANCE_FAILED")


if __name__ == "__main__":
    main()
