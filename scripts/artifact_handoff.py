#!/usr/bin/env python3
"""Operator-side download of a sealed file Artifact through existing MCP reads."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys

from mcp_testkit import (LoopbackMCP, MCPError, MCPHTTPError, MCPProtocolError,
                         MCPToolError, MCPTransportError)

MAX_FILE = 128 << 20
MAX_PAGE = 128 << 10
MAX_PAGES = 4096


class HandoffError(RuntimeError):
    """Local handoff failed; no remote mutation was requested."""

    def __init__(self, message: str, *, code: str = "HANDOFF_EVIDENCE_UNVERIFIED"):
        super().__init__(message)
        self.code = code


def open_private_directory(path: Path) -> int:
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise HandoffError("select an absolute private output directory", code="HANDOFF_DESTINATION_UNVERIFIED")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    try:
        for component in path.parts[1:]:
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise HandoffError("output directory must be owned by the operator and private", code="HANDOFF_DESTINATION_UNVERIFIED")
        return fd
    except BaseException:
        os.close(fd)
        raise


def check_directory(path: Path, fd: int) -> None:
    current = open_private_directory(path)
    try:
        if not os.path.samestat(os.fstat(current), os.fstat(fd)):
            raise HandoffError("output directory identity changed", code="HANDOFF_DESTINATION_UNVERIFIED")
    finally:
        os.close(current)


def inspect_artifact(client, artifact_id: str, size: int, digest: str) -> int:
    response = client.call("artifact_read", {"mode": "detail", "artifact_id": artifact_id}).structured
    rows = response.get("artifacts")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise HandoffError("exact Artifact detail unavailable", code="HANDOFF_ARTIFACT_UNVERIFIED")
    item = rows[0]
    if (item.get("artifact_id") != artifact_id or item.get("kind") != "file"
            or item.get("state") != "SEALED" or type(item.get("size")) is not int
            or item["size"] != size or item.get("sha256") != digest
            or type(item.get("verified_bytes")) is not int or item["verified_bytes"] != size):
        raise HandoffError("Artifact is not the reviewed sealed file", code="HANDOFF_ARTIFACT_UNVERIFIED")
    limit = response.get("max_read_chunk_bytes")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise HandoffError("unsupported Artifact read limit", code="HANDOFF_RANGE_UNVERIFIED")
    return limit


def check_project(client, project: str) -> None:
    native = client.host_status().get("native")
    if not isinstance(native, dict) or native.get("project") != project:
        raise HandoffError("authenticated controller Project does not match review", code="HANDOFF_PROJECT_MISMATCH")


def read_page(client, artifact_id: str, offset: int, length: int, size: int) -> bytes:
    response = client.call("artifact_read", {
        "mode": "read", "artifact_id": artifact_id, "offset": offset, "length": length,
    }).structured
    page = response.get("range")
    length = min(length, size - offset)
    end = offset + length
    if (not isinstance(page, dict) or page.get("artifact_id") != artifact_id
            or type(page.get("offset")) is not int or page["offset"] != offset
            or type(page.get("next_offset")) is not int or page["next_offset"] != end
            or page.get("eof") is not (end == size)):
        raise HandoffError("Artifact range identity or boundary mismatch", code="HANDOFF_RANGE_UNVERIFIED")
    encoded = page.get("content_base64")
    if not isinstance(encoded, str) or len(encoded) != ((length + 2) // 3) * 4:
        raise HandoffError("Artifact range encoding length mismatch", code="HANDOFF_RANGE_UNVERIFIED")
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        raise HandoffError("invalid Artifact range encoding", code="HANDOFF_RANGE_UNVERIFIED") from exc
    if (len(data) != length or base64.b64encode(data).decode("ascii") != encoded
            or hashlib.sha256(data).hexdigest() != page.get("sha256")):
        raise HandoffError("Artifact range digest mismatch", code="HANDOFF_DIGEST_MISMATCH")
    return data


def handoff(client, *, project: str, artifact_id: str, size: int, digest: str,
            directory: Path) -> dict:
    if (not project or not re.fullmatch(r"[0-9a-f]{32}", artifact_id)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or type(size) is not int or not 0 <= size <= MAX_FILE):
        raise HandoffError("invalid reviewed Project, Artifact ID, size or SHA-256", code="HANDOFF_REVIEW_INVALID")
    check_project(client, project)
    page_limit = inspect_artifact(client, artifact_id, size, digest)
    if (size + page_limit - 1) // page_limit > MAX_PAGES:
        raise HandoffError("reviewed file exceeds bounded read-page budget", code="HANDOFF_READ_BUDGET_EXCEEDED")
    directory = Path(directory)
    fd = open_private_directory(directory)
    name = artifact_id + ".bin"
    stage = "." + artifact_id + "." + secrets.token_hex(16) + ".partial"
    created = False
    stage_identity = None
    published = False
    try:
        try:
            os.stat(name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise HandoffError("destination already exists; nothing overwritten", code="HANDOFF_DESTINATION_EXISTS")
        raw = os.open(stage, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                      0o600, dir_fd=fd)
        created = True
        with os.fdopen(raw, "w+b") as output:
            stage_identity = os.fstat(output.fileno())
            os.fchmod(output.fileno(), 0o600)
            offset = 0
            whole = hashlib.sha256()
            if size == 0:
                # Empty Artifacts must also pass the server's sealed inode read.
                read_page(client, artifact_id, 0, 1, 0)
            while offset < size:
                length = min(page_limit, size - offset)
                data = read_page(client, artifact_id, offset, length, size)
                output.write(data)
                whole.update(data)
                offset += len(data)
            if whole.hexdigest() != digest:
                raise HandoffError("whole Artifact digest mismatch", code="HANDOFF_DIGEST_MISMATCH")
            output.flush()
            os.fsync(output.fileno())
            output.seek(0)
            observed = hashlib.sha256()
            for block in iter(lambda: output.read(MAX_PAGE), b""):
                observed.update(block)
            info = os.fstat(output.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_size != size
                    or observed.hexdigest() != digest):
                raise HandoffError("local staged bytes failed readback", code="HANDOFF_LOCAL_READBACK_UNVERIFIED")
            # Recheck authorization, exact metadata and destination immediately
            # before exclusive publication. No cross-request server lock is assumed.
            check_project(client, project)
            inspect_artifact(client, artifact_id, size, digest)
            check_directory(directory, fd)
            if not os.path.samestat(info, os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                raise HandoffError("local stage identity changed", code="HANDOFF_STAGE_IDENTITY_UNVERIFIED")
            os.link(stage, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            published = True
            os.unlink(stage, dir_fd=fd)
            created = False
            os.fsync(fd)
            check_directory(directory, fd)
        return {"status": "VERIFIED_COPY", "project": project, "artifact_id": artifact_id,
                "size": size, "sha256": digest, "path": str(directory / name)}
    except BaseException as exc:
        if published:
            raise HandoffError("publication occurred but completion is unconfirmed; review the local file", code="HANDOFF_PUBLICATION_UNCONFIRMED") from exc
        raise
    finally:
        try:
            try:
                if created and stage_identity is not None:
                    try:
                        current = os.stat(stage, dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        if os.path.samestat(stage_identity, current):
                            os.unlink(stage, dir_fd=fd)
                        else:
                            raise HandoffError("local stage identity changed; replacement left untouched", code="HANDOFF_STAGE_IDENTITY_UNVERIFIED")
            finally:
                os.close(fd)
        except BaseException as exc:
            # Cleanup must not conceal the possible final publication or
            # authorize another delivery. Leave any replacement untouched.
            if published:
                raise HandoffError("publication occurred but completion is unconfirmed; review the local file", code="HANDOFF_PUBLICATION_UNCONFIRMED") from exc
            raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18650/mcp")
    parser.add_argument("--project", required=True)
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--size", required=True, type=int)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    # Missing local configuration is not an HTTP or server refusal. Never
    # include the credential or arbitrary endpoint in a diagnostic message.
    if not os.environ.get("BOXWEAVE_MCP_TOKEN"):
        print("HANDOFF_CLIENT_CREDENTIAL_MISSING: configure the independent local client",
              file=sys.stderr)
        return 1
    try:
        connection = LoopbackMCP(args.endpoint, timeout=35)
    except ValueError:
        print("HANDOFF_CLIENT_CONFIG_INVALID: review the local endpoint and credential configuration",
              file=sys.stderr)
        return 1
    try:
        with connection as client:
            result = handoff(client, project=args.project, artifact_id=args.artifact_id,
                             size=args.size, digest=args.sha256, directory=args.output_dir)
        print(json.dumps(result, sort_keys=True))
        return 0
    except KeyboardInterrupt:
        print("HANDOFF_INTERRUPTED: inspect local output before retrying", file=sys.stderr)
        return 130
    except HandoffError as exc:
        print(f"handoff refused: {exc.code}; {exc}", file=sys.stderr)
    except MCPHTTPError as exc:
        code = {401: "HANDOFF_HTTP_UNAUTHORIZED", 403: "HANDOFF_HTTP_FORBIDDEN"}.get(
            exc.status, "HANDOFF_HTTP_RESPONSE_REFUSED")
        print(f"{code}: review the authorized connection and endpoint", file=sys.stderr)
    except MCPTransportError:
        print("HANDOFF_TRANSPORT_UNVERIFIED: request outcome not established; inspect local output",
              file=sys.stderr)
    except MCPProtocolError:
        print("HANDOFF_PROTOCOL_UNVERIFIED: inspect the matching client and controller versions",
              file=sys.stderr)
    except MCPToolError as exc:
        code = ("HANDOFF_MCP_SCOPE_UNVERIFIED"
                if exc.diagnostic.get("code") in ("RESOURCE_NOT_FOUND_OR_NOT_OWNED",
                                                  "BOX_NOT_FOUND_OR_NOT_OWNED")
                else "HANDOFF_MCP_TOOL_REFUSED")
        print(f"{code}: inspect the reviewed Artifact and authorized scope", file=sys.stderr)
    except FileExistsError:
        print("HANDOFF_DESTINATION_EXISTS: inspect the existing local file", file=sys.stderr)
    except OSError:
        print("HANDOFF_LOCAL_IO_UNVERIFIED: inspect local output before retrying", file=sys.stderr)
    except (MCPError, ValueError):
        print("HANDOFF_INPUT_OR_CLIENT_UNVERIFIED: inspect local output before retrying",
              file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
