"""Fail-closed triage eligibility, independent of Copilot and its prompts."""
import json
import os
import pathlib
import subprocess
import sys

REPOSITORY = "vanishs/boxweave"
REPOSITORY_ID = 1428014084
EXCLUDED_USERS = frozenset({"vanishs"})
KINDS = {"issue": "issue", "pull_request": "pullRequest", "discussion": "discussion"}
COMMANDS = {"/triage", "/triage reassess"}


def allowed_author(author):
    login = (author or {}).get("login")
    role = (author or {}).get("type", (author or {}).get("__typename"))
    return (isinstance(login, str) and bool(login)
            and login.casefold() not in EXCLUDED_USERS
            and not login.casefold().endswith("[bot]") and role == "User")


def lookup_author(kind, number):
    field = KINDS[kind]
    query = ("query($number:Int!){repository(owner:\"vanishs\",name:\"boxweave\")"
             "{" + field + "(number:$number){author{login __typename}}}}")
    result = json.loads(subprocess.check_output(
        ["gh", "api", "graphql", "-f", "query=" + query, "-F", f"number={number}"],
        stderr=subprocess.DEVNULL, timeout=20))
    if result.get("errors"):
        raise ValueError("author lookup failed")
    return result["data"]["repository"][field]["author"]


def paused(value):
    # Unset or an explicit false permits work; invalid settings fail closed.
    return value.casefold() not in {"", "false"}


def trusted_context(event, ref, attempt):
    repository = event.get("repository") or {}
    return (repository.get("full_name") == REPOSITORY
            and repository.get("id") == REPOSITORY_ID
            and ref == "refs/heads/v1" and attempt == "1")


def lookup_pull_request(number):
    if type(number) is not int or not 0 < number <= 2147483647:
        raise ValueError("invalid PR number")
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{REPOSITORY}/pulls/{number}"],
        stderr=subprocess.DEVNULL, timeout=20))


def eligible_pull_request(item, number):
    if not isinstance(item, dict) or item.get("number") != number:
        return False
    base = item.get("base") or {}
    repository = base.get("repo") or {}
    return (type(number) is int and 0 < number <= 2147483647
            and allowed_author(item.get("user"))
            and item.get("state") == "open" and item.get("draft") is False
            and base.get("ref") == "v1"
            and repository.get("id") == REPOSITORY_ID
            and repository.get("full_name") == REPOSITORY)


def lookup_open_issue(number):
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{REPOSITORY}/issues/{number}"],
        stderr=subprocess.DEVNULL, timeout=20))


def eligible_open_issue(item, number):
    return (isinstance(item, dict) and type(number) is int and 0 < number <= 2147483647
            and item.get("number") == number and item.get("state") == "open"
            and not item.get("pull_request") and allowed_author(item.get("user")))


def decide(event_name, event, actor, ref, attempt, lookup=lookup_author,
           lookup_pr=lookup_pull_request, pause="", scheduled_number=0, mode="preview",
           apply_enabled=False, discussions_enabled=False, prs_enabled=False,
           scheduled_kind="pull_request", release_id=0, lookup_issue=None):
    if not trusted_context(event, ref, attempt):
        return None, "outside trusted repository/ref or repeated run"
    if paused(pause):
        return None, "maintenance paused"
    if mode not in {"preview", "apply"} or (mode == "apply" and not apply_enabled):
        return None, "publication not enabled"
    recovery = (event_name == "workflow_dispatch" and actor.casefold() == "vanishs"
                and (event.get("inputs") or {}).get("kind") == "recover_apply"
                and mode == "apply")
    backfill = (event_name == "workflow_dispatch" and actor.casefold() == "vanishs"
                and (event.get("inputs") or {}).get("kind") in {"backfill", "backfill_apply"})
    if mode == "apply" and not recovery and not (backfill and (event.get("inputs") or {}).get("kind") == "backfill_apply") and event_name not in {"schedule", "issues", "issue_comment", "discussion", "discussion_comment"}:
        return None, "publication restricted to eligible community events"
    if event_name == "schedule" or backfill:
        if scheduled_kind == "issue":
            if (type(scheduled_number) is not int or not 0 < scheduled_number <= 2147483647
                    or type(release_id) is not int or not 0 <= release_id <= 9223372036854775807
                    or (backfill and release_id != 0)):
                return None, "invalid scheduled issue context"
            if lookup_issue is None:
                lookup_issue = lookup_open_issue
            if not eligible_open_issue(lookup_issue(scheduled_number), scheduled_number):
                return None, "excluded, unavailable, or ineligible scheduled issue"
            return ("issue", scheduled_number), "eligible scheduled issue"
        if backfill or scheduled_kind != "pull_request" or release_id != 0:
            return None, "invalid scheduled context"
        if mode == "apply" and not prs_enabled:
            return None, "PR publication not enabled"
        # Matrix targets originate only from the trusted inventory job.
        # Always resolve current PR identity/scope again; never trust the list.
        if type(scheduled_number) is not int or not 0 < scheduled_number <= 2147483647:
            return None, "invalid scheduled target"
        if not eligible_pull_request(lookup_pr(scheduled_number), scheduled_number):
            return None, "excluded, unavailable, or ineligible scheduled pull request"
        return ("pull_request", scheduled_number), "eligible scheduled target"
    if scheduled_number != 0 or release_id != 0:
        return None, "scheduled target outside scheduled event"
    if event_name == "workflow_dispatch":
        if actor.casefold() != "vanishs":
            return None, "manual dispatch restricted to maintainer"
        inputs = event.get("inputs") or {}
        kind, number = inputs.get("kind"), inputs.get("number")
        if recovery:
            kind = inputs.get("report_kind")
            if not inputs.get("recover_run") or (kind == "pull_request" and not prs_enabled) or (kind == "discussion" and not discussions_enabled):
                return None, "recovery identity or publication opt-in missing"
        if kind not in KINDS or not isinstance(number, str) or not number.isascii() or not number.isdecimal():
            return None, "invalid manual target"
        # The same canonical number must be used in job concurrency and
        # receipt identity (e.g. "042" must not bypass PR #42's lock).
        if len(number) > 10 or number.startswith("0"):
            return None, "noncanonical manual number"
        number = int(number)
        if not 0 < number <= 2147483647:
            return None, "invalid manual number"
        if kind == "pull_request":
            if not eligible_pull_request(lookup_pr(number), number):
                return None, "excluded, unavailable, or ineligible pull request"
        elif recovery and kind == "issue":
            if not eligible_open_issue((lookup_issue or lookup_open_issue)(number), number):
                return None, "excluded or unavailable live issue"
        elif not allowed_author(lookup(kind, number)):
            return None, "excluded or unavailable original author"
        return (kind, number), "eligible manual target"

    # Never spend credits on an excluded user's automatic activity or a bot.
    if actor.casefold() in EXCLUDED_USERS or not allowed_author(event.get("sender")):
        return None, "excluded or bot event actor"
    action = event.get("action")
    if event_name == "issues" and action in {"opened", "reopened"}:
        kind, item = "issue", event.get("issue")
    elif event_name == "discussion" and action == "created":
        kind, item = "discussion", event.get("discussion")
    elif event_name in {"issue_comment", "discussion_comment"} and action == "created":
        comment = event.get("comment") or {}
        item = event.get("issue" if event_name == "issue_comment" else "discussion")
        body = comment.get("body", "").strip().casefold()
        reporter = (item or {}).get("user") or {}
        is_reporter = (comment.get("user") or {}).get("login") == reporter.get("login")
        selective = mode == "apply" and is_reporter and body and (
            body == "/triage mute" or not body.startswith("/"))
        if not allowed_author(comment.get("user")) or not (body in COMMANDS or selective):
            return None, "not an eligible explicit command or reporter follow-up"
        kind = ("pull_request" if item and item.get("pull_request") else "issue") if event_name == "issue_comment" else "discussion"
    else:
        return None, "unsupported event"
    if not item or not allowed_author(item.get("user")):
        return None, "excluded or unavailable original author"
    if mode == "apply" and ((kind == "pull_request" and not prs_enabled) or (kind == "discussion" and not discussions_enabled)):
        return None, "publication not enabled for this report type"
    number = item.get("number")
    if type(number) is not int or not 0 < number <= 2147483647:
        return None, "invalid target number"
    if kind == "pull_request" and not eligible_pull_request(lookup_pr(number), number):
        return None, "excluded, unavailable, or ineligible pull request"
    if mode == "apply" and kind != "pull_request" and not allowed_author(lookup(kind, number)):
        return None, "excluded or unavailable live original author"
    return (kind, number), "eligible automatic target"


def ingress_context(event_name, event, actor):
    """Context is derived from a trusted eligible event, never report prose."""
    if event_name in {"issue_comment", "discussion_comment"}:
        comment = event.get("comment") or {}
        if comment.get("body", "").strip().casefold() not in COMMANDS:
            return "ordinary", 0, 0
        number = comment.get("id")
        if type(number) is not int or not 0 < number <= 9223372036854775807:
            raise ValueError("invalid explicit reassessment identity")
        return "reassess", number, 0
    if event_name == "workflow_dispatch":
        if (event.get("inputs") or {}).get("kind") in {"backfill", "backfill_apply"}:
            return "ordinary", 0, 0
        raw = (event.get("inputs") or {}).get("recover_run") or ""
        if raw:
            if (actor.casefold() != "vanishs" or not isinstance(raw, str)
                    or len(raw) > 19 or not raw.isascii() or not raw.isdecimal()
                    or raw.startswith("0") or not 0 < int(raw) <= 9223372036854775807):
                raise ValueError("invalid recovery run identity")
            return "ordinary", 0, int(raw)
    return "ordinary", 0, 0


def main():
    try:
        event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        mode = os.environ.get("TRIAGE_MODE", "preview")
        release_id = int(os.environ.get("TRIAGE_RELEASE_ID", "0"))
        target, reason = decide(os.environ["GITHUB_EVENT_NAME"], event, os.environ["GITHUB_ACTOR"],
                                os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"],
                                pause=os.environ.get("BOXWEAVE_TRIAGE_PAUSED", ""),
                                scheduled_number=int(os.environ.get("TRIAGE_SCHEDULED_NUMBER", "0")),
                                mode=mode, apply_enabled=os.environ.get("BOXWEAVE_TRIAGE_APPLY_ENABLED") == "true",
                                discussions_enabled=os.environ.get("BOXWEAVE_TRIAGE_DISCUSSIONS_ENABLED") == "true",
                                prs_enabled=os.environ.get("BOXWEAVE_TRIAGE_PRS_ENABLED") == "true",
                                scheduled_kind=os.environ.get("TRIAGE_SCHEDULED_KIND", "pull_request"),
                                release_id=release_id)
        context = ingress_context(os.environ["GITHUB_EVENT_NAME"], event, os.environ["GITHUB_ACTOR"]) if target else None
        release_tag = ""
        if target and release_id:
            from stable_release import verify_release
            verified = verify_release(release_id)
            release_tag = verified["tag"]
            context = ("release", release_id, 0)
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError):
        print("TRIAGE_GATE=ERROR (unable to establish eligibility)", file=sys.stderr)
        return 1
    print(f"TRIAGE_GATE={'PASS' if target else 'SKIP'} ({reason})")
    with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"eligible={'true' if target else 'false'}\n")
        if target:
            output.write(f"kind={target[0]}\nnumber={target[1]}\n")
            purpose, context_id, recover_run = context
            output.write(f"purpose={purpose}\ncontext_id={context_id}\nrecover_run={recover_run}\nmode={mode}\nrelease_tag={release_tag}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
