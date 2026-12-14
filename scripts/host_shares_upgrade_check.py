"""Active Shares Forward continuity and lifecycle restart witness.

Scope: exact retained P4.2 disposable two-Box controller. Synthetic files
only, with an exclusive fixture directory. The supported upgrade transaction
is performed separately. Never changes a device, Project policy, credential
or installed binary. The restart mode stops only the Root lifecycle service.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

import host_shares_check as shape

PROJECT = "user-1001"
BOXES = {"pr293-p42-a": "135c0cdd-bd88-4322-847f-22a96de98f56",
         "pr293-p42-b": "d23e277f-2386-410d-a682-a27ab4217d67"}
FIXTURE = Path("/tmp/pr293-p45-continuity")
LIFECYCLE = "boxweave-scoped-lifecycle.service"


def run(*argv, check=True):
    return subprocess.run(argv, check=check, capture_output=True, text=True, timeout=60)


def generation(name):
    return shape.ROOT / "input" / BOXES[name] / "p45-continuity"


def guest(name, *argv, check=True):
    shape.require(run("incus", "config", "get", name, "volatile.uuid", "--project", PROJECT).stdout.strip()
                  == BOXES[name], "GENERATION_CHANGED")
    return run("incus", "exec", name, "--project", PROJECT, "--", *argv, check=check)


def identity(commit):
    build = json.loads(run("/usr/local/bin/boxweave", "build-info").stdout)
    shape.require(build["commit"] == commit, "BUILD_MISMATCH")
    project = shape.query("/1.0/projects/" + PROJECT)
    instances = shape.query("/1.0/instances?recursion=1&project=" + PROJECT)
    shape.require(len(instances) == 2 and all(BOXES.get(i["name"]) == i["config"]["volatile.uuid"]
                  and i["status"] == "Running" for i in instances), "EXACT_RUNNING_FIXTURE_REQUIRED")
    shape.check_inventory(project, instances, "shares", set(BOXES.values()))
    shape.check_filesystem("shares", set(BOXES.values()))
    result = {}
    for name, uuid in BOXES.items():
        state = shape.query("/1.0/instances/" + name + "/state?project=" + PROJECT)
        shape.require(state["status"] == "Running" and state["pid"] > 0, "PID_UNVERIFIED")
        root = shape.VIEWS / uuid
        result[name] = {"uuid": uuid, "pid": state["pid"],
                        "root_mount": run("findmnt", "-n", "--mountpoint", str(root),
                                          "-o", "ID,VFS-OPTIONS,PROPAGATION").stdout.strip()}
    return result


def wait_read(name, rel, expected):
    path = "/mnt/shares/p45-continuity/" + rel
    deadline = time.monotonic() + 25
    while True:
        if expected is None:
            ok = guest(name, "test", "!", "-e", path, check=False).returncode == 0
        else:
            result = guest(name, "cat", path, check=False)
            ok = result.returncode == 0 and result.stdout == expected
        if ok:
            return
        if time.monotonic() >= deadline:
            raise ValueError("CONTENT_TIMEOUT:" + name + ":" + rel)
        time.sleep(0.5)


def check_readonly():
    for name, rel in (("pr293-p42-a", "child"), ("pr293-p42-b", ".")):
        result = guest(name, "touch", "/mnt/shares/p45-continuity/" + rel + "/.probe-write", check=False)
        shape.require(result.returncode != 0 and "Read-only file system" in result.stderr, "WRITE_NOT_REFUSED")


def child_mount():
    return run("findmnt", "-n", "--mountpoint",
               str(shape.VIEWS / BOXES["pr293-p42-a"] / "p45-continuity/child"),
               "-o", "ID,VFS-OPTIONS,PROPAGATION").stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify", "restart"))
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    shape.require(os.geteuid() == 0, "LOCAL_ROOT_REQUIRED")
    before = identity(args.commit)
    a, b = "pr293-p42-a", "pr293-p42-b"
    source = FIXTURE / "source"
    target = generation(a) / "child"
    if args.mode == "prepare":
        FIXTURE.mkdir(mode=0o755)
        for name in BOXES:
            generation(name).mkdir(mode=0o755)
            (generation(name) / "plain.txt").write_text("plain-" + name)
        source.mkdir(mode=0o755)
        (source / "hello.txt").write_text("helloworld")
        target.mkdir(mode=0o755)
        run("mount", "--bind", str(source), str(target))
        wait_read(a, "child/hello.txt", "helloworld")
        wait_read(a, "plain.txt", "plain-" + a)
        wait_read(b, "plain.txt", "plain-" + b)
        wait_read(b, "child/hello.txt", None)
        check_readonly()
        record = {"boxes": identity(args.commit), "child_mount": child_mount(), "source_commit": args.commit}
        (FIXTURE / "witness.json").write_text(json.dumps(record, sort_keys=True))
        print(json.dumps({"result":"PASS","mode":"prepare",**record},sort_keys=True))
        return
    record = json.loads((FIXTURE / "witness.json").read_text())
    shape.require(before == record["boxes"] and child_mount() == record["child_mount"],
                  "NATIVE_PID_OR_MOUNT_CHANGED")
    wait_read(a, "child/hello.txt", "helloworld")
    wait_read(a, "plain.txt", "plain-" + a)
    wait_read(b, "plain.txt", "plain-" + b)
    wait_read(b, "child/hello.txt", None)
    check_readonly()
    if args.mode == "verify":
        print(json.dumps({"result":"PASS","mode":"verify","commit":args.commit,
                          "same_guest_pid":"PASS","same_mount_id":"PASS","readonly":"PASS",
                          "independent_content":"PASS"},sort_keys=True))
        return
    # Observe the durable child record before stopping its producer.
    journal = shape.ROOT / "records" / (BOXES[a] + ".json")
    deadline = time.monotonic() + 25
    while True:
        if journal.is_file() and "p45-continuity/child" in json.loads(journal.read_text())["children"]:
            break
        if time.monotonic() >= deadline:
            raise ValueError("DURABLE_RECORD_MISSING")
        time.sleep(0.5)
    run("systemctl", "stop", LIFECYCLE)
    try:
        shape.require(run("systemctl","is-active",LIFECYCLE,check=False).stdout.strip() == "inactive",
                      "LIFECYCLE_NOT_STOPPED")
        run("umount", str(target))
        wait_read(a, "child/hello.txt", "helloworld")
        wait_read(b, "plain.txt", "plain-" + b)
    finally:
        run("systemctl", "start", LIFECYCLE, "boxweave.service")
    wait_read(a, "child/hello.txt", None)
    wait_read(b, "plain.txt", "plain-" + b)
    shape.require(identity(args.commit) == record["boxes"], "NATIVE_ROOT_CHANGED_AFTER_RESTART")
    shape.require((source / "hello.txt").read_text() == "helloworld", "SOURCE_CHANGED")
    run("mount","--bind",str(source),str(target))
    wait_read(a,"child/hello.txt","helloworld")
    check_readonly()
    shape.require(identity(args.commit) == record["boxes"], "GUEST_RESTARTED")
    print(json.dumps({"result":"PASS","mode":"restart","commit":args.commit,
                      "durable_record":"PASS","stale_child_withdrawal":"PASS","rebind":"PASS",
                      "same_guest_pid":"PASS","source_retained":"PASS"},sort_keys=True))


if __name__ == "__main__":
    main()
