"""Inspect reviewed workflow pins; optionally compare public release metadata.

Read only: no package install, model invocation, credential, or automatic update.
A different latest release is a candidate for human review, not an upgrade.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import Request, urlopen

WORKFLOWS = Path(__file__).resolve().parents[1] / "workflows"
VERSION = re.compile(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?")
SHA = re.compile(r"[0-9a-f]{40}")
CT_REPO = "https://api.github.com/repos/crmne/copilot-triage"


def pins(directory=WORKFLOWS):
    texts = [(directory / name).read_text(encoding="utf-8") for name in
             ("copilot-triage.yml", "copilot-triage-assess.yml")]
    refs, cli = [], []
    for text in texts:
        checkouts = re.findall(r"(?m)^ *repository: crmne/copilot-triage *\n *ref: ([^\n]+)", text)
        if text.count("repository: crmne/copilot-triage") != len(checkouts):
            raise ValueError("CT checkout without adjacent fixed ref")
        refs.extend(checkouts)
        cli.extend(re.findall(r"@github/copilot@([^\s]+)", text))
    if len(refs) != 5 or len(set(refs)) != 1 or not SHA.fullmatch(refs[0]):
        raise ValueError("CT checkout pins inconsistent or unreviewed lane count")
    if len(cli) != 1 or not VERSION.fullmatch(cli[0]):
        raise ValueError("native CLI pin missing or ambiguous")
    return {"ct_commit": refs[0], "cli_version": cli[0]}


def fetch_json(url):
    req = Request(url, headers={"User-Agent": "BoxWeave-CT-version-check",
                                "Accept": "application/json"})
    with urlopen(req, timeout=15) as response:
        return json.load(response)


def latest(current, fetch=fetch_json):
    result = {}
    try:
        release = fetch(CT_REPO + "/releases/latest")
        tag = release["tag_name"]
        if not isinstance(tag, str) or not VERSION.fullmatch(tag) or release.get("draft") or release.get("prerelease"):
            raise ValueError("invalid stable tag")
        sha = fetch(CT_REPO + "/commits/" + quote(tag, safe=""))["sha"]
        if not isinstance(sha, str) or not SHA.fullmatch(sha):
            raise ValueError("invalid commit SHA")
        result["ct"] = {"latest_stable_tag": tag, "commit": sha,
                        "status": "same" if sha == current["ct_commit"] else "review_candidate"}
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        result["ct"] = {"status": "unavailable"}
    try:
        version = fetch("https://registry.npmjs.org/@github%2fcopilot/latest")["version"]
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError("invalid npm version")
        result["cli"] = {"latest_dist_tag": version,
                         "status": "same" if version == current["cli_version"] else "review_candidate"}
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        result["cli"] = {"status": "unavailable"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latest", action="store_true", help="query public metadata (no install)")
    args = parser.parse_args()
    current = pins()
    print(json.dumps({"pinned": current, **({"public_metadata": latest(current)} if args.latest else {})},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
