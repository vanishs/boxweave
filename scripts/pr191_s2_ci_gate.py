"""Read-only exact-head S2 CI provenance gate for PR and controlled RC.
The existing native producer jobs retain all their original assertions.
This module does not dispatch, rerun, modify or approve a native effect.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from pr191_s2_witness_map import evaluate_receipts, load_map
from pr191_n2_evidence_identity import evaluate as n2_identity

REPO = "vanishs/boxweave"
N2 = "v1-n2-installed-lifecycle.yml"
S25 = "v1-pr191-s25-scoped.yml"
RELEASE = "v1-release.yml"
DAG = "v1-s2-native.yml"
PR_ONLY_N2 = {"scoped-pr211-local", "scoped-pr211-mcp", "scoped-pr211-automatic", "scoped-unknown-lab"}
CRITICAL_N2 = {"scoped", "scoped-s2-native"}
UNMAPPED_N2 = {"scoped-retirement", "scoped-offline-empty", "scoped-offline-settled",
               "scoped-offline-original", "scoped-update-ack", "scoped-update-ack-receipt", "scoped-noquota"}
RC_REF = re.compile(r"refs/heads/release/(v1\.[0-9]+\.[0-9]+-rc\.[1-9][0-9]*)")


def records(payload, key):
    values = payload[key]
    if not isinstance(values, list) or payload["total_count"] != len(values):
        raise ValueError("incomplete GitHub API page: " + key)
    return values


def api(path):
    from ci_read_metrics import GLOBAL
    with GLOBAL.logical("legacy-gh","authenticated"):
        GLOBAL.add("legacy-gh","authenticated","commands")
        result = subprocess.check_output(["gh", "api", "repos/" + REPO + "/" + path],
                                         text=True, timeout=60)
        return json.loads(result)


def select_run(payload, workflow, source, pr):
    matches = []
    mismatched_heads = set()
    for r in records(payload, "workflow_runs"):
        if (r["head_sha"] != source or r["event"] != "pull_request" or
                r["path"] != ".github/workflows/" + workflow or
                r["repository"]["full_name"] != REPO or r["head_repository"]["full_name"] != REPO or
                r["head_repository"]["id"] != r["repository"]["id"]):
            continue
        associations = [p for p in r["pull_requests"]
                        if p["number"] == pr and p["base"]["ref"] == "v1" and
                        p["head"]["repo"]["id"] == r["repository"]["id"] and
                        p["base"]["repo"]["id"] == r["repository"]["id"]]
        if any(p["head"]["sha"] == source for p in associations):
            matches.append(r)
        else:
            mismatched_heads.update(p["head"]["sha"] for p in associations
                                    if re.fullmatch(r"[a-f0-9]{40}", p["head"]["sha"]))
    if len(matches) > 1:
        raise ValueError("ambiguous exact-source CI runs: " + workflow)
    if not matches and mismatched_heads:
        # GitHub can report the live PR head in old run associations. Do not
        # substitute that head or spend the full budget on a known mismatch.
        raise ValueError("exact producer PR association head mismatch: " + workflow +
                         " expected=" + source + " observed=" + ",".join(sorted(mismatched_heads)))
    return matches[0] if matches else None


def checked_lane(run, jobs, artifacts, lane, source, identity_only=False, *, dag=False):
    release_s25 = lane == "s25" and run["path"] == ".github/workflows/" + RELEASE
    job_name = ("v1-prerelease-nested-S2.5-isolated-runner" if release_s25 else
                "s25-scoped-nested-startup-and-lifecycle") if lane == "s25" else "installed-lifecycle (" + lane + ")"
    if dag:
        job_name = dag_job_name(lane)
    j = [x for x in records(jobs, "jobs") if x["name"] == job_name]
    if len(j) != 1 or j[0]["status"] != "completed" or j[0]["conclusion"] != "success" or j[0]["run_id"] != run["id"]:
        raise ValueError("missing/failed exact native job: " + lane)
    required = ["Retain sanitized lane locator"]
    if identity_only:
        if lane not in UNMAPPED_N2 or run["event"] != "push":
            raise ValueError("release-only unmapped identity required")
        required = ["Retain sanitized release-only N2 candidate identity"]
    elif lane != "s25":
        required.append("Index mapped lane only after all original lane checks")
    elif release_s25:
        required.extend(("Require the exact protected v1 HEAD before touching a disposable VM",
                         "Real nested independent Agent/Incus verifier"))
    if dag:
        if lane == "s25":
            required.extend(("Validate isolated LAB scripts and independent verifier",
                             "Exact-source native L0 -> MCP L1 -> MCP L2, two Agents and independent verification"))
        else:
            required.extend(("Exact-head native bootstrap, Scoped install, recovery and retirement",
                             "Require original installed lane assertions"))
    for step in required:
        if len([x for x in j[0]["steps"] if x["name"] == step and
                x["status"] == "completed" and x["conclusion"] == "success"]) != 1:
            raise ValueError("missing successful evidence step: " + lane)
    name = ("pr191-n2-identity-" if identity_only else "pr191-s2-") + lane + "-attempt-" + str(run["run_attempt"])
    a = [x for x in records(artifacts, "artifacts") if x["name"] == name]
    if len(a) != 1 or a[0]["expired"] or not 0 < a[0]["size_in_bytes"] <= 65536:
        raise ValueError("missing/expired/oversized lane artifact: " + lane)
    meta = a[0]["workflow_run"]
    if (meta["id"] != run["id"] or meta["head_sha"] != source or
            meta["repository_id"] != run["repository"]["id"] or
            meta["head_repository_id"] != run["repository"]["id"]):
        raise ValueError("artifact provenance mismatch: " + lane)
    loc = {"lane": lane, "run_id": run["id"], "attempt": run["run_attempt"],
           "job_id": j[0]["id"], "artifact_id": a[0]["id"], "artifact_name": name}
    if dag:
        loc["route"] = "SAME_RUN_PR_DAG"
    return loc


def pr_inventory(path, key):
    """Use the common exact counted inventory, including a second multi-page scan."""
    from release_plan import counted_pages
    prefix = path + ("&" if "?" in path else "?") + "per_page=100"
    def read(page):
        if page > 10:
            raise ValueError("legacy inventory exceeds observation bound")
        return api(prefix if page == 1 else prefix + "&page=" + str(page))
    rows = counted_pages(read, key)
    return {key: rows, "total_count": len(rows)}


def pr_lane_locations(run, lanes, source):
    """Use only original successful mapped jobs, not unrelated N2 lanes.

    A partial rerun may have only one job in its latest attempt. Once the
    producer has settled, use the most recent actual execution of each lane
    (never an earlier success if a later execution failed). Keep the original
    job attempt and artifact name in the receipt. During a rerun, wait for its
    terminal inventory rather than risk adopting a not-yet-scheduled old job.
    Release acceptance retains the separate strict all-lane/current-attempt gate.
    """
    if run is None:
        return {}, ["producer-not-created"]
    attempt = run["run_attempt"]
    if type(attempt) is not int or attempt <= 0:
        raise ValueError("invalid producer attempt")
    if attempt > 1 and run["status"] != "completed":
        return {}, [f"run-{run['id']}-attempt-{attempt}-pending"]
    path = "actions/runs/" + str(run["id"])
    jobs = pr_inventory(path + "/jobs?filter=all", "jobs")
    names = {("s25-scoped-nested-startup-and-lifecycle" if lane == "s25"
              else "installed-lifecycle (" + lane + ")") for lane in lanes}
    actual = [job for job in records(jobs, "jobs") if job["name"] in names]
    from ci_job_history import original_jobs, positive
    if any(not positive(job.get("run_attempt")) or job["run_attempt"] > attempt
           or job.get("run_id") != run["id"] or job.get("head_sha") != source
           for job in actual):
        raise ValueError("invalid exact PR job attempt or source")
    actual, _ = original_jobs(actual)
    artifacts = None
    metadata, pending = {}, []
    for lane in lanes:
        name = ("s25-scoped-nested-startup-and-lifecycle" if lane == "s25"
                else "installed-lifecycle (" + lane + ")")
        matches = [j for j in actual if j["name"] == name]
        attempts = {}
        for job in matches:
            a = job.get("run_attempt")
            if (type(a) is not int or not 1 <= a <= attempt or a in attempts or
                    job["run_id"] != run["id"] or job.get("head_sha") != source):
                raise ValueError("invalid exact PR job attempt: " + lane)
            attempts[a] = job
        if not attempts:
            if run["status"] == "completed":
                raise ValueError("missing exact PR native job: " + lane)
            pending.append(lane)
            continue
        a = max(attempts)
        job = attempts[a]
        if job["status"] != "completed":
            if run["status"] == "completed":
                raise ValueError("nonterminal job in completed producer: " + lane)
            pending.append(lane)
            continue
        if job["conclusion"] != "success":
            raise ValueError("failed exact PR native job: " + lane +
                             f" run={run['id']} attempt={a} conclusion={job['conclusion']}")
        if artifacts is None:
            artifacts = pr_inventory(path + "/artifacts", "artifacts")
        artifact_name = "pr191-s2-" + lane + "-attempt-" + str(a)
        if (run["status"] != "completed" and
                not any(x["name"] == artifact_name for x in records(artifacts, "artifacts"))):
            pending.append(lane + ":artifact")
            continue
        metadata[lane] = checked_lane({**run, "run_attempt": a},
                                      {"jobs": [job], "total_count": 1}, artifacts,
                                      lane, source)
    return metadata, pending


def observe_pr_lanes(source, pr, lanes, budget=75 * 60):
    deadline = time.monotonic() + budget
    last = None
    while True:
        metadata, pending, status = {}, [], []
        for workflow in (N2, S25):
            selected = [lane for lane in lanes if (lane == "s25") == (workflow == S25)]
            if not selected:
                continue
            run = select_run(pr_inventory("actions/workflows/" + workflow +
                                 "/runs?event=pull_request&head_sha=" + source, "workflow_runs"),
                             workflow, source, pr)
            locations, missing = pr_lane_locations(run, selected, source)
            metadata.update(locations)
            pending.extend(missing)
            status.append(workflow + ":" + (f"{run['id']}/{run['run_attempt']}:{run['status']}"
                                             if run else "not-created"))
        state = (tuple(status), tuple(pending), len(metadata))
        if state != last:
            print("S2_PR_WAIT", " ".join(status), f"ready={len(metadata)}/{len(lanes)}",
                  "pending=" + ",".join(pending), flush=True)
            last = state
        if not pending:
            if set(metadata) != set(lanes):
                raise ValueError("incomplete mapped PR lanes")
            return metadata
        if time.monotonic() >= deadline:
            raise ValueError("exact mapped producer lanes not completed within observation budget: " +
                             ",".join(pending))
        time.sleep(min(30, max(0, deadline - time.monotonic())))


def bind_receipt(receipt, location, event_sha, release_ref=None, pr=None):
    ci = receipt["ci"]
    if (receipt["report"]["lane"] != location["lane"] or
            ci["repository"] != REPO or ci["event"] != ("push" if release_ref else "pull_request") or
            ci["event_sha"] != event_sha or ci["run_id"] != location["run_id"] or
            ci["run_attempt"] != location["attempt"]):
        raise ValueError("receipt/original CI mismatch")
    if release_ref:
        workflow = RELEASE if location["lane"] == "s25" else N2
        job = "native-s25-gate" if location["lane"] == "s25" else "installed-lifecycle"
        if (ci["workflow_ref"] != REPO + "/.github/workflows/" + workflow + "@" + release_ref or
                ci["job"] != job or receipt["report"]["source"] != event_sha):
            raise ValueError("release receipt workflow/ref/job mismatch")
    else:
        workflow = DAG if location.get("route") == "SAME_RUN_PR_DAG" else (S25 if location["lane"] == "s25" else N2)
        job = "s25-bridgehead-lab" if location["lane"] == "s25" else "installed-lifecycle"
        if (type(pr) is not int or pr <= 0 or
                ci.get("workflow_ref") != REPO + "/.github/workflows/" + workflow + "@refs/pull/" + str(pr) + "/merge" or
                ci.get("job") != job):
            raise ValueError("PR receipt workflow/ref/job mismatch")


def release_context(env, source, workflows):
    ref = env.get("GITHUB_REF", "")
    match = RC_REF.fullmatch(ref)
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("RUNNER_ENVIRONMENT") != "github-hosted" or
            env.get("GITHUB_REPOSITORY") != REPO or env.get("GITHUB_EVENT_NAME") != "push" or
            not match or not re.fullmatch(r"[0-9a-f]{40}", source) or env.get("GITHUB_SHA") != source or
            env.get("GITHUB_WORKFLOW_REF") not in {
                REPO + "/.github/workflows/" + w + "@" + ref for w in workflows}):
        raise ValueError("exact same-repository release push context required")
    tag = match[1]
    if tag[1:].split("-rc.")[0] != Path("VERSION").read_text().strip():
        raise ValueError("release branch and source VERSION mismatch")
    return ref, tag


def release_identity_receipt(raw, lane, source, env):
    release_context(env, source, (N2,))
    if lane not in UNMAPPED_N2 or env.get("GITHUB_JOB") != "installed-lifecycle":
        raise ValueError("exact unmapped release N2 identity required")
    if [line for line in raw.decode("utf-8", "strict").splitlines()
            if line.startswith("N2_EVIDENCE_LANE=")] != ["N2_EVIDENCE_LANE=" + lane]:
        raise ValueError("N2 lane identity mismatch")
    def number(key):
        value = env.get(key, "")
        if not re.fullmatch(r"[1-9][0-9]{0,19}", value):
            raise ValueError("invalid " + key)
        return int(value)
    return {"schema": 1, "kind": "N2_RELEASE_IDENTITY_ONLY",
            "report": {"lane": lane, **n2_identity(raw, source)},
            "ci": {"repository": REPO, "workflow_ref": env["GITHUB_WORKFLOW_REF"],
                   "job": env["GITHUB_JOB"], "event": "push", "event_sha": source,
                   "run_id": number("GITHUB_RUN_ID"), "run_attempt": number("GITHUB_RUN_ATTEMPT")}}


def check_release_identity(receipt, location, source, ref, digest):
    bind_receipt(receipt, location, source, ref)
    report = receipt["report"]
    if (set(receipt) != {"schema", "kind", "report", "ci"} or receipt["schema"] != 1 or
            receipt["kind"] != "N2_RELEASE_IDENTITY_ONLY" or report["lane"] not in UNMAPPED_N2 or
            set(report) != {"lane", "source", "candidate_sha256", "transcript_sha256"} or
            report["candidate_sha256"] != digest or
            not re.fullmatch(r"[0-9a-f]{64}", report["transcript_sha256"])):
        raise ValueError("unmapped N2 release identity mismatch")


def select_release_run(payload, workflow, source, ref, run_id=None, attempt=None):
    matches = [r for r in records(payload, "workflow_runs")
               if r["head_sha"] == source and r["event"] == "push" and
               r["head_branch"] == ref.removeprefix("refs/heads/") and
               r["path"] == ".github/workflows/" + workflow and
               r["repository"]["full_name"] == REPO and r["head_repository"]["full_name"] == REPO and
               r["repository"]["id"] == r["head_repository"]["id"] and
               (run_id is None or r["id"] == run_id and r["run_attempt"] == attempt)]
    if len(matches) > 1:
        raise ValueError("ambiguous exact release CI runs: " + workflow)
    return matches[0] if matches else None


def require_release_n2(run, jobs):
    # The 22 mapped N2 lanes plus the seven independent installed gates.
    lanes = {lane for row in load_map() for lane in row["requires"]} - {"s25"}
    lanes |= UNMAPPED_N2
    expected = {"installed-lifecycle (" + lane + ")" for lane in lanes}
    actual = records(jobs, "jobs")
    if (len(expected) != 29 or run["status"] != "completed" or run["conclusion"] != "success" or
            len(actual) != len(expected) or {j["name"] for j in actual} != expected or
            any(j["run_id"] != run["id"] or j["status"] != "completed" or
                j["conclusion"] != "success" for j in actual)):
        raise ValueError("release requires every retained N2 lane")
    for j in actual:
        for step in ("Require the exact protected v1 HEAD for a controlled RC producer",
                     "Require original installed lane assertions"):
            if len([x for x in j["steps"] if x["name"] == step and
                    x["status"] == "completed" and x["conclusion"] == "success"]) != 1:
                raise ValueError("release N2 missing successful required step: " + j["name"])


def checked_release_manifest(run, jobs, artifacts, source):
    j = [x for x in records(jobs, "jobs") if x["name"] == "v1-exact-source-two-arch-manifest"]
    if len(j) != 1 or j[0]["run_id"] != run["id"] or j[0]["status"] != "completed" or j[0]["conclusion"] != "success":
        raise ValueError("missing successful current-attempt candidate manifest job")
    if len([x for x in j[0]["steps"] if x["name"] == "Make and self-verify exact candidate manifest"
            and x["status"] == "completed" and x["conclusion"] == "success"]) != 1:
        raise ValueError("missing manifest verification step")
    a = [x for x in records(artifacts, "artifacts") if x["name"] == "v1-release-candidate-manifest"]
    if len(a) != 1 or a[0]["expired"] or not 0 < a[0]["size_in_bytes"] <= 300 * 1024 * 1024:
        raise ValueError("missing/expired/oversized manifest artifact")
    meta = a[0]["workflow_run"]
    if (meta["id"] != run["id"] or meta["head_sha"] != source or
            meta["repository_id"] != run["repository"]["id"] or
            meta["head_repository_id"] != run["repository"]["id"]):
        raise ValueError("release manifest artifact provenance mismatch")
    return {"job_id": j[0]["id"], "artifact_id": a[0]["id"], "run_id": run["id"],
            "attempt": run["run_attempt"]}


def release_candidate_digest(directory, tag, source):
    manifest = json.loads((directory / "release.json").read_text())
    name = "boxweave-" + tag + "-linux-amd64"
    asset = manifest["assets"][name]
    path = directory / name
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 100 * 1024 * 1024:
        raise ValueError("invalid release asset file")
    data = path.read_bytes()
    from v1_release_manifest import validate_elf
    validate_elf(data, "amd64")
    digest = hashlib.sha256(data).hexdigest()
    if (manifest["source"] != source or manifest["tag"] != tag or manifest["version"] != tag[1:] or
            manifest["platform"] != "linux" or manifest["cgo_enabled"] is not True or
            asset["goarch"] != "amd64" or asset["size"] != len(data) or asset["sha256"] != digest):
        raise ValueError("release amd64 asset identity mismatch")
    return digest


def require_release_digests(receipts, digest):
    if any(r["report"]["candidate_sha256"] != digest for r in receipts):
        raise ValueError("native candidate differs from exact release amd64 asset")


def release_main(directory):
    source = os.environ["GITHUB_SHA"]
    ref, tag = release_context(os.environ, source, (RELEASE,))
    if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != source:
        raise ValueError("checkout source mismatch")
    run_id, attempt = (int(os.environ[k]) for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"))
    if run_id <= 0 or attempt <= 0 or os.environ.get("GITHUB_JOB") != "native-s2-gate":
        raise ValueError("exact release consumer job required")
    if api("git/ref/heads/v1")["object"]["sha"] != source:
        raise ValueError("release must still match protected v1 HEAD")
    digest = release_candidate_digest(directory, tag, source)
    # Same release run: S25 and manifest jobs are dependencies, not the whole
    # run (waiting for ourselves to finish would deadlock).
    own = select_release_run({"total_count": 1, "workflow_runs": [
        api("actions/runs/" + str(run_id))]}, RELEASE, source, ref, run_id, attempt)
    if own is None:
        raise ValueError("release consumer run identity mismatch")
    deadline = time.monotonic() + 35 * 60
    while True:
        n2 = select_release_run(api("actions/workflows/" + N2 + "/runs?event=push&head_sha=" +
                                    source + "&per_page=100"), N2, source, ref)
        if n2 and n2["status"] == "completed":
            break
        if time.monotonic() >= deadline:
            raise ValueError("exact release N2 not completed within observation budget")
        time.sleep(30)
    lanes = sorted({lane for row in load_map() for lane in row["requires"]})
    metadata = {}
    extra = {}
    for run, is_s25 in ((n2, False), (own, True)):
        path = "actions/runs/" + str(run["id"])
        jobs = api(path + "/attempts/" + str(run["run_attempt"]) + "/jobs?per_page=100")
        artifacts = api(path + "/artifacts?per_page=100")
        if not is_s25:
            require_release_n2(run, jobs)
            for lane in sorted(UNMAPPED_N2):
                extra[lane] = checked_lane(run, jobs, artifacts, lane, source, identity_only=True)
        else:
            manifest_location = checked_release_manifest(run, jobs, artifacts, source)
        for lane in lanes:
            if (lane == "s25") == is_s25:
                metadata[lane] = checked_lane(run, jobs, artifacts, lane, source)
    report, receipts = collect_receipts(metadata, lanes, source, source, release_ref=ref)
    require_release_digests(receipts, digest)
    all_locations = list(metadata.values()) + list(extra.values())
    if len(all_locations) != 30 or any(len({m[key] for m in all_locations}) != 30
                                        for key in ("job_id", "artifact_id")):
        raise ValueError("incomplete or reused release native identities")
    with tempfile.TemporaryDirectory(prefix="pr191-rc-n2-") as root:
        for lane, loc in sorted(extra.items()):
            receipt = download_receipt(loc, Path(root) / lane, "pr191-n2-identity.json")
            check_release_identity(receipt, loc, source, ref, digest)
            receipts.append(receipt)
    if len({r["report"]["transcript_sha256"] for r in receipts}) != 30:
        raise ValueError("reused release transcript")
    print(json.dumps({"source": source, "release_ref": ref, "candidate_sha256": digest,
                      "jobs": [metadata[lane] for lane in lanes],
                      "manifest": manifest_location,
                      "additional_n2": [extra[lane] for lane in sorted(extra)],
                      "mapped_markers": report["original_marker_rows"],
                      "scope": "EXACT_RC_CI_S2_CROSSWALK",
                      "public_wan": report["public_wan"]}, sort_keys=True))
    print("P2_R4_SCOPED_RELEASE_S2_EXACT_CI_CROSSWALK=PASS")


def download_receipt(loc, directory, expected):
    directory.mkdir()
    from ci_read_metrics import GLOBAL
    with GLOBAL.logical("legacy-gh","authenticated"):
        GLOBAL.add("legacy-gh","authenticated","commands")
        subprocess.run(["gh", "run", "download", str(loc["run_id"]),
                        "--repo", REPO, "--name", loc["artifact_name"],
                        "--dir", str(directory)], check=True, timeout=90)
    files = list(directory.rglob("*"))
    if (len(files) != 1 or files[0].name != expected or files[0].is_symlink() or
            not files[0].is_file() or files[0].stat().st_size > 8192):
        raise ValueError("unexpected lane receipt contents")
    return json.loads(files[0].read_text())


def collect_receipts(metadata, lanes, source, event_sha, release_ref=None, pr=None, *, reader=None):
    if set(metadata) != set(lanes):
        raise ValueError("incomplete required native lane inventory")
    if len({m["job_id"] for m in metadata.values()}) != len(lanes) or len({
            m["artifact_id"] for m in metadata.values()}) != len(lanes):
        raise ValueError("reused native job or artifact")
    receipts = []
    with tempfile.TemporaryDirectory(prefix="pr191-s2-ci-") as root:
        for lane in lanes:
            loc = metadata[lane]
            expected = "pr191-s25-lane.json" if lane == "s25" else "pr191-s2-lane.json"
            receipt = (reader or download_receipt)(loc, Path(root) / lane, expected)
            bind_receipt(receipt, loc, event_sha, release_ref, pr)
            receipts.append(receipt)
    report = evaluate_receipts(receipts, source)
    return report, receipts


def dag_job_name(lane):
    if lane == "s25":
        return "s25 / s25-scoped-nested-startup-and-lifecycle"
    prefix = "n2-critical" if lane in CRITICAL_N2 else "n2-mapped"
    return prefix + " / installed-lifecycle (" + lane + ")"


def dag_run(run, source, pr, run_id, attempt):
    """The caller is the only producer workflow; no cross-run discovery."""
    from release_candidate import REPO_ID, positive
    if (not positive(run_id) or not positive(attempt) or run.get("id") != run_id
            or run.get("run_attempt") != attempt or run.get("status") != "in_progress"
            or run.get("path") != ".github/workflows/" + DAG
            or run.get("repository", {}).get("id") != REPO_ID
            or run.get("head_repository", {}).get("id") != REPO_ID
            or select_run({"workflow_runs": [run], "total_count": 1}, DAG, source, pr) != run):
        raise ValueError("exact active same-run PR DAG identity not established")
    return run


class ArtifactNotVisible(ValueError):
    pass


def dag_locations(run, all_jobs, current_jobs, artifacts, lanes, source):
    """Pure verifier after successful needs; current consumer is still running.

    Do not require overall run completion (that would wait on this consumer).
    The scheduler's successful dependencies establish producer settlement.
    The explicit attempt inventory must agree with the all-attempt view.
    """
    from release_candidate import positive
    if len(lanes) != len(set(lanes)):
        raise ValueError("duplicate requested lane")
    latest = run["run_attempt"]
    actual = records(all_jobs, "jobs")
    current = records(current_jobs, "jobs")
    for rows in (actual, current, records(artifacts, "artifacts")):
        if any(not positive(row.get("id")) for row in rows) or len({row["id"] for row in rows}) != len(rows):
            raise ValueError("duplicate or invalid DAG inventory identity")
    # Current attempt inventory can include unrelated jobs with changing
    # status. Compare mapped job IDs and conclusions, not their timestamps.
    names = {dag_job_name(lane) for lane in lanes} | {"s2-native-blackbox"}
    def signature(rows):
        return sorted((row["id"], row["name"], row["run_attempt"], row["run_id"],
                       row["head_sha"], row["status"], row["conclusion"])
                      for row in rows if row["name"] in names)
    if any(row.get("run_attempt") != latest for row in current):
        raise ValueError("wrong current attempt inventory")
    if signature([row for row in actual if row.get("run_attempt") == latest]) != signature(current):
        raise ValueError("current/all DAG attempt inventories disagree")
    mapped_names = names - {"s2-native-blackbox"}
    from ci_job_history import execution_signature
    def complete_producers(rows):
        return {row["id"]: (row.get("created_at"), row["run_attempt"],
                            execution_signature(row))
                for row in rows if row["name"] in mapped_names and row["status"] == "completed"}
    if complete_producers([row for row in actual if row.get("run_attempt") == latest]) != complete_producers(current):
        raise ValueError("current/all completed DAG producer records disagree")
    consumers = [row for row in current if row["name"] == "s2-native-blackbox"]
    if (len(consumers) != 1 or consumers[0]["status"] != "in_progress"
            or consumers[0]["run_id"] != run["id"] or consumers[0]["head_sha"] != source):
        raise ValueError("current DAG consumer not established")
    # GitHub partial reruns can expose new IDs with old execution times.
    # Resolve those records only to the exact latest real prior execution.
    # Current/all inventory consistency is checked before this normalization.
    from ci_job_history import original_jobs
    relevant = [row for row in actual if row["name"] in names]
    if any(not positive(row.get("run_attempt")) or row["run_attempt"] > latest
           or row.get("run_id") != run["id"] or row.get("head_sha") != source
           for row in relevant):
        raise ValueError("invalid DAG producer attempt or source")
    actual, _ = original_jobs(relevant)
    locations, producers = {}, {}
    for lane in lanes:
        attempts = {}
        for job in actual:
            if job["name"] != dag_job_name(lane):
                continue
            a = job.get("run_attempt")
            if (not positive(a) or a > latest or a in attempts
                    or job.get("run_id") != run["id"] or job.get("head_sha") != source):
                raise ValueError("invalid DAG producer attempt: " + lane)
            attempts[a] = job
        if not attempts:
            raise ValueError("missing DAG producer: " + lane)
        a = max(attempts)
        job = attempts[a]
        if job["status"] != "completed" or job["conclusion"] != "success":
            raise ValueError("latest DAG producer not successful: " + lane)
        name = "pr191-s2-" + lane + "-attempt-" + str(a)
        if not any(row["name"] == name for row in records(artifacts, "artifacts")):
            raise ArtifactNotVisible("mapped DAG artifact not visible: " + lane)
        loc = checked_lane({**run, "run_attempt": a},
                           {"jobs": [job], "total_count": 1}, artifacts, lane, source, dag=True)
        locations[lane], producers[lane] = loc, job
    return locations, producers


def dag_collect(api_client, source, pr, event_sha, run_id, attempt, lanes):
    """Bounded post-dependency readback. Only short upload visibility retries."""
    from datetime import datetime, timezone
    import release_artifact_fetch as fetch
    import release_candidate as candidate
    from release_plan import load_json
    prefix = "actions/runs/" + fetch.positive_id(run_id)
    run = dag_run(api_client.get(prefix), source, pr, run_id, attempt)
    def census(path, key):
        rows = fetch.inventory(api_client, path, key)
        return {key: rows, "total_count": len(rows)}
    # Both current and all-attempt inventories are necessary for partial reruns.
    all_jobs = census(prefix + "/jobs?filter=all&per_page=100", "jobs")
    current_jobs = census(prefix + "/attempts/" + str(attempt) + "/jobs?per_page=100", "jobs")
    deadline = time.monotonic() + 20
    for observation in range(4):
        artifacts = census(prefix + "/artifacts?per_page=100", "artifacts")
        try:
            locations, producers = dag_locations(run, all_jobs, current_jobs, artifacts, lanes, source)
            break
        except ArtifactNotVisible:
            if observation == 3 or time.monotonic() >= deadline:
                raise
            time.sleep(min(3, max(0, deadline-time.monotonic())))
    inventory = {row["id"]: row for row in records(artifacts, "artifacts")}
    def read(loc, directory, expected):
        meta = api_client.get("actions/artifacts/" + fetch.positive_id(loc["artifact_id"]))
        original = inventory[loc["artifact_id"]]
        if any(meta.get(k) != original.get(k) for k in
               ("id", "name", "digest", "size_in_bytes", "created_at", "expires_at", "expired", "workflow_run")):
            raise ValueError("DAG artifact metadata drift")
        job = producers[loc["lane"]]
        identity = candidate.archive_identity(meta, {**run, "run_attempt": loc["attempt"]},
                                               loc["attempt"], job, source, datetime.now(timezone.utc),
                                               max_archive=65536)
        directory.mkdir()
        archive = directory / "original.zip"
        api_client.archive(identity["artifact_id"], archive)
        fetch.extract_verified(archive, identity, directory / "data", "unused", names={expected: 8192})
        return load_json((directory / "data" / expected).read_bytes())
    report, receipts = collect_receipts(locations, lanes, source, event_sha, pr=pr, reader=read)
    # An original run cannot silently be superseded during receipt transport.
    final=dag_run(api_client.get(prefix), source, pr, run_id, attempt)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        from ci_run_report import write_observed_dag_summary
        from ci_read_metrics import GLOBAL
        write_observed_dag_summary(final, records(all_jobs,"jobs"),
                                   summary_path=os.environ["GITHUB_STEP_SUMMARY"],
                                   records=[GLOBAL.report()])
    return locations, report, receipts


def pr_context(env, source, pr_text, event_sha):
    if not re.fullmatch(r"[1-9][0-9]{0,18}", pr_text):
        raise ValueError("invalid PR number")
    ref = "refs/pull/" + pr_text + "/merge"
    if (env.get("GITHUB_ACTIONS") != "true" or
            env.get("RUNNER_ENVIRONMENT") != "github-hosted" or
            env.get("GITHUB_REPOSITORY") != REPO or
            env.get("GITHUB_EVENT_NAME") != "pull_request" or
            env.get("GITHUB_SHA") != event_sha or env.get("GITHUB_REF") != ref or
            env.get("GITHUB_JOB") != "s2-native-blackbox" or
            env.get("GITHUB_WORKFLOW_REF") != REPO + "/.github/workflows/v1-s2-native.yml@" + ref or
            not all(re.fullmatch(r"[a-f0-9]{40}", x) for x in (source, event_sha))):
        raise ValueError("exact same-repository Scoped PR CI context required")
    return int(pr_text)


def main():
    if sys.argv[1:] == ["--release-version"]:
        source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        _, tag = release_context(os.environ, source, (N2, RELEASE))
        print(tag[1:])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--release":
        release_main(Path(sys.argv[2]))
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--release-n2-identity":
        source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        receipt = release_identity_receipt(Path(sys.argv[2]).read_bytes(),
                                           os.environ["N2_EVIDENCE_LANE"], source, os.environ)
        with Path(sys.argv[3]).open("x", encoding="utf-8") as out:
            json.dump(receipt, out, sort_keys=True)
            out.write("\n")
        return
    dag = len(sys.argv) == 5 and sys.argv[1] == "--dag"
    source, pr_text, event_sha = sys.argv[2:] if dag else sys.argv[1:]
    pr = pr_context(os.environ, source, pr_text, event_sha)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != source:
        raise ValueError("checkout source mismatch")
    lanes = sorted({lane for row in load_map() for lane in row["requires"]})
    # Observe mapped lanes independently of unrelated N2 gate completion.
    # No producer is dispatched or retried by this read-only consumer.
    if dag:
        from release_artifact_fetch import Actions
        if any(os.environ.get(name) != "success" for name in ("N2_CRITICAL_RESULT", "N2_RESULT", "S25_RESULT")):
            raise ValueError("mapped DAG dependencies did not succeed")
        metadata, report, _ = dag_collect(Actions(os.environ["GH_TOKEN"]), source, pr, event_sha,
                                          int(os.environ["GITHUB_RUN_ID"]), int(os.environ["GITHUB_RUN_ATTEMPT"]), lanes)
    else:
        # Historical route only; the current PR workflow always uses --dag.
        metadata = observe_pr_lanes(source, pr, lanes)
        report, _ = collect_receipts(metadata, lanes, source, event_sha, pr=pr)
    # This is the original S2 coverage scope, not the whole N2 gate or public WAN.
    print(json.dumps({"source": source, "jobs": [metadata[lane] for lane in lanes],
                      "mapped_markers": report["original_marker_rows"],
                      "scope": "EXACT_CI_S2_CROSSWALK",
                      "public_wan": report["public_wan"],
                      "other_n2_lanes": "SEPARATE_REQUIRED_GATES"}, sort_keys=True))
    print("P1B_SCOPED_S2_EXACT_CI_CROSSWALK=PASS")


if __name__ == "__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
