"""Read-only selection of an exact RC source, independent of its controller.

This module does not grant publication authority, fetch arbitrary URLs, execute
candidate code, reserve a tag, or mutate refs. Callers must run the controller
from protected v1 and provide a previously verified v1 lineage anchor.
"""
from __future__ import annotations

import re
import subprocess
from urllib.parse import quote

import release_version_plan as policy
from release_repository import PRODUCTION, Repository

# The independent v1 history root, observed from the actual v1 commit DAG.
# Do not derive the lineage anchor from an untrusted topic branch.
V1_LINEAGE_ANCHOR = "58a93b9a4348109d9f767e9b04f02e26a5587a77"


def sha(value):
    policy.require(isinstance(value, str) and policy.SHA.fullmatch(value), "invalid RC source identity")
    return value


def branch_name(value):
    # Deliberately accept common development refs, not arbitrary revisions.
    # Full ref validation also rejects traversal, lock suffix and reflog syntax.
    policy.require(isinstance(value, str) and len(value) <= 200
                   and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./+-]*", value)
                   and value not in ("main", "master", "release-intent-journal")
                   and not value.startswith(("refs/", "release/", "release-intent/")),
                   "unsupported RC source branch")
    result = subprocess.run(["git", "check-ref-format", "refs/heads/" + value],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=5)
    policy.require(result.returncode == 0, "invalid RC branch name")
    return value


def positive_pr(value):
    policy.require(type(value) is int and 0 < value < 10**10, "invalid RC PR number")
    return value


def validate_origin(origin, *, repository=PRODUCTION):
    policy.require(isinstance(repository, Repository) and isinstance(origin, dict)
                   and set(origin) == {"format", "kind", "repository", "ref", "source",
                                      "controller_source", "lineage_anchor", "pr"}
                   and type(origin["format"]) is int and origin["format"] == 1
                   and origin["repository"] == repository.plan_identity(),
                   "invalid RC source origin")
    for key in ("source", "controller_source", "lineage_anchor"):
        sha(origin[key])
    ref = origin["ref"]
    policy.require(isinstance(ref, str) and ref.startswith("refs/heads/"), "invalid RC source ref")
    branch = branch_name(ref.removeprefix("refs/heads/"))
    if branch == "v1":
        policy.require(origin["kind"] == "protected-v1" and origin["source"] == origin["controller_source"]
                       and origin["pr"] is None, "invalid protected RC source")
    else:
        policy.require(origin["kind"] == "branch", "invalid experimental RC source kind")
        pr = origin["pr"]
        if pr is not None:
            policy.require(isinstance(pr, dict) and set(pr) == {"number", "base_source"},
                           "invalid RC PR origin")
            positive_pr(pr["number"])
            policy.require(sha(pr["base_source"]) == origin["controller_source"],
                           "RC PR base is not the selected protected controller")
    return origin


def verify_pinned_objects(root, origin, *, repository=PRODUCTION):
    """Verify retained exact Git objects without following the moving branch.

    Suitable for a later resume with already-fetched original objects. It does
    not establish current authorization or permit replacing a missing commit.
    """
    validate_origin(origin, repository=repository)
    try:
        for key in ("source", "controller_source", "lineage_anchor"):
            value = origin[key]
            policy.require(policy.git(root, "rev-parse", value + "^{commit}").decode().strip() == value,
                           "missing pinned RC commit")
        for value in (origin["source"], origin["controller_source"]):
            policy.git(root, "merge-base", "--is-ancestor", origin["lineage_anchor"], value)
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        raise ValueError("pinned RC source is missing or outside verified v1 lineage") from exc
    return origin


def read_branch(api, branch):
    branch_name(branch)
    row = api.request("branches/" + quote(branch, safe=""))
    policy.require(row.get("name") == branch, "RC branch readback mismatch")
    if branch == "v1":
        policy.require(row.get("protected") is True, "protected v1 not established")
    return sha(row.get("commit", {}).get("sha"))


def read_pr(api, number, repository, controller):
    positive_pr(number)
    row = api.request("pulls/" + str(number))
    policy.require(row.get("number") == number and row.get("state") == "open",
                   "RC PR is not the requested open PR")
    head, base = row["head"], row["base"]
    repository.verify(head["repo"])
    repository.verify(base["repo"])
    policy.require(base.get("ref") == "v1" and sha(base.get("sha")) == controller,
                   "RC PR must target the selected protected v1")
    branch = branch_name(head.get("ref"))
    policy.require(branch != "v1", "RC PR must identify a topic branch")
    return branch, sha(head.get("sha"))


def resolve(api, root, controller, lineage_anchor, *, branch=None, pr=None,
            expected_source=None, repository=PRODUCTION):
    """Pin v1, one named branch, or an open same-repository PR at admission.

    The caller supplies a read-only API bound to repository and a full local
    Git history. An optional expected SHA protects an operator's exact source
    selection. A subsequent resume uses the retained origin, not this resolver.
    """
    sha(controller)
    sha(lineage_anchor)
    policy.require(branch is None or pr is None, "choose a branch or PR, not both")
    if expected_source is not None:
        sha(expected_source)
    if branch is not None:
        branch_name(branch)
    if pr is not None:
        positive_pr(pr)
    repository.verify(api.request(""))
    policy.require(policy.git(root, "rev-parse", "HEAD").decode().strip() == controller,
                   "RC selection controller checkout mismatch")
    api.require_protected_head(controller)
    if pr is not None:
        branch, pr_source = read_pr(api, pr, repository, controller)
    else:
        branch = branch or "v1"
        pr_source = None
    candidate = read_branch(api, branch)
    policy.require(pr_source is None or pr_source == candidate, "RC PR and branch head differ")
    policy.require(expected_source is None or expected_source == candidate, "requested RC source changed")
    origin = {"format": 1, "kind": "protected-v1" if branch == "v1" else "branch",
              "repository": repository.plan_identity(), "ref": "refs/heads/" + branch,
              "source": candidate, "controller_source": controller, "lineage_anchor": lineage_anchor,
              "pr": None if pr is None else {"number": pr, "base_source": controller}}
    if repository==PRODUCTION and lineage_anchor==V1_LINEAGE_ANCHOR:
        ensure_retained(root,origin)
    else:
        verify_pinned_objects(root, origin, repository=repository)
    # Detect inconsistent selection before returning the durable pin. Later
    # movement/deletion is fine after the original source has been admitted.
    policy.require(read_branch(api, branch) == candidate, "RC branch changed during selection")
    if pr is not None:
        policy.require(read_pr(api, pr, repository, controller) == (branch, candidate),
                       "RC PR changed during selection")
    api.require_protected_head(controller)
    return origin


def next_rc_tag(core_tag, occupied_tags):
    """Propose next globally unique numeric RC suffix from complete inventory.

    This is not a reservation. The serialized journal must recheck occupancy
    and reserve the tag before any write. Branch RCs, drafts and live original
    reservations occupy sequence numbers just like protected-source RCs.
    """
    core, seq = policy.parse_tag(core_tag)
    policy.require(seq == 0 and isinstance(occupied_tags, (list, tuple, set)),
                   "invalid RC target or occupancy")
    highest = 0
    for tag in occupied_tags:
        other, suffix = policy.parse_tag(tag)
        if other == core:
            policy.require(suffix != 0, "RC target Stable tag is already occupied")
            highest = max(highest, suffix)
    return core_tag + "-rc." + str(highest + 1)


def branch_release_tags(journal, releases, *, repository=PRODUCTION):
    """Exclude experimental RCs from version baselines, never from occupancy.

    Trust only a replay-validated original journal whose exact publication
    capsule and public receipt agree with live release inventory. A visible
    but not reconciled branch RC blocks planning rather than being mistaken
    for a protected release-line RC. Legacy records have no branch origin.
    """
    from release_intent_remote_store import validate_journal
    from release_repository import require_plan
    validate_journal(journal)
    published = {record["tag"]: record for record in releases}
    result = set()
    for row in journal["intents"].values():
        plan = row["plan"]
        require_plan(plan, repository)
        origin = plan.get("rc_origin")
        if origin is None or origin["kind"] != "branch" or row["state"] == "RETIRED":
            continue
        validate_origin(origin, repository=repository)
        tag = plan.get("tag")
        record = published.get(tag)
        if record is None and row["state"] != "PUBLISHED":
            continue
        policy.require(record is not None and row["state"] == "PUBLISHED",
                       "branch RC publication needs original reconciliation")
        policy.release_identity(record)
        capsule, receipt = row["publication"], row["publication_receipt"]
        policy.require(record["prerelease"] is True
                       and record["source"] == origin["source"] == row["merged_source"]
                       and record["id"] == row["release_id"] == receipt["release_id"]
                       and record["manifest_sha256"] == capsule["manifest_sha256"] == receipt["release_json_sha256"]
                       and receipt["tag"] == tag and receipt["source"] == origin["source"],
                       "branch RC public inventory differs from original receipt")
        result.add(tag)
    return result


def validate_tag_only_plan(plan, *, repository=PRODUCTION):
    """New RC mode is explicit and cannot change legacy Stable semantics."""
    origin = validate_origin(plan["rc_origin"], repository=repository)
    policy.require(plan.get("channel") == "rc"
                   and plan.get("candidate_source") == origin["source"]
                   and plan.get("version_mode") == "rc-tag-only-v1"
                   and plan.get("version_change") is False and plan.get("version_pr") is None,
                   "invalid tag-only RC plan")
    source_core, suffix = policy.parse_tag("v" + plan["source_version"])
    policy.require(suffix == 0, "source VERSION must be numeric core")
    if plan["status"] == "proposed":
        core, seq = policy.parse_tag(plan["tag"])
        policy.require(seq > 0 and plan["version"] == policy.core_tag(core)[1:]
                       and plan["binary_version"] == plan["tag"][1:] and source_core <= core,
                       "inconsistent tag-only RC version")
    return origin


def select_dispatch_origin(api, root, controller, selector="", expected_source=""):
    """One human-friendly selector, with no interpretation as a Git revision.

    Empty means protected v1; #42 or 42 selects PR 42, and a nonnumeric
    branch name selects the branch directly. For a uniquely associated open PR, pin its identity
    too so its exact artifact can be reused.
    """
    policy.require(isinstance(selector,str) and isinstance(expected_source,str),
                   "invalid RC source selector")
    expected=expected_source or None
    if re.fullmatch(r"#?[0-9]+",selector):
        policy.require(re.fullmatch(r"#?[1-9][0-9]{0,9}",selector),
                       "invalid RC PR number")
        return resolve(api,root,controller,V1_LINEAGE_ANCHOR,
                       pr=int(selector.removeprefix("#")),expected_source=expected)
    branch=branch_name(selector or "v1")
    if branch!="v1":
        query="pulls?state=open&base=v1&per_page=100&head="+quote("vanishs:"+branch,safe="")
        matches=api.request(query)
        policy.require(isinstance(matches,list) and len(matches)<100,"ambiguous RC branch PR inventory")
        if len(matches)==1:
            origin=resolve(api,root,controller,V1_LINEAGE_ANCHOR,
                           pr=positive_pr(matches[0]["number"]),expected_source=expected)
            policy.require(origin["ref"]=="refs/heads/"+branch,"RC branch PR association changed")
            return origin
        policy.require(not matches,"multiple RC PRs; select exact PR number")
    return resolve(api,root,controller,V1_LINEAGE_ANCHOR,branch=branch,expected_source=expected)


def ensure_retained(root, origin):
    """Fetch only the original exact public Git object if it is not local."""
    validate_origin(origin)
    policy.require(origin["lineage_anchor"]==V1_LINEAGE_ANCHOR,"unexpected production RC lineage")
    from release_controller_recovery import ensure_commit
    for key in ("source","controller_source","lineage_anchor"):
        ensure_commit(root,origin[key])
    return verify_pinned_objects(root,origin)


def journal_from_checkout(root):
    """Exact read-only journal snapshot from the ordinary full v1 checkout."""
    from release_intent_remote_store import MAX_JOURNAL, validate_journal
    from release_plan import load_json
    ref="refs/remotes/origin/release-intent-journal:journal.json"
    policy.require(0<int(policy.git(root,"cat-file","-s",ref))<=MAX_JOURNAL,"invalid original journal size")
    return validate_journal(load_json(policy.git(root,"show",ref)))
