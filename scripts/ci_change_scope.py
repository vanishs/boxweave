#!/usr/bin/env python3
"""Safe docs-only GitHub Actions classification. Unverifiable changes run full CI."""
from __future__ import annotations

import os
import pathlib
import re
import subprocess


def git(*args: str) -> bytes:
    return subprocess.check_output(("git", *args), stderr=subprocess.DEVNULL)


def is_documentation(path: str) -> bool:
    # Workflow, source, installer and policy/config changes are ALWAYS full.
    if path.startswith(".github/"):
        return False
    return path.lower().endswith((".md", ".markdown", ".mdx", ".rst"))


def docs_only(paths: list[str]) -> bool:
    return bool(paths) and all(is_documentation(path) for path in paths)


def classify() -> tuple[bool, str, bool]:
    """Full source gates also check the catalog; docs-only edits check it only when relevant."""
    event = os.environ.get("CI_EVENT_NAME", "")
    ref = os.environ.get("CI_REF", "")
    if event == "workflow_dispatch":
        return True, "MANUAL_FULL", True
    if ref == "refs/heads/v1" or ref.startswith("refs/heads/release/"):
        return True, "PROTECTED_OR_RELEASE_FULL", True
    try:
        if event == "push":
            base = os.environ.get("CI_BEFORE_SHA", "")
            if not re.fullmatch(r"[a-fA-F0-9]{40}", base) or base == "0" * 40:
                return True, "MISSING_PUSH_BASE", True
            git("cat-file", "-e", base + "^{commit}")
        elif event == "pull_request":
            target = os.environ.get("CI_BASE_REF", "")
            if not target or not re.fullmatch(r"[a-zA-Z0-9._/-]+", target) or ".." in target:
                return True, "MISSING_PR_BASE", True
            base = git("merge-base", "HEAD", "origin/" + target).decode().strip()
        else:
            return True, "UNSUPPORTED_EVENT", True
        paths = [item.decode("utf-8", "surrogateescape") for item in
                 git("diff", "--no-renames", "--name-only", "-z", "--no-ext-diff", base, "HEAD", "--").split(b"\0") if item]
        if not paths:
            return True, "EMPTY_OR_UNVERIFIABLE_DIFF", True
        if docs_only(paths):
            return False, "DOCS_ONLY", "docs/design/MCP_TOOLS.md" in paths
        return True, "SOURCE_OR_WORKFLOW_CHANGED", True
    except (OSError, subprocess.CalledProcessError, UnicodeError):
        return True, "UNVERIFIABLE_DIFF", True


def main() -> None:
    full, reason, catalog = classify()
    catalog_value = str(catalog).lower()
    value = "true" if full else "false"
    print(f"CI_CHANGE_SCOPE={reason} full={value} catalog={catalog_value}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with pathlib.Path(output).open("a", encoding="utf-8") as handle:
            handle.write(f"full={value}\nreason={reason}\ncatalog={catalog_value}\n")


if __name__ == "__main__":
    main()
