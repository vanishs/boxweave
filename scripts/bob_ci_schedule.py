#!/usr/bin/env python3
"""Classify a saved PR check census. Empty checks are not pending success.

When required workflows only list one base branch, a stacked PR whose base
does not match is never scheduled. That empty census is NOT_SCHEDULED, not
in-progress CI and not PASS. This helper does not poll GitHub or rerun jobs.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

BRANCH = re.compile(r"[A-Za-z0-9._/-]{1,128}")
SHA = re.compile(r"[0-9a-f]{40}")


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def _branch(value, label):
    if not isinstance(value, str) or not BRANCH.fullmatch(value):
        raise ValueError(label + " required")
    return value


def _count(value, label):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(label + " must be a non-negative integer")
    return value


def classify(observation, required_base="v1"):
    if not isinstance(observation, dict):
        raise ValueError("check observation object required")
    required_base = _branch(required_base, "required base")
    base = _branch(observation.get("base"), "PR base")
    head = observation.get("head")
    if head is not None and (not isinstance(head, str) or not SHA.fullmatch(head)):
        raise ValueError("exact head SHA required")
    check_runs = _count(observation.get("check_runs_total"), "check_runs_total")
    workflow_runs = _count(observation.get("workflow_runs_total"), "workflow_runs_total")
    combined = observation.get("combined_state")
    if combined is not None and combined not in {
            "pending", "success", "failure", "error", "missing"}:
        raise ValueError("combined_state must be pending, success, failure, error or missing")
    failed = _count(observation.get("failed_count"), "failed_count") or 0
    pending = _count(observation.get("pending_count"), "pending_count") or 0
    cancelled = _count(observation.get("cancelled_count"), "cancelled_count") or 0
    skipped = _count(observation.get("skipped_count"), "skipped_count") or 0
    gaps = []
    if check_runs is None:
        gaps.append("check_runs_total")
    scheduled_base = base == required_base
    empty = (check_runs or 0) == 0 and (workflow_runs or 0) == 0
    if not scheduled_base and empty:
        verdict = "NOT_SCHEDULED"
        wait = False
        reason = "required workflows do not list this PR base"
    elif scheduled_base and empty:
        verdict = "NOT_YET_VISIBLE"
        wait = True
        reason = "required base matched but no checks are visible yet"
    elif failed or combined in {"failure", "error"}:
        verdict = "FAIL"
        wait = False
        reason = "one or more original checks failed"
    elif pending or combined == "pending":
        verdict = "PENDING"
        wait = True
        reason = "original checks are still running"
    elif cancelled and combined not in {"success"}:
        verdict = "CANCELLED"
        wait = False
        reason = "cancelled or superseded checks are not a current failure or PASS"
    elif combined == "success" and (check_runs or 0) > 0 and failed == 0:
        verdict = "OBSERVED_SUCCESS"
        wait = False
        reason = "saved census reports success; this is not native acceptance"
        if skipped:
            gaps.append("skipped_is_not_lane_acceptance")
    else:
        verdict = "OPEN"
        wait = False
        reason = "saved census is incomplete"
        gaps.append("incomplete_census")
    return {
        "scope": "CI_SCHEDULE",
        "base": base,
        "required_base": required_base,
        "head": head,
        "check_runs_total": check_runs,
        "workflow_runs_total": workflow_runs,
        "combined_state": combined,
        "failed_count": failed,
        "pending_count": pending,
        "cancelled_count": cancelled,
        "skipped_count": skipped,
        "scheduled_base": scheduled_base,
        "verdict": verdict,
        "wait": wait,
        "pass": False,
        "reason": reason,
        "gaps": gaps,
        "dispatch": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observation", type=Path, required=True)
    parser.add_argument("--required-base", default="v1")
    args = parser.parse_args(argv)
    try:
        result = classify(load_json(args.observation), args.required_base)
        print(json.dumps(result, indent=2, sort_keys=True))
        if result["verdict"] in {"FAIL", "NOT_SCHEDULED", "OPEN", "CANCELLED"}:
            return 1
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
