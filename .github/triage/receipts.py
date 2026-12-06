"""Bounded, provenance-checked inference attempt receipts.

Artifacts are immutable, finite-retention witnesses, not conversation state.
Never deserialize another run's artifact or use its contents as instructions.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time

from gate import KINDS, REPOSITORY, REPOSITORY_ID, allowed_author

WORKFLOW_ID = 442648851
WORKFLOW_PATH = ".github/workflows/copilot-triage.yml"
EVENTS = {"issues", "issue_comment", "discussion", "discussion_comment",
          "workflow_dispatch", "schedule"}
MAX_ARTIFACTS = 100


def api(endpoint):
    return json.loads(subprocess.check_output(
        ["gh", "api", endpoint], stderr=subprocess.DEVNULL, timeout=20))


def fingerprint(kind, number, snapshot):
    if kind not in KINDS or type(number) is not int or not 0 < number <= 2147483647:
        raise ValueError("invalid receipt target")
    report = snapshot["report"][0]
    if not allowed_author(report.get("author")):
        raise ValueError("ineligible prepared author")
    if report.get("closed") is not False:
        raise ValueError("closed prepared report")
    if kind == "pull_request" and (
            report.get("baseRefName") != "v1" or report.get("isDraft") is not False
            or not re.fullmatch(r"[0-9a-f]{40}", report.get("headRefOid", ""))):
        raise ValueError("ineligible prepared PR")
    # Include report content, head, reviews and comments; omit runner-local
    # clock/state and the repository-wide label catalog. No user text is saved.
    payload = json.dumps([kind, number, report], sort_keys=True,
                         separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def artifact_name(kind, number, digest):
    if (kind not in KINDS or type(number) is not int or not 0 < number <= 2147483647
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("invalid receipt identity")
    return f"ct-attempt-v1-{kind}-{number}-{digest}"


def trusted_run(run, run_id):
    return (run.get("id") == run_id and run.get("workflow_id") == WORKFLOW_ID
            and run.get("path") == WORKFLOW_PATH and run.get("event") in EVENTS
            and run.get("head_branch") == "v1" and run.get("run_attempt") == 1
            and (run.get("repository") or {}).get("id") == REPOSITORY_ID
            and (run.get("head_repository") or {}).get("id") == REPOSITORY_ID)


def artifact_listing(name, fetch=api):
    # Exact name is generated exclusively from validated kind/number/digest.
    if not re.fullmatch(r"ct-attempt-v1-(issue|pull_request|discussion)-[1-9][0-9]*-[0-9a-f]{64}", name):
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


def prior_attempt(name, fetch=api):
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
            return run_id
    return None


def reserve(kind, number, snapshot, run_id, output_dir, fetch=api):
    digest = fingerprint(kind, number, snapshot)
    name = artifact_name(kind, number, digest)
    previous = prior_attempt(name, fetch)
    if previous is not None:
        return None, previous
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": 1, "kind": kind, "number": number,
               "snapshot_sha256": digest, "run_id": run_id, "status": "attempt_reserved"}
    (output_dir / "attempt.json").write_text(json.dumps(receipt) + "\n", encoding="utf-8")
    return name, None


def main():
    try:
        number = int(os.environ["TRIAGE_NUMBER"])
        run_id = int(os.environ["GITHUB_RUN_ID"])
        if run_id <= 0 or os.environ["GITHUB_RUN_ATTEMPT"] != "1":
            raise ValueError("invalid run")
        snapshot = json.loads(pathlib.Path(os.environ["TRIAGE_PREPARED_PATH"]).read_text(encoding="utf-8"))
        name, previous = reserve(os.environ["TRIAGE_KIND"], number, snapshot, run_id,
                                 pathlib.Path(os.environ["TRIAGE_RECEIPT_DIR"]))
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"ready={'true' if name else 'false'}\n")
            if name:
                output.write(f"name={name}\n")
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
