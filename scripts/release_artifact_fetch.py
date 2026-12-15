#!/usr/bin/env python3
"""Read-only acquisition of an original Actions candidate by artifact ID.

No dispatch, rebuild, tag creation or publication. Never pass a GitHub token
to the signed archive URL. A missing or expired original is a blocked gate.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import http.client
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import release_candidate as candidate
import release_version_plan as policy
from release_plan import API, NoRedirect, load_json, counted_pages, read_response, quality_inventory, PlannerReadFailure
from release_repository import PRODUCTION, Repository
from ci_read_metrics import GLOBAL, opened


def positive_id(value):
    policy.require(type(value) is int and value > 0, "invalid Actions ID")
    return str(value)


class Actions:
    def __init__(self, token, *, repository=PRODUCTION, metrics=None):
        policy.require(isinstance(repository,Repository) and repository in (PRODUCTION,Repository("vanishs/boxweave-release-lab",1482746081,True)),
                       "explicit Actions read repository required")
        self.repository=repository
        self.metrics=metrics if metrics is not None else GLOBAL
        policy.require(isinstance(token, str) and token and not any(c.isspace() for c in token),
                       "missing Actions read credential")
        self._token = token
        self._opener = urllib.request.build_opener(NoRedirect)

    def request(self, path):
        # Only bounded numeric pages on the existing allowlisted list endpoints.
        base = path.split("&page=", 1)[0]
        if base != path:
            policy.require(base.endswith("per_page=100") and re.fullmatch(r"[1-9][0-9]?|100", path[len(base)+6:]),
                           "invalid Actions page")
        policy.require(re.fullmatch(
            r"actions/(?:runs/[1-9][0-9]*(?:/attempts/[1-9][0-9]*(?:/jobs(?:\?per_page=100)?)?|/jobs\?filter=all&per_page=100|/artifacts(?:\?per_page=100)?|/approvals|/pending_deployments)?"
            r"|workflows/[1-9][0-9]*/runs\?event=push&head_sha=[a-f0-9]{40}&per_page=100|workflows/quality-gate\.yml/runs\?event=(?:push|pull_request)&head_sha=[a-f0-9]{40}&per_page=100"
            r"|jobs/[1-9][0-9]*|artifacts/[1-9][0-9]*(?:/zip)?)|commits/[a-f0-9]{40}/(?:check-runs\?(?:check_name=quality-gate&)?filter=all&per_page=100|check-suites\?per_page=100|pulls\?per_page=100)"
            r"|check-suites/[1-9][0-9]*/check-runs\?check_name=quality-gate&filter=all&per_page=100|environments/boxweave-release-publication|environments/boxweave-release-preparation|environments/pr225-native-approval-probe", base), "unsupported Actions read endpoint")
        policy.require(not base.endswith("/pr225-native-approval-probe") or self.repository==Repository("vanishs/boxweave-release-lab",1482746081,True),"isolated probe environment requires exact lab identity")
        return urllib.request.Request(self.repository.api + path, headers={
            "Authorization": "Bearer " + self._token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "boxweave-release-candidate",
        })

    def get(self, path):
        request = self.request(path)
        category,auth="actions-metadata","authenticated"
        with self.metrics.logical(category,auth):
            raw=read_response(lambda: opened(self._opener,request,self.metrics,category,auth,timeout=45),
                              16*1024*1024,"Actions metadata",metrics=self.metrics,category=category,auth=auth)
            return load_json(raw)

    def archive(self, artifact_id, target):
        with self.metrics.logical("actions-archive","authenticated"):
            return self._archive(artifact_id,target)

    def _archive(self, artifact_id, target):
        req = self.request("actions/artifacts/" + positive_id(artifact_id) + "/zip")
        try:
            try:
                response = opened(self._opener,req,self.metrics,"actions-archive","authenticated",timeout=120)
            except urllib.error.HTTPError as error:
                if error.code not in (302, 303, 307, 308):
                    raise
                location = error.headers.get("Location", "")
                error.close()
                parsed = urllib.parse.urlsplit(location)
                policy.require(parsed.scheme == "https" and parsed.hostname
                               and not parsed.username and not parsed.password,
                               "invalid artifact download redirect")
                # No auth, cookie or GitHub-specific headers on the redirected URL.
                response = opened(self._opener,urllib.request.Request(location),self.metrics,"actions-archive","signed-download",timeout=120)
            with response, target.open("xb") as out:
                remaining = candidate.MAX_ARCHIVE
                while True:
                    block = response.read(min(1024 * 1024, remaining + 1))
                    if not block:
                        break
                    remaining -= len(block)
                    policy.require(remaining >= 0, "artifact exceeds size limit")
                    out.write(block)
        except urllib.error.HTTPError as error:
            from ci_read_metrics import numeric
            status=error.code
            headers=error.headers or {}
            rate_limited=(status==429 or (status==403 and
                          (numeric(headers.get("Retry-After")) is not None or
                           (headers.get("X-RateLimit-Remaining")=="0" and numeric(headers.get("X-RateLimit-Reset")) is not None))))
            error.close()
            raise PlannerReadFailure("original artifact",status,rate_limited=rate_limited) from None
        except (urllib.error.URLError, OSError, http.client.IncompleteRead, http.client.RemoteDisconnected):
            raise RuntimeError("original artifact download failed") from None


def rows(payload, key):
    values = payload.get(key)
    policy.require(isinstance(values, list) and type(payload.get("total_count")) is int
                   and payload["total_count"] == len(values), "incomplete Actions inventory")
    return values


def inventory(api, path, key):
    """Read complete counted Actions inventory, never silently truncate."""
    policy.require(path.endswith("?per_page=100") or path.endswith("&per_page=100"),
                   "invalid Actions inventory endpoint")
    retry = key in ("jobs", "artifacts", "workflow_runs")
    return counted_pages(lambda page: api.get(path if page == 1 else path + "&page=" + str(page)),
                         key, retry_snapshot=retry,
                         metrics=api.metrics if retry and isinstance(api, Actions) else None)


ARTIFACT_METADATA_FIELDS = ("id", "name", "digest", "size_in_bytes", "created_at",
                            "expires_at", "expired", "workflow_run")


def read_artifact_metadata(api, listed, *, reason="artifact metadata drift"):
    """Independently re-read one listed artifact; never cache mutable metadata.

    The caller must still validate the original producer, expiry, archive
    identity and bytes for its specific evidence contract.
    """
    meta = api.get("actions/artifacts/" + positive_id(listed["id"]))
    policy.require(all(meta.get(k) == listed.get(k) for k in ARTIFACT_METADATA_FIELDS), reason)
    return meta


def quality_checks(api, source):
    def read(path, collection, **query):
        query = urllib.parse.urlencode({**query, "per_page": 100})
        return inventory(api, path + "?" + query, collection)
    return quality_inventory(read, source)


def rc_run(api, source, tag):
    runs = inventory(api, "actions/workflows/417231961/runs?event=push&head_sha="
                        + source + "&per_page=100", "workflow_runs")
    matches = [run for run in runs if run.get("head_sha") == source
               and run.get("head_branch") == "release/" + tag
               and run.get("event") == "push" and run.get("workflow_id") == 417231961
               and run.get("repository", {}).get("id") == candidate.REPO_ID
               and run.get("head_repository", {}).get("id") == candidate.REPO_ID]
    policy.require(len(matches) <= 1, "ambiguous original RC candidate runs")
    return matches[0] if matches else None


def original_rc(api, source, tag, run_id=None, seconds=1500):
    policy.require(policy.SHA.fullmatch(source) and policy.parse_tag(tag)[1], "invalid RC identity")
    deadline = time.monotonic() + seconds
    while True:
        run = rc_run(api, source, tag)
        if run:
            policy.require(run_id is None or run["id"] == run_id, "wrong original candidate run")
            # No implicit selection of newly built bytes after re-run. A failed
            # original build requires reviewed recovery, not another candidate.
            policy.require(run.get("run_attempt") == 1, "original candidate attempt changed; reconcile")
            prefix = "actions/runs/" + positive_id(run["id"])
            jobs = inventory(api, prefix + "/attempts/1/jobs?per_page=100", "jobs")
            selected = [j for j in jobs if j.get("name") == "v1-exact-source-two-arch-manifest"]
            policy.require(len(selected) <= 1, "ambiguous candidate producer job")
            if selected and selected[0].get("status") == "completed":
                job = selected[0]
                policy.require(job.get("conclusion") == "success", "original candidate producer failed")
                arts = inventory(api, prefix + "/artifacts?per_page=100", "artifacts")
                matches = [a for a in arts if a.get("name") == "v1-release-candidate-manifest"]
                policy.require(len(matches) <= 1, "ambiguous original candidate artifact")
                if matches:
                    meta=read_artifact_metadata(api, matches[0], reason="artifact metadata drift")
                    candidate.artifact_identity(meta, run, 1, job, source, datetime.now(timezone.utc))
                    return meta, run, job
            policy.require(run.get("status") != "completed", "completed run lacks original candidate")
        policy.require(time.monotonic() < deadline, "original candidate not available in observation budget")
        time.sleep(min(15, max(0, deadline-time.monotonic())))


def extract_verified(archive, identity, directory, tag, *, names=None):
    policy.require(archive.lstat().st_size == identity["archive_size"]
                   and candidate.file_hash(archive, candidate.MAX_ARCHIVE) == identity["archive_sha256"],
                   "original archive digest/size mismatch")
    names = candidate.candidate_files(tag) if names is None else names
    directory.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        policy.require(len(entries) == len(names) and {e.filename for e in entries} == set(names),
                       "unexpected archive inventory")
        for e in entries:
            mode = (e.external_attr >> 16) & 0xffff
            policy.require(not e.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG)
                           and 0 < e.file_size <= names[e.filename], "invalid archive member")
            with z.open(e) as src, (directory/e.filename).open("xb") as dst:
                remaining = e.file_size
                while remaining:
                    block = src.read(min(remaining, 1024*1024))
                    policy.require(bool(block), "truncated archive member")
                    remaining -= len(block)
                    dst.write(block)
                policy.require(not src.read(1), "oversized archive member")


def acquire_rc(api, source, tag, root, output, run_id=None, seconds=1500):
    meta, run, job = original_rc(api, source, tag, run_id, seconds)
    original = candidate.artifact_identity(meta, run, 1, job, source, datetime.now(timezone.utc))
    # Legacy RC branch is an explicit one-shot intent, not the P2 journal.
    intent = policy.fingerprint({"legacy_rc_ref": "refs/heads/release/"+tag, "source": source})
    with tempfile.TemporaryDirectory(prefix="boxweave-rc-artifact-") as temp:
        archive = Path(temp)/"original.zip"
        api.archive(original["artifact_id"], archive)
        extract_verified(archive, original, output, tag, names=candidate.source_candidate_files(tag, root))
        seal = candidate.seal(output, tag, source, root, archive, meta, run, 1, job, intent)
    return seal


def prepared_snapshot(api,claim):
    """One invocation-local original-attempt census, never cached across effects."""
    from release_build_claim import validate
    validate(claim)
    base = "actions/runs/"+positive_id(claim["run_id"])
    prefix = base+"/attempts/"+positive_id(claim["attempt"])
    run = api.get(prefix)
    jobs = inventory(api, prefix+"/jobs?per_page=100", "jobs")
    artifacts = inventory(api, base+"/artifacts?per_page=100", "artifacts")
    return run,jobs,artifacts


def prepared_identity(api,claim,snapshot,arch=None):
    from release_build_claim import artifact_name
    run,jobs,artifacts=snapshot
    name = "prepared-candidate-package" if arch is None else "prepared-candidate-build-"+arch
    selected=[j for j in jobs if j.get("name")==name]
    policy.require(len(selected)==1,"missing or ambiguous original prepared producer")
    matches=[a for a in artifacts if a.get("name")==artifact_name(claim,arch)]
    policy.require(len(matches)==1,"missing or ambiguous reserved artifact; reconcile original build")
    meta=read_artifact_metadata(api, matches[0], reason="artifact metadata drift")
    return candidate.prepared_artifact_identity(meta,run,selected[0],claim,datetime.now(timezone.utc),arch)


def prepared_metadata(api,claim,arch=None):
    return prepared_identity(api,claim,prepared_snapshot(api,claim),arch)


def read_arch(api,claim,arch,output,original):
    name=f"boxweave-{claim['tag']}-linux-{arch}"
    with tempfile.TemporaryDirectory(prefix="boxweave-original-arch-") as tmp:
        archive=Path(tmp)/"original.zip"
        api.archive(original["artifact_id"],archive)
        extract_verified(archive,original,output,claim["tag"],names={name:candidate.MAX_BINARY})
    from v1_release_manifest import validate_elf
    data=(output/name).read_bytes()
    validate_elf(data,arch)
    return {**original,"binary":{"sha256":candidate.sha(data),"size":len(data)}}


def acquire_arch(api,claim,arch,output):
    return read_arch(api,claim,arch,output,prepared_metadata(api,claim,arch))


def acquire_arch_pair(api, claim, output):
    """Package both original architectures from one complete census.

    Read both identities before any archive, keep the same independent
    metadata/byte verification as acquire_arch, and reject identity reuse.
    """
    snapshot = prepared_snapshot(api, claim)
    identities = {arch: prepared_identity(api, claim, snapshot, arch)
                  for arch in ("amd64", "arm64")}
    for key in ("artifact_id", "job_id"):
        policy.require(len({o[key] for o in identities.values()}) == 2,
                       "reused architecture producer identity")
    proofs = {arch: read_arch(api, claim, arch, output/arch, identities[arch])
              for arch in ("amd64", "arm64")}
    now = datetime.now(timezone.utc)
    policy.require(all(candidate.timestamp(o["expires_at"]) > now for o in proofs.values()),
                   "original architecture artifact expired during acquisition")
    return proofs


def ordinary_rc_producer(api,source,event,base,number):
    """Read one exact ordinary run, allowing completed producer jobs before
    unrelated source/native jobs finish. Never adopt a different attempt."""
    runs=inventory(api,"actions/workflows/quality-gate.yml/runs?event="+event+
                   "&head_sha="+source+"&per_page=100","workflow_runs")
    policy.require(len(runs)==1,"missing or ambiguous ordinary RC source run")
    run=runs[0]
    policy.require(run.get("workflow_id")==411809115 and run.get("event")==event
                   and run.get("path","").split("@",1)[0]==".github/workflows/quality-gate.yml"
                   and run.get("head_sha")==source and run.get("run_attempt")==1
                   and run.get("repository",{}).get("id")==candidate.REPO_ID
                   and run.get("head_repository",{}).get("id")==candidate.REPO_ID,
                   "ordinary RC producer source mismatch")
    if event=="pull_request":
        prs=run.get("pull_requests",[])
        policy.require(len(prs)==1,"ambiguous ordinary RC PR association")
        pr=prs[0]
        policy.require(pr.get("number")==number and pr.get("head",{}).get("sha")==source
                       and pr.get("head",{}).get("repo",{}).get("id")==candidate.REPO_ID
                       and pr.get("base",{}).get("sha")==base and pr.get("base",{}).get("ref")=="v1"
                       and pr.get("base",{}).get("repo",{}).get("id")==candidate.REPO_ID,
                       "ordinary RC PR association mismatch")
    else:
        policy.require(event=="push" and run.get("head_branch")=="v1","wrong protected RC source")
    return run


def acquire_protected_rc1_arch(api, claim, arch, output):
    """Optional exact ordinary CI producer; never wait for a missing producer.

    Ordinary protected CI builds VERSION-rc.1 with the exact protected SHA.
    A Stable or later RC has a different binary identity. An adopted binary
    is subsequently checked and retained by the new reserved release job;
    this origin is not a replacement for its original sealed claim.
    """
    from release_build_claim import validate
    from ci_source_evidence import producer_run, success_step
    validate(claim)
    policy.require(policy.parse_tag(claim["tag"])[1] == 1 and arch in ("amd64", "arm64"),
                   "ordinary CI binary version or architecture does not match")
    source = claim["source"]
    origin=claim.get("rc_origin",{})
    if claim["format"]==2:
        # The checked-out source is allowed to change product code, not the
        # ordinary artifact producer recipe being trusted for adoption.
        # Both source and protected controller trees must be available.
        policy.require(claim["source_version"]==policy.core_tag(policy.parse_tag(claim["tag"])[0])[1:],
                       "ordinary CI embedded VERSION differs")
    pr=origin.get("pr")
    if origin.get("kind")=="branch":
        policy.require(pr is not None,"no original PR producer association")
        event,base="pull_request",pr["base_source"]
        run=ordinary_rc_producer(api,source,event,base,pr["number"])
    else:
        event,base="push",None
        run=ordinary_rc_producer(api,source,event,base,None) if claim["format"]==2 else producer_run(api,source,event,base)
    policy.require(run.get("workflow_id") == 411809115, "wrong ordinary CI producer workflow")
    prefix = "actions/runs/" + positive_id(run["id"])
    jobs = inventory(api, prefix + "/attempts/1/jobs?per_page=100", "jobs")
    name = "distribution-build / v1-linux-" + arch + "-cgobuild"
    matches = [job for job in jobs if job.get("name") == name]
    policy.require(len(matches) == 1, "missing or ambiguous ordinary architecture producer")
    job = matches[0]
    policy.require(success_step(job, "Verify native target, source version, CGO and build exact candidate")
                   and success_step(job, "Run actions/upload-artifact@v4"),
                   "ordinary architecture producer steps not verified")
    arts = inventory(api, prefix + "/artifacts?per_page=100", "artifacts")
    matches = [a for a in arts if a.get("name") == "v1-linux-" + arch + "-candidate"]
    policy.require(len(matches) == 1, "missing or ambiguous ordinary architecture artifact")
    meta = read_artifact_metadata(api, matches[0], reason="ordinary architecture metadata drift")
    identity = candidate.archive_identity(meta, run, 1, job, source, datetime.now(timezone.utc),
                                          max_archive=candidate.MAX_BINARY + 1024*1024)
    proof = read_arch(api, claim, arch, output, identity)
    # No older success after a new attempt, failure or ambiguous run.
    current = api.get(prefix)
    fields=("id", "run_attempt", "head_sha", "workflow_id",
            "event", "path", "head_branch", "repository", "head_repository")
    if claim["format"]==1:
        fields+=("status","conclusion")
    for key in fields:
        policy.require(current.get(key) == run.get(key),
                       "ordinary architecture producer changed during acquisition")
    # While the source workflow is still running, unrelated jobs may
    # change its status. The successful exact architecture job and immutable
    # archive remain the proof; the current attempt/source must not change.
    latest=ordinary_rc_producer(api,source,event,base,pr["number"] if pr else None) if claim["format"]==2 else producer_run(api,source,event,base)
    keys=("id","run_attempt","head_sha","workflow_id","event","path","head_branch","repository","head_repository")
    policy.require(all(latest.get(k)==run.get(k) for k in keys),
                   "ordinary architecture producer changed during acquisition")
    return proof


def bound_prepared_identities(api, claim, index, digest):
    """Re-read only the exact producers in an already bound full seal.

    Initial binding still requires a complete census and all three archives.
    A present but invalid seal index is a hard failure, never a fallback.
    """
    from release_seal_journal import verify
    policy.require(isinstance(index,dict), "invalid bound candidate seal index")
    verify(index, digest)
    policy.require(type(index.get("format")) is int and index["format"] == 1 and index.get("intent_id") == claim["intent_id"]
                   and index.get("build_claim") == claim, "bound seal claim mismatch")
    origins = index.get("architecture_origins")
    policy.require(isinstance(origins, dict) and set(origins) == {"amd64", "arm64"},
                   "invalid bound architecture identities")
    expected = {None: index["original"], **{
        arch: {key: value for key, value in origins[arch].items() if key != "binary"}
        for arch in ("amd64", "arm64")}}
    for key in ("artifact_id", "job_id"):
        ids = [positive_id(value[key]) for value in expected.values()]
        policy.require(len(set(ids)) == 3, "reused architecture producer identity")
    base = "actions/runs/" + positive_id(claim["run_id"])
    run = api.get(base + "/attempts/" + positive_id(claim["attempt"]))
    found = {}
    for arch, old in expected.items():
        job = api.get("actions/jobs/" + positive_id(old["job_id"]))
        meta = api.get("actions/artifacts/" + positive_id(old["artifact_id"]))
        actual = candidate.prepared_artifact_identity(meta, run, job, claim,
                                                       datetime.now(timezone.utc), arch)
        policy.require(actual == old, "bound original producer identity changed")
        found[arch] = actual
    return found.pop(None), found


def acquire_prepared(api,claim,root,output,*,bound_digest=None,bound_index=None):
    from release_build_claim import validate
    validate(claim)
    tag,source=claim["tag"],claim["source"]
    policy.require(bound_digest is None or (isinstance(bound_digest,str) and policy.DIGEST.fullmatch(bound_digest)),
                   "invalid bound candidate seal digest")
    policy.require(policy.git(root,"rev-parse","HEAD").decode().strip()==source,"prepared checkout mismatch")
    if bound_index is not None:
        policy.require(bound_digest is not None, "seal index requires durable bound digest")
        original,identities=bound_prepared_identities(api,claim,bound_index,bound_digest)
    else:
        snapshot=prepared_snapshot(api,claim)
        original=prepared_identity(api,claim,snapshot)
        identities={arch:prepared_identity(api,claim,snapshot,arch) for arch in ("amd64","arm64")}
    # Refuse duplicate producer identities before downloading any large bytes.
    for key in ("artifact_id","job_id"):
        policy.require(len({original[key],*(o[key] for o in identities.values())})==3,
                       "reused architecture producer identity")
    with tempfile.TemporaryDirectory(prefix="boxweave-prepared-artifact-") as tmp:
        d=Path(tmp)
        archive=d/"original.zip"
        api.archive(original["artifact_id"],archive)
        extract_verified(archive,original,output,tag,names=candidate.source_candidate_files(tag,root))
        assets=candidate.asset_identity(output,tag,source,root,source_version=claim.get("source_version"))
        candidate.verify_archive(archive,original,assets)
        origins={}
        for arch in ("amd64","arm64"):
            if bound_digest is None:
                proof=read_arch(api,claim,arch,d/arch,identities[arch])
            else:
                # Only after a durable full seal: re-read original producer
                # metadata and reconstruct the exact same digest from verified
                # package bytes. No separate architecture ZIP download per lane.
                proof={**identities[arch],
                       "binary":assets["files"][f"boxweave-{tag}-linux-{arch}"]}
            policy.require(proof["binary"]==assets["files"][f"boxweave-{tag}-linux-{arch}"],
                           "packaged binary differs from original architecture producer")
            origins[arch]=proof
    now=datetime.now(timezone.utc)
    policy.require(all(candidate.timestamp(o["expires_at"])>now for o in (original,*origins.values())),
                   "original prepared artifact expired during acquisition")
    policy.require(len({original["artifact_id"],*(o["artifact_id"] for o in origins.values())})==3
                   and len({original["job_id"],*(o["job_id"] for o in origins.values())})==3,
                   "reused architecture producer identity")
    seal={"format":1,"intent_id":claim["intent_id"],"assets":assets,"original":original,
          "build_claim":claim,"architecture_origins":origins}
    if bound_digest is not None:
        from release_seal_journal import verify
        verify(seal,bound_digest)
    return seal



def bound_index_from_env(env=None):
    env = os.environ if env is None else env
    raw = env.get("BW_CANDIDATE_SEAL_INDEX", "")
    policy.require(len(raw.encode("utf-8")) <= 65536, "oversized bound candidate seal index")
    if not raw:
        return None
    index = load_json(raw)
    policy.require(isinstance(index, dict), "invalid bound candidate seal index")
    return index


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source")
    p.add_argument("--tag")
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--seal", type=Path, required=True)
    p.add_argument("--prepared",action="store_true",help="use reserved BW_BUILD_CLAIM JSON")
    p.add_argument("--arch",choices=("amd64","arm64"),help="only acquire original architecture input")
    p.add_argument("--run-id", type=int)
    p.add_argument("--wait-seconds", type=int, default=1500)
    a = p.parse_args()
    try:
        policy.require(0 <= a.wait_seconds <= 1800, "invalid wait budget")
        api=Actions(os.environ.get("GH_TOKEN"))
        if a.prepared:
            from release_build_claim import validate
            claim=validate(load_json(os.environ.get("BW_BUILD_CLAIM","")))
            policy.require(a.source in (None,claim["source"]) and a.tag in (None,claim["tag"]),
                           "claim/source/tag mismatch")
            if a.arch:
                seal=acquire_arch(api,claim,a.arch,a.directory)
            else:
                native_job=os.environ.get("GITHUB_JOB") in ("prepared-n2","prepared-s25")
                digest=os.environ.get("BW_CANDIDATE_SEAL_SHA256")
                if native_job:
                    policy.require(digest,"native job requires durable candidate seal")
                seal=acquire_prepared(api,claim,a.root,a.directory,
                                      bound_digest=digest if native_job else None,
                                      bound_index=bound_index_from_env() if native_job else None)
                if digest:
                    from release_seal_journal import verify
                    verify(seal,digest)
        else:
            policy.require(a.source and a.tag and not a.arch,"explicit legacy RC source and tag required")
            seal=acquire_rc(api,a.source,a.tag,a.root,a.directory,a.run_id,a.wait_seconds)
        with a.seal.open("x", encoding="utf-8") as f:
            json.dump(seal, f, sort_keys=True)
        print("ORIGINAL_ARTIFACT_ACQUIRED",seal["artifact_id"] if a.arch else seal["original"]["artifact_id"])
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    try:
        main()
    finally:
        GLOBAL.emit()
