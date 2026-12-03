#!/usr/bin/env python3
"""Durable release-intent and protected version PR controller.

No release upload, tag publication or branch-protection changes. A storage
adapter must implement compare-and-swap; the GitHub adapter is a later boundary.
"""
from __future__ import annotations

import copy
import hashlib

import release_version_plan as policy

FORMAT = 1
STATES = ("PLANNED", "BRANCH_PENDING", "BRANCH_READY", "PR_PENDING", "PR_READY",
          "MERGE_PENDING", "SOURCE_READY", "NO_RELEASE", "BLOCKED", "PUBLISHING", "PUBLISHED")
CHECK_APP = 15368


def digest(value):
    return hashlib.sha256(policy.json_bytes(value)).hexdigest()


def new_intent(plan, *, run_id, actor):
    policy.require(type(run_id) is int and run_id > 0 and isinstance(actor, str) and actor,
                   "missing invocation identity")
    policy.require(plan.get("status") in ("proposed", "no_release")
                   and plan.get("inventory_scope") == "authenticated", "not an actionable plan")
    source = plan.get("candidate_source", "")
    policy.require(policy.SHA.fullmatch(source), "invalid source")
    intent = {"format": FORMAT, "run_id": run_id, "actor": actor,
              "source": source, "plan": copy.deepcopy(plan), "plan_sha256": digest(plan)}
    if plan["status"] == "no_release":
        state = "NO_RELEASE"
        key = digest({"source": source, "status": "no_release"})
    else:
        tag = plan.get("tag")
        core, rc = policy.parse_tag(tag)
        policy.require(plan.get("version") == policy.core_tag(core)[1:]
                       and plan.get("channel") == ("rc" if rc else "stable")
                       and plan.get("binary_version") == tag[1:], "inconsistent version plan")
        policy.require(type(plan.get("version_change")) is bool, "missing version-change decision")
        spec = plan.get("version_pr")
        if plan["version_change"]:
            policy.require(spec == {"base": "v1", "expected_base_sha": source,
                                    "files": {"VERSION": plan["version"] + "\n"}}, "unexpected version PR files")
        else:
            policy.require(spec is None, "unexpected version PR")
        state = "PLANNED"
        key = digest({"source": source, "tag": tag, "plan_sha256": intent["plan_sha256"]})
    return {**intent, "intent_id": key, "state": state, "revision": 0,
            "branch": "release-intent/" + key, "history": []}


def validate_intent(record):
    policy.require(record.get("format") == FORMAT and record.get("state") in STATES
                   and type(record.get("revision")) is int and record["revision"] >= 0,
                   "invalid intent state")
    original = new_intent(record["plan"], run_id=record["run_id"], actor=record["actor"])
    for key in ("source", "plan_sha256", "intent_id", "branch"):
        policy.require(record.get(key) == original[key], "intent identity mismatch")
    history = record.get("history")
    policy.require(isinstance(history, list) and len(history) == record["revision"]
                   and all(isinstance(row, dict) and row.get("revision") == i
                           for i, row in enumerate(history, 1)), "invalid intent history")
    return record


def transition(store, record, state, **facts):
    policy.require(state in STATES, "invalid transition")
    updated = {**record, **facts, "state": state, "revision": record["revision"] + 1}
    updated["history"] = [*record["history"], {"revision": updated["revision"], "state": state, **facts}]
    store.cas(record["intent_id"], record["revision"], updated)
    return updated


def admit(store, plan, *, run_id, actor):
    """An atomic store must reserve the tag across distinct intents."""
    proposed = new_intent(plan, run_id=run_id, actor=actor)
    existing = store.create_or_get(proposed)
    validate_intent(existing)
    policy.require(existing["intent_id"] == proposed["intent_id"], "another intent owns the tag")
    return existing


def check_quality(checks, head):
    """Only genuine completed exact-head GitHub Actions required check."""
    policy.require(isinstance(checks, list), "missing required check inventory")
    matches = [c for c in checks if c.get("name") == "quality-gate"
               and c.get("head_sha") == head and c.get("app", {}).get("id") == CHECK_APP]
    if not matches:
        return "waiting"
    # Do not select an older successful retry while a later check is running.
    policy.require(all(type(c.get("id")) is int for c in matches), "invalid check identity")
    newest = max(matches, key=lambda c: c["id"])
    if newest.get("status") != "completed":
        return "waiting"
    return "passed" if newest.get("conclusion") == "success" else "failed"


def check_pr(pr, record, head):
    policy.require(isinstance(pr, dict) and type(pr.get("number")) is int
                   and pr["number"] > 0 and pr.get("head_ref") == record["branch"]
                   and pr.get("head_sha") == head and pr.get("base_ref") == "v1"
                   and pr.get("repository") == "vanishs/boxweave"
                   and pr.get("intent_id") == record["intent_id"],
                   "foreign or changed version PR")
    return pr


def exact_merge(api, record, pr):
    merge = pr.get("merge_commit_sha")
    policy.require(pr.get("merged") is True and isinstance(merge, str) and policy.SHA.fullmatch(merge),
                   "merge result unverified")
    policy.require(api.protected_head() == merge, "v1 advanced after merge; replan required")
    policy.require(api.verify_version_commit(record["source"], merge, record["plan"]["version"]),
                   "merged source contains unexpected changes")
    return merge


def advance(store, api, record):
    """Advance at most one durable stage. No replay of unobserved effects.

    API contracts: read_branch/read_pr return None only for authoritative absence.
    Mutations must return without implying success; all results read back. The
    store serializes each intent and reserves its tag across intents.
    """
    validate_intent(record)
    state = record["state"]
    if state in ("NO_RELEASE", "SOURCE_READY", "BLOCKED", "PUBLISHING", "PUBLISHED"):
        return record
    # An already merged PR must be reconciled before checking old base head.
    if state == "MERGE_PENDING":
        pr = check_pr(api.read_pr(record["branch"]), record, record["branch_sha"])
        policy.require(pr["number"] == record["pr_number"], "merge PR identity changed")
        if pr.get("merged") is True:
            return transition(store, record, "SOURCE_READY", merged_source=exact_merge(api, record, pr))
    if api.protected_head() != record["source"]:
        return transition(store, record, "BLOCKED", reason="Protected v1 head changed; replan")
    if state == "PLANNED":
        if not record["plan"]["version_change"]:
            policy.require(api.read_version(record["source"]) == record["plan"]["version"],
                           "VERSION does not match proposal")
            return transition(store, record, "SOURCE_READY", merged_source=record["source"])
        return transition(store, record, "BRANCH_PENDING")
    if state == "BRANCH_PENDING":
        observed = api.read_branch(record["branch"])
        if observed is None:
            api.create_version_branch(record["branch"], record["source"], record["plan"]["version"])
            observed = api.read_branch(record["branch"])
        policy.require(isinstance(observed, str) and policy.SHA.fullmatch(observed)
                       and api.verify_version_commit(record["source"], observed, record["plan"]["version"]),
                       "branch contains unexpected changes")
        return transition(store, record, "BRANCH_READY", branch_sha=observed)
    if state == "BRANCH_READY":
        return transition(store, record, "PR_PENDING")
    if state == "PR_PENDING":
        pr = api.read_pr(record["branch"])
        if pr is None:
            api.create_pr(record["branch"], record["branch_sha"], record["intent_id"])
            pr = api.read_pr(record["branch"])
        check_pr(pr, record, record["branch_sha"])
        policy.require(pr.get("state") == "open" and not pr.get("merged"), "version PR not open")
        return transition(store, record, "PR_READY", pr_number=pr["number"])
    if state in ("PR_READY", "MERGE_PENDING"):
        pr = check_pr(api.read_pr(record["branch"]), record, record["branch_sha"])
        policy.require(pr.get("number") == record["pr_number"] and pr.get("state") == "open"
                       and pr.get("base_sha") == record["source"], "PR changed or base drifted")
        check = check_quality(api.check_runs(record["branch_sha"]), record["branch_sha"])
        if check == "failed":
            return transition(store, record, "BLOCKED", reason="Required quality-gate failed")
        if check != "passed" or pr.get("mergeable") is not True or pr.get("merge_state") != "clean":
            return record
        if state == "PR_READY":
            return transition(store, record, "MERGE_PENDING")
        # Normal protected merge with explicit expected head SHA, no bypass.
        api.merge_pr(record["pr_number"], expected_head=record["branch_sha"])
        pr = check_pr(api.read_pr(record["branch"]), record, record["branch_sha"])
        return transition(store, record, "SOURCE_READY", merged_source=exact_merge(api, record, pr))
    raise ValueError("unsupported intent state")
