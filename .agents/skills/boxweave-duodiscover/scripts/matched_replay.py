#!/usr/bin/env python3
"""Option 2: compare selected runner decisions in two trusted local Git commits."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
RUNNER = ".agents/skills/boxweave-duodiscover/scripts/round.py"

# Public regression controls only. Never dispatch these as hidden D8 tasks.
SUCCESS = {"status": "SUCCESS", "success": True}
CASES = {
    "missing_verdict": ("COMPLETED", True, None, False),
    "confirmed": ("COMPLETED", True, SUCCESS, True),
    "contradictory_verdict": ("COMPLETED", True, dict(SUCCESS, success=False), False),
    "wrong_status": ("COMPLETED", True, dict(SUCCESS, status="NO_CHANGE"), False),
    "malformed_flag": ("COMPLETED", "false", SUCCESS, False),
    "local_only": ("NO_CHANGE", True, SUCCESS, False),
    "failed": ("FAILED", False, None, False),
}

# Exercise live advice separately from the terminal receipt reader.
CLOSEOUT = {
    "not_recorded": (None, "unresolved_closeout", "closeout", None),
    "open_sibling": ("remaining", "unresolved_closeout", "continue_closure", None),
    "blocked": ("blocked", "blocked_closeout", "finish", "NO_CHANGE"),
    "closed": ("closed", "ready_for_finish", "finish", None),
    "unknown_status": ("unknown", "unresolved_closeout", "closeout", None),
}


def discovery_data():
    """Freeze the visible four leads, including one equal-priority cutoff."""
    paths = ["internal/" + name + ".go" for name in "abcde"]
    tied = [dict(source=p, tool=None, event="retry", hits=1, total=5) for p in paths]
    severe = dict(tied[-1], event="wrong_result", total=1000)
    tool_a = dict(tied[0], tool="a")
    tool_b = dict(tied[0], tool="b")
    cluster = [dict(item, source="internal/core/" + item["source"].split("/")[-1])
               for item in tied[:4]]
    other = dict(tied[-1], source="internal/network/read.go")
    first = [item["source"] for item in cluster]
    spread = first[:3] + [other["source"]]
    return {
        "mixed_cluster": {"recent": first, "outside": other["source"], "previous": {},
                          "counts": [dict(cluster[0], event="wrong_result")]},
        "mixed_stale": {"recent": first, "outside": other["source"],
                        "previous": {other["source"]: "unchanged"}, "counts": cluster[:2]},
        "mixed_changed": {"recent": first, "outside": other["source"],
                          "previous": {p: "changed" for p in first}, "counts": cluster[:1]},
        "third_repeat": {"recent": [other["source"], *first[:3]],
                         "outside": "internal/storage/get.go", "previous": {}},
        "balanced": {"recent": [other["source"], "internal/network/write.go", *first[:2]],
                     "outside": "internal/storage/get.go", "previous": {}},
        "no_signals": {"recent": first, "outside": other["source"], "previous": {}},
        "stale_outside": {"recent": first, "outside": other["source"],
                          "previous": {other["source"]: "unchanged"}},
        "changed_cutoff": {"recent": first, "outside": other["source"],
                           "previous": {path: "changed" for path in first}},
        "already_diverse": {"recent": spread, "outside": "internal/third/c.go", "previous": {}},
        "higher_rate": [dict(item, hits=2, total=10) for item in cluster] + [dict(other, total=2)],
        "dominated": [dict(item, hits=2) for item in cluster] + [other],
        "new_directory": cluster + [other],
        "reversed_cluster": [other] + cluster[::-1],
        "lower_severity": cluster + [dict(other, event="slow")],
        "independent_fourth": cluster[:3] + [other, dict(other, source="internal/z/z.go")],
        "forward": tied,
        "reverse": tied[::-1],
        "rare_wrong_result": tied[:-1] + [severe],
        "tool_tie": [tool_b, tool_a],
        "rate": [dict(tied[0], total=6), tied[1]],
    }, {
        "mixed_cluster": spread,
        "mixed_stale": first,
        "mixed_changed": first,
        "third_repeat": [other["source"], *first[:2], "internal/storage/get.go"],
        "balanced": [other["source"], "internal/network/write.go", *first[:2]],
        "no_signals": spread,
        "stale_outside": first,
        "changed_cutoff": first,
        "already_diverse": spread,
        "higher_rate": spread,
        "dominated": first,
        "new_directory": spread,
        "reversed_cluster": spread,
        "lower_severity": first,
        "independent_fourth": spread,
        "forward": paths[:4],
        "reverse": paths[:4],
        "rare_wrong_result": [paths[-1], *paths[:3]],
        "tool_tie": [paths[0] + "@a"],
        "rate": [paths[1], paths[0]],
    }


def suite_data(suite):
    if suite == "discovery":
        return discovery_data()
    if suite == "terminal":
        records = {name: {"status": status, "confirmed_final": flag, "last_verdict": verdict}
                   for name, (status, flag, verdict, _) in CASES.items()}
        return records, {name: row[-1] for name, row in CASES.items()}
    records, expected = {}, {}
    for name, (status, state, action, outcome) in CLOSEOUT.items():
        record = {"status": "STARTED", "confirmed_final": True, "last_verdict": SUCCESS,
                  "nominated_diff": "controlled-patch"}
        if status is not None:
            record["topic_closeout"] = {"status": status, "stop_reason": "controlled reason"}
        records[name] = record
        expected[name] = [state, action, outcome, True, False]
    return records, expected


# Both sides run the same driver. Expected answers remain in the parent.
DRIVER = """
import json, runpy, sys
module = runpy.run_path(sys.argv[1])
rows = {}
for name, record in json.load(sys.stdin).items():
    if sys.argv[2] == "discovery":
        head = "a" * 40
        if isinstance(record, dict):
            source = None
            if "counts" in record:
                source = "signals.json"
                with open(source, "w") as stream:
                    json.dump({"sha": head, "counts": record["counts"]}, stream)
            ranked = module["ranked_opportunities"](
                source, head, set(record["recent"]) | {record["outside"]},
                {"recent_product_files": record["recent"], "mcp_tools": []},
                {"previous_files": record["previous"], "outside_recent": [{"source": record["outside"]}]})
            visible = module["focused_opportunities"](ranked) if "focused_opportunities" in module else ranked[:4]
            rows[name] = [item["source"] for item in visible]
            continue
        with open("signals.json", "w") as stream:
            json.dump({"sha": head, "counts": record}, stream)
        ranked = module["ranked_opportunities"](
            "signals.json", head, {item["source"] for item in record},
            {"recent_product_files": [], "mcp_tools": ["a", "b"]},
            {"previous_files": {}, "outside_recent": []})
        # Older revisions projected the first four inline in cmd_inventory.
        visible = module["focused_opportunities"](ranked) if "focused_opportunities" in module else ranked[:4]
        rows[name] = [item["source"] + ("@" + tool if tool else "")
                      for item in visible for tool in [item["signals"][0]["tool"]]]
        continue
    report = module["canonical_round_report"](record)
    step = module["round_next_step"](record)
    if sys.argv[2] == "terminal":
        rows[name] = [report["confirmed_gain"], report["next_step"]["confirmed_gain"],
                      step["confirmed_gain"]]
    else:
        if report["next_step"] != step:
            raise ValueError("contradictory closeout advice")
        rows[name] = [step["state"], step["action"], step.get("recommended_outcome"),
                      step["preserve_nominated_diff"], report["confirmed_gain"]]
print(json.dumps(rows))
"""


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)


def observe(sha, inputs, suite, expected):
    source = git("show", sha + ":" + RUNNER)
    with tempfile.TemporaryDirectory(prefix="duo-replay-") as folder:
        path = Path(folder) / RUNNER
        path.parent.mkdir(parents=True)
        path.write_bytes(source)
        output = subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", DRIVER, str(path), suite],
            cwd=folder, input=inputs, timeout=30,
            env={"HOME": folder, "DUODISCOVER_STATE_DIR": str(Path(folder) / "state")},
        )
    rows = json.loads(output)
    if not isinstance(rows, dict) or rows.keys() != expected.keys():
        raise ValueError("incomplete replay observations")
    for row in rows.values():
        if not isinstance(row, list):
            raise ValueError("invalid observation")
        if suite == "discovery":
            if not all(isinstance(v, str) for v in row):
                raise ValueError("invalid discovery observations")
        elif suite == "terminal":
            if len(row) != 3 or any(type(flag) is not bool for flag in row):
                raise ValueError("invalid terminal flags")
        elif (len(row) != 5 or not all(isinstance(v, str) for v in row[:2])
              or (row[2] is not None and not isinstance(row[2], str))
              or any(type(v) is not bool for v in row[3:])):
            raise ValueError("invalid closeout advice")
    return {"commit": sha, "runner_sha256": hashlib.sha256(source).hexdigest(), "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("candidate")
    parser.add_argument("--suite", choices=("terminal", "closeout", "discovery"), default="terminal")
    args = parser.parse_args()
    try:
        refs = [git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
                for ref in (args.base, args.candidate)]
        if refs[0] == refs[1]:
            raise ValueError("choose two distinct committed revisions")
        checkout = (ROOT / RUNNER).read_bytes()
        candidate_source = git("show", refs[1] + ":" + RUNNER)
        if candidate_source != checkout:
            raise ValueError("candidate runner does not match the current checkout")
        records, expected = suite_data(args.suite)
        inputs = json.dumps(records, sort_keys=True).encode()
        base, candidate = [observe(sha, inputs, args.suite, expected) for sha in refs]
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("Incomplete replay:", exc, file=sys.stderr)
        return 2
    outcomes = {}
    for name, value in expected.items():
        target = [value] * 3 if args.suite == "terminal" else value
        before, after = [side["rows"][name] == target for side in (base, candidate)]
        outcomes[name] = ("preserved" if before else "fixed") if after else (
            "regressed" if before else "still_failing")
    print(json.dumps({
        "scope": {"terminal": "terminal_reporting_only", "closeout": "closeout_advice_only",
                  "discovery": "focused_ranking_only"}[args.suite],
        "suite": args.suite, "base": base, "candidate": candidate,
        "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "inputs_sha256": hashlib.sha256(inputs).hexdigest(),
        "candidate_matches_checkout": True,
        "expected": expected,
        "outcomes": outcomes,
    }, indent=2))
    return int(any(v in {"regressed", "still_failing"} for v in outcomes.values()))


if __name__ == "__main__":
    raise SystemExit(main())
