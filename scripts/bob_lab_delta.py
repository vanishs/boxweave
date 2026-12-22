#!/usr/bin/env python3
"""Classify a product HEAD movement against an installed lab identity.

Does not rebuild, reinstall or treat a hosted digest as the lab binary.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
TOOLING_PREFIXES = (
    "scripts/bob_",
    "scripts/mcp_lab.py",
    "scripts/mcp_operation.py",
    "scripts/mcp_transfer.py",
    "scripts/test_bob_",
    "scripts/test_mcp_",
    "scripts/test_bwdev_",
    "docs/development/",
    "dev/",
    ".agents/skills/",
    ".claude/skills/",
)


def is_documentation(path):
    if path.startswith(".github/"):
        return False
    return path.lower().endswith((".md", ".markdown", ".mdx", ".rst"))


def is_tooling(path):
    if is_documentation(path):
        return True
    return path.startswith(TOOLING_PREFIXES)


def git_paths(root, base, head):
    root = Path(root)
    if not root.is_absolute() or root != root.resolve():
        raise ValueError("canonical absolute checkout required")
    if not SHA.fullmatch(base) or not SHA.fullmatch(head):
        raise ValueError("exact 40-character commits required")
    raw = subprocess.check_output(
        ["git", "-C", str(root), "diff", "--name-only", "--no-renames",
         "--no-ext-diff", base, head, "--"],
        timeout=30)
    paths = [line for line in raw.decode("utf-8").splitlines() if line]
    return paths


def classify_paths(paths):
    if not isinstance(paths, list) or any(not isinstance(path, str) or not path for path in paths):
        raise ValueError("changed path list required")
    if not paths:
        return "SAME"
    if all(is_documentation(path) for path in paths):
        return "DOCS_ONLY"
    if all(is_tooling(path) for path in paths):
        return "TOOLING_ONLY"
    return "SOURCE_CHANGED"


def classify(*, installed_commit, product_head, paths,
             installed_digest=None, hosted_digest=None):
    if not SHA.fullmatch(installed_commit) or not SHA.fullmatch(product_head):
        raise ValueError("exact 40-character commits required")
    if installed_digest is not None and not DIGEST.fullmatch(installed_digest):
        raise ValueError("installed digest must be 64 hex characters")
    if hosted_digest is not None and not DIGEST.fullmatch(hosted_digest):
        raise ValueError("hosted digest must be 64 hex characters")
    delta = classify_paths(paths)
    gaps = []
    if hosted_digest is not None and installed_digest is not None and hosted_digest == installed_digest:
        gaps.append("hosted_digest_equals_installed")
    elif hosted_digest is not None and installed_digest is None:
        gaps.append("hosted_digest_is_not_lab_identity")
    if installed_commit == product_head:
        action = "REUSE_INSTALLED"
        reuse = True
    elif delta in {"SAME", "DOCS_ONLY"}:
        action = "REUSE_INSTALLED"
        reuse = True
    elif delta == "TOOLING_ONLY":
        action = "REUSE_INSTALLED_REDELIVER_HELPERS"
        reuse = True
    else:
        action = "REBUILD"
        reuse = False
        gaps.append("source_changed")
    if product_head != installed_commit and reuse:
        gaps.append("product_head_moved")
    verdict = "MATCH" if reuse and "hosted_digest_is_not_lab_identity" not in gaps else (
        "OPEN" if reuse else "MISMATCH")
    if "hosted_digest_equals_installed" in gaps:
        verdict = "OPEN"
    return {
        "scope": "LAB_HEAD_DELTA",
        "installed_commit": installed_commit,
        "product_head": product_head,
        "delta": delta,
        "paths": paths,
        "installed_digest": installed_digest,
        "hosted_digest": hosted_digest,
        "reuse_installed": reuse,
        "action": action,
        "gaps": gaps,
        "verdict": verdict,
        "dispatch": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-commit", required=True)
    parser.add_argument("--product-head", required=True)
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--from-commit")
    parser.add_argument("--installed-digest")
    parser.add_argument("--hosted-digest")
    args = parser.parse_args(argv)
    try:
        if args.path and (args.checkout or args.from_commit):
            raise ValueError("use either --path or --checkout/--from-commit")
        if args.checkout is not None or args.from_commit is not None:
            if args.checkout is None or args.from_commit is None:
                raise ValueError("--checkout and --from-commit are required together")
            paths = git_paths(args.checkout, args.from_commit, args.product_head)
        else:
            paths = args.path
            if args.installed_commit != args.product_head and not paths:
                raise ValueError("changed paths required when HEAD moved")
        result = classify(
            installed_commit=args.installed_commit,
            product_head=args.product_head,
            paths=paths,
            installed_digest=args.installed_digest,
            hosted_digest=args.hosted_digest)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "MATCH" else 1
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
