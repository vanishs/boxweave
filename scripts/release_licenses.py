"""Exact Linux distribution notices, reviewed in source and checked at build time.

Generate only for a deliberate dependency/license review. Verification never
rewrites source, downloads a substitute release, or changes a publication.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = "release-licenses"
ASSET = "LICENSES.txt"
INVENTORY = "inventory.json"
MAX_LICENSE = 2 * 1024 * 1024
ARCHES = ("amd64", "arm64")
MAIN = "github.com/vanishs/boxweave"
NOTICE = re.compile(r"^(?:licen[cs]e|copying|notice|copyright|unlicense|patents|attribution|authors)(?:[._-].*|$)", re.I)
TEXT_SUFFIXES = {"", ".txt", ".md", ".bsd", ".mpl-2.0", ".docs", ".rst", ".apache", ".mit"}
ROOTLESS = ("github.com/rootless-containers/proto/go-proto", "v0.0.0-20260207013450-f6ee952d53d9")
MPL = ("github.com/cyphar/filepath-securejoin", "v0.7.0")
SQLITE = ("github.com/mattn/go-sqlite3", "v1.14.53")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path, limit=MAX_LICENSE):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= limit,
            "invalid distribution license file: " + str(path))
    return path.read_bytes()


def normalized(data):
    # Preserve notice wording; normalize only whitespace/line endings.
    return ("\n".join(line.rstrip(" \t") for line in data.decode("utf-8").splitlines()).rstrip("\n") + "\n").encode()


def source_url(path, version):
    escaped = "".join("!" + c.lower() if c.isupper() else c for c in path)
    return "https://proxy.golang.org/" + escaped + "/@v/" + version + ".zip"


def run_go(root, *args, env=None):
    return subprocess.check_output(["go", *args], cwd=root, env=env, timeout=180)


def environment(arch):
    return dict(os.environ, GOOS="linux", GOARCH=arch, CGO_ENABLED="1",
                GOAMD64="v1", GOARM64="v8.0", GOFLAGS="", GOWORK="off")


def package_rows(root, arch):
    raw = run_go(root, "list", "-mod=readonly", "-deps", "-json", "./cmd/boxweave",
                 env=environment(arch)).decode()
    decoder = json.JSONDecoder()
    offset = 0
    while raw[offset:].strip():
        offset += len(raw[offset:]) - len(raw[offset:].lstrip())
        row, offset = decoder.raw_decode(raw, offset)
        yield row


def notices(directory, root):
    directory, root = Path(directory), Path(root)
    require(directory == root or root in directory.parents, "package outside dependency root")
    while True:
        for path in sorted(directory.iterdir()):
            if (path.is_file() and NOTICE.fullmatch(path.name)
                    and path.suffix.lower() in TEXT_SUFFIXES):
                yield path.relative_to(root).as_posix()
        if directory == root:
            break
        directory = directory.parent


def generate(root):
    toolchain, goroot = run_go(root, "env", "GOVERSION", "GOROOT",
                               env=environment("amd64")).decode().splitlines()
    goroot = Path(goroot)
    pinned = re.search(r"^go ([0-9]+\.[0-9]+\.[0-9]+)$", (root/"go.mod").read_text(), re.M)
    require(pinned is not None and toolchain == "go" + pinned.group(1), "Go license toolchain mismatch")
    modules = {}
    graph = {}
    stdfiles = {"LICENSE", "PATENTS"}
    for arch in ARCHES:
        graph[arch] = {}
        for row in package_rows(root, arch):
            module = row.get("Module")
            if row.get("Standard") and row.get("Dir"):
                stdfiles.update(notices(row["Dir"], goroot))
            elif module and module["Path"] != MAIN:
                name, version = module["Path"], module.get("Version")
                require(version and not module.get("Replace") and module.get("Dir"),
                        "unreviewed local/replaced dependency: " + name)
                key = (name, version)
                base = Path(module["Dir"])
                paths = set(notices(row["Dir"], base))
                entry = modules.setdefault(key, (base, set()))
                require(entry[0] == base, "inconsistent dependency source")
                entry[1].update(paths)
                require(graph[arch].get(name, version) == version, "ambiguous linked module")
                graph[arch][name] = version
    project = read_file(root/"LICENSE")
    parts = [b"BoxWeave distribution licenses and third-party notices\n",
             b"Linux amd64 and arm64; CGO enabled. Module identities are the union of the\n"
             b"actual command dependency graphs, not all go.mod requirements.\n"
             b"Upstream notice text is reproduced with line endings and trailing whitespace normalized.\n"
             b"Additional upstream notices are included for reference; this does not relicense BoxWeave.\n"]
    def section(title, data):
        parts.extend([b"\n" + b"=" * 72 + b"\n", title.encode() + b"\n\n", normalized(data)])
    section("BoxWeave / LICENSE", project)
    if (root/"NOTICE").exists():
        section("BoxWeave / NOTICE", read_file(root/"NOTICE"))
    for path in sorted(stdfiles):
        section(toolchain + " / " + path, read_file(goroot/path))
    for key, (base, paths) in sorted(modules.items()):
        name, version = key
        url = source_url(name, version)
        parts.append(("\nModule: " + name + " " + version + "\nExact source: " + url + "\n").encode())
        # The submodule archive has no root LICENSE; the pinned generated
        # source carries the copyright and Apache-2.0 declaration instead.
        if key == ROOTLESS:
            header = read_file(base/"rootlesscontainers.pb.go").split(b"// Code generated", 1)[0]
            require(b"Copyright (C) 2018 Rootless Containers Authors" in header
                    and b"Apache License, Version 2.0" in header, "rootless protocol license changed")
            section(name + " / rootlesscontainers.pb.go license header", header)
            require(b"Apache License" in project and b"Version 2.0, January 2004" in project,
                    "rootless Apache license reference changed")
            section(name + " / Apache-2.0 license text", project)
        else:
            require(any(re.match(r"^(licen[cs]e|copying|unlicense)", Path(p).name, re.I) for p in paths),
                    "missing reviewed upstream license: " + name)
        if name == MPL[0]:
            require(key == MPL, "MPL source-availability review required for new version")
            parts.append(("This module contains MPL-2.0 covered files. The unmodified source code\n"
                          "for this exact version can be obtained without charge from the module ZIP\n"
                          "above or https://github.com/cyphar/filepath-securejoin/tree/v0.7.0 .\n").encode())
        if name == SQLITE[0]:
            require(key == SQLITE, "SQLite amalgamation notice review required for new version")
            binding = read_file(base/"sqlite3-binding.c", 16*1024*1024)
            require(b"the public domain." in binding, "SQLite public-domain declaration changed")
            parts.append(b"The bundled SQLite amalgamation is dedicated to the public domain.\n"
                         b"Its exact source is included in the module ZIP above.\n")
        for path in sorted(paths):
            section(name + " " + version + " / " + path, read_file(base/path))
    bundle = b"".join(parts)
    require(0 < len(bundle) <= MAX_LICENSE, "distribution licenses outside bound")
    inventory = {"format": 1, "toolchain": toolchain, "modules": graph,
                 "project_license_sha256": sha(project), "bundle_sha256": sha(bundle)}
    return inventory, bundle


def load_source(root, *, required=False):
    directory = root/SOURCE_DIR
    if not directory.exists() and not directory.is_symlink():
        require(not required and not (root/"scripts/release_licenses.py").exists(),
                "missing required distribution license source")
        return None
    require(directory.is_dir() and not directory.is_symlink(), "invalid distribution license source directory")
    require({p.name for p in directory.iterdir()} == {ASSET, INVENTORY}, "unexpected distribution license source inventory")
    inventory = json.loads(read_file(directory/INVENTORY, 256*1024))
    bundle = read_file(directory/ASSET)
    require(set(inventory) == {"format", "toolchain", "modules", "project_license_sha256", "bundle_sha256"}
            and inventory["format"] == 1 and set(inventory["modules"]) == set(ARCHES)
            and inventory["bundle_sha256"] == sha(bundle)
            and inventory["project_license_sha256"] == sha(read_file(root/"LICENSE")),
            "distribution license source digest mismatch")
    return inventory, bundle


def check_source(root):
    stored = load_source(root, required=True)
    require(generate(root) == stored, "linked dependency/notice drift; regenerate and review distribution licenses")
    return stored[0]


def check_binary(root, binary, arch):
    inventory = check_source(root)
    raw = run_go(root, "version", "-m", str(binary.resolve())).decode().splitlines()
    require(raw and raw[0].endswith(": " + inventory["toolchain"]), "binary license toolchain mismatch")
    modules, settings = {}, {}
    for line in raw[1:]:
        fields = line.strip().split("\t")
        if fields[0] == "dep":
            require(len(fields) == 4 and fields[1] not in modules, "invalid binary dependency identity")
            modules[fields[1]] = fields[2]
        elif fields[0] == "=>":
            raise ValueError("binary contains unreviewed replacement")
        elif fields[0] == "build" and len(fields) == 2 and "=" in fields[1]:
            k, v = fields[1].split("=", 1)
            settings[k] = v
    require(settings.get("GOOS") == "linux" and settings.get("GOARCH") == arch
            and settings.get("CGO_ENABLED") == "1" and modules == inventory["modules"][arch],
            "binary linked dependency inventory mismatch")
    print("RELEASE_LICENSES=PASS", arch, "modules=" + str(len(modules)), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--regenerate", action="store_true", help="review the resulting source diff before commit")
    args = p.parse_args()
    if args.regenerate:
        inventory, bundle = generate(ROOT)
        directory = ROOT/SOURCE_DIR
        directory.mkdir(exist_ok=True)
        (directory/INVENTORY).write_text(json.dumps(inventory, sort_keys=True, indent=2) + "\n")
        (directory/ASSET).write_bytes(bundle)
    else:
        inventory = check_source(ROOT)
    print("RELEASE_LICENSE_SOURCE=PASS", {a: len(inventory["modules"][a]) for a in ARCHES})


if __name__ == "__main__":
    main()
