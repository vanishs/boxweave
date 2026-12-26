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


def validate_plan(plan, rehearsal=False):
    for key in ("model", "tools", "environment"):
        require(isinstance(plan[key], str) and plan[key].strip(), key)
    for key in ("budget", "wall_limit"):
        require(type(plan[key]) is int and plan[key] > 0, key)
    tasks = plan["tasks"]
    for t in tasks:
        for key in ("id", "family"):
            require(isinstance(t[key], str) and t[key].strip(), key)
    ids = {t["id"] for t in tasks}
    size = 3 if rehearsal else 12
    require(len(tasks) == len(ids) == size and all(ids), f"need {size} distinct tasks")
    mix = Counter(t["kind"] for t in tasks)
    if rehearsal:
        require(set(mix) == {"bug", "optimization"}, "include both task kinds")
    else:
        require(mix == {"bug": 6, "optimization": 6}, "task mix")
    require(len({t["family"] for t in tasks}) >= (2 if rehearsal else 3), "family breadth")
    for t in tasks:
        for k in ("clean", "held_out", "expensive"):
            require(type(t[k]) is bool, k)
        require(re.fullmatch("[0-9a-f]{40}", t["sha"]), "pin commit")
    if rehearsal:
        require(sum(t["clean"] for t in tasks) == 1, "one clean control")
        require({t["kind"] for t in tasks if not t["clean"]} == {"bug", "optimization"}, "two live tasks")
        return ids
    require(sum(t["clean"] for t in tasks) >= 2, "clean controls")
    for flag in ("held_out", "expensive"):
        require(any(t[flag] and not t["clean"] for t in tasks), flag)
    return ids


def score(plan, results, rehearsal=False):
    ids = validate_plan(plan, rehearsal)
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
    return dict(pilot_pass=None if rehearsal else passed, delta=delta, totals=totals, discordant=discordant,
                outcomes=outcomes, wall_delta=b["wall_seconds"] - a["wall_seconds"])


def unique(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def assignments(plan, digest):
    require(re.fullmatch("[0-9a-f]{64}", plan.get("nonce", "")), "need a private random nonce")
    require(re.fullmatch("[0-9a-f]{64}", plan.get("acceptance_sha256", "")), "seal acceptance first")
    jobs = {}
    for i, task in enumerate(plan["tasks"]):
        goal = task.get("goal")
        require(isinstance(goal, str) and goal.strip(), "missing neutral user goal")
        for arm in ("ordinary", "duo"):
            label = hashlib.sha256(f"{digest}/{i}/{arm}".encode()).hexdigest()[:24]
            jobs[label] = (task, arm)
    return jobs


def dispatch(plan, digest, folder):
    """Write private, isolated instructions. Only the coordinator gets the key."""
    jobs = assignments(plan, digest)
    folder.mkdir(mode=0o700, parents=False, exist_ok=False)
    key = {}
    for label in sorted(jobs):
        task, arm = jobs[label]
        packet = {k: plan[k] for k in ("model", "tools", "environment", "budget", "wall_limit")}
        packet.update(sha=task["sha"], context=task["goal"],
                      request="DuoDiscover" if arm == "duo" else "Complete the user goal in context.")
        (folder / (label + ".json")).write_text(json.dumps(packet, indent=2), encoding="utf-8")
        key[label] = {"task": task["id"], "arm": arm}
    (folder / "coordinator.json").write_text(json.dumps(key, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    parser.add_argument("--preflight", action="store_true", help="validate private plan before running")
    parser.add_argument("--plan-sha256")
    parser.add_argument("--anonymous", action="store_true", help="join blinded results by packet ID")
    parser.add_argument("--rehearsal", action="store_true", help="three pairs, no pilot verdict")
    parser.add_argument("--dispatch", type=Path, help="new private directory for isolated packets")
    args = parser.parse_args()
    try:
        raw = args.plan.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        plan = json.loads(raw, object_pairs_hook=unique)
        require(not args.anonymous or args.results is not None, "anonymous scoring needs results")
        if args.preflight:
            require(args.results is None and args.plan_sha256 is None and not args.dispatch, "preflight takes only a plan")
            tasks = len(validate_plan(plan, args.rehearsal))
            print(json.dumps(dict(plan_sha256=digest, runs=2 * tasks,
                                  max_tokens=2 * tasks * plan["budget"],
                                  max_serial_seconds=2 * tasks * plan["wall_limit"])))
            return 0
        if args.dispatch:
            require(args.results is None and digest == args.plan_sha256, "need published plan digest only")
            validate_plan(plan, args.rehearsal)
            dispatch(plan, digest, args.dispatch)
            return 0
        require(args.results is not None and digest == args.plan_sha256, "need results and published plan digest")
        results = json.loads(args.results.read_bytes(), object_pairs_hook=unique)
        if args.anonymous:
            validate_plan(plan, args.rehearsal)
            jobs = assignments(plan, digest)
            require(isinstance(results, dict) and set(results) == set(jobs), "need every packet exactly once")
            pairs = {}
            for label, (task, arm) in jobs.items():
                pairs.setdefault(task["id"], {})[arm] = results[label]
            results = pairs
        result = score(plan, results, args.rehearsal)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    if args.rehearsal:
        result["stage"] = "REHEARSAL_ONLY"
        print(json.dumps(result, indent=2))
        return 0
    print(json.dumps(result, indent=2))
    return 0 if result["pilot_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
