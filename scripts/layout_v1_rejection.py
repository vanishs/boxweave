"""Exact installed legacy-layout refusal witness on disposable hosted CI.

Do not treat historical schema conversion as a supported filesystem route.
Preserve the installed source and check both entrypoints before any cutover.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from install_core import LAYOUT_V1_LEDGER, LAYOUT_V1_STATE_DIR, LAYOUT_V1_FORWARD_FENCE, LAYOUT_V1_FORWARD_CANDIDATE
from install_core import LAYOUT_V2_STATE_DIR, LAYOUT_V2_FORWARD_FENCE, LAYOUT_V2_FORWARD_CANDIDATE

INSTALLED = "/usr/local/bin/boxweave"


def verify_legacy_refusal(candidate, digest, project, wrapper="install.sh"):
    assert os.environ.get("GITHUB_ACTIONS") == "true"
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    prefix = [] if os.geteuid() == 0 else ["sudo"]

    def run(*args):
        return subprocess.check_output([*prefix, *map(str, args)], text=True, timeout=90).strip()

    def witness():
        # Read only stable ledger identities/terminal results; background
        # SQLite WAL checkpoints must not be mistaken for logical changes.
        ledger = run("python3", "-c", """
import sqlite3,sys,hashlib
with sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True) as db:
    assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    rows=[db.execute(q).fetchall() for q in (
        "SELECT version FROM schema_version",
        "SELECT * FROM owned_boxes ORDER BY rowid",
        "SELECT id,action,state FROM operations ORDER BY id")]
    print(hashlib.sha256(repr(rows).encode()).hexdigest())
""", LAYOUT_V1_LEDGER)
        assert run("systemctl", "is-active", "boxweave.service") == "active"
        for path in (LAYOUT_V1_FORWARD_FENCE, LAYOUT_V1_FORWARD_CANDIDATE,
                     LAYOUT_V2_STATE_DIR, LAYOUT_V2_FORWARD_FENCE, LAYOUT_V2_FORWARD_CANDIDATE):
            subprocess.run([*prefix, "test", "!", "-e", path], check=True, timeout=15)
            subprocess.run([*prefix, "test", "!", "-L", path], check=True, timeout=15)
        return (run("sha256sum", INSTALLED, LAYOUT_V1_STATE_DIR+"/install-manifest.json"),
                run("stat", "-c", "%d:%i:%u:%g:%a", LAYOUT_V1_STATE_DIR, LAYOUT_V1_LEDGER),
                run("systemctl", "show", "boxweave.service", "-p", "MainPID", "--value"),
                run("incus", "project", "show", project),
                run("incus", "profile", "show", "default", "--project", project),
                ledger)

    assert json.loads(run(candidate, "build-info"))["filesystem_layout"] == 2
    assert json.loads(run(INSTALLED, "build-info")).get("filesystem_layout", 1) == 1
    assert run("sha256sum", candidate).split()[0] == digest
    before = witness()
    host = hashlib.sha256(Path("/etc/machine-id").read_text().strip().encode("ascii")).hexdigest()
    common = ["sh", wrapper, "--upgrade", "--project", project,
              "--local-binary", str(candidate), "--sha256", digest]
    attempts = [
        [str(candidate), "upgrade-plan", "-project", project, "-source-binary", str(candidate), "-expect-sha256", digest],
        [*common, "--plan"],
        [*common, "--apply", "--confirm-host-sha256", host, "--upgrade-review-sha256", "0"*64],
    ]
    for args in attempts:
        p = subprocess.run([*prefix, *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=180, check=False)
        assert p.returncode != 0, "unsupported cross-layout operation accepted"
        assert any(reason in p.stdout+p.stderr for reason in (
            "LAYOUT_DIRECTORY_CONFLICT", "UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED",
            "LAYOUT_LEGACY_HOME_REQUIRES_MIGRATION")), (p.stdout+p.stderr)[-1000:]
        assert witness() == before, "legacy source changed on refused operation"
    print("LAYOUT_V1_UNSUPPORTED_TRANSITION_NO_EFFECT=PASS", flush=True)
