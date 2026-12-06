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
from stable_release import all_verified, observed_releases, READ_FAILURES
from prefilter import filter_work
from release_index import Index, restore as restore_index, FAILURES as INDEX_FAILURES


def eligible_issue(row, number):
    return (isinstance(row, dict) and positive(number, 2147483647) and row.get("number") == number
            and row.get("state") == "open" and not row.get("pull_request")
            and allowed_author(row.get("user")))


def issues(fetch=api, *, stats=None):
    numbers = set()
    for page in range(1, MAX_PAGES + 1):
        rows = fetch(f"repos/{REPOSITORY}/issues?state=open&sort=created&direction=asc&per_page=100&page={page}")
        if not isinstance(rows, list) or len(rows) > 100 or any(not isinstance(row, dict) for row in rows):
            raise ValueError("invalid open issue inventory")
        for row in rows:
            if row.get("pull_request"):
                continue  # PR inventory is counted separately.
            if stats is not None:
                stats["observed"] += 1
                if not allowed_author(row.get("user")):
                    stats["excluded"] += 1
                elif not eligible_issue(row, row.get("number")):
                    stats["other_ineligible"] += 1
            if eligible_issue(row, row.get("number")):
                numbers.add(row["number"])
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


def plan_issue_work(numbers, releases, candidates=release_candidates, seed=0, on_degraded=None,
                    alternate=False):
    selected = {}
    allowed = set(numbers)
    # Releases are already verified and newest first. Each issue receives
    # at most one daily job: newest relevant stable release, otherwise
    # ordinary reconciliation. Direct events still handle ordinary updates.
    for release in releases:
        try:
            found = candidates(release, numbers)
            if not isinstance(found, list):
                raise ValueError("invalid release candidates")
            eligible = set()
            for row in found:
                number = row.get("number")
                if number not in allowed or not positive(number, 2147483647):
                    raise ValueError("release candidate outside eligible inventory")
                eligible.add(number)
        except READ_FAILURES:
            if on_degraded is None:
                raise
            on_degraded(f"release {release['id']}: candidate scan unavailable; skipped")
            continue
        for number in eligible:
            selected.setdefault(number, release["id"])
    # Alternate the two semantic contexts for linked reports. Never schedule
    # two jobs for the same report within one coordinator run, and do not
    # starve ordinary reconciliation forever merely because a stable release
    # once mentioned that report.
    work = [{"number": number, "release_id": selected.get(number, 0)
             if not alternate or (seed + number) % 2 == 0 else 0}
            for number in sorted(allowed)]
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
              candidates=release_candidates, on_degraded=None, alternate=False):
    prs = pr_loader()
    numbers = issue_loader()
    if mode_name == "scan":
        return prs, numbers, [], []
    releases = release_loader() if mode_name == "daily" and numbers else []
    work = plan_issue_work(numbers, releases, candidates, seed, on_degraded, alternate)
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
    warnings = []
    index = Index()
    if action == "daily":
        try:
            index.entries = restore_index(index.now)
        except INDEX_FAILURES:
            warnings.append("retained candidate index unavailable; rebuilding")
    pr_stats = dict(observed=0, excluded=0, other_ineligible=0)
    issue_stats = dict(observed=0, excluded=0, other_ineligible=0)
    prs, numbers, pr_work, issue_work = inventory(
        action, datetime.datetime.now(datetime.timezone.utc).date().toordinal(),
        pr_loader=lambda: discover(stats=pr_stats),
        issue_loader=lambda: issues(stats=issue_stats),
        release_loader=lambda: observed_releases(on_degraded=warnings.append),
        candidates=lambda release, eligible: index.candidates(release, eligible, release_candidates),
        on_degraded=warnings.append, alternate=action == "daily")
    skipped, prefilter_degraded = 0, 0
    if action == "daily":
        pr_work, issue_work, skipped, prefilter_degraded = filter_work(
            pr_work, issue_work, os.environ.get("BOXWEAVE_TRIAGE_APPLY_ENABLED") == "true",
            os.environ.get("BOXWEAVE_TRIAGE_PRS_ENABLED") == "true")
        path = os.environ.get("TRIAGE_RELEASE_INDEX_PATH")
        if path and index.save(path, int(os.environ["GITHUB_RUN_ID"])):
            with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
                output.write("index_ready=true\n")
    with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"targets={json.dumps(pr_work, separators=(',', ':'))}\n")
        output.write(f"issues={json.dumps(issue_work, separators=(',', ':'))}\n")
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write(f"## CT maintenance inventory ({action}; no AI)\n\n")
        for kind, stats in (("PR", pr_stats), ("Issue", issue_stats)):
            summary.write(f"{kind} inventory rows observed: {stats['observed']}; "
                          f"author excluded/unavailable: {stats['excluded']}; "
                          f"other ineligible: {stats['other_ineligible']}.\n\n")
        summary.write(f"Eligible external PRs: {len(prs)}; Issues: {len(numbers)}.\n\n")
        summary.write(f"Scheduled PR work: {len(pr_work)}; Issue work: {len(issue_work)}; "
                      f"stable-release candidates: {sum(row['release_id'] != 0 for row in issue_work)}.\n\n")
        summary.write(f"Early settled skip: {skipped}; prefilter unavailable: {prefilter_degraded}; "
                      f"release candidate index hits/misses: {index.hits}/{index.misses}.\n\n")
        if action == "scan":
            summary.write(f"PRs: {prs}; Issues: {numbers}. Inventory only.\n")
        for warning in warnings:
            summary.write(f"- Release discovery degraded: {warning}. Ordinary inventory remains available.\n")
    for warning in warnings:
        print(f"::warning::CT release discovery degraded: {warning}")
    print(f"CT_MAINTENANCE={'DEGRADED' if warnings else 'PASS'} mode={action} prs={len(pr_work)} issues={len(issue_work)}")


if __name__ == "__main__":
    main()
