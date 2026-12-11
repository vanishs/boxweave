"""Build a private migration-demo from a clean exact source archive.

This is deliberately not a release build mode, build tag, or runtime switch.
No installation, host configuration, or release operation occurs here.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

from generate_install_wrapper import generate

LEGACY = "scoped-v2-schema8-forward-v2"
DEMO = "scoped-v2-forward-v3-demo"
VERSIONS = ("1.4.0-rc.91", "1.4.0-rc.92")
ROUTE = [{"from": 8, "to": 9, "id": "schema-8-to-9-box-labels-v1",
          "source_fingerprint": "733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e",
          "target_fingerprint": "bdac465dc92d453378ca590fcce1a7275f39d1b78dd4faa2cc7befcd910db735"}]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def replace(root, path, old, new):
    p = root / path
    data = p.read_text()
    require(data.count(old) == 1, "demo source anchor changed: " + path)
    p.write_text(data.replace(old, new))


def overlay(root):
    # Reuse the exact test-only definition and pair, not a second DDL or
    # handwritten migration implementation. The normal checkout is unchanged.
    for name in ("schema_v9", "migration_v8_v9"):
        p = root / ("internal/state/" + name + "_test.go")
        p.rename(p.with_name(name + "_demo.go"))
    replace(root, "internal/state/schema_migration_registry.go",
            'default:\n\t\treturn schemaDefinition{}, fmt.Errorf("unsupported schema version %d", version)',
            'case 9:\n\t\treturn exampleSchemaDefinitionFor(version)\n\tdefault:\n\t\treturn schemaDefinition{}, fmt.Errorf("unsupported schema version %d", version)')
    replace(root, "internal/state/schema_migration_pair.go",
            "func registeredSchemaPairs() []schemaMigrationPair { return nil }",
            "func registeredSchemaPairs() []schemaMigrationPair { return []schemaMigrationPair{exampleV8V9Pair()} }")
    replace(root, "internal/state/store.go", "const SchemaVersion = 8", "const SchemaVersion = 9")
    replace(root, "internal/state/store.go", "schemaDDL, schemaIndexes = schemaV8()", "schemaDDL, schemaIndexes = schemaV9()")
    p = "internal/install/forward_upgrade_plan.go"
    replace(root, p, "const ForwardBaseline = legacyForwardBaseline", 'const ForwardBaseline = "' + DEMO + '"')
    replace(root, p, "const ForwardStateSchema = 8", "const ForwardStateSchema = 9")
    replace(root, p, "if m.ForwardBaseline != legacyForwardBaseline ||",
            "if (m.ForwardBaseline != legacyForwardBaseline && m.ForwardBaseline != ForwardBaseline) ||")
    replace(root, "internal/install/forward_schema_protocol.go",
            "return b.StateSchema == 8 && b.ForwardBaseline == legacyForwardBaseline",
            "return (b.StateSchema == 8 && b.ForwardBaseline == legacyForwardBaseline) || (b.StateSchema == ForwardStateSchema && b.ForwardBaseline == ForwardBaseline)")
    p = "scripts/install_core.py"
    replace(root, p, "FORWARD_SCHEMA_PAIRS = {(FORWARD_BASELINE, 8)}",
            'DEMO_BASELINE = "' + DEMO + '"\nFORWARD_SCHEMA_PAIRS = {(FORWARD_BASELINE, 8), (DEMO_BASELINE, 9)}')
    replace(root, p, "FORWARD_SCHEMA_ROUTES = {}",
            'FORWARD_SCHEMA_ROUTES = {((FORWARD_BASELINE, 8), (DEMO_BASELINE, 9)): ' + repr(ROUTE) + '}')
    replace(root, p, 'report.get("schema_version") == 8', 'report.get("schema_version") in (8, 9)')
    generate(root, output=root / "demo-install.sh")
    fixtures = root / "tests/schema_evolution"
    for name in ("forward_schema_migration_test.go", "forward_schema_writer_test.go",
                 "published_schema_migration_test.go", "demo_roundtrip_test.go"):
        shutil.copyfile(fixtures / (name + ".demo"), root / "internal/state" / name)
    # Only these compile-time selections and fixture files differ. All review,
    # fence, worker, receipt, native verification and SQLite code is reused.


def run(*args, cwd=None, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True, timeout=300)


def build_info(binary):
    return json.loads(run(str(binary), "build-info"))


def snapshot_files(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.parent.glob(path.name + "*")}


def smoke(demo, production, head):
    require(build_info(production).get("state_schema") == 8
            and build_info(production).get("forward_baseline") == LEGACY
            and build_info(production).get("commit") == head, "normal build identity mismatch")
    with tempfile.TemporaryDirectory(prefix="bw-demo-sqlite-") as temp:
        parent = Path(temp)
        parent.chmod(0o700)
        db = parent / "ledger.sqlite"
        def status(binary):
            return [str(binary), "status", "-db", str(db), "-project", "no-project",
                    "-incus-socket", str(parent / "absent.sock")]
        result = json.loads(run(*status(demo)))
        require(result["schema_version"] == 9 and result["ready"] is False,
                "demo did not initialize exact private schema 9")
        # Fresh status has closed and checkpointed this private ledger. A
        # normal mode=ro SQLite inspection can itself create empty WAL/SHM
        # sidecars. Observe the verified cold file without creating those.
        before = snapshot_files(db)
        require(set(before) == {db.name}, "demo fixture is not cold")
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            require(conn.execute("SELECT version FROM schema_version").fetchall() == [(9,)],
                    "demo SQLite version mismatch")
            require(conn.execute("SELECT count(*) FROM box_labels").fetchone() == (0,),
                    "unexpected demo data")
        require(before == snapshot_files(db), "cold inspection modified demo database")
        refused = subprocess.run(status(production), capture_output=True, text=True, timeout=30)
        require(refused.returncode != 0 and "unsupported schema 9 (expected 8)" in refused.stdout + refused.stderr,
                "normal binary did not refuse demo database")
        require(before == snapshot_files(db), "normal refusal modified demo database")


def build(head, out, production):
    root = Path.cwd().resolve()
    require(re.fullmatch(r"[a-f0-9]{40}", head) is not None
            and run("git", "rev-parse", "HEAD").strip() == head,
            "demo source identity mismatch")
    require(not run("git", "status", "--porcelain").strip(), "demo needs a clean checkout")
    out, production = out.resolve(), production.resolve(strict=True)
    require(root not in out.parents and out != root and not out.exists(),
            "use a fresh output directory outside the checkout")
    require(run("go", "env", "GOARCH").strip() == "amd64"
            and run("go", "env", "CGO_ENABLED").strip() == "1", "demo requires Linux amd64 CGO")
    out.mkdir(mode=0o700)
    env = dict(os.environ, CGO_ENABLED="1", GOFLAGS="", GOWORK="off")
    with tempfile.TemporaryDirectory(prefix="bw-schema-demo-source-") as tmp:
        tree = Path(tmp) / "tree"
        tree.mkdir()
        archive = Path(tmp) / "source.tar"
        with archive.open("wb") as f:
            subprocess.run(["git", "archive", "--format=tar", head], cwd=root, stdout=f, check=True, timeout=60)
        with tarfile.open(archive) as tar:
            tar.extractall(tree, filter="data")
        overlay(tree)
        pattern = "^Test(ForwardSchemaMigration(ReadOnlyEndpoints|ExistingWriterPreservesInodeAndResumes)|DemoRegisteredWriterRoundTrip)$"
        subprocess.run(["go", "test", "./internal/state", "-count=1", "-v", "-run", pattern],
                       cwd=tree, env=env, check=True, timeout=180)
        if os.environ.get("BOXWEAVE_TEST_PUBLISHED_BINARIES"):
            subprocess.run(["go", "test", "./internal/state", "-count=1", "-v", "-run", "^TestPublishedSchema8Migration$"],
                           cwd=tree, env=env, check=True, timeout=180)
        for name, version in zip(("candidate-a", "candidate-b"), VERSIONS):
            binary = out / name
            subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
                            "-ldflags", f"-X main.version={version} -X main.commit={head} -buildid=",
                            "-o", str(binary), "./cmd/boxweave"], cwd=tree, env=env, check=True, timeout=300)
            info = build_info(binary)
            require(info["version"] == version and info["commit"] == head
                    and info["forward_baseline"] == DEMO and info["state_schema"] == 9,
                    "demo binary identity mismatch")
        shutil.copyfile(tree / "demo-install.sh", out / "demo-install.sh")
        smoke(out / "candidate-a", production, head)
    require(not run("git", "status", "--porcelain").strip(), "demo build changed checkout")
    print("P16_ISOLATED_SCHEMA_DEMO=PASS", head, flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: schema_evolution_demo.py EXACT_HEAD FRESH_OUTPUT_DIR NORMAL_BINARY")
    build(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
