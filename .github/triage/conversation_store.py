"""Restore only small schema-checked metadata from a proven CT producer.

No cache write override, extracted files, raw conversation, or executable
artifact content. Missing/expired history is not an exactly-once guarantee.
"""
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys
import zipfile

from gate import KINDS, REPOSITORY, REPOSITORY_ID
from receipts import api, artifact_listing, trusted_run
from work_identity import positive

HEX = re.compile(r"[0-9a-f]{64}")
FLAGS = {"muted", "initial_assessed", "maintainer_replied", "review_wanted"}
MAX_BYTES = 16384


def scope_identity(scope):
    parts = scope.split("/", 4)
    if len(parts) != 5 or "/".join(parts[:2]) != REPOSITORY or parts[2] not in KINDS:
        raise ValueError("invalid conversation scope")
    kind, raw, thread = parts[2:]
    if not raw.isascii() or not raw.isdecimal() or not positive(int(raw), 2147483647) or raw != str(int(raw)):
        raise ValueError("invalid conversation number")
    if not thread or len(thread) > 256:
        raise ValueError("invalid conversation thread")
    return kind, int(raw), hashlib.sha256(scope.encode("utf-8")).hexdigest()


def state_name(scope):
    kind, number, digest = scope_identity(scope)
    return f"ct-conversation-v1-{kind}-{number}-{digest}"


def validate_state(value, scope, run_id):
    kind, number, digest = scope_identity(scope)
    if (not isinstance(value, dict) or set(value) != {"schema", "kind", "number", "scope_sha256", "run_id", "state"}
            or value["schema"] != 1 or value["kind"] != kind or value["number"] != number
            or value["scope_sha256"] != digest or value["run_id"] != run_id):
        raise ValueError("conversation witness identity mismatch")
    state = value["state"]
    if not isinstance(state, dict) or set(state) - (FLAGS | {"seen", "processed", "reviewed_head"}):
        raise ValueError("unexpected conversation state")
    seen = state.get("seen")
    if not isinstance(seen, list) or len(seen) > 100 or any(not isinstance(x, str) or not HEX.fullmatch(x) for x in seen):
        raise ValueError("invalid seen signatures")
    if any(type(state[key]) is not bool for key in FLAGS & state.keys()):
        raise ValueError("invalid conversation flags")
    if "muted" not in state:
        raise ValueError("missing mute state")
    for key, pattern in [("processed", HEX), ("reviewed_head", re.compile(r"[0-9a-f]{40}"))]:
        if key in state and (not isinstance(state[key], str) or not pattern.fullmatch(state[key])):
            raise ValueError("invalid conversation fingerprint")
    return {"version": 1, "replies": [], **state}


def read_zip(artifact_id, filename="state.json"):
    if not positive(artifact_id):
        raise ValueError("invalid artifact ID")
    data = subprocess.check_output(["gh", "api", f"repos/{REPOSITORY}/actions/artifacts/{artifact_id}/zip"],
                                   stderr=subprocess.DEVNULL, timeout=20)
    if len(data) > MAX_BYTES:
        raise ValueError("conversation archive too large")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or entries[0].filename != filename or entries[0].file_size > MAX_BYTES:
            raise ValueError("unexpected conversation archive")
        return json.loads(archive.read(entries[0]))


def producer(artifact, number, fetch=api):
    origin = artifact.get("workflow_run") or {}
    if (origin.get("repository_id") != REPOSITORY_ID or origin.get("head_repository_id") != REPOSITORY_ID
            or origin.get("head_branch") != "v1"):
        return None
    run_id = origin.get("id")
    if not positive(run_id):
        raise ValueError("invalid conversation origin")
    run = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1")
    if not trusted_run(run, run_id) or run.get("head_sha") != origin.get("head_sha"):
        return None
    result = fetch(f"repos/{REPOSITORY}/actions/runs/{run_id}/attempts/1/jobs?per_page=100")
    jobs = result.get("jobs")
    if not isinstance(jobs, list) or result.get("total_count") != len(jobs):
        raise ValueError("incomplete conversation producer jobs")
    jobs = [job for job in jobs if job.get("name", "").split(" / ")[-1] == f"ct-assess-{number}"]
    if len(jobs) != 1 or jobs[0].get("status") != "completed":
        raise ValueError("unsettled conversation producer")
    steps = [step for step in jobs[0].get("steps", []) if step.get("name") == "Persist conversation state"]
    if len(steps) != 1 or steps[0].get("conclusion") != "success":
        raise ValueError("conversation publication unconfirmed")
    return run_id


def restore(scope, fetch=api, download=read_zip):
    _, number, _ = scope_identity(scope)
    entries = artifact_listing(state_name(scope), fetch)
    for artifact in sorted(entries, key=lambda x: (x.get("created_at", ""), x.get("id", 0)), reverse=True):
        if artifact["expired"]:
            continue
        run_id = producer(artifact, number, fetch)
        if run_id is None:
            continue
        if not positive(artifact.get("id")) or not positive(artifact.get("size_in_bytes"), MAX_BYTES):
            raise ValueError("invalid conversation artifact size")
        return validate_state(download(artifact["id"]), scope, run_id)
    return None


def main():
    scope, directory = sys.argv[1:]
    _, _, digest = scope_identity(scope)
    data = restore(scope)
    if data is not None:
        path = pathlib.Path(directory) / (digest + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    print("CT_CONVERSATION=" + ("RESTORED" if data is not None else "NO_RETAINED_STATE"))


if __name__ == "__main__":
    main()
