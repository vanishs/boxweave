"""Versioned semantic work and effect identities. No model or GitHub writes."""
import hashlib
import json
import re

from gate import KINDS, EXCLUDED_USERS, allowed_author

SCHEMA = 2
REVIEW_BOTS = {"copilot-pull-request-reviewer", "coderabbitai"}
REVIEW_UNAVAILABLE = re.compile(r"unable to review|quota limit|reached (?:their|your) (?:monthly )?quota|review limit reached|reviews paused", re.I)
COMMANDS = {"/triage", "/triage reassess", "/triage mute", "/triage unmute"}
MODES = {"preview", "apply"}
PURPOSES = {"ordinary", "reassess", "release"}
EFFECTS = {"label", "comment", "close", "mute", "move", "board", "ci"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("utf-8")).hexdigest()


def positive(value, maximum=9223372036854775807):
    return type(value) is int and 0 < value <= maximum


def target(kind, number):
    if kind not in KINDS or not positive(number, 2147483647):
        raise ValueError("invalid work target")
    return kind, number


def context(mode="preview", purpose="ordinary", context_id=0):
    if mode not in MODES or purpose not in PURPOSES:
        raise ValueError("invalid work context")
    if purpose == "ordinary":
        if type(context_id) is not int or context_id != 0:
            raise ValueError("ordinary context cannot have an ID")
    elif not positive(context_id):
        raise ValueError("reassessment/release needs a verified positive ID")
    return mode, purpose, context_id


def last_human_comment(report):
    comments = report.get("comments") or {}
    nodes = comments.get("nodes")
    if not isinstance(nodes, list):
        raise ValueError("missing prepared comments")
    for comment in reversed(nodes):
        if not isinstance(comment, dict):
            raise ValueError("malformed comment")
        body = comment.get("body")
        if not allowed_author(comment.get("author")):
            continue
        if not isinstance(body, str):
            raise ValueError("missing human comment body")
        if body.strip().casefold() in COMMANDS:
            continue
        if not isinstance(comment.get("id"), str) or not comment["id"]:
            raise ValueError("missing human comment identity")
        return [comment["id"], comment["author"]["login"].casefold(), body]
    if (comments.get("pageInfo") or {}).get("hasPreviousPage") is True:
        # A bot-only recent window cannot establish absence of older humans.
        raise ValueError("human revision outside bounded comment history")
    return None


def current_reviews(report):
    head = report["headRefOid"]
    connection = report.get("findings", report.get("reviews")) or {}
    nodes = connection.get("nodes", [])
    if not isinstance(nodes, list):
        raise ValueError("invalid PR review history")
    latest = {}
    for review in nodes:
        if not isinstance(review, dict):
            raise ValueError("invalid PR review")
        author = review.get("author") or {}
        login = author.get("login")
        if not isinstance(login, str) or not login:
            continue
        login = login.casefold()
        if login in EXCLUDED_USERS:
            continue
        role = author.get("__typename")
        known_bot = role == "Bot" and login.removesuffix("[bot]") in REVIEW_BOTS
        if not (known_bot or (role == "User" and not login.endswith("[bot]"))):
            continue
        if (review.get("commit") or {}).get("oid") != head or review.get("state") not in {
                "APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED"}:
            continue
        body = review.get("body") or ""
        findings = (review.get("comments") or {}).get("nodes", [])
        if not isinstance(body, str) or not isinstance(findings, list):
            raise ValueError("invalid review content")
        if known_bot and not findings and REVIEW_UNAVAILABLE.search(body):
            continue
        if review["state"] == "COMMENTED" and not body.strip() and not findings:
            continue
        submitted = review.get("submittedAt")
        if not isinstance(submitted, str) or not submitted:
            continue
        # Submitted review content and findings, not check/mergeability churn.
        entry = [submitted, review.get("state"), body, findings]
        if login not in latest or submitted >= latest[login][0]:
            latest[login] = entry
    return latest


def semantic_revision(kind, number, snapshot):
    target(kind, number)
    report = snapshot["report"][0]
    if report.get("number") != number or not isinstance(report.get("id"), str) or not report["id"]:
        raise ValueError("prepared report identity mismatch")
    if not allowed_author(report.get("author")) or report.get("closed") is not False:
        raise ValueError("ineligible prepared report")
    if not all(isinstance(report.get(field), str) for field in ("title", "body")):
        raise ValueError("missing report content")
    reopen = None
    if kind != "discussion":
        history = (report.get("reopenHistory") or {}).get("nodes")
        if not isinstance(history, list) or len(history) > 1:
            raise ValueError("missing/invalid reopen generation")
        if history:
            reopen = history[0].get("id")
            if not isinstance(reopen, str) or not reopen:
                raise ValueError("invalid reopen identity")
    revision = {"target_id": report["id"], "author": report["author"]["login"].casefold(),
                "title": report["title"], "body": report["body"],
                "human": last_human_comment(report), "reopen": reopen,
                "thread": report.get("reply_to")}
    if kind == "pull_request":
        if (report.get("baseRefName") != "v1" or report.get("isDraft") is not False
                or not re.fullmatch(r"[0-9a-f]{40}", report.get("headRefOid", ""))):
            raise ValueError("ineligible prepared PR")
        revision["head"] = report["headRefOid"]
        revision["reviews"] = current_reviews(report)
    return digest(revision)


def work_identity(kind, number, snapshot, mode="preview", purpose="ordinary", context_id=0):
    kind, number = target(kind, number)
    mode, purpose, context_id = context(mode, purpose, context_id)
    if purpose == "release" and kind != "issue":
        raise ValueError("release settlement targets issues only")
    revision = semantic_revision(kind, number, snapshot)
    work = digest([SCHEMA, kind, number, revision, mode, purpose, context_id])
    return {"schema": SCHEMA, "kind": kind, "number": number, "revision_sha256": revision,
            "work_sha256": work, "mode": mode, "purpose": purpose, "context_id": context_id}


def effect_identity(work_sha256, operation, discriminator):
    """P1/P3/P4 use this for individual desired effects, not AI calls."""
    if (not isinstance(work_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", work_sha256)
            or operation not in EFFECTS or not isinstance(discriminator, str)
            or not discriminator or len(discriminator) > 512):
        raise ValueError("invalid effect identity")
    return digest([SCHEMA, work_sha256, operation, discriminator])
