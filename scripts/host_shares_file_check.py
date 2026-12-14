"""Installed P4.1 regular-file bind acceptance for one disposable running Box.

Creates only synthetic regular files and exclusive placeholders in the exact
generation. Never changes devices, Project policy, credentials or service
configuration. The existing watcher must publish every change automatically.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import host_shares_check as shape


def run(*argv, check=True):
    return subprocess.run(argv, check=check, capture_output=True, text=True, timeout=30)


def probe(project, box, uuid, commit):
    shape.require(os.geteuid() == 0, "LOCAL_ROOT_REQUIRED")
    shape.require(shape.PROJECT.fullmatch(project) and shape.valid_uuid(uuid), "IDENTITY_INVALID")
    build = json.loads(run("/usr/local/bin/boxweave", "build-info").stdout)
    shape.require(build["commit"] == commit, "BUILD_MISMATCH")
    p = shape.query("/1.0/projects/" + project)
    instances = shape.query("/1.0/instances?recursion=1&project=" + project)
    shape.require(len(instances) == 1 and instances[0]["name"] == box
                  and instances[0]["status"] == "Running", "DISPOSABLE_RUNNING_BOX_REQUIRED")
    shape.check_inventory(p, instances, "shares", {uuid})
    shape.check_filesystem("shares", {uuid})
    generation = shape.ROOT / "input" / uuid
    test = generation / "p41-file-probe"
    test.mkdir(mode=0o755)
    workspace = Path(tempfile.mkdtemp(prefix="bw-p41-file-"))
    workspace.chmod(0o755)
    first, second = workspace / "first.txt", workspace / "second.txt"
    target = test / "marker.txt"
    guest_path = "/mnt/shares/p41-file-probe/marker.txt"
    pub = shape.VIEWS / uuid / "p41-file-probe" / "marker.txt"
    active = False
    succeeded = False

    def guest(*argv, check=True):
        shape.require(run("incus", "config", "get", box, "volatile.uuid", "--project", project).stdout.strip()
                      == uuid, "GENERATION_CHANGED")
        return run("incus", "exec", box, "--project", project, "--", *argv, check=check)

    def wait_read(expected):
        deadline = time.monotonic() + 20
        while True:
            result = guest("cat", guest_path, check=False)
            if result.returncode == 0 and result.stdout == expected:
                return
            if time.monotonic() >= deadline:
                raise ValueError("GUEST_CONTENT_TIMEOUT")
            time.sleep(0.5)

    def bind(source):
        nonlocal active
        shape.require(not active and target.is_file() and not target.is_symlink()
                      and run("mountpoint", "-q", str(target), check=False).returncode != 0,
                      "TARGET_MOUNT_CONFLICT")
        run("mount", "--bind", str(source), str(target))
        active = True

    def unbind():
        nonlocal active
        run("umount", str(target))
        active = False

    def check_readonly(expected, source):
        shape.check_filesystem("shares", {uuid})
        fields = run("findmnt", "--mountpoint", str(pub), "-n", "-o", "VFS-OPTIONS").stdout.strip().split(",")
        shape.require({"ro", "nosuid", "nodev"} <= set(fields), "HOST_VIEW_FLAGS")
        local = source.stat()
        published = pub.stat()
        shape.require((local.st_dev, local.st_ino) == (published.st_dev, published.st_ino),
                      "PUBLISHED_FILE_IDENTITY")
        result = guest("sh", "-c", 'printf denied > "$1"', "p41", guest_path, check=False)
        shape.require(result.returncode != 0 and "Read-only file system" in result.stderr,
                      "GUEST_WRITE_NOT_REFUSED")
        shape.require(source.read_text() == expected, "SOURCE_CHANGED")
        wait_read(expected)

    try:
        first.write_text("helloworld")
        second.write_text("replacement")
        target.write_text("placeholder")
        for path in (first, second, target):
            path.chmod(0o644)
        wait_read("placeholder")
        bind(first)
        wait_read("helloworld")
        check_readonly("helloworld", first)
        first.write_text("host-edited")
        wait_read("host-edited")
        unbind()
        wait_read("placeholder")
        shape.require(run("mountpoint", "-q", str(pub), check=False).returncode != 0,
                      "PUBLISHED_FILE_NOT_WITHDRAWN")
        bind(second)
        wait_read("replacement")
        check_readonly("replacement", second)
        unbind()
        wait_read("placeholder")
        shape.require(run("mountpoint", "-q", str(pub), check=False).returncode != 0,
                      "PUBLISHED_FILE_NOT_WITHDRAWN")
        shape.check_filesystem("shares", {uuid})
        shape.require(first.read_text() == "host-edited" and second.read_text() == "replacement",
                      "SOURCE_NOT_PRESERVED")
        succeeded = True
        print(json.dumps({"result": "PASS", "single_file_bind": "PASS", "live_edit": "PASS",
                          "readonly": "PASS", "withdraw": "PASS", "rebind": "PASS",
                          "source_retained": "PASS", "commit": commit, "uuid": uuid}, sort_keys=True))
    finally:
        if active:
            run("umount", str(target), check=False)
        if succeeded:
            target.unlink()
            test.rmdir()
            first.unlink()
            second.unlink()
            workspace.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--box", required=True)
    parser.add_argument("--uuid", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    probe(args.project, args.box, args.uuid, args.commit)
