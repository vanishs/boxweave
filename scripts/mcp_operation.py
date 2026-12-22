"""Bounded read-only original observation and Exec output verification."""
from __future__ import annotations

import base64
import hashlib
import re
import time

from mcp_testkit import FINAL_STATES, MCPProtocolError, MCPToolError

OID = re.compile(r"[0-9a-f]{32}")
MAX_STREAM = 16 * 1024 * 1024


def _busy_original(exc):
    diagnostic = getattr(exc, "diagnostic", None) or {}
    if diagnostic.get("code") != "RESOURCE_BUSY":
        return None
    action = diagnostic.get("next_action") if isinstance(diagnostic.get("next_action"), dict) else {}
    original = action.get("operation_id")
    wait_ms = action.get("wait_ms")
    if not isinstance(original, str) or not OID.fullmatch(original):
        return None
    if type(wait_ms) is not int or not 0 <= wait_ms <= 20000:
        wait_ms = 1000
    return original, wait_ms


def observations(client, operation_id, *, seconds=30, interval=0.25, on_attempt=None):
    """Yield verified original replies. Never dispatch, cancel or retry a mutation."""
    if not isinstance(operation_id, str) or not OID.fullmatch(operation_id):
        raise ValueError("exact original ID required")
    if not 0 <= seconds <= 3600 or not 0 <= interval <= 60:
        raise ValueError("invalid observation bounds")
    deadline = time.monotonic() + seconds
    while True:
        remaining = max(0, deadline - time.monotonic())
        if on_attempt is not None:
            on_attempt()
        try:
            reply = client.call("operation_get", {"operation_id": operation_id,
                                 "wait_ms": min(2000, int(remaining * 1000))}).structured
        except MCPToolError as exc:
            busy = _busy_original(exc)
            if busy is None:
                raise
            busy_id, wait_ms = busy
            if busy_id != operation_id:
                remaining_busy = max(0, deadline - time.monotonic())
                for _ in observations(client, busy_id, seconds=remaining_busy, interval=interval):
                    pass
            else:
                time.sleep(min(interval, wait_ms / 1000, max(0, deadline - time.monotonic())))
            if time.monotonic() >= deadline:
                raise
            continue
        op = reply.get("operation")
        if not isinstance(op, dict) or op.get("operation_id") != operation_id:
            raise MCPProtocolError("original operation mismatch")
        yield reply
        if op.get("state") in FINAL_STATES or time.monotonic() >= deadline:
            return
        time.sleep(min(interval, max(0, deadline - time.monotonic())))


def stream_digest(client, original, stream, exit_code, maximum, *, keep_output=False):
    """Digest observed raw bytes; optionally keep bounded guest output."""
    offset, pages = 0, 0
    digest = hashlib.sha256()
    kept = bytearray()
    while True:
        limit = min(65536, maximum - offset)
        result = client.call("operation_output_get", {
            "operation_id": original, "stream": stream, "format": "base64",
            "offset": offset, "limit": limit
        }).structured
        pages += 1
        if result.get("operation_id") != original or result.get("stream") != stream:
            raise MCPProtocolError("output identity mismatch")
        if result.get("availability") != "available":
            reason = "UNAVAILABLE"
            break
        if (result.get("offset") != offset or type(result.get("exit_code")) is not int
                or result["exit_code"] != exit_code
                or result.get("command_success") is not (exit_code == 0)):
            raise MCPProtocolError("output offset or exit mismatch")
        if result.get("format") != "base64":
            raise MCPProtocolError("unexpected output encoding")
        raw = base64.b64decode(result["content_base64"], validate=True)
        next_offset = result.get("next_offset")
        if type(next_offset) is not int or next_offset != offset + len(raw):
            raise MCPProtocolError("invalid output cursor")
        if len(raw) > limit or next_offset > maximum:
            raise MCPProtocolError("output exceeds requested page")
        digest.update(raw)
        if keep_output:
            kept.extend(raw)
        offset = next_offset
        if type(result.get("truncated")) is not bool or type(result.get("ended")) is not bool:
            raise MCPProtocolError("output coverage unverified")
        if result["truncated"]:
            reason = "TRUNCATED"
            break
        if result["ended"]:
            reason = "COMPLETE"
            break
        if not raw:
            raise MCPProtocolError("nonadvancing output cursor")
        if offset >= maximum:
            reason = "BYTE_LIMIT"
            break
        if pages >= 512:
            reason = "PAGE_LIMIT"
            break
    report = {"stream": stream, "bytes_observed": offset, "sha256_observed": digest.hexdigest(),
              "coverage": reason, "pages": pages}
    if keep_output:
        raw = bytes(kept)
        try:
            report["output_text"] = raw.decode("utf-8")
        except UnicodeDecodeError:
            report["output_text"] = None
            report["output_base64"] = base64.b64encode(raw).decode("ascii")
    return report


def observe(client, original, *, seconds=30, exec_output=False, expected_exit=0,
            max_stream_bytes=1024*1024, keep_output=False):
    if type(max_stream_bytes) is not int or not 1 <= max_stream_bytes <= MAX_STREAM:
        raise ValueError("invalid output bound")
    if type(expected_exit) is not int or not 0 <= expected_exit <= 255:
        raise ValueError("invalid expected exit")
    if keep_output and not exec_output:
        raise ValueError("keeping guest output requires Exec output verification")
    count = 0
    for reply in observations(client, original, seconds=seconds):
        count += 1
    op = reply["operation"]
    state = op.get("state")
    result = {"operation_id": original, "state": state, "observations": count,
              "scope": "READ_ONLY_ORIGINAL_OBSERVATION", "safe_to_retry_unknown": False}
    if state != "SUCCEEDED":
        result["verdict"] = "UNKNOWN" if state == "UNKNOWN" else (
            "TERMINAL_NON_SUCCESS" if state in FINAL_STATES else "WAIT_EXPIRED")
        return result
    if not exec_output:
        result["verdict"] = "OPERATION_SUCCEEDED"
        return result
    diagnostic = reply.get("diagnostic", {})
    exit_code = diagnostic.get("guest_exit_code")
    if (op.get("action") != "box_exec" or type(exit_code) is not int
            or diagnostic.get("command_success") is not (exit_code == 0)):
        result["verdict"] = "EXEC_EXIT_UNVERIFIED"
        return result
    result["guest_exit_code"] = exit_code
    result["expected_exit"] = expected_exit
    result["streams"] = [stream_digest(client, original, stream, exit_code, max_stream_bytes,
                                       keep_output=keep_output)
                         for stream in ("stdout", "stderr")]
    result["verdict"] = ("OUTPUT_INCOMPLETE" if any(
        s["coverage"] != "COMPLETE" for s in result["streams"]) else
        "EXEC_VERIFIED" if exit_code == expected_exit else "EXIT_MISMATCH")
    return result
