"""Read-only review of an explicitly enumerated BDH change; not access control."""
import os
import re
import stat
import subprocess
from pathlib import PurePosixPath

from .common import HarnessError

FIXED = {
    "dev/INDEX.md", "dev/README.md", "dev/bwdev", "dev/context_domains.json",
    "dev/profiles.json", "dev/doc_audit.py", "dev/go_failure_index.py",
    "dev/staged_batch.py",
    "docs/development/LAB_TOOLS.md", "docs/development/CI_DEVELOPER_TOOLS.md",
}
# A scope match reviews filenames, not the effects of a script or changes to
# acceptance criteria. Keep independent helpers separate from CI/release gates.
DEVELOPMENT_TOOL = re.compile(
    r"scripts/(?:(?:test_)?(?:bob|dev)_[a-z0-9_]+\.py|(?:bob|dev)_[a-z0-9_]+\.sh"
    r"|(?:test_)?(?:mcp_catalog_diff|ci_run_report|ci_read_metrics)\.py)"
)
# Retired implementations remain explicitly accessible, not routine optimization
# targets. A separate authorized compatibility repair can use normal Git review.
RETAINED_IMPLEMENTATIONS = {
    "dev/transfer_plan.py", "dev/harness/episodes.py", "dev/harness/evolution.py",
    "dev/harness/feedback.py", "dev/harness/learning.py", "dev/harness/work.py",
    "dev/harness/workflow.py",
}
ACTIVE = re.compile(
    r"(?:\.agents/skills/[a-z0-9-]+/(?:SKILL\.md|(?:references|scripts)/[A-Za-z0-9_./-]+)"
    r"|\.claude/skills/[a-z0-9-]+/SKILL\.md"
    r"|dev/harness/[a-z0-9_]+\.py|dev/evals/[a-zA-Z0-9_.-]+"
    r"|scripts/test_bwdev[a-z0-9_]*\.py|scripts/test_doc_audit\.py)"
)
SAFE_MODES = {b"000000", b"100644", b"100755"}


def allowed_path(path):
    if not isinstance(path, str) or not path or "\\" in path or any(ord(c) < 32 for c in path):
        return False
    parts = path.split("/")
    if any(part in ("", ".", "..") or part.casefold() in (".git", "agents.md", "bootstrap.md")
           for part in parts):
        return False
    return path not in RETAINED_IMPLEMENTATIONS and (
        path in FIXED or ACTIVE.fullmatch(path) is not None or DEVELOPMENT_TOOL.fullmatch(path) is not None)


def git(root, *args):
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                                timeout=15, check=False, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except subprocess.TimeoutExpired as exc:
        raise HarnessError("Git scope observation timed out; scope remains unknown") from exc
    if result.returncode:
        raise HarnessError("Cannot establish Git change scope: " + args[0])
    return result.stdout


def raw_changes(data):
    """Parse raw NUL records; no rename detection so both sides are observed."""
    fields = data.rstrip(b"\0").split(b"\0") if data else []
    if len(fields) % 2:
        raise HarnessError("Unexpected Git diff record")
    for header, name in zip(fields[::2], fields[1::2]):
        values = header.split()
        if len(values) != 5 or not values[0].startswith(b":"):
            raise HarnessError("Unexpected Git diff metadata")
        yield os.fsdecode(name), values[0][1:] in SAFE_MODES and values[1] in SAFE_MODES


def regular_path(root, path):
    current = root
    parts = PurePosixPath(path).parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            return True  # deletion or not yet created
        if index == len(parts) - 1:
            return stat.S_ISREG(mode)
        if not stat.S_ISDIR(mode):
            return False
    return False


def review(root, base, allowed, *, expect_head=None, require_clean=False):
    root = root.resolve()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", base):
        raise HarnessError("Use an exact starting commit SHA")
    if expect_head is not None and not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expect_head):
        raise HarnessError("Use an exact expected head SHA")
    if not allowed or len(allowed) > 64 or len(set(allowed)) != len(allowed):
        raise HarnessError("Enumerate 1..64 unique intended files")
    if any(not allowed_path(path) for path in allowed):
        raise HarnessError("Intended file outside active BDH scope or protected path")
    if os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip()) != str(root):
        raise HarnessError("Scope review requires the repository root")
    git(root, "merge-base", "--is-ancestor", base, "HEAD")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    if expect_head is not None and head != expect_head:
        raise HarnessError("Current head differs from expected reviewed source")
    commits = git(root, "rev-list", "--max-count=129", base + "..HEAD").splitlines()
    if len(commits) > 128:
        raise HarnessError("Scope review exceeds 128 commits; use a bounded original start")
    changes = {}
    for path in allowed:
        if not regular_path(root, path):
            changes[path] = False
    options = ("--raw", "-z", "--no-renames", "--no-ext-diff")
    snapshots = [
        git(root, "diff", *options, "--cached", "HEAD", "--"),
        git(root, "diff", *options, "--"),
    ]
    for commit in commits:
        snapshots.append(git(root, "diff-tree", "--no-commit-id", "-r", "-m",
                             *options, commit.decode(), "--"))
    for data in snapshots:
        for path, regular in raw_changes(data):
            changes[path] = changes.get(path, True) and regular and regular_path(root, path)
    for entry in git(root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0"):
        if entry:
            path = os.fsdecode(entry)
            changes[path] = changes.get(path, True) and regular_path(root, path)
    findings = [{"path": path, "reason": "OUTSIDE_DECLARED_SCOPE" if path not in allowed
                 or not allowed_path(path) else "NON_REGULAR_OR_ALIAS"}
                for path, regular in sorted(changes.items())
                if path not in allowed or not allowed_path(path) or not regular]
    worktree = "dirty" if git(root, "status", "--porcelain=v1", "-z", "--untracked-files=normal") else "clean"
    if git(root, "rev-parse", "HEAD").decode().strip() != head:
        raise HarnessError("Head changed during scope observation; review actual source")
    if require_clean and worktree != "clean":
        raise HarnessError("Final scope review requires a clean worktree")
    return {"status": "REVIEW_REQUIRED" if findings else "SCOPE_MATCH",
            "base": base, "head": head, "declared_paths": sorted(allowed), "worktree": worktree,
            "changed_paths": sorted(changes),
            "change_disposition": "CHANGES_OBSERVED" if changes else "NO_VISIBLE_CHANGES",
            "findings": findings,
            "note": "Read-only Git-visible diagnostic at this observation; not permission, "
                    "a lock, ignored-file audit, security boundary or acceptance proof."}, bool(findings)


def register(parser):
    parser.add_argument("--base", required=True)
    parser.add_argument("--allow", action="append", required=True)
    parser.add_argument("--expect-head", help="Check the exact reviewed candidate SHA")
    parser.add_argument("--require-clean", action="store_true", help="Require a clean delivery worktree")


def run(args, root):
    data, failed = review(root, args.base, args.allow,
                          expect_head=getattr(args, "expect_head", None),
                          require_clean=getattr(args, "require_clean", False))
    return data, int(failed)
