#!/usr/bin/env python3
"""Safe CI classification. Unverifiable changes run full CI."""
from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys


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


def stable_closeout(base: str, *, pr=None) -> bool:
    """Match the original receipt and exact metadata PR or protected merge.

    A PR is checked against its immutable event base, not the moving v1
    ref: later same-run finalize jobs may start after the original merge.
    The writer still checks the live base and expected head before merging.
    """
    try:
        from release_closeout import render, selector_ok
        from release_intent import validate_intent
        from release_intent_remote_store import MAX_JOURNAL
        from release_plan import load_json
        from release_version_plan import fingerprint
        from release_repository import PRODUCTION, require_plan

        head, *parents = git("rev-list", "--parents", "-n", "1", "HEAD").decode().split()
        if pr is not None:
            if parents != [base] or pr["head"]["sha"] != head or pr["base"]["sha"] != base:
                return False
            branch = head
        else:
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
        require_plan(row["plan"], PRODUCTION)
        spec = row["closeout"]
        # A creation event can precede the writer's recorded PR number.
        # PR_PENDING already binds the original exact branch and receipt.
        # The protected push can likewise precede COMPLETE readback.
        stages = ("PR_PENDING", "MERGE_PENDING", "COMPLETE") if pr is not None else ("MERGE_PENDING", "COMPLETE")
        if (spec["stage"] not in stages
                or spec["base"] != base or spec["branch_sha"] != branch
                or (pr is None and spec["stage"] == "COMPLETE" and spec["merged_source"] != head)
                or spec["before"] != before or spec["files"] != files or render(row) != files):
            return False
        key = fingerprint({"intent": row["intent_id"], "base": base,
                           "generation": spec["generation"], "files": files})
        if spec["key"] != key or spec["branch"] != "release-intent/" + key:
            return False
        if pr is not None:
            number = pr["number"]
            if (type(number) is not int or number <= 0 or pr["base"]["ref"] != "v1"
                    or pr["head"]["repo"]["id"] != PRODUCTION.id or pr["base"]["repo"]["id"] != PRODUCTION.id
                    or pr["head"]["ref"] != spec["branch"] or pr["body"] != "BoxWeave release intent: " + key
                    or pr.get("state") != "open" or pr.get("draft") is not False
                    or (spec["stage"] != "PR_PENDING" and spec["pr_number"] != number)):
                return False
        return True
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError,
            TypeError, KeyError, AttributeError, IndexError, ImportError, RecursionError):
        return False


def stable_closeout_pr() -> bool:
    """Only the actual same-repository PR event can use the closeout receipt."""
    try:
        from release_plan import load_json
        from release_repository import PRODUCTION
        path = pathlib.Path(os.environ["GITHUB_EVENT_PATH"])
        with path.open("rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            return False
        event = load_json(raw)
        if event["repository"]["id"] != PRODUCTION.id:
            return False
        pr = event["pull_request"]
        base = pr["base"]["sha"]
        if not isinstance(base, str) or not re.fullmatch(r"[a-f0-9]{40}", base):
            return False
        return stable_closeout(base, pr=pr)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, ImportError, RecursionError):
        return False


def stable_version_preparation_pr() -> bool:
    """Defer only the redundant development native matrix of an exact
    Stable release-owned VERSION PR. This is not native acceptance.

    The required source gate remains full and the actual prepared Stable
    candidate must pass all original release-native lanes independently.
    """
    try:
        from release_plan import load_json
        from release_intent import validate_intent
        from release_intent_remote_store import MAX_JOURNAL
        from release_repository import PRODUCTION, require_plan
        if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
            return False
        with pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).open("rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            return False
        event = load_json(raw)
        pr = event["pull_request"]
        base, head = pr["base"]["sha"], pr["head"]["sha"]
        branch = pr["head"]["ref"]
        match = re.fullmatch(r"release-intent/([a-f0-9]{64})", branch)
        if (event["repository"]["id"] != PRODUCTION.id or not match
                or pr["base"]["ref"] != "v1"
                or pr["base"]["repo"]["id"] != PRODUCTION.id or pr["head"]["repo"]["id"] != PRODUCTION.id
                or pr["body"] != "BoxWeave release intent: " + match[1]
                or pr.get("state") != "open" or pr.get("draft") is not False
                or type(pr["number"]) is not int or pr["number"] <= 0
                or not all(isinstance(x, str) and re.fullmatch(r"[a-f0-9]{40}", x) for x in (base, head))):
            return False
        if git("rev-list", "--parents", "-n", "1", "HEAD").decode().split() != [head, base]:
            return False
        raw = git("diff", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff",
                  "-z", base, head, "--").split(b"\0")
        if len(raw) != 3 or raw[1:] != [b"VERSION", b""]:
            return False
        old_mode, new_mode, _, _, status = raw[0].decode("ascii").split()
        if (old_mode, new_mode, status) != (":100644", "100644", "M"):
            return False
        journal = "refs/remotes/origin/release-intent-journal:journal.json"
        if not 0 < int(git("cat-file", "-s", journal)) <= MAX_JOURNAL:
            return False
        data = load_json(git("show", journal))
        if data["format"] != 1:
            return False
        row = validate_intent(data["intents"][match[1]])
        plan = row["plan"]
        require_plan(plan, PRODUCTION)
        if (row["intent_id"] != match[1] or row["branch"] != branch
                or row["source"] != base or row["branch_sha"] != head
                or row["state"] not in ("PR_PENDING", "PR_READY", "MERGE_PENDING",
                                        "SOURCE_READY", "PUBLISHING", "PUBLISHED")
                or (row["state"] != "PR_PENDING" and row["pr_number"] != pr["number"])
                or plan["channel"] != "stable" or plan["version_change"] is not True
                or plan["version_pr"] != {"base": "v1", "expected_base_sha": base,
                                           "files": {"VERSION": plan["version"] + "\n"}}):
            return False
        if not 0 < int(git("cat-file", "-s", head + ":VERSION")) <= 64:
            return False
        if git("show", head + ":VERSION") != (plan["version"] + "\n").encode():
            return False
        protected = git("rev-parse", "origin/v1").decode().strip()
        if protected == base:
            return True
        # A delayed scope job can observe the already-integrated original.
        # No arbitrary later source or stale-base PR is eligible.
        return (protected == row.get("merged_source")
                and git("rev-list", "--parents", "-n", "1", protected).decode().split() == [protected, base, head]
                and git("rev-parse", protected + "^{tree}") == git("rev-parse", head + "^{tree}"))
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError,
            TypeError, KeyError, AttributeError, IndexError, ImportError, RecursionError):
        return False


def stable_version_preparation_push() -> bool:
    """Omit only speculative RC.1 builds on the exact protected VERSION merge.

    The release journal may still be MERGE_PENDING while the merge push
    starts. Its already-authorized branch and PR, exact two-parent commit,
    and identical regular VERSION-only tree establish the narrow scope.
    This is neither protected Quality nor prepared Stable acceptance.
    """
    try:
        from release_plan import load_json
        from release_intent import validate_intent
        from release_intent_remote_store import MAX_JOURNAL
        from release_repository import PRODUCTION, require_plan

        if (os.environ.get("GITHUB_EVENT_NAME") != "push"
                or os.environ.get("GITHUB_REF") != "refs/heads/v1"
                or os.environ.get("GITHUB_REF_PROTECTED") != "true"
                or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
            return False
        with pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).open("rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            return False
        event = load_json(raw)
        base, head = event["before"], event["after"]
        if (event["repository"]["id"] != PRODUCTION.id
                or event["ref"] != "refs/heads/v1"
                or event.get("forced") is not False
                or event.get("created") is not False
                or event.get("deleted") is not False
                or os.environ.get("GITHUB_SHA") != head
                or not all(isinstance(x, str) and re.fullmatch(r"[a-f0-9]{40}", x)
                           and x != "0" * 40 for x in (base, head))):
            return False
        parents = git("rev-list", "--parents", "-n", "1", "HEAD").decode().split()
        if len(parents) != 3 or parents[:2] != [head, base]:
            return False
        branch = parents[2]
        if (git("rev-list", "--parents", "-n", "1", branch).decode().split() != [branch, base]
                or git("rev-parse", head + "^{tree}") != git("rev-parse", branch + "^{tree}")
                or git("rev-parse", "origin/v1").decode().strip() != head):
            return False
        raw = git("diff", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff",
                  "-z", base, head, "--").split(b"\0")
        if len(raw) != 3 or raw[1:] != [b"VERSION", b""]:
            return False
        old_mode, new_mode, _, _, status = raw[0].decode("ascii").split()
        if (old_mode, new_mode, status) != (":100644", "100644", "M"):
            return False
        journal = "refs/remotes/origin/release-intent-journal:journal.json"
        if not 0 < int(git("cat-file", "-s", journal)) <= MAX_JOURNAL:
            return False
        data = load_json(git("show", journal))
        if data["format"] != 1:
            return False
        matches = [(key, row) for key, row in data["intents"].items()
                   if row.get("source") == base and row.get("branch_sha") == branch]
        if len(matches) != 1:
            return False
        key, original = matches[0]
        row = validate_intent(original)
        plan = row["plan"]
        require_plan(plan, PRODUCTION)
        if (row["intent_id"] != key or row["branch"] != "release-intent/" + key
                or row["state"] not in ("MERGE_PENDING", "SOURCE_READY", "PUBLISHING", "PUBLISHED")
                or type(row.get("pr_number")) is not int or row["pr_number"] <= 0
                or (row["state"] != "MERGE_PENDING" and row.get("merged_source") != head)
                or plan["channel"] != "stable" or plan["version_change"] is not True
                or plan["version_pr"] != {"base": "v1", "expected_base_sha": base,
                                           "files": {"VERSION": plan["version"] + "\n"}}):
            return False
        return (0 < int(git("cat-file", "-s", head + ":VERSION")) <= 64
                and git("show", head + ":VERSION") == (plan["version"] + "\n").encode())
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
            if target == "v1" and stable_closeout_pr():
                return False, "STABLE_METADATA_CLOSEOUT", False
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


# Native input independence is a separate question from release version
# classification. No prefix-based exemptions for release scripts: the native
# witness/build helpers import release_plan, release_candidate, release_licenses
# and their conservative transitive closure (including lazy imports).
# Only these existing offline/isolated release modules were outside that
# closure in the P2 review. A new path or dependency change defaults to full.
NATIVE_OFFLINE_RELEASE = frozenset({
    "scripts/release_dry_run.py",
    "scripts/release_isolated_experiment.py",
    "scripts/release_isolated_preflight.py",
    "scripts/test_release_build_claim.py",
    "scripts/test_release_hardening.py",
    "scripts/test_release_integration.py",
    "scripts/test_release_intent_github.py",
    "scripts/test_release_intent_store.py",
    "scripts/test_release_licenses.py",
    "scripts/test_release_repository.py",
    "scripts/test_release_retire.py",
})

# The specialty fixtures have different roots. They directly build the Go
# product and invoke the wrapper, MCP, APT and installed-lifecycle helpers.
# Schema additionally invokes ci_candidate_build and release_licenses.
# These exact release-control paths are outside both specialty closures;
# any new script, native oracle, build helper, workflow or product path is full.
SPECIALTY_RELEASE_ONLY = NATIVE_OFFLINE_RELEASE | frozenset({
    "scripts/release_acceptance.py",
    "scripts/release_artifact_fetch.py",
    "scripts/release_auto_review.py",
    "scripts/release_build_claim.py",
    "scripts/release_candidate.py",
    "scripts/release_closeout.py",
    "scripts/release_closeout_ci.py",
    "scripts/release_closeout_github.py",
    "scripts/release_controller_recovery.py",
    "scripts/release_diagnostic_observations.py",
    "scripts/release_diagnostics.py",
    "scripts/release_evidence_reuse.py",
    "scripts/release_intent.py",
    "scripts/release_intent_github.py",
    "scripts/release_intent_http.py",
    "scripts/release_intent_remote_store.py",
    "scripts/release_intent_store.py",
    "scripts/release_native_approval.py",
    "scripts/release_native_input.py",
    "scripts/release_notes.py",
    "scripts/release_plan.py",
    "scripts/release_prepare.py",
    "scripts/release_prepared_build.py",
    "scripts/release_prepared_evidence.py",
    "scripts/release_production_preflight.py",
    "scripts/release_publication.py",
    "scripts/release_publication_http.py",
    "scripts/release_publish_prepared.py",
    "scripts/release_rc_distribution.py",
    "scripts/release_rc_source.py",
    "scripts/release_repository.py",
    "scripts/release_request.py",
    "scripts/release_retire.py",
    "scripts/release_review_choice.py",
    "scripts/release_review_packet.py",
    "scripts/release_seal_journal.py",
    "scripts/release_status.py",
    "scripts/release_version_plan.py",
    "scripts/test_release_approval_probe.py",
    "scripts/test_release_artifact_fetch.py",
    "scripts/test_release_auto_review.py",
    "scripts/test_release_candidate.py",
    "scripts/test_release_closeout.py",
    "scripts/test_release_controller_recovery.py",
    "scripts/test_release_diagnostics.py",
    "scripts/test_release_evidence_reuse.py",
    "scripts/test_release_intent.py",
    "scripts/test_release_intent_http.py",
    "scripts/test_release_intent_remote_store.py",
    "scripts/test_release_inventory_boundaries.py",
    "scripts/test_release_migration.py",
    "scripts/test_release_native_approval.py",
    "scripts/test_release_orchestration.py",
    "scripts/test_release_plan.py",
    "scripts/test_release_prepare.py",
    "scripts/test_release_prepared_artifacts.py",
    "scripts/test_release_prepared_evidence.py",
    "scripts/test_release_production_preflight.py",
    "scripts/test_release_publication.py",
    "scripts/test_release_publication_http.py",
    "scripts/test_release_rc_distribution.py",
    "scripts/test_release_rc_source.py",
    "scripts/test_release_request.py",
    "scripts/test_release_review_choice.py",
    "scripts/test_release_status.py",
    "scripts/test_release_version_plan.py",
})


def native_text_doc(path: str) -> bool:
    # Exclude arbitrary extension-based matches in product/fixture trees.
    return (path in {"README.md", "README.zh-CN.md", "CONTRIBUTING.md", "AGENTS.md"}
            or path.startswith("docs/") and is_documentation(path))


def read_pr_event():
    from release_plan import load_json

    with pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("event too large")
    return load_json(raw)


def native_pr_delta(event=None):
    """Exact, complete event-base to head delta; unverifiable input is full.

    No GitHub path-filter truncation, moving base guesses, rename elision or
    symlink/mode changes. Require the reviewed base to remain an ancestor of
    the exact checked-out head. An out-of-date/diverged PR is deliberately full.
    """
    from release_repository import PRODUCTION

    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        raise ValueError("not PR")
    if event is None:
        event = read_pr_event()
    pr = event["pull_request"]
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    number = pr["number"]
    if (event["repository"]["id"] != PRODUCTION.id
            or pr["base"]["repo"]["id"] != PRODUCTION.id
            or pr["head"]["repo"]["id"] != PRODUCTION.id
            or pr["base"]["ref"] != "v1"
            or type(number) is not int or number <= 0
            or pr["state"] != "open"
            or event.get("action") not in ("opened", "synchronize", "reopened", "ready_for_review")
            or os.environ.get("GITHUB_REF") != f"refs/pull/{number}/merge"
            or pr["head"]["ref"].startswith(("release-intent/", "release/"))
            or not all(isinstance(x, str) and re.fullmatch(r"[a-f0-9]{40}", x)
                       for x in (base, head))
            or git("rev-parse", "HEAD").decode().strip() != head
            or git("rev-parse", "origin/v1").decode().strip() != base
            or git("merge-base", "--all", base, head).decode().split() != [base]):
        raise ValueError("unverified PR identity or base")
    raw = git("diff", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff",
              "-z", base, head, "--").split(b"\0")
    if len(raw) < 3 or len(raw) % 2 != 1 or raw[-1] != b"":
        raise ValueError("empty or malformed delta")
    rows = []
    for i in range(0, len(raw)-1, 2):
        old, new, old_blob, new_blob, status = raw[i].decode("ascii").split()
        path = raw[i+1].decode("utf-8")
        if (not path or not all(re.fullmatch(r"[a-f0-9]{40}", x)
                               for x in (old_blob, new_blob))
                or (old, new, status) not in {
                    (":100644", "100644", "M"), (":100755", "100755", "M"),
                    (":000000", "100644", "A"), (":100644", "000000", "D")}):
            raise ValueError("nonregular or changed file mode")
        rows.append((path, status))
    if len({path for path, _ in rows}) != len(rows):
        raise ValueError("duplicate path")
    return rows


def ordinary_draft_event(event) -> bool:
    """Cadence predicate only; callers must verify the exact whole PR."""
    pr = event["pull_request"]
    return (os.environ.get("GITHUB_EVENT_NAME") == "pull_request"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("BW_SOURCE_FORCE_FULL", "") in ("", "0")
            and event.get("action") in ("opened", "synchronize", "reopened")
            and pr.get("draft") is True
            and bool(pr["head"]["ref"])
            and pr["head"]["ref"] != "feat/v1-s1-foundation-20261108")


def draft_source_feedback() -> bool:
    """A development-only deferral, never a required acceptance verdict.

    Only an ordinary first-attempt, exact same-repository Draft PR can
    defer the full race/s1lab group. Ready transition, manual/push/rerun,
    release branches, changed base, or ambiguous event all run normally.
    """
    try:
        event = read_pr_event()
        if not ordinary_draft_event(event):
            return False
        native_pr_delta(event)
        return True
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError,
            TypeError, KeyError, AttributeError, IndexError, ImportError, RecursionError):
        return False


def native_impact(*, specialty=False) -> str:
    """A deferral is NOT_RUN, never native acceptance."""
    if os.environ.get("BW_NATIVE_FORCE_FULL", "") not in ("", "0"):
        return "EXECUTE_FORCED"
    if os.environ.get("GITHUB_RUN_ATTEMPT", "") != "1":
        return "EXECUTE_RERUN_OR_UNKNOWN"
    if stable_version_preparation_pr():
        return "DEFERRED_STABLE_VERSION_ONLY"
    if os.environ.get("GITHUB_EVENT_NAME") == "pull_request" and stable_closeout_pr():
        return "DEFERRED_STABLE_METADATA_CLOSEOUT"
    try:
        event = read_pr_event()
        rows = native_pr_delta(event)
        allowed = SPECIALTY_RELEASE_ONLY if specialty else NATIVE_OFFLINE_RELEASE
        if all(native_text_doc(path) for path, _ in rows):
            return "DEFERRED_DOCS_ONLY"
        if all(native_text_doc(path) or (status == "M" and path in allowed)
               for path, status in rows):
            return "DEFERRED_RELEASE_CONTROL_ONLY"
        # The source cadence independently refuses a successful full-scope
        # draft quality-gate. Do not extend deferral to a source-docs-only
        # PR outside the existing native documentation closure. Preserve the
        # complete native producer/crosswalk set on the ready transition.
        if ordinary_draft_event(event) and not docs_only([path for path, _ in rows]):
            return "DEFERRED_DRAFT_FINAL_ACCEPTANCE"
        return "EXECUTE_IMPACT_OR_UNKNOWN"
    except (OSError, subprocess.CalledProcessError, UnicodeError, ValueError,
            TypeError, KeyError, AttributeError, IndexError, ImportError, RecursionError):
        return "EXECUTE_UNVERIFIABLE"


def main() -> None:
    if sys.argv[1:] in (["--native"], ["--native-specialty"]):
        reason = native_impact(specialty=sys.argv[1:] == ["--native-specialty"])
        defer = reason.startswith("DEFERRED_")
        print("CI_NONRELEASE_NATIVE_SCOPE=" + reason
              + (" (actual native acceptance NOT_RUN here)" if defer else ""), flush=True)
        if reason == "DEFERRED_DRAFT_FINAL_ACCEPTANCE" and os.environ.get("GITHUB_STEP_SUMMARY"):
            with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as handle:
                handle.write("Native integration acceptance: NOT_RUN (verified draft feedback). "
                             "Mark ready for review, rerun all jobs, or force full native CI to execute "
                             "the original applicable suite. No lane or crosswalk PASS is recorded.\n")
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
            handle.write("defer=" + str(defer).lower() + "\nreason=" + reason + "\n")
        return
    if sys.argv[1:] not in ([], ["--distribution"]):
        raise SystemExit("unsupported scope mode")
    full, reason, catalog = classify()
    build = full
    if sys.argv[1:] == ["--distribution"] and full and (
            stable_version_preparation_pr() or stable_version_preparation_push()):
        # Keep full source checks. Only the speculative RC artifact is
        # redundant for a Stable version preparation.
        build = False
        print("CI_STABLE_VERSION_CANDIDATE_SCOPE=DEFERRED", flush=True)
    catalog_value = str(catalog).lower()
    value = "true" if full else "false"
    print(f"CI_CHANGE_SCOPE={reason} full={value} catalog={catalog_value}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with pathlib.Path(output).open("a", encoding="utf-8") as handle:
            handle.write(f"full={value}\nreason={reason}\ncatalog={catalog_value}\n")
            if sys.argv[1:] == ["--distribution"]:
                handle.write("build=" + str(build).lower() + "\n")
            else:
                feedback = full and draft_source_feedback()
                handle.write("draft_feedback=" + str(feedback).lower() + "\n")
                print("CI_SOURCE_CADENCE=" + ("DRAFT_FEEDBACK_ONLY" if feedback else "NORMAL"), flush=True)


if __name__ == "__main__":
    main()
