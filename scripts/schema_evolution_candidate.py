"""Build a private, exact-source Schema 11 candidate for installed rehearsal.

Only a detached disposable worktree receives the concrete test pair. The
ordinary checkout, release build, and production route catalog are unchanged.
No installed host actions or publication take place here.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from generate_install_wrapper import generate

VERSION = "1.6.1-rc.3"
FIXTURE = "internal/state/schema_evolution_baseline_test.go"
PAIR = "internal/state/schema_evolution_private_candidate.go"
REGISTRY = "internal/state/schema_migration_registry.go"
STORE = "internal/state/store.go"
WRAPPER_CORE = "scripts/install_core.py"
DELTA = {PAIR, REGISTRY, STORE, WRAPPER_CORE}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, cwd, env=None, timeout=120):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True, timeout=timeout).strip()


def replace(root, path, old, new):
    p = root / path
    text = p.read_text()
    require(text.count(old) == 1, "private candidate anchor changed: " + path)
    p.write_text(text.replace(old, new))


def overlay(root):
    """Reuse the P2 frozen pair without changing the ordinary registry."""
    fixture = (root / FIXTURE).read_text()
    begin = "const baselineProbeID = "
    end = "func TestEvolutionBaselineSyntheticAdjacentRoundTrip("
    require(fixture.count(begin) == fixture.count(end) == 1, "private pair fixture changed")
    body = fixture[fixture.index(begin):fixture.index(end)]
    body = body.replace("baselineProbe", "privateEvolutionProbe")
    out = root / PAIR
    require(not out.exists(), "private candidate pair already exists")
    out.write_text(
        "// Private candidate only: generated from the frozen P2 test pair.\n"
        "package state\n\nimport (\n\t\"context\"\n\t\"database/sql\"\n)\n\n"
        + body
        + "func privateEvolutionCurrentDDL() ([]string, []string) {\n"
          "\td, err := privateEvolutionProbeDefinition(11)\n"
          "\tif err != nil { panic(err) }\n"
          "\treturn d.ddl, d.indexes\n}\n"
    )
    replace(root, REGISTRY, "\tcase endpointSchemaVersion:",
            "\tcase 11:\n\t\treturn privateEvolutionProbeDefinition(version)\n\tcase endpointSchemaVersion:")
    replace(root, REGISTRY, "return schemaMigrationCatalog{definition: func(version int)",
            "return schemaMigrationCatalog{pairs: []schemaMigrationPair{privateEvolutionProbePair()}, definition: func(version int)")
    replace(root, STORE, "const SchemaVersion = endpointSchemaVersion", "const SchemaVersion = 11")
    replace(root, STORE, "var schemaDDL, schemaIndexes = schemaEndpointV10()",
            "var schemaDDL, schemaIndexes = privateEvolutionCurrentDDL()")
    replace(root, WRAPPER_CORE, "CURRENT_STATE_SCHEMA = 10", "CURRENT_STATE_SCHEMA = 11")


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def build(root, head, out):
    root, out = root.resolve(), out.resolve()
    require(re.fullmatch(r"[0-9a-f]{40}", head) and run("git", "rev-parse", "HEAD", cwd=root) == head,
            "private base identity mismatch")
    require(not run("git", "status", "--porcelain", cwd=root), "private base checkout must be clean")
    require(not out.exists() and out != root and root not in out.parents, "fresh external output directory required")
    require(run("go", "env", "GOARCH", cwd=root) == "amd64"
            and run("go", "env", "CGO_ENABLED", cwd=root) == "1", "private candidate requires amd64 CGO")
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="bw-evolution-source-") as temp:
        detached = Path(temp) / "tree"
        run("git", "worktree", "add", "--detach", str(detached), head, cwd=root)
        try:
            overlay(detached)
            run("gofmt", "-w", PAIR, REGISTRY, STORE, cwd=detached)
            run("git", "add", "--", *sorted(DELTA), cwd=detached)
            changed = set(run("git", "diff", "--cached", "--name-only", cwd=detached).splitlines())
            require(changed == DELTA, "unexpected private source delta")
            run("git", "diff", "--cached", "--check", cwd=detached)
            tree = run("git", "write-tree", cwd=detached)
            # Give the modified source its own actual Git commit identity,
            # never put the unmodified base SHA in the private binary.
            stamp = run("git", "show", "-s", "--format=%ct", head, cwd=root)
            identity = dict(os.environ, GIT_AUTHOR_NAME="BoxWeave private rehearsal",
                            GIT_AUTHOR_EMAIL="private-rehearsal@invalid.example",
                            GIT_COMMITTER_NAME="BoxWeave private rehearsal",
                            GIT_COMMITTER_EMAIL="private-rehearsal@invalid.example",
                            GIT_AUTHOR_DATE=stamp + " +0000", GIT_COMMITTER_DATE=stamp + " +0000")
            candidate = run("git", "commit-tree", tree, "-p", head, "-m",
                            "Private schema 10 to 11 rehearsal (not for publication)", cwd=detached, env=identity)
            run("git", "checkout", "--detach", candidate, cwd=detached)
            require(not run("git", "status", "--porcelain", cwd=detached), "private build source is dirty")
            binary = out / "candidate-schema11"
            env = dict(os.environ, RUNNER_TEMP=str(out), CGO_ENABLED="1", GOWORK="off", GOFLAGS="")
            subprocess.run([sys.executable, "scripts/ci_candidate_build.py", VERSION, candidate,
                            "amd64", str(binary)], cwd=detached, env=env, check=True, timeout=600)
            wrapper = out / "schema11-install.sh"
            generate(detached, output=wrapper)
            info = json.loads(run(str(binary), "build-info", cwd=detached))
            require(info["commit"] == candidate and info["state_schema"] == 11
                    and info["forward_baseline"] == "scoped-evolution-v1"
                    and info["filesystem_layout"] == 2 and info["version"] == VERSION,
                    "private candidate build identity mismatch")
            proof = {"base_commit": head, "candidate_commit": candidate, "tree": tree,
                     "version": VERSION, "schema": 11, "binary_sha256": sha(binary),
                     "wrapper_sha256": sha(wrapper),
                     "delta": {path: sha(detached / path) for path in sorted(DELTA)}}
            (out / "private-build.json").write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
            print("P7_PRIVATE_SCHEMA_CANDIDATE_BUILD=PASS", head, candidate, flush=True)
        finally:
            run("git", "worktree", "remove", "--force", str(detached), cwd=root)
    require(not run("git", "status", "--porcelain", cwd=root), "private build changed base checkout")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: schema_evolution_candidate.py EXACT_HEAD FRESH_OUTPUT_DIR")
    build(Path.cwd(), sys.argv[1], Path(sys.argv[2]))
