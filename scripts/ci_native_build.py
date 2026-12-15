"""Exact-source disposable native development candidates, never release assets."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import platform
import re
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

import ci_candidate_build as common
import ci_native_modes as modes
import ci_source_evidence as inputs
import pr191_s2_ci_gate as dag
import release_artifact_fetch as fetch
import release_candidate as candidate
import release_version_plan as policy
from release_plan import load_json

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {"n2-a": "1.0.0-dev.n2-a", "n2-b": "1.0.0-dev.n2-b", "s25": "1.0.25-s25lab"}
FILES = {"install-tests": "install-tests"}
ARTIFACT = "pr-native-build-attempt-1"
FORMAT = 3
HINT_FORMAT = 2
RECIPE = "go-test-c-install-linux-amd64-cgo-v1"
ACQUIRE_STEP = "Verify optional exact PR development build"
RECOVERY_TESTS = ("TestPR177D4InstalledCompletedOriginal", "TestPR178N4InstalledPartialACL")
COMPONENTS = ("image", "system", "go", "tools", "packages", "locale", "paths")
DETAIL_COMPONENTS = ("kernel", "machine", "uid", "python", "packages_compiler",
                     "packages_libc", "packages_kernel", "packages_native", "packages_other")
BUILD_PROFILES = tuple(PROFILES) + ("install-tests",)
MANIFEST = "native-build.json"
ACQUISITION = "verified-acquisition.json"
BUILD_JOB = "native-build"
BUILD_STEP = "Build exact PR development candidates"
UPLOAD_STEP = "Retain exact PR development candidates"


def require(condition, message):
    if not condition:
        raise ValueError(message)


class SharedUnavailable(ValueError):
    """A bounded, sanitized classification, not an authorization decision."""
    def __init__(self, reason, detail=""):
        self.reason = reason
        super().__init__(reason + (": " + detail if detail else ""))


class VisibilityPending(SharedUnavailable):
    pass


def check(condition, reason, detail=""):
    if not condition:
        raise SharedUnavailable(reason, detail)


def git(*args):
    return inputs.git(ROOT, *args).decode().strip()


def runtime_abi(binary):
    """Narrow, observed N3 ELF contract; no equality of runner installations."""
    env = dict(os.environ, LC_ALL="C")
    # Do not execute a binary with injected loader libraries or search paths.
    require(not any(env.get(k) for k in ("LD_PRELOAD", "LD_AUDIT", "LD_LIBRARY_PATH")),
            "custom runtime loader inputs")
    require(platform.system() == "Linux" and platform.machine() == "x86_64",
            "unsupported native runtime")
    program = subprocess.check_output(["readelf", "-lW", str(binary)], env=env, text=True, timeout=30)
    dynamic = subprocess.check_output(["readelf", "-dW", str(binary)], env=env, text=True, timeout=30)
    require(re.findall(r"Requesting program interpreter: ([^\]]+)\]", program)
            == ["/lib64/ld-linux-x86-64.so.2"], "unsupported N3 ELF interpreter")
    require(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic) == ["libc.so.6"]
            and not re.search(r"\((?:RPATH|RUNPATH|AUDIT|DEPAUDIT|FILTER|AUXILIARY)\)", dynamic),
            "unsupported N3 ELF dependencies")
    require(Path("/lib64/ld-linux-x86-64.so.2").is_file(), "missing N3 runtime loader")
    # Resolve eager relocations and actual required symbol versions on this VM.
    # This is a startup/list probe, not a native behavior test.
    listing = subprocess.check_output([str(binary.resolve()), "-test.list", "^TestPR178N3NativeDirectionGuard$"],
                                      cwd=ROOT, env=dict(env, LD_BIND_NOW="1"), text=True, timeout=30)
    require("TestPR178N3NativeDirectionGuard" in listing.splitlines(), "install guard test missing")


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
        # The producer must use the project's pinned Go version. A consumer
        # need not have the same compiler installation or C toolchain.
        pins = re.findall(r"^go (\d+\.\d+\.\d+)$", (ROOT/"go.mod").read_text(), re.M)
        require(len(pins) == 1, "missing exact Go version")
        go = "go" + pins[0]
        info = subprocess.check_output(["go", "version", "-m", str(binary)], text=True, timeout=30)
        settings = dict(line.strip().removeprefix("build\t").split("=", 1)
                        for line in info.splitlines() if line.strip().startswith("build\t") and "=" in line)
        require(info.splitlines()[0].endswith(": " + go)
                and "\tpath\tgithub.com/vanishs/boxweave/internal/install.test" in info.splitlines()
                and settings.get("GOOS") == "linux" and settings.get("GOARCH") == "amd64"
                and settings.get("CGO_ENABLED") == "1" and settings.get("GOAMD64") == "v1"
                and settings.get("-buildmode") == "exe" and settings.get("-compiler") == "gc",
                "install test toolchain/ABI mismatch")
        try:
            runtime_abi(binary)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            raise SharedUnavailable("RUNTIME_ABI") from exc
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
    run_id = int(env["GITHUB_RUN_ID"])
    require(candidate.positive(run_id), "invalid development run ID")
    require(policy.SHA.fullmatch(pr["base"]["sha"]), "missing exact PR base")
    if not producer:
        modes.describe(env.get("N2_EVIDENCE_LANE"), "pr")
    return run_id, number


def source_identity(source):
    require(policy.SHA.fullmatch(source) and inputs.clean(ROOT, source), "shared build requires clean exact checkout")
    tree = git("rev-parse", source + "^{tree}")
    require(policy.SHA.fullmatch(tree), "invalid source tree")
    return {"source": source, "tree": tree}


def consumer_diagnostics(source, env):
    # No consumer-side compiler, kernel, package or image equality condition.
    try:
        input_diagnostics(fingerprint(source, env), "consumer")
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        print("NATIVE_BUILD_INPUT_UNAVAILABLE", flush=True)
    environment_detail_diagnostics("consumer")


def fingerprint(source, env):
    require(inputs.clean(ROOT, source), "shared build requires clean exact checkout")
    tree, _ = inputs.tree_inputs(ROOT, source)
    # Preserve every original environment constraint and field. The split
    # digests identify a mismatch without publishing raw environment data.
    require(env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("RUNNER_OS") == "Linux" and env.get("RUNNER_ARCH") == "X64"
            and env.get("ImageOS") == "ubuntu24"
            and bool(re.fullmatch(r"[0-9A-Za-z._-]{1,80}", env.get("ImageVersion", ""))),
            "unsupported hosted input environment")
    detail = inputs.tool_environment_details(ROOT, env)
    groups = {"image": [env["ImageOS"], env["ImageVersion"]],
              "system": {key: detail[key] for key in ("kernel", "machine", "uid", "python")},
              **{key: detail[key] for key in ("go", "tools", "packages", "locale", "paths")}}
    return {"source": source, "tree": tree,
            "toolchain": inputs.digest({"image": groups["image"], "tools": inputs.digest(detail)}),
            "components": {key: inputs.digest(groups[key]) for key in COMPONENTS}}


def input_diagnostics(expected, role):
    # Only fixed component names and SHA-256 values are emitted.
    print("NATIVE_BUILD_INPUT=" + json.dumps({"role": role, "components": expected["components"]},
                                             sort_keys=True, separators=(",", ":")), flush=True)


def package_details(raw):
    """Advisory partition only: not a proof of a CGO dependency closure."""
    groups = {key: [] for key in DETAIL_COMPONENTS if key.startswith("packages_")}
    for row in raw.decode("utf-8", "strict").splitlines():
        name, version = row.split("\t")
        require(bool(name and version), "invalid diagnostic package row")
        name = name.split(":", 1)[0]
        if re.match(r"^(libc6(?:-|$)|libc-dev|libc-bin|libc-l10n|libc\d|locales(?:-|$))", name):
            key = "libc"
        elif re.match(r"^(gcc|g\+\+|cpp|binutils|libgcc|libstdc\+\+|libgomp|libatomic|libasan|libubsan|libtsan|liblsan|libquadmath|libmpc|libmpfr|libgmp|make$|pkgconf|pkg-config|clang|llvm)", name):
            key = "compiler"
        elif name.startswith(("linux-", "linux")):
            key = "kernel"
        elif re.match(r"^(incus|lxc|nftables|libnft|libmnl|iptables|iproute2|conntrack|dnsmasq|util-linux|mount|systemd|libseccomp|libcap|libbpf|apparmor)", name):
            key = "native"
        else:
            key = "other"
        groups["packages_"+key].append(row)
    return {key: inputs.digest(sorted(rows)) for key, rows in groups.items()}


def environment_detail_diagnostics(role):
    # Best-effort second observation; never change the manifest or acceptance.
    # The producer records its build inputs; consumer differences are diagnostic.
    try:
        packages = inputs.command(ROOT, "dpkg-query", "-W", "-f=${binary:Package}\t${Version}\n")
        values = {"kernel": inputs.digest(platform.release()),
                  "machine": inputs.digest(platform.machine()),
                  "uid": inputs.digest(os.geteuid()),
                  "python": inputs.digest(platform.python_version()),
                  **package_details(packages)}
        print("NATIVE_BUILD_ENV_DETAIL=" + json.dumps({"role": role, "components": values},
              sort_keys=True, separators=(",", ":")), flush=True)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
        print("NATIVE_BUILD_ENV_DETAIL_UNAVAILABLE", flush=True)


def hint_record(expected, run_id, pr, base):
    return {"format": HINT_FORMAT, "recipe": RECIPE, **expected, "run_id": run_id, "pr": pr,
            "base": base, "attempt": 1}


def check_hint(raw, expected, run_id, pr, base):
    # Untrusted negative-only hint. It may refuse sharing; it can never grant
    # trust, replace the archive/manifest or bypass original job binding.
    check(bool(raw), "PREFILTER_UNAVAILABLE")
    check(isinstance(raw, str) and len(raw) <= 4096, "PREFILTER_INVALID")
    try:
        hint = load_json(raw.encode("utf-8"))
    except (ValueError, TypeError, UnicodeError):
        raise SharedUnavailable("PREFILTER_INVALID") from None
    wanted = hint_record(expected, run_id, pr, base)
    check(isinstance(hint, dict) and set(hint) == set(wanted) | {"toolchain", "components"}, "PREFILTER_INVALID")
    check(all(type(hint[k]) is int for k in ("format", "run_id", "pr", "attempt"))
          and all(isinstance(hint[k], str) and policy.SHA.fullmatch(hint[k])
                  for k in ("source", "tree", "base"))
          and isinstance(hint["toolchain"], str) and policy.DIGEST.fullmatch(hint["toolchain"])
          and isinstance(hint["components"], dict) and set(hint["components"]) == set(COMPONENTS)
          and all(isinstance(v, str) and policy.DIGEST.fullmatch(v)
                  for v in hint["components"].values()), "PREFILTER_INVALID")
    check(all(hint[k] == wanted[k] for k in wanted if k not in ("toolchain", "components")),
          "PREFILTER_IDENTITY")
    # The fingerprint describes the producer, not a cache key for a second
    # compilation on the consumer. Require it to agree with the archive.
    return {k: hint[k] for k in ("source", "tree", "toolchain", "components")}


def base_sha(env):
    return load_json(Path(env["GITHUB_EVENT_PATH"]).read_bytes())["pull_request"]["base"]["sha"]


def current_lane_name(lane):
    modes.describe(lane, "pr")
    if lane in dag.UNMAPPED_N2 | dag.PR_ONLY_N2:
        return "n2-independent / installed-lifecycle (" + lane + ")"
    return dag.dag_job_name(lane)


def shared_run(run, source, pr, run_id, base):
    # Aggregate status may be queued while matrix jobs are executing. It
    # never proves an executing consumer. For this optional dev route only,
    # require the independent actual lane witness in shared_binding below.
    check(run.get("id") == run_id, "RUN_IDENTITY", "run_id")
    check(type(run.get("run_attempt")) is int and run["run_attempt"] == 1, "RUN_IDENTITY", "attempt")
    check(run.get("head_sha") == source, "RUN_IDENTITY", "source")
    check(run.get("event") == "pull_request", "RUN_IDENTITY", "event")
    check(run.get("path") == ".github/workflows/" + dag.DAG
          and candidate.positive(run.get("workflow_id")), "RUN_IDENTITY", "workflow")
    check(all(run.get(key, {}).get("id") == candidate.REPO_ID
              and run.get(key, {}).get("full_name") == dag.REPO
              for key in ("repository", "head_repository")), "RUN_IDENTITY", "repository")
    status = run.get("status")
    status_detail = status if status in ("queued", "in_progress", "completed", "requested", "waiting",
                                        "pending", "cancelled") else "unrecognized"
    check(run.get("conclusion") is None and status in ("in_progress", "queued"),
          "RUN_NOT_ACTIVE", status_detail)
    associations = run.get("pull_requests")
    if associations == []:
        raise VisibilityPending("PR_ASSOCIATION_PENDING")
    check(isinstance(associations, list), "PR_ASSOCIATION")
    matches = [p for p in associations if p.get("number") == pr]
    check(len(matches) == 1, "PR_ASSOCIATION")
    p = matches[0]
    check(p["head"]["sha"] == source, "PR_ASSOCIATION", "head")
    check(p["base"]["sha"] == base and p["base"]["ref"] == "v1", "PR_ASSOCIATION", "base")
    check(p["head"]["repo"]["id"] == candidate.REPO_ID
          and p["base"]["repo"]["id"] == candidate.REPO_ID, "PR_ASSOCIATION", "repository")
    return run


def shared_binding(api, prefix, source, pr, run_id, base, lane):
    # At most two short retries on missing exact active-job visibility.
    # Never retry foreign/stale identity, failed producer, authorization,
    # terminal run or archive validation. No new effects.
    name = current_lane_name(lane)
    for attempt in range(3):
        try:
            run = shared_run(api.get(prefix), source, pr, run_id, base)
            jobs = fetch.inventory(api, prefix+"/attempts/1/jobs?per_page=100", "jobs")
            check(len({j["id"] for j in jobs}) == len(jobs), "JOB_INVENTORY")
            producer = [j for j in jobs if j.get("name") == BUILD_JOB]
            consumer = [j for j in jobs if j.get("name") == name]
            if not producer or not consumer:
                raise VisibilityPending("JOB_VISIBILITY_PENDING")
            check(len(producer) == len(consumer) == 1, "JOB_INVENTORY")
            job, current = producer[0], consumer[0]
            for row in (job, current):
                check(candidate.positive(row.get("id")) and row.get("run_id") == run_id
                      and row.get("run_attempt") == 1 and row.get("head_sha") == source,
                      "JOB_IDENTITY")
            check(job["status"] == "completed" and job["conclusion"] == "success",
                  "PRODUCER_NOT_SUCCESS")
            for step in (BUILD_STEP, UPLOAD_STEP):
                check(sum(s.get("name") == step and s.get("status") == "completed"
                          and s.get("conclusion") == "success" for s in job.get("steps", [])) == 1,
                      "PRODUCER_STEP_NOT_SUCCESS")
            if current["status"] in ("queued", "pending", "waiting"):
                raise VisibilityPending("CONSUMER_VISIBILITY_PENDING")
            check(current["status"] == "in_progress" and current["conclusion"] is None
                  and candidate.timestamp(job["completed_at"]) <= candidate.timestamp(current["started_at"]),
                  "CONSUMER_NOT_ACTIVE")
            # The workflow's local context also binds this exact lane, and
            # only its verified successful dependency can supply the archive.
            if run["status"] == "queued":
                print("NATIVE_BUILD_RUN_STATUS=QUEUED_WITH_ACTIVE_LANE", flush=True)
            return run, job, current
        except VisibilityPending as exc:
            if attempt == 2:
                raise
            print("NATIVE_BUILD_VISIBILITY_RETRY=" + exc.reason, flush=True)
            time.sleep(2 * (attempt + 1))
    raise AssertionError("bounded visibility loop")


def file_record(binary):
    return {"sha256": candidate.file_hash(binary, candidate.MAX_BINARY), "size": binary.stat().st_size}


def bundle(source, directory, env):
    run_id, pr = context(env, source, producer=True)
    expected = fingerprint(source, env)
    input_diagnostics(expected, "producer")
    environment_detail_diagnostics("producer")
    directory.mkdir(mode=0o700)
    for name, profile in FILES.items():
        build(profile, source, directory/name, directory.parent)
    require(fingerprint(source, env) == expected, "shared build inputs changed")
    records = {name: file_record(directory/name) for name in FILES}
    (directory/MANIFEST).write_text(json.dumps({"format": FORMAT, "recipe": RECIPE, **expected, "run_id": run_id, "pr": pr,
                                               "attempt": 1, "files": records}, sort_keys=True))
    # Job output is forwarded only if both the build and upload succeed.
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write("hint=" + json.dumps(hint_record(expected, run_id, pr, base_sha(env)),
                                       sort_keys=True, separators=(",", ":")) + "\n")


def verify_bundle(directory, expected, run_id, pr, temp_root):
    record = load_json((directory/MANIFEST).read_bytes())
    actual = {name: file_record(directory/name) for name in FILES}
    wanted = {"format": FORMAT, "recipe": RECIPE, **expected, "run_id": run_id, "pr": pr, "attempt": 1, "files": actual}
    # This compares the verified producer declaration to the archive, not
    # the consumer installation. Any mismatch means the supplied artifact
    # cannot be used, even if its runtime would be compatible.
    check(record == wanted, "MANIFEST_MISMATCH")
    for name, profile in FILES.items():
        (directory/name).chmod(0o700)
        validate(directory/name, profile, expected["source"], temp_root)


def acquire(api, source, directory, env):
    started = time.monotonic()
    run_id, pr = context(env, source)
    source_key = source_identity(source)
    producer = check_hint(env.get("NATIVE_BUILD_HINT"), source_key, run_id, pr, base_sha(env))
    consumer_diagnostics(source, env)
    prefix = "actions/runs/" + fetch.positive_id(run_id)
    args = (api, prefix, source, pr, run_id, base_sha(env), env["N2_EVIDENCE_LANE"])
    run, job, consumer = shared_binding(*args)
    artifacts = fetch.inventory(api, prefix+"/artifacts?per_page=100", "artifacts")
    matches = [a for a in artifacts if a.get("name") == ARTIFACT]
    check(len(matches) == 1, "ARTIFACT_UNAVAILABLE")
    meta = api.get("actions/artifacts/"+fetch.positive_id(matches[0]["id"]))
    check(all(meta.get(k) == matches[0].get(k) for k in
              ("id","name","digest","size_in_bytes","created_at","expires_at","expired","workflow_run")),
          "ARTIFACT_METADATA_DRIFT")
    identity = candidate.archive_identity(meta, run, 1, job, source, datetime.now(timezone.utc))
    with tempfile.TemporaryDirectory(prefix="native-build-read-", dir=directory.parent) as tmp:
        tmp = Path(tmp)
        archive = tmp/"original.zip"
        api.archive(identity["artifact_id"], archive)
        fetch.extract_verified(archive, identity, tmp/"verified", "unused",
                               names={**{name: candidate.MAX_BINARY for name in FILES}, MANIFEST: 65536})
        verify_bundle(tmp/"verified", producer, run_id, pr, tmp)
        final, final_job, final_consumer = shared_binding(*args)
        from ci_job_history import execution_signature
        check(final["workflow_id"] == run["workflow_id"]
              and final_job["id"] == job["id"] and final_job.get("created_at") == job.get("created_at")
              and execution_signature(final_job) == execution_signature(job)
              and final_consumer["id"] == consumer["id"], "ORIGINAL_BINDING_DRIFT")
        check(source_identity(source) == source_key, "CONSUMER_INPUT_DRIFT")
        require(not directory.exists(), "native build destination already exists")
        receipt = {**identity, "producer_hint": hint_record(producer, run_id, pr, base_sha(env)),
                   "manifest_sha256": candidate.file_hash(tmp/"verified"/MANIFEST, 65536),
                   "consumer_job_id": consumer["id"], "lane": env["N2_EVIDENCE_LANE"]}
        (tmp/"verified"/ACQUISITION).write_text(json.dumps(receipt, sort_keys=True))
        (tmp/"verified").rename(directory)
    print("NATIVE_BUILD_SHARED=VERIFIED", "artifact_id="+str(identity["artifact_id"]),
          "bytes="+str(identity["archive_size"]), "elapsed_s=%.3f" % (time.monotonic()-started), flush=True)


def verify_acquisition(directory, source, env, temp_root):
    run_id, pr = context(env, source)
    identity = load_json((directory/ACQUISITION).read_bytes())
    require(identity.get("run_id") == run_id and identity.get("attempt") == 1
            and identity.get("source") == source and identity.get("name") == ARTIFACT
            and candidate.positive(identity.get("job_id")) and candidate.positive(identity.get("artifact_id"))
            and candidate.positive(identity.get("consumer_job_id"))
            and identity.get("lane") == env["N2_EVIDENCE_LANE"]
            and policy.DIGEST.fullmatch(identity.get("archive_sha256", "")),
            "missing exact runner-local verified acquisition")
    check(identity.get("manifest_sha256") == candidate.file_hash(directory/MANIFEST, 65536),
          "MANIFEST_MISMATCH")
    producer = check_hint(json.dumps(identity["producer_hint"]), source_identity(source),
                          run_id, pr, base_sha(env))
    verify_bundle(directory, producer, run_id, pr, temp_root)


def verify_recovery_acquisition(directory, source, env, temp_root):
    """Reuse the same exact install test package only in the original PR
    scoped lane. D4/N4 must still execute all their local installed
    recovery effects and assertions. Never reuse an observed test result.
    """
    require(env.get("N2_EVIDENCE_LANE") == "scoped"
            and env.get("N2_DEVELOPMENT", "0") == "0",
            "installed recovery reuse is scoped PR only")
    # This repeats the same-run acquisition, source, manifest, bytes, Go
    # metadata and actual loader verification after all preceding native
    # work. No second download and no weaker provenance check.
    verify_acquisition(directory, source, env, temp_root)
    binary = directory / "install-tests"
    listing = subprocess.check_output(
        [str(binary.resolve(strict=True)), "-test.list", "^(" + "|".join(RECOVERY_TESTS) + ")$"],
        cwd=ROOT, env=dict(os.environ, LC_ALL="C", LD_BIND_NOW="1"),
        text=True, timeout=30)
    require(all(listing.splitlines().count(name) == 1 for name in RECOVERY_TESTS),
            "installed recovery test entrypoint missing")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("build", "bundle", "acquire", "verify", "verify-recovery"))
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
        elif a.command == "verify":
            verify_acquisition(a.path, a.source, os.environ, a.temp_root)
        else:
            verify_recovery_acquisition(a.path, a.source, os.environ, a.temp_root)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        if a.command in ("acquire", "verify", "verify-recovery"):
            prefix = {"acquire": "NATIVE_BUILD_SHARED", "verify": "NATIVE_BUILD_SHARED_RECHECK",
                      "verify-recovery": "NATIVE_BUILD_RECOVERY_RECHECK"}[a.command]
            reason = exc.reason if isinstance(exc, SharedUnavailable) else "VALIDATION_OR_READ_UNAVAILABLE"
            print(prefix + "=FALLBACK reason=" + reason, flush=True)
            if isinstance(exc, SharedUnavailable):
                raise SystemExit(str(exc)) from None
            raise SystemExit("shared build validation/read unavailable") from None
        raise SystemExit(str(exc))


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    main()
