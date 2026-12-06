"""Best-effort no-model early dedup, never an authority for a new attempt."""
import json
import os
from pathlib import Path
import subprocess
import time

from receipts import settled_work

FAILURES = (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError)


def snapshot(kind, number):
    output = subprocess.check_output(
        ["ruby", str(Path(__file__).with_name("inventory_probe.rb")),
         os.environ["TRIAGE_ENGINE_PATH"], kind, str(number)],
        stderr=subprocess.DEVNULL, timeout=15)
    return json.loads(output)


def filter_work(prs, issues, apply_enabled, prs_enabled, *, read=snapshot,
                settled=settled_work, clock=time.monotonic, budget=120):
    deadline = clock() + budget
    kept_prs, kept_issues = [], []
    skipped = 0
    degraded = 0
    for kind, work, keep in [("pull_request", prs, kept_prs), ("issue", issues, kept_issues)]:
        mode = "apply" if apply_enabled and (kind == "issue" or prs_enabled) else "preview"
        for entry in work:
            number = entry if kind == "pull_request" else entry["number"]
            release_id = 0 if kind == "pull_request" else entry["release_id"]
            if clock() >= deadline:
                keep.append(entry)
                continue
            try:
                done = settled(kind, number, read(kind, number), mode,
                               "release" if release_id else "ordinary", release_id)
            except FAILURES:
                done = False
                degraded += 1
            if done:
                skipped += 1
            else:
                keep.append(entry)
    return kept_prs, kept_issues, skipped, degraded
