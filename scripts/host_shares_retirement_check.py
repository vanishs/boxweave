"""Reviewed normal full retirement of the exact P4.5 interruption lab.

The normal uninstaller retires both owned Boxes. Operator-owned input
mounts and bytes must survive, while published views must be withdrawn.
No manual native policy, instance, journal, or mount edits.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

PROJECT = "user-1001"
OLD = "4e7969f1-fd79-423e-90c9-820ff97a54b3"
NEW = "12894e6d-4981-4fd5-8835-9be04b090372"
EXPECTED = {"pr293-p45-old": OLD, "pr293-p45-new": NEW}
ROOT = Path("/var/lib/boxweave")
INPUT = ROOT / "shares" / "input" / NEW
VIEWS = ROOT / "shares" / "views"
SOURCE = Path("/root/pr293-p45-history-evidence/shared-source")
EVIDENCE = Path("/root/pr293-p48-retirement-evidence")
BINARY = Path("/usr/local/bin/boxweave")
COMMIT = "eb675242cd151804536471e7193dc17fa0007767"
SHA = "78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d"
RECEIPT = ROOT / "shares" / "default-policy-v1.json"
PREIMAGE = ROOT / "scoped" / "retirement-preimage.json"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(*argv, timeout=60):
    return subprocess.check_output([str(x) for x in argv], text=True, timeout=timeout)


def query(uri):
    return json.loads(run("incus", "query", uri))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def file_identity(path):
    st = path.stat()
    return {"dev": st.st_dev, "ino": st.st_ino, "sha256": digest(path)}


def input_witness():
    return {"plain": file_identity(INPUT / "plain.txt"),
            "source": file_identity(SOURCE / "hello.txt"),
            "bound": file_identity(INPUT / "bind" / "hello.txt"),
            "mount": run("findmnt", "-n", "--mountpoint", INPUT / "bind",
                         "-o", "ID,VFS-OPTIONS,PROPAGATION").strip(),
            "supplement": file_identity(RECEIPT)}


def pid(unit):
    return run("systemctl", "show", "-p", "MainPID", "--value", unit).strip()


def prepare():
    require(digest(BINARY) == SHA and json.loads(run(BINARY, "build-info"))["commit"] == COMMIT,
            "EXACT_BUILD_REQUIRED")
    rows = query("/1.0/instances?recursion=1&project=" + PROJECT)
    require({r["name"]: r["config"]["volatile.uuid"] for r in rows} == EXPECTED and
            all(r["status"] == "Running" for r in rows), "EXACT_RUNNING_LAB_REQUIRED")
    require(set(p.name for p in VIEWS.iterdir()) == {NEW}, "VIEW_INVENTORY_CHANGED")
    require((INPUT / "plain.txt").read_text() == "plain" and
            (SOURCE / "hello.txt").read_text() == "helloworld" and
            run("incus", "exec", "pr293-p45-new", "--project", PROJECT,
                "--", "cat", "/mnt/shares/bind/hello.txt") == "helloworld", "SHARE_MARKER_CHANGED")
    require(not (ROOT / "maintenance" / "boxweave-scoped-retirement-v1.json").exists(),
            "ORIGINAL_RETIREMENT_PRESENT")
    EVIDENCE.mkdir(mode=0o700)
    pre = json.loads(PREIMAGE.read_bytes())
    original = {"inputs": input_witness(), "preimage": pre, "preimage_sha256": digest(PREIMAGE),
                "incus_pid": pid("incus.service"), "controller_pid": pid("boxweave.service")}
    require(original["inputs"]["source"] == original["inputs"]["bound"], "SOURCE_BIND_IDENTITY_MISMATCH")
    (EVIDENCE / "before.json").write_text(json.dumps(original, sort_keys=True))
    print("P48_INPUT_WITNESS_RECORDED", flush=True)


def verify():
    before = json.loads((EVIDENCE / "before.json").read_text())
    require(not BINARY.exists() and not (ROOT / "state").exists() and
            not (ROOT / "scoped").exists(), "CONTROLLER_REMAINS")
    require(not list(VIEWS.iterdir()), "PUBLISHED_VIEW_REMAINS")
    require(input_witness() == before["inputs"], "OPERATOR_INPUT_CHANGED")
    require(not query("/1.0/instances?recursion=1&project=" + PROJECT), "OWNED_BOX_REMAINS")
    require(pid("incus.service") == before["incus_pid"] and pid("incus.service") != "0",
            "INCUS_RESTARTED")
    for unit in ("boxweave.service", "boxweave-scoped-lifecycle.service", "boxweave-scoped-guard.service"):
        require(pid(unit) == "0" and run("systemctl", "show", "-p", "ActiveState", "--value",
                                       unit).strip() == "inactive", "OWNED_SERVICE_REMAINS")
    pre = before["preimage"]
    for uri, want in (("/1.0/projects/" + PROJECT, pre["BeforeProject"]),
                      ("/1.0/profiles/default?project=" + PROJECT, pre["BeforeProfile"])):
        actual = query(uri)
        require(all(actual.get(k) == v for k, v in want.items()), "NATIVE_PREIMAGE_CHANGED")
    audit = json.loads((ROOT / "maintenance" / "boxweave-uninstall-v1-audit.json").read_text())
    require(audit["status"] == "COMPLETE", "RETIREMENT_AUDIT_NOT_COMPLETE")
    archive = audit["result"]
    require(archive["outcome"] == "COMPLETE", "RETIREMENT_NOT_COMPLETE")
    path = Path(archive["retirement_archive"])
    require(path.parent == ROOT / "retired" and
            digest(path / "scoped-original" / "retirement-preimage.json") == before["preimage_sha256"],
            "ORIGINAL_ARCHIVE_CHANGED")
    require((path / "state-ledger.sqlite").is_file() and (path / "drain-receipt.json").is_file(),
            "AUDIT_ARCHIVE_INCOMPLETE")
    print(json.dumps({"result":"PASS", "published_views_withdrawn":True,
                      "input_mount_identity_unchanged":True, "operator_bytes_unchanged":True,
                      "original_native_policy_restored":True, "incus_pid_unchanged":True,
                      "archive": str(path)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify"))
    args = parser.parse_args()
    require(os.geteuid() == 0, "LOCAL_ROOT_REQUIRED")
    os.umask(0o077)
    (prepare if args.mode == "prepare" else verify)()
