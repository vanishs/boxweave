"""Installed P4.1 directory-submount acceptance on a retained disposable L1/L2.

Only creates synthetic directories under a verified generation and a unique
/tmp workspace. Never changes native policy/devices, installed binaries or
existing files. The original test mount remains untouched. No credentials.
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
    test = generation / "p41-directory-probe"
    # Exclusive names protect the retained test fixture and previous runs.
    test.mkdir(mode=0o755)
    workspace = Path(tempfile.mkdtemp(prefix="bw-p41-"))
    active = []
    succeeded = False

    def guest(*argv, check=True):
        shape.require(run("incus", "config", "get", box, "volatile.uuid", "--project", project).stdout.strip()
                      == uuid, "GENERATION_CHANGED")
        return run("incus", "exec", box, "--project", project, "--", *argv, check=check)

    def wait_read(relative, expected):
        target = "/mnt/shares/p41-directory-probe/" + relative
        deadline = time.monotonic() + 15
        while True:
            result = guest("cat", target, check=False)
            if expected is None:
                if guest("test", "!", "-e", target, check=False).returncode == 0:
                    return
            elif result.returncode == 0 and result.stdout == expected:
                return
            if time.monotonic() >= deadline:
                raise ValueError("CONTENT_TIMEOUT:" + relative)
            time.sleep(0.5)

    def bind(source, relative):
        target = test / relative
        shape.require(target.is_dir() and not target.is_symlink()
                      and run("mountpoint", "-q", str(target), check=False).returncode != 0,
                      "TARGET_NOT_EMPTY_MOUNTPOINT")
        run("mount", "--bind", str(source), str(target))
        active.append(relative)

    def unbind(relative):
        run("umount", str(test / relative))
        active.remove(relative)

    try:
        for name, marker in (("a", "alpha"), ("b", "beta"), ("deep", "nested")):
            source = workspace / name
            source.mkdir(mode=0o755)
            (source / "hello.txt").write_text(marker)
        workspace.chmod(0o755)
        (workspace / "a" / "deep").mkdir()
        (test / "a").mkdir()
        (test / "b").mkdir()
        bind(workspace / "a", "a")
        bind(workspace / "b", "b")
        bind(workspace / "deep", "a/deep")
        for rel, content in (("a/hello.txt", "alpha"), ("b/hello.txt", "beta"),
                             ("a/deep/hello.txt", "nested")):
            wait_read(rel, content)
        for rel in ("a", "b", "a/deep"):
            target = "/mnt/shares/p41-directory-probe/" + rel + "/.write-probe"
            result = guest("touch", target, check=False)
            shape.require(result.returncode != 0 and "Read-only file system" in result.stderr, "GUEST_WRITE_NOT_REFUSED")
        (workspace / "deep" / "hello.txt").write_text("edited")
        wait_read("a/deep/hello.txt", "edited")
        unbind("a/deep")
        wait_read("a/deep/hello.txt", None)
        unbind("a")
        wait_read("a/hello.txt", None)
        bind(workspace / "b", "a")
        wait_read("a/hello.txt", "beta")
        wait_read("b/hello.txt", "beta")
        unbind("a")
        unbind("b")
        wait_read("a/hello.txt", None)
        wait_read("b/hello.txt", None)
        shape.check_filesystem("shares", {uuid})
        shape.require(guest("cat", "/mnt/shares/test/hello.txt").stdout == "helloworld", "ORIGINAL_MARKER_CHANGED")
        succeeded = True
        print(json.dumps({"result": "PASS", "multiple_directories": "PASS", "nested_directory": "PASS",
                          "live_edit": "PASS", "withdraw": "PASS", "rebind": "PASS", "readonly": "PASS",
                          "single_file_bind": "NOT_RUN", "commit": commit, "uuid": uuid}, sort_keys=True))
    finally:
        # Only remove our empty underlying placeholders after confirmed
        # success. On a failure keep evidence; never recurse into a mount.
        for rel in reversed(active):
            run("umount", str(test / rel), check=False)
        if succeeded:
            (test / "a").rmdir()
            (test / "b").rmdir()
            test.rmdir()
            for name in ("a", "b", "deep"):
                (workspace / name / "hello.txt").unlink()
            (workspace / "a" / "deep").rmdir()
            for name in ("a", "b", "deep"):
                (workspace / name).rmdir()
            workspace.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--box", required=True)
    parser.add_argument("--uuid", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    probe(args.project, args.box, args.uuid, args.commit)
