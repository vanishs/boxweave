"""Conservative source-impact planning and authenticated static-check reuse.

Local plans are advice, not acceptance. Only an original successful Actions
producer can be consumed by the protected push adapter. Never waive a runtime,
native, architecture or exact-release-byte assertion here.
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
import shutil
import signal
import subprocess
import tempfile
import time
import zipfile

import release_artifact_fetch as fetch
import release_candidate as candidate
import release_version_plan as policy
from release_plan import array_pages, load_json

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/quality-gate.yml"
REPO_ID = candidate.REPO_ID
GROUPS = {
    "format": "Check whole repository formatting (gofmt, UTF-8, LF, Markdown, YAML, JSON)",
    "yaml": "Parse tracked YAML and refuse duplicate keys",
    "shell": "Check tracked shell script syntax",
    "vet": "Static Go vet",
}
METADATA = frozenset(("VERSION", "V1_PUBLISHED_RELEASE"))
# Never narrow the closure of format or Go analysis. YAML and shell enumerate
# tracked files with their own extensions; neither reads these two data files.
METADATA_INDEPENDENT = frozenset(("yaml", "shell"))
# A future check recipe may read VCS metadata or the version/selector.
# Until its closure is reviewed, execute it. This pin is optional-reuse
# eligibility, NOT a restriction on editing these files or a CI failure.
# Bind the complete hosted context and the contiguous original static
# producer/record/upload steps, not unrelated jobs or later quality steps.
# The prefix is reviewed whenever its actual execution context changes.
# Direct commands in the workflow make Makefile edits irrelevant.
STATIC_PREFIX_END = "      - name: Reject newly introduced trailing whitespace\n"
REVIEWED_STATIC_PREFIX = "6432e70a1c71bfb23268775866f2046c1c42a6a88413868642a813a92c4a6114"
# P2 removed source-job concurrency, without changing any execution inputs,
# static commands, permissions or evidence steps. Both exact prefixes are
# reviewed so the original protected base remains eligible for comparison.
REVIEWED_STATIC_PREFIX_P2 = "6862e7255ed3ddec2989f1ae7415847f22b178d0ba4bee642bf0b1e18576cddc"
# P3 adds only the read permission needed for exact merged PR association.
REVIEWED_STATIC_PREFIX_P3 = "cf408c700a84c75938f8d5d3cc34bfc647976ed012744d038fe0fc19a0c8ad69"
# P6a adds ready-for-review trigger and the draft source cadence override;
# static checker commands and evidence remain unchanged.
REVIEWED_STATIC_PREFIX_P6A = "b53a40af91e9d4453dd23f3a730dfbf639c928b6fa778e756d3a1e8fa8725e3e"
# Draft and Ready execute the same full applicable checks; remove only the
# status-only event. Preserve exact historical recipe identities.
REVIEWED_STATIC_PREFIX_PR_HEAD = "a1920707ae1fdd7876b7db74df47f17b6f4f2848ddc126d6470640cfa9dee3c1"
# Regression adoption is narrower than static adoption: exact reviewed
# workflow, Makefile and Go/test corpus. Changed Go inputs run normally
# until their VCS/environment independence has been explicitly reviewed.
REVIEWED_STATIC_PREFIX_GROUP_PLAN = "f645e984736c7cfc18d09035c1a68d405ba50e8d574c5ad989f1855d83fed366"
REVIEWED_REGRESSION_WORKFLOW = "1795fe15e9f8f1b8b528c079326c5ec19772cb5c36e0af5d5568d5c1c693167b"
REVIEWED_REGRESSION_WORKFLOW_P2 = "773bf9fa4f01badeed1fd0aa18ef499ff082ffce260ad232c0cea6dcf6c3c79f"
# Only advisory Python timing restore/save and the Python step environment
# changed; the Go commands, input closures and original witnesses are identical.
REVIEWED_REGRESSION_WORKFLOW_PYTHON_TIMINGS = "1f64f103309712bdca297802cf216398bfbae732827033d46804e0198c284f4c"
REVIEWED_REGRESSION_MAKEFILE = "46cee6dae630fae2f170ab484e14c49032404b6e"
REVIEWED_GO_CLOSURE = "876656d2ccaeec023997d2aa68886af8cfcf20539aaf3b5b11b19852b9446f2b"
# P6 reviewed the entire delta from the previous pin: only MCP description
# literals, schema descriptions and two discovery assertion changes. No
# new VCS-sensitive test, runtime handler, module or build recipe input.
REVIEWED_GO_CLOSURE_MCP_DESCRIPTIONS = "d026306694ff3fa3056b2625b4ce89f9605995a59c8df022c44e52fafc1f89dd"
REGRESSION_STEPS = {
    "model": "Bounded 1024 SQLite and native model acceptance (not physical scale)",
    "race": "Full Go race regression tests",
}
REGRESSION_INPUT_STEP = "Confirm unchanged regression inputs"
REVIEWED_RECIPES = {
    "format": {"scripts/check_format.py": "efc45529a8f19ae72a6605890d86a2e5ab1979b8"},
    "yaml": {"scripts/check_yaml.go": "0c88e3c379eaf18917e2f1a40c3f14d3a3f96317",
             "go.mod": "63d3a46f7aec1343d9101963adc29f06733f26e8",
             "go.sum": "008e649f0fbc60bedf6b111ffa688848d65eb29e"},
    "shell": {"scripts/ci_source_checks.py": "d490d6d03d922144dab9da2000008bb79c98635d"},
    "vet": {},
}
ALWAYS = ("scope", "changed-whitespace", "metadata-validation", "python", "model",
          "module-integrity", "go-race", "go-build", "s1-unique",
          "architecture-test-and-build", "native-lanes", "exact-release-assets")
RECORD_STEP = "Record executed static source checks"
UPLOAD_STEP = "Retain static source evidence"
MAX_RECORD = 64 * 1024
MAX_ARCHIVE = 128 * 1024
FAILURES = (ValueError, RuntimeError, OSError, KeyError, TypeError,
            subprocess.SubprocessError, EOFError, zipfile.BadZipFile)


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.DEVNULL, timeout=20)


def exact(root, sha):
    policy.require(isinstance(sha, str) and policy.SHA.fullmatch(sha), "invalid exact commit")
    policy.require(git(root, "rev-parse", sha + "^{commit}").decode().strip() == sha,
                   "unavailable exact commit")
    return sha


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def clean(root, source):
    if (git(root, "rev-parse", "HEAD").decode().strip() != source
            or git(root, "status", "--porcelain", "--untracked-files=all")):
        return False
    # Go can consume ignored sources, overlays and generated configuration.
    # Python bytecode generated by the ordinary test imports is not a Go,
    # tracked-format, tracked-YAML or tracked-shell input.
    ignored = git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    return all("/__pycache__/" in "/" + os.fsdecode(p) and p.endswith(b".pyc")
               for p in ignored.split(b"\0") if p)


def tree_inputs(root, source):
    exact(root, source)
    tree = git(root, "rev-parse", source + "^{tree}").decode().strip()
    records = git(root, "ls-tree", "-r", "-z", source).split(b"\0")
    # Preserve modes, names and object IDs. No renames or content guesses.
    rows = []
    for item in filter(None, records):
        header, name = item.split(b"\t", 1)
        mode, kind, object_id = header.decode("ascii").split()
        policy.require(kind == "blob" and mode in ("100644", "100755"),
                       "nonregular source input requires execution")
        rows.append((name.decode("utf-8"), mode, object_id))
    return tree, digest([row for row in rows if row[0] not in METADATA])


def recipe_mismatches(root, source, files):
    result = []
    for path, expected in files.items():
        accepted = expected if isinstance(expected, tuple) else (expected,)
        try:
            actual = git(root, "rev-parse", source + ":" + path).decode().strip()
        except (OSError, subprocess.SubprocessError, UnicodeError):
            actual = None
        if actual not in accepted:
            result.append(path)
    return result


def reviewed_workflow(root, source):
    """Recognize the reviewed producer prefix, with no later context override.

    Other jobs and subsequent assertions are not producer inputs. Do not
    accept a later job-level/global defaults, env, runner or steps override.
    The fixed prefix has no YAML aliases or references to later anchors.
    """
    try:
        data = git(root, "show", source + ":" + WORKFLOW).decode("utf-8")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return False
    if data.count(STATIC_PREFIX_END) != 1:
        return False
    prefix, tail = data.split(STATIC_PREFIX_END, 1)
    if hashlib.sha256(prefix.encode("utf-8")).hexdigest() not in (REVIEWED_STATIC_PREFIX, REVIEWED_STATIC_PREFIX_P2, REVIEWED_STATIC_PREFIX_P3, REVIEWED_STATIC_PREFIX_P6A, REVIEWED_STATIC_PREFIX_PR_HEAD, REVIEWED_STATIC_PREFIX_GROUP_PLAN):
        return False
    in_quality = True
    seen_jobs = {"quality-gate"}
    for line in tail.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        # Reject tab indentation or any new global key/second document.
        indent = len(line) - len(line.lstrip(" "))
        if indent < 2 or line[indent:].startswith("\t"):
            return False
        if indent == 2:
            match = re.fullmatch(r"  ([A-Za-z_][A-Za-z0-9_-]*):", line)
            if not match or match[1] in seen_jobs:
                return False
            seen_jobs.add(match[1])
            in_quality = False
        elif in_quality and indent < 6:
            return False
    return True


def reviewed_groups(root, source):
    if not reviewed_workflow(root, source):
        return set()
    return {key for key, files in REVIEWED_RECIPES.items()
            if not recipe_mismatches(root, source, files)}


def recipe_diagnostics(root, source):
    # Only fixed reviewed source paths, no environment values.
    print("STATIC_SOURCE_RECIPE=" + json.dumps({
        "common": [] if reviewed_workflow(root, source) else [WORKFLOW],
        "groups": {key: recipe_mismatches(root, source, files)
                   for key, files in REVIEWED_RECIPES.items()}},
        sort_keys=True, separators=(",", ":")), flush=True)


def plan(root, base, head, stage):
    policy.require(stage in ("pr", "protected", "release"), "invalid stage")
    old_tree, old_metadata_independent = tree_inputs(root, base)
    tree, metadata_independent = tree_inputs(root, head)
    paths = [p.decode("utf-8") for p in
             git(root, "diff", "--no-renames", "--no-ext-diff", "--name-only", "-z", base, head, "--").split(b"\0") if p]
    same = old_tree == tree
    changes = git(root, "diff", "--no-renames", "--no-ext-diff", "--name-status", "-z", base, head, "--").split(b"\0")[:-1]
    # Only modifications of existing metadata data files, not add/delete,
    # renames, mode changes or type changes, qualify for the narrow closure.
    metadata_only = (bool(paths) and set(paths) <= METADATA
                     and len(changes) == 2 * len(paths)
                     and all(status == b"M" for status in changes[::2])
                     and old_metadata_independent == metadata_independent
                     and all(git(root, "ls-tree", base, "--", path).split(b" ", 1)[0]
                             == git(root, "ls-tree", head, "--", path).split(b" ", 1)[0]
                             for path in paths))
    # Eligibility is not evidence. Release consumers still need the protected
    # source gate and exact artifacts/native proof, not a local plan.
    valid_checkout = clean(root, head)
    reviewed = reviewed_groups(root, base) & reviewed_groups(root, head)
    groups = {key: ("VERIFY_ORIGINAL" if valid_checkout and key in reviewed and
                    (same or (metadata_only and key in METADATA_INDEPENDENT))
                    else "EXECUTE") for key in GROUPS}
    if stage == "release":
        groups = {key: "REQUIRE_PROTECTED_QUALITY" for key in GROUPS}
    return {"format": 1, "stage": stage, "base": base, "head": head,
            "base_tree": old_tree, "tree": tree, "changed_paths": paths,
            "same_tree": same, "metadata_only": metadata_only,
            "clean_exact_checkout": valid_checkout, "reviewed_static_groups": sorted(reviewed), "static": groups,
            "execute_or_require_exact": list(ALWAYS), "authority": "LOCAL_PLAN_ONLY"}


def command(root, *argv):
    return subprocess.check_output(argv, cwd=root, stderr=subprocess.DEVNULL, timeout=30)


def environment(root, env):
    """Only an actual supported hosted context may produce reusable proof."""
    policy.require(env.get("RUNNER_ENVIRONMENT") == "github-hosted"
                   and env.get("RUNNER_OS") == "Linux"
                   and env.get("RUNNER_ARCH") == "X64"
                   and env.get("ImageOS") == "ubuntu24"
                   and bool(re.fullmatch(r"[0-9A-Za-z._-]{1,80}", env.get("ImageVersion", ""))),
                   "unsupported hosted input environment")
    return digest({"image": [env["ImageOS"], env["ImageVersion"]],
                   "tools": tool_environment(root, env)})


def tool_environment(root, env):
    """Preserve the original static-check environment digest."""
    return digest(tool_environment_details(root, env))


def tool_environment_details(root, env, arch="amd64"):
    """Collect the original local tool inputs; never emit raw details.

    No credentials, environment dumps, proxy URLs or raw package list are
    written to evidence. An unfamiliar environment simply runs the checks.
    """
    # Nonstandard tool overrides/overlays can change the analysis closure.
    for key in ("PYTHONPATH", "PYTHONHOME", "MAKEFLAGS", "MFLAGS", "GOFLAGS",
                "GOEXPERIMENT", "GOWORK", "CGO_CFLAGS", "CGO_CPPFLAGS",
                "CGO_CXXFLAGS", "CGO_LDFLAGS", "CC", "CXX", "LD_PRELOAD",
                "CGO_CFLAGS_ALLOW", "CGO_CFLAGS_DISALLOW", "CGO_CPPFLAGS_ALLOW", "CGO_CPPFLAGS_DISALLOW",
                "CGO_CXXFLAGS_ALLOW", "CGO_CXXFLAGS_DISALLOW", "CGO_LDFLAGS_ALLOW", "CGO_LDFLAGS_DISALLOW",
                "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "LIBRARY_PATH",
                "LD_LIBRARY_PATH", "PKG_CONFIG_PATH", "PKG_CONFIG_LIBDIR", "PKG_CONFIG_SYSROOT_DIR",
                "GOPRIVATE", "GONOPROXY", "GONOSUMDB", "GOINSECURE", "GOPROXY", "GOSUMDB",
                "GO_EXTLINK_ENABLED"):
        policy.require(not env.get(key), "custom execution inputs")
    go = load_json(command(root, "go", "env", "-json", "GOOS", "GOARCH", "CGO_ENABLED",
                           "GOVERSION", "GOAMD64", "GOFLAGS", "GOEXPERIMENT", "GOWORK",
                           "GOTOOLCHAIN", "CC", "CXX", "CGO_CFLAGS", "CGO_CPPFLAGS",
                           "CGO_CXXFLAGS", "CGO_LDFLAGS", "GOROOT", "GOTOOLDIR", "GOENV",
                           "GOPATH", "GOMODCACHE", "GOPROXY", "GOSUMDB", "GOPRIVATE",
                           "GONOPROXY", "GONOSUMDB", "GOINSECURE", "PKG_CONFIG"))
    policy.require(go.get("GOOS") == "linux" and go.get("GOARCH") == arch
                   and go.get("CGO_ENABLED") == "1" and not go.get("GOFLAGS")
                   and not go.get("GOWORK") and not go.get("GOEXPERIMENT")
                   and go.get("GOPROXY") == "https://proxy.golang.org,direct"
                   and go.get("GOSUMDB") == "sum.golang.org"
                   and not any(go.get(key) for key in ("GOPRIVATE", "GONOPROXY", "GONOSUMDB", "GOINSECURE")),
                   "unproved Go input environment")
    # A custom persisted Go config can affect flags beyond the selected keys.
    policy.require(go["GOENV"] == "off" or not Path(go["GOENV"]).exists(),
                   "custom persisted Go environment")
    tools = {}
    for name in ("git", "sh", "make", "python3", "go", "gofmt", go["CC"], go["CXX"], go["PKG_CONFIG"]):
        policy.require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.+-]+", name),
                       "unsupported compiler command")
        path = shutil.which(name)
        policy.require(path, "missing source-check tool")
        with Path(path).resolve().open("rb") as f:
            tools[name] = hashlib.file_digest(f, "sha256").hexdigest()
    for name in ("vet", "compile", "asm", "cgo", "link"):
        with (Path(go["GOTOOLDIR"]) / name).open("rb") as f:
            tools["go-tool-" + name] = hashlib.file_digest(f, "sha256").hexdigest()
    packages = command(root, "dpkg-query", "-W", "-f=${binary:Package}\\t${Version}\\n")
    # Digest the package inventory; do not expose the complete environment.
    return {"kernel": platform.release(), "machine": platform.machine(),
                   "uid": os.geteuid(), "go": go, "tools": tools,
                   "python": platform.python_version(),
                   "packages": hashlib.sha256(packages).hexdigest(),
                   "locale": [env.get(k, "") for k in ("LANG", "LC_ALL", "LC_CTYPE", "TZ")],
                   "paths": [env.get(k, "") for k in ("PATH", "HOME")]}


class InputUnavailable(ValueError):
    def __init__(self, reason, message):
        self.reason = reason
        super().__init__(message)


def inputs(root, source, env):
    phase = "CHECKOUT"
    try:
        policy.require(clean(root, source), "source checkout not clean and exact")
        tree, independent = tree_inputs(root, source)
        phase = "RECIPE"
        reviewed = reviewed_groups(root, source)
        if reviewed != set(GROUPS):
            recipe_diagnostics(root, source)
        policy.require(reviewed, "unreviewed source check recipe")
        phase = "INPUT_ENVIRONMENT"
        fingerprint = environment(root, env)
    except FAILURES as exc:
        raise InputUnavailable(phase, "unreviewed source check recipe" if phase == "RECIPE" else phase) from exc
    return {"source": source, "tree": tree, "environment": fingerprint,
            "groups": {key: digest({"format": 2, "group": key, "environment": fingerprint,
                                   "tree": independent if key in METADATA_INDEPENDENT else tree})
                       for key in GROUPS}}


def producer_candidates(root, source, before):
    exact(root, source)
    exact(root, before)
    parents = git(root, "rev-list", "--parents", "-n", "1", source).decode().split()
    policy.require(parents[0] == source and len(parents) in (2, 3) and parents[1] == before,
                   "protected push is not an exact first-parent integration")
    # Do not substitute older protected PASS after a newer integrated PR
    # failed, changed attempts, or was otherwise unobservable.
    if len(parents) == 3:
        return [(parents[2], "pull_request", before)]
    return [(before, "push", None)]


def squash_pr_association(root, api, merged, before):
    """Resolve a single-parent integration without trusting a commit message.

    Only the exact uniquely merged same-repository PR with the original
    current base and identical tracked tree qualifies. Missing Git objects,
    stale associations, ambiguity and API failures never imply acceptance.
    An empty complete association inventory retains the previous narrow
    protected-push comparison for non-PR integrations.
    """
    policy.require(producer_candidates(root, merged, before) == [(before, "push", None)],
                   "not an exact single-parent integration")
    path = "commits/" + merged + "/pulls?per_page=100"
    prs = array_pages(lambda page: api.get(path if page == 1 else path + "&page=" + str(page)))
    if not prs:
        return None
    policy.require(len(prs) == 1, "ambiguous single-parent PR association")
    pr = prs[0]
    head, base = pr["head"], pr["base"]
    source = head["sha"]
    policy.require(candidate.positive(pr.get("id")) and candidate.positive(pr.get("number"))
                   and pr.get("state") == "closed"
                   and isinstance(pr.get("merged_at"), str)
                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", pr["merged_at"])
                   and pr.get("merge_commit_sha") == merged
                   and isinstance(head.get("ref"), str) and bool(head["ref"])
                   and head.get("repo", {}).get("id") == REPO_ID
                   and base.get("repo", {}).get("id") == REPO_ID
                   and base.get("ref") == "v1" and base.get("sha") == before,
                   "unverified single-parent PR association")
    exact(root, source)
    policy.require(source != merged and source != before
                   and git(root, "merge-base", before, source).decode().strip() == before
                   and tree_inputs(root, source)[0] == tree_inputs(root, merged)[0],
                   "single-parent PR source is stale or has a different tree")
    # Retain the identity and original head/base, not mutable PR title/body.
    return {"id": pr["id"], "number": pr["number"], "merged_at": pr["merged_at"],
            "merge_commit_sha": merged, "source": source, "base": before,
            "head_ref": head["ref"]}


def merged_pr_association(api, run, source, base, merged):
    """Independently recover a vanished run association using the exact merge.

    GitHub may remove pull_requests from historical workflow runs after
    merge. Only a complete, unique closed PR for the exact merge object
    qualifies; this endpoint's list representation has merged_at, not merged.
    Never repair nonempty/malformed or mismatched original associations.
    """
    policy.require(all(isinstance(x, str) and policy.SHA.fullmatch(x)
                       for x in (source, base, merged)), "invalid merge association")
    path = "commits/" + merged + "/pulls?per_page=100"
    prs = array_pages(lambda page: api.get(path if page == 1 else path + "&page=" + str(page)))
    policy.require(len(prs) == 1, "missing or ambiguous merged PR association")
    pr = prs[0]
    merged_at = pr.get("merged_at")
    policy.require(pr.get("state") == "closed" and isinstance(merged_at, str)
                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", merged_at)
                   and pr.get("merge_commit_sha") == merged
                   and pr.get("head", {}).get("ref") == run.get("head_branch")
                   and bool(run.get("head_branch")), "exact merged PR association mismatch")
    return pr


def producer_run(api, source, event, base, *, merged_source=None):
    path = ("actions/workflows/quality-gate.yml/runs?event=" + event
            + "&head_sha=" + source + "&per_page=100")
    runs = fetch.inventory(api, path, "workflow_runs")
    # Do not select an earlier PASS after a new failure/rerun or ambiguity.
    policy.require(len(runs) == 1, "missing or ambiguous original quality run")
    run = runs[0]
    policy.require(run.get("head_sha") == source and run.get("event") == event
                   and run.get("path", "").split("@", 1)[0] == WORKFLOW
                   and run.get("repository", {}).get("id") == REPO_ID
                   and run.get("head_repository", {}).get("id") == REPO_ID
                   and run.get("status") == "completed" and run.get("conclusion") == "success"
                   and type(run.get("run_attempt")) is int and run["run_attempt"] == 1,
                   "original quality run not eligible")
    if event == "pull_request":
        associated = run.get("pull_requests")
        if associated == [] and merged_source is not None:
            pr = merged_pr_association(api, run, source, base, merged_source)
            # Keep this independent immutable association in the local
            # observation; the second producer lookup must match it too.
            run = {**run, "_merged_pr_identity": {
                "id": pr["id"], "number": pr["number"], "merged_at": pr["merged_at"],
                "merge_commit_sha": pr["merge_commit_sha"]}}
        else:
            policy.require(isinstance(associated, list) and len(associated) == 1, "ambiguous PR association")
            pr = associated[0]
        policy.require(candidate.positive(pr.get("number"))
                       and pr.get("head", {}).get("sha") == source
                       and pr.get("head", {}).get("repo", {}).get("id") == REPO_ID
                       and pr.get("base", {}).get("sha") == base
                       and pr.get("base", {}).get("ref") == "v1"
                       and pr.get("base", {}).get("repo", {}).get("id") == REPO_ID,
                       "stale or foreign PR association")
    else:
        policy.require(event == "push" and run.get("head_branch") == "v1",
                       "not a protected-source producer")
    return run


def success_step(job, name):
    matches = [step for step in job.get("steps", []) if step.get("name") == name]
    return (len(matches) == 1 and matches[0].get("status") == "completed"
            and matches[0].get("conclusion") == "success")


def read_original(api, run, now):
    run_id = fetch.positive_id(run["id"])
    prefix = "actions/runs/" + run_id
    jobs = fetch.inventory(api, prefix + "/attempts/1/jobs?per_page=100", "jobs")
    matches = [job for job in jobs if job.get("name") == "quality-gate"]
    policy.require(len(matches) == 1, "missing or ambiguous required source producer")
    job = matches[0]
    for step in ("Verify exact candidate source", RECORD_STEP, UPLOAD_STEP):
        policy.require(success_step(job, step), "original source evidence step missing")
    arts = fetch.inventory(api, prefix + "/artifacts?per_page=100", "artifacts")
    name = "static-source-evidence-" + run_id + "-1"
    matching = [a for a in arts if a.get("name") == name]
    policy.require(len(matching) == 1, "missing or ambiguous static evidence artifact")
    meta = api.get("actions/artifacts/" + fetch.positive_id(matching[0]["id"]))
    policy.require(all(meta.get(k) == matching[0].get(k) for k in
                       ("id", "name", "digest", "size_in_bytes", "created_at",
                        "expires_at", "expired", "workflow_run")), "static artifact metadata drift")
    identity = candidate.archive_identity(meta, run, 1, job, run["head_sha"], now,
                                          max_archive=MAX_ARCHIVE)
    with tempfile.TemporaryDirectory(prefix="bw-static-evidence-") as tmp:
        archive = Path(tmp) / "original.zip"
        api.archive(identity["artifact_id"], archive)
        fetch.extract_verified(archive, identity, Path(tmp) / "data", "unused",
                               names={"static-source.json": MAX_RECORD})
        receipt = load_json((Path(tmp) / "data/static-source.json").read_bytes())
    # Re-observe original latest attempt after archive transport.
    current = api.get(prefix)
    for key in ("id", "run_attempt", "head_sha", "status", "conclusion", "workflow_id",
                "event", "path", "head_branch", "repository", "head_repository", "pull_requests"):
        policy.require(current.get(key) == run.get(key), "original run changed during read")
    return receipt, job, identity


def verify_receipt(receipt, job, identity, expected, eligible):
    policy.require(isinstance(receipt, dict) and set(receipt) ==
                   {"format", "source", "tree", "environment", "groups", "executed",
                    "run_id", "attempt", "repository_id"}
                   and type(receipt["format"]) is int and receipt["format"] == 1
                   and receipt["source"] == identity["source"]
                   and receipt["run_id"] == identity["run_id"]
                   and type(receipt["attempt"]) is int and receipt["attempt"] == identity["attempt"]
                   and receipt["repository_id"] == REPO_ID
                   and isinstance(receipt["tree"], str) and policy.SHA.fullmatch(receipt["tree"])
                   and isinstance(receipt["environment"], str) and policy.DIGEST.fullmatch(receipt["environment"])
                   and isinstance(receipt["groups"], dict) and set(receipt["groups"]) == set(GROUPS)
                   and all(isinstance(v, str) and policy.DIGEST.fullmatch(v) for v in receipt["groups"].values())
                   and isinstance(receipt["executed"], list)
                   and len(set(receipt["executed"])) == len(receipt["executed"])
                   and set(receipt["executed"]) <= set(GROUPS),
                   "malformed or foreign static evidence")
    if receipt["environment"] != expected["environment"]:
        print("STATIC_SOURCE_REUSE=UNAVAILABLE reason=ENVIRONMENT_MISMATCH", flush=True)
        return {}
    result = {}
    for key in receipt["executed"]:
        if eligible[key] != "VERIFY_ORIGINAL":
            continue
        if (receipt["groups"][key] == expected["groups"][key]
                and success_step(job, GROUPS[key])
                and (key in METADATA_INDEPENDENT or receipt["tree"] == expected["tree"])):
            result[key] = {**identity, "group": key, "input_sha256": expected["groups"][key],
                           "step": GROUPS[key]}
    return result


def go_closure(root, source):
    rows = []
    for item in git(root, "ls-tree", "-r", "-z", source).split(b"\0"):
        if not item:
            continue
        path = item.split(b"\t", 1)[1]
        if (path.startswith((b"cmd/", b"internal/", b"tests/"))
                or path.endswith((b".go", b".c", b".h", b".s", b".S", b".syso", b".mod", b".sum"))):
            rows.append(item)
    return hashlib.sha256(b"\0".join(rows)).hexdigest()


def reviewed_regression(root, source):
    try:
        return (hashlib.sha256(git(root, "show", source + ":" + WORKFLOW)).hexdigest()
                in (REVIEWED_REGRESSION_WORKFLOW, REVIEWED_REGRESSION_WORKFLOW_P2,
                    REVIEWED_REGRESSION_WORKFLOW_PYTHON_TIMINGS)
                and go_closure(root, source) in (REVIEWED_GO_CLOSURE, REVIEWED_GO_CLOSURE_MCP_DESCRIPTIONS)
                and not recipe_mismatches(root, source, {"Makefile": REVIEWED_REGRESSION_MAKEFILE}))
    except FAILURES:
        # A missing/unreviewed regression recipe must not discard otherwise
        # valid static evidence. The independent regression groups execute.
        return False


def regression_reuse(root, receipt, job, identity, expected, *, same_tree):
    """Original actual Go steps, not inherited static or reused PASS.

    The post-execution check binds clean checkout and identical tool inputs
    to the original pre-check receipt. Python reads Git/event context and
    still executes for the protected revision. No native/build evidence.
    """
    if (not same_tree or receipt["tree"] != expected["tree"]
            or receipt["environment"] != expected["environment"]
            or not reviewed_regression(root, expected["source"])
            or not success_step(job, REGRESSION_INPUT_STEP)):
        return {}
    return {key: {**identity, "group": key,
                  "input_sha256": digest({"tree": expected["tree"],
                                          "environment": expected["environment"], "group": key}),
                  "step": name}
            for key, name in REGRESSION_STEPS.items() if success_step(job, name)}


def reuse_one(root, api, expected, source, event, base, now, stage, *, metadata_only=False,
              merged_source=None, squash_pr=None):
    p = plan(root, source, expected["source"], stage)
    if metadata_only and not p["metadata_only"]:
        print("STATIC_SOURCE_REUSE=UNAVAILABLE reason=NOT_METADATA_ONLY", flush=True)
        return {}
    if "VERIFY_ORIGINAL" not in p["static"].values():
        print("STATIC_SOURCE_REUSE=UNAVAILABLE reason=NO_ELIGIBLE_GROUP", flush=True)
        return {}
    # Bind the optional independent association to actual Git ancestry
    # and the identical merged source tree, never an arbitrary PR number.
    if event == "pull_request" and stage == "protected":
        merged_source = expected["source"]
    if merged_source is not None:
        parents = producer_candidates(root, merged_source, base)
        if squash_pr is None:
            associated = parents == [(source, event, base)]
        else:
            associated = (parents == [(base, "push", None)]
                          and squash_pr["source"] == source and squash_pr["base"] == base
                          and squash_pr["merge_commit_sha"] == merged_source)
        policy.require(event == "pull_request" and associated
                       and tree_inputs(root, merged_source)[0] == p["base_tree"],
                       "unverified merged PR ancestry or tree")
    run = producer_run(api, source, event, base, merged_source=merged_source)
    if squash_pr is not None:
        association = run.get("_merged_pr_identity") or run["pull_requests"][0]
        policy.require(association.get("number") == squash_pr["number"]
                       and run.get("head_branch") == squash_pr["head_ref"],
                       "single-parent PR/run association mismatch")
        if "_merged_pr_identity" in run:
            policy.require(association.get("id") == squash_pr["id"]
                           and association.get("merged_at") == squash_pr["merged_at"],
                           "single-parent PR identity mismatch")
    receipt, job, identity = read_original(api, run, now)
    latest = producer_run(api, source, event, base, merged_source=merged_source)
    policy.require(latest == run, "original run inventory changed during read")
    if squash_pr is not None:
        policy.require(squash_pr_association(root, api, merged_source, base) == squash_pr,
                       "single-parent PR association changed during read")
    policy.require(receipt.get("tree") == p["base_tree"], "original source tree mismatch")
    selected = verify_receipt(receipt, job, identity, expected, p["static"])
    if stage == "protected" and event == "pull_request" and not metadata_only:
        selected.update(regression_reuse(root, receipt, job, identity, expected,
                                         same_tree=p["same_tree"]))
    return selected


def reuse(root, api, expected, before, now):
    event = "push"
    try:
        source, event, base = producer_candidates(root, expected["source"], before)[0]
        if event == "push":
            pr = squash_pr_association(root, api, expected["source"], before)
            if pr is not None:
                return reuse_one(root, api, expected, pr["source"], "pull_request", before,
                                 now, "protected", squash_pr=pr)
        return reuse_one(root, api, expected, source, event, base, now, "protected")
    except FAILURES:
        # An unverifiable integrated PR is not permission to search for an
        # older successful producer. Execute current checks on uncertainty.
        print("STATIC_SOURCE_REUSE=UNAVAILABLE event=" + event, flush=True)
        return {}


def reuse_metadata_pr(root, api, expected, base, now):
    """Only a current-base metadata-only PR may consume prior v1 proof."""
    try:
        exact(root, base)
        policy.require(git(root, "rev-parse", "origin/v1").decode().strip() == base
                       and git(root, "merge-base", base, expected["source"]).decode().strip() == base,
                       "stale or unrelated protected PR base")
        eligibility = plan(root, base, expected["source"], "pr")
        if not eligibility["metadata_only"] or "VERIFY_ORIGINAL" not in eligibility["static"].values():
            return {}
        # A successful protected push may have consumed its PR proof and
        # retained no new executed groups. Observe that push, then acquire
        # the original same-tree PR directly (not a transitive receipt).
        protected_run = producer_run(api, base, "push", None)
        try:
            selected = reuse_one(root, api, expected, base, "push", None, now, "pr", metadata_only=True)
        except FAILURES:
            selected = {}
        wanted = {key for key, value in eligibility["static"].items() if value == "VERIFY_ORIGINAL"}
        if wanted <= set(selected):
            policy.require(producer_run(api, base, "push", None) == protected_run,
                           "protected base run changed during direct original read")
            return selected
        parents = git(root, "rev-list", "--parents", "-n", "1", base).decode().split()
        original_head = None
        squash_pr = None
        if len(parents) == 3 and parents[0] == base:
            original_head = parents[2]
        elif len(parents) == 2 and parents[0] == base:
            squash_pr = squash_pr_association(root, api, base, parents[1])
            if squash_pr is not None:
                original_head = squash_pr["source"]
        if original_head and tree_inputs(root, original_head)[0] == eligibility["base_tree"]:
            try:
                original = reuse_one(root, api, expected, original_head, "pull_request", parents[1],
                                     now, "pr", metadata_only=True, merged_source=base,
                                     squash_pr=squash_pr)
                policy.require(producer_run(api, base, "push", None) == protected_run,
                               "protected base run changed during direct original read")
                selected = {**original, **selected}
            except FAILURES:
                # If the protected producer itself changed, do not use
                # any earlier observation. Otherwise retain valid groups.
                policy.require(producer_run(api, base, "push", None) == protected_run,
                               "protected base run changed")
        policy.require(producer_run(api, base, "push", None) == protected_run,
                       "protected base run changed during direct original read")
        return selected
    except FAILURES:
        print("STATIC_SOURCE_REUSE=UNAVAILABLE event=metadata_pr", flush=True)
        return {}


def bounded_read(callback):
    # Optional static reuse must never turn into a long API polling gate.
    def expired(signum, frame):
        raise RuntimeError("static evidence observation budget expired")
    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(20)
    try:
        return callback()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def hosted_context(env, source):
    policy.require(env.get("GITHUB_REPOSITORY") == "vanishs/boxweave"
                   and env.get("GITHUB_REPOSITORY_ID") == str(REPO_ID)
                   and env.get("GITHUB_ACTIONS") == "true"
                   and env.get("GITHUB_RUN_ATTEMPT") == "1"
                   and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ID", "")),
                   "not original hosted repository context")
    event = load_json(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    policy.require(event.get("repository", {}).get("id") == REPO_ID, "event repository mismatch")
    kind = env.get("GITHUB_EVENT_NAME")
    if kind == "pull_request":
        pr = event["pull_request"]
        policy.require(pr["head"]["repo"]["id"] == REPO_ID and pr["head"]["sha"] == source
                       and pr["base"]["repo"]["id"] == REPO_ID and pr["base"]["ref"] == "v1",
                       "foreign PR source")
    else:
        policy.require(kind == "push" and env.get("GITHUB_REF") == "refs/heads/v1"
                       and env.get("GITHUB_REF_PROTECTED") == "true"
                       and env.get("GITHUB_SHA") == source
                       and event.get("ref") == "refs/heads/v1" and event.get("after") == source
                       and not event.get("forced"), "not exact protected push")
    return kind, event


def prepare(root, source, directory, env, token):
    started = time.monotonic()
    directory.mkdir(mode=0o700, exist_ok=False)
    selected = {}
    phase = "CONTEXT"
    try:
        kind, event = hosted_context(env, source)
        phase = "INPUTS"
        expected = inputs(root, source, env)
        phase = "OBSERVATION"
        if token:
            api = fetch.Actions(token)
            now = datetime.now(timezone.utc)
            if kind == "push":
                selected = bounded_read(lambda: reuse(root, api, expected, event["before"], now))
            else:
                selected = bounded_read(lambda: reuse_metadata_pr(
                    root, api, expected, event["pull_request"]["base"]["sha"], now))
        phase = "LOCAL_RECORD"
        record = {**expected, "format": 1, "run_id": int(env["GITHUB_RUN_ID"]),
                  "attempt": 1, "repository_id": REPO_ID}
        (directory / "inputs.json").write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
        (directory / "reused.json").write_text(json.dumps(selected, sort_keys=True), encoding="utf-8")
    except FAILURES as exc:
        selected = {}
        reason = exc.reason if isinstance(exc, InputUnavailable) else phase
        print("STATIC_SOURCE_REUSE=UNAVAILABLE reason=" + reason, flush=True)
    groups = (*GROUPS, *REGRESSION_STEPS)
    for key in groups:
        print("STATIC_SOURCE_CHECK", key, "REUSED" if key in selected else "EXECUTE", flush=True)
    print(f"STATIC_SOURCE_PREPARE elapsed_s={time.monotonic()-started:.3f} reused={len(selected)}/{len(groups)}", flush=True)
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        for key in groups:
            out.write(f"{key}_reused={'true' if key in selected else 'false'}\n")
    summary = env.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write("## Original source checks\n\n")
            for key in groups:
                proof = selected.get(key)
                if proof:
                    out.write(f"- {key}: verified original run {proof['run_id']}, attempt {proof['attempt']}, job {proof['job_id']}, artifact {proof['artifact_id']}.\n")
                else:
                    out.write(f"- {key}: execute current source.\n")


def record(root, source, directory, env):
    # Never turn a reused result into a fresh producer.
    started = time.monotonic()
    written = False
    try:
        hosted_context(env, source)
        initial = load_json((directory / "inputs.json").read_bytes())
        expected = inputs(root, source, env)
        policy.require(all(initial[k] == v for k, v in expected.items()), "source inputs changed during checks")
        reviewed = reviewed_groups(root, source)
        executed = [key for key in GROUPS if key in reviewed and env.get("EXECUTED_" + key.upper()) == "success"]
        if executed:
            (directory / "static-source.json").write_text(
                json.dumps({**initial, "executed": executed}, sort_keys=True), encoding="utf-8")
            written = True
    except FAILURES:
        print("STATIC_SOURCE_EVIDENCE=NOT_RETAINED", flush=True)
    print(f"STATIC_SOURCE_RECORD elapsed_s={time.monotonic()-started:.3f} retained={str(written).lower()}", flush=True)
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write("ready=" + str(written).lower() + "\n")


def verify_inputs(root, source, directory, env):
    hosted_context(env, source)
    policy.require(reviewed_regression(root, source)
                   and not any(env.get(key) for key in ("GO", "PYTHON", "MAKEFLAGS", "MFLAGS")),
                   "unreviewed regression inputs")
    initial = load_json((directory / "inputs.json").read_bytes())
    expected = inputs(root, source, env)
    policy.require(all(initial[k] == v for k, v in expected.items()),
                   "regression inputs changed during execution")
    print("CI_REGRESSION_INPUTS=UNCHANGED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("plan", help="local read-only impact plan, never a PASS")
    p.add_argument("--base", required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--stage", choices=("pr", "protected", "release"), default="pr")
    for action in ("prepare", "record", "verify-inputs"):
        p = subs.add_parser(action, help="internal hosted quality adapter")
        p.add_argument("--source", required=True)
        p.add_argument("--directory", required=True, type=Path)
    a = parser.parse_args()
    if a.action == "plan":
        try:
            print(json.dumps(plan(ROOT, a.base, a.head, a.stage), indent=2, sort_keys=True))
        except FAILURES:
            print(json.dumps({"authority": "LOCAL_PLAN_ONLY", "static": {k: "EXECUTE" for k in GROUPS},
                              "execute_or_require_exact": list(ALWAYS), "reason": "UNVERIFIED_INPUTS"}))
            return 1
    else:
        # Token exists only on the read adapter step, not in child commands.
        token = os.environ.pop("GH_TOKEN", None)
        os.environ.pop("GITHUB_TOKEN", None)
        if a.action == "prepare":
            prepare(ROOT, a.source, a.directory, os.environ, token)
        elif a.action == "record":
            record(ROOT, a.source, a.directory, os.environ)
        else:
            verify_inputs(ROOT, a.source, a.directory, os.environ)
    return 0


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    raise SystemExit(main())
