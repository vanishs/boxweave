"""GitHub data/PR adapter for the release intent controller.

The caller supplies an authenticated transport and an exclusive writer session.
Do not wire to a production workflow until isolated permission/trigger tests pass.
Only normal PR merge is supported. No release or rule mutation is implemented.
"""
from __future__ import annotations

import base64
import copy

import release_version_plan as policy
from release_plan import quality_inventory
from release_repository import PRODUCTION, Repository

REPO = "vanishs/boxweave"


def require_sha(value):
    policy.require(isinstance(value, str) and policy.SHA.fullmatch(value), "invalid Git object SHA")
    return value


def branch_name(value):
    policy.require(isinstance(value, str) and value.startswith("release-intent/")
                   and policy.DIGEST.fullmatch(value.removeprefix("release-intent/")),
                   "invalid intent branch")
    return value


class GithubIntentAPI:
    """Transport: get(path),
    pages(path, **query), post(path, json), put(path, json).
    All paths relative to the one repository. Errors propagate unchanged.
    """

    def __init__(self, transport, *, repository=PRODUCTION, rc_root=None, rc_lineage_anchor=None):
        policy.require(isinstance(repository,Repository),"invalid repository adapter")
        actual=getattr(transport,"repository",None)
        policy.require(not isinstance(actual,Repository) or actual==repository,"transport repository mismatch")
        self.repository=repository
        self.http = transport
        policy.require((rc_root is None)==(rc_lineage_anchor is None),"incomplete RC preparation adapter")
        self.rc_root=rc_root
        self.rc_lineage_anchor=require_sha(rc_lineage_anchor) if rc_lineage_anchor is not None else None
        # Only content-addressed Git objects and the discovered PR identity.
        # Mutable protected refs, PR fields and check inventories stay live.
        self._commits = {}
        self._trees = {}
        self._versions = {}
        self._pr_numbers = {}

    def protected_head(self):
        b = self.http.get("branches/v1")
        policy.require(b.get("name") == "v1" and b.get("protected") is True,
                       "v1 protection not established")
        return require_sha(b["commit"]["sha"])

    def verify_rc_preparation(self, plan):
        """Verify the pinned candidate as data, not as a trusted controller."""
        policy.require(self.rc_root is not None,"tag-only RC preparation adapter not enabled")
        from release_rc_source import validate_tag_only_plan,verify_pinned_objects
        from release_controller_recovery import independent_advance
        origin=validate_tag_only_plan(plan,repository=self.repository)
        policy.require(origin["lineage_anchor"]==self.rc_lineage_anchor,
                       "RC lineage differs from independently configured anchor")
        verify_pinned_objects(self.rc_root,origin,repository=self.repository)
        live=self.protected_head()
        independent_advance(self.rc_root,origin["controller_source"],live)
        # The original candidate need not be a protected-branch ancestor.
        # Its tracked VERSION is checked as an immutable regular Git blob.
        policy.require(self.read_version(origin["source"])==plan["source_version"],
                       "pinned RC source VERSION changed")

    def read_branch(self, branch):
        branch_name(branch)
        # Successful complete matching-ref inventory establishes absence,
        # not a 404 which may also hide authorization failures.
        refs=self.http.pages("git/matching-refs/heads/"+branch)
        matches=[r for r in refs if r.get("ref")=="refs/heads/"+branch]
        policy.require(len(matches)<=1,"ambiguous intent ref")
        if not matches:
            return None
        ref=matches[0]
        policy.require(ref.get("ref") == "refs/heads/" + branch
                       and ref.get("object", {}).get("type") == "commit", "invalid intent ref")
        return require_sha(ref["object"]["sha"])

    def commit(self, sha):
        require_sha(sha)
        if sha not in self._commits:
            c = self.http.get("git/commits/" + sha)
            policy.require(c.get("sha") == sha, "wrong commit identity")
            require_sha(c["tree"]["sha"])
            self._commits[sha] = copy.deepcopy(c)
        return copy.deepcopy(self._commits[sha])

    def tree(self, sha):
        require_sha(sha)
        if sha in self._trees:
            return dict(self._trees[sha])
        t = self.http.get("git/trees/" + sha)
        policy.require(t.get("sha") == sha and t.get("truncated") is False
                       and isinstance(t.get("tree"), list), "incomplete Git tree")
        rows = {}
        for e in t["tree"]:
            key = e["path"]
            policy.require(key and "/" not in key and key not in rows, "invalid tree entry")
            rows[key] = (e["mode"], e["type"], require_sha(e["sha"]))
        self._trees[sha] = dict(rows)
        return rows

    def read_version(self, sha):
        entry = self.tree(self.commit(sha)["tree"]["sha"]).get("VERSION")
        policy.require(entry is not None and entry[:2] == ("100644", "blob"), "invalid VERSION entry")
        if entry[2] in self._versions:
            return self._versions[entry[2]]
        b = self.http.get("git/blobs/" + entry[2])
        policy.require(b.get("sha") == entry[2] and b.get("encoding") == "base64"
                       and type(b.get("size")) is int and 0 < b["size"] < 128, "invalid VERSION blob")
        raw = base64.b64decode("".join(b["content"].split()), validate=True)
        policy.require(len(raw) == b["size"], "invalid VERSION size")
        value = raw.decode("ascii").removesuffix("\n")
        core, rc = policy.parse_tag("v" + value)
        policy.require(not rc and raw == (policy.core_tag(core)[1:]+"\n").encode(),
                       "invalid VERSION contents")
        self._versions[entry[2]] = value
        return value

    def verify_version_commit(self, base, candidate, version, *, branch=None):
        c = self.commit(candidate)
        parents = c.get("parents", [])
        if [p.get("sha") for p in parents] != ([base] if branch is None else [base,branch]):
            return False
        old = self.tree(self.commit(base)["tree"]["sha"])
        new = self.tree(c["tree"]["sha"])
        if old.get("VERSION", ())[:2] != ("100644", "blob") or new.get("VERSION", ())[:2] != ("100644", "blob"):
            return False
        old.pop("VERSION")
        new.pop("VERSION")
        return old == new and self.read_version(candidate) == version

    def create_version_branch(self, branch, source, version):
        branch_name(branch)
        core, rc = policy.parse_tag("v"+version)
        policy.require(not rc and self.protected_head() == source and self.read_branch(branch) is None,
                       "stale source or existing intent branch")
        base = self.commit(source)
        policy.require(self.tree(base["tree"]["sha"]).get("VERSION", ())[:2] == ("100644", "blob"),
                       "invalid base VERSION")
        blob = self.http.post("git/blobs", {"content": version+"\n", "encoding": "utf-8"})
        tree = self.http.post("git/trees", {"base_tree": base["tree"]["sha"], "tree": [
            {"path": "VERSION", "mode": "100644", "type": "blob", "sha": require_sha(blob["sha"])}]})
        commit = self.http.post("git/commits", {"message": "chore: prepare BoxWeave " + version,
                    "tree": require_sha(tree["sha"]), "parents": [source]})
        sha = require_sha(commit["sha"])
        policy.require(self.verify_version_commit(source, sha, version)
                       and self.protected_head() == source, "candidate version commit mismatch")
        self.http.post("git/refs", {"ref": "refs/heads/" + branch, "sha": sha})

    def read_pr(self, branch):
        branch_name(branch)
        number = self._pr_numbers.get(branch)
        if number is None:
            found = self.http.pages("pulls", state="all", head=self.repository.name.split("/")[0]+":"+branch, base="v1")
            policy.require(len(found) <= 1, "ambiguous original version PR")
            if not found:
                # Absence is not cached: a subsequent write/readback may create it.
                return None
            number = found[0]["number"]
            policy.require(type(number) is int and number > 0, "invalid PR identity")
        # Never cache mutable PR state or turn a failed direct read into absence.
        p = self.http.get(f"pulls/{number}")
        head, base = p["head"], p["base"]
        key = branch.removeprefix("release-intent/")
        marker = "BoxWeave release intent: " + key
        policy.require(p.get("number") == number and p.get("body") == marker
                       and head["repo"]["full_name"] == self.repository.name and base["repo"]["full_name"] == self.repository.name
                       and head["ref"] == branch and base["ref"] == "v1",
                       "foreign version PR")
        result = {"number": number, "head_ref": head["ref"], "head_sha": require_sha(head["sha"]),
                "base_ref": base["ref"], "base_sha": require_sha(base["sha"]), "repository": self.repository.name,
                "intent_id": key, "state": p["state"], "merged": p["merged"],
                "mergeable": p.get("mergeable"), "merge_state": p.get("mergeable_state"),
                "merge_commit_sha": p.get("merge_commit_sha")}
        self._pr_numbers[branch] = number
        return result

    def create_pr(self, branch, head, intent_id):
        branch_name(branch)
        policy.require(branch == "release-intent/" + intent_id and self.read_branch(branch) == head
                       and self.read_pr(branch) is None, "changed or existing version PR")
        self.http.post("pulls", {"title": "Prepare BoxWeave release version", "head": branch,
                                "base": "v1", "body": "BoxWeave release intent: "+intent_id,
                                "draft": False})

    def check_runs(self, head):
        return quality_inventory(lambda path, collection, **query: self.http.pages(
            path, collection=collection, **query), require_sha(head))

    def merge_pr(self, number, *, expected_head):
        policy.require(type(number) is int and number > 0, "invalid PR number")
        self.http.put(f"pulls/{number}/merge", {"sha": require_sha(expected_head), "merge_method": "merge"})
