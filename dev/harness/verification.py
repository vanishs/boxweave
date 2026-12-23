"""Conservative verification plan, fixed source-only checks, bounded evidence."""
import hashlib
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .common import HarnessError, git, observe
from .records import latest, publish


CHECKS = {
    "bwdev": ("python", "dev/harness/check_runner.py", "test_bwdev*.py"),
    "scope": ("python", "dev/harness/check_runner.py", "test_ci_change_scope.py"),
    "bob-fixtures": ("python", "dev/harness/check_runner.py", "test_bob_*.py"),
    "mcp-catalog-fixtures": ("python", "dev/harness/check_runner.py", "test_mcp_catalog_*.py"),
    "installer-wrapper-fixture": ("python", "dev/harness/check_runner.py", "test_install_wrapper_generation.py"),
    "schema-evolution-demo-fixture": ("python", "dev/harness/check_runner.py", "test_schema_evolution_demo.py"),
    "uninstaller-fixture": ("python", "dev/harness/check_runner.py", "test_uninstall_core.py"),
    "release-manifest-fixture": ("python", "dev/harness/check_runner.py", "test_v1_release_manifest.py"),
    "stable-gate-fixture": ("python", "dev/harness/check_runner.py", "test_v1_stable_gate.py"),
    "release-fixtures": ("python", "dev/harness/check_runner.py", "test_release_*.py"),
    "ci-native-preflight-fixture": ("python", "dev/harness/check_runner.py", "test_ci_native_preflight.py"),
    "recovery-fixture": ("python", "dev/harness/check_runner.py", "test_pr177_installed_recovery.py"),
    "format": ("python", "scripts/check_format.py"),
    "doc-audit-fixture": ("python", "dev/harness/check_runner.py", "test_doc_audit.py"),
    "ci-report-fixture": ("python", "dev/harness/check_runner.py", "test_ci_run_report.py"),
    "ci-metrics-fixture": ("python", "dev/harness/check_runner.py", "test_ci_read_metrics.py"),
    "ci-source-fixture": ("python", "dev/harness/check_runner.py", "test_ci_source_evidence.py"),
    "ci-source-checks-fixture": ("python", "dev/harness/check_runner.py", "test_ci_source_checks.py"),
    "ci-candidate-build-fixture": ("python", "dev/harness/check_runner.py", "test_ci_candidate_build.py"),
    "ci-native-build-fixture": ("python", "dev/harness/check_runner.py", "test_ci_native_build.py"),
    "ci-native-development-fixture": ("python", "dev/harness/check_runner.py", "test_ci_native_development.py"),
    "ci-native-perf-fixture": ("python", "dev/harness/check_runner.py", "test_ci_native_perf.py"),
    "ci-s2-gate-fixture": ("python", "dev/harness/check_runner.py", "test_pr191_s2_ci_gate.py"),
    "ci-s2-witness-fixture": ("python", "dev/harness/check_runner.py", "test_pr191_s2_witness_map.py"),
    "ci-s2-dag-fixture": ("python", "dev/harness/check_runner.py", "test_pr191_s2_dag.py"),
}

# Match actual source/test inputs, not generic words in document names.
# These are optional local navigation hints, not hosted impact classification.
CI_FIXTURE_INPUTS = {
    "installer-wrapper-fixture": {"install.sh", "scripts/install_core.py",
                                  "scripts/generate_install_wrapper.py", "scripts/test_install_wrapper_generation.py"},
    "schema-evolution-demo-fixture": {"scripts/schema_evolution_demo.py", "scripts/schema_evolution_installed.py",
                                      "scripts/test_schema_evolution_demo.py", "scripts/install_core.py", "install.sh",
                                      "scripts/generate_install_wrapper.py", "internal/state/schema_v9_test.go",
                                      "internal/state/migration_v8_v9_test.go", "internal/state/schema_migration_registry.go",
                                      "internal/state/schema_migration_pair.go", "internal/state/store.go",
                                      "internal/install/forward_upgrade_plan.go", "internal/install/forward_schema_protocol.go",
                                      "tests/schema_evolution/demo_roundtrip_test.go.demo",
                                      "tests/schema_evolution/forward_schema_migration_test.go.demo",
                                      "tests/schema_evolution/forward_schema_writer_test.go.demo",
                                      "tests/schema_evolution/published_schema_migration_test.go.demo"},
    "uninstaller-fixture": {"uninstall.sh", "scripts/uninstall_core.py", "scripts/test_uninstall_core.py"},
    "release-manifest-fixture": {"install.sh", "uninstall.sh", "scripts/install_core.py",
                                 "scripts/generate_install_wrapper.py", "scripts/uninstall_core.py",
                                 "scripts/v1_release_manifest.py", "scripts/test_v1_release_manifest.py"},
    "stable-gate-fixture": {"scripts/v1_stable_gate.py", "scripts/test_v1_stable_gate.py",
                            "scripts/v1_release_manifest.py", "install.sh", "uninstall.sh",
                            "scripts/uninstall_core.py", "scripts/install_core.py",
                            "scripts/generate_install_wrapper.py"},
    "ci-native-preflight-fixture": {"scripts/ci_native_preflight.py", "scripts/test_ci_native_preflight.py",
                                    ".github/workflows/v1-n2-installed-lifecycle.yml",
                                    ".github/workflows/v1-pr191-s25-scoped.yml",
                                    ".github/workflows/v1-s2-native.yml"},
    "ci-report-fixture": {"scripts/ci_run_report.py", "scripts/ci_job_history.py",
                          "scripts/ci_read_metrics.py", "scripts/ci_native_perf.py",
                          "scripts/test_ci_run_report.py"},
    "ci-metrics-fixture": {"scripts/ci_read_metrics.py", "scripts/test_ci_read_metrics.py"},
    "ci-source-fixture": {"scripts/ci_source_evidence.py", "scripts/ci_source_checks.py", "scripts/ci_test_git.py",
                          "scripts/test_ci_source_evidence.py", "Makefile",
                          ".github/workflows/quality-gate.yml"},
    "ci-source-checks-fixture": {"scripts/ci_source_checks.py", "scripts/test_ci_source_checks.py", "scripts/ci_test_git.py",
                                 "Makefile"},
    "ci-candidate-build-fixture": {"scripts/ci_candidate_build.py", "scripts/test_ci_candidate_build.py"},
    "ci-native-build-fixture": {"scripts/ci_native_build.py", "scripts/test_ci_native_build.py",
                                "scripts/ci_native_modes.json", "scripts/ci_native_modes.py"},
    "ci-native-development-fixture": {"scripts/ci_native_modes.json", "scripts/ci_native_modes.py",
                                      "scripts/test_ci_native_development.py",
                                      ".github/workflows/v1-native-development.yml"},
    "ci-native-perf-fixture": {"scripts/ci_native_perf.py", "scripts/test_ci_native_perf.py"},
    "ci-s2-gate-fixture": {"scripts/pr191_s2_ci_gate.py", "scripts/pr191_s2_witness_map.json",
                           "scripts/pr191_s2_witness_map.py", "scripts/test_pr191_s2_ci_gate.py",
                           "scripts/ci_job_history.py", ".github/workflows/v1-s2-native.yml",
                           ".github/workflows/v1-n2-installed-lifecycle.yml"},
    "ci-s2-witness-fixture": {"scripts/pr191_s2_witness_map.py", "scripts/pr191_s2_witness_map.json",
                              "scripts/pr191_scoped_schema_refusal.py", "scripts/pr191_n2_installed_gate.sh",
                              "internal/state/store.go", "scripts/test_pr191_s2_witness_map.py"},
    # The DAG fixture exercises original execution selection and artifact identity
    # with synthetic Actions transport and the actual caller/producer partition.
    "ci-s2-dag-fixture": {"scripts/test_pr191_s2_dag.py", "scripts/pr191_s2_ci_gate.py",
                          "scripts/pr191_s2_witness_map.py", "scripts/pr191_s2_witness_map.json",
                          "scripts/test_pr191_s2_witness_map.py", "scripts/pr191_n2_evidence_identity.py",
                          "scripts/s2_p3_evidence_audit.py", "scripts/s2_p3_scoped_acceptance.json",
                          "scripts/ci_job_history.py", "scripts/release_candidate.py",
                          "scripts/release_artifact_fetch.py", ".github/workflows/v1-s2-native.yml",
                          ".github/workflows/v1-n2-installed-lifecycle.yml",
                          ".github/workflows/v1-pr191-s25-scoped.yml"},
}


def changed_paths(root):
    base = git(root, "merge-base", "HEAD", "refs/remotes/origin/v1")
    if not base:
        return None, None
    paths = paths_from(root, base)
    return (base, paths) if paths is not None else (None, None)


def paths_from(root, base, head="HEAD"):
    results = [
        git(root, "diff", "--no-renames", "--name-only", "-z", base, head, "--"),
        git(root, "diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD", "--"),
        git(root, "diff", "--no-renames", "--name-only", "-z", "--"),
        git(root, "ls-files", "--others", "--exclude-standard", "-z"),
    ]
    if any(result is None for result in results):
        return None
    return sorted({path for result in results for path in result.split("\x00") if path})


def plan(root, since=None):
    source = observe(root)
    base, paths = changed_paths(root)
    docs = False
    if paths:
        try:
            classify = runpy.run_path(str(root / "scripts/ci_change_scope.py"))["docs_only"]
            docs = bool(classify(paths))
        except (OSError, KeyError, TypeError, ValueError, SyntaxError):
            pass
    return build_plan(root, source, base, paths, docs, since)


def recommended_checks(paths):
    recommendations = ["scope", "format"]
    if paths is None or any(p.startswith(("dev/", ".agents/skills/", ".claude/skills/", "scripts/test_bwdev")) for p in paths):
        recommendations.append("bwdev")
    if paths is None or any(p.startswith(("internal/", "cmd/", "scripts/", "tests/"))
                            and ("recover" in p or "lifecycle" in p) for p in paths):
        recommendations.append("recovery-fixture")
    if paths is not None:
        changed = set(paths)
        # Restrict family matches to top-level scripts and test modules.
        # A document or historical path with the same name is not an input.
        modules = {p for p in changed if p.count("/") == 1 and p.endswith(".py")
                   and p.startswith("scripts/")}
        if (any(p.startswith(("scripts/bob_", "scripts/test_bob_")) for p in modules)
                or any(p.count("/") == 1 and p.startswith("scripts/bob_") and p.endswith(".sh") for p in changed)
                or changed.intersection(CI_FIXTURE_INPUTS["installer-wrapper-fixture"] |
                                        CI_FIXTURE_INPUTS["uninstaller-fixture"])):
            recommendations.append("bob-fixtures")
        if any(p.startswith(("scripts/mcp_catalog_", "scripts/test_mcp_catalog_")) for p in modules):
            recommendations.append("mcp-catalog-fixtures")
        if (any(p.startswith(("scripts/release_", "scripts/test_release_")) for p in modules)
                or changed.intersection({"scripts/v1_stable_gate.py", "scripts/v1_release_manifest.py",
                                         "scripts/ci_read_metrics.py"})):
            recommendations.append("release-fixtures")
        if changed.intersection({"dev/doc_audit.py", "scripts/test_doc_audit.py"}):
            recommendations.append("doc-audit-fixture")
        recommendations.extend(name for name, inputs in CI_FIXTURE_INPUTS.items()
                               if changed.intersection(inputs))
    return recommendations


def build_plan(root, source, base, paths, docs, since):
    result = {
        "status": "PLAN_ONLY", "source": source, "merge_base": base,
        "changed_paths": paths, "scope": "DOCS_ONLY_CANDIDATE" if docs else "FULL_OR_UNKNOWN",
        "recommended_local_checks": recommended_checks(paths),
        "available_checks": sorted(CHECKS),
        "whitespace_review": {
            "committed": ["git", "diff", "--check", base, source["commit"]]
            if base and source["commit"] else None,
            "staged": ["git", "diff", "--cached", "--check"],
            "unstaged": ["git", "diff", "--check"],
            "note": "Run relevant commands directly; untracked files need separate review. "
                    "A missing local base leaves committed review unknown.",
        },
        "required_gate": "quality-gate on exact PR head; existing CI classifier is authoritative",
        "native_acceptance": "REVIEW_REQUIRED_BY_APPLICABLE_PRODUCT_CONTRACT",
        "note": "Never skips required CI, selects native effects, or authorizes a release. Local base can be stale.",
    }
    if since is not None:
        result["local_iteration"] = iteration_plan(root, source, base, paths, since)
    return result


def iteration_plan(root, source, base, full_paths, since):
    """A narrower local hint, never a substitute for full-PR verification."""
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", since):
        raise HarnessError("Use an exact iteration starting commit SHA")
    head = source["commit"]
    if not base or full_paths is None or not head or source["worktree"] == "unknown":
        raise HarnessError("Cannot establish full PR scope for iteration review")
    if git(root, "rev-parse", "--verify", since + "^{commit}") != since:
        raise HarnessError("Iteration starting commit unavailable")
    if (git(root, "merge-base", "--is-ancestor", base, since) is None
            or git(root, "merge-base", "--is-ancestor", since, head) is None):
        raise HarnessError("Iteration start must be between the observed merge base and HEAD")
    paths = paths_from(root, since, head)
    if paths is None or git(root, "rev-parse", "--verify", "HEAD") != head:
        raise HarnessError("Iteration source observation unavailable or changed")
    return {
        "since": since, "head": head, "changed_paths": paths,
        "recommended_local_checks": recommended_checks(paths),
        "note": "Local iteration hints only, including staged, unstaged and untracked paths. "
                "Caller must establish any prior evidence independently. "
                "Full PR recommendations, classification and required gates are unchanged. "
                "Net diff, not a history or concurrency audit.",
    }


def execute(root, check, directory, timeout, retain_log=False):
    if not 1 <= timeout <= 600:
        raise HarnessError("Timeout must be 1..600 seconds")
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise HarnessError("Evidence directory already exists; inspect rather than rerun")
    # Reserve a fresh directory before running: concurrent callers must not both execute.
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise HarnessError("Evidence directory already exists; inspect rather than rerun") from exc
    before = observe(root)
    command = [sys.executable, *CHECKS[check][1:]]
    result = "BLOCKED"
    code = None
    reason = None
    # Output is hashed without exposing logs or credentials in persisted evidence.
    with tempfile.TemporaryFile() as log:
        if check == "format" and not shutil.which("gofmt"):
            reason = "gofmt missing; repository format gate not runnable"
        elif not before["commit"]:
            reason = "Git source unavailable"
        else:
            try:
                proc = subprocess.run(command, cwd=root, stdout=log, stderr=subprocess.STDOUT,
                                      timeout=timeout, check=False,
                                      env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GOTOOLCHAIN="local"))
                code = proc.returncode
                result = "PASS" if code == 0 else "FAIL"
            except subprocess.TimeoutExpired:
                result, reason = "UNKNOWN", "local test timed out"
            except OSError:
                reason = "cannot start registered check"
        log.seek(0)
        if retain_log:
            fd = os.open(directory / "output.log", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as saved:
                shutil.copyfileobj(log, saved)
            log.seek(0)
        digest = hashlib.sha256()
        count = 0
        for chunk in iter(lambda: log.read(65536), b""):
            digest.update(chunk)
            count += len(chunk)
    after = observe(root)
    bound = bool(before["commit"] and before["commit"] == after["commit"]
                 and before["worktree"] == after["worktree"] == "clean")
    data = publish(directory / "record", 0, {
        "kind": "verification", "schema_version": 1, "check": check,
        "argv": list(CHECKS[check]), "source_before": before, "source_after": after,
        "result": result, "exit_code": code, "reason": reason,
        "output_sha256": digest.hexdigest(), "output_bytes": count,
        "binding": "CLEAN_HEAD_OBSERVED" if bound else "UNBOUND",
        "log_retained": retain_log,
    })
    return {
        **data, "status": "LOCAL_RESULT",
        "note": "Local recorded result, not an independent CI or native acceptance. Output retained locally only when explicitly requested.",
    }, 0 if result == "PASS" else 1


def inspect(root, directory):
    directory = Path(directory)
    data = latest(directory / "record" if (directory / "record").is_dir() else directory)
    if data.get("kind") != "verification" or data.get("schema_version") != 1:
        raise HarnessError("Unsupported verification record")
    check = data.get("check")
    result = data.get("result")
    code = data.get("exit_code")
    digest = data.get("output_sha256")
    count = data.get("output_bytes")
    if (not isinstance(check, str) or check not in CHECKS
            or result not in ("PASS", "FAIL", "BLOCKED", "UNKNOWN")
            or not isinstance(data.get("argv"), list)
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or type(count) is not int or count < 0
            or (result == "PASS" and (type(code) is not int or code != 0))
            or (result == "FAIL" and (type(code) is not int or code == 0))
            or (result in ("BLOCKED", "UNKNOWN") and code is not None)):
        raise HarnessError("Invalid verification result")
    current = observe(root)
    before, after = data.get("source_before"), data.get("source_after")
    matched = (data["argv"] == list(CHECKS[check]) and isinstance(before, dict) and isinstance(after, dict)
               and data.get("binding") == "CLEAN_HEAD_OBSERVED"
               and current["commit"] and before.get("commit") == after.get("commit") == current["commit"]
               and before.get("worktree") == after.get("worktree") == current["worktree"] == "clean")
    if data.get("log_retained"):
        log = directory / "output.log"
        if not log.is_file() or log.is_symlink():
            matched = False
        else:
            h = hashlib.sha256()
            size = 0
            with log.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    h.update(chunk)
                    size += len(chunk)
            matched = matched and h.hexdigest() == digest and size == count
    return {
        "status": "LOCAL_RECORD_MATCH" if matched else "REVIEW_REQUIRED",
        "check": data["check"], "result": data["result"], "source": current,
        "note": "Checks source identity only, not authenticity, current native state or CI acceptance.",
    }, 0 if matched else 1


def register(parser):
    sub = parser.add_subparsers(dest="action", required=True)
    plan_parser = sub.add_parser("plan")
    plan_parser.add_argument("--since", help="Also show local iteration hints since an exact ancestor SHA")
    run = sub.add_parser("run", help="Run one explicitly registered source-only check")
    run.add_argument("check", choices=sorted(CHECKS))
    run.add_argument("directory", help="Fresh local evidence directory")
    run.add_argument("--timeout", type=int, default=120)
    run.add_argument("--retain-log", action="store_true", help="Keep potentially sensitive local output; do not publish blindly")
    sub.add_parser("inspect").add_argument("directory")


def run(args, root):
    if args.action == "plan":
        return plan(root, getattr(args, "since", None)), 0
    if args.action == "run":
        return execute(root, args.check, args.directory, args.timeout, args.retain_log)
    return inspect(root, args.directory)
