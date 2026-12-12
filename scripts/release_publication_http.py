"""Bounded, repository-scoped publication transport.

No automatic retry of writes, no public edits, no force updates.
The caller owns the durable journal, exclusive writer and approval boundary.
"""
from __future__ import annotations

import re
import http.client
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from ci_read_metrics import GLOBAL, opened, request_class

import release_candidate as candidate
import release_publication as publication
import release_version_plan as policy
from release_plan import API, REPO, MAX_RESPONSE, NoRedirect, load_json, array_pages, matching_refs

NUMBER = r"[1-9][0-9]*"
TAG = r"v1\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?"
SHA = r"[a-f0-9]{40}"
READ = re.compile(r"(?:branches/v1|releases(?:/latest|/tags/"+TAG+r"|/"+NUMBER+r"|/assets/"+NUMBER+r")?|git/matching-refs/tags/"+TAG+r"|git/ref/tags/"+TAG+r"|commits/"+SHA+r"/pulls|pulls/"+NUMBER+r")")
REDIRECT_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com",
                  "github-releases.githubusercontent.com", "github.com"}
UPLOAD = "https://uploads.github.com/repos/"+REPO+"/releases/"
PUBLIC_QUOTA_URL = "https://api.github.com/rate_limit"
PUBLIC_GIT_URL = "https://github.com/"+REPO+".git"
# The exact public ref is observed through Git; only Release and Latest
# require anonymous REST metadata. Public asset bytes remain independent.
PUBLIC_QUOTA_MINIMUM = 2
PUBLIC_QUOTA_WAIT = 600
PUBLIC_READBACK_WAIT = 600


class HttpFailure(RuntimeError):
    def __init__(self, method, status, *, rate_limited=False):
        self.rate_limited=rate_limited
        self.status = status
        self.method = method
        super().__init__(f"Release {method} HTTP {status}; outcome not assumed")


class HTTP:
    def __init__(self, token=None, *, metrics=None, publication_readback=False):
        policy.require(type(publication_readback) is bool,"invalid public readback mode")
        self.publication_readback=publication_readback
        self.public_readback_wait=PUBLIC_READBACK_WAIT if publication_readback else 0
        policy.require(token is None or (isinstance(token,str) and token and not any(c.isspace() for c in token)),
                       "invalid publication credential")
        self.token=token
        self.metrics=metrics if metrics is not None else GLOBAL
        self.opener=urllib.request.build_opener(NoRedirect)

    def _read(self, url, method, payload, auth, limit, accept, redirect, content_type):
        category=("publication-effect" if method!="GET" else
                  ("publication-asset" if auth else "public-asset") if redirect else "publication-metadata")
        with self.metrics.logical(category,"authenticated" if auth else "anonymous"):
            return self._transport(url,method,payload,auth,limit,accept,redirect,content_type,category)

    def _transport(self, url, method, payload, auth, limit, accept, redirect, content_type, category):
        headers={"Accept":accept,"User-Agent":"boxweave-release-publication","X-GitHub-Api-Version":"2022-11-28"}
        if auth:
            policy.require(bool(self.token),"write/read credential unavailable")
            headers["Authorization"]="Bearer "+self.token
        if payload is not None:
            headers["Content-Type"]=content_type
        req=urllib.request.Request(url,data=payload,headers=headers,method=method)
        try:
            # Only GET requests may wait and retry a confirmed rate limit.
            # A generic 403 is never retried or interpreted as absence.
            hops=0
            retries=0
            deadline=time.monotonic()+180
            while hops<4:
                try:
                    observed_auth=request_class(req) if hops else ("authenticated" if auth else "anonymous")
                    with opened(self.opener,req,self.metrics,category,observed_auth,timeout=120) as response:
                        raw=response.read(limit+1)
                    policy.require(len(raw)<=limit,"release response exceeds bound")
                    return raw
                except urllib.error.HTTPError as error:
                    status=error.code
                    response_headers=error.headers or {}
                    target=response_headers.get("Location","")
                    remaining=response_headers.get("X-RateLimit-Remaining","")
                    reset=response_headers.get("X-RateLimit-Reset","")
                    retry_after=response_headers.get("Retry-After","")
                    error.close()
                    if status in (403,429):
                        # Numeric response headers only; never log tokens, body or signed URLs.
                        safe=lambda x: x if isinstance(x,str) and x.isascii() and x.isdecimal() and len(x)<=12 else "unknown"
                        print("RELEASE_API_LIMIT", "status="+str(status),
                              "authenticated="+str(auth), "remaining="+safe(remaining),
                              "reset="+safe(reset), "retry_after="+safe(retry_after),flush=True)
                        delay=None
                        if safe(retry_after)!="unknown":
                            delay=max(1,int(retry_after))
                        if remaining=="0" and safe(reset)!="unknown":
                            until_reset=max(1,int(reset)-int(time.time())+2)
                            delay=max(delay or 0,until_reset)
                        if status==429 and delay is None:
                            delay=60
                        # The independent first public proof may wait a little
                        # longer on a confirmed shared-IP limit. This is a single
                        # invocation-wide budget, not a new per-request hour.
                        # Authenticated calls, asset redirects and writes retain
                        # their original short/no-retry behavior.
                        # Quota preflight owns its single reset wait. Do not
                        # hide extra rate-limit waits inside that observation.
                        budgeted=(self.publication_readback and method=="GET"
                                  and not auth and not redirect
                                  and observed_auth=="anonymous"
                                  and urllib.parse.urlsplit(req.full_url).hostname=="api.github.com"
                                  and req.full_url!=PUBLIC_QUOTA_URL)
                        within_budget=(delay is not None and
                                       (delay<=self.public_readback_wait if budgeted
                                        else delay<=deadline-time.monotonic()))
                        if (method=="GET" and req.get_method()=="GET" and
                                urllib.parse.urlsplit(req.full_url).hostname=="api.github.com"
                                and req.full_url!=PUBLIC_QUOTA_URL and retries<2 and within_budget):
                            if budgeted:
                                self.public_readback_wait-=delay
                                if delay>deadline-time.monotonic():
                                    deadline=time.monotonic()+delay+180
                            retries+=1
                            print("RELEASE_READ_RATE_LIMIT_WAIT",delay,flush=True)
                            self.metrics.wait(category,observed_auth,delay)
                            time.sleep(delay)
                            continue
                    if (status in (500,502,503,504) and method=="GET" and
                            urllib.parse.urlsplit(req.full_url).hostname=="api.github.com" and
                            retries<2 and 2**retries<=deadline-time.monotonic()):
                        self.metrics.wait(category,observed_auth,2**retries)
                        time.sleep(2**retries)
                        retries+=1
                        continue
                    if not (redirect and method=="GET" and status in (301,302,303,307,308)):
                        raise HttpFailure(method,status,rate_limited=status in (403,429) and delay is not None) from None
                    hops+=1
                    parsed=urllib.parse.urlsplit(target)
                    policy.require(parsed.scheme=="https" and parsed.hostname in REDIRECT_HOSTS
                                   and parsed.port in (None,443) and not parsed.username and not parsed.password,
                                   "unexpected asset download redirect")
                    # Signed download: no credentials or API headers are forwarded.
                    req=urllib.request.Request(target,headers={"User-Agent":"boxweave-release-publication"},method="GET")
                except (urllib.error.URLError, TimeoutError, OSError, http.client.IncompleteRead, http.client.RemoteDisconnected):
                    if (method=="GET" and urllib.parse.urlsplit(req.full_url).hostname=="api.github.com" and
                            retries<2 and 2**retries<=deadline-time.monotonic()):
                        self.metrics.wait(category,observed_auth,2**retries)
                        time.sleep(2**retries)
                        retries+=1
                        continue
                    raise RuntimeError("release transport outcome unverified") from None
            raise ValueError("too many asset redirects")
        except (urllib.error.URLError, OSError):
            raise RuntimeError("release transport outcome unverified") from None

    def json(self,path,method="GET",data=None,query=None,public=False):
        allowed=(method=="GET" and (path=="" or READ.fullmatch(path)) or
                 method=="POST" and path in ("git/refs","releases") or
                 method=="PATCH" and re.fullmatch(r"releases/"+NUMBER,path) or
                 method=="DELETE" and re.fullmatch(r"releases/assets/"+NUMBER,path))
        policy.require(allowed and (not public or method=="GET"),"unsupported release endpoint")
        url=API+path if path else API.rstrip("/")
        if query:
            url+="?"+urllib.parse.urlencode(query)
        payload=None if data is None else policy.json_bytes(data)
        policy.require(payload is None or len(payload)<=MAX_RESPONSE,"oversized release request")
        raw=self._read(url,method,payload,not public,MAX_RESPONSE,"application/vnd.github+json",False,"application/json")
        if method=="DELETE":
            policy.require(raw==b"","unexpected delete response")
            return None
        return load_json(raw)

    def public_core_quota(self):
        """One fixed anonymous observation; never send a credential."""
        policy.require(self.token is None,"quota preflight must run without publication credential")
        # GitHub's dedicated rate_limit endpoint does not consume primary
        # quota. It may still be subject to secondary limits.
        self.metrics.limits.pop(("publication-metadata","anonymous"),None)
        raw=self._read(PUBLIC_QUOTA_URL,"GET",None,False,MAX_RESPONSE,
                       "application/vnd.github+json",False,"application/json")
        core=load_json(raw).get("resources",{}).get("core",{})
        policy.require(isinstance(core,dict) and all(type(core.get(k)) is int for k in
                       ("limit","remaining","reset")) and 0<=core["remaining"]<=core["limit"]
                       and core["limit"]>=PUBLIC_QUOTA_MINIMUM and core["reset"]>0,
                       "invalid public verification quota observation")
        # Response headers, when available, are more authoritative than the
        # JSON observation. This is a capacity hint, not a reservation.
        quota=self.metrics.limits.get(("publication-metadata","anonymous"),{})
        remaining=quota.get("remaining")
        reset=quota.get("reset")
        remaining=core["remaining"] if remaining is None else remaining
        reset=core["reset"] if reset is None else reset
        policy.require(0<=remaining<=core["limit"] and reset>0,"invalid public verification quota observation")
        return remaining,reset

    def pages(self,path,public=False):
        if path.startswith("git/matching-refs/"):
            return matching_refs(self.json(path,public=public))
        return array_pages(lambda page: self.json(path,query={"per_page":100,"page":page},public=public))

    def asset(self,aid,limit):
        policy.require(candidate.positive(aid) and candidate.positive(limit) and limit<=candidate.MAX_BINARY,
                       "invalid asset read")
        return self._read(API+f"releases/assets/{aid}","GET",None,True,limit,
                          "application/octet-stream",True,"application/octet-stream")

    def public_asset(self,tag,name):
        policy.parse_tag(tag)
        limit=candidate.candidate_files(tag,licenses=True).get(name)
        policy.require(limit is not None,"unexpected public asset")
        url=f"https://github.com/{REPO}/releases/download/{tag}/{name}"
        return self._read(url,"GET",None,False,limit,"application/octet-stream",True,"application/octet-stream")

    def upload(self,rid,path,limit):
        policy.require(candidate.positive(rid),"invalid draft release ID")
        candidate.file_hash(path,limit)
        raw=path.read_bytes()
        policy.require(0<len(raw)<=limit,"invalid upload bytes")
        url=UPLOAD+str(rid)+"/assets?"+urllib.parse.urlencode({"name":path.name})
        reply=self._read(url,"POST",raw,True,MAX_RESPONSE,"application/vnd.github+json",False,"application/octet-stream")
        return load_json(reply)


def wait_for_public_quota(http):
    """Bounded same-runner preflight, before the short-lived App token exists.

    Never spin on a depleted pool or treat a quota observation as public
    visibility proof. At most two observations separated by one reset wait.
    """
    try:
        remaining,reset=http.public_core_quota()
        print("RELEASE_PUBLIC_QUOTA", "remaining="+str(remaining), "reset="+str(reset),flush=True)
        if remaining>=PUBLIC_QUOTA_MINIMUM:
            return
        delay=max(1,reset-int(time.time())+2)
    except HttpFailure as exc:
        # The quota endpoint is free of primary charge but is not immune to
        # secondary throttles. Honor only an explicitly observed retry/reset.
        if exc.method!="GET" or not exc.rate_limited:
            raise
        quota=http.metrics.limits.get(("publication-metadata","anonymous"),{})
        delays=[]
        if quota.get("retry_after") is not None:
            delays.append(max(1,quota["retry_after"]))
        if quota.get("remaining")==0 and quota.get("reset") is not None:
            delays.append(max(1,quota["reset"]-int(time.time())+2))
        if not delays:
            raise
        delay=max(delays)
    if delay>PUBLIC_QUOTA_WAIT:
        print("RELEASE_PUBLIC_QUOTA_DEFER","wait_required_s="+str(delay),
              "max_wait_s="+str(PUBLIC_QUOTA_WAIT),flush=True)
        raise ValueError("public verification quota unavailable")
    print("RELEASE_PUBLIC_QUOTA_WAIT",delay,flush=True)
    http.metrics.wait("publication-metadata","anonymous",delay)
    time.sleep(delay)
    remaining,reset=http.public_core_quota()
    print("RELEASE_PUBLIC_QUOTA", "remaining="+str(remaining), "reset="+str(reset),flush=True)
    policy.require(remaining>=PUBLIC_QUOTA_MINIMUM,"public verification quota unavailable")


def public_git_tag(tag):
    """Observe the exact public ref without credentials or inherited Git config.

    This is the normal direct-ref read, not a fallback on REST throttling.
    Publication also independently requires the authenticated ref to be a
    commit and compares both observations to the original sealed source.
    """
    policy.parse_tag(tag)
    ref="refs/tags/"+tag
    with tempfile.TemporaryDirectory(prefix="boxweave-public-ref-") as directory:
        env={"PATH":os.environ.get("PATH",os.defpath),"HOME":directory,
             "XDG_CONFIG_HOME":directory,"LC_ALL":"C","GIT_CONFIG_NOSYSTEM":"1",
             "GIT_CONFIG_GLOBAL":os.devnull,"GIT_TERMINAL_PROMPT":"0"}
        try:
            result=subprocess.run(
                ["git","-c","credential.helper=","-c","http.extraHeader=",
                 "-c","http.followRedirects=false","ls-remote","--exit-code",
                 "--tags",PUBLIC_GIT_URL,ref,ref+"^{}"],
                cwd=directory,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                timeout=30,check=False)
        except (OSError,subprocess.SubprocessError):
            raise RuntimeError("public Git tag observation unavailable") from None
    if result.returncode==2 and not result.stdout:
        return None
    if result.returncode!=0:
        raise RuntimeError("public Git tag observation unavailable")
    try:
        lines=result.stdout.decode("ascii").splitlines()
        rows=[line.split("\t") for line in lines]
    except (UnicodeError,AttributeError):
        raise ValueError("invalid public Git tag observation") from None
    policy.require(all(len(row)==2 and policy.SHA.fullmatch(row[0])
                       and row[1] in (ref,ref+"^{}") for row in rows),
                   "invalid public Git tag observation")
    policy.require(not any(row[1]==ref+"^{}" for row in rows),
                   "non-direct public release tag")
    policy.require(len(rows)==1 and rows[0][1]==ref,
                   "ambiguous or missing public Git tag observation")
    print("RELEASE_PUBLIC_TAG_GIT=EXACT_REF",flush=True)
    return rows[0][0]


def verified_pr_delta(http,root,base,source):
    """Use actual first-parent commits, not title regexes or guessed PR numbers."""
    policy.require(policy.SHA.fullmatch(base) and policy.SHA.fullmatch(source),"invalid PR delta source")
    policy.require(subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",base,source],
                                  capture_output=True,timeout=30).returncode==0,"stable baseline not ancestor")
    commits=policy.git(root,"rev-list","--first-parent",base+".."+source).decode().splitlines()
    policy.require(len(commits)<=1000 and all(policy.SHA.fullmatch(x) for x in commits),"PR delta too large; review explicitly")
    result={}
    for sha in commits:
        for pr in http.pages("commits/"+sha+"/pulls"):
            if pr.get("merge_commit_sha")!=sha or not pr.get("merged_at"):
                continue
            number=pr.get("number")
            policy.require(candidate.positive(number),"invalid associated PR")
            detail=http.json("pulls/"+str(number))
            policy.require(detail.get("number")==number and detail.get("merged") is True
                           and detail.get("merge_commit_sha")==sha and detail.get("base",{}).get("ref")=="v1"
                           and detail["base"].get("repo",{}).get("full_name")==REPO,
                           "associated PR provenance mismatch")
            result[number]={"number":number,"title":detail["title"],"base_ref":"v1",
                            "merged":True,"merge_commit_sha":sha}
    policy.require(len(result)<=200,"too many PR notes; review explicitly")
    return sorted(result.values(),key=lambda x:x["number"])


class Publisher:
    def __init__(self,http,approval,verify_candidate,*,installation_proof=None):
        self.http=http
        self.approval=approval
        self.verify_candidate=verify_candidate
        self.installation_proof=installation_proof
        self.controller_guard=None
        self.candidate_root=None
        self.native_authorization=None
        self.rc_context=None
        # One invocation only. Keep a byte-verification result only when
        # GitHub supplies the matching digest in a fresh exact asset record.
        self._verified_uploads={}

    def require_authorized(self,approval):
        policy.require(self.approval is not None and approval==self.approval,"publication authorization missing or changed")
        if self.installation_proof is not None:
            from release_intent_http import Transport
            from release_repository import PRODUCTION
            proof=self.installation_proof
            policy.require(isinstance(proof,Transport) and proof.repository==PRODUCTION
                           and proof._token==self.http.token,"publication credential mismatch")
            proof.require_installation_proof()
            return
        repo=self.http.json("")
        policy.require(repo.get("id")==candidate.REPO_ID and repo.get("full_name")==REPO
                       and repo.get("permissions",{}).get("push") is True,"publication repo write access unverified")

    def verify_accepted_candidate(self,report,directory,root):
        self.verify_candidate(report,directory,root)

    def protected_head(self):
        branch=self.http.json("branches/v1")
        sha=branch.get("commit",{}).get("sha","")
        policy.require(branch.get("name")=="v1" and branch.get("protected") is True and policy.SHA.fullmatch(sha),
                       "protected head not established")
        return sha

    def find_release(self,tag):
        policy.parse_tag(tag)
        matches=[r for r in self.http.pages("releases") if r.get("tag_name")==tag]
        policy.require(len(matches)<=1,"ambiguous release inventory")
        return matches[0] if matches else None

    def _tag(self,tag,public):
        policy.parse_tag(tag)
        rows=self.http.pages("git/matching-refs/tags/"+tag,public=public)
        # Prefix matches include RC variants; exact ref only.
        matches=[r for r in rows if r.get("ref")=="refs/tags/"+tag]
        policy.require(len(matches)<=1,"ambiguous tag ref")
        if not matches:
            return None
        obj=matches[0].get("object",{})
        policy.require(obj.get("type")=="commit" and policy.SHA.fullmatch(obj.get("sha","")),"non-direct release tag")
        return obj["sha"]

    def release_by_id(self,rid):
        policy.require(candidate.positive(rid),"invalid recorded release ID")
        return self.http.json("releases/"+str(rid))

    def recorded_tag(self,tag):
        policy.parse_tag(tag)
        row=self.http.json("git/ref/tags/"+tag)
        obj=row.get("object",{})
        policy.require(row.get("ref")=="refs/tags/"+tag and obj.get("type")=="commit"
                       and policy.SHA.fullmatch(obj.get("sha","")),"recorded tag identity changed")
        return obj["sha"]

    def read_tag(self,tag):
        # Before tag creation, matching refs establish authoritative
        # absence. Once the original release ID is bound, an absent or
        # failed exact-ref read is a conflict, never a new-tag invitation.
        if candidate.positive(getattr(self,"rid",None)):
            policy.require(self.value["tag"]==tag,"foreign bound release tag")
            return self.recorded_tag(tag)
        return self._tag(tag,False)
    def public_tag(self,tag): return public_git_tag(tag)

    def authenticated_latest_id(self):
        """Effect precondition: stable Latest from the scoped authenticated API."""
        latest=self.http.json("releases/latest")
        policy.require(candidate.positive(latest.get("id")) and latest.get("draft") is False
                       and latest.get("prerelease") is False,
                       "authenticated stable Latest unverified")
        return latest["id"]

    def latest_id(self):
        """Independent public Latest comparison after visibility, not a draft guard."""
        auth=self.authenticated_latest_id()
        pub=self.http.json("releases/latest",public=True)
        policy.require(candidate.positive(pub.get("id")) and pub.get("draft") is False
                       and pub.get("prerelease") is False,"Latest readback disagreement")
        if pub["id"]!=auth:
            raise publication.LatestDisagreement(auth,pub["id"])
        return pub["id"]

    def public_release(self,tag):
        policy.parse_tag(tag)
        try:
            return self.http.json("releases/tags/"+tag,public=True)
        except HttpFailure as exc:
            if exc.method=="GET" and exc.status==404:
                return None
            raise

    def public_bytes(self,tag,name): return self.http.public_asset(tag,name)
    def asset_bytes(self,aid): return self.http.asset(aid,candidate.MAX_BINARY)

    def verify_authenticated_asset(self,asset,expected):
        """Reuse a byte check only under unchanged authenticated metadata.

        Every caller still reads and validates the live draft/public inventory.
        Missing digests always require a download. Public byte readback never
        uses this invocation-local cache, and no cache survives resume.
        """
        aid=asset["id"]
        identity=policy.fingerprint({k:asset.get(k) for k in
            ("id","name","state","size","digest","created_at","updated_at","url")})
        reusable=asset.get("digest")=="sha256:"+expected["sha256"]
        if reusable and self._verified_uploads.get(aid)==identity:
            return
        self._verified_uploads.pop(aid,None)
        raw=self.asset_bytes(aid)
        policy.require(len(raw)==expected["size"] and candidate.sha(raw)==expected["sha256"],
                       "remote asset bytes mismatch: "+asset["name"])
        if reusable:
            self._verified_uploads[aid]=identity

    def require_candidate_source(self,source):
        if self.rc_context is not None:
            from release_rc_distribution import controller_context
            from release_controller_recovery import head
            root,row,env=self.rc_context
            policy.require(row["merged_source"]==source and self.candidate_root is not None
                           and head(self.candidate_root)==source,"RC candidate data changed")
            controller_context(root,row,env,self)
            return
        live=self.protected_head()
        if self.candidate_root is None:
            policy.require(live==source,"protected source changed")
        else:
            from release_controller_recovery import head,independent_advance
            policy.require(head(self.candidate_root)==source,"pinned candidate checkout changed")
            independent_advance(self.candidate_root,source,live)

    def require_effect_source(self,source):
        if self.native_authorization is not None:
            self.native_authorization()
        if self.controller_guard is None:
            self.require_candidate_source(source)
        else:
            self.controller_guard.before_effect(source)

    def create_tag(self,tag,source):
        self.require_authorized(self.approval)
        policy.parse_tag(tag)
        policy.require(policy.SHA.fullmatch(source)
                       and self.find_release(tag) is None and self.read_tag(tag) is None,"tag creation precondition changed")
        self.require_effect_source(source)
        self.http.json("git/refs","POST",{"ref":"refs/tags/"+tag,"sha":source})

    def create_draft(self,tag,source,body,prerelease):
        self.require_authorized(self.approval)
        _,rc=policy.parse_tag(tag)
        policy.require(prerelease is bool(rc)
                       and self.read_tag(tag)==source and self.find_release(tag) is None,"draft creation precondition changed")
        self.require_effect_source(source)
        self.http.json("releases","POST",{"tag_name":tag,"target_commitish":source,"name":"BoxWeave "+tag,
                                         "body":body,"draft":True,"prerelease":prerelease,"make_latest":"false"})

    def bind(self,value,rid):
        self.value=value
        self.rid=rid

    def _draft(self,rid):
        self.require_authorized(self.approval)
        policy.require(rid==self.rid and candidate.positive(rid),"foreign draft ID")
        value=self.value
        if self.controller_guard is None:
            self.require_effect_source(value["source"])
        else:
            self.controller_guard.check(value["source"])
        policy.require(self.authenticated_latest_id()==value["previous_latest_id"],
                       "draft mutation precondition changed")
        # One fresh exact tag observation after the live release read.
        # The surrounding effect guards and the second final visibility
        # inventory after byte verification remain independent.
        return publication.inventory(self.release_by_id(rid),value,draft=True,known_id=rid,
                                     tag_source=self.read_tag(value["tag"]))

    def delete_starter(self,rid,aid):
        inv=self._draft(rid)
        policy.require(sum(a["id"]==aid and a.get("state")=="starter" and a.get("size")==0 for a in inv.values())==1,
                       "not an exact empty starter")
        self.require_effect_source(self.value["source"])
        self.http.json("releases/assets/"+str(aid),"DELETE")

    def upload(self,rid,path):
        inv=self._draft(rid)
        value=self.value
        policy.require(path.name in value["files"] and path.name not in inv,"foreign or occupied upload")
        expected=value["files"][path.name]
        policy.require(path.stat().st_size==expected["size"] and candidate.file_hash(path,expected["size"])==expected["sha256"],
                       "upload bytes changed")
        self.require_effect_source(value["source"])
        self.http.upload(rid,path,expected["size"])

    def publish_draft(self,rid,make_latest):
        inv=self._draft(rid)
        policy.require(make_latest is (not self.value["prerelease"]) and set(inv)==set(self.value["files"]),
                       "visibility precondition changed")
        publication.verify_assets(self,inv,self.value)
        # Re-read after the potentially long byte downloads, before PATCH.
        latest=self._draft(rid)
        policy.require(latest==inv,"draft changed during final asset verification")
        if self.controller_guard is not None:
            self.controller_guard.before_visibility()
        self.require_effect_source(self.value["source"])
        self.http.json("releases/"+str(rid),"PATCH",{"draft":False,"make_latest":"true" if make_latest else "false"})
