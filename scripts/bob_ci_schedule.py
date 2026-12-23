#!/usr/bin/env python3
"""Classify a saved PR check census. Empty checks are not pending success.

When required workflows only list one base branch, a stacked PR whose base
does not match is never scheduled. That empty census is NOT_SCHEDULED, not
in-progress CI and not PASS. This helper does not poll GitHub or rerun jobs.
"""
from __future__ import annotations

import argparse
from collections import Counter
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
    elif cancelled:
        verdict = "CANCELLED"
        wait = False
        reason = "cancelled or superseded checks are not a current failure or PASS"
    elif combined == "success" and (check_runs or 0) > skipped:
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


def classify_pages(pages, base, head, required=(), required_base="v1"):
    """Read saved GitHub Checks pages, not legacy combined commit statuses."""
    if not isinstance(head, str) or not SHA.fullmatch(head):
        raise ValueError("exact head SHA required")
    total = None
    seen = set()
    counts = Counter()
    names = {name: [] for name in required}
    attention = []
    for page in pages:
        size = _count(page.get("total_count"), "total_count")
        rows = page.get("check_runs")
        if size is None or not isinstance(rows, list) or total not in (None, size):
            raise ValueError("consistent check_runs pages with total_count required")
        total = size
        for row in rows:
            if not isinstance(row, dict) or row.get("head_sha") != head:
                raise ValueError("check run head mismatch")
            run_id, name = row.get("id"), row.get("name")
            if type(run_id) is not int or run_id <= 0 or run_id in seen or not isinstance(name, str) or not name:
                raise ValueError("unique check run IDs and names required")
            seen.add(run_id)
            status, conclusion = row.get("status"), row.get("conclusion")
            kind = "unverified"
            if status == "completed":
                if conclusion in ("cancelled", "stale"):
                    kind = "cancelled"
                elif conclusion in ("failure", "timed_out", "action_required", "startup_failure"):
                    kind = "failed"
                elif conclusion in ("success", "skipped"):
                    kind = conclusion
            elif status in ("queued", "pending", "waiting", "requested", "in_progress") and conclusion is None:
                kind = "pending"
            counts[kind] += 1
            if name in names:
                names[name].append(kind)
            if kind not in ("success", "skipped"):
                attention.append(dict(id=run_id, name=name, status=status, conclusion=conclusion))
    if total is None or len(seen) > total:
        raise ValueError("check run count exceeds or lacks total_count")
    missing = sorted(name for name, results in names.items() if results != ["success"])
    gaps = []
    if len(seen) != total:
        gaps.append("incomplete_pages")
    if counts["unverified"]:
        gaps.append("unverified_conclusions")
    if missing:
        gaps.append("required_checks_not_verified")
    # Share the schedule verdict rules without importing a legacy status into Checks.
    summary = classify(dict(base=base, head=head, check_runs_total=total,
                            failed_count=counts["failed"], pending_count=counts["pending"],
                            cancelled_count=counts["cancelled"], skipped_count=counts["skipped"],
                            combined_state="success" if counts["success"] and not gaps else None),
                       required_base)
    summary.pop("combined_state")
    summary.update(observed_count=len(seen), success_count=counts["success"],
                   unverified_count=counts["unverified"], required_unverified=missing,
                   attention=attention)
    summary["gaps"].extend(gaps)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--observation", type=Path)
    source.add_argument("--check-runs", type=Path, action="append", help="repeat for all saved pages")
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--required-check", action="append", default=[])
    parser.add_argument("--required-base", default="v1")
    args = parser.parse_args(argv)
    try:
        if args.check_runs:
            result = classify_pages(map(load_json, args.check_runs), args.base, args.head,
                                    args.required_check, args.required_base)
        else:
            if args.base or args.head or args.required_check:
                parser.error("--base, --head and --required-check are for --check-runs")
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
