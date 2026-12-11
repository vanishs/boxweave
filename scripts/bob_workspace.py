"""Exact-source local workspace preparation and development build/test receipts."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
CHECKS = {
    "mcp-python": "test_mcp*.py",
    "artifact-handoff": "test_artifact_handoff.py",
    "bob": "test_bwdev_bob*.py",
    "workspace": "test_bob_*.py",
}
MAX_FILE = 512 * 1024 * 1024


def absolute(path):
    p = Path(path)
    if not p.is_absolute() or p != p.resolve():
        raise ValueError("canonical absolute path required")
    return p


def file_record(path, limit=MAX_FILE):
    path = absolute(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        before = os.fstat(src.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("invalid regular file size")
        whole = hashlib.sha256()
        count = 0
        for block in iter(lambda: src.read(1024*1024), b""):
            count += len(block)
            if count > limit:
                raise ValueError("file exceeds byte budget")
            whole.update(block)
        after = os.fstat(src.fileno())
        if (count != before.st_size or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("file changed during observation")
    return {"path": str(path), "size": count, "sha256": whole.hexdigest()}


MAX_WRAPPER = 1024 * 1024


def _wrapper_bytes(record):
    with os.fdopen(os.open(record["path"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != record["size"]:
            raise ValueError("maintenance source changed during observation")
        raw = stream.read(MAX_WRAPPER + 1)
    if len(raw) != record["size"] or hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError("maintenance source changed during observation")
    return raw


def wrapper_record(root, name="install.sh"):
    """Bind the checkout entrypoint and the implementation it uses.

    The old inline installer has no separate core. A core-backed source
    must use the canonical launcher or exact historical rendering.
    This is checkout source evidence, not standalone packaging or approval.
    """
    root = absolute(root)
    if name not in ("install.sh", "uninstall.sh"):
        raise ValueError("unsupported maintenance wrapper")
    record = file_record(root / name, MAX_WRAPPER)
    if name == "install.sh":
        from generate_install_wrapper import render, SOURCE_LAUNCHER
        core_path = root / "scripts/install_core.py"
        raw = _wrapper_bytes(record)
        generated = b"# Generated from scripts/install_core.py; do not edit directly." in raw.splitlines()
        if not generated and raw != SOURCE_LAUNCHER and not os.path.lexists(core_path):
            return record
        core = file_record(core_path, MAX_WRAPPER)
        data = _wrapper_bytes(core)
        try:
            expected = render(data)
        except SyntaxError as exc:
            raise ValueError("invalid installer core") from exc
        if raw != expected and raw != SOURCE_LAUNCHER:
            raise ValueError("installer wrapper differs from its core; regenerate")
    else:
        core = file_record(root / "scripts/uninstall_core.py", MAX_WRAPPER)
    return {**record, "core": core}


def portable_wrapper(record):
    """Keep byte identity, not sender-local paths, in portable receipts."""
    result = {k: record[k] for k in ("size", "sha256")}
    if "core" in record:
        result["core"] = {k: record["core"][k] for k in ("size", "sha256")}
    return result


def wrapper_matches(actual, expected):
    if not isinstance(expected, dict):
        return False
    try:
        return portable_wrapper(actual) == portable_wrapper(expected)
    except (TypeError, KeyError):
        return False


def read_reviewed_object(path, expected, *, limit=65536):
    """Parse only the exact bounded regular-file bytes reviewed by the caller."""
    if not isinstance(expected,str) or not DIGEST.fullmatch(expected):
        raise ValueError("reviewed receipt SHA-256 required")
    path=absolute(path)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:
            raise ValueError("invalid receipt size")
        raw=stream.read(limit+1)
    if len(raw)!=info.st_size or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("receipt bytes differ")
    def unique(pairs):
        value={}
        for key,item in pairs:
            if key in value:
                raise ValueError("duplicate receipt key")
            value[key]=item
        return value
    value=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(value,dict):
        raise ValueError("invalid receipt")
    return value


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=30, text=True).strip()


def source_identity(root, expected):
    root = absolute(root)
    if not isinstance(expected, str) or not SHA.fullmatch(expected):
        raise ValueError("expected exact source commit required")
    if (git(root, "rev-parse", "--show-toplevel") != str(root)
            or git(root, "rev-parse", "HEAD") != expected
            or git(root, "status", "--porcelain", "--untracked-files=all")):
        raise ValueError("source must be the exact clean checkout")
    tree = git(root, "rev-parse", "HEAD^{tree}")
    if not SHA.fullmatch(tree):
        raise ValueError("invalid source tree")
    return {"commit": expected, "tree": tree, "root": str(root)}


def prepare_bundle(bundle, expected_digest, destination, commit):
    """Clone an explicitly reviewed local source bundle into a new workspace."""
    if not isinstance(commit, str) or not SHA.fullmatch(commit):
        raise ValueError("expected exact source commit required")
    if not isinstance(expected_digest, str) or not DIGEST.fullmatch(expected_digest):
        raise ValueError("reviewed bundle SHA-256 required")
    source = file_record(bundle)
    dest = absolute(destination)
    if source["sha256"] != expected_digest or dest.exists():
        raise ValueError("bundle digest mismatch or destination exists")
    # No remote URLs, recursive submodules, credential lookup or arbitrary argv.
    subprocess.run(["git", "clone", "--no-checkout", "--", source["path"], str(dest)],
                   check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(dest), "checkout", "--detach", commit],
                   check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if file_record(bundle) != source:
        raise ValueError("source bundle changed")
    return source_identity(dest, commit)


def export_bundle(root, commit, directory):
    """Export one exact reviewed HEAD and its reachable history to a private directory."""
    identity = source_identity(root, commit)
    if git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("complete non-shallow source history required")
    directory = new_directory(directory, outside=root)
    bundle = directory/"source.bundle"
    subprocess.run(["git", "-C", str(root), "bundle", "create", str(bundle), "HEAD"],
                   check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bundle.chmod(0o600)
    if git(root, "bundle", "list-heads", str(bundle)).splitlines() != [commit+" HEAD"]:
        raise ValueError("unexpected exported refs")
    if source_identity(root,commit)!=identity:
        raise ValueError("source changed during export")
    result={"scope":"PORTABLE_SOURCE_BUNDLE","verdict":"PASS","source":identity,
            "bundle":file_record(bundle)}
    write_json(directory/"index.json",result)
    return result


def import_bundle_receipt(receipt_path, receipt_sha256, bundle, directory, commit):
    """Verify received bytes and exact tree, then prepare a new checkout.

    Sender paths are evidence only. The recipient chooses both local paths.
    """
    receipt=read_reviewed_object(receipt_path,receipt_sha256)
    origin=receipt.get("source")
    expected=receipt.get("bundle")
    if (receipt.get("scope")!="PORTABLE_SOURCE_BUNDLE" or receipt.get("verdict")!="PASS"
            or not isinstance(origin,dict) or not isinstance(expected,dict)
            or not isinstance(commit,str) or not SHA.fullmatch(commit)
            or origin.get("commit")!=commit or not isinstance(origin.get("tree"),str)
            or not SHA.fullmatch(origin["tree"])):
        raise ValueError("invalid exact source receipt")
    actual=file_record(bundle)
    if any(actual[k]!=expected.get(k) for k in ("size","sha256")):
        raise ValueError("received bundle bytes differ")
    directory=new_directory(directory)
    result=prepare_bundle(bundle,actual["sha256"],directory/"checkout",commit)
    if result["tree"]!=origin["tree"] or file_record(bundle)!=actual:
        raise ValueError("received tree or bundle differs")
    report={"scope":"LOCAL_SOURCE_RECEIPT_PREPARATION","verdict":"PASS",
            "source":result,"source_receipt_sha256":receipt_sha256,"bundle":actual}
    write_json(directory/"index.json",report)
    return report


def new_directory(directory, *, outside=None):
    directory = absolute(directory)
    if outside is not None and directory.is_relative_to(absolute(outside)):
        raise ValueError("evidence must be outside source checkout")
    directory.mkdir(mode=0o700, exist_ok=False)
    return directory


def write_json(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(value, out, indent=2, sort_keys=True)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())


def invoke(root, argv, log, *, timeout, env=None, input_bytes=None):
    started = time.monotonic()
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        try:
            proc = subprocess.run(argv, cwd=root, stdout=out, stderr=subprocess.STDOUT,
                                  timeout=timeout, env=env, input=input_bytes, check=False)
            code, verdict = proc.returncode, "PASS" if proc.returncode == 0 else "FAIL"
        except subprocess.TimeoutExpired:
            code, verdict = None, "TIMEOUT"
        except OSError:
            code, verdict = None, "UNAVAILABLE"
    return {"verdict": verdict, "exit_code": code, "elapsed_seconds": round(time.monotonic()-started,3),
            "log": str(log)}


def workspace(root, commit, directory, *, checks=(), build=False):
    """Run selected existing checks and build once; never install or publish."""
    root = absolute(root)
    if (not checks and not build) or len(checks) != len(set(checks)) or not set(checks) <= CHECKS.keys():
        raise ValueError("select known distinct workspace checks and/or build")
    identity = source_identity(root, commit)
    directory = new_directory(directory, outside=root)
    report = {"scope": "LOCAL_SOURCE_DEVELOPMENT_ONLY", "source": identity,
              "stages": [], "verdict": "PASS"}
    for name in checks:
        result = invoke(root, [sys.executable, "dev/harness/check_runner.py", CHECKS[name]],
                        directory/(name+".log"), timeout=300)
        report["stages"].append({"id": name, **result})
        if result["verdict"] != "PASS":
            report["verdict"] = result["verdict"]
            break
        source_identity(root, commit)
    if build and report["verdict"] == "PASS":
        wrapper = wrapper_record(root)
        # Reuse the actual source build recipe, with local temporary storage.
        version = (root/"VERSION").read_text().strip()
        if not re.fullmatch(r"1\.[0-9]+\.[0-9]+", version):
            raise ValueError("unsupported local build version")
        toolchain = re.findall(r"^go (\d+\.\d+\.\d+)$", (root/"go.mod").read_text(), re.M)
        if len(toolchain) != 1:
            raise ValueError("exact Go pin required")
        env = dict(os.environ, GOTOOLCHAIN="go"+toolchain[0], CGO_ENABLED="1", RUNNER_TEMP=str(directory))
        probe = subprocess.check_output(["go", "env", "GOVERSION", "GOOS", "GOARCH", "CGO_ENABLED"],
                                        cwd=root, env=env, timeout=120, text=True).splitlines()
        if probe[:2] != ["go"+toolchain[0], "linux"] or len(probe)!=4 or probe[2] not in ("amd64","arm64") or probe[3]!="1":
            raise ValueError("pinned local Linux CGO toolchain unavailable")
        binary = directory/"boxweave-local"
        result = invoke(root, [sys.executable, "scripts/ci_candidate_build.py", version, commit, probe[2], str(binary)],
                        directory/"build.log", timeout=600, env=env)
        report["stages"].append({"id":"build", **result})
        report["verdict"] = result["verdict"]
        if result["verdict"] == "PASS":
            source_identity(root, commit)
            info = json.loads(subprocess.check_output([str(binary),"build-info"], timeout=30))
            if info.get("commit") != commit or info.get("version") != version:
                raise ValueError("candidate build identity mismatch")
            if wrapper_record(root) != wrapper:
                raise ValueError("installer wrapper or core changed during build")
            report["candidate"] = {**file_record(binary), "version":version, "commit":commit,
                                   "architecture":probe[2], "wrapper":wrapper}
    write_json(directory/"index.json", report)
    return report
