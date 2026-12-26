#!/usr/bin/env python3
"""Option 2: compare terminal reporting in two trusted local Git commits."""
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

# Both sides run the same driver. Expected answers remain in the parent.
DRIVER = """
import json, runpy, sys
module = runpy.run_path(sys.argv[1])
rows = {}
for name, record in json.load(sys.stdin).items():
    report = module["canonical_round_report"](record)
    step = module["round_next_step"](record)
    rows[name] = [report["confirmed_gain"], report["next_step"]["confirmed_gain"],
                  step["confirmed_gain"]]
print(json.dumps(rows))
"""


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)


def observe(sha, inputs):
    source = git("show", sha + ":" + RUNNER)
    with tempfile.TemporaryDirectory(prefix="duo-replay-") as folder:
        path = Path(folder) / RUNNER
        path.parent.mkdir(parents=True)
        path.write_bytes(source)
        output = subprocess.check_output(
            [sys.executable, "-I", "-B", "-c", DRIVER, str(path)],
            cwd=folder, input=inputs, timeout=30,
            env={"HOME": folder, "DUODISCOVER_STATE_DIR": str(Path(folder) / "state")},
        )
    rows = json.loads(output)
    if (not isinstance(rows, dict) or rows.keys() != CASES.keys()
            or any(not isinstance(v, list) or len(v) != 3
                   or any(type(flag) is not bool for flag in v) for v in rows.values())):
        raise ValueError("incomplete or non-boolean terminal observations")
    return {"commit": sha, "runner_sha256": hashlib.sha256(source).hexdigest(), "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("candidate")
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
        inputs = json.dumps({
            name: {"status": status, "confirmed_final": flag, "last_verdict": verdict}
            for name, (status, flag, verdict, _) in CASES.items()
        }, sort_keys=True).encode()
        base, candidate = [observe(sha, inputs) for sha in refs]
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("Incomplete replay:", exc, file=sys.stderr)
        return 2
    outcomes = {}
    for name, (_, _, _, expected) in CASES.items():
        before, after = [side["rows"][name] == [expected] * 3 for side in (base, candidate)]
        outcomes[name] = ("preserved" if before else "fixed") if after else (
            "regressed" if before else "still_failing")
    print(json.dumps({
        "scope": "terminal_reporting_only", "base": base, "candidate": candidate,
        "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "inputs_sha256": hashlib.sha256(inputs).hexdigest(),
        "candidate_matches_checkout": True,
        "expected": {name: row[-1] for name, row in CASES.items()},
        "outcomes": outcomes,
    }, indent=2))
    return int(any(v in {"regressed", "still_failing"} for v in outcomes.values()))


if __name__ == "__main__":
    raise SystemExit(main())
