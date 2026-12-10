"""Focused disposable-fixture transfers through the existing MCP scenario runner."""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import uuid

from mcp_operation import OID
from mcp_suite import Journal, run, validate
from mcp_testkit import MCPProtocolError

MAX_UPLOAD = 1024 * 1024
MAX_CHUNKS = 64
SHA = re.compile(r"[0-9a-f]{64}")


def target(box_id, path):
    try:
        if str(uuid.UUID(box_id)) != box_id:
            raise ValueError()
    except (ValueError, AttributeError, TypeError):
        raise ValueError("exact Box UUID required") from None
    if (not isinstance(path, str) or not path.startswith("/") or path == "/"
            or len(path.encode()) > 4096 or "\x00" in path
            or path != str(PurePosixPath(path)) or ".." in PurePosixPath(path).parts):
        raise ValueError("canonical absolute guest file path required")
    return {"box_id": box_id, "path": path}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_source(path):
    """Read an explicitly selected bounded regular source; no symlink/device input."""
    fd = os.open(Path(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_UPLOAD:
            raise ValueError("upload source must be a regular nonempty file <= 1 MiB")
        data = stream.read(MAX_UPLOAD + 1)
        after = os.fstat(stream.fileno())
        if (len(data) != before.st_size or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("source changed while reading")
    return data


def eq(path, value):
    return {"path": path, "equals": value}


def missing(path):
    return {"path": path, "exists": False}


def mutation(name, mode, args, *, capture=None):
    row = {"id": name, "tool": "box_file_transfer",
           "args": {"mode": mode, **args, "work_ref": "${run_id}",
                    "idempotency_key": "${run_id}-" + name},
           "wait": {"state": "SUCCEEDED", "timeout_seconds": 120}}
    if capture:
        row["capture"] = capture
    return row


def digest_step(name, ref):
    return {"id": name, "tool": "box_file_read",
            "args": {"mode": "digest", "box_id": "${" + ref + "_box}",
                     "path": "${" + ref + "_path}"},
            "assert": [eq("/complete", True), eq("/sha256", "${expected_sha256}")]}


def binding(name, endpoint):
    return {name: endpoint, name + "_box": endpoint["box_id"],
            name + "_path": endpoint["path"]}


def copy_case(source, destination, expected_sha256):
    source = target(**source)
    destination = target(**destination)
    if source == destination or not isinstance(expected_sha256, str) or not SHA.fullmatch(expected_sha256):
        raise ValueError("distinct source/destination and expected SHA-256 required")
    return validate({"schema_version": 1, "id": "bob-copy-verified",
        "variables": {**binding("source", source), **binding("destination", destination),
                      "expected_sha256": expected_sha256},
        "steps": [digest_step("verify-source", "source"),
                  mutation("copy", "copy", {"source": "${source}", "destination": "${destination}"}),
                  digest_step("verify-destination", "destination")]})


def progress_step(prefix, total, chunk, *, committed=False):
    checks = [eq("/transfer_progress/transfer_id", "${transfer}"),
              eq("/transfer_progress/state", "COMMITTED" if committed else "OPEN"),
              eq("/transfer_progress/verified_prefix_bytes", prefix),
              eq("/transfer_progress/total_bytes", total),
              eq("/transfer_progress/chunk_bytes", chunk),
              eq("/transfer_progress/snapshot_matches_operation", True),
              eq("/transfer_progress/stage_released", committed),
              missing("/transfer_progress/pending_range")]
    if committed:
        checks += [eq("/transfer_progress/final/kind", "commit"),
                   eq("/transfer_progress/final/operation_id", "${commit_original}")]
    elif prefix < total:
        checks += [eq("/transfer_progress/next_range/offset", prefix),
                   eq("/transfer_progress/next_range/length", min(chunk, total-prefix)),
                   missing("/transfer_progress/blocked_reason"),
                   missing("/transfer_progress/final")]
    else:
        checks += [eq("/transfer_progress/blocked_reason", "AWAITING_COMMIT"),
                   missing("/transfer_progress/next_range"), missing("/transfer_progress/final")]
    return {"id": "committed" if committed else "prefix-" + str(prefix),
            "tool": "operation_get", "args": {"operation_id": "${transfer}"},
            "assert": checks}


def upload_case(data, destination, *, chunk_bytes=65536):
    destination = target(**destination)
    if (not isinstance(data, bytes) or not 1 <= len(data) <= MAX_UPLOAD
            or type(chunk_bytes) is not int or not 1 <= chunk_bytes <= 65536
            or (len(data) + chunk_bytes - 1)//chunk_bytes > MAX_CHUNKS):
        raise ValueError("invalid bounded upload size or chunk count")
    total = len(data)
    steps = [mutation("begin", "begin", {"destination": "${destination}", "size": total,
                 "sha256": "${expected_sha256}", "chunk_bytes": chunk_bytes,
                 "max_range_attempts": (total+chunk_bytes-1)//chunk_bytes},
                 capture={"transfer": "/operation/operation_id"})]
    for offset in range(0, total, chunk_bytes):
        raw = data[offset:offset+chunk_bytes]
        steps += [progress_step(offset, total, chunk_bytes),
                  mutation("chunk-" + str(offset), "chunk", {
                      "transfer_id": "${transfer}", "offset": offset,
                      "content_base64": base64.b64encode(raw).decode("ascii"),
                      "sha256": sha256(raw)})]
    steps += [progress_step(total, total, chunk_bytes),
              mutation("commit", "commit", {"transfer_id": "${transfer}"},
                       capture={"commit_original": "/operation/operation_id"}),
              progress_step(total, total, chunk_bytes, committed=True),
              digest_step("verify-destination", "destination")]
    return validate({"schema_version": 1, "id": "bob-upload-verified",
                     "variables": {**binding("destination", destination),
                                   "expected_sha256": sha256(data)}, "steps": steps})


def execute(client, case, journal_path, run_id, *, evidence_kind="AUTHORIZED_LOCAL_WORKFLOW"):
    """Run exactly once with existing authorization and a fresh private journal."""
    with Journal(journal_path) as journal:
        report = run(case, client, inputs={}, run_id=run_id, journal=journal,
                     evidence_kind=evidence_kind)
    return report


def status(client, transfer_id):
    """Read original progress only; never resume or abort."""
    if not isinstance(transfer_id, str) or not OID.fullmatch(transfer_id):
        raise ValueError("exact begin Operation ID required")
    reply = client.call("operation_get", {"operation_id": transfer_id}).structured
    op = reply.get("operation", {})
    progress = reply.get("transfer_progress")
    if (op.get("operation_id") != transfer_id or not isinstance(progress, dict)
            or progress.get("transfer_id") != transfer_id):
        raise MCPProtocolError("original transfer identity mismatch")
    keys = ("state", "blocked_reason", "total_bytes", "verified_prefix_bytes",
            "chunk_bytes", "stage_released", "remaining_ranges",
            "range_attempts_remaining", "snapshot_matches_operation")
    result = {k: progress[k] for k in keys if k in progress}
    for field in ("next_range", "pending_range", "final"):
        item = progress.get(field)
        if isinstance(item, dict):
            result[field] = {k: item[k] for k in ("offset", "length", "kind", "operation_id") if k in item}
    return {"transfer_id": transfer_id, "operation_state": op.get("state"),
            "progress": result, "scope": "READ_ONLY_DURABLE_PROGRESS", "safe_to_retry_unknown": False}
