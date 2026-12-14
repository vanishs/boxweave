"""P4.2 installed two-generation synchronization and fault-isolation probe.

Synthetic mounts only inside two independently verified disposable inputs.
No configuration change, service restart, device modification or source
data outside the exclusive fixtures.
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


def probe(project, commit, boxes):
    shape.require(os.geteuid() == 0 and shape.PROJECT.fullmatch(project), "ROOT_PROJECT_REQUIRED")
    names = dict(boxes)
    uuids = set(names.values())
    shape.require(len(names) == len(uuids) == 2 and all(shape.valid_uuid(x) for x in uuids), "TWO_GENERATIONS_REQUIRED")
    build = json.loads(run("/usr/local/bin/boxweave", "build-info").stdout)
    shape.require(build["commit"] == commit, "BUILD_MISMATCH")
    p = shape.query("/1.0/projects/" + project)
    instances = shape.query("/1.0/instances?recursion=1&project=" + project)
    shape.require(len(instances) == 2 and all(names.get(i["name"]) == i["config"]["volatile.uuid"]
                  and i["status"] == "Running" for i in instances), "TWO_DISPOSABLE_RUNNING_BOXES_REQUIRED")
    shape.check_inventory(p, instances, "shares", uuids)
    shape.check_filesystem("shares", uuids)
    a,b = sorted(names, key=names.get)
    workspace = Path(tempfile.mkdtemp(prefix="bw-p42-"))
    workspace.chmod(0o755)
    targets = {}
    sources = {}
    active = {}
    succeeded = False

    def guest(name, *argv, check=True):
        shape.require(run("incus", "config", "get", name, "volatile.uuid", "--project", project).stdout.strip()
                      == names[name], "GENERATION_CHANGED")
        return run("incus", "exec", name, "--project", project, "--", *argv, check=check)

    def wait_read(name, expected):
        path = "/mnt/shares/p42-probe/hello.txt"
        deadline = time.monotonic() + 25
        while True:
            result = guest(name,"cat",path,check=False)
            if expected is None:
                if guest(name,"test","!","-e",path,check=False).returncode == 0:
                    return
            elif result.returncode == 0 and result.stdout == expected:
                return
            if time.monotonic() >= deadline:
                raise ValueError("CONTENT_TIMEOUT:" + name)
            time.sleep(0.5)

    def bind(name):
        run("mount","--bind",str(sources[name]),str(targets[name]))
        active[name] += 1

    def unbind(name):
        run("umount",str(targets[name]))
        active[name] -= 1

    try:
        for name in (a,b):
            source = workspace / name
            source.mkdir(mode=0o755)
            (source / "hello.txt").write_text(name)
            target = shape.ROOT / "input" / names[name] / "p42-probe"
            target.mkdir(mode=0o755)
            sources[name],targets[name],active[name] = source,target,0
        # The stacked source is a deliberately unsupported local topology,
        # not a privileged device or a changed authority boundary. Keep
        # both mounts until the healthy generation has been observed.
        bind(a)
        bind(a)
        bind(b)
        wait_read(b,b)
        wait_read(a,None)
        # Recover A without changing B or restarting either guest.
        unbind(a)
        wait_read(a,a)
        wait_read(b,b)
        for name in (a,b):
            result = guest(name,"touch","/mnt/shares/p42-probe/.write-probe",check=False)
            shape.require(result.returncode != 0 and "Read-only file system" in result.stderr, "GUEST_WRITE_NOT_REFUSED")
        (sources[b] / "hello.txt").write_text("changed-" + b)
        wait_read(b,"changed-" + b)
        wait_read(a,a)
        unbind(a)
        wait_read(a,None)
        wait_read(b,"changed-" + b)
        bind(a)
        wait_read(a,a)
        unbind(a)
        unbind(b)
        wait_read(a,None)
        wait_read(b,None)
        shape.check_filesystem("shares",uuids)
        shape.require((sources[a] / "hello.txt").read_text() == a
                      and (sources[b] / "hello.txt").read_text() == "changed-" + b,"SOURCE_CHANGED")
        succeeded = True
        print(json.dumps({"result":"PASS","commit":commit,"boxes":names,"faulted":a,"healthy":b,
                          "independent_sync":"PASS","fault_recovery":"PASS","readonly":"PASS",
                          "withdraw_rebind":"PASS","source_retained":"PASS"},sort_keys=True))
    finally:
        for name in active:
            while active[name] > 0:
                if run("umount",str(targets[name]),check=False).returncode != 0:
                    break
                active[name] -= 1
        if succeeded:
            for name in (a,b):
                targets[name].rmdir()
                (sources[name] / "hello.txt").unlink()
                sources[name].rmdir()
            workspace.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",required=True)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--box",action="append",required=True,nargs=2)
    args = parser.parse_args()
    probe(args.project,args.commit,args.box)
