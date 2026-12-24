"""Optional BOB source-side discovery, planning and report review."""
import json
import re
import subprocess
import sys

from .common import observe, repo_path


# Existing entrypoints remain independently usable. This inventory grants no access.
ROUTES = (
    ("local-composition", "scripts/bob_local.py", "dev/README.md"),
    ("lab-identity", "scripts/bob_lab_identity.py", "docs/development/LAB_TOOLS.md"),
    ("lab-pin", "scripts/bob_candidate_pin.py", "docs/development/LAB_TOOLS.md"),
    ("lab-delivery", "scripts/bob_lab_delivery.py", "docs/development/LAB_TOOLS.md"),
    ("lab-receipt", "scripts/bob_lab_receipt.py", "docs/development/LAB_TOOLS.md"),
    ("lab-ready", "scripts/bob_lab_ready.py", "docs/development/LAB_TOOLS.md"),
    ("lab-activity", "scripts/bob_lab_activity.py", "docs/development/LAB_TOOLS.md"),
    ("lab-inventory", "scripts/bob_lab_inventory.py", "docs/development/LAB_TOOLS.md"),
    ("lab-evidence", "scripts/bob_lab_evidence.py", "docs/development/LAB_TOOLS.md"),
    ("lab-delta", "scripts/bob_lab_delta.py", "docs/development/LAB_TOOLS.md"),
    ("lab-preflight", "scripts/bob_lab_preflight.py", "docs/development/LAB_TOOLS.md"),
    ("lab-harness", "scripts/bob_lab_harness.py", "docs/development/LAB_TOOLS.md"),
    ("lab-unlock-accept", "scripts/bob_unknown_unlock_accept.py", "docs/development/LAB_TOOLS.md"),
    ("lab-unlock-nested", "scripts/bob_unknown_unlock_nested.py", "docs/development/LAB_TOOLS.md"),
    ("lab-unlock-parent-stop", "scripts/bob_unknown_unlock_parent_stop_lab.py", "docs/development/LAB_TOOLS.md"),
    ("lab-unlock-resource", "scripts/bob_unknown_unlock_resource.py", "docs/development/LAB_TOOLS.md"),
    ("lab-unlock-network", "scripts/bob_unknown_unlock_network.py", "docs/development/LAB_TOOLS.md"),
    ("nested-host", "scripts/bob_nested_host_setup.sh", "docs/development/LAB_TOOLS.md"),
    ("lab-service-identity", "scripts/bob_lab_service_identity.sh", "docs/development/LAB_TOOLS.md"),
    ("lab-image", "scripts/bob_lab_image.sh", "docs/development/LAB_TOOLS.md"),
    ("lab-build", "scripts/bob_lab_build.sh", "docs/development/LAB_TOOLS.md"),
    ("lab-install", "scripts/bob_lab_install.py", "docs/development/LAB_TOOLS.md"),
    ("nanny-accept", "scripts/bob_nanny_accept.py", "docs/development/LAB_TOOLS.md"),
    ("inner-token", "scripts/bob_inner_token.sh", "docs/development/LAB_TOOLS.md"),
    ("inner-mcp", "scripts/bob_inner_mcp.py", "docs/development/LAB_TOOLS.md"),
    ("ci-schedule", "scripts/bob_ci_schedule.py", "docs/development/LAB_TOOLS.md"),
    ("mcp-catalog-diff", "scripts/mcp_catalog_diff.py", ".agents/skills/boxweave-mcp-development/references/verification.md"),
    ("mcp-workflow", "scripts/mcp_workflow.py", "tests/mcp/README.md"),
    ("mcp", "scripts/mcp_acceptance.py", "docs/verification/MCP_PYTHON_ACCEPTANCE.md"),
    ("mcp-diagnostics", "scripts/mcp_lab.py", "tests/mcp/README.md"),
    ("artifact", "scripts/artifact_handoff.py", "docs/getting-started/ARTIFACT_HANDOFF.md"),
    ("source-delivery", "dev/staged_batch.py", "docs/development/README.md"),
    ("build", "scripts/ci_native_build.py", "docs/development/CI_DEVELOPER_TOOLS.md"),
    ("native-preflight", "scripts/ci_native_preflight.py", "docs/development/CI_DEVELOPER_TOOLS.md"),
    ("install", "install.sh", "docs/getting-started/MANUAL_INSTALL.md"),
    ("uninstall", "uninstall.sh", "docs/process/DOCTOR_RECOVER.md"),
    ("recover", "docs/process/DOCTOR_RECOVER.md", "docs/process/DOCTOR_RECOVER.md"),
    ("rc", "docs/process/RELEASE_OPERATIONS.md", "docs/process/VERSIONING.md"),
)
PROFILES = ("contract", "smoke", "affected", "full", "specialist")
SELECTOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def register(parser):
    sub = parser.add_subparsers(dest="bob_action", required=True)
    sub.add_parser("catalog", help="Locate existing development entrypoints (no execution)")
    plan = sub.add_parser("mcp-plan", help="Reuse the existing offline MCP profile planner")
    plan.add_argument("profile", choices=PROFILES)
    plan.add_argument("--case", action="append", default=[])
    plan.add_argument("--tag", action="append", default=[])
    report = sub.add_parser("mcp-report", help="Summarize existing acceptance report indexes offline")
    report.add_argument("directories", nargs="+", help="One to eight existing report directories")


def result(root, status, kind, **fields):
    return {"status": status, "evidence_kind": kind, "source": observe(root),
            "installed_acceptance": False, **fields}


def catalog(root):
    rows = [{"id": name, "entry": entry, "guide": guide,
             "present": all(repo_path(root, path).is_file() for path in (entry, guide))}
            for name, entry, guide in ROUTES]
    complete = all(row["present"] for row in rows)
    return result(root, "OBSERVED" if complete else "REVIEW_REQUIRED",
                  "LOCAL_SOURCE_DISCOVERY", routes=rows), 0 if complete else 2


def mcp_plan(root, profile, cases, tags):
    def error(reason):
        return result(root, "ERROR", "OFFLINE_PLAN", reason=reason), 2

    if (profile not in PROFILES or len(cases) + len(tags) > 64
            or any(not SELECTOR.fullmatch(value) for value in (*cases, *tags))
            or (profile != "affected" and (cases or tags))
            or (profile == "affected" and not (cases or tags))):
        return error("INVALID_PROFILE_SELECTION")
    path = repo_path(root, "scripts/mcp_suite_profiles.py")
    if not path.is_file():
        return error("PROFILE_PLANNER_MISSING")
    # Fixed offline command only; no shell, live options or inherited client credentials.
    argv = [sys.executable, "-B", "-E", str(path), "plan", profile]
    for flag, values in (("--case", cases), ("--tag", tags)):
        for value in values:
            argv.extend((flag, value))
    try:
        proc = subprocess.run(argv, cwd=root, env={}, capture_output=True,
                              text=True, encoding="utf-8", timeout=30, check=False)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return error("PROFILE_PLANNER_UNAVAILABLE")
    if proc.returncode:
        return error("PROFILE_PLANNER_REJECTED")
    try:
        plan = json.loads(proc.stdout)
        scope = "INDEX_ONLY_NOT_EXECUTED" if profile == "specialist" else "OFFLINE_VALIDATED_NOT_NATIVE"
        if not isinstance(plan, dict) or plan.get("scope") != scope or plan.get("profile") != profile:
            raise ValueError("unexpected plan")
    except (ValueError, TypeError):
        return error("PROFILE_PLANNER_INVALID_RESULT")
    return result(root, "PLANNED", "OFFLINE_PLAN", plan=plan), 0


def run(args, root):
    if args.bob_action == "catalog":
        return catalog(root)
    if args.bob_action == "mcp-report":
        from .bob_reports import collect
        data, complete = collect(args.directories)
        return result(root, "OBSERVED" if complete else "REVIEW_REQUIRED",
                      "OFFLINE_REPORT_REVIEW", **data), 0 if complete else 2
    return mcp_plan(root, args.profile, args.case, args.tag)
