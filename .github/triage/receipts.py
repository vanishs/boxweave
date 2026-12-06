"""Bounded, provenance-checked inference attempt receipts.

Artifacts are immutable, finite-retention witnesses, not conversation state.
Never deserialize another run's artifact or use its contents as instructions.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

from gate import KINDS, REPOSITORY, REPOSITORY_ID
from work_identity import work_identity, positive

WORKFLOW_ID = 442648851
WORKFLOW_PATH = ".github/workflows/copilot-triage.yml"
EVENTS = {"issues", "issue_comment", "discussion", "discussion_comment",
          "workflow_dispatch", "schedule"}
PAGE_SIZE = 100
MAX_PAGES = 10


def api(endpoint):
    return json.loads(subprocess.check_output(
        ["gh", "api", endpoint], stderr=subprocess.DEVNULL, timeout=20))


def fingerprint(kind, number, snapshot):
    """Compatibility helper for the ordinary preview work identity."""
    return work_identity(kind, number, snapshot)["work_sha256"]


def artifact_name(kind, number, digest):
    if (kind not in KINDS or type(number) is not int or not 0 < number <= 2147483647
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("invalid receipt identity")
    return f"ct-attempt-v2-{kind}-{number}-{digest}"


def trusted_run(run, run_id):
    return (run.get("id") == run_id and run.get("workflow_id") == WORKFLOW_ID
            and run.get("path") == WORKFLOW_PATH and run.get("event") in EVENTS
            and run.get("head_branch") == "v1" and run.get("run_attempt") == 1
            and (run.get("repository") or {}).get("id") == REPOSITORY_ID
            and (run.get("head_repository") or {}).get("id") == REPOSITORY_ID)


def complete_inventory(endpoint, key, fetch=api):
    """Read a complete bounded REST inventory, including large matrix runs."""
    rows = []
    total = None
    for page in range(1, MAX_PAGES + 1):
        suffix = f"{'&' if '?' in endpoint else '?'}per_page={PAGE_SIZE}"
        result = fetch(endpoint + suffix + (f"&page={page}" if page > 1 else ""))
        batch, count = result[key], result["total_count"]
        if (type(count) is not int or not 0 <= count <= PAGE_SIZE * MAX_PAGES
                or not isinstance(batch, list) or len(batch) > PAGE_SIZE
                or any(not isinstance(entry, dict) for entry in batch)
                or (total is not None and count != total)):
            raise ValueError("receipt inventory unavailable or incomplete")
        total = count
        rows.extend(batch)
        if len(rows) == total:
            if page > 1:
                ids = [entry.get("id") for entry in rows]
                if any(not positive(value) for value in ids) or len(set(ids)) != len(ids):
                    raise ValueError("duplicated or invalid paginated identity")
            return rows
        if len(rows) > total or len(batch) != PAGE_SIZE:
            raise ValueError("receipt inventory unavailable or incomplete")
    raise ValueError("receipt inventory exceeds scan bound")


def original_jobs(run_id, fetch=api):
    return complete_inventory(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1/jobs", "jobs", fetch)


def run_artifacts(run_id, fetch=api):
    return complete_inventory(f"repos/{REPOSITORY}/actions/runs/{run_id}/artifacts", "artifacts", fetch)


def artifact_listing(name, fetch=api):
    # Exact name is generated exclusively from validated kind/number/digest.
    if not re.fullmatch(r"ct-(?:release-index-v1|attempt-v2-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64}|(?:plan-v1|envelope-v1)-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64}-[1-9][0-9]*|conversation-v1-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64})", name):
        raise ValueError("invalid artifact name")
    artifacts = complete_inventory(f"repos/{REPOSITORY}/actions/artifacts?name={name}", "artifacts", fetch)
    for artifact in artifacts:
        if artifact.get("name") != name or type(artifact.get("expired")) is not bool:
            raise ValueError("invalid receipt listing entry")
    return artifacts


def read_uploaded(name, artifact_id, run_id, attempt=1, fetch=api, sleep=time.sleep):
    """Confirm the upload is observable through the same API used by later runs.

    The bounded polling covers metadata propagation, never retries a model.
    Returns the actual producer record; the caller must apply its trust rule.
    """
    if any(type(value) is not int or value <= 0 for value in (artifact_id, run_id, attempt)):
        raise ValueError("invalid upload identity")
    for index in range(4):
        matches = [entry for entry in artifact_listing(name, fetch)
                   if entry.get("id") == artifact_id]
        if matches:
            if len(matches) != 1 or matches[0]["expired"]:
                raise ValueError("ambiguous or expired uploaded receipt")
            origin = matches[0].get("workflow_run") or {}
            run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/{attempt}")
            if (origin.get("id") != run_id or run.get("id") != run_id
                    or run.get("run_attempt") != attempt
                    or origin.get("repository_id") != REPOSITORY_ID
                    or (run.get("repository") or {}).get("id") != REPOSITORY_ID
                    or origin.get("head_repository_id") != (run.get("head_repository") or {}).get("id")
                    or origin.get("head_branch") != run.get("head_branch")
                    or origin.get("head_sha") != run.get("head_sha")
                    or not re.fullmatch(r"[0-9a-f]{40}", run.get("head_sha", ""))):
                raise ValueError("uploaded receipt provenance mismatch")
            return run
        if index < 3:
            sleep(2)
    raise ValueError("uploaded receipt not visible; inference refused")


def prior_attempts(name, fetch=api):
    runs = set()
    for artifact in artifact_listing(name, fetch):
        if artifact["expired"]:
            continue
        origin = artifact.get("workflow_run") or {}
        if (origin.get("repository_id") != REPOSITORY_ID
                or origin.get("head_repository_id") != REPOSITORY_ID
                or origin.get("head_branch") != "v1"):
            continue
        run_id = origin.get("id")
        if type(run_id) is not int or run_id <= 0:
            raise ValueError("invalid receipt provenance")
        # The latest run object can report attempt 2 after a maintainer rerun.
        # Only attempt 1 may reserve inference, so recover its original record.
        run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
        if trusted_run(run, run_id) and run.get("head_sha") == origin.get("head_sha"):
            if run_id in runs:
                raise ValueError("duplicate receipt in one run")
            runs.add(run_id)
    return sorted(runs)


def prior_attempt(name, fetch=api):
    runs = prior_attempts(name, fetch)
    return runs[0] if runs else None


def original_status(run_id, number, fetch=api, *, name=None, mode=None, download=None):
    """Inspect original job evidence, never infer from a latest/rerun status."""
    run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
    if not trusted_run(run, run_id):
        return "unknown"
    jobs = original_jobs(run_id, fetch)
    matching = [job for job in jobs if job.get("name", "").split(" / ")[-1] == f"ct-assess-{number}"]
    if len(matching) != 1:
        return "unknown"
    job = matching[0]
    steps = job.get("steps")
    if not isinstance(steps, list):
        return "unknown"
    def step(name):
        matches = [entry for entry in steps if entry.get("name") == name]
        return matches[0] if len(matches) == 1 else {}
    reservation = step("Persist attempt reservation before inference")
    preview = step("Preview decision without publishing")
    if reservation.get("conclusion") != "success":
        return "unknown"
    if run.get("status") != "completed" or job.get("status") != "completed":
        return "started" if preview.get("status") in {"in_progress", "completed"} and preview.get("conclusion") != "skipped" else "reserved"
    if preview.get("conclusion") == "skipped":
        return "reserved_not_started"
    if preview.get("conclusion") == "success":
        return "completed_step"
    # Explicit operator recovery only. An allowlisted denial is NOT proof
    # of zero billed credits, but the completed original job and metadata
    # can establish that no validated decision or publication was produced.
    if (name and mode and preview.get("conclusion") == "failure"
            and step("Persist sanitized outcome witness").get("conclusion") == "success"
            and step("Persist sanitized publication intent").get("conclusion") in {None, "skipped"}
            and step("Apply validated plan without Copilot credentials").get("conclusion") in {None, "skipped"}):
        publishers = [entry for entry in jobs if entry.get("name", "").split(" / ")[-1] == f"ct-publish-{number}"]
        if any(entry.get("conclusion") != "skipped" for entry in publishers):
            return "unknown"
        expected = f"{name}-outcome-{run_id}"
        matches = [entry for entry in run_artifacts(run_id, fetch)
                   if entry.get("name") == expected and entry.get("expired") is False]
        if len(matches) != 1 or not positive(matches[0].get("id")) or not positive(matches[0].get("size_in_bytes"), 16384):
            return "unknown"
        if download is None:
            from conversation_store import read_zip
            download = read_zip
        result = download(matches[0]["id"], "outcome.json")
        if (isinstance(result, dict) and result.get("schema") == 2
                and result.get("status") == "failed" and result.get("mode") == mode
                and result.get("published") is False and result.get("decision_present") is False
                and result.get("cli_invocations") == 1
                and result.get("failure_kind") in {"quota_denied", "rate_limited", "authentication"}):
            return "denied_predecision"
    return "unknown"


def settled_work(kind, number, snapshot, mode, purpose="ordinary", context_id=0, fetch=api):
    report = snapshot["report"][0]
    comments = report["comments"]
    if comments.get("pageInfo", {}).get("hasPreviousPage") is not False:
        return False
    # A command may require state persistence even if the revision is the
    # same. Leave such targets to the full preparation path.
    if any(str(comment.get("body", "")).strip().casefold().startswith("/triage")
           for comment in comments["nodes"]):
        return False
    identity = work_identity(kind, number, snapshot, mode, purpose, context_id)
    name = artifact_name(kind, number, identity["work_sha256"])
    runs = prior_attempts(name, fetch)
    if not runs:
        return False
    run_id = runs[-1]
    run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
    if not trusted_run(run, run_id) or run.get("status") != "completed":
        return False
    jobs = original_jobs(run_id, fetch)
    assessments = [job for job in jobs if job.get("name", "").split(" / ")[-1] == f"ct-assess-{number}"]
    if len(assessments) != 1:
        return False
    def passed(job, steps):
        return (job.get("status") == "completed" and job.get("conclusion") == "success"
                and all(sum(step.get("name") == name and step.get("conclusion") == "success"
                            for step in job.get("steps", [])) == 1 for name in steps))
    target = assessments[0]
    if not passed(target, ["Persist attempt reservation before inference", "Preview decision without publishing",
                           "Persist sanitized outcome witness"]):
        return False
    if mode == "preview":
        return True
    state_steps = ["Persist publication outcome", "Persist conversation state", "Confirm conversation state visibility"]
    publishers = [job for job in jobs if job.get("name", "").split(" / ")[-1] == f"ct-publish-{number}"]
    # New two-job contract. Old single-job receipts remain valid for dedup in
    # reserve, but do not provide the early-skip optimization.
    return len(publishers) == 1 and passed(publishers[0], state_steps)


def reserve(kind, number, snapshot, run_id, output_dir, fetch=api, *,
            mode="preview", purpose="ordinary", context_id=0, recover_run=0):
    identity = work_identity(kind, number, snapshot, mode, purpose, context_id)
    name = artifact_name(kind, number, identity["work_sha256"])
    previous = prior_attempts(name, fetch)
    if recover_run:
        # Owner authorization and publication opt-in are checked at ingress.
        # Recovered work must have exactly the same semantic identity and mode.
        if (purpose != "ordinary" or not positive(recover_run)
                or recover_run not in previous or run_id in previous):
            raise ValueError("recovery must match a prior ordinary attempt")
        if any(original_status(old, number, fetch, name=name, mode=mode)
               not in {"reserved_not_started", "denied_predecision"} for old in previous):
            raise ValueError("original attempt may have produced a decision or effect; recovery refused")
    elif previous:
        # Do not retry an ambiguous, completed or denied model attempt on a
        # schedule. Only definitive no-start witnesses can be recovered
        # automatically. Check newest first; common completed work is cheap.
        if any(original_status(old, number, fetch) != "reserved_not_started" for old in reversed(previous)):
            return None, previous[0]
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt = {**identity, "run_id": run_id, "status": "attempt_reserved",
               "prior_runs": previous}
    (output_dir / "attempt.json").write_text(json.dumps(receipt) + "\n", encoding="utf-8")
    return name, None


def main():
    try:
        number = int(os.environ["TRIAGE_NUMBER"])
        run_id = int(os.environ["GITHUB_RUN_ID"])
        if run_id <= 0 or os.environ["GITHUB_RUN_ATTEMPT"] != "1":
            raise ValueError("invalid run")
        snapshot = json.loads(pathlib.Path(os.environ["TRIAGE_PREPARED_PATH"]).read_text(encoding="utf-8"))
        directory = pathlib.Path(os.environ["TRIAGE_RECEIPT_DIR"])
        name, previous = reserve(os.environ["TRIAGE_KIND"], number, snapshot, run_id,
                                 directory, mode=os.environ.get("TRIAGE_MODE", "preview"),
                                 purpose=os.environ.get("TRIAGE_PURPOSE", "ordinary"),
                                 context_id=int(os.environ.get("TRIAGE_CONTEXT_ID", "0")),
                                 recover_run=int(os.environ.get("TRIAGE_RECOVER_RUN", "0")))
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"ready={'true' if name else 'false'}\n")
            if name:
                output.write(f"name={name}\n")
                receipt = json.loads((directory / "attempt.json").read_text(encoding="utf-8"))
                output.write(f"prior_runs={json.dumps(receipt['prior_runs'], separators=(',', ':'))}\n")
        if previous is not None:
            print(f"TRIAGE_RECEIPT=SKIP (prior attempt in run {previous}; inspect original outcome)")
        else:
            print("TRIAGE_RECEIPT=RESERVED (upload required before inference)")
        return 0
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError):
        print("TRIAGE_RECEIPT=ERROR (unable to establish safe attempt identity)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
