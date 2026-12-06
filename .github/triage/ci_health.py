"""Read current v1 core Quality Gate without AI or write credentials."""
import json
import os
import pathlib
import re
import subprocess
import sys

from gate import REPOSITORY, REPOSITORY_ID, trusted_context, paused
from receipts import api

WORKFLOW_ID = 411809115
WORKFLOW_PATH = ".github/workflows/quality-gate.yml"
FAILED = {"failure", "timed_out", "startup_failure", "action_required"}


def current_head(fetch=api):
    branch = fetch(f"repos/{REPOSITORY}/branches/v1")
    sha = branch.get("commit", {}).get("sha")
    if branch.get("name") != "v1" or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("current v1 head unavailable")
    return sha


def observe(fetch=api):
    sha = current_head(fetch)
    result = {"schema": 1, "head": sha, "state": "unknown", "run_id": None, "reason": "no_exact_push"}
    listing = fetch(f"repos/{REPOSITORY}/actions/workflows/{WORKFLOW_ID}/runs?branch=v1&event=push&head_sha={sha}&per_page=100")
    rows = listing["workflow_runs"]
    if not isinstance(rows, list) or listing["total_count"] != len(rows):
        raise ValueError("incomplete exact-head run inventory")
    valid = []
    for run in rows:
        if (run.get("workflow_id") != WORKFLOW_ID or run.get("path") != WORKFLOW_PATH
                or run.get("head_sha") != sha or run.get("head_branch") != "v1" or run.get("event") != "push"
                or (run.get("repository") or {}).get("id") != REPOSITORY_ID
                or (run.get("head_repository") or {}).get("id") != REPOSITORY_ID):
            raise ValueError("unexpected quality-gate run identity")
        if any(type(run.get(key)) is not int or run[key] <= 0 for key in ("id", "run_number", "run_attempt")):
            raise ValueError("invalid quality-gate run identity")
        valid.append(run)
    if valid:
        run = max(valid, key=lambda row: (row["run_number"], row["run_attempt"], row["id"]))
        result["run_id"] = run["id"]
        if run.get("status") != "completed":
            result.update(state="pending", reason="run_in_progress")
        else:
            jobs = fetch(f"repos/{REPOSITORY}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
            if not isinstance(jobs.get("jobs"), list) or jobs.get("total_count") != len(jobs["jobs"]):
                raise ValueError("incomplete quality-gate job inventory")
            core = [job for job in jobs["jobs"] if job.get("name") == "quality-gate"]
            if not core and run.get("conclusion") == "startup_failure" and not jobs["jobs"]:
                result.update(state="failed", reason="workflow_startup_failure")
            elif len(core) == 1 and core[0].get("status") == "completed":
                conclusion = core[0].get("conclusion")
                if conclusion in FAILED:
                    result.update(state="failed", reason="core_gate_failed")
                elif conclusion == "success" and run.get("conclusion") == "success":
                    result.update(state="green", reason="exact_push_passed")
                elif conclusion == "success":
                    result.update(reason="other_gate_or_workflow_not_green")
                else:
                    result.update(reason="core_gate_unsettled")
            else:
                result.update(reason="core_gate_missing_or_unsettled")
    if current_head(fetch) != sha:
        result.update(state="unknown", reason="head_changed")
    return result


def allowed(event, name, actor, ref, attempt, pause):
    return trusted_context(event, ref, attempt) and not paused(pause) and (
        name == "schedule" or (name == "workflow_dispatch" and actor.casefold() == "vanishs"
        and (event.get("inputs") or {}).get("kind") in {"board", "board_apply"}))


def main():
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if not allowed(event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_ACTOR"],
                   os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"],
                   os.environ.get("BOXWEAVE_TRIAGE_PAUSED", "")):
        raise ValueError("untrusted or paused maintenance")
    try:
        result = observe()
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError):
        result = {"schema": 1, "head": None, "state": "unknown", "run_id": None, "reason": "api_unavailable"}
    pathlib.Path(os.environ["TRIAGE_CI_HEALTH_PATH"]).write_text(json.dumps(result), encoding="utf-8")
    print("CT_CI_HEALTH=" + json.dumps(result))
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write(f"## Current v1 core Quality Gate\n\n{result['state']}: {result['reason']}\n")
        if result["run_id"]:
            summary.write(f"\n[Exact push run](https://github.com/{REPOSITORY}/actions/runs/{result['run_id']})\n")


if __name__ == "__main__":
    main()
