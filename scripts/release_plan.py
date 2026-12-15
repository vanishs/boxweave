#!/usr/bin/env python3
"""Read-only release planning against exact source and live GitHub inventory.

Public audit mode cannot see drafts, and never returns an actionable proposal.
The authenticated path requires the trusted workflow to provide its own scoped
token; this script does not obtain credentials, reserve tags or mutate GitHub.
"""
from __future__ import annotations

import argparse
import json
import http.client
import os
import random
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

import release_version_plan as policy
from ci_read_metrics import GLOBAL, opened

REPO = "vanishs/boxweave"
REMOTE = "https://github.com/" + REPO + ".git"
API = "https://api.github.com/repos/" + REPO + "/"
FIXTURE = Path(__file__).resolve().parent / "release_fixtures/catalog_capture_test.go.txt"
MAX_RESPONSE = 16 * 1024 * 1024


def load_json(raw):
    def pairs(items):
        out = {}
        for key, value in items:
            policy.require(key not in out, "duplicate JSON key")
            out[key] = value
        return out
    def invalid(value):
        raise ValueError("invalid JSON constant")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PlannerReadFailure(RuntimeError):
    """Safe diagnostic: endpoint category/status only, never URL or body."""

    def __init__(self, stage, status, *, rate_limited=False):
        self.status = status
        self.rate_limited=rate_limited
        super().__init__(f"Release planner {stage} GET HTTP {status}")


def read_response(open_response, limit, stage, *, metrics=None, category=None, auth=None):
    """Bounded retries for reads only. Never retry arbitrary 403 responses."""
    deadline = time.monotonic() + 180
    for attempt in range(3):
        try:
            with open_response() as response:
                raw = response.read(limit + 1)
            policy.require(len(raw) <= limit, "oversized " + stage + " response")
            return raw
        except urllib.error.HTTPError as error:
            status = error.code
            headers = error.headers or {}
            remaining = headers.get("X-RateLimit-Remaining", "")
            reset = headers.get("X-RateLimit-Reset", "")
            retry_after = headers.get("Retry-After", "")
            error.close()
            def numeric(value):
                return isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 12
            delay = None
            if status in (403, 429):
                if numeric(retry_after):
                    delay = max(1, int(retry_after))
                if remaining == "0" and numeric(reset):
                    delay = max(delay or 0, int(reset) - int(time.time()) + 2, 1)
                if status == 429 and delay is None:
                    delay = 30
            elif status in (500, 502, 503, 504):
                delay = 2 ** attempt
            print("RELEASE_PLANNER_HTTP", "stage=" + stage, "status=" + str(status), flush=True)
            if attempt == 2 or delay is None or delay > deadline - time.monotonic():
                raise PlannerReadFailure(stage, status,rate_limited=status in (403,429) and delay is not None) from None
            if metrics is not None:
                metrics.wait(category,auth,delay)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, OSError, http.client.IncompleteRead, http.client.RemoteDisconnected):
            delay = 2 ** attempt
            if attempt == 2 or delay > deadline - time.monotonic():
                raise RuntimeError("GitHub GET transport outcome unverified") from None
            if metrics is not None:
                metrics.wait(category,auth,delay)
            time.sleep(delay)
    raise AssertionError("unreachable planner read")


def _append_unique(result, seen, part, *, identity="id"):
    policy.require(type(part) is list, "invalid inventory page")
    for item in part:
        policy.require(isinstance(item, dict), "invalid inventory item")
        value = item.get(identity)
        valid = (type(value) is int and value > 0) if identity == "id" else (
            isinstance(value, str) and value.startswith("refs/"))
        policy.require(valid and value not in seen, "invalid or duplicate inventory identity")
        seen.add(value)
        result.append(item)


class InventorySnapshotChanged(ValueError):
    """A syntactically valid counted read did not form a coherent snapshot."""
    def __init__(self, message, page, expected, actual):
        super().__init__(message)
        self.page, self.expected, self.actual = page, expected, actual


def counted_pages(read, collection, *, retry_snapshot=False, metrics=None):
    """Read a bounded counted collection; verify a second multi-page snapshot.

    Only explicitly enabled mutable Actions collections retry a discarded
    census. Identity errors, caps, malformed payloads and HTTP failures do
    not enter this retry path.
    """
    retryable = {"jobs", "artifacts", "workflow_runs"}
    policy.require(not retry_snapshot or collection in retryable,
                   "unsupported snapshot retry collection")
    started = time.monotonic()
    deadline = started + 180

    def scan(attempt):
        result, seen, total = [], set(), None
        for page in range(1, 101):
            if attempt > 1 and time.monotonic() >= deadline:
                raise ValueError("incomplete Actions inventory: snapshot retry budget")
            payload = read(page)
            if attempt > 1 and time.monotonic() >= deadline:
                raise ValueError("incomplete Actions inventory: snapshot retry budget")
            policy.require(isinstance(payload, dict), "invalid counted inventory")
            count, part = payload.get("total_count"), payload.get(collection)
            policy.require(type(count) is int and 0 <= count <= 10000 and isinstance(part, list),
                           "invalid counted inventory")
            # Enforce filtered cap on every page, not just the initial count.
            policy.require(collection != "workflow_runs" or count < 1000,
                           "incomplete Actions inventory: filtered run limit")
            if total is None:
                total = count
            expected = min(100, total - len(result))
            # Validate even an incomplete page before deciding it is transient.
            _append_unique(result, seen, part)
            if count != total:
                raise InventorySnapshotChanged("inventory count drift", page, total, count)
            if len(part) != expected:
                raise InventorySnapshotChanged("incomplete Actions inventory", page, expected, len(part))
            if len(result) == total:
                return result
        raise ValueError("incomplete Actions inventory: page bound")

    for attempt in range(1, 4 if retry_snapshot else 2):
        try:
            result = scan(attempt)
            if len(result) > 100:
                second = scan(attempt)
                if second != result:
                    # Same rows reordered are transient. Replaced identities
                    # or changed row contents are not silently accepted.
                    if len(second) != len(result) or sorted(second, key=lambda x:x["id"]) == sorted(result, key=lambda x:x["id"]):
                        raise InventorySnapshotChanged("inventory changed during pagination", 0,
                                                       len(result), len(second))
                    raise ValueError("inventory changed during pagination")
            return result
        except InventorySnapshotChanged as exc:
            if not retry_snapshot:
                raise
            elapsed = max(0, round((time.monotonic() - started)*1000))
            delay = (2 ** (attempt-1))*0.25 + random.uniform(0,0.25)
            again = attempt < 3 and delay < deadline - time.monotonic()
            print("ACTIONS_CENSUS_RETRY", "collection="+collection,
                  "page="+str(exc.page), "expected="+str(exc.expected),
                  "actual="+str(exc.actual), "attempt="+str(attempt),
                  "elapsed_ms="+str(elapsed), "retry="+str(again).lower(), flush=True)
            if not again:
                raise
            if metrics is not None:
                metrics.wait("actions-metadata", "authenticated", delay)
            time.sleep(delay)
    raise AssertionError("unreachable counted snapshot")


# GitHub's ref-level check-run inventory only includes the newest 1,000
# check suites. The required quality gate must never be inferred from that
# capped view. Ordinary commits use a small suite census and the fast
# aggregate endpoint; only the exceptional capped case uses suite reads.
QUALITY_CHECK_APP = 15368
QUALITY_CHECK_NAME = "quality-gate"
CHECK_SUITE_LIMIT = 1000
QUALITY_SUITE_BUDGET = 100


def quality_inventory(read, source):
    """Complete exact-source required-check evidence within a bounded budget.

    read(path, collection, **query) returns an already validated complete list.
    For ordinary commits, request only the required check name, including
    all attempts and apps. For capped commits, scan every relevant suite.
    Never use filter=latest or omit the before/after suite census.
    """
    policy.require(isinstance(source, str) and policy.SHA.fullmatch(source),
                   "invalid quality source")
    prefix = "commits/" + source
    def suites():
        rows = read(prefix + "/check-suites", "check_suites")
        checked = []
        _append_unique(checked, set(), rows)
        result = {}
        for row in checked:
            app = row.get("app")
            policy.require(row.get("head_sha") == source
                           and isinstance(app, dict)
                           and type(app.get("id")) is int and app["id"] > 0,
                           "invalid exact-source check suite")
            result[row["id"]] = app["id"]
        return result

    def validate(rows, inventory, only_quality=False):
        checked = []
        _append_unique(checked, set(), rows)
        for row in checked:
            suite = row.get("check_suite")
            app = row.get("app")
            policy.require(isinstance(suite, dict) and type(suite.get("id")) is int
                           and suite["id"] in inventory
                           and isinstance(app, dict) and type(app.get("id")) is int
                           and app["id"] == inventory[suite["id"]]
                           and row.get("head_sha") == source,
                           "check run outside exact-source suite inventory")
            if only_quality:
                policy.require(row.get("name") == QUALITY_CHECK_NAME
                               and app["id"] == QUALITY_CHECK_APP,
                               "unexpected required check in suite")
        return rows

    initial = suites()
    if len(initial) < CHECK_SUITE_LIMIT:
        rows = validate(read(prefix + "/check-runs", "check_runs",
                             check_name=QUALITY_CHECK_NAME, filter="all"), initial)
        policy.require(all(row.get("name") == QUALITY_CHECK_NAME for row in rows),
                       "unexpected check name in filtered inventory")
    else:
        relevant = {k: v for k, v in initial.items() if v == QUALITY_CHECK_APP}
        policy.require(len(relevant) <= QUALITY_SUITE_BUDGET,
                       "required check suite inventory exceeds observation budget")
        def scan():
            result, seen = [], set()
            for suite_id in sorted(relevant):
                rows = read(f"check-suites/{suite_id}/check-runs", "check_runs",
                            check_name=QUALITY_CHECK_NAME, filter="all")
                validate(rows, {suite_id: QUALITY_CHECK_APP}, only_quality=True)
                _append_unique(result, seen, rows)
            return result
        rows = scan()
        policy.require(scan() == rows, "required check inventory changed across suites")
    policy.require(suites() == initial, "exact-source check suite inventory changed")
    return rows


def array_pages(read):
    """REST arrays without total_count: short page ends the bounded scan."""
    def scan():
        result, seen = [], set()
        for page in range(1, 101):
            part = read(page)
            policy.require(type(part) is list and len(part) <= 100, "invalid inventory page")
            _append_unique(result, seen, part)
            if len(part) < 100:
                return result
        raise ValueError("inventory pagination incomplete")
    result = scan()
    if len(result) >= 100:
        policy.require(scan() == result, "inventory changed during pagination")
    return result


def matching_refs(payload):
    """Matching-ref REST endpoint returns an array, not paginated search."""
    result = []
    _append_unique(result, set(), payload, identity="ref")
    return result


class Github:
    def __init__(self, token=None, *, installation_proof=None, metrics=None):
        self.token = token
        self.metrics = metrics if metrics is not None else GLOBAL
        self.installation_proof = installation_proof
        self.opener = urllib.request.build_opener(NoRedirect)

    def request(self, path):
        # Only fixed repository GET paths assembled below. No arbitrary URL.
        policy.require(not path.startswith("/") and "://" not in path, "invalid API path")
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "boxweave-release-planner"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(API + path if path else API.rstrip("/"), headers=headers, method="GET")
        stage = "release inventory" if path.startswith("releases?") else "repository metadata"
        category="release-inventory" if path.startswith("releases?") else "repository-metadata"
        auth="authenticated" if self.token else "anonymous"
        with self.metrics.logical(category,auth):
            return load_json(read_response(lambda: opened(self.opener,req,self.metrics,category,auth,timeout=30),
                                           MAX_RESPONSE,stage,metrics=self.metrics,category=category,auth=auth))

    def require_draft_access(self):
        if self.installation_proof is not None:
            from release_intent_http import Transport
            from release_repository import PRODUCTION
            proof=self.installation_proof
            policy.require(isinstance(proof,Transport) and proof.repository==PRODUCTION
                           and proof._token==self.token,"draft inventory credential mismatch")
            proof.require_installation_proof()
            return
        repo = self.request("")
        policy.require(isinstance(repo, dict) and repo.get("full_name") == REPO
                       and repo.get("permissions", {}).get("push") is True,
                       "cannot establish draft-list visibility; use public audit or authorized workflow")

    def require_protected_head(self, candidate):
        branch = self.request("branches/v1")
        policy.require(isinstance(branch, dict) and branch.get("name") == "v1"
                       and branch.get("protected") is True
                       and branch.get("commit", {}).get("sha") == candidate,
                       "candidate is not current protected v1 head")

    def pages(self, path):
        return array_pages(lambda page: self.request(f"{path}?per_page=100&page={page}"))

    def manifest(self, tag):
        policy.parse_tag(tag)
        # Public release manifest only: never send API token to asset redirects.
        url = f"https://github.com/{REPO}/releases/download/{tag}/release.json"
        from release_publication_http import REDIRECT_HOSTS
        import urllib.parse
        category="public-manifest"
        def open_public():
            request=urllib.request.Request(url,method="GET")
            for hop in range(4):
                auth="anonymous" if hop==0 else "signed-download"
                try:
                    return opened(self.opener,request,self.metrics,category,auth,timeout=30)
                except urllib.error.HTTPError as error:
                    if error.code not in (301,302,303,307,308):
                        raise
                    target=(error.headers or {}).get("Location","")
                    error.close()
                    parsed=urllib.parse.urlsplit(target)
                    policy.require(parsed.scheme=="https" and parsed.hostname in REDIRECT_HOSTS
                                   and parsed.port in (None,443) and not parsed.username and not parsed.password,
                                   "unexpected public manifest redirect")
                    request=urllib.request.Request(target,method="GET")
            raise ValueError("too many public manifest redirects")
        with self.metrics.logical(category,"anonymous"):
            return read_response(open_public,256*1024,"public manifest",
                                 metrics=self.metrics,category=category,auth="anonymous")



def remote_refs():
    raw = subprocess.check_output(["git", "-c", "credential.helper=", "ls-remote",
                                   "--refs", REMOTE, "refs/tags/v1.*",
                                   "refs/heads/release/v1.*"], timeout=60, text=True)
    refs = {}
    for line in raw.splitlines():
        sha, ref = line.split("\t")
        policy.require(policy.SHA.fullmatch(sha) and ref not in refs, "invalid remote refs")
        refs[ref] = sha
    return refs


def inventory(api, refs, reservations):
    """Release and exact remote tag/legacy branch occupancy; no implicit skipping."""
    policy.require(isinstance(reservations, list) and all(policy.TAG.fullmatch(t) for t in reservations),
                   "invalid durable reservation list")
    releases, occupied, seen_tags, seen_ids = [], set(reservations), set(), set()
    for ref, sha in refs.items():
        if ref.startswith("refs/tags/v1."):
            tag = ref.removeprefix("refs/tags/")
        elif ref.startswith("refs/heads/release/v1."):
            tag = ref.removeprefix("refs/heads/release/")
        else:
            raise ValueError("unexpected ref namespace")
        policy.parse_tag(tag)
        occupied.add(tag)
    for r in api.pages("releases"):
        tag = r.get("tag_name")
        if not isinstance(tag, str) or not tag.startswith("v1."):
            continue
        core, seq = policy.parse_tag(tag)
        identity = r.get("id")
        policy.require(type(identity) is int and identity > 0 and identity not in seen_ids
                       and tag not in seen_tags and type(r.get("draft")) is bool, "duplicate or invalid release")
        seen_ids.add(identity)
        seen_tags.add(tag)
        occupied.add(tag)
        if r["draft"]:
            continue
        source = refs.get("refs/tags/" + tag)
        assets = [a for a in r.get("assets", []) if a.get("name") == "release.json"]
        policy.require(len(assets) == 1 and assets[0].get("state") == "uploaded", "missing published manifest")
        digest = assets[0].get("digest", "")
        policy.require(isinstance(digest, str) and digest.startswith("sha256:"), "missing manifest digest")
        record = {"tag": tag, "id": identity, "draft": False, "prerelease": r.get("prerelease"),
                  "source": source or "", "manifest_sha256": digest[7:]}
        policy.release_identity(record)
        releases.append(record)
    return sorted(releases, key=lambda r: policy.parse_tag(r["tag"])), sorted(occupied)


def run_git(root, *args):
    return policy.git(root, *args).decode().strip()


def capture(root, source):
    """Compile the same maintained raw-wire probe against the requested exact tree.

    A detached Git worktree avoids dirty checkout/build inputs. The only added file is a
    test-only probe using the existing authenticated loopback fixture.
    """
    policy.require(policy.SHA.fullmatch(source), "invalid capture source")
    policy.require(run_git(root, "rev-parse", source + "^{commit}") == source, "unknown capture source")
    with tempfile.TemporaryDirectory(prefix="boxweave-catalog-") as tmp:
        d = Path(tmp)
        # git worktree gives exact tracked contents; clean up on all exits.
        tree = d / "source"
        subprocess.run(["git", "-C", str(root), "worktree", "add", "--detach", "--quiet", str(tree), source],
                       check=True, timeout=90)
        try:
            target = tree / "internal/control/release_catalog_capture_test.go"
            policy.require(not target.exists(), "capture fixture path collision")
            target.write_bytes(FIXTURE.read_bytes())
            output = d / "catalog.json"
            # Run the source fixture without workflow credentials or arbitrary
            # GOFLAGS/GOENV hooks. P2 must isolate this job from write authority.
            keep = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "GOPATH", "GOCACHE",
                    "GOMODCACHE", "SSL_CERT_FILE", "SSL_CERT_DIR", "SYSTEMROOT")
            env = {k: os.environ[k] for k in keep if k in os.environ}
            env.update(BOXWEAVE_RELEASE_CAPTURE=str(output), GOWORK="off", GOENV="off",
                       GOTOOLCHAIN="auto", CGO_ENABLED="1")
            result = subprocess.run(["go", "test", "./internal/control", "-count=1",
                                     "-run", "^TestReleaseCatalogCapture$"], cwd=tree, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
            policy.require(result.returncode == 0 and output.is_file(), "authenticated source capture failed")
            raw = output.read_bytes()
            policy.require(len(raw) <= MAX_RESPONSE, "oversized capture")
            snap = load_json(raw)
            snap.update(source=source, complete=True, credential_scope="owned-actor")
            policy.canonical_catalog(snap)
            return snap
        finally:
            subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", str(tree)],
                           check=True, timeout=90)


def verify_baseline(root, api, record):
    tag, source = record["tag"], record["source"]
    # Keep the complete controller/candidate ancestry. A depth-limited fetch
    # can mark an already present Stable ancestor shallow and invalidate the
    # later RC lineage proof in this very checkout. Never force-update tags.
    subprocess.run(["git", "-C", str(root), "-c", "credential.helper=", "fetch", "--quiet",
                    "--no-tags", REMOTE, f"refs/tags/{tag}:refs/tags/{tag}"], check=True, timeout=120)
    raw = api.manifest(tag)
    policy.verify_release_manifest(root, record, raw)
    policy.require(run_git(root, "rev-parse", f"refs/tags/{tag}") == source,
                   "unsupported annotated or moved release tag")


def plan(root, candidate, api, reservations, channel="stable", reviews=None, public_audit=False,
         capture_source=None, capture_record=None, *, rc_origin=None, journal=None):
    reviews = {} if reviews is None else reviews
    policy.require(isinstance(reviews,dict)
                   and all(isinstance(k,str) and policy.SHA.fullmatch(k) and isinstance(v,dict)
                           for k,v in reviews.items()),"invalid behavioral review map")
    controller = candidate
    if rc_origin is not None:
        from release_rc_source import verify_pinned_objects
        policy.require(channel == "rc" and journal is not None, "tag-only RC requires original journal inventory")
        origin = verify_pinned_objects(root, rc_origin)
        policy.require(origin["source"] == candidate, "RC candidate differs from pinned origin")
        controller = origin["controller_source"]
    if not public_audit:
        api.require_draft_access()
        api.require_protected_head(controller)
    refs = remote_refs()
    releases, occupied = inventory(api, refs, reservations)
    branch_tags = ()
    if journal is not None:
        from release_rc_source import branch_release_tags
        branch_tags = branch_release_tags(journal, releases)
        if not public_audit:
            reserved = {row["plan"]["tag"] for row in journal["intents"].values()
                        if row["state"] != "RETIRED" and "tag" in row["plan"]}
            policy.require(reserved <= set(occupied), "missing original RC reservations")
    stable, active = policy.select_baselines(releases, branch_tags=branch_tags)
    if rc_origin is not None and rc_origin["kind"] == "branch":
        active = None
    verify_baseline(root, api, stable)
    if active:
        verify_baseline(root, api, active)
    policy.require(run_git(root, "rev-parse", candidate + "^{commit}") == candidate, "unknown candidate")
    capture_source = capture if capture_source is None else capture_source

    # Stable and active RC can name the same commit. The capture is
    # immutable source evidence within this one planning invocation.
    # Live inventory and protected-head checks remain independent.
    captures = {}

    def checked_capture(source):
        if source not in captures:
            snap = capture_source(root, source)
            policy.require(snap.get("source") == source, "capture source mismatch")
            policy.canonical_catalog(snap)
            captures[source] = snap
            if capture_record is not None:
                capture_record[source] = snap
        return captures[source]

    after = checked_capture(candidate)
    def delta(record):
        before = after if record["source"] == candidate else checked_capture(record["source"])
        comparison = policy.compare_catalogs(before, after)
        paths = policy.changed_paths(root, record["source"], candidate)
        # The selector is metadata only when it canonically selects the
        # independently verified stable release (never an arbitrary tag).
        effective_paths = paths
        if "V1_PUBLISHED_RELEASE" in paths:
            pointer = policy.git(root,"show",candidate+":V1_PUBLISHED_RELEASE")
            if pointer == (stable["tag"]+"\n").encode():
                effective_paths = [p for p in paths if p != "V1_PUBLISHED_RELEASE"]
        review = reviews.get(record["source"])
        # Explicit reviews remain bound to the entire original path delta.
        if review is not None:
            from release_auto_review import raw_delta
            raw=raw_delta(root,comparison,paths)
            classification = policy.classify(comparison, paths, review)
            classification["decision_evidence"]={"format":1,"policy":"EXPLICIT_SOURCE_BOUND_REVIEW_V1",
                "baseline_source":comparison["baseline_source"],"candidate_source":comparison["candidate_source"],
                "baseline_fingerprint":comparison["baseline_fingerprint"],"candidate_fingerprint":comparison["candidate_fingerprint"],
                "paths_sha256":policy.fingerprint(paths),"delta_sha256":policy.fingerprint(raw),
                "review_sha256":policy.fingerprint(review),
                "kind":classification["kind"],"reason":classification["reason"]}
        else:
            from release_auto_review import classify
            classification = classify(root,comparison,paths,ignored=set(paths)-set(effective_paths),
                                      active=active if record==stable else None,baseline=stable if record==stable else None)
        return comparison, paths, classification
    policy.require(set(reviews)<=({stable["source"]}|({active["source"]} if active and active["source"]!=candidate else set())),
                   "review refers to a different release baseline")
    comparison, paths, classification = delta(stable)
    rc = None
    if active and active["source"] != candidate:
        rc_comparison, rc_paths, rc_class = delta(active)
        rc = {**rc_comparison, **rc_class, "paths_sha256": policy.fingerprint(rc_paths)}
    version = run_git(root, "show", candidate + ":VERSION")
    if any(r.get("semantics") in ("major","unknown") or r.get("product")=="unknown" for r in reviews.values()):
        classification={**classification,"kind":"review",
                        "reason":"Explicit major or unresolved behavioral review; owner decision required"}
    result = policy.propose(releases, occupied, version, channel, classification, comparison, rc,
                            rc_origin=rc_origin, branch_tags=branch_tags)
    # Re-read occupancy after slow captures. Mutation-side revalidation is still required.
    current_refs = remote_refs()
    policy.require(current_refs == refs and inventory(api, current_refs, reservations) == (releases, occupied),
                   "release inventory changed during planning")
    if not public_audit:
        api.require_protected_head(controller)
    result.update(paths=paths, paths_sha256=policy.fingerprint(paths),
                  classification_evidence=classification.get("evidence", []),
                  decision_evidence=classification.get("decision_evidence"),
                  published_count=len(releases), occupied_count=len(occupied),
                  previous_rc_delta=rc, inventory_scope="public_only" if public_audit else "authenticated")
    if result["status"] == "proposed" and result["version_change"]:
        result["version_pr"] = {"base": "v1", "expected_base_sha": candidate,
                                "files": {"VERSION": result["version"] + "\n"}}
    if public_audit:
        result["advisory_status"] = result["status"]
        result["status"] = "audit_only"
        result.pop("version_pr", None)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    p.add_argument("--source", required=True)
    p.add_argument("--channel", choices=["stable", "rc"], default="stable")
    p.add_argument("--reviews", type=Path, help="source-keyed reviewed behavior evidence JSON")
    p.add_argument("--reservations", type=Path, help="trusted current durable reservation tag list")
    p.add_argument("--public-audit", action="store_true", help="advisory only, never actionable")
    a = p.parse_args()
    try:
        token = None if a.public_audit else os.environ.get("GH_TOKEN")
        policy.require(a.public_audit or (token and a.reservations), "authenticated inventory and reservation input required")
        policy.require(policy.SHA.fullmatch(a.source), "invalid candidate source")
        reviews = load_json(a.reviews.read_bytes()) if a.reviews else {}
        reservations = load_json(a.reservations.read_bytes()) if a.reservations else []
        from release_rc_source import journal_from_checkout
        from release_intent_http import Transport
        from release_intent_remote_store import RemoteStore
        journal=RemoteStore(Transport(token)).read()[1] if token else journal_from_checkout(a.root)
        result = plan(a.root.resolve(), a.source, Github(token), reservations, a.channel, reviews, a.public_audit,
                      journal=journal)
        print(json.dumps(result, sort_keys=True))
        return 2 if result["status"] == "review" else 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RuntimeError, subprocess.SubprocessError) as e:
        # Do not print arbitrary API response bodies, commands or token-bearing headers.
        print(json.dumps({"status": "blocked", "reason": str(e)[:300] if isinstance(e, (ValueError, PlannerReadFailure)) else type(e).__name__}))
        return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        GLOBAL.emit()
