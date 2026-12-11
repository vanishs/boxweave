#!/usr/bin/env python3
"""Verify stable release asset identity, inventory and checksums."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat

from v1_release_manifest import MACHINES, MAX_SCRIPT_ASSET_BYTES, validate_elf
from generate_install_wrapper import package_source
from release_licenses import ASSET as LICENSE_ASSET, MAX_LICENSE, load_source

REPO = "vanishs/boxweave"
TAG = re.compile(r"v1\.[0-9]+\.[0-9]+")
SHA = re.compile(r"[0-9a-f]{40}")
MAX_JSON = 256 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def strict_object(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate JSON key")
        out[k] = v
    return out


def obj(raw):
    require(len(raw) <= MAX_JSON, "oversized JSON")
    v = json.loads(raw, object_pairs_hook=strict_object,
                   parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON constant")))
    require(type(v) is dict, "object required")
    return v


def read_regular(path, limit):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "non-regular asset")
    require(0 < info.st_size <= limit, "asset size outside bound")
    return path.read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exact_fields(value, fields, name):
    require(type(value) is dict and set(value) == set(fields), "invalid " + name + " fields")


def verify_assets(directory, tag, source, root):
    require(TAG.fullmatch(tag) is not None, "not a stable v1 identity")
    return verify_candidate_assets(directory, tag, source, root)


def verify_candidate_assets(directory, tag, source, root, *, source_version=None):
    identity = verified_candidate_identity(directory, tag, source, root,
                                           source_version=source_version)
    return identity["manifest_sha256"], identity["checksums_sha256"]


def verified_candidate_identity(directory, tag, source, root, *, source_version=None):
    """Return only the exact bytes already verified in this invocation.

    Later gates still re-observe their own files. Do not hash a second,
    unverified read to construct the identity of this verified snapshot.
    """
    # Shared exact asset verification. Keep the public stable publisher's
    # stable-only entrypoint above; accepting RC bytes here is not authority.
    from release_version_plan import parse_tag, core_tag
    core, rc = parse_tag(tag)
    require(SHA.fullmatch(source) is not None, "invalid candidate source")
    if source_version is not None:
        tracked, suffix=parse_tag("v"+source_version)
        require(rc>0 and suffix==0 and tracked<=core,"invalid tag-only RC VERSION")
    expected_version=source_version if source_version is not None else core_tag(core)[1:]
    require(read_regular(root/"VERSION",128)==(expected_version+"\n").encode(),"VERSION mismatch")
    names = {"boxweave-" + tag + "-linux-" + arch: arch for arch in MACHINES}
    expected = set(names) | {"release.json", "SHA256SUMS", "install.sh", "uninstall.sh"}
    license_source = load_source(root)
    if license_source is not None:
        expected.add(LICENSE_ASSET)
    require(directory.is_dir() and not directory.is_symlink() and
            {p.name for p in directory.iterdir()} == expected, "unexpected or missing release asset")
    bounds = {n: 100 * 1024 * 1024 for n in names}
    bounds.update({n: MAX_SCRIPT_ASSET_BYTES for n in ("install.sh", "uninstall.sh")})
    bounds.update({n: MAX_JSON for n in ("release.json", "SHA256SUMS")})
    if license_source is not None:
        bounds[LICENSE_ASSET] = MAX_LICENSE
    data = {n: read_regular(directory / n, bounds[n]) for n in sorted(expected)}
    files = {n: {"sha256": sha(payload), "size": len(payload)}
             for n, payload in data.items()}
    m = obj(data["release.json"])
    fields = {"format", "product", "version", "tag", "source", "platform", "cgo_enabled",
              "dependencies", "native_incus_runtime", "assets"}
    if license_source is not None:
        fields.add("license_bundle")
    exact_fields(m, fields, "manifest")
    if license_source is not None:
        bundle = license_source[1]
        require(data[LICENSE_ASSET] == bundle and m["license_bundle"] == {
            "name": LICENSE_ASSET, **files[LICENSE_ASSET]},
            "license bundle source or manifest mismatch")
    require(type(m["format"]) is int and m["format"] == 1 and m["product"] == "boxweave-v1"
            and m["version"] == tag[1:] and m["tag"] == tag and m["source"] == source
            and m["platform"] == "linux" and m["cgo_enabled"] is True, "manifest identity mismatch")
    require(type(m["assets"]) is dict and set(m["assets"]) == set(names), "binary inventory mismatch")
    for name, arch in names.items():
        payload = data[name]
        validate_elf(payload, arch)
        require(m["assets"][name] == {**files[name], "goarch": arch},
                "manifest binary digest mismatch")
    expected_installer = package_source(
        read_regular(root / "install.sh", MAX_SCRIPT_ASSET_BYTES),
        lambda: read_regular(root / "scripts/install_core.py", MAX_SCRIPT_ASSET_BYTES))
    require(data["install.sh"] == expected_installer, "installer source mismatch")
    core = read_regular(root / "scripts/uninstall_core.py", MAX_SCRIPT_ASSET_BYTES)
    expected_uninstaller = (
        b'#!/bin/sh\n'
        b'set -eu\n'
        b"exec python3 -c 'import hashlib, sys\n"
        b'source = sys.stdin.buffer.read()\n'
        b'if not source.endswith(b"\\n"):\n'
        b'    raise SystemExit("BoxWeave uninstaller: incomplete embedded core")\n'
        b'source = source[:-1]\n'
        b'__file__ = "<boxweave-uninstall>"\n'
        b'_BOXWEAVE_EMBEDDED_CORE_SHA256 = hashlib.sha256(source).hexdigest()\n'
        b'sys.argv[0] = "-"\n'
        b'exec(compile(source, __file__, "exec"))\' "$@" <<\'PY_BOXWEAVE_UNINSTALL\'\n'
        + core + b'\nPY_BOXWEAVE_UNINSTALL\n'
    )
    require(data["uninstall.sh"] == expected_uninstaller, "uninstaller source mismatch")
    go_mod = (root / "go.mod").read_text(encoding="utf-8")
    dep_patterns = {"go_toolchain": r"^go ([0-9]+\.[0-9]+\.[0-9]+)$",
                    "mcp_go_sdk": r"^[ \t]*github\.com/modelcontextprotocol/go-sdk (v[0-9.]+)$",
                    "incus_go_sdk": r"^[ \t]*github\.com/lxc/incus/v7 (v[0-9.]+)$",
                    "sqlite_cgo": r"^[ \t]*github\.com/mattn/go-sqlite3 (v[0-9.]+)$"}
    deps = {}
    for name, pattern in dep_patterns.items():
        match = re.search(pattern, go_mod, re.MULTILINE)
        require(match is not None, "missing pinned source dependency")
        deps[name] = match.group(1)
    require(m["dependencies"] == deps, "dependency provenance mismatch")
    sums = "".join(files[n]["sha256"] + "  " + n + "\n"
                   for n in sorted(expected - {"SHA256SUMS"})).encode()
    require(data["SHA256SUMS"] == sums, "checksum inventory/content mismatch")
    return {"tag": tag, "source": source,
            "manifest_sha256": files["release.json"]["sha256"],
            "checksums_sha256": files["SHA256SUMS"]["sha256"], "files": files}
