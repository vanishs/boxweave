"""Disposable, provenance-checked numeric candidate index; not release evidence."""
import json
import time
import re
from pathlib import Path

from conversation_store import read_zip
from gate import REPOSITORY, REPOSITORY_ID
from receipts import api, artifact_listing, original_jobs, trusted_run
from work_identity import digest, positive
from prefilter import FAILURES

NAME = "ct-release-index-v1"
MAX_BYTES = 131072
MAX_REFERENCES = 2000
MAX_ENTRIES = 200
TTL = 7 * 86400


def key(release):
    # Source delta, exact notes and release identity are immutable inputs to
    # candidate discovery. PR bodies may still change: refresh every 7 days.
    return digest(["release-index-v1", release["id"], release["source"], release["base_source"],
                   release["notes_sha256"], release["published_at"]])


def checked_numbers(rows):
    if not isinstance(rows, list) or len(rows) > MAX_REFERENCES:
        raise ValueError("release reference inventory exceeds bound")
    if any(not isinstance(row, dict) or not positive(row.get("number"), 2147483647) for row in rows):
        raise ValueError("invalid release candidate reference")
    return sorted({row["number"] for row in rows})


def validate(data, run_id, now):
    if (not isinstance(data, dict) or set(data) != {"schema", "run_id", "entries"}
            or data["schema"] != 1 or data["run_id"] != run_id
            or not isinstance(data["entries"], dict) or len(data["entries"]) > MAX_ENTRIES):
        raise ValueError("invalid candidate index")
    result = {}
    for identity, entry in data["entries"].items():
        if (not re.fullmatch(r"[0-9a-f]{64}", identity) or not isinstance(entry, dict)
                or set(entry) != {"checked_at", "numbers"}
                or type(entry["checked_at"]) is not int or not 0 < entry["checked_at"] <= now
                or not isinstance(entry["numbers"], list) or len(entry["numbers"]) > MAX_REFERENCES
                or any(not positive(number, 2147483647) for number in entry["numbers"])
                or entry["numbers"] != sorted(set(entry["numbers"]))):
            raise ValueError("invalid candidate index entry")
        if now - entry["checked_at"] < TTL:
            result[identity] = entry
    return result


def restore(now, fetch=api, download=read_zip):
    for artifact in sorted(artifact_listing(NAME, fetch), key=lambda item: (item.get("created_at", ""), item.get("id", 0)), reverse=True):
        if artifact["expired"]:
            continue
        origin = artifact.get("workflow_run") or {}
        rid = origin.get("id")
        if (not positive(rid) or origin.get("repository_id") != REPOSITORY_ID
                or origin.get("head_repository_id") != REPOSITORY_ID or origin.get("head_branch") != "v1"):
            continue
        run = fetch(f"repos/{REPOSITORY}/actions/runs/{rid}/attempts/1")
        if not trusted_run(run, rid) or run.get("event") != "schedule" or run.get("head_sha") != origin.get("head_sha"):
            continue
        jobs = [job for job in original_jobs(rid, fetch) if job.get("name") == "discover-prs"]
        if len(jobs) != 1 or jobs[0].get("status") != "completed" or jobs[0].get("conclusion") != "success":
            continue
        if not any(step.get("name") == "Persist numeric release candidate index" and step.get("conclusion") == "success"
                   for step in jobs[0].get("steps", [])):
            continue
        if not positive(artifact.get("id")) or not positive(artifact.get("size_in_bytes"), MAX_BYTES):
            raise ValueError("invalid candidate index artifact size")
        return validate(download(artifact["id"], "release-index.json", MAX_BYTES), rid, now)
    return {}


class Index:
    def __init__(self, now=None, entries=None):
        self.now = int(time.time()) if now is None else now
        self.entries = entries or {}
        self.used = {}
        self.hits = 0
        self.misses = 0

    def candidates(self, release, numbers, discover):
        identity = key(release)
        row = self.entries.get(identity)
        if row is not None:
            self.hits += 1
        else:
            self.misses += 1
            row = {"checked_at": self.now, "numbers": checked_numbers(discover(release, None))}
        self.used[identity] = row
        return [{"number": number} for number in row["numbers"] if number in set(numbers)]

    def save(self, path, run_id):
        data = {"schema": 1, "run_id": run_id, "entries": {**self.entries, **self.used}}
        # An oversized index is expendable; never fail the maintenance lane.
        if len(data["entries"]) > MAX_ENTRIES:
            return False
        raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
        if len(raw) > MAX_BYTES:
            return False
        Path(path).write_bytes(raw)
        return True
