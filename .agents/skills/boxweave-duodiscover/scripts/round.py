#!/usr/bin/env python3
"""DuoDiscover round helper: classify, catalog, measure, fidelity, verdict, slow loop.

Lookup and classification never start a round. Commands bind to a local round
record, freeze task selection, and refuse incomplete or out-of-scope evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL = Path(__file__).resolve().parents[1]
CATALOG = SKILL / "references" / "tasks.json"
MEASURE_GO = SKILL / "scripts" / "ledger_measure.go"
ROUND_PY = Path(__file__).resolve()
STATE_DIR = Path(os.environ.get("DUODISCOVER_STATE_DIR", ROOT / ".tmp" / "duodiscover"))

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
SQLITE_TASK = "native-ledger-proven-create"
TERMINAL = {"COMPLETED", "NO_CHANGE", "FAILED", "UNAVAILABLE"}
REQUIRED_REPORT = (
    "schema", "fixture", "boxes", "repeats", "samples_ns", "median_ns", "min_ns",
    "max_ns", "max_alloc_bytes", "correct", "original_proof_all", "name_lineage_all",
    "fence_proof_all", "warmup_semantic_digest", "semantic_digest", "semantic",
    "orphan_bindings", "orphan_fences", "unsettled",
)


def load_catalog():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not data.get("tasks"):
        raise SystemExit("invalid catalog")
    return data


def catalog_digest(catalog=None):
    raw = json.dumps(catalog or load_catalog(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def harness_digest():
    digest = hashlib.sha256()
    for path in (ROUND_PY, MEASURE_GO, CATALOG):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def task_by_id(task_id, catalog=None):
    for task in (catalog or load_catalog())["tasks"]:
        if task["id"] == task_id:
            return task
    raise SystemExit("unknown task")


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


def git(*args, cwd=ROOT, env=None):
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True, env=env).strip()


def round_key(baseline, digest, nonce=""):
    return hashlib.sha256(f"{baseline}:{digest}:{nonce}".encode()).hexdigest()


def state_path(key):
    return STATE_DIR / f"{key}.json"


def latest_record(baseline, digest):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    matches = []
    for path in STATE_DIR.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if record.get("baseline") == baseline and record.get("catalog_digest") == digest:
            matches.append(record)
    matches.sort(key=lambda item: item.get("started_at", 0))
    return matches[-1] if matches else None


def save_record(record):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path(record["round_key"]).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def load_active_record(baseline=None):
    catalog = load_catalog()
    digest = catalog_digest(catalog)
    baseline = baseline or git("rev-parse", "HEAD")
    record = latest_record(baseline, digest)
    if record is None:
        raise SystemExit("no started round for this baseline")
    return record


def budget_remaining(record, task, final_retest=False):
    budget = task["budget"]
    elapsed = int(time.time()) - int(record["started_at"])
    if elapsed > int(budget["wall_clock_seconds"]):
        return False, "wall clock budget exhausted"
    used = int(record.get("true_evals_used", 0))
    limit = int(budget["true_evals"])
    reserve = int(budget["reserve_final_retests"])
    allowed = limit if final_retest else max(limit - reserve, 0)
    if used >= allowed:
        return False, "true evaluation budget exhausted"
    return True, ""


def consume_eval(record, task, final_retest=False):
    ok, reason = budget_remaining(record, task, final_retest=final_retest)
    if not ok:
        raise SystemExit(reason)
    record["true_evals_used"] = int(record.get("true_evals_used", 0)) + 1
    save_record(record)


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
    previous = latest_record(baseline, digest)
    if previous and previous.get("status") not in TERMINAL:
        previous["status"] = "RESUMED"
        save_record(previous)
        print(json.dumps({"status": "RESUMED", "round_key": previous["round_key"], "record": previous}, indent=2))
        return 0
    if previous and previous.get("status") in TERMINAL and not args.fresh:
        print(json.dumps({"status": "DEDUPED", "round_key": previous["round_key"], "previous": previous}, indent=2))
        return 0
    nonce = str(time.time_ns()) if args.fresh or previous else ""
    key = round_key(baseline, digest, nonce)
    record = {
        "status": "STARTED",
        "round_key": key,
        "baseline": baseline,
        "catalog_digest": digest,
        "harness_digest": harness_digest(),
        "started_at": int(time.time()),
        "tasks": [task["id"] for task in catalog["tasks"]],
        "selected_task": None,
        "true_evals_used": 0,
        "note": "Selection happens after opportunity review; start does not patch product code.",
    }
    save_record(record)
    print(json.dumps(record, indent=2))
    return 0


def cmd_select(args):
    record = load_active_record(args.baseline)
    if record.get("status") in TERMINAL:
        raise SystemExit("round already finished")
    if record.get("selected_task"):
        raise SystemExit("task selection is frozen")
    if record.get("true_evals_used"):
        raise SystemExit("cannot select after measurement")
    task = task_by_id(args.task)
    record["selected_task"] = args.task
    record["selection_reason"] = args.reason
    record["rejected"] = args.rejected
    if task["kind"] != "product_source":
        record["status"] = "UNAVAILABLE"
        record["unavailable_reason"] = task.get("inapplicable_when") or "no evaluator for this task kind"
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0
    record["status"] = "SELECTED"
    save_record(record)
    print(json.dumps(record, indent=2))
    return 0


def require_sqlite_task(record):
    task_id = record.get("selected_task")
    if not task_id:
        raise SystemExit("select a catalog task before measuring")
    task = task_by_id(task_id)
    if task["kind"] != "product_source" or task_id != SQLITE_TASK:
        raise SystemExit("selected task has no SQLite evaluator")
    return task


def cmd_measure_ledger(args):
    record = load_active_record(args.baseline)
    task = require_sqlite_task(record)
    consume_eval(record, task, final_retest=args.final_retest)
    boxes = args.boxes if args.boxes is not None else int(task["budget"]["boxes"])
    env = os.environ.copy()
    env["CGO_ENABLED"] = "1"
    cmd = [
        "go", "run", str(MEASURE_GO),
        "--fixture", args.fixture,
        "--boxes", str(boxes),
        "--repeats", str(args.repeats),
    ]
    if args.check_name_tamper:
        cmd.append("--check-name-tamper")
    proc = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def eligible_pairs(pairs, noise):
    kept = []
    for i, left in enumerate(pairs):
        for right in pairs[i + 1:]:
            if abs(left["true"] - right["true"]) > noise and left["proxy"] != right["proxy"]:
                kept.append((left, right))
    return kept


def kendall_tau_pairs(kept):
    concord = discord = 0
    for left, right in kept:
        prod = (left["proxy"] - right["proxy"]) * (left["true"] - right["true"])
        if prod > 0:
            concord += 1
        elif prod < 0:
            discord += 1
    denom = concord + discord
    if denom == 0:
        return 0.0, 0
    return (concord - discord) / denom, denom


def permutation_p(pairs, noise, observed, trials=999, seed=1):
    rng = random.Random(seed)
    truths = [item["true"] for item in pairs]
    ge = 0
    for _ in range(trials):
        shuffled = truths[:]
        rng.shuffle(shuffled)
        fake = [{"id": item["id"], "proxy": item["proxy"], "true": value}
                for item, value in zip(pairs, shuffled)]
        tau, compared = kendall_tau_pairs(eligible_pairs(fake, noise))
        if compared == 0:
            tau = 0.0
        if tau >= observed:
            ge += 1
    return (ge + 1) / (trials + 1)


def validate_pairs(pairs):
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list")
    ids = []
    for item in pairs:
        if not isinstance(item, dict):
            raise ValueError("pair must be an object")
        if item.get("correct") is False or item.get("control"):
            raise ValueError("incorrect controls are not performance evidence")
        for key in ("id", "proxy", "true"):
            if key not in item:
                raise ValueError(f"missing {key}")
        if not isinstance(item["proxy"], (int, float)) or not isinstance(item["true"], (int, float)):
            raise ValueError("scores must be numeric")
        if not math.isfinite(item["proxy"]) or not math.isfinite(item["true"]):
            raise ValueError("scores must be finite")
        ids.append(item["id"])
    if len(set(ids)) != len(ids):
        raise ValueError("candidate states must be distinct")
    return pairs


def resolve_noise(args, pairs):
    if args.noise is None and args.noise_ratio is None:
        raise SystemExit("measured noise is required")
    if args.noise is not None and args.noise_ratio is not None:
        raise SystemExit("pass either --noise or --noise-ratio")
    if args.noise is not None:
        noise = float(args.noise)
        unit = "absolute score units"
    else:
        truths = sorted(item["true"] for item in pairs)
        mid = truths[len(truths) // 2]
        noise = abs(float(args.noise_ratio)) * abs(mid)
        unit = "absolute score units converted from relative noise"
    if noise <= 0:
        raise SystemExit("noise must be positive")
    return noise, unit


def cmd_fidelity(args):
    payload = json.loads(Path(args.pairs).read_text(encoding="utf-8"))
    pairs = payload["pairs"] if isinstance(payload, dict) else payload
    try:
        pairs = validate_pairs(pairs)
        noise, unit = resolve_noise(args, pairs)
    except (ValueError, SystemExit) as exc:
        print(json.dumps({"verified": False, "status": "UNVERIFIED", "reason": str(exc)}, indent=2))
        return 0
    kept = eligible_pairs(pairs, noise)
    states = {item["id"] for pair in kept for item in pair}
    result = {
        "pairs": len(pairs),
        "distinguishable_states": len(states),
        "noise": noise,
        "noise_unit": unit,
        "verified": False,
        "status": "UNVERIFIED",
    }
    if len(states) < 6:
        result["reason"] = "fewer than 6 distinguishable states"
        print(json.dumps(result, indent=2))
        return 0
    tau, compared = kendall_tau_pairs(kept)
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


def report_complete(report):
    missing = [key for key in REQUIRED_REPORT if key not in report]
    if missing:
        return False, f"missing fields: {missing}"
    samples = report["samples_ns"]
    if not isinstance(samples, list) or len(samples) != report["repeats"] or not samples:
        return False, "incomplete samples"
    if any(not isinstance(value, int) or value <= 0 for value in samples):
        return False, "invalid samples"
    if report["median_ns"] <= 0 or report["max_alloc_bytes"] <= 0:
        return False, "missing timing or resource data"
    if report["warmup_semantic_digest"] != report["semantic_digest"]:
        return False, "warmup digest mismatch"
    if not report.get("correct"):
        return False, "correctness flag is false"
    return True, ""


def cmd_verdict(args):
    baseline = json.loads(Path(args.baseline_json).read_text(encoding="utf-8"))
    candidate = json.loads(Path(args.candidate_json).read_text(encoding="utf-8"))
    result = {"success": False}
    for label, report in (("baseline", baseline), ("candidate", candidate)):
        ok, reason = report_complete(report)
        if not ok:
            result.update({"status": "INVALID_EVIDENCE", "reason": f"{label}: {reason}"})
            print(json.dumps(result, indent=2))
            return 0
    bind_keys = ("round_key", "task", "baseline", "harness_digest", "workload", "boxes", "fixture")
    for key in bind_keys:
        if key in baseline or key in candidate:
            if baseline.get(key) != candidate.get(key) or baseline.get(key) in (None, ""):
                result.update({"status": "INVALID_EVIDENCE", "reason": f"mismatched {key}"})
                print(json.dumps(result, indent=2))
                return 0
    if args.require_bindings:
        for report in (baseline, candidate):
            if not report.get("tests_ok") or not report.get("tamper_ok"):
                result.update({"status": "FAIL_CORRECTNESS", "reason": "tests or tamper evidence missing or failed"})
                print(json.dumps(result, indent=2))
                return 0
    if baseline["semantic"] != candidate["semantic"] or baseline["semantic_digest"] != candidate["semantic_digest"]:
        result.update({"status": "FAIL_CORRECTNESS", "reason": "ledger semantics differ"})
        print(json.dumps(result, indent=2))
        return 0
    comparable = ("correct", "original_proof_all", "name_lineage_all", "fence_proof_all",
                  "boxes", "orphan_bindings", "orphan_fences", "unsettled")
    if any(candidate.get(key) != baseline.get(key) for key in comparable):
        result.update({"status": "FAIL_CORRECTNESS", "reason": "candidate correctness oracle differs from baseline"})
        print(json.dumps(result, indent=2))
        return 0
    task = task_by_id(args.task)
    ratio = float(task["resource_bounds"]["max_alloc_ratio"])
    noise = float(args.noise) if args.noise is not None else abs(
        baseline["max_ns"] - baseline["min_ns"]
    ) / baseline["median_ns"]
    result.update({
        "baseline_median_ns": baseline["median_ns"],
        "candidate_median_ns": candidate["median_ns"],
        "noise_ratio": noise,
        "noise_unit": "relative to baseline median",
    })
    if candidate["max_alloc_bytes"] > baseline["max_alloc_bytes"] * ratio:
        result.update({"status": "FAIL_RESOURCE", "reason": "allocation exceeded the catalog bound"})
    else:
        gain = (baseline["median_ns"] - candidate["median_ns"]) / baseline["median_ns"]
        result["gain_ratio"] = gain
        if gain <= noise:
            result.update({"status": "WITHIN_NOISE", "reason": "gain is inside the measured noise band"})
        else:
            result.update({"status": "SUCCESS", "success": True})
    print(json.dumps(result, indent=2))
    return 0


def parse_raw_delta(raw):
    if not raw:
        return []
    parts = raw.split(b"\0")
    if parts[-1] == b"":
        parts = parts[:-1]
    rows = []
    i = 0
    while i < len(parts):
        header = parts[i].decode("utf-8", "surrogateescape")
        if not header.startswith(":"):
            raise ValueError("unexpected diff-index header")
        fields = header[1:].split()
        if len(fields) != 5:
            raise ValueError("unexpected diff-index fields")
        src_mode, dst_mode, _src, _dst, status = fields
        i += 1
        if i >= len(parts):
            raise ValueError("missing path")
        path = parts[i].decode("utf-8", "surrogateescape")
        i += 1
        other = None
        if status.startswith("R") or status.startswith("C"):
            if i >= len(parts):
                raise ValueError("missing rename destination")
            other = parts[i].decode("utf-8", "surrogateescape")
            i += 1
        rows.append({
            "src_mode": src_mode, "dst_mode": dst_mode, "status": status,
            "path": path, "other": other,
        })
    return rows


def inspect_patch(baseline, patch, allowed):
    patch = Path(patch).expanduser().resolve()
    if not patch.is_file():
        return {"status": "REFUSED", "reason": "patch path is not a file", "patch": str(patch)}
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        env = dict(os.environ, GIT_INDEX_FILE=str(index))
        subprocess.check_call(["git", "-C", str(ROOT), "read-tree", baseline], env=env)
        apply = subprocess.run(
            ["git", "-C", str(ROOT), "apply", "--cached", "--whitespace=nowarn", str(patch)],
            env=env, text=True, capture_output=True,
        )
        if apply.returncode:
            return {"status": "REFUSED", "reason": "patch did not apply to isolated index", "stderr": apply.stderr}
        raw = subprocess.check_output(
            ["git", "-C", str(ROOT), "diff-index", "--cached", "--raw", "-z", baseline], env=env,
        )
    try:
        rows = parse_raw_delta(raw)
    except ValueError as exc:
        return {"status": "REFUSED", "reason": str(exc)}
    if not rows:
        return {"status": "REFUSED", "reason": "empty candidate delta"}
    paths = set()
    problems = []
    for row in rows:
        for path in (row["path"], row["other"]):
            if path:
                paths.add(path)
        modes = {row["src_mode"], row["dst_mode"]} - {"000000"}
        if any(mode not in {"100644", "100755"} for mode in modes):
            problems.append({"path": row["path"], "reason": "NON_REGULAR_MODE", "modes": sorted(modes)})
        if row["src_mode"] not in {"000000", row["dst_mode"]} and row["dst_mode"] != "000000":
            if row["src_mode"] != row["dst_mode"]:
                problems.append({"path": row["path"], "reason": "MODE_CHANGE"})
        if row["status"].startswith("R") or row["status"].startswith("C"):
            problems.append({"path": row["path"], "reason": "RENAME_OR_COPY", "other": row["other"]})
    extra = sorted(path for path in paths if path not in allowed)
    if extra:
        problems.append({"paths": extra, "reason": "OUTSIDE_ALLOWLIST"})
    if problems:
        return {"status": "REFUSED", "reason": "candidate delta is out of scope", "problems": problems, "paths": sorted(paths)}
    return {"status": "ACCEPTED", "paths": sorted(paths), "patch": str(patch), "rows": rows}


def run_measure(cwd, boxes, repeats, tamper=False):
    measure_src = Path(cwd) / "dd_ledger_measure.go"
    shutil.copy(MEASURE_GO, measure_src)
    cmd = ["go", "run", "./dd_ledger_measure.go", "--boxes", str(boxes), "--repeats", str(repeats)]
    if tamper:
        cmd.append("--check-name-tamper")
    proc = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        payload = {"correct": False, "error": proc.stdout + proc.stderr}
    payload["exit"] = proc.returncode
    return payload


def cmd_slow_loop(args):
    patch = Path(args.patch).expanduser().resolve()
    record = load_active_record(args.record_baseline)
    task = require_sqlite_task(record)
    inspect = inspect_patch(args.baseline, patch, set(task["allowed_paths"]))
    if inspect["status"] != "ACCEPTED":
        print(json.dumps(inspect, indent=2))
        return 2
    consume_eval(record, task, final_retest=args.final_retest)
    worktree = Path(args.worktree).expanduser().resolve()
    if worktree.exists():
        raise SystemExit("worktree already exists")
    subprocess.check_call(
        ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), args.baseline],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    go_invoked = False
    try:
        apply = subprocess.run(
            ["git", "-C", str(worktree), "apply", "--whitespace=nowarn", str(patch)],
            text=True, capture_output=True,
        )
        if apply.returncode:
            print(json.dumps({"status": "REFUSED", "reason": "patch did not apply", "stderr": apply.stderr}, indent=2))
            return 2
        go_invoked = True
        tests = subprocess.run(
            ["go", "test", "-count=1", "./internal/state", "-timeout", "180s"],
            cwd=worktree, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True,
        )
        boxes = int(task["budget"]["boxes"])
        measured = run_measure(worktree, boxes, 2, tamper=True)
        ok = tests.returncode == 0 and measured.get("exit") == 0 and measured.get("correct")
        measured.update({
            "round_key": record["round_key"],
            "task": task["id"],
            "baseline": args.baseline,
            "candidate_diff": hashlib.sha256(patch.read_bytes()).hexdigest(),
            "harness_digest": harness_digest(),
            "workload": task["workload"],
            "tests_ok": tests.returncode == 0,
            "tamper_ok": measured.get("exit") == 0 and "forged name" not in str(measured.get("error", "")),
        })
        print(json.dumps({
            "status": "MEASURED" if ok else "FAIL_CORRECTNESS",
            "changed": inspect["paths"],
            "test_exit": tests.returncode,
            "measurement": measured,
            "stdout_tail": tests.stdout[-2000:],
            "stderr_tail": tests.stderr[-2000:],
        }, indent=2))
        return 0 if ok else 1
    finally:
        if not args.keep_worktree:
            subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)])
        if not go_invoked:
            pass


def cmd_finish(args):
    record = load_active_record(args.baseline)
    if args.outcome not in TERMINAL:
        raise SystemExit("unknown terminal outcome")
    record["status"] = args.outcome
    record["terminal_reason"] = args.reason
    record["finished_at"] = int(time.time())
    save_record(record)
    print(json.dumps(record, indent=2))
    return 0


def cmd_status(args):
    record = load_active_record(args.baseline)
    print(json.dumps(record, indent=2))
    return 0


def cmd_n4_counterexample(_args):
    env = dict(os.environ, CGO_ENABLED="1", BOXWEAVE_N4_PERF_FIXTURE="n4-1024-local-only")
    proc = subprocess.run(
        ["go", "test", "-count=1", "-v", "./internal/state",
         "-run", "^TestN4ProjectCapacityAndNetworkAudit1024LocalBudget$"],
        cwd=ROOT, env=env, text=True, capture_output=True,
    )
    print(json.dumps({
        "status": "COUNTEREXAMPLE",
        "n4_exit": proc.returncode,
        "n4_pass_does_not_prove_create": proc.returncode == 0,
        "note": "N4 requires OriginalProof false. A faster N4 read is not proven-path speedup.",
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
    p.add_argument("--fresh", action="store_true")
    p.set_defaults(func=cmd_start)
    p = sub.add_parser("select")
    p.add_argument("--baseline")
    p.add_argument("--task", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--rejected", default="")
    p.set_defaults(func=cmd_select)
    p = sub.add_parser("measure-ledger")
    p.add_argument("--baseline")
    p.add_argument("--fixture", default="proven-create")
    p.add_argument("--boxes", type=int)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--check-name-tamper", action="store_true")
    p.add_argument("--final-retest", action="store_true")
    p.set_defaults(func=cmd_measure_ledger)
    p = sub.add_parser("fidelity")
    p.add_argument("--pairs", required=True)
    p.add_argument("--noise", type=float)
    p.add_argument("--noise-ratio", type=float)
    p.set_defaults(func=cmd_fidelity)
    p = sub.add_parser("verdict")
    p.add_argument("--baseline-json", required=True)
    p.add_argument("--candidate-json", required=True)
    p.add_argument("--noise", type=float)
    p.add_argument("--task", default=SQLITE_TASK)
    p.add_argument("--require-bindings", action="store_true")
    p.set_defaults(func=cmd_verdict)
    p = sub.add_parser("slow-loop")
    p.add_argument("--baseline", required=True)
    p.add_argument("--record-baseline")
    p.add_argument("--worktree", required=True)
    p.add_argument("--patch", required=True)
    p.add_argument("--task", default=SQLITE_TASK)
    p.add_argument("--keep-worktree", action="store_true")
    p.add_argument("--final-retest", action="store_true")
    p.set_defaults(func=cmd_slow_loop)
    p = sub.add_parser("finish")
    p.add_argument("--baseline")
    p.add_argument("--outcome", required=True)
    p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_finish)
    p = sub.add_parser("status")
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("n4-counterexample")
    p.set_defaults(func=cmd_n4_counterexample)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
