"""Hosted credential-free metadata transport probe for the state archive."""
import json
import os
from pathlib import Path
import sys

from conversation_store import scope_identity, state_name, read_zip, restore, validate_state
from receipts import read_uploaded, trusted_run

SCOPE = "vanishs/boxweave/issue/2147483647/report"


def main():
    if os.environ["GITHUB_EVENT_NAME"] != "pull_request":
        raise ValueError("state probe is restricted to PR validation")
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    if sys.argv[1] == "prepare":
        kind, number, digest = scope_identity(SCOPE)
        value = {"schema": 1, "kind": kind, "number": number, "scope_sha256": digest,
                 "run_id": run_id, "state": {"seen": ["a" * 64], "muted": True}}
        directory = Path(os.environ["RUNNER_TEMP"]) / "ct-state-probe"
        directory.mkdir(exist_ok=True)
        (directory / "state.json").write_text(json.dumps(value), encoding="utf-8")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"name={state_name(SCOPE)}\n")
        return
    artifact_id = int(os.environ["TRIAGE_ARTIFACT_ID"])
    producer = read_uploaded(state_name(SCOPE), artifact_id, run_id, attempt)
    if trusted_run(producer, run_id):
        raise ValueError("PR-origin state unexpectedly trusted")
    decoded = validate_state(read_zip(artifact_id), SCOPE, run_id)
    if not decoded["muted"] or restore(SCOPE) is not None:
        raise ValueError("state transport or trust boundary failed")
    print("CT_STATE_TRANSPORT=PASS (real bounded ZIP read; PR state not restored)")


if __name__ == "__main__":
    main()
