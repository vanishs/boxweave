"""Optional original architecture regression proof, never candidate bytes.

The actual architecture test is independent of the exact commit-stamped
candidate compile/smoke. Only a verified first-attempt PR of the identical
integrated tree can supply it; missing proof executes the original test.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import tempfile
import time

import ci_source_evidence as source
import release_artifact_fetch as fetch
import release_candidate as candidate
import release_version_plan as policy
from release_plan import load_json

ROOT = Path(__file__).resolve().parents[1]
DISTRIBUTION = ".github/workflows/v1-release.yml"
REVIEWED_DISTRIBUTION = "0db47d95a81983579a3d07c2a89857bbfa41c374ebc96e02bd6319e253f89b88"
ARCHES = {"amd64": ("X64", "x86_64", "ubuntu24"),
          "arm64": ("ARM64", "aarch64", "ubuntu24-arm64")}
TEST = "Full architecture Go regression"
RECORD = "Record original architecture regression"
RETAIN = "Retain original architecture regression"
MAX_RECORD = 4096
MAX_ARCHIVE = 16384


def inputs(root, head, arch, env):
    runner, machine, image = ARCHES[arch]
    phase = "CHECKOUT_RECIPE"
    try:
        policy.require(source.clean(root, head)
                       and source.reviewed_regression(root, head)
                       and hashlib.sha256(source.git(root, "show", head + ":" + DISTRIBUTION)).hexdigest()
                       == REVIEWED_DISTRIBUTION,
                       "unreviewed architecture checkout or recipe")
        phase = "RUNNER_ENVIRONMENT"
        policy.require(env.get("RUNNER_ENVIRONMENT") == "github-hosted"
                       and env.get("RUNNER_OS") == "Linux"
                       and env.get("RUNNER_ARCH") == runner and platform.machine() == machine
                       and env.get("ImageOS") == image
                       and bool(re.fullmatch(r"[0-9A-Za-z._-]{1,80}", env.get("ImageVersion", "")))
                       and not any(env.get(k) for k in ("GOAMD64", "GOARM64", "GOFIPS140",
                           "GODEBUG", "GOMAXPROCS", "GOMEMLIMIT", "GOGC", "GOTRACEBACK", "GOCOVERDIR")),
                       "unreviewed architecture execution environment")
        phase = "TOOL_ENVIRONMENT"
        tools = source.tool_environment_details(root, env, arch=arch)
        phase = "TARGET_ENVIRONMENT"
        target = load_json(source.command(root, "go", "env", "-json", "GOAMD64", "GOARM64", "GOFIPS140"))
        return {"source": head, "tree": source.tree_inputs(root, head)[0], "arch": arch,
                "environment": source.digest({"image": [env["ImageOS"], env["ImageVersion"]],
                                             "tools": tools, "target": target})}
    except source.FAILURES as exc:
        # Fixed phase only is emitted; messages, paths and environment
        # values are never copied to the runner log.
        raise source.InputUnavailable(phase, str(exc)) from exc

def receipt(expected, run_id):
    return {**expected, "format": 1, "repository_id": source.REPO_ID,
            "run_id": run_id, "attempt": 1}


def merged_origin(root, api, merged, before):
    original, event, base = source.producer_candidates(root, merged, before)[0]
    association = None
    if event == "push":
        association = source.squash_pr_association(root, api, merged, before)
        policy.require(association is not None, "not an associated squash PR")
        original, base = association["source"], before
    policy.require(source.tree_inputs(root, original)[0] == source.tree_inputs(root, merged)[0],
                   "architecture original tree differs")
    return original, base, association


def original_run(api, original, base, merged, association):
    run = source.producer_run(api, original, "pull_request", base, merged_source=merged)
    policy.require(run.get("workflow_id") == 411809115, "wrong architecture producer workflow")
    if association is not None:
        pr = run.get("_merged_pr_identity") or run["pull_requests"][0]
        policy.require(pr.get("number") == association["number"]
                       and run.get("head_branch") == association["head_ref"],
                       "architecture PR association differs")
        if "_merged_pr_identity" in run:
            policy.require(pr.get("id") == association["id"]
                           and pr.get("merged_at") == association["merged_at"],
                           "architecture merged PR identity differs")
    return run


def reuse(root, api, expected, before, now):
    merged, arch = expected["source"], expected["arch"]
    original, base, association = merged_origin(root, api, merged, before)
    run = original_run(api, original, base, merged, association)
    prefix = "actions/runs/" + fetch.positive_id(run["id"])
    jobs = fetch.inventory(api, prefix + "/attempts/1/jobs?per_page=100", "jobs")
    matches = [j for j in jobs if j.get("name") ==
               "distribution-build / v1-linux-" + arch + "-cgobuild"]
    policy.require(len(matches) == 1, "missing or ambiguous architecture test job")
    job = matches[0]
    for step in ("Verify exact architecture regression context", TEST, RECORD, RETAIN):
        policy.require(source.success_step(job, step), "original architecture test step missing")
    arts = fetch.inventory(api, prefix + "/artifacts?per_page=100", "artifacts")
    name = f"architecture-evidence-{arch}-{run['id']}-1"
    matches = [a for a in arts if a.get("name") == name]
    policy.require(len(matches) == 1, "missing or ambiguous architecture evidence")
    meta = fetch.read_artifact_metadata(api, matches[0])
    identity = candidate.archive_identity(meta, run, 1, job, original, now, max_archive=MAX_ARCHIVE)
    with tempfile.TemporaryDirectory(prefix="bw-arch-evidence-") as tmp:
        archive = Path(tmp) / "original.zip"
        api.archive(identity["artifact_id"], archive)
        fetch.extract_verified(archive, identity, Path(tmp) / "data", "unused",
                               names={"architecture.json": MAX_RECORD})
        actual = load_json((Path(tmp) / "data/architecture.json").read_bytes())
    policy.require(source.digest(actual) == source.digest(receipt({**expected, "source": original}, run["id"])),
                   "original architecture inputs differ")
    current = api.get(prefix)
    for key in ("id", "run_attempt", "head_sha", "status", "conclusion", "workflow_id",
                "event", "path", "head_branch", "repository", "head_repository", "pull_requests"):
        policy.require(current.get(key) == run.get(key), "original architecture run changed")
    policy.require(original_run(api, original, base, merged, association) == run
                   and merged_origin(root, api, merged, before) == (original, base, association),
                   "architecture producer association changed")
    return identity


def prepare(root, head, arch, directory, env, token):
    started = time.monotonic()
    directory.mkdir(mode=0o700, exist_ok=False)
    selected = None
    phase = "FORCED_SCOPE"
    try:
        policy.require(env.get("BW_SOURCE_FORCE_FULL", "") in ("", "0"),
                       "forced architecture execution")
        phase = "SOURCE_CONTEXT"
        kind, event = source.hosted_context(env, head)
        phase = "INPUTS"
        expected = inputs(root, head, arch, env)
        if kind == "pull_request":
            phase = "RECEIPT_WRITE"
            # Only a real PR execution may produce a new proof.
            (directory / "inputs.json").write_text(
                json.dumps(receipt(expected, int(env["GITHUB_RUN_ID"])), sort_keys=True))
        elif token:
            phase = "ORIGINAL_PROOF"
            selected = source.bounded_read(lambda: reuse(
                root, fetch.Actions(token), expected, event["before"], datetime.now(timezone.utc)))
        else:
            print("CI_ARCHITECTURE_FALLBACK=ORIGINAL_READ_UNAVAILABLE", flush=True)
    except source.InputUnavailable as exc:
        print("CI_ARCHITECTURE_FALLBACK=" + exc.reason, flush=True)
        selected = None
    except source.FAILURES:
        print("CI_ARCHITECTURE_FALLBACK=" + phase, flush=True)
        selected = None
    mode = "REUSED" if selected else "EXECUTE"
    print(f"CI_ARCHITECTURE_REGRESSION={mode} arch={arch} elapsed_s={time.monotonic()-started:.3f}",
          flush=True)
    if selected:
        print("CI_ARCHITECTURE_ORIGINAL=" + json.dumps(selected, sort_keys=True), flush=True)
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write("reused=" + str(selected is not None).lower() + "\n")


def record(root, head, arch, directory, env):
    ready = False
    phase = "SOURCE_CONTEXT"
    try:
        kind, _ = source.hosted_context(env, head)
        policy.require(kind == "pull_request" and env.get("EXECUTED_ARCH_TEST") == "success",
                       "not an original PR architecture test")
        phase = "RECORD_INPUTS_MISSING"
        initial = load_json((directory / "inputs.json").read_bytes())
        phase = "INPUTS"
        expected = receipt(inputs(root, head, arch, env), int(env["GITHUB_RUN_ID"]))
        phase = "INPUTS_CHANGED"
        policy.require(initial == expected, "architecture inputs changed during test")
        phase = "RECEIPT_WRITE"
        (directory / "architecture.json").write_text(json.dumps(expected, sort_keys=True))
        ready = True
    except source.InputUnavailable as exc:
        print("CI_ARCHITECTURE_RECORD_REFUSED=" + exc.reason, flush=True)
    except source.FAILURES:
        print("CI_ARCHITECTURE_RECORD_REFUSED=" + phase, flush=True)
    print("CI_ARCHITECTURE_ORIGINAL_RETAINED=" + str(ready).lower(), flush=True)
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write("ready=" + str(ready).lower() + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "record"))
    p.add_argument("--source", required=True)
    p.add_argument("--arch", choices=tuple(ARCHES), required=True)
    p.add_argument("--directory", type=Path, required=True)
    a = p.parse_args()
    token = os.environ.pop("GH_TOKEN", None)
    os.environ.pop("GITHUB_TOKEN", None)
    if a.action == "prepare":
        prepare(ROOT, a.source, a.arch, a.directory, os.environ, token)
    else:
        record(ROOT, a.source, a.arch, a.directory, os.environ)


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    main()
