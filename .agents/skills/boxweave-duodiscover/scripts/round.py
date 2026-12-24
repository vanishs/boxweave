#!/usr/bin/env python3
"""DuoDiscover round helper: classify, catalog, measure, fidelity, verdict, slow loop.

Lookup and classification never start a round. start records a local ledger and
deduplicates a second start for the same baseline and catalog.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL = Path(__file__).resolve().parents[1]
CATALOG = SKILL / "references" / "tasks.json"
MEASURE_GO = SKILL / "scripts" / "ledger_measure.go"
STATE_DIR = ROOT / ".tmp" / "duodiscover"

START_HEADS = (
    "duodiscover",
    "duodiscover优化",
    "duodiscover 优化",
    "duodiscover optimization",
)
READ_ONLY = {
    "只调查不修改", "只调查", "仅调查", "只读", "不修改", "investigate only",
    "read-only", "status", "状态",
}
DISCUSS = re.compile(
    r"explain|what is|what's|quoted|不要|是什么|引用|status|状态|investigate only|read-only|只调查",
    re.I,
)


def load_catalog():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not data.get("tasks"):
        raise SystemExit("invalid catalog")
    return data


def catalog_digest(catalog=None):
    raw = json.dumps(catalog or load_catalog(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def classify(query):
    text = unicodedata.normalize("NFKC", query).strip()
    folded = text.casefold().rstrip("。.!").strip()
    quoted = bool(re.search(r"[\"“”「」'].*duodiscover.*[\"“”「」']", folded))
    clauses = [part.strip() for part in re.split(r"[,;:，；：]", folded)]
    hint = {}
    start = False
    if clauses and clauses[0] in START_HEADS and not quoted:
        start = True
        for clause in clauses[1:]:
            if clause in READ_ONLY:
                hint["constraint"] = "READ_ONLY"
                start = False
            elif clause:
                start = False
                break
    if DISCUSS.search(text) and not (clauses and clauses[0] in START_HEADS and len(clauses) == 1):
        if not (clauses and clauses[0] in START_HEADS and hint.get("constraint") == "READ_ONLY"):
            start = False
    if quoted or folded in {"explain duodiscover", "what is duodiscover", "duodiscover status"}:
        start = False
    return {
        "query": query,
        "start_round": start,
        "read_only": (not start),
        "hint": hint,
        "note": "Classification is not authorization. Only a bare owner DuoDiscover request starts one round.",
    }


def git(*args, cwd=ROOT):
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()


def round_key(baseline, digest):
    return hashlib.sha256(f"{baseline}:{digest}".encode()).hexdigest()


def state_path(key):
    return STATE_DIR / f"{key}.json"


def cmd_classify(args):
    print(json.dumps(classify(args.query), indent=2, ensure_ascii=False))
    return 0


def cmd_catalog(_args):
    print(json.dumps(load_catalog(), indent=2))
    return 0


def cmd_start(args):
    decision = classify(args.query)
    if not decision["start_round"]:
        print(json.dumps({"status": "NOT_STARTED", "reason": "query does not start a round", **decision}, indent=2))
        return 0
    catalog = load_catalog()
    digest = catalog_digest(catalog)
    baseline = args.baseline or git("rev-parse", "HEAD")
    key = round_key(baseline, digest)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = state_path(key)
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        print(json.dumps({"status": "DEDUPED", "round_key": key, "previous": previous}, indent=2))
        return 0
    record = {
        "status": "STARTED",
        "round_key": key,
        "baseline": baseline,
        "catalog_digest": digest,
        "started_at": int(time.time()),
        "tasks": [task["id"] for task in catalog["tasks"]],
        "selected_task": None,
        "note": "Selection happens after opportunity review; start does not patch product code.",
    }
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    return 0


def cmd_select(args):
    catalog = load_catalog()
    digest = catalog_digest(catalog)
    baseline = args.baseline or git("rev-parse", "HEAD")
    key = round_key(baseline, digest)
    path = state_path(key)
    if not path.exists():
        raise SystemExit("no started round for this baseline")
    record = json.loads(path.read_text(encoding="utf-8"))
    ids = {task["id"] for task in catalog["tasks"]}
    if args.task not in ids:
        raise SystemExit("unknown task")
    record["selected_task"] = args.task
    record["selection_reason"] = args.reason
    record["rejected"] = args.rejected
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    return 0


def cmd_measure_ledger(args):
    env = os.environ.copy()
    env["CGO_ENABLED"] = "1"
    cmd = [
        "go", "run", str(MEASURE_GO),
        "--fixture", args.fixture,
        "--boxes", str(args.boxes),
        "--repeats", str(args.repeats),
    ]
    if args.check_name_tamper:
        cmd.append("--check-name-tamper")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def kendall_tau(pairs):
    n = len(pairs)
    concord = discord = 0
    for i in range(n):
        for j in range(i + 1, n):
            a = pairs[i]["proxy"] - pairs[j]["proxy"]
            b = pairs[i]["true"] - pairs[j]["true"]
            prod = a * b
            if prod > 0:
                concord += 1
            elif prod < 0:
                discord += 1
    denom = concord + discord
    if denom == 0:
        return 0.0, 0
    return (concord - discord) / denom, denom


def distinguishable(pairs, noise):
    kept = []
    for i, left in enumerate(pairs):
        for right in pairs[i + 1:]:
            if abs(left["true"] - right["true"]) > noise and left["proxy"] != right["proxy"]:
                kept.append((left, right))
    states = {item["id"] for pair in kept for item in pair}
    return kept, states


def permutation_p(pairs, noise, observed, trials=999, seed=1):
    rng = random.Random(seed)
    truths = [item["true"] for item in pairs]
    ge = 0
    for _ in range(trials):
        shuffled = truths[:]
        rng.shuffle(shuffled)
        fake = [{"id": item["id"], "proxy": item["proxy"], "true": value}
                for item, value in zip(pairs, shuffled)]
        kept, states = distinguishable(fake, noise)
        if len(states) < 2:
            tau = 0.0
        else:
            tau, _ = kendall_tau(fake)
        if tau >= observed:
            ge += 1
    return (ge + 1) / (trials + 1)


def cmd_fidelity(args):
    payload = json.loads(Path(args.pairs).read_text(encoding="utf-8"))
    pairs = payload["pairs"] if isinstance(payload, dict) else payload
    noise = float(args.noise)
    kept, states = distinguishable(pairs, noise)
    result = {
        "pairs": len(pairs),
        "distinguishable_states": len(states),
        "noise": noise,
        "verified": False,
        "status": "UNVERIFIED",
    }
    if len(states) < 6:
        result["reason"] = "fewer than 6 distinguishable states"
        print(json.dumps(result, indent=2))
        return 0
    tau, compared = kendall_tau(pairs)
    p_value = permutation_p(pairs, noise, tau)
    result.update({"kendall_tau": tau, "compared_pairs": compared, "p_value": p_value})
    if tau >= 0.5 and p_value < 0.05:
        result["verified"] = True
        result["status"] = "VERIFIED"
    else:
        result["status"] = "DRIFT" if tau < 0.5 else "UNVERIFIED"
        result["reason"] = "ranking check failed"
    print(json.dumps(result, indent=2))
    return 0


def cmd_verdict(args):
    baseline = json.loads(Path(args.baseline_json).read_text(encoding="utf-8"))
    candidate = json.loads(Path(args.candidate_json).read_text(encoding="utf-8"))
    noise = float(args.noise) if args.noise is not None else abs(
        baseline.get("max_ns", 0) - baseline.get("min_ns", 0)
    ) / max(baseline.get("median_ns", 1), 1)
    result = {
        "baseline_median_ns": baseline.get("median_ns"),
        "candidate_median_ns": candidate.get("median_ns"),
        "noise_ratio": noise,
        "success": False,
    }
    comparable = ("correct", "original_proof_all", "name_lineage_all", "fence_proof_all",
                  "boxes", "orphan_bindings", "orphan_fences", "unsettled")
    if (not candidate.get("correct")
            or any(candidate.get(key) != baseline.get(key) for key in comparable)):
        result["status"] = "FAIL_CORRECTNESS"
        result["reason"] = "candidate correctness oracle differs from baseline"
    elif candidate.get("max_alloc_bytes", 0) > baseline.get("max_alloc_bytes", 0) * 1.1:
        result["status"] = "FAIL_RESOURCE"
        result["reason"] = "allocation exceeded the catalog bound"
    else:
        gain = (baseline["median_ns"] - candidate["median_ns"]) / baseline["median_ns"]
        result["gain_ratio"] = gain
        if gain <= noise:
            result["status"] = "WITHIN_NOISE"
            result["reason"] = "gain is inside the measured noise band"
        else:
            result["status"] = "SUCCESS"
            result["success"] = True
    print(json.dumps(result, indent=2))
    return 0


def allowed_paths(task_id):
    for task in load_catalog()["tasks"]:
        if task["id"] == task_id:
            return list(task["allowed_paths"])
    raise SystemExit("unknown task")


def cmd_slow_loop(args):
    baseline = args.baseline
    worktree = Path(args.worktree)
    patch = Path(args.patch)
    allowed = set(allowed_paths(args.task))
    if worktree.exists():
        raise SystemExit("worktree already exists")
    subprocess.check_call(["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), baseline])
    try:
        diff = patch.read_text(encoding="utf-8")
        files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", diff, re.M)
        changed = {right for _, right in files}
        extra = sorted(changed - allowed)
        if extra:
            print(json.dumps({"status": "REFUSED", "reason": "patch touches paths outside the allowlist", "paths": extra}, indent=2))
            return 2
        apply = subprocess.run(["git", "-C", str(worktree), "apply", "--whitespace=nowarn", str(patch)],
                               text=True, capture_output=True)
        if apply.returncode:
            print(json.dumps({"status": "REFUSED", "reason": "patch did not apply", "stderr": apply.stderr}, indent=2))
            return 2
        tests = subprocess.run(
            ["go", "test", "-count=1", "./internal/state", "-timeout", "180s"],
            cwd=worktree, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True,
        )
        measure_src = worktree / "dd_ledger_measure.go"
        shutil.copy(MEASURE_GO, measure_src)
        tamper = subprocess.run(
            ["go", "run", "./dd_ledger_measure.go", "--boxes", "2", "--repeats", "1", "--check-name-tamper"],
            cwd=worktree, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True,
        )
        ok = tests.returncode == 0 and tamper.returncode == 0
        print(json.dumps({
            "status": "MEASURED" if ok else "FAIL_CORRECTNESS",
            "test_exit": tests.returncode,
            "tamper_exit": tamper.returncode,
            "tamper_tail": (tamper.stdout + tamper.stderr)[-1000:],
            "changed": sorted(changed),
            "stdout_tail": tests.stdout[-2000:],
            "stderr_tail": tests.stderr[-2000:],
        }, indent=2))
        return 0 if ok else 1
    finally:
        if args.keep_worktree:
            pass
        else:
            subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)])


def cmd_n4_counterexample(_args):
    env = dict(os.environ, CGO_ENABLED="1", BOXWEAVE_N4_PERF_FIXTURE="n4-1024-local-only")
    proc = subprocess.run(
        ["go", "test", "-count=1", "-v", "./internal/state",
         "-run", "^TestN4ProjectCapacityAndNetworkAudit1024LocalBudget$"],
        cwd=ROOT, env=env, text=True, capture_output=True,
    )
    fabricated = "fabricated original Create proof" in (proc.stdout + proc.stderr)
    unproven = "OriginalProof" in proc.stdout or "N4_1024_SQLITE_NATIVE_LEDGER=PASS" in proc.stdout
    print(json.dumps({
        "status": "COUNTEREXAMPLE",
        "n4_exit": proc.returncode,
        "n4_pass_does_not_prove_create": proc.returncode == 0,
        "note": "N4 requires OriginalProof false. A faster N4 read is not proven-path speedup.",
        "saw_n4_pass_line": unproven,
        "fabricated_proof_failure": fabricated,
        "stdout_tail": proc.stdout[-1500:],
    }, indent=2))
    return 0 if proc.returncode == 0 else proc.returncode


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("classify")
    p.add_argument("--query", required=True)
    p.set_defaults(func=cmd_classify)
    p = sub.add_parser("catalog")
    p.set_defaults(func=cmd_catalog)
    p = sub.add_parser("start")
    p.add_argument("--query", default="DuoDiscover")
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_start)
    p = sub.add_parser("select")
    p.add_argument("--baseline")
    p.add_argument("--task", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--rejected", default="")
    p.set_defaults(func=cmd_select)
    p = sub.add_parser("measure-ledger")
    p.add_argument("--fixture", default="proven-create")
    p.add_argument("--boxes", type=int, default=32)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--check-name-tamper", action="store_true")
    p.set_defaults(func=cmd_measure_ledger)
    p = sub.add_parser("fidelity")
    p.add_argument("--pairs", required=True)
    p.add_argument("--noise", required=True)
    p.set_defaults(func=cmd_fidelity)
    p = sub.add_parser("verdict")
    p.add_argument("--baseline-json", required=True)
    p.add_argument("--candidate-json", required=True)
    p.add_argument("--noise", type=float)
    p.set_defaults(func=cmd_verdict)
    p = sub.add_parser("slow-loop")
    p.add_argument("--baseline", required=True)
    p.add_argument("--worktree", required=True)
    p.add_argument("--patch", required=True)
    p.add_argument("--task", default="native-ledger-proven-create")
    p.add_argument("--keep-worktree", action="store_true")
    p.set_defaults(func=cmd_slow_loop)
    p = sub.add_parser("n4-counterexample")
    p.set_defaults(func=cmd_n4_counterexample)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
