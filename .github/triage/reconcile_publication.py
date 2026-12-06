"""Read-only original-run reconciliation. Never replay a missing raw reply."""
import hashlib
import json
import os
import pathlib
import re
import sys

from conversation_store import read_zip
from gate import REPOSITORY, REPOSITORY_ID, allowed_author, trusted_context, paused
from receipts import api, trusted_run
from work_identity import positive

HASH = re.compile(r"[0-9a-f]{64}")
MAX_PAGES = 10


def inventory(path, fetch=api):
    rows = []
    for page in range(1, MAX_PAGES + 1):
        batch = fetch(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        if not isinstance(batch, list) or len(batch) > 100:
            raise ValueError("invalid live inventory")
        rows.extend(batch)
        if len(batch) < 100:
            return rows
    raise ValueError("live inventory incomplete")


def load_intent(run_id, number, fetch=api, download=read_zip):
    run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
    if not trusted_run(run, run_id) or run.get("status") != "completed":
        raise ValueError("original producer unavailable or unsettled")
    job_response = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1/jobs?per_page=100")
    jobs = job_response["jobs"]
    if job_response["total_count"] != len(jobs):
        raise ValueError("original job inventory incomplete")
    lanes = {f"apply-issue / ct-assess-{number}": "issue",
             f"apply-pr / ct-assess-{number}": "pull_request",
             f"apply-maintenance-issue / ct-assess-{number}": "issue"}
    def lane(job):
        name = job.get("name", "")
        # Reusable workflow matrix callers include their matrix display values
        # in the job name. Match only known apply lanes and the exact target.
        caller, sep, target = name.partition(" / ")
        if sep and target == f"ct-assess-{number}":
            base = caller.split(" (", 1)[0]
            return lanes.get(f"{base} / {target}")
        return None

    jobs = [(job, lane(job)) for job in jobs if lane(job) is not None]
    if len(jobs) != 1 or jobs[0][0].get("status") != "completed":
        raise ValueError("no settled original publication job")
    job, kind = jobs[0]
    steps = job.get("steps", [])
    if len([s for s in steps if s.get("name") == "Persist sanitized publication intent" and s.get("conclusion") == "success"]) != 1:
        raise ValueError("original publication intent unavailable")
    listing = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/artifacts?per_page=100")
    artifacts = listing["artifacts"]
    if listing["total_count"] != len(artifacts):
        raise ValueError("original artifact inventory incomplete")
    pattern = re.compile(rf"ct-plan-v1-{kind}-{number}-([0-9a-f]{{64}})-{run_id}")
    candidates = [a for a in artifacts if pattern.fullmatch(a.get("name", "")) and a.get("expired") is False]
    if len(candidates) != 1:
        raise ValueError("original publication intent not uniquely retained")
    artifact = candidates[0]
    if not positive(artifact.get("id")) or not positive(artifact.get("size_in_bytes"), 16384):
        raise ValueError("invalid publication intent artifact")
    metadata = download(artifact["id"], "plan.json")
    if (not isinstance(metadata, dict) or set(metadata) != {"schema", "kind", "number", "work_sha256", "run_id", "plan_sha256", "effects"}
            or metadata["schema"] != 1 or metadata["kind"] != kind or metadata["number"] != number
            or metadata["run_id"] != run_id or metadata["work_sha256"] != pattern.fullmatch(artifact["name"]).group(1)
            or not HASH.fullmatch(metadata["plan_sha256"])):
        raise ValueError("original publication intent identity mismatch")
    return metadata


def inspect_effects(plan, issue, comments):
    kind = plan.get("kind", "issue")
    if (kind not in {"issue", "pull_request"} or issue.get("number") != plan["number"]
            or bool(issue.get("pull_request")) != (kind == "pull_request")
            or not allowed_author(issue.get("user"))
            or not isinstance(issue.get("node_id"), str) or not issue["node_id"]):
        raise ValueError("current report not eligible for reconciliation")
    effects = plan["effects"]
    if not isinstance(effects, list) or len(effects) > 8:
        raise ValueError("invalid effect inventory")
    ids = set()
    observed = []
    label_names = {label["name"] for label in issue.get("labels", [])}
    for effect in effects:
        identity, operation, payload = effect["id"], effect["operation"], effect["input"]
        if not isinstance(identity, str) or not HASH.fullmatch(identity) or identity in ids or not isinstance(payload, dict):
            raise ValueError("invalid effect identity")
        ids.add(identity)
        target_key = {"addLabelsToLabelable": "labelableId", "removeLabelsFromLabelable": "labelableId",
                      "addComment": "subjectId", "closeIssue": "issueId"}.get(operation)
        if (not target_key or payload.get(target_key) != issue["node_id"]
                or (kind == "pull_request" and operation == "closeIssue")):
            raise ValueError("effect is outside original report or operation policy")
        if operation in {"addLabelsToLabelable", "removeLabelsFromLabelable"}:
            names = effect.get("names")
            if not isinstance(names, list) or not names or not all(isinstance(name, str) for name in names):
                raise ValueError("invalid label intent")
            present = set(names) <= label_names if operation == "addLabelsToLabelable" else not (set(names) & label_names)
        elif operation == "addComment":
            expected = effect.get("body_sha256")
            if not isinstance(expected, str) or not HASH.fullmatch(expected) or "body" in payload:
                raise ValueError("invalid comment witness")
            marker = f"<!-- boxweave-ct-effect:{identity} -->"
            matches = [comment for comment in comments if
                       (comment.get("user") or {}).get("type") == "Bot" and
                       (comment.get("user") or {}).get("login", "").removesuffix("[bot]") == "github-actions" and
                       isinstance(comment.get("body"), str) and comment["body"].endswith(marker) and
                       hashlib.sha256(comment["body"].encode("utf-8")).hexdigest() == expected]
            if len(matches) > 1:
                raise ValueError("duplicate genuine effect marker")
            present = len(matches) == 1
        else:
            reason = payload.get("stateReason")
            if reason not in {"DUPLICATE", "COMPLETED"}:
                raise ValueError("invalid closure witness")
            # REST may not expose the duplicate linkage. Do not infer it from a
            # completed state, and do not claim this run was the closing actor.
            present = issue.get("state") == "closed" and issue.get("state_reason") == reason.lower()
        observed.append({"id": identity, "operation": operation, "observed": present})
    return observed


def main():
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if (os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch" or os.environ["GITHUB_ACTOR"].casefold() != "vanishs"
            or not trusted_context(event, os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"])
            or paused(os.environ.get("BOXWEAVE_TRIAGE_PAUSED", ""))):
        raise ValueError("reconciliation restricted to trusted maintainer dispatch")
    inputs = event.get("inputs") or {}
    if inputs.get("kind") != "reconcile":
        raise ValueError("invalid reconciliation dispatch")
    raw_number, raw_run = inputs.get("number"), inputs.get("recover_run")
    if not all(isinstance(raw, str) and re.fullmatch(r"[1-9][0-9]{0,18}", raw) for raw in (raw_number, raw_run)):
        raise ValueError("invalid original issue/run identity")
    number, run_id = int(raw_number), int(raw_run)
    if not positive(number, 2147483647) or not positive(run_id):
        raise ValueError("invalid original issue/run bounds")
    plan = load_intent(run_id, number)
    route = f"repos/{REPOSITORY}/issues/{number}"
    issue = api(route)
    if (issue.get("number") != number
            or bool(issue.get("pull_request")) != (plan["kind"] == "pull_request")
            or not allowed_author(issue.get("user"))):
        raise ValueError("excluded or unavailable live target")
    comments = inventory(route + "/comments") if any(e["operation"] == "addComment" for e in plan["effects"]) else []
    results = inspect_effects(plan, issue, comments)
    report = {"original_run": run_id, "kind": plan["kind"], "number": number, "effects": results,
              "status": "desired_effects_observed" if all(e["observed"] for e in results) else "needs_review",
              "replayed": False, "attribution_proven": False}
    print(json.dumps(report))
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write("## Read-only original publication reconciliation\n\n")
        summary.write(f"{plan['kind']} #{number}; original run {run_id}; {report['status']}.\n\n")
        for effect in results:
            summary.write(f"- {effect['operation']}: {'observed' if effect['observed'] else 'not confirmed'}\n")
        summary.write("\nNo model, replay, or mutation. Live desired state is not proof of attribution.\n")


if __name__ == "__main__":
    main()
