#!/usr/bin/env python3
"""Safe CI classification. Unverifiable changes run full CI."""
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


# This is a post-publication optimization, never candidate acceptance.
# The same local, read-only proof is used by all three workflow scopes.
CLOSEOUT_FILES = {"CURRENT_STABLE_RELEASE.md", "V1_PUBLISHED_RELEASE"}


def stable_closeout(base: str) -> bool:
    """Match the exact original stable metadata merge and durable receipt."""
    try:
        from release_closeout import render, selector_ok
        from release_intent import validate_intent
        from release_intent_remote_store import MAX_JOURNAL
        from release_plan import load_json
        from release_version_plan import fingerprint

        head, *parents = git("rev-list", "--parents", "-n", "1", "HEAD").decode().split()
        if len(parents) != 2 or parents[0] != base:
            return False
        branch = parents[1]
        if git("rev-list", "--parents", "-n", "1", branch).decode().split() != [branch, base]:
            return False
        if git("rev-parse", head + "^{tree}") != git("rev-parse", branch + "^{tree}"):
            return False
        raw = git("diff", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff",
                  "-z", base, head, "--").split(b"\0")
        if len(raw) != 5 or raw[-1] != b"":
            return False
        files, before = {}, {}
        for i in (0, 2):
            old, new, _, _, status = raw[i].decode("ascii").split()
            name = raw[i+1].decode("ascii")
            if old != ":100644" or new != "100644" or status != "M" or name not in CLOSEOUT_FILES:
                return False
            for revision, target in ((base, before), (head, files)):
                blob = revision + ":" + name
                if not 0 < int(git("cat-file", "-s", blob)) <= 65536:
                    return False
                target[name] = git("show", blob).decode("utf-8")
        if set(files) != CLOSEOUT_FILES:
            return False
        tag = files["V1_PUBLISHED_RELEASE"]
        if not re.fullmatch(r"v1\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\n", tag):
            return False
        tag = tag[:-1]
        selector_ok(before["V1_PUBLISHED_RELEASE"], tag)
        source = git("rev-parse", "refs/tags/" + tag).decode().strip()
        if git("cat-file", "-t", source) != b"commit\n":
            return False
        git("merge-base", "--is-ancestor", source, base)
        if git("show", source + ":VERSION") != (tag[1:] + "\n").encode():
            return False

        # Full-history checkout fetches the journal ref and tags. A missing,
        # stale or incompatible journal is a full-CI fallback, not permission
        # to infer publication from a branch name or a commit author.
        ref = "refs/remotes/origin/release-intent-journal:journal.json"
        size = int(git("cat-file", "-s", ref))
        if not 0 < size <= MAX_JOURNAL:
            return False
        data = load_json(git("show", ref))
        if data["format"] != 1:
            return False
        matches = [row for key, row in data["intents"].items()
                   if key == row.get("intent_id") and row.get("state") == "PUBLISHED" and row.get("merged_source") == source
                   and row.get("plan", {}).get("tag") == tag]
        if len(matches) != 1:
            return False
        row = validate_intent(matches[0])
        spec = row["closeout"]
        # The push may start before the writer records COMPLETE. MERGE_PENDING
        # binds the already-published receipt, exact branch and base as well.
        if (spec["stage"] not in ("MERGE_PENDING", "COMPLETE")
                or spec["base"] != base or spec["branch_sha"] != branch
                or (spec["stage"] == "COMPLETE" and spec["merged_source"] != head)
                or spec["before"] != before or spec["files"] != files or render(row) != files):
            return False
        key = fingerprint({"intent": row["intent_id"], "base": base,
                           "generation": spec["generation"], "files": files})
        return spec["key"] == key and spec["branch"] == "release-intent/" + key
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError,
            TypeError, KeyError, AttributeError, IndexError, ImportError, RecursionError):
        return False


def classify() -> tuple[bool, str, bool]:
    """Full source gates also check the catalog; docs-only edits check it only when relevant."""
    event = os.environ.get("CI_EVENT_NAME", "")
    ref = os.environ.get("CI_REF", "")
    if event == "workflow_dispatch":
        return True, "MANUAL_FULL", True
    if ref.startswith("refs/heads/release/") or (ref == "refs/heads/v1" and event != "push"):
        return True, "PROTECTED_OR_RELEASE_FULL", True
    try:
        if event == "push":
            base = os.environ.get("CI_BEFORE_SHA", "")
            if not re.fullmatch(r"[a-fA-F0-9]{40}", base) or base == "0" * 40:
                return True, "MISSING_PUSH_BASE", True
            git("cat-file", "-e", base + "^{commit}")
            if ref == "refs/heads/v1":
                if stable_closeout(base):
                    return False, "STABLE_METADATA_CLOSEOUT", False
                return True, "PROTECTED_OR_RELEASE_FULL", True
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
