"""Focused Artifact composition using the existing verified handoff and scenario runner."""
from __future__ import annotations

import hashlib

from artifact_handoff import MAX_FILE, MAX_PAGES, check_project, inspect_artifact, read_page
from mcp_operation import OID
from mcp_suite import validate
from mcp_transfer import SHA, binding, digest_step, eq, mutation, target


def reviewed(artifact_id, size, digest):
    if (not isinstance(artifact_id, str) or not OID.fullmatch(artifact_id)
            or type(size) is not int or not 0 <= size <= MAX_FILE
            or not isinstance(digest, str) or not SHA.fullmatch(digest)):
        raise ValueError("exact reviewed Artifact ID, size and SHA-256 required")


def detail_step(artifact_ref, size, digest):
    return {"id": "verify-sealed", "tool": "artifact_read",
            "args": {"mode": "detail", "artifact_id": artifact_ref},
            "assert": [eq("/artifacts/0/artifact_id", artifact_ref),
                       eq("/artifacts/0/kind", "file"), eq("/artifacts/0/state", "SEALED"),
                       eq("/artifacts/0/size", size), eq("/artifacts/0/verified_bytes", size),
                       eq("/artifacts/0/sha256", digest),
                       {"path": "/artifacts/1", "exists": False}]}


def seal_case(source, size, digest):
    source = target(**source)
    reviewed("0"*32, size, digest)
    seal = {"id": "seal", "tool": "artifact_apply",
            "args": {"action": "from_file", "source_box_id": "${source_box}",
                     "source_path": "${source_path}", "idempotency_key": "${run_id}-seal",
                     "work_ref": "${run_id}"},
            "wait": {"state": "SUCCEEDED", "timeout_seconds": 120},
            "capture": {"artifact": "/operation/artifact_id"}}
    return validate({"schema_version": 1, "id": "bob-artifact-seal",
                     "variables": {**binding("source", source), "expected_sha256": digest},
                     "steps": [digest_step("verify-source", "source"), seal,
                               detail_step("${artifact}", size, digest)]})


def publish_case(artifact_id, size, digest, destination):
    reviewed(artifact_id, size, digest)
    destination = target(**destination)
    return validate({"schema_version": 1, "id": "bob-artifact-publish",
                     "variables": {**binding("destination", destination), "expected_sha256": digest,
                                   "artifact": artifact_id},
                     "steps": [detail_step("${artifact}", size, digest),
                               mutation("publish", "from_artifact",
                                        {"artifact_id": "${artifact}", "destination": "${destination}"}),
                               digest_step("verify-destination", "destination")]})


def verify(client, *, project, artifact_id, size, digest):
    """Read-only complete range digest; no file publication, raw output or execution."""
    reviewed(artifact_id, size, digest)
    if not isinstance(project, str) or not project:
        raise ValueError("expected Project required")
    check_project(client, project)
    limit = inspect_artifact(client, artifact_id, size, digest)
    if (size + limit - 1)//limit > MAX_PAGES:
        raise ValueError("Artifact exceeds bounded read budget")
    whole = hashlib.sha256()
    pages = offset = 0
    if not size:
        read_page(client, artifact_id, 0, 1, 0)
        pages += 1
    while offset < size:
        data = read_page(client, artifact_id, offset, min(limit, size-offset), size)
        whole.update(data)
        offset += len(data)
        pages += 1
    check_project(client, project)
    inspect_artifact(client, artifact_id, size, digest)
    observed = whole.hexdigest()
    return {"artifact_id": artifact_id, "size": offset, "sha256": observed,
            "pages": pages, "project": project,
            "verdict": "VERIFIED_ARTIFACT" if observed == digest else "DIGEST_MISMATCH",
            "scope": "READ_ONLY_ARTIFACT_BYTES_NOT_PROVENANCE"}
