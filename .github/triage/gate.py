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


def decide(event_name, event, actor, ref, attempt, lookup=lookup_author):
    if (event.get("repository", {}).get("full_name") != REPOSITORY
            or event.get("repository", {}).get("id") != REPOSITORY_ID
            or ref != "refs/heads/v1" or attempt != "1"):
        return None, "outside trusted repository/ref or repeated run"
    if event_name == "workflow_dispatch":
        if actor.casefold() != "vanishs":
            return None, "manual dispatch restricted to maintainer"
        inputs = event.get("inputs") or {}
        kind, number = inputs.get("kind"), inputs.get("number")
        if kind not in KINDS or not isinstance(number, str) or not number.isascii() or not number.isdecimal():
            return None, "invalid manual target"
        number = int(number)
        if not 0 < number <= 2147483647:
            return None, "invalid manual number"
        if not allowed_author(lookup(kind, number)):
            return None, "excluded or unavailable original author"
        return (kind, number), "eligible manual target"

    # Never spend credits on an excluded user's automatic activity or a bot.
    if actor.casefold() in EXCLUDED_USERS or not allowed_author(event.get("sender")):
        return None, "excluded or bot event actor"
    action = event.get("action")
    if event_name == "issues" and action in {"opened", "reopened"}:
        kind, item = "issue", event.get("issue")
    elif event_name == "pull_request_target" and action in {"opened", "ready_for_review"}:
        kind, item = "pull_request", event.get("pull_request")
        if not item or item.get("draft") is not False or item.get("base", {}).get("ref") != "v1":
            return None, "draft or non-v1 pull request"
    elif event_name == "discussion" and action == "created":
        kind, item = "discussion", event.get("discussion")
    elif event_name in {"issue_comment", "discussion_comment"} and action == "created":
        comment = event.get("comment") or {}
        if not allowed_author(comment.get("user")) or comment.get("body", "").strip().casefold() not in COMMANDS:
            return None, "not an eligible explicit triage command"
        item = event.get("issue" if event_name == "issue_comment" else "discussion")
        kind = ("pull_request" if item and item.get("pull_request") else "issue") if event_name == "issue_comment" else "discussion"
    else:
        return None, "unsupported event"
    if not item or not allowed_author(item.get("user")):
        return None, "excluded or unavailable original author"
    number = item.get("number")
    if type(number) is not int or not 0 < number <= 2147483647:
        return None, "invalid target number"
    return (kind, number), "eligible automatic target"


def main():
    try:
        event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        target, reason = decide(os.environ["GITHUB_EVENT_NAME"], event, os.environ["GITHUB_ACTOR"],
                                os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"])
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError):
        print("TRIAGE_GATE=ERROR (unable to establish eligibility)", file=sys.stderr)
        return 1
    print(f"TRIAGE_GATE={'PASS' if target else 'SKIP'} ({reason})")
    with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"eligible={'true' if target else 'false'}\n")
        if target:
            output.write(f"kind={target[0]}\nnumber={target[1]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
