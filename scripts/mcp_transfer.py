"""Focused disposable-fixture transfers through the existing MCP scenario runner."""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import uuid

from mcp_operation import OID, observations
from mcp_suite import Journal, run, validate
from mcp_testkit import MCPProtocolError

MAX_UPLOAD = 1024 * 1024
MAX_CHUNKS = 64
MAX_STREAM_UPLOAD = 128 * 1024 * 1024
MAX_CHUNK_BYTES = 1024 * 1024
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


def inspect_source(path, *, limit=MAX_STREAM_UPLOAD):
    """Measure an explicitly selected regular source; no symlink/device input."""
    fd = os.open(Path(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= limit:
            raise ValueError("upload source must be a regular nonempty file within the size limit")
        whole = hashlib.sha256()
        count = 0
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(block)
            if count > limit:
                raise ValueError("upload source exceeds the size limit")
            whole.update(block)
        after = os.fstat(stream.fileno())
        if (count != before.st_size or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("source changed while reading")
    return {"path": str(Path(path)), "size": count, "sha256": whole.hexdigest()}


def read_source(path):
    """Read an explicitly selected bounded regular source; no symlink/device input."""
    record = inspect_source(path, limit=MAX_UPLOAD)
    fd = os.open(Path(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        data = stream.read(MAX_UPLOAD + 1)
    if len(data) != record["size"] or sha256(data) != record["sha256"]:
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


def mutation_operation(reply):
    if not isinstance(reply, dict):
        raise MCPProtocolError("invalid mutation receipt")
    op = reply.get("operation") if isinstance(reply.get("operation"), dict) else reply
    operation_id = op.get("operation_id")
    if not isinstance(operation_id, str) or not OID.fullmatch(operation_id):
        raise MCPProtocolError("original operation ID missing")
    return op


def wait_original(client, operation_id, *, seconds=60):
    last = None
    for reply in observations(client, operation_id, seconds=seconds, interval=0.2):
        last = reply
        state = reply["operation"].get("state")
        if state in {"SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN"}:
            return reply
    if last is None:
        raise MCPProtocolError("original operation was not observed")
    return last


def stream_upload(client, source, destination, journal_path, run_id, *, chunk_bytes=65536):
    """Upload a reviewed regular file with negotiated chunks; never resume or overwrite."""
    destination = target(**destination)
    if type(chunk_bytes) is not int or not 1 <= chunk_bytes <= MAX_CHUNK_BYTES:
        raise ValueError("invalid chunk size")
    if not isinstance(run_id, str) or not 16 <= len(run_id.encode("utf-8")) <= 128:
        raise ValueError("run identity required")
    record = inspect_source(source)
    total = record["size"]
    digest = record["sha256"]
    ranges = (total + chunk_bytes - 1) // chunk_bytes
    if ranges > 4096:
        raise ValueError("chunk count exceeds the transfer attempt budget")
    steps = []
    with Journal(journal_path) as journal:
        journal.append({"event": "start", "run_id": run_id, "source": record,
                        "destination": destination, "chunk_bytes": chunk_bytes})
        begin = client.call("box_file_transfer", {
            "mode": "begin", "destination": destination, "size": total, "sha256": digest,
            "chunk_bytes": chunk_bytes, "max_range_attempts": ranges,
            "work_ref": run_id, "idempotency_key": run_id + "-begin"}).structured
        transfer_id = mutation_operation(begin)["operation_id"]
        journal.append({"event": "begin", "receipt": begin})
        observed = wait_original(client, transfer_id)
        journal.append({"event": "begin-observed", "receipt": observed})
        if observed["operation"].get("state") != "SUCCEEDED":
            raise MCPProtocolError("begin did not succeed")
        with open(source, "rb") as stream:
            offset = 0
            while offset < total:
                progress = client.call("operation_get", {"operation_id": transfer_id}).structured
                nxt = ((progress.get("transfer_progress") or {}).get("next_range") or {})
                length = min(chunk_bytes, total - offset)
                if nxt.get("offset") != offset or nxt.get("length") != length:
                    raise MCPProtocolError("unexpected next transfer range")
                raw = stream.read(length)
                if len(raw) != length:
                    raise ValueError("source changed while reading")
                chunk = client.call("box_file_transfer", {
                    "mode": "chunk", "transfer_id": transfer_id, "offset": offset,
                    "content_base64": base64.b64encode(raw).decode("ascii"),
                    "sha256": sha256(raw), "work_ref": run_id,
                    "idempotency_key": f"{run_id}-chunk-{offset}"}).structured
                chunk_id = mutation_operation(chunk)["operation_id"]
                observed = wait_original(client, chunk_id)
                journal.append({"event": "chunk", "offset": offset, "receipt": observed})
                if observed["operation"].get("state") != "SUCCEEDED":
                    raise MCPProtocolError("chunk did not succeed")
                offset += length
                steps.append(offset)
        commit = client.call("box_file_transfer", {
            "mode": "commit", "transfer_id": transfer_id, "work_ref": run_id,
            "idempotency_key": run_id + "-commit"}).structured
        commit_id = mutation_operation(commit)["operation_id"]
        observed = wait_original(client, commit_id)
        journal.append({"event": "commit", "receipt": observed})
        if observed["operation"].get("state") != "SUCCEEDED":
            raise MCPProtocolError("commit did not succeed")
        digest_reply = client.call("box_file_read", {
            "mode": "digest", "box_id": destination["box_id"],
            "path": destination["path"]}).structured
        journal.append({"event": "digest", "receipt": digest_reply})
        verdict = ("PASS" if digest_reply.get("complete") is True
                   and digest_reply.get("sha256") == digest else "FAIL")
        report = {"scope": "AUTHORIZED_LOCAL_WORKFLOW", "verdict": verdict,
                  "run_id": run_id, "transfer_id": transfer_id, "source": record,
                  "destination": destination, "verified_prefix_bytes": total,
                  "destination_sha256": digest_reply.get("sha256")}
        journal.append({"event": "finish", "report": report})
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
