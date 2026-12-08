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

from mcp_testkit import LoopbackMCP, MCPError

MAX_FILE = 128 << 20
MAX_PAGE = 128 << 10
MAX_PAGES = 4096


class HandoffError(RuntimeError):
    """Local handoff failed; no remote mutation was requested."""


def open_private_directory(path: Path) -> int:
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise HandoffError("select an absolute private output directory")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    try:
        for component in path.parts[1:]:
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise HandoffError("output directory must be owned by the operator and private")
        return fd
    except BaseException:
        os.close(fd)
        raise


def check_directory(path: Path, fd: int) -> None:
    current = open_private_directory(path)
    try:
        if not os.path.samestat(os.fstat(current), os.fstat(fd)):
            raise HandoffError("output directory identity changed")
    finally:
        os.close(current)


def inspect_artifact(client, artifact_id: str, size: int, digest: str) -> int:
    response = client.call("artifact_read", {"mode": "detail", "artifact_id": artifact_id}).structured
    rows = response.get("artifacts")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise HandoffError("exact Artifact detail unavailable")
    item = rows[0]
    if (item.get("artifact_id") != artifact_id or item.get("kind") != "file"
            or item.get("state") != "SEALED" or type(item.get("size")) is not int
            or item["size"] != size or item.get("sha256") != digest
            or type(item.get("verified_bytes")) is not int or item["verified_bytes"] != size):
        raise HandoffError("Artifact is not the reviewed sealed file")
    limit = response.get("max_read_chunk_bytes")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise HandoffError("unsupported Artifact read limit")
    return limit


def check_project(client, project: str) -> None:
    native = client.host_status().get("native")
    if not isinstance(native, dict) or native.get("project") != project:
        raise HandoffError("authenticated controller Project does not match review")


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
        raise HandoffError("Artifact range identity or boundary mismatch")
    encoded = page.get("content_base64")
    if not isinstance(encoded, str) or len(encoded) != ((length + 2) // 3) * 4:
        raise HandoffError("Artifact range encoding length mismatch")
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        raise HandoffError("invalid Artifact range encoding") from exc
    if (len(data) != length or base64.b64encode(data).decode("ascii") != encoded
            or hashlib.sha256(data).hexdigest() != page.get("sha256")):
        raise HandoffError("Artifact range digest mismatch")
    return data


def handoff(client, *, project: str, artifact_id: str, size: int, digest: str,
            directory: Path) -> dict:
    if (not project or not re.fullmatch(r"[0-9a-f]{32}", artifact_id)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or type(size) is not int or not 0 <= size <= MAX_FILE):
        raise HandoffError("invalid reviewed Project, Artifact ID, size or SHA-256")
    check_project(client, project)
    page_limit = inspect_artifact(client, artifact_id, size, digest)
    if (size + page_limit - 1) // page_limit > MAX_PAGES:
        raise HandoffError("reviewed file exceeds bounded read-page budget")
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
            raise HandoffError("destination already exists; nothing overwritten")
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
                raise HandoffError("whole Artifact digest mismatch")
            output.flush()
            os.fsync(output.fileno())
            output.seek(0)
            observed = hashlib.sha256()
            for block in iter(lambda: output.read(MAX_PAGE), b""):
                observed.update(block)
            info = os.fstat(output.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_size != size
                    or observed.hexdigest() != digest):
                raise HandoffError("local staged bytes failed readback")
            # Recheck authorization, exact metadata and destination immediately
            # before exclusive publication. No cross-request server lock is assumed.
            check_project(client, project)
            inspect_artifact(client, artifact_id, size, digest)
            check_directory(directory, fd)
            if not os.path.samestat(info, os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                raise HandoffError("local stage identity changed")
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
            raise HandoffError("publication occurred but completion is unconfirmed; review the local file") from exc
        raise
    finally:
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
                        raise HandoffError("local stage identity changed; replacement left untouched")
        finally:
            os.close(fd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18650/mcp")
    parser.add_argument("--project", required=True)
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--size", required=True, type=int)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        with LoopbackMCP(args.endpoint, timeout=35) as client:
            result = handoff(client, project=args.project, artifact_id=args.artifact_id,
                             size=args.size, digest=args.sha256, directory=args.output_dir)
        print(json.dumps(result, sort_keys=True))
        return 0
    except KeyboardInterrupt:
        print("handoff interrupted; inspect local output before retrying", file=sys.stderr)
        return 130
    except HandoffError as exc:
        print(f"handoff refused: {exc}", file=sys.stderr)
    except (MCPError, OSError, ValueError):
        print("handoff failed (transport, filesystem or input); inspect local output before retrying",
              file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
