"""Shared offline checks for native CI consumers; no native or release authority.

Keep the original assertions on each independent runner. These groups are
also useful from an ordinary checkout without a native daemon or credentials.
"""
from pathlib import Path
import argparse
import ast
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COMMON = ("test_pr191_s2_witness_map", "test_pr191_ci_apt_sources")
# Each route retains exactly its former local preflight coverage.
PROFILES = {
    "n2": {
        "shell": ("n2_installed_lifecycle.sh",),
        "tests": ("test_pr191_n2_evidence_identity", *COMMON, "test_pr191_ci_apt_stage"),
    },
    "s25": {
        "shell": ("pr191_s25_evidence_check.sh", "s25_bridgehead_lab.sh",
                  "s25_inner_setup.sh", "pr191_s25_scoped_setup.sh"),
        "tests": ("test_pr191_s25_evidence_check", *COMMON,
                  "test_pr191_s25_scoped_setup", "test_pr191_s25_dual_auth",
                  "test_pr191_s25_apt_refresh"),
        "compile": ("s25_independent_verifier.py", "s25_simwan6.py",
                    "s25_r12_foreign_l1.py", "s25_dual_auth.py"),
    },
    "s2-syntax": {
        "shell": ("accept_s2_native.sh", "s2_exec_gc_installed_review.sh",
                  "s2_p0_native_sqlite_fault.sh", "s2_p0_unknown_review.sh",
                  "s2_p0_unbound_create_review.sh", "s2_p1_stop_delete_fault.sh",
                  "s2_p1_token_inflight.sh", "s2_p1_two_controllers.sh",
                  "s2_p1_private_read_inflight.sh", "s2_p1_bound_create_receipt_fault.sh",
                  "s2_p2_malformed_exec_fault.sh", "s2_p2_alternate_pool.sh",
                  "s2_p1_operation_list_boundary.sh", "s2_p1_native_create_delete_overlap.sh",
                  "s2_p1_simulated_wan_lab.sh"),
        "ast": ("s2_p3_evidence_audit.py",),
    },
    "s2-crosswalk": {
        "tests": ("test_pr191_s2_witness_map", "test_pr191_s2_ci_gate"),
    },
}


def run(profile, root=ROOT):
    # No arbitrary command, test path, or simulated native context.
    plan = PROFILES[profile]
    root = root.resolve()
    scripts = root / "scripts"
    for name in plan.get("shell", ()):
        subprocess.run(["sh", "-n", str(scripts / name)], cwd=root, check=True)
    for name in plan.get("ast", ()):
        ast.parse((scripts / name).read_bytes(), filename=name)
    for name in plan.get("compile", ()):
        # Equivalent syntax/compiler check without creating bytecode files.
        compile((scripts / name).read_bytes(), name, "exec")
    if plan.get("tests"):
        env = dict(os.environ, PYTHONPATH=str(scripts), PYTHONDONTWRITEBYTECODE="1")
        # Module fixtures historically expect repository-root cwd (VERSION,
        # tracked workflows). Keep this independent of the caller's cwd.
        subprocess.run([sys.executable, "-m", "unittest", "-q", *plan["tests"]],
                       cwd=root, env=env, check=True)
    print(f"NATIVE_PREFLIGHT={profile}:PASS (offline checks only)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=tuple(PROFILES))
    args = parser.parse_args()
    run(args.profile)


if __name__ == "__main__":
    main()
