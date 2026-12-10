"""Exact two-file metadata PR adapter for post-publication closeout."""
from __future__ import annotations

import base64
import urllib.request

import release_closeout as closeout
import release_publication as publication
import release_publication_http as http
import release_version_plan as policy
from release_intent_github import GithubIntentAPI, branch_name, require_sha
from release_plan import NoRedirect


class CloseoutAPI(GithubIntentAPI):
    def __init__(self, transport, publisher):
        super().__init__(transport)
        self.publisher = publisher
        # Only validated immutable Git blobs, never current refs or public
        # visibility observations. Retain one invocation's content proof.
        self._metadata_blobs = {}
        # No repeated anonymous release or asset readback after PUBLISHED.

    def verify_publication(self,row):
        publication.verify_recorded_publication(self.publisher,row)

    def latest_id(self):
        return self.publisher.authenticated_latest_id()

    def is_ancestor(self,base,head):
        require_sha(base)
        require_sha(head)
        result=self.http.get("compare/"+base+"..."+head)
        return (result.get("status") in ("ahead","identical")
                and result.get("merge_base_commit",{}).get("sha")==base
                and result.get("base_commit",{}).get("sha")==base)

    def read_files(self,sha):
        return self._read_metadata_entries(self.tree(self.commit(sha)["tree"]["sha"]))

    def _read_metadata_entries(self,entries):
        result={}
        for name in (closeout.SELECTOR,closeout.CURRENT):
            entry=entries.get(name)
            if entry is None:
                policy.require(name==closeout.CURRENT,"missing selector")
                result[name]=None
                continue
            policy.require(entry[:2]==("100644","blob"),"metadata is not a regular file")
            digest=entry[2]
            if digest not in self._metadata_blobs:
                b=self.http.get("git/blobs/"+digest)
                policy.require(b.get("sha")==digest and b.get("encoding")=="base64"
                               and type(b.get("size")) is int and 0<b["size"]<=65536,"invalid metadata blob")
                raw=base64.b64decode("".join(b["content"].split()),validate=True)
                policy.require(len(raw)==b["size"],"metadata blob size mismatch")
                self._metadata_blobs[digest]=raw.decode("utf-8")
            result[name]=self._metadata_blobs[digest]
        return result

    def public_files(self):
        result={}
        opener=urllib.request.build_opener(NoRedirect)
        for name in (closeout.SELECTOR,closeout.CURRENT):
            request=urllib.request.Request("https://raw.githubusercontent.com/vanishs/boxweave/v1/"+name,
                                           headers={"Cache-Control":"no-cache","User-Agent":"boxweave-release-closeout"})
            with opener.open(request,timeout=30) as response:
                raw=response.read(65537)
            policy.require(0<len(raw)<=65536,"public metadata outside bound")
            result[name]=raw.decode("utf-8")
        return result

    def verify_commit(self,base,sha,files,branch=None):
        require_sha(base)
        require_sha(sha)
        c=self.commit(sha)
        parents=[p["sha"] for p in c.get("parents",[])]
        if parents!=([base] if branch is None else [base,branch]):
            return False
        before=self.tree(self.commit(base)["tree"]["sha"])
        after=self.tree(c["tree"]["sha"])
        metadata={closeout.SELECTOR,closeout.CURRENT}
        return ({k:v for k,v in before.items() if k not in metadata}==
                {k:v for k,v in after.items() if k not in metadata}
                and self._read_metadata_entries(after)==files)

    def create_branch(self,spec):
        branch=branch_name(spec["branch"])
        base=require_sha(spec["base"])
        policy.require(self.protected_head()==base and self.read_branch(branch) is None,
                       "metadata base changed or branch exists")
        policy.require(set(spec["files"])=={closeout.SELECTOR,closeout.CURRENT},"invalid metadata file set")
        changes=[]
        for name,data in sorted(spec["files"].items()):
            policy.require(isinstance(data,str) and 0<len(data.encode())<=65536,"invalid metadata contents")
            blob=self.http.post("git/blobs",{"content":data,"encoding":"utf-8"})
            changes.append({"path":name,"mode":"100644","type":"blob","sha":require_sha(blob["sha"])})
        tree=self.http.post("git/trees",{"base_tree":self.commit(base)["tree"]["sha"],"tree":changes})
        c=self.http.post("git/commits",{"message":"docs: reconcile verified stable distribution",
                                        "tree":require_sha(tree["sha"]),"parents":[base]})
        sha=require_sha(c["sha"])
        policy.require(self.verify_commit(base,sha,spec["files"]) and self.protected_head()==base,
                       "metadata branch differs from exact plan")
        self.http.post("git/refs",{"ref":"refs/heads/"+branch,"sha":sha})

    def create_pr(self,spec):
        branch=branch_name(spec["branch"])
        policy.require(self.protected_head()==spec["base"] and self.read_branch(branch)==spec["branch_sha"]
                       and self.read_pr(branch) is None and self.verify_commit(spec["base"],spec["branch_sha"],spec["files"]),
                       "metadata PR precondition changed")
        self.http.post("pulls",{"title":"Reconcile verified stable distribution metadata",
                                "head":branch,"base":"v1","body":"BoxWeave release intent: "+spec["key"],"draft":False})
