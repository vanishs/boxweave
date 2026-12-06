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
MAX_ARTIFACTS = 100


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


def artifact_listing(name, fetch=api):
    # Exact name is generated exclusively from validated kind/number/digest.
    if not re.fullmatch(r"ct-(?:attempt-v2-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64}|plan-v1-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64}-[1-9][0-9]*|conversation-v1-(?:issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64})", name):
        raise ValueError("invalid artifact name")
    result = fetch(f"repos/{REPOSITORY}/actions/artifacts?name={name}&per_page={MAX_ARTIFACTS}")
    artifacts = result["artifacts"]
    count = result["total_count"]
    if (type(count) is not int or not isinstance(artifacts, list)
            or count != len(artifacts) or count > MAX_ARTIFACTS):
        raise ValueError("receipt inventory unavailable or incomplete")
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


def original_status(run_id, number, fetch=api):
    """Inspect original job evidence, never infer from a latest/rerun status."""
    run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
    if not trusted_run(run, run_id):
        return "unknown"
    result = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1/jobs?per_page=100")
    jobs = result.get("jobs")
    if not isinstance(jobs, list) or result.get("total_count") != len(jobs):
        raise ValueError("incomplete original job inventory")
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
    return "unknown"


def reserve(kind, number, snapshot, run_id, output_dir, fetch=api, *,
            mode="preview", purpose="ordinary", context_id=0, recover_run=0):
    identity = work_identity(kind, number, snapshot, mode, purpose, context_id)
    name = artifact_name(kind, number, identity["work_sha256"])
    previous = prior_attempts(name, fetch)
    if recover_run:
        # Owner authorization is checked at the event gate. Only ordinary
        # read-only previews have this recovery route. All prior attempts
        # must have definitive original skipped-inference evidence.
        if (mode != "preview" or purpose != "ordinary" or not positive(recover_run)
                or recover_run not in previous or run_id in previous):
            raise ValueError("recovery must match a prior ordinary preview")
        if any(original_status(old, number, fetch) != "reserved_not_started" for old in previous):
            raise ValueError("original attempt may have reached inference; recovery refused")
    elif previous:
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
