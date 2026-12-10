"""Typed independent-recipient Artifact stage; no new transport or authority."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat

from artifact_handoff import MAX_FILE, HandoffError, handoff
from bob_maintenance import PROJECT
from bob_workspace import DIGEST, SHA, absolute, new_directory, write_json


def target(project, commit, artifact_id, size, sha256):
    if (not isinstance(project, str) or not PROJECT.fullmatch(project)
            or not isinstance(commit, str) or not SHA.fullmatch(commit)
            or not isinstance(artifact_id, str) or not re.fullmatch(r"[0-9a-f]{32}", artifact_id)
            or type(size) is not int or not 0 <= size <= MAX_FILE
            or not isinstance(sha256, str) or not DIGEST.fullmatch(sha256)):
        raise ValueError("exact reviewed Artifact and controller required")
    return {"project": project, "expected_commit": commit, "artifact_id": artifact_id,
            "size": size, "sha256": sha256}


class BoundReader:
    """Check the build on both existing handoff Project observations."""
    def __init__(self, client, expected):
        self.client = client
        self.expected = expected

    def host_status(self):
        status = self.client.host_status()
        if status.get("commit") != self.expected["expected_commit"]:
            raise HandoffError("authenticated controller build differs",
                               code="HANDOFF_CONTROLLER_MISMATCH")
        return status

    def call(self, name, args):
        if name != "artifact_read":
            raise ValueError("Artifact stage only supports reads")
        return self.client.call(name, args)


def checked_copy(directory, expected, receipt):
    path = absolute(directory) / (expected["artifact_id"] + ".bin")
    if (receipt.get("status") != "VERIFIED_COPY"
            or receipt.get("path") != str(path)
            or any(receipt.get(k) != expected[k] for k in ("project", "artifact_id", "size", "sha256"))):
        raise ValueError("Artifact receipt differs")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        before = os.fstat(src.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                or before.st_mode & 0o077 or before.st_size != expected["size"]):
            raise ValueError("Artifact copy identity differs")
        count = 0
        whole = hashlib.sha256()
        for block in iter(lambda: src.read(128*1024), b""):
            count += len(block)
            if count > expected["size"]:
                raise ValueError("Artifact copy length changed")
            whole.update(block)
        after = os.fstat(src.fileno())
        if (count != expected["size"] or whole.hexdigest() != expected["sha256"]
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Artifact copy bytes differ")
    return {"path": str(path), "size": count, "sha256": whole.hexdigest()}


def receive(client, directory, expected):
    expected = target(expected["project"], expected["expected_commit"], expected["artifact_id"],
                      expected["size"], expected["sha256"])
    directory = new_directory(directory)
    try:
        copy = handoff(BoundReader(client, expected), project=expected["project"],
                       artifact_id=expected["artifact_id"], size=expected["size"],
                       digest=expected["sha256"], directory=directory)
        record = checked_copy(directory, expected, copy)
    except HandoffError as exc:
        result = {"verdict": "REVIEW_REQUIRED", "diagnostic_code": exc.code,
                  "target": expected}
    else:
        result = {"verdict": "PASS", "target": expected, "copy": copy, "file": record}
    write_json(directory/"index.json", result)
    return result
