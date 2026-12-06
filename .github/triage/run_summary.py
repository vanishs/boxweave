"""Render metadata-only CT job summaries; never a publication/retry authority."""
import json
import os
from pathlib import Path

UNKNOWN = "unavailable"
FAILURE_KINDS = {"quota_denied", "rate_limited", "authentication", "session_limit",
                 "provider_failure", "timeout", "no_decision", "unclassified_failure"}
STATUSES = {"decision_validated", "skipped", "failed", "unknown"}


def read_witness(path, schema):
    try:
        item = json.loads(Path(path).read_text(encoding="utf-8"))
        return item if isinstance(item, dict) and type(item.get("schema")) is int and item["schema"] == schema else {}
    except (OSError, ValueError, TypeError):
        return {}


def integer(value):
    return str(value) if type(value) is int and value >= 0 else UNKNOWN


def choice(value, allowed):
    return value if isinstance(value, str) and value in allowed else UNKNOWN


def outcome_summary(env, witness):
    gate, prepared, receipt, model = (env.get("CT_" + key, "") for key in
                                      ("GATE", "PREPARED", "RECEIPT", "MODEL_STEP"))
    ran = model in {"success", "failure"}
    status = choice(witness.get("status"), STATUSES) if ran else "not started"
    if not ran and model != "skipped":
        status = UNKNOWN
    reason = choice(witness.get("failure_kind"), FAILURE_KINDS) if status == "failed" else (
        "none" if status in {"decision_validated", "skipped"} else UNKNOWN)
    # A successful receipt check with ready=false is a prior attempt block,
    # not proof the original attempt completed or that publication succeeded.
    blocked = receipt == "success" and env.get("CT_READY") == "false"
    eligible = env.get("CT_ELIGIBLE")
    if gate == "success" and eligible == "false":
        disposition = "gate rejected (see gate step for reason)"
    elif prepared == "success" and env.get("CT_PREPARED_ELIGIBLE") == "false":
        disposition = "preparation skipped (see prepare step for reason)"
    elif blocked:
        disposition = "prior attempt blocked (see original receipt)"
    elif ran:
        disposition = "model step ran"
    elif model == "skipped":
        disposition = "no model step (see preceding steps)"
    else:
        disposition = UNKNOWN
    def usage(key):
        return integer(witness.get(key)) if ran else ("0" if model == "skipped" else UNKNOWN)
    return [
        ("Mode", choice(env.get("CT_MODE"), {"preview", "apply"})),
        ("Job", choice(env.get("CT_JOB_STATUS"), {"success", "failure", "cancelled"})),
        ("Eligibility / disposition", disposition),
        ("Prior attempt blocked", "1" if blocked else ("0" if receipt == "success" else UNKNOWN)),
        ("CLI invocations (attempted)", usage("cli_invocations")),
        ("Model calls", usage("model_calls")),
        ("Decision status", status),
        ("Failure kind", reason),
        ("Input tokens", usage("input_tokens")),
        ("Output tokens", usage("output_tokens")),
        ("Billed credits", UNKNOWN),
        ("Publication", "not performed in assessment job"),
    ]


def publication_summary(env, witness):
    ran = env.get("CT_PUBLISH_STEP") in {"success", "failure"}
    status = choice(witness.get("status"), {"verified", "needs_review"}) if ran else "not started"
    if not ran and env.get("CT_PUBLISH_STEP") != "skipped":
        status = UNKNOWN
    confirmed = status == "verified" and type(witness.get("published")) is bool
    completed = witness.get("completed")
    recovered = witness.get("recovered")
    return [
        ("Job", choice(env.get("CT_JOB_STATUS"), {"success", "failure", "cancelled"})),
        ("Publication status", status),
        ("Published (verified new effect)", ("1" if witness["published"] else "0") if confirmed else UNKNOWN),
        ("Completed effects observed", str(len(completed)) if ran and isinstance(completed, list) else UNKNOWN),
        ("Recovered effects observed", str(len(recovered)) if ran and isinstance(recovered, list) else UNKNOWN),
    ]


def main():
    env = os.environ
    lane = env["CT_SUMMARY_LANE"]
    if lane == "assessment":
        rows = outcome_summary(env, read_witness(env["CT_WITNESS"], 2))
    elif lane == "publication":
        rows = publication_summary(env, read_witness(env["CT_WITNESS"], 1))
    else:
        raise ValueError("unknown summary lane")
    with Path(env["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        out.write(f"## CT {lane} outcome (metadata only)\n\n| Observation | Value |\n| --- | --- |\n")
        for key, value in rows:
            out.write(f"| {key} | {value} |\n")
        out.write("\nMissing evidence is unavailable, not zero. A failed or interrupted publication may have partial effects; inspect the original run. Tokens/model calls are not billed credits.\n")


if __name__ == "__main__":
    main()
