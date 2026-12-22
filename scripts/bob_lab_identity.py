#!/usr/bin/env python3
"""Read-only lab or checkout identity. Reports observations; does not authorize effects."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
MODE = re.compile(r"0[0-7]{3}")
MAX_FILE = 512 * 1024 * 1024


def file_digest(path, limit=MAX_FILE):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute path required")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        before = os.fstat(src.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size < 0 or before.st_size > limit:
            raise ValueError("invalid regular file size")
        whole = hashlib.sha256()
        count = 0
        for block in iter(lambda: src.read(1024 * 1024), b""):
            count += len(block)
            if count > limit:
                raise ValueError("file exceeds byte budget")
            whole.update(block)
        after = os.fstat(src.fileno())
        if (count != before.st_size or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("file changed during observation")
        mode = stat.S_IMODE(before.st_mode)
    return {"path": str(path), "size": count, "sha256": whole.hexdigest(),
            "mode": format(mode, "04o")}


def git_identity(root):
    root = Path(root)
    if not root.is_absolute() or root != root.resolve():
        raise ValueError("canonical absolute checkout required")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args],
                                       timeout=30, text=True).strip()
    if git("rev-parse", "--show-toplevel") != str(root):
        raise ValueError("path is not the checkout root")
    commit = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    dirty = git("status", "--porcelain", "--untracked-files=all")
    if not SHA.fullmatch(commit) or not SHA.fullmatch(tree):
        raise ValueError("invalid source identity")
    return {"root": str(root), "commit": commit, "tree": tree,
            "dirty": bool(dirty)}


def build_info(binary):
    try:
        raw = subprocess.check_output([str(binary), "build-info"], timeout=15,
                                      stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return {"raw": raw.decode("utf-8", "replace")[:4096]}
    return value if isinstance(value, dict) else {"value": value}


def observe(*, checkout=None, binary=None, files=()):
    report = {
        "scope": "LAB_IDENTITY_OBSERVATION",
        "hostname": platform.node(),
        "uid": os.getuid(),
        "machine": platform.machine(),
        "system": platform.system(),
    }
    os_release = Path("/etc/os-release")
    if os_release.is_file():
        fields = {}
        for line in os_release.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                fields[key] = value.strip().strip('"')
        report["os"] = {k: fields[k] for k in ("ID", "VERSION_ID", "VERSION_CODENAME")
                        if k in fields}
    if checkout is not None:
        report["checkout"] = git_identity(checkout)
    if binary is not None:
        record = file_digest(binary)
        record["build_info"] = build_info(binary)
        report["binary"] = record
    if files:
        report["files"] = [file_digest(path) for path in files]
    return report


def checkout_status(root, expect_commit=None):
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("canonical absolute checkout required")
    if expect_commit is not None and not SHA.fullmatch(expect_commit):
        raise ValueError("expected commit must be a 40-character SHA")
    result = {
        "scope": "LAB_CHECKOUT_STATUS",
        "path": str(root),
        "expect_commit": expect_commit,
        "build_ready": False,
        "dispatch": False,
    }
    git_dir = root / ".git"
    if not root.exists() or not git_dir.exists():
        result["status"] = "MISSING"
        return result
    try:
        identity = git_identity(root.resolve())
    except (OSError, ValueError, subprocess.SubprocessError):
        result["status"] = "MISSING"
        return result
    result["checkout"] = identity
    if identity.get("dirty"):
        result["status"] = "DIRTY"
        return result
    if expect_commit is not None and identity.get("commit") != expect_commit:
        result["status"] = "WRONG_COMMIT"
        return result
    result["status"] = "MATCH"
    result["build_ready"] = expect_commit is not None
    return result


def check(report, *, expect_commit=None, expect_sha256=None, expect_mode=None,
          expect_build_commit=None, require_clean=False):
    mismatches = []
    if expect_commit is not None:
        if not SHA.fullmatch(expect_commit):
            raise ValueError("expected commit must be a 40-character SHA")
        actual = (report.get("checkout") or {}).get("commit")
        if actual != expect_commit:
            mismatches.append("commit")
        if require_clean and (report.get("checkout") or {}).get("dirty"):
            mismatches.append("dirty")
    if expect_build_commit is not None:
        if not SHA.fullmatch(expect_build_commit):
            raise ValueError("expected build commit must be a 40-character SHA")
        info = (report.get("binary") or {}).get("build_info")
        actual = info.get("commit") if isinstance(info, dict) else None
        if actual != expect_build_commit:
            mismatches.append("build_commit")
    records = []
    if "binary" in report:
        records.append(report["binary"])
    records.extend(report.get("files") or [])
    if expect_sha256 is not None:
        if not DIGEST.fullmatch(expect_sha256):
            raise ValueError("expected SHA-256 must be 64 hex characters")
        if not records or any(row["sha256"] != expect_sha256 for row in records):
            mismatches.append("sha256")
    if expect_mode is not None:
        if not MODE.fullmatch(expect_mode):
            raise ValueError("expected mode must be a four-digit octal such as 0755")
        if not records or any(row["mode"] != expect_mode for row in records):
            mismatches.append("mode")
    report = dict(report)
    report["mismatches"] = mismatches
    report["verdict"] = "MATCH" if not mismatches else "MISMATCH"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--file", type=Path, action="append", default=[])
    parser.add_argument("--expect-commit")
    parser.add_argument("--expect-sha256")
    parser.add_argument("--expect-mode")
    parser.add_argument("--expect-build-commit")
    parser.add_argument("--require-clean", action="store_true")
    parser.add_argument("--checkout-status", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.checkout_status:
            if args.checkout is None:
                raise ValueError("--checkout-status requires --checkout")
            report = checkout_status(args.checkout, args.expect_commit)
            print(json.dumps(report, indent=2, sort_keys=True))
            return 0 if report["status"] == "MATCH" and (
                args.expect_commit is None or report["build_ready"]) else 1
        if args.expect_build_commit and args.binary is None:
            raise ValueError("expected build commit requires --binary")
        if not (args.checkout or args.binary or args.file):
            report = observe()
        else:
            report = observe(checkout=args.checkout, binary=args.binary, files=args.file)
        if (args.expect_commit or args.expect_sha256 or args.expect_mode
                or args.expect_build_commit or args.require_clean):
            report = check(report, expect_commit=args.expect_commit,
                           expect_sha256=args.expect_sha256, expect_mode=args.expect_mode,
                           expect_build_commit=args.expect_build_commit,
                           require_clean=args.require_clean)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report.get("verdict", "MATCH") == "MATCH" else 1
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
