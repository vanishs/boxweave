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


def suite_data(suite):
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
        if suite == "terminal":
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
    parser.add_argument("--suite", choices=("terminal", "closeout"), default="terminal")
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
        "scope": "terminal_reporting_only" if args.suite == "terminal" else "closeout_advice_only",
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
