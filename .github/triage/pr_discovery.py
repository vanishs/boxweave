"""Read-only, bounded PR discovery from the base repository API.

No contributor workflows, artifacts, checkouts, secrets, or model calls.
This is an inventory stage, not an assessment or a completion receipt.
"""
import json
import os
import pathlib
import subprocess
import sys

from gate import REPOSITORY, allowed_author, eligible_pull_request, paused, trusted_context

PAGE_SIZE = 100
MAX_PAGES = 10
MAX_MATRIX = 256


def load_page(page):
    endpoint = (f"repos/{REPOSITORY}/pulls?state=open&base=v1"
                f"&sort=created&direction=asc&per_page={PAGE_SIZE}&page={page}")
    return json.loads(subprocess.check_output(
        ["gh", "api", endpoint], stderr=subprocess.DEVNULL, timeout=20))


def discover(page_loader=load_page, *, stats=None):
    candidates = set()
    for page in range(1, MAX_PAGES + 1):
        rows = page_loader(page)
        if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
            raise ValueError("invalid PR inventory page")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("invalid PR inventory entry")
            number = row.get("number")
            if stats is not None:
                stats["observed"] += 1
                if not allowed_author(row.get("user")):
                    stats["excluded"] += 1
                elif not eligible_pull_request(row, number):
                    stats["other_ineligible"] += 1
            if eligible_pull_request(row, number):
                candidates.add(number)
        if len(rows) < PAGE_SIZE:
            return sorted(candidates)
    # Do not misrepresent a partial scan as a complete inventory.
    raise ValueError("PR inventory exceeds scan bound")


def run(event, name, actor, ref, attempt, pause="", page_loader=load_page):
    if not trusted_context(event, ref, attempt) or paused(pause):
        return None
    if name != "schedule" and not (
            name == "workflow_dispatch" and actor.casefold() == "vanishs"
            and (event.get("inputs") or {}).get("kind") == "scan"):
        return None
    return discover(page_loader)


def assessment_targets(numbers, event_name):
    # Manual scan remains a read-only inventory; only schedule fans out.
    if event_name != "schedule" or numbers is None:
        return []
    if len(numbers) > MAX_MATRIX:
        raise ValueError("PR inventory exceeds GitHub matrix limit")
    return numbers


def main():
    try:
        event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        numbers = run(event, os.environ["GITHUB_EVENT_NAME"], os.environ["GITHUB_ACTOR"],
                      os.environ["GITHUB_REF"], os.environ["GITHUB_RUN_ATTEMPT"],
                      os.environ.get("BOXWEAVE_TRIAGE_PAUSED", ""))
        targets = assessment_targets(numbers, os.environ["GITHUB_EVENT_NAME"])
        with pathlib.Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"targets={json.dumps(targets, separators=(',', ':'))}\n")
    except (KeyError, TypeError, ValueError, AttributeError, OSError, subprocess.SubprocessError):
        print("TRIAGE_DISCOVERY=ERROR (inventory unavailable or incomplete)", file=sys.stderr)
        return 1
    if numbers is None:
        print("TRIAGE_DISCOVERY=SKIP (untrusted event or maintenance paused)")
        return 0
    print(f"TRIAGE_DISCOVERY=PASS eligible={len(numbers)}")
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write("## Eligible external PR inventory (no AI)\n\n")
        summary.write(f"Found {len(numbers)} open, ready PR(s) targeting v1.\n\n")
        for number in numbers:
            summary.write(f"- #{number}\n")
        summary.write("\nDiscovery only in this job; scheduled candidates proceed to "
                      "independent assessment jobs (preview or explicitly enabled PR publication).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
