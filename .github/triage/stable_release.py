"""Read-only consumer of BoxWeave's durable published release journal.

No publication credentials, no release mutations, no build or binary download.
The recorded independent byte-readback is authoritative; current REST metadata
is checked against it. A mismatch is not a verified stable release.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from receipts import api
from gate import REPOSITORY
from work_identity import positive

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from release_intent_remote_store import RemoteStore
from release_publication import validate_capsule, inventory

STABLE = re.compile(r"v1\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")


class ReadOnlyJournal:
    def __init__(self, fetch):
        self.fetch = fetch

    def get(self, path):
        return self.fetch(f"repos/{REPOSITORY}/{path}")


def journal(fetch=api):
    return RemoteStore(ReadOnlyJournal(fetch)).read()[1]


def stable_rows(data):
    if data.get("format") != 1 or not isinstance(data.get("intents"), dict):
        raise ValueError("invalid release journal")
    rows = {}
    for row in data["intents"].values():
        if row.get("state") != "PUBLISHED" or row.get("plan", {}).get("channel") != "stable":
            continue
        rid = row.get("release_id")
        if not positive(rid) or rid in rows:
            raise ValueError("invalid or duplicate stable release identity")
        rows[rid] = row
    return rows


def verified_row(row, fetch=api):
    value = validate_capsule(row)
    receipt = row["publication_receipt"]
    rid, tag, source = row["release_id"], value["tag"], value["source"]
    if (row["state"] != "PUBLISHED" or row["publication_stage"] != "PUBLISHED"
            or row["plan"]["channel"] != "stable" or value["prerelease"] is not False
            or not STABLE.fullmatch(tag) or receipt["publication"] != "PUBLISHED_EXACT_READBACK"
            or receipt["release_id"] != rid or receipt["tag"] != tag or receipt["source"] != source
            or receipt["seal_sha256"] != value["seal_sha256"]
            or receipt["original_artifact_id"] != value["original_artifact_id"]
            or receipt["release_json_sha256"] != value["manifest_sha256"]
            or receipt["sha256sums_sha256"] != value["checksums_sha256"]):
        raise ValueError("unverified stable publication receipt")
    release = fetch(f"repos/{REPOSITORY}/releases/{rid}")
    ref = fetch(f"repos/{REPOSITORY}/git/ref/tags/{tag}")
    if ref.get("ref") != f"refs/tags/{tag}" or ref.get("object", {}).get("type") != "commit":
        raise ValueError("direct stable tag not established")
    observed = inventory(release, value, draft=False, tag_source=ref["object"]["sha"], known_id=rid)
    assets = receipt["assets"]
    if set(observed) != set(assets) or set(assets) != set(value["files"]):
        raise ValueError("stable asset inventory changed")
    for name, asset in observed.items():
        expected = assets[name]
        if ({key: expected[key] for key in ("size", "sha256")} != value["files"][name]
                or asset["id"] != expected["id"] or asset["size"] != expected["size"]
                or asset.get("state") != "uploaded" or asset.get("digest") != "sha256:" + expected["sha256"]):
            raise ValueError("stable asset metadata changed")
    published = release.get("published_at")
    if not isinstance(published, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", published):
        raise ValueError("stable publication date unavailable")
    baseline = row["plan"]["stable_baseline"]
    base_tag, base_source = baseline["tag"], baseline["source"]
    if not STABLE.fullmatch(base_tag) or not re.fullmatch(r"[0-9a-f]{40}", base_source):
        raise ValueError("invalid stable baseline")
    return {"id": rid, "tag": tag, "source": source, "published_at": published,
            "base_tag": base_tag, "base_source": base_source, "notes_sha256": value["notes_sha256"]}


def verify_release(rid, fetch=api):
    if not positive(rid):
        raise ValueError("invalid release ID")
    row = stable_rows(journal(fetch)).get(rid)
    if row is None:
        raise ValueError("no recorded stable publication")
    return verified_row(row, fetch)


READ_FAILURES = (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError)


def observed_releases(fetch=api, on_degraded=None):
    """Strict by default. Only inventory may explicitly retain unrelated work."""
    try:
        rows = stable_rows(journal(fetch))
    except READ_FAILURES:
        if on_degraded is None:
            raise
        on_degraded("release journal unavailable; no release candidates authorized")
        return []
    verified = []
    for rid, row in rows.items():
        try:
            verified.append(verified_row(row, fetch))
        except READ_FAILURES:
            if on_degraded is None:
                raise
            on_degraded(f"release {rid}: receipt/readback unavailable; skipped")
    return sorted(verified, key=lambda value: (value["published_at"], value["id"]), reverse=True)


def all_verified(fetch=api):
    return observed_releases(fetch)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "observe":
        print(json.dumps(all_verified()))
    else:
        print(json.dumps(verify_release(int(sys.argv[1]))))
