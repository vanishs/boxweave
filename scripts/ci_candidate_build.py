"""Shared exact-source candidate build and real SQLite smoke for CI."""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from tempfile import TemporaryDirectory

import release_licenses
import release_version_plan as policy

REQUIRED = {"owned_boxes", "operations", "operation_resource_claims",
            "network_bindings", "network_address_fences", "file_transfers", "file_transfer_ranges",
            "unknown_incidents", "unknown_closures"}
RETIRED = ("network_ipv4_retirement", "network_ipv4_compaction")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_contract(root, source):
    """Read the candidate's exact Go declarations as Git data, not code.

    The protected release controller owns this parser and the smoke oracle.
    Changing a product version or a simple constant never requires changing
    the controller. An unfamiliar declaration fails before reservation.
    """
    require(isinstance(source, str) and policy.SHA.fullmatch(source),
            "invalid candidate source")
    def read(path):
        return policy.git(root, "show", source + ":" + path).decode("utf-8")

    def one(pattern, text):
        values = re.findall(pattern, text, re.MULTILINE)
        require(len(values) == 1, "unsupported candidate build contract")
        return values[0]

    try:
        main = read("cmd/boxweave/main.go")
        layout_name = one(r"\bFilesystemLayout:\s*hostlayout\.(LayoutV[1-9][0-9]*),", main)
        layout = one(r"^\s*(?:const\s+)?" + layout_name + r"\s*=\s*([1-9][0-9]*)\s*$",
                     read("internal/hostlayout/root.go"))
        baseline = one(r'^const ForwardBaseline\s*=\s*"([A-Za-z0-9][A-Za-z0-9._-]{0,127})"\s*$',
                       read("internal/install/forward_upgrade_plan.go"))
        schema = one(r"^const SchemaVersion\s*=\s*([A-Za-z][A-Za-z0-9_]*|[1-9][0-9]*)\s*$",
                     read("internal/state/store.go"))
        if not schema.isdecimal():
            # One package-local numeric alias; never evaluate a Go expression.
            decl = policy.git(root, "grep", "-h", "-E", "-e",
                              "^const " + schema + r"\s*=\s*[1-9][0-9]*\s*$",
                              source, "--", "internal/state/*.go").decode("utf-8")
            schema = one(r"^const " + schema + r"\s*=\s*([1-9][0-9]*)\s*$", decl)
        contract = {"filesystem_layout": int(layout), "forward_baseline": baseline,
                    "state_schema": int(schema)}
        if "LANProtocol" in main:
            one(r"\bLANProtocol:\s*install\.LANProtocol,", main)
            contract["lan_protocol"] = one(
                r'^const LANProtocol\s*=\s*"([A-Za-z0-9][A-Za-z0-9._-]{0,127})"\s*$',
                read("internal/install/build.go"))
        return contract
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        raise ValueError("unsupported candidate build contract") from exc


def smoke(binary, version, source, temp_root):
    expected = source_contract(Path.cwd(), source)
    actual = json.loads(subprocess.check_output([str(binary), "build-info"]))
    require(isinstance(actual, dict) and actual.get("artifact_host_delivery") is True
            and type(actual.get("filesystem_layout")) is int
            and type(actual.get("state_schema")) is int
            and actual == {**expected, "version": version, "commit": source,
                           "artifact_host_delivery": True},
            "candidate build-info mismatch")
    # The runner's temp root need not satisfy SQLite's private-parent policy.
    with TemporaryDirectory(prefix="v1-cgo-sqlite.", dir=temp_root) as directory:
        parent = Path(directory)
        parent.chmod(0o700)
        db_path = parent / "ledger.sqlite"
        status = json.loads(subprocess.check_output([
            str(binary), "status", "-db", str(db_path), "-project", "no-project",
            "-incus-socket", "/unavailable-incus"]))
        require(status["ready"] is False, "unexpected native host readiness in isolated CI")
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
            require(db.execute("SELECT version FROM schema_version").fetchall() == [(expected["state_schema"],)],
                    "candidate schema mismatch")
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            require(REQUIRED.issubset(tables), "candidate tables missing")
            require("box_labels" not in tables, "unpublished demo schema present")
            require(not any(t.startswith(RETIRED) for t in tables), "retired table present")
            require(db.execute("SELECT count(*) FROM operations").fetchone() == (0,),
                    "candidate operations not empty")


def build(version, source, arch, binary, temp_root):
    require(re.fullmatch(r"1\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?", version), "invalid candidate version")
    require(re.fullmatch(r"[a-f0-9]{40}", source), "invalid candidate source")
    require(arch in ("amd64", "arm64"), "invalid candidate architecture")
    require(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == source,
            "candidate source mismatch")
    require(subprocess.check_output(["go", "env", "GOARCH"], text=True).strip() == arch,
            "candidate architecture mismatch")
    require(subprocess.check_output(["go", "env", "CGO_ENABLED"], text=True).strip() == "1",
            "candidate requires CGO")
    source_contract(Path.cwd(), source)
    started = time.monotonic()
    subprocess.run(["go", "build", "-trimpath", "-buildvcs=false", "-ldflags",
                    f"-X main.version={version} -X main.commit={source} -buildid=",
                    "-o", str(binary), "./cmd/boxweave"],
                   check=True, env=dict(os.environ, CGO_ENABLED="1"))
    print(f"CI_CANDIDATE_COMPILE_SECONDS={time.monotonic()-started:.3f}", flush=True)
    started = time.monotonic()
    release_licenses.check_binary(Path.cwd(), binary, arch)
    smoke(binary.resolve(strict=True), version, source, temp_root)
    print(f"CI_CANDIDATE_LICENSE_SMOKE_SECONDS={time.monotonic()-started:.3f}", flush=True)


def main():
    if len(sys.argv) != 5:
        raise SystemExit("usage: ci_candidate_build.py VERSION SOURCE ARCH BINARY")
    version, source, arch, binary = sys.argv[1:]
    build(version, source, arch, Path(binary), Path(os.environ["RUNNER_TEMP"]).resolve())
    print("CI_CANDIDATE_BUILD_AND_SQLITE=PASS", arch, version, source, flush=True)


if __name__ == "__main__":
    main()
