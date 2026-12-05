"""Exact-source disposable native development candidates, never release assets."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

import ci_candidate_build as common
import ci_source_evidence as inputs
import pr191_s2_ci_gate as dag
import release_artifact_fetch as fetch
import release_candidate as candidate
import release_version_plan as policy
from release_plan import load_json

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {"n2-a": "1.0.0-dev.n2-a", "n2-b": "1.0.0-dev.n2-b", "s25": "1.0.25-s25lab"}
FILES = {"candidate-a": "n2-a", "candidate-b": "n2-b", "install-tests": "install-tests"}
BUILD_PROFILES = tuple(PROFILES) + ("install-tests",)
MANIFEST = "native-build.json"
ACQUISITION = "verified-acquisition.json"
BUILD_JOB = "native-build"
BUILD_STEP = "Build exact PR development candidates"
UPLOAD_STEP = "Retain exact PR development candidates"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return inputs.git(ROOT, *args).decode().strip()


def validate(binary, profile, source, temp_root):
    require(candidate.file_hash(binary, candidate.MAX_BINARY), "invalid native binary")
    with binary.open("rb") as f:
        header = f.read(20)
    require(len(header) == 20 and header[:6] == b"\x7fELF\x02\x01"
            and struct.unpack_from("<H", header, 18)[0] == 62, "not Linux amd64 ELF")
    if profile == "install-tests":
        # Test binary metadata is not equivalent to an application build-info.
        # Check actual toolchain and exact test availability without running a
        # native test here. Original isolated network tests still run on VM.
        go = subprocess.check_output(["go", "env", "GOVERSION"], text=True).strip()
        info = subprocess.check_output(["go", "version", str(binary)], text=True, timeout=30)
        require(info.strip().endswith(": " + go), "install test toolchain mismatch")
        listing = subprocess.check_output([str(binary.resolve()), "-test.list", "^TestPR178N3NativeDirectionGuard$"],
                                          cwd=ROOT, text=True, timeout=30)
        require("TestPR178N3NativeDirectionGuard" in listing.splitlines(), "install guard test missing")
        return
    version = PROFILES[profile]
    info = subprocess.check_output(["go", "version", "-m", str(binary)], text=True, timeout=30)
    settings = dict(line.strip().removeprefix("build\t").split("=", 1)
                    for line in info.splitlines() if line.strip().startswith("build\t") and "=" in line)
    require(settings.get("GOOS") == "linux" and settings.get("GOARCH") == "amd64"
            and settings.get("CGO_ENABLED") == "1" and settings.get("-trimpath") == "true"
            and settings.get("-buildmode") == "exe" and settings.get("-compiler") == "gc"
            and settings.get("GOAMD64") == "v1", "candidate build settings mismatch")
    if profile != "s25":
        require(not any(k.startswith("vcs") for k in settings), "unexpected VCS build settings")
    # Verify actual Go version as well as real runtime and SQLite schema.
    go = subprocess.check_output(["go", "env", "GOVERSION"], text=True).strip()
    require(info.splitlines()[0].endswith(": " + go), "candidate Go version mismatch")
    common.smoke(binary.resolve(strict=True), version, source, temp_root)


def build(profile, source, binary, temp_root):
    require(profile in BUILD_PROFILES and inputs.clean(ROOT, source) and git("rev-parse", "HEAD") == source
            and policy.SHA.fullmatch(source), "invalid native profile/source")
    require(not binary.exists() and not binary.is_symlink(), "candidate already exists")
    require(subprocess.check_output(["go", "env", "GOOS", "GOARCH", "CGO_ENABLED"], text=True).splitlines()
            == ["linux", "amd64", "1"], "native build requires Linux amd64 CGO")
    started = time.monotonic()
    if profile == "install-tests":
        # This is the exact original N3 compilation recipe; no overlay,
        # special flags or mock native state. Run it in an isolated build job.
        argv = ["go", "test", "-c", "-o", str(binary), "./internal/install"]
    else:
        flags = ["-trimpath"]
        if profile != "s25":
            flags += ["-buildvcs=false"]
        ldflags = f"-X main.version={PROFILES[profile]} -X main.commit={source}"
        if profile != "s25":
            ldflags += " -buildid="
        argv = ["go", "build", *flags, "-ldflags", ldflags, "-o", str(binary), "./cmd/boxweave"]
    subprocess.run(argv, cwd=ROOT, check=True, env=dict(os.environ, CGO_ENABLED="1"))
    validate(binary, profile, source, temp_root)
    print("NATIVE_BUILD", profile, "elapsed_s=%.3f" % (time.monotonic()-started),
          "bytes="+str(binary.stat().st_size), flush=True)


def context(env, source, producer=False):
    require(env.get("GITHUB_ACTIONS") == "true" and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("GITHUB_REPOSITORY") == dag.REPO
            and env.get("GITHUB_REPOSITORY_ID") == str(candidate.REPO_ID)
            and env.get("GITHUB_EVENT_NAME") == "pull_request"
            and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and not env.get("BW_BUILD_CLAIM") and not env.get("BW_CANDIDATE_SEAL_SHA256"),
            "not first-attempt PR development context")
    event = load_json(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    pr = event["pull_request"]
    number = pr["number"]
    ref = "refs/pull/" + str(number) + "/merge"
    require(candidate.positive(number) and pr["head"]["sha"] == source
            and pr["head"]["repo"]["id"] == candidate.REPO_ID
            and pr["base"]["repo"]["id"] == candidate.REPO_ID and pr["base"]["ref"] == "v1"
            and env["GITHUB_REF"] == ref
            and env["GITHUB_WORKFLOW_REF"] == dag.REPO + "/.github/workflows/" + dag.DAG + "@" + ref
            and env["GITHUB_JOB"] == (BUILD_JOB if producer else "installed-lifecycle"),
            "wrong development workflow/job/PR identity")
    return int(env["GITHUB_RUN_ID"]), number


def fingerprint(source, env):
    require(inputs.clean(ROOT, source), "shared build requires clean exact checkout")
    tree, _ = inputs.tree_inputs(ROOT, source)
    return {"source": source, "tree": tree, "toolchain": inputs.environment(ROOT, env)}


def file_record(binary):
    return {"sha256": candidate.file_hash(binary, candidate.MAX_BINARY), "size": binary.stat().st_size}


def bundle(source, directory, env):
    run_id, pr = context(env, source, producer=True)
    expected = fingerprint(source, env)
    directory.mkdir(mode=0o700)
    for name, profile in FILES.items():
        build(profile, source, directory/name, directory.parent)
    require(fingerprint(source, env) == expected, "shared build inputs changed")
    records = {name: file_record(directory/name) for name in FILES}
    require(records["candidate-a"]["sha256"] != records["candidate-b"]["sha256"], "candidate variants identical")
    (directory/MANIFEST).write_text(json.dumps({"format": 1, **expected, "run_id": run_id, "pr": pr,
                                               "attempt": 1, "files": records}, sort_keys=True))


def verify_bundle(directory, expected, run_id, pr, temp_root):
    record = load_json((directory/MANIFEST).read_bytes())
    actual = {name: file_record(directory/name) for name in FILES}
    require(record == {"format": 1, **expected, "run_id": run_id, "pr": pr, "attempt": 1, "files": actual},
            "shared build manifest mismatch")
    require(actual["candidate-a"]["sha256"] != actual["candidate-b"]["sha256"], "candidate variants identical")
    for name, profile in FILES.items():
        (directory/name).chmod(0o700)
        validate(directory/name, profile, expected["source"], temp_root)


def acquire(api, source, directory, env):
    started = time.monotonic()
    run_id, pr = context(env, source)
    expected = fingerprint(source, env)
    prefix = "actions/runs/" + fetch.positive_id(run_id)
    run = dag.dag_run(api.get(prefix), source, pr, run_id, 1)
    jobs = fetch.inventory(api, prefix+"/attempts/1/jobs?per_page=100", "jobs")
    matches = [j for j in jobs if j.get("name") == BUILD_JOB]
    require(len(matches) == 1, "missing unique native build job")
    job = matches[0]
    for step in (BUILD_STEP, UPLOAD_STEP):
        require(sum(s.get("name") == step and s.get("status") == "completed" and s.get("conclusion") == "success"
                    for s in job.get("steps", [])) == 1, "missing native build step")
    artifacts = fetch.inventory(api, prefix+"/artifacts?per_page=100", "artifacts")
    matches = [a for a in artifacts if a.get("name") == "pr-native-build-attempt-1"]
    require(len(matches) == 1, "missing unique native build archive")
    meta = api.get("actions/artifacts/"+fetch.positive_id(matches[0]["id"]))
    require(all(meta.get(k) == matches[0].get(k) for k in
                ("id","name","digest","size_in_bytes","created_at","expires_at","expired","workflow_run")),
            "native build artifact metadata drift")
    identity = candidate.archive_identity(meta, run, 1, job, source, datetime.now(timezone.utc))
    with tempfile.TemporaryDirectory(prefix="native-build-read-", dir=directory.parent) as tmp:
        tmp = Path(tmp)
        archive = tmp/"original.zip"
        api.archive(identity["artifact_id"], archive)
        fetch.extract_verified(archive, identity, tmp/"verified", "unused",
                               names={**{name: candidate.MAX_BINARY for name in FILES}, MANIFEST: 65536})
        verify_bundle(tmp/"verified", expected, run_id, pr, tmp)
        dag.dag_run(api.get(prefix), source, pr, run_id, 1)
        require(fingerprint(source, env) == expected, "consumer inputs changed")
        require(not directory.exists(), "native build destination already exists")
        (tmp/"verified"/ACQUISITION).write_text(json.dumps(identity, sort_keys=True))
        # Same filesystem atomic directory rename: no partially verified input.
        (tmp/"verified").rename(directory)
    print("NATIVE_BUILD_SHARED=VERIFIED", "artifact_id="+str(identity["artifact_id"]),
          "bytes="+str(identity["archive_size"]), "elapsed_s=%.3f" % (time.monotonic()-started), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("build", "bundle", "acquire", "verify"))
    p.add_argument("--source", required=True)
    p.add_argument("--profile", choices=BUILD_PROFILES)
    p.add_argument("--path", type=Path, required=True)
    p.add_argument("--temp-root", type=Path, required=True)
    a = p.parse_args()
    token = os.environ.pop("GH_TOKEN", None)
    os.environ.pop("GITHUB_TOKEN", None)
    try:
        if a.command == "build":
            build(a.profile, a.source, a.path, a.temp_root)
        elif a.command == "bundle":
            bundle(a.source, a.path, os.environ)
        elif a.command == "acquire":
            acquire(fetch.Actions(token), a.source, a.path, os.environ)
        else:
            run_id, pr = context(os.environ, a.source)
            identity = load_json((a.path/ACQUISITION).read_bytes())
            require(identity.get("run_id") == run_id and identity.get("attempt") == 1
                    and identity.get("source") == a.source and identity.get("name") == "pr-native-build-attempt-1"
                    and candidate.positive(identity.get("job_id")) and candidate.positive(identity.get("artifact_id"))
                    and policy.DIGEST.fullmatch(identity.get("archive_sha256", "")),
                    "missing exact runner-local verified acquisition")
            verify_bundle(a.path, fingerprint(a.source, os.environ), run_id, pr, a.temp_root)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    main()
