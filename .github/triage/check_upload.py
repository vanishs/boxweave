"""Hosted transport witness; production must see its trusted reservation.

The PR-only probe uploads synthetic metadata and proves its actual producer is
not trusted by the production receipt gate. It does not call any AI or mutate
reports. Do not interpret a probe as a production assessment receipt.
"""
import hashlib
import json
import os
from pathlib import Path
import sys

from receipts import (artifact_name, prior_attempt, prior_attempts, read_uploaded, trusted_run,
                      WORKFLOW_ID, WORKFLOW_PATH)


def main():
    mode = sys.argv[1]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    event = os.environ["GITHUB_EVENT_NAME"]
    if mode == "prepare-probe":
        if event != "pull_request":
            raise ValueError("probe requires a PR validation event")
        digest = hashlib.sha256(f"hosted-transport-probe:{run_id}:{attempt}".encode()).hexdigest()
        name = artifact_name("issue", 2147483647, digest)
        path = Path(os.environ["RUNNER_TEMP"]) / "ct-transport-probe.json"
        path.write_text(json.dumps({"schema": 2, "probe": True, "run_id": run_id,
                                    "run_attempt": attempt}) + "\n", encoding="utf-8")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"name={name}\n")
        return

    if mode not in {"verify", "verify-plan", "verify-state", "verify-envelope", "verify-probe"}:
        raise ValueError("unknown verification mode")
    name = os.environ["TRIAGE_RECEIPT_NAME"]
    run = read_uploaded(name, int(os.environ["TRIAGE_ARTIFACT_ID"]), run_id, attempt)
    if mode in {"verify", "verify-plan", "verify-state", "verify-envelope"}:
        if attempt != 1 or not trusted_run(run, run_id):
            raise ValueError("production reservation is not from the trusted assessment run")
        if mode == "verify-envelope":
            if not name.startswith("ct-envelope-v1-") or not name.endswith(f"-{run_id}"):
                raise ValueError("invalid encrypted handoff witness")
            print("CT_ENVELOPE=VISIBLE")
            return
        if mode == "verify-state":
            if not name.startswith("ct-conversation-v1-"):
                raise ValueError("invalid conversation witness")
            print("CT_CONVERSATION=VISIBLE")
            return
        if mode == "verify-plan":
            if not name.startswith("ct-plan-v1-") or not name.endswith(f"-{run_id}"):
                raise ValueError("invalid publication plan witness")
            print("CT_PLAN=VISIBLE (trusted publication intent)")
            return
        prior = json.loads(os.environ.get("TRIAGE_PRIOR_RUNS", "[]"))
        if (not isinstance(prior, list) or any(type(value) is not int or value <= 0 for value in prior)
                or len(set(prior)) != len(prior) or run_id in prior
                or prior_attempts(name) != sorted(prior + [run_id])):
            raise ValueError("current reservation not recognized; possible competing attempt")
        print("TRIAGE_RECEIPT=VISIBLE (trusted reservation confirmed by REST)")
        return

    if (event != "pull_request" or run.get("event") != "pull_request"
            or run.get("workflow_id") != WORKFLOW_ID or run.get("path") != WORKFLOW_PATH
            or trusted_run(run, run_id) or prior_attempt(name) is not None):
        raise ValueError("PR probe producer was not properly rejected")
    print("CT_TRANSPORT_PROBE=PASS (real upload visible; original attempt verified; PR receipt rejected)")


if __name__ == "__main__":
    main()
