"""One read-only daily inventory, with explicit historical backfill.

Do not issue model requests here. The existing shared runtime revalidates
live targets and takes a semantic reservation before any Copilot invocation.
"""
import datetime
import json
import os
import pathlib
import subprocess
import sys

from gate import REPOSITORY, allowed_author, trusted_context, paused
from pr_discovery import discover, MAX_MATRIX, MAX_PAGES
from receipts import api
from work_identity import positive
from stable_release import all_verified


def eligible_issue(row, number):
    return (isinstance(row, dict) and positive(number, 2147483647) and row.get("number") == number
            and row.get("state") == "open" and not row.get("pull_request")
            and allowed_author(row.get("user")))


def issues(fetch=api):
    numbers = set()
    for page in range(1, MAX_PAGES + 1):
        rows = fetch(f"repos/{REPOSITORY}/issues?state=open&sort=created&direction=asc&per_page=100&page={page}")
        if not isinstance(rows, list) or len(rows) > 100 or any(not isinstance(row, dict) for row in rows):
            raise ValueError("invalid open issue inventory")
        numbers.update(row["number"] for row in rows if eligible_issue(row, row.get("number")))
        if len(rows) < 100:
            return sorted(numbers)
    raise ValueError("open issue inventory exceeds bound")


def release_candidates(release, numbers):
    result = subprocess.check_output(
        ["ruby", str(pathlib.Path(__file__).with_name("release_candidates.rb")), os.environ["TRIAGE_ENGINE_PATH"]],
        input=json.dumps({"release": release, "numbers": numbers}), text=True, timeout=120)
    return json.loads(result)


def rotated(items, seed):
    # Rotate the first attempted target daily so a repeat pre-reservation
    # failure cannot permanently starve later candidates in a serial batch.
    if not items:
        return []
    offset = seed % len(items)
    return items[offset:] + items[:offset]


def plan_issue_work(numbers, releases, candidates=release_candidates, seed=0):
    selected = {}
    allowed = set(numbers)
    # Releases are already verified and newest first. Each issue receives
    # at most one daily job: newest relevant stable release, otherwise
    # ordinary reconciliation. Direct events still handle ordinary updates.
    for release in releases:
        found = candidates(release, numbers)
        if not isinstance(found, list):
            raise ValueError("invalid release candidates")
        for row in found:
            number = row.get("number")
            if number not in allowed or not positive(number, 2147483647):
                raise ValueError("release candidate outside eligible inventory")
            selected.setdefault(number, release["id"])
    work = [{"number": number, "release_id": selected.get(number, 0)} for number in sorted(allowed)]
    if len(work) > MAX_MATRIX:
        raise ValueError("Issue inventory exceeds GitHub matrix limit")
    return rotated(work, seed)


def mode(event, name, actor, ref, attempt, pause):
    if not trusted_context(event, ref, attempt) or paused(pause):
        return None
    if name == "schedule":
        return "daily"
    if name == "workflow_dispatch" and actor.casefold() == "vanishs":
        value = (event.get("inputs") or {}).get("kind")
        if value in {"scan", "backfill", "backfill_apply"}:
            return value
    return None


def inventory(mode_name, seed, pr_loader=discover, issue_loader=issues, release_loader=all_verified,
              candidates=release_candidates):
    prs = pr_loader()
    numbers = issue_loader()
    if mode_name == "scan":
        return prs, numbers, [], []
    releases = release_loader() if mode_name == "daily" and numbers else []
    work = plan_issue_work(numbers, releases, candidates, seed)
    if len(prs) > MAX_MATRIX:
        raise ValueError("PR inventory exceeds GitHub matrix limit")
    return prs, numbers, rotated(prs, seed) if mode_name == "daily" else [], work


def main():
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    action = mode(event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_ACTOR"],
                  os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"],
                  os.environ.get("BOXWEAVE_TRIAGE_PAUSED", ""))
    if action is None:
        raise ValueError("untrusted maintenance inventory")
    prs, numbers, pr_work, issue_work = inventory(action, datetime.datetime.now(datetime.timezone.utc).date().toordinal())
    with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"targets={json.dumps(pr_work, separators=(',', ':'))}\n")
        output.write(f"issues={json.dumps(issue_work, separators=(',', ':'))}\n")
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write(f"## CT maintenance inventory ({action}; no AI)\n\n")
        summary.write(f"Eligible external PRs: {len(prs)}; Issues: {len(numbers)}.\n\n")
        summary.write(f"Scheduled PR work: {len(pr_work)}; Issue work: {len(issue_work)}; "
                      f"stable-release candidates: {sum(row['release_id'] != 0 for row in issue_work)}.\n\n")
        if action == "scan":
            summary.write(f"PRs: {prs}; Issues: {numbers}. Inventory only.\n")
    print(f"CT_MAINTENANCE=PASS mode={action} prs={len(pr_work)} issues={len(issue_work)}")


if __name__ == "__main__":
    main()
