"""Shared source-check helpers; no remote evidence or release authorization."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root).strip().decode()


def check_shell(root):
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "*.sh", ".githooks/pre-*"], cwd=root
    )
    for path in files.split(b"\0"):
        if path:
            subprocess.run(["sh", "-n", "./" + os.fsdecode(path)], cwd=root, check=True)


def align_s1(root, event_sha, exact_head, event, quality_covered):
    """Keep the original merge checkout unless same-run quality covers its tree.

    With an identical tree, run the remaining S1 assertions on the exact
    canonical head. A changed or unprovable merge tree retains the original
    complete S1 source checks. Only the caller supplies the same-run
    dependency; this helper grants no historical evidence reuse.
    """
    for sha in (event_sha, exact_head):
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("expected exact 40-character source SHA")
    current = git(root, "rev-parse", "HEAD")
    if current != event_sha:
        raise ValueError("S1 event checkout mismatch")
    if git(root, "status", "--porcelain"):
        raise ValueError("S1 checkout must be clean")
    if not quality_covered:
        return False, "STANDALONE"
    if current == exact_head:
        return True, "EXACT_HEAD"
    if event != "pull_request":
        return False, "DISTINCT_EVENT_SOURCE"
    try:
        parent = git(root, "rev-parse", "HEAD^2")
        same_tree = git(root, "rev-parse", "HEAD^{tree}") == git(root, "rev-parse", exact_head + "^{tree}")
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        return False, "UNVERIFIED_MERGE_TREE"
    if parent != exact_head or not same_tree:
        return False, "DISTINCT_MERGE_TREE_OR_PARENT"
    subprocess.run(["git", "checkout", "--detach", exact_head], cwd=root, check=True)
    if git(root, "rev-parse", "HEAD") != exact_head or git(root, "status", "--porcelain"):
        raise ValueError("S1 exact source alignment failed")
    return True, "IDENTICAL_MERGE_TREE_ALIGNED_TO_EXACT_HEAD"


def distribution_markers(root):
    shell = (root / "scripts/s2_p1_bound_create_receipt_fault.sh").read_text()
    probe = (root / "scripts/s2_p1_bound_create_receipt_fault_probe.go").read_text()
    markers = re.findall(r"grep -Fqx (S4_A_[A-Z0-9_]+)=PASS", shell)
    if len(markers) < 3 or not all(f'"{marker}=PASS"' in probe for marker in markers):
        raise ValueError("S2 probe/shell witness marker mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("shell", "s1-align", "distribution-markers"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.check == "shell":
        check_shell(root)
    elif args.check == "distribution-markers":
        distribution_markers(root)
    else:
        covered, reason = align_s1(
            root, os.environ["EVENT_SHA"], os.environ["EXACT_HEAD"],
            os.environ.get("GITHUB_EVENT_NAME", ""), os.environ.get("QUALITY_COVERED") == "true",
        )
        value = str(covered).lower()
        print(f"S1_COMMON_SOURCE={reason} covered={value}")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"covered={value}\n")


if __name__ == "__main__":
    main()
