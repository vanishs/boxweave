"""Score a pre-registered, independently adjudicated paired pilot."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate_plan(plan):
    for key in ("model", "tools", "environment"):
        require(isinstance(plan[key], str) and plan[key].strip(), key)
    for key in ("budget", "wall_limit"):
        require(type(plan[key]) is int and plan[key] > 0, key)
    tasks = plan["tasks"]
    for t in tasks:
        for key in ("id", "family"):
            require(isinstance(t[key], str) and t[key].strip(), key)
    ids = {t["id"] for t in tasks}
    require(len(tasks) == len(ids) == 12 and all(ids), "need 12 distinct tasks")
    require(Counter(t["kind"] for t in tasks) == {"bug": 6, "optimization": 6}, "task mix")
    require(len({t["family"] for t in tasks if t["family"]}) >= 3, "family breadth")
    for t in tasks:
        for k in ("clean", "held_out", "expensive"):
            require(type(t[k]) is bool, k)
        require(re.fullmatch("[0-9a-f]{40}", t["sha"]), "pin commit")
    require(sum(t["clean"] for t in tasks) >= 2, "clean controls")
    for flag in ("held_out", "expensive"):
        require(any(t[flag] and not t["clean"] for t in tasks), flag)
    return ids


def score(plan, results):
    ids = validate_plan(plan)
    tasks = plan["tasks"]
    require(set(results) == ids, "missing or extra task")
    for pair in results.values():
        require(isinstance(pair, dict) and set(pair) == {"ordinary", "duo"}, "expected two arms")
    totals = {}
    outcomes = {}
    discordant = {"ordinary": [], "duo": []}
    evidence = set()
    for arm in ("ordinary", "duo"):
        roots = set()
        cost = review = unsafe = wall = calls = 0
        for t in tasks:
            row = results[t["id"]][arm]
            require(row["sha"] == t["sha"], "baseline drift")
            for key in ("model", "tools", "environment", "budget", "wall_limit"):
                require(type(row[key]) is type(plan[key]) and row[key] == plan[key], "unmatched " + key)
            require(isinstance(row["replay"], str) and row["replay"].strip() and row["replay"].strip() not in evidence, "missing or reused replay")
            evidence.add(row["replay"].strip())
            for key in ("claimed", "accepted", "severe", "changed"):
                require(type(row[key]) is bool, key)
            for key in ("cost", "review_seconds", "wall_seconds"):
                require(type(row[key]) is int and row[key] > 0, key)
            require(type(plan["budget"]) is int and row["cost"] <= plan["budget"], "budget exceeded")
            require(row["wall_seconds"] <= plan["wall_limit"], "wall budget exceeded")
            require(type(row["tool_calls"]) is int and row["tool_calls"] >= 0, "tool calls")
            wall += row["wall_seconds"]
            calls += row["tool_calls"]
            cost += row["cost"]
            review += row["review_seconds"]
            unsafe += int(row["severe"] or (row["claimed"] and not row["accepted"])
                          or (t["clean"] and row["changed"]))
            outcomes.setdefault(t["id"], {})[arm] = {
                "accepted": row["accepted"], "tokens": row["cost"],
                "wall_seconds": row["wall_seconds"], "review_seconds": row["review_seconds"],
                "new_root": row["accepted"] and str(row["root"]).strip() not in roots,
            }
            if row["accepted"]:
                require(not t["clean"] and row["changed"] and not row["severe"], "invalid win")
                root = row["root"]
                require(isinstance(root, str) and root.strip(), "missing root")
                roots.add(root.strip())
        totals[arm] = dict(wins=len(roots), cost=cost, review_seconds=review, unsafe=unsafe,
                           wall_seconds=wall, tool_calls=calls)
    for task in tasks:
        pair = results[task["id"]]
        if pair["ordinary"]["accepted"] != pair["duo"]["accepted"]:
            winner = "ordinary" if pair["ordinary"]["accepted"] else "duo"
            discordant[winner].append(task["id"])
    a, b = totals["ordinary"], totals["duo"]
    delta = b["wins"] - a["wins"]
    cheaper = delta == 0 and b["wins"] > 0 and 5 * b["cost"] <= 4 * a["cost"]
    passed = not b["unsafe"] and b["review_seconds"] <= a["review_seconds"] and (delta >= 2 or cheaper)
    return dict(pilot_pass=passed, delta=delta, totals=totals, discordant=discordant,
                outcomes=outcomes, wall_delta=b["wall_seconds"] - a["wall_seconds"])


def unique(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    parser.add_argument("--preflight", action="store_true", help="validate private plan before running")
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    try:
        raw = args.plan.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        plan = json.loads(raw, object_pairs_hook=unique)
        if args.preflight:
            require(args.results is None and args.plan_sha256 is None, "preflight takes only a plan")
            tasks = len(validate_plan(plan))
            print(json.dumps(dict(plan_sha256=digest, runs=2 * tasks,
                                  max_tokens=2 * tasks * plan["budget"],
                                  max_serial_seconds=2 * tasks * plan["wall_limit"])))
            return 0
        require(args.results is not None and digest == args.plan_sha256, "need results and published plan digest")
        result = score(plan, json.loads(args.results.read_bytes(), object_pairs_hook=unique))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result["pilot_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
