#!/usr/bin/env python3
"""DuoDiscover round helper: opportunity, freeze, evaluate, fidelity, verdict.

Lookup and classification never start a round. Authoritative commands bind to a
local round record, freeze the true evaluation, and refuse incomplete evidence.
The SQLite ledger path is an optional helper, not the default round.
Nomination happens only through verdict.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SKILL = Path(__file__).resolve().parents[1]
FAMILIES = SKILL / "references" / "families.json"
CATALOG = FAMILIES
MEASURE_GO = SKILL / "scripts" / "ledger_measure.go"
ROUND_PY = Path(__file__).resolve()
STATE_DIR = Path(os.environ.get("DUODISCOVER_STATE_DIR", ROOT / ".tmp" / "duodiscover"))
PENDING_INVENTORY_MAX_AGE_NS = 30 * 60 * 1_000_000_000

START_HEADS = (
    "duodiscover",
    "duodiscover优化",
    "duodiscover 优化",
    "duodiscover optimization",
    "duodiscover duodiscover",
)
DEBUG_HEADS = {
    "duodiscover duodiscover",
}
DEBUG_AGENT_STEPS = (
    "source_ci_inspection",
    "recent_source_inspection",
    "related_skills",
    "family_or_cost_comparison",
    "lead_catalog",
)
SEARCH_SURFACES = (
    {
        "id": "mcp-tools",
        "look_for": "caller-visible waits, refusals and contract friction",
    },
    {
        "id": "control-lifecycle",
        "look_for": "create, start, stop, rebuild, clone and wait costs or defects",
    },
    {
        "id": "state-reads",
        "look_for": "wrong, missing or refused reads, plus inventory, ledger, history and diagnosis costs still paid on this baseline",
    },
    {
        "id": "recovery-unknown",
        "look_for": "UNKNOWN, recover, cancel, original-effect defects and remaining waits",
    },
    {
        "id": "network-connectivity",
        "look_for": "peer, forward, internet and LAN behavior",
    },
    {
        "id": "install-upgrade",
        "look_for": "install, upgrade, maintenance and host layout",
    },
    {
        "id": "ci-tests",
        "look_for": "failing tests, regressions and engineering cost, separate from product latency",
    },
    {
        "id": "correctness-refusal",
        "look_for": "wrong behavior, weakened oracles and refusal semantics",
    },
)
SEARCH_SURFACE_IDS = {row["id"] for row in SEARCH_SURFACES}
DEFECT_CHECK_ALIASES = {"source_tests", "recent_ci", "recent_source"}
PRODUCT_SOURCE_PREFIXES = ("internal/", "cmd/", "scripts/")
TESTS_ONLY_EVIDENCE = re.compile(
    r"\b(tests?|ci|suite|passed|green|failing tests?|no reproduced defect)\b",
    re.I,
)
SEARCH_METHOD = (
    "Survey several BoxWeave surfaces on this baseline before choosing a topic.",
    "List remaining costs, defects and waits from more than one surface and family.",
    "Inspect failing tests, recent CI and correctness or recovery symptoms. Unobserved is not none found.",
    "Read recently changed product files and compare sibling readers of the same ledger fact. Passing tests are not none found.",
    "Mark last-handoff, already-landed and saturated topics as covered or skip unless remaining cost or a remaining defect was remeasured.",
    "Keep a catalog of at least three leads from at least two families and two surfaces, including one inspected correctness or recovery lead.",
    "Do not skip a reproduced defect only because a latency lead is easier to measure.",
    "Do not skip a correctness or recovery lead only because existing tests passed.",
    "Choose one feasible remaining candidate. Do not default to the previous topic or a named historical PR.",
    "After a confirmed candidate, remeasure sibling readers of the chosen fact and continue remaining disagreements before finish.",
    "A leftover create-time name after a later rename is one fact. Compare and close out its sibling readers, including create-pin repair.",
    "Do not mark an unclosed remaining defect covered, skip or none_found unless that remaining defect was remeasured.",
)
LEAD_STATUSES = {"candidate", "covered", "skip"}
DEFECT_OUTCOMES = {"defect_found", "none_found", "unobserved", "blocked"}
CLOSEOUT_STATUSES = {"closed", "remaining", "blocked"}
PERFORMANCE_REMAINING_GAINS = {"within_noise", "none", "material"}
CLOSURE_RESET_KEYS = (
    "contract",
    "selected_task",
    "selection_reason",
    "workload",
    "check_digest",
    "baseline_dry_run",
    "nominated_diff",
    "nominated_paths",
    "candidate_success",
    "confirmed_final",
    "last_verdict",
    "evaluations",
    "evaluation_reports",
    "candidate_paths",
    "yardstick",
    "sigma_hat",
    "noise_model",
    "noise_df",
    "frozen_noise_ratio",
    "search_mode",
    "cost_ratio",
    "last_true_eval_ns",
    "last_fidelity",
    "true_cost",
    "usable_true_cost",
    "rejected",
)
REPAIR_FAMILIES = {"correctness-reliability", "mcp-usability", "installed-native"}
LATENCY_FAMILIES = {"source-latency", "engineering-efficiency", "maintainability"}
DEBUG_OPTIONAL_STEPS = (
    "baseline_dry_run",
    "host_status_or_mcp_unavailable",
    "attention_vs_issues_or_mcp_unavailable",
)
FAIL_LINE = re.compile(
    r"(--- FAIL:|^\s*\S+_test\.go:\d+:|panic:|fatal error:|FAIL\t)",
    re.M,
)
SECRET_KEY = re.compile(r"(token|secret|password|credential|authorization|api[_-]?key)", re.I)
MAX_DEBUG_CHARS = 4000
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
    "schema", "role", "fixture", "boxes", "repeats", "samples_ns", "median_ns", "min_ns",
    "max_ns", "max_alloc_bytes", "correct", "original_proof_all", "name_lineage_all",
    "fence_proof_all", "warmup_semantic_digest", "semantic_digest", "semantic",
    "orphan_bindings", "orphan_fences", "unsettled", "round_key", "task", "baseline",
    "harness_digest", "workload", "tests_ok", "tamper_ok", "candidate_id",
)


def load_families():
    data = json.loads(FAMILIES.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not data.get("families"):
        raise SystemExit("invalid families")
    return data


def load_catalog():
    return load_families()


def catalog_digest(catalog=None):
    raw = json.dumps(catalog or load_families(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def harness_digest():
    digest = hashlib.sha256()
    for path in (ROUND_PY, MEASURE_GO, FAMILIES):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def family_by_id(family_id, families=None):
    for family in (families or load_families())["families"]:
        if family["id"] == family_id:
            return family
    raise SystemExit("unknown family")


def helper_by_id(task_id, families=None):
    for helper in (families or load_families()).get("helpers", []):
        if helper["id"] == task_id:
            return helper
    raise SystemExit("unknown helper")


def task_by_id(task_id, catalog=None):
    helper = helper_by_id(task_id, catalog)
    family = family_by_id(helper["family"], catalog)
    task = dict(family)
    task.update(helper)
    task["kind"] = "product_source" if helper.get("evaluator") == "sqlite-ledger" else family["kind"]
    return task


CONTRACT_REQUIRED = (
    "family", "title", "workload", "primary_metric", "correctness",
    "allowed_paths", "evaluator", "budget",
)


MCP_PROSE = "docs/design/MCP_TOOL_CONTRACTS.md"
MCP_SCHEMA = "docs/design/MCP_SCHEMA.json"


def scope_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def required_result_members(schema):
    """Enumerate required properties at their own schema location, including array and union branches."""
    members = set()

    def visit(node, prefix):
        if not isinstance(node, dict):
            return
        if any(key in node for key in ("$ref", "$dynamicRef")):
            raise SystemExit("resolve schema references before claiming coverage")
        for key in node.get("required", []):
            members.add(prefix + "/" + key.replace("~", "~0").replace("/", "~1"))
        for name, child in node.get("properties", {}).items():
            visit(child, prefix + "/" + name.replace("~", "~0").replace("/", "~1"))
        for key in ("items", "additionalProperties", "contains", "if", "then", "else"):
            visit(node.get(key), prefix + "/@" + key)
        for key in ("oneOf", "allOf", "anyOf", "prefixItems"):
            for index, child in enumerate(node.get(key, [])):
                visit(child, prefix + f"/@{key}/{index}")

    for tool in schema["tools"]:
        visit(tool.get("outputSchema"), tool["name"])
    return sorted(members)


def scope_population(baseline, selector):
    commit = resolve_commit(baseline)
    if selector == "mcp-results":
        members = required_result_members(json.loads(git("show", commit + ":" + MCP_SCHEMA)))
    elif isinstance(selector, str) and re.fullmatch(r"literal:[A-Za-z_][A-Za-z_0-9.]{1,127}", selector):
        # Fixed paths and literal search. Membership stays pinned to the baseline after edits.
        proc = subprocess.run(["git", "-C", str(ROOT), "grep", "-n", "-I", "-F", "-e",
                               selector.split(":", 1)[1], commit, "--", *PRODUCT_SOURCE_PREFIXES],
                              text=True, capture_output=True)
        if proc.returncode not in (0, 1):
            raise SystemExit("cannot enumerate tracked scope")
        members = []
        for line in proc.stdout.splitlines():
            _, path, number, _ = line.split(":", 3)
            if is_recent_product_file(path) and path.endswith((".go", ".py")):
                members.append(path + ":" + number)
    else:
        raise SystemExit("scope selector must be mcp-results or literal:Symbol")
    if not members:
        raise SystemExit("empty repair population")
    return sorted(members)


def cmd_scope(args):
    baseline = resolve_commit(args.baseline)
    members = scope_population(baseline, args.selector)
    digest = scope_hash(members)
    result = {"baseline": baseline, "selector": args.selector, "total": len(members),
              "population_digest": digest}
    if args.expect_digest is not None:
        result["population_changed"] = digest != args.expect_digest
    else:
        result["members"] = members
    print(json.dumps(result))
    return int(result.get("population_changed", False))


def validate_scope(contract):
    scope = contract.get("repair_scope")
    paths = contract.get("allowed_paths")
    if not isinstance(paths, list):
        raise SystemExit("allowed_paths must be a list")
    prose = MCP_PROSE in paths
    if "repair_scope" not in contract and not prose and "repair_group" not in contract:
        return
    if not isinstance(scope, dict) or not isinstance(scope.get("selector"), str) or not scope["selector"]:
        raise SystemExit("grouped or MCP contract repairs require repair_scope before dry-run")
    if (contract.get("decision") != "correctness" or contract.get("evaluator") != "frozen-check"
            or not isinstance(contract.get("check"), dict) or contract["check"].get("kind") != "python"):
        raise SystemExit("repair_scope requires a frozen Python correctness check")
    for key in ("impact", "prevention"):
        if not isinstance(scope.get(key), str) or not scope[key].strip():
            raise SystemExit("repair_scope needs user impact and a prevention decision")
    if scope["selector"] == "mcp-results" and not prose:
        raise SystemExit("mcp-results requires the MCP contract prose path")
    if prose:
        if scope["selector"] != "mcp-results" or MCP_SCHEMA in contract["allowed_paths"]:
            raise SystemExit("MCP prose needs mcp-results with an independent unchanged schema")
        if (scope.get("harm") not in ("wrong_action", "misread_state", "unsafe_retry")
                or not isinstance(scope.get("witness"), str) or not scope["witness"].strip()):
            raise SystemExit("field absence alone is insufficient: document caller harm and witness")
    deferred = scope.get("deferred", {})
    if not isinstance(deferred, dict) or any(not isinstance(v, str) or not v.strip() for v in deferred.values()):
        raise SystemExit("deferred members require a reason per member")


def scope_baseline(contract, baseline, payload):
    scope = contract["repair_scope"]
    members = scope_population(baseline, scope["selector"])
    values = payload.get("scope_results")
    if not isinstance(values, dict) or set(values) != set(members):
        raise SystemExit("scope_results must cover the exact baseline population from scope")
    failed, unknown, exempt = [], {}, {}
    for name in members:
        value = values[name]
        if value is False:
            failed.append(name)
        elif value is not True:
            kind, _, reason = str(value).partition(":")
            if kind not in ("unknown", "exempt") or not reason.strip():
                raise SystemExit("each scope result needs a boolean or an explained unknown/exempt")
            (unknown if kind == "unknown" else exempt)[name] = reason
    deferred = scope.get("deferred", {})
    if not set(deferred) <= set(failed):
        raise SystemExit("only observed failures may be deferred")
    targets = sorted(set(failed) - set(deferred))
    if not targets or not any(value is True for value in values.values()):
        raise SystemExit("scope needs a reproduced target and a passing member")
    if "repair_group" in contract and len(targets) < len(contract["repair_group"]["failures"]):
        raise SystemExit("a grouped repair needs a distinct targeted member for every failing case")
    if MCP_PROSE in contract.get("allowed_paths", []) and scope.get("witness") not in targets:
        raise SystemExit("MCP impact witness must name a targeted failing schema member")
    expected = {**values, **dict.fromkeys(targets, True)}
    return {"selector": scope["selector"], "population_digest": scope_hash(members),
            "scope_digest": scope_hash(scope), "baseline_digest": scope_hash(values),
            "candidate_digest": scope_hash(expected), "total": len(members),
            "checked": len(members) - len(exempt) - len(unknown), "targeted": len(targets),
            "excluded": len(exempt), "unknown": len(unknown), "deferred": len(deferred),
            "open": bool(unknown or deferred)}


def scope_receipt(record):
    return (record.get("baseline_dry_run") or {}).get("coverage")


def check_scope_results(record, payload, side):
    receipt = scope_receipt(record)
    if not receipt:
        if (record.get("contract") or {}).get("repair_scope"):
            raise SystemExit("missing frozen repair scope receipt")
        return
    digest = scope_hash(payload.get("scope_results"))
    if digest != receipt[side + "_digest"]:
        payload.update(correct=False, failure_kind="harness" if side == "baseline" else "oracle",
                       reason="scope_results drift: check missing, changed or still failing members")
    return digest


def open_scope(record):
    return bool((scope_receipt(record) or {}).get("open"))


def validate_repair_group(contract):
    """One rule, independently observed failures and an unaffected control."""
    if "repair_group" not in contract:
        return
    group = contract["repair_group"]
    if (contract.get("decision") != "correctness" or contract.get("evaluator") != "frozen-check"
            or not isinstance(contract.get("check"), dict) or contract["check"].get("kind") != "python"
            or contract.get("family") not in REPAIR_FAMILIES):
        raise SystemExit("repair_group needs a Python frozen correctness check in a repair family")
    if (not isinstance(group, dict) or not isinstance(group.get("rule"), str)
            or not group["rule"].strip()):
        raise SystemExit("repair_group needs one shared observable rule")
    seen = set()
    for key, minimum in (("failures", 2), ("controls", 1)):
        cases = group.get(key)
        if not isinstance(cases, list) or len(cases) < minimum:
            raise SystemExit(f"repair_group needs at least {minimum} {key}")
        for case in cases:
            if not isinstance(case, str) or not case.strip() or case != case.strip() or case in seen:
                raise SystemExit("repair_group requires distinct nonblank case names")
            seen.add(case)


def check_repair_cases(contract, payload, side):
    group = contract.get("repair_group")
    if not group:
        return
    results = payload.get("case_results")
    expected = {**dict.fromkeys(group["failures"], False), **dict.fromkeys(group["controls"], True)}
    if (not isinstance(results, dict) or results.keys() != expected.keys()
            or any(type(value) is not bool for value in results.values())):
        payload.update(correct=False, failure_kind="harness",
                       reason="case_results must report an exact boolean for every frozen repair case")
    elif side == "baseline" and results != expected:
        payload.update(correct=False, failure_kind="harness",
                       reason="baseline must reproduce every grouped failure and pass every control")
    elif side == "candidate" and not all(results.values()) and payload.get("correct") is True:
        payload.update(correct=False, failure_kind="oracle",
                       reason="candidate must repair every grouped failure and preserve every control")


def validate_contract(contract, families=None):
    families = families or load_families()
    missing = [key for key in CONTRACT_REQUIRED if key not in contract]
    if missing:
        raise SystemExit(f"contract missing fields: {missing}")
    validate_repair_group(contract)
    validate_scope(contract)
    family = family_by_id(contract["family"], families)
    if not isinstance(contract["correctness"], list) or not contract["correctness"]:
        raise SystemExit("contract needs correctness oracles")
    budget = contract["budget"]
    for key in ("noise_repeats", "true_evals", "reserve_final_retests", "wall_clock_seconds"):
        if int(budget.get(key, 0)) <= 0:
            raise SystemExit(f"invalid budget {key}")
    if int(budget["noise_repeats"]) < 2:
        raise SystemExit("noise_repeats must be at least 2")
    if contract["evaluator"] == "sqlite-ledger":
        helper = helper_by_id(SQLITE_TASK, families)
        if contract["family"] != helper["family"]:
            raise SystemExit("sqlite-ledger helper is source-latency only")
        if set(contract["allowed_paths"]) - set(helper["allowed_paths"]):
            raise SystemExit("sqlite-ledger contract exceeds helper allowed paths")
        if int(budget.get("boxes", 0)) != int(helper["budget"]["boxes"]):
            raise SystemExit("sqlite-ledger contract must keep the helper box count")
    readonly = set(family.get("readonly", []))
    if any(path in readonly for path in contract["allowed_paths"]):
        raise SystemExit("contract allows a readonly surface")
    oracle_paths = contract.get("oracle_paths") or []
    if not isinstance(oracle_paths, list):
        raise SystemExit("oracle_paths must be a list")
    if set(contract["allowed_paths"]) & set(oracle_paths):
        raise SystemExit("allowed paths cannot include the evaluator or oracle")
    for path in contract["allowed_paths"]:
        if path.endswith("_test.go") or path.startswith("tests/") or "/testdata/" in path:
            raise SystemExit("allowed paths cannot include tests or fixtures")
    if contract["evaluator"] == "frozen-check":
        if contract.get("decision") not in {"correctness", "performance"}:
            raise SystemExit("frozen-check needs a correctness or performance decision")
        check = contract.get("check") or {}
        if check.get("kind") not in {"python", "go-test"}:
            raise SystemExit("frozen-check kind must be python or go-test")
        if not oracle_paths:
            raise SystemExit("frozen-check needs oracle_paths")
        if check.get("kind") == "python" and not check.get("source"):
            raise SystemExit("python frozen-check needs a source file")
        if check.get("kind") == "go-test" and not check.get("package"):
            raise SystemExit("go-test frozen-check needs a package")
        if contract.get("decision") == "performance":
            repeats = int(check.get("repeats") or budget["noise_repeats"])
            if repeats < 2:
                raise SystemExit("performance frozen-check needs at least 2 repeats")
        if check.get("kind") == "go-test" and contract.get("decision") == "performance":
            if not check.get("metric_key") and not check.get("metric_selector"):
                raise SystemExit("performance go-test needs a frozen unique metric_key or metric_selector")
            if check.get("metric_unit") not in {"ms", "ns"}:
                raise SystemExit("performance go-test metric_unit must be ms or ns")
        if check.get("kind") == "go-test" and contract.get("decision") == "correctness" and not check.get("oracle_fail"):
            raise SystemExit("correctness go-test needs a frozen oracle_fail marker")
        if contract.get("decision") == "performance" and not check.get("workload_oracle"):
            raise SystemExit("performance frozen-check needs a workload_oracle for the timed path")
        env = check.get("env") or {}
        if env and (not isinstance(env, dict) or any(
                not re.fullmatch(r"[A-Z][A-Z0-9_]*", str(key)) or not isinstance(value, str) or "\n" in value
                for key, value in env.items())):
            raise SystemExit("frozen check env must be uppercase names and single-line strings")
    elif contract["evaluator"] == "sqlite-ledger":
        pass
    elif contract["evaluator"] in {"none", "unavailable"}:
        pass
    else:
        raise SystemExit("unknown evaluator")
    return family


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
    if quoted or folded in {
        "explain duodiscover",
        "what is duodiscover",
        "duodiscover status",
        "explain duodiscover duodiscover",
        "what is duodiscover duodiscover",
        "duodiscover duodiscover status",
        "explain duodiscover debug",
        "what is duodiscover debug",
        "duodiscover debug status",
    }:
        start = False
    debug = bool(start and clauses and clauses[0] in DEBUG_HEADS)
    return {
        "query": query,
        "start_round": start,
        "debug": debug,
        "self_optimize": debug,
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


@contextmanager
def state_lock():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = STATE_DIR / "lock"
    with open(lock_path, "a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SystemExit("concurrent DuoDiscover invocation refused") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def latest_record(baseline, digest):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    matches = []
    for path in STATE_DIR.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if record.get("baseline") == baseline and record.get("families_digest", record.get("catalog_digest")) == digest:
            matches.append(record)
    matches.sort(key=lambda item: (item.get("started_at_ns", item.get("started_at", 0) * 1_000_000_000), item.get("round_key", "")))
    return matches[-1] if matches else None


def save_record(record):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = state_path(record["round_key"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


# A command may only append to the round it actually opened.
COMMAND_TRACE = ContextVar("duodiscover_command_trace", default=None)


def bind_trace(record):
    COMMAND_TRACE.set(record if record.get("debug") else None)


def load_active_record(baseline=None):
    catalog = load_catalog()
    digest = catalog_digest(catalog)
    baseline = baseline or git("rev-parse", "HEAD")
    record = latest_record(baseline, digest)
    if record is None:
        raise SystemExit(NO_STARTED_ROUND)
    bind_trace(record)
    return record


def require_live_round(record):
    if record.get("status") in TERMINAL:
        raise SystemExit("round already finished")
    if record.get("harness_digest") != harness_digest():
        raise SystemExit("harness digest changed")
    return record


def frozen_contract(record):
    contract = record.get("contract")
    if not contract:
        raise SystemExit("freeze a round contract before measuring")
    return contract


def total_evals(record):
    archived = sum(int(row.get("true_evals_used") or 0)
                   for key in ("check_restarts", "closure_history")
                   for row in record.get(key) or [])
    return archived + int(record.get("true_evals_used") or 0)


def remaining_seconds(record, task):
    elapsed = int(time.time()) - int(record["started_at"])
    limit = int(task["budget"]["wall_clock_seconds"])
    return min(limit, int(record.get("round_budget", {}).get("wall_clock_seconds", limit))) - elapsed


def stage_timeout(record, contract):
    left = remaining_seconds(record, contract)
    if left <= 0:
        raise SystemExit("wall clock budget exhausted before next evaluation stage")
    return left


def budget_remaining(record, task, final_retest=False):
    if remaining_seconds(record, task) <= 0:
        return False, "wall clock budget exhausted"
    used = total_evals(record)
    limit = int(task["budget"]["true_evals"])
    reserve = int(task["budget"]["reserve_final_retests"])
    original = record.get("round_budget") or {}
    limit = min(limit, int(original.get("true_evals", limit)))
    reserve = max(reserve, int(original.get("reserve_final_retests", reserve)))
    if final_retest:
        if record.get("phase") != "FINAL_RETEST":
            return False, "final retest reserve is not open"
        if used >= limit:
            return False, "true evaluation budget exhausted"
        return True, ""
    if used >= max(limit - reserve, 0):
        return False, "screening budget exhausted; reserve final retests"
    return True, ""


def consume_eval(record, task, final_retest=False):
    require_live_round(record)
    ok, reason = budget_remaining(record, task, final_retest=final_retest)
    if not ok:
        record.setdefault("attempts", []).append({"status": "REFUSED", "reason": reason})
        save_record(record)
        raise SystemExit(reason)
    # A failed or interrupted retest must not inherit a previous gain.
    clear_success(record)
    if record.get("yardstick"):
        record.pop("last_fidelity", None)
        record.pop("last_true_eval_ns", None)
        update_cost_ratio(record)
        if record["yardstick"].get("status") == "validated":
            record["yardstick"]["status"] = "recheck"
    if "meter" in record:
        record["meter"]["true_started"] += 1
    record["true_evals_used"] = int(record.get("true_evals_used", 0)) + 1
    save_record(record)


def record_attempt(record, payload):
    record.setdefault("attempts", []).append(payload)
    save_record(record)


def cmd_classify(args):
    print(json.dumps(classify(args.query), indent=2, ensure_ascii=False))
    return 0


def cmd_catalog(_args):
    print(json.dumps(load_families(), indent=2))
    return 0


def cmd_families(_args):
    return cmd_catalog(_args)


def cmd_start(args):
    decision = classify(args.query)
    if not decision["start_round"]:
        print(json.dumps({"status": "NOT_STARTED", "reason": "query does not start a round", **decision}, indent=2))
        return 0
    with state_lock():
        families = load_families()
        digest = catalog_digest(families)
        baseline = args.baseline or git("rev-parse", "HEAD")
        previous = latest_record(baseline, digest)
        if previous and previous.get("status") not in TERMINAL:
            if args.fresh:
                raise SystemExit("unfinished round cannot be replaced; resume or finish it first")
            if decision.get("debug") and not previous.get("debug"):
                previous["debug"] = True
                previous["partial_trace"] = True
            bind_trace(previous)
            previous["status"] = "RESUMED"
            save_record(previous)
            print(json.dumps({"status": "RESUMED", "round_key": previous["round_key"], "record": previous}, indent=2))
            return 0
        nonce = str(time.time_ns())
        key = round_key(baseline, digest, nonce)
        record = {
            "status": "STARTED",
            "phase": "DISCOVER",
            "round_key": key,
            "baseline": baseline,
            "families_digest": digest,
            "catalog_digest": digest,
            "harness_digest": harness_digest(),
            "started_at": int(time.time()),
            "started_at_ns": time.time_ns(),
            "meter": {"true_started": 0},
            "families": [family["id"] for family in families["families"]],
            "helpers": [helper["id"] for helper in families.get("helpers", [])],
            "selected_task": None,
            "contract": None,
            "true_evals_used": 0,
            "evaluations": [],
            "attempts": [],
            "debug": bool(decision.get("debug")),
            "note": "A new explicit start after a finished round creates a new round identity.",
        }
        save_record(record)
        bind_trace(record)
        if record["debug"]:
            debug_dir(record).mkdir(parents=True, exist_ok=True)
            attach_pending_inventory(record)
        print(json.dumps(record, indent=2))
        return 0


def freeze_check(record, contract):
    if contract.get("evaluator") != "frozen-check":
        return
    check = dict(contract["check"])
    dest_dir = STATE_DIR / record["round_key"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    if check["kind"] == "python":
        source = Path(check["source"]).expanduser().resolve()
        if not source.is_file():
            raise SystemExit("frozen check source is not a file")
        frozen = dest_dir / "check.py"
        frozen.write_bytes(source.read_bytes())
        check["frozen_path"] = str(frozen)
        check["digest"] = hashlib.sha256(frozen.read_bytes()).hexdigest()
        if contract.get("decision") == "performance":
            check["repeats"] = int(check.get("repeats") or contract.get("budget", {}).get("noise_repeats") or 1)
    else:
        repeats = int(check.get("repeats") or contract.get("budget", {}).get("noise_repeats") or 1)
        check["repeats"] = repeats
        check["digest"] = hashlib.sha256(
            json.dumps({
                "package": check.get("package"),
                "run": check.get("run", ""),
                "metric_key": check.get("metric_key"),
                "metric_selector": check.get("metric_selector"),
                "metric_unit": check.get("metric_unit"),
                "oracle_fail": check.get("oracle_fail"),
                "env": check.get("env") or {},
                "repeats": repeats,
            }, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    if check.get("workload_oracle"):
        source = Path(check["workload_oracle"]).expanduser().resolve()
        if not source.is_file():
            raise SystemExit("workload oracle source is not a file")
        frozen_oracle = dest_dir / "workload_oracle.py"
        frozen_oracle.write_bytes(source.read_bytes())
        check["workload_oracle_path"] = str(frozen_oracle)
        check["workload_oracle_digest"] = hashlib.sha256(frozen_oracle.read_bytes()).hexdigest()
    baseline = resolve_commit(record["baseline"])
    oracle_digests = {}
    for path in contract.get("oracle_paths") or []:
        blob = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{baseline}:{path}"])
        oracle_digests[path] = hashlib.sha256(blob).hexdigest()
    check["oracle_digests"] = oracle_digests
    if not check.get("workload_oracle_digest") and contract.get("decision") == "correctness":
        # A correctness frozen check is the oracle; keep that digest retrievable.
        check["workload_oracle_digest"] = check["digest"]
    contract["check"] = check
    record["check_digest"] = check["digest"]


def require_opportunity(record):
    opportunity = record.get("opportunity")
    if not opportunity:
        raise SystemExit("record the compared opportunity before freezing the true evaluation")
    return opportunity


def require_discover_complete(record):
    if record.get("closure_needs_discover"):
        raise SystemExit("rediscover the remaining sibling readers of the chosen fact before freeze")
    opportunity = require_opportunity(record)
    family = opportunity.get("family")
    if not family:
        raise SystemExit("opportunity needs the chosen family")
    catalog = require_lead_catalog(opportunity, family, record)
    require_defect_inspection(opportunity, family, catalog["leads"])
    require_closure_opportunity(record, opportunity)
    return opportunity


def require_matching_family(opportunity, contract):
    if (contract or {}).get("family") != (opportunity or {}).get("family"):
        raise SystemExit("frozen contract family must match the discovered opportunity")


def apply_contract(record, contract, reason, rejected=""):
    if record.get("contract"):
        raise SystemExit("round contract is frozen")
    if record.get("true_evals_used"):
        raise SystemExit("cannot freeze after measurement")
    opportunity = require_discover_complete(record)
    require_matching_family(opportunity, contract)
    family = validate_contract(contract)
    scope = contract.get("repair_scope") or {}
    if record.get("scope_selector") and scope.get("selector") != record["scope_selector"]:
        raise SystemExit("cannot drop or change the repair population across a restart or closure")
    if scope:
        record["scope_selector"] = scope["selector"]
    freeze_check(record, contract)
    record.setdefault("round_budget", dict(contract["budget"]))
    record["contract"] = contract
    record["selected_task"] = contract.get("helper") or contract["family"]
    record["selection_reason"] = reason
    record["rejected"] = rejected
    record["workload"] = contract["workload"]
    record["family"] = family["id"]
    if family["kind"] in {"product_installed", "mcp"} and contract["evaluator"] == "sqlite-ledger":
        raise SystemExit("installed and MCP families have no SQLite evaluator")
    if contract["evaluator"] in {"none", "unavailable"}:
        record["status"] = "UNAVAILABLE"
        record["unavailable_reason"] = (
            contract.get("unavailable_reason")
            or family.get("inapplicable_when")
            or "no evaluator for this contract"
        )
        save_record(record)
        return record
    record["status"] = "SELECTED"
    record["phase"] = "NOISE"
    record["search_mode"] = "direct"
    record_target_share(record, contract)
    if opportunity.get("target_share") is not None and record.get("target_share") is None:
        record_target_share(record, opportunity)
    save_record(record)
    return record


def cmd_select(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        helper = helper_by_id(args.task)
        family = family_by_id(helper["family"])
        contract = {
            "family": helper["family"],
            "helper": helper["id"],
            "title": helper["title"],
            "workload": helper["workload"],
            "primary_metric": helper["primary_metric"],
            "correctness": helper["correctness"],
            "allowed_paths": helper["allowed_paths"],
            "evaluator": helper["evaluator"],
            "budget": helper["budget"],
            "resource_bounds": family.get("resource_bounds", {}),
        }
        opportunity = require_discover_complete(record)
        require_matching_family(opportunity, contract)
        record = apply_contract(record, contract, args.reason, args.rejected)
        print(json.dumps(record, indent=2))
        return 0


def mcp_tool_names():
    schema_path = ROOT / "docs" / "design" / "MCP_SCHEMA.json"
    if not schema_path.is_file():
        return []
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    names = []
    for tool in schema.get("tools") or []:
        name = tool.get("name") if isinstance(tool, dict) else None
        if name:
            names.append(name)
    return names


def product_packages():
    internal = ROOT / "internal"
    if not internal.is_dir():
        return []
    return sorted(path.name for path in internal.iterdir() if path.is_dir())


def recent_commits(limit=8):
    try:
        raw = git("log", f"-{limit}", "--oneline")
    except subprocess.CalledProcessError:
        return []
    return [line for line in raw.splitlines() if line.strip()]


def is_recent_product_file(path):
    text = str(path or "")
    if not text.startswith(PRODUCT_SOURCE_PREFIXES):
        return False
    if text.endswith("_test.go"):
        return False
    name = Path(text).name
    if text.startswith("scripts/") and (name.startswith("test_") or name.endswith("_test.py")):
        return False
    return True


def history_options():
    # At a shallow boundary Git presents a full tree as one root addition.
    return ["--min-parents=1"] if git("rev-parse", "--is-shallow-repository") == "true" else []


def recurring_paths(head, lessons):
    """Independent hints for fresh checkouts and local history. Never add their counts."""
    touches = {}
    try:
        raw = git("log", "--first-parent", "--diff-merges=first-parent", "--min-parents=1",
                  "-16", "--no-renames", "--format=", "--name-only", "-z", head)
    except subprocess.CalledProcessError:
        raw = ""
    for path in raw.split("\0"):
        if is_recent_product_file(path) or path.startswith("docs/"):
            touches[path] = touches.get(path, 0) + 1
    patches = {}
    for lesson in lessons:
        delivery = lesson.get("delivery") or {}
        for path in delivery.get("paths", []):
            patches.setdefault(path, set()).add(delivery["patch"])
    paths = sorted(set(touches) | set(patches),
                   key=lambda p: (-len(patches.get(p, ())), -touches.get(p, 0), p))
    return [{"path": path, "commits": touches.get(path, 0),
             "distinct_local_patches": len(patches.get(path, ()))}
            for path in paths if (touches.get(path, 0) >= 2 or len(patches.get(path, ())) >= 2)
            and (ROOT / path).is_file()][:5]


def recent_product_walk(limit=8):
    # Skill-only commits can fill a short git-log window. Keep walking until
    # recently changed product files are found, including merge landings.
    # Deleted or renamed-away paths stay visible even though they cannot be read.
    try:
        raw = git("log", *history_options(), "--name-only", "--no-renames", "--pretty=format:",
                  "-m", "--first-parent")
    except subprocess.CalledProcessError:
        return [], []
    present, removed = [], []
    seen_present, seen_removed = set(), set()
    for line in list(raw.splitlines()) + [""]:
        path = line.strip()
        if not path:
            if len(present) >= limit:
                break
            continue
        if not is_recent_product_file(path):
            continue
        if (ROOT / path).is_file():
            if path not in seen_present and len(present) < limit:
                seen_present.add(path)
                present.append(path)
            continue
        if path not in seen_removed and path not in seen_present and len(removed) < limit:
            seen_removed.add(path)
            removed.append(path)
    return present, removed


def recent_product_files(limit=8):
    return recent_product_walk(limit)[0]


def recent_removed_product_files(limit=8):
    return recent_product_walk(limit)[1]


GO_FUNC_DEF = re.compile(r"^func (?:\([^)]+\) )?([A-Za-z_][A-Za-z0-9_]*)\(", re.M)
PY_FUNC_DEF = re.compile(r"^def ([A-Za-z_][A-Za-z0-9_]*)\(", re.M)
INVENTORY_TEST_TIMEOUT = 600
# Full ./internal/state is the ledger helper's correctness gate. A 180s cap
# fails that suite on a slow CI runner even when the round still has budget.
STATE_TEST_TIMEOUT = 600
INVENTORY_PYTHON_COMMANDS = (
    [sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_mcp_testkit.py", "-q"],
    [sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_uninstall_core.py", "-q"],
    [sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_v1_stable_gate.py", "-q"],
    [sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_s4_raw_operation_witness.py"],
    [sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_pr177_installed_recovery.py", "-q"],
    [sys.executable, "scripts/test_pr191_n2_evidence_identity.py"],
    [sys.executable, "scripts/test_pr191_s25_evidence_check.py"],
    [sys.executable, "scripts/test_pr191_s2_witness_map.py"],
    [sys.executable, "scripts/test_pr191_ci_apt_sources.py"],
)


def defined_symbols(path, text):
    if path.endswith(".go"):
        return GO_FUNC_DEF.findall(text)[:20]
    if path.endswith(".py"):
        return PY_FUNC_DEF.findall(text)[:20]
    return []


def touched_symbols(path, text):
    """Prioritize functions intersecting the last first-parent change, even late in a file."""
    pattern = GO_FUNC_DEF if path.endswith(".go") else PY_FUNC_DEF if path.endswith(".py") else None
    if pattern is None:
        return []
    try:
        diff = git("log", *history_options(), "--first-parent", "-1", "--format=", "--no-ext-diff",
                   "--no-textconv", "-p", "-U0", "--", path)
    except subprocess.CalledProcessError:
        return []
    spans = [(int(start), max(1, int(count or 1))) for start, count in re.findall(
        r"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.M)]
    starts = [(i, match[1]) for i, line in enumerate(text.splitlines(), 1)
              if (match := pattern.match(line))]
    names = []
    for index, (first, name) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else math.inf
        if any(start < end and start + size > first for start, size in spans):
            names.append(name)
    return list(dict.fromkeys(names))[:8]


def sibling_reader_hits(symbol, origin):
    hits = []
    try:
        raw = git("grep", "-l", "-w", "-F", symbol, "--", "internal", "cmd", "scripts")
    except subprocess.CalledProcessError:
        return hits
    for line in raw.splitlines():
        path = line.strip()
        if path and path != origin and is_recent_product_file(path) and (ROOT / path).is_file():
            hits.append(path)
    return hits


def changed_decision_probe(origin, touched, siblings, cache):
    """Bounded Go hint: a changed package function gates an immediate return elsewhere."""
    if not origin.endswith(".go") or not origin.startswith("internal/"):
        return None
    package = Path(origin).parent
    imported = '"github.com/vanishs/boxweave/' + package.as_posix() + '"'
    for hit in siblings:
        name = hit["name"]
        if name not in touched or not name[0].isupper():
            continue
        call = re.compile(r"(?m)^[ \t]*if[ \t]+!?" + re.escape(package.name + "." + name)
                          + r"\([^\n]*\)[ \t]*\{[ \t]*\n[ \t]*return\b")
        for path in hit["paths"]:
            if not path.endswith(".go") or Path(path).parent == package:
                continue
            if path not in cache:
                if len(cache) >= 16:
                    continue
                cache[path] = ""
                source = ROOT / path
                try:
                    if source.is_symlink() or source.stat().st_size > 262144:
                        continue
                    text = source.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    continue
                # Preserve line numbers. Do not rank a commented example or a raw string.
                cache[path] = re.sub(r'//[^\n]*|/\*.*?\*/|`[^`]*`|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'',
                                     lambda m: m[0] if m[0].startswith('"') else "\n" * m[0].count("\n"),
                                     text, flags=re.S)
            code = cache[path]
            if not re.search(r"(?m)^[ \t]*(?:import[ \t]+)?" + re.escape(imported) + r"[ \t]*$", code):
                continue
            match = call.search(code)
            if match:
                return {"symbol": name, "caller": path, "line": code.count("\n", 0, match.start()) + 1}
    return None


def read_recent_product_files(limit=8, *, paths=None):
    if paths is None:
        paths = recent_product_files(limit)
    rows = []
    caller_cache = {}
    for path in paths:
        target = ROOT / path
        if not target.is_file():
            continue
        data = target.read_bytes()
        text = data.decode("utf-8", errors="replace")
        touched = touched_symbols(path, text)
        symbols = list(dict.fromkeys(touched + defined_symbols(path, text)))[:20]
        siblings = []
        for symbol in symbols[:8]:
            readers = sibling_reader_hits(symbol, path)
            if readers:
                siblings.append({"name": symbol, "paths": readers})
        probe = changed_decision_probe(path, touched, siblings, caller_cache)
        for hit in siblings:
            paths_found = hit["paths"]
            if probe and hit["name"] == probe["symbol"]:
                paths_found.remove(probe["caller"])
                paths_found.insert(0, probe["caller"])
            if len(paths_found) > 4:
                hit["omitted"] = len(paths_found) - 4
                hit["paths"] = paths_found[:4]
        rows.append({
            **({"decision_probe": probe} if probe else {}),
            "path": path,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "functions": symbols,
            "recent_symbols": touched,
            "sibling_readers": siblings,
        })
    return rows


def inventory_python_commands():
    commands = []
    for command in INVENTORY_PYTHON_COMMANDS:
        script = next((part for part in command if str(part).startswith("scripts/")), "")
        pattern = ""
        if "-p" in command:
            pattern = command[command.index("-p") + 1]
        if script and not (ROOT / script).is_file():
            continue
        if pattern and not list((ROOT / "scripts").glob(pattern)):
            continue
        commands.append(list(command))
    return commands


def run_bounded(command, *, cwd, env, timeout):
    """Bound a local check and its ordinary descendants, including inherited pipes."""
    if timeout <= 0:
        raise subprocess.TimeoutExpired(command, timeout)
    deadline = time.monotonic() + timeout
    # A host timeout can terminate the runner before its own deadline. The
    # separate check session cannot receive that signal from the parent group.
    handle_term = (threading.current_thread() is threading.main_thread()
                   and signal.getsignal(signal.SIGTERM) == signal.SIG_DFL)
    proc = None
    stopping = False

    def terminate(signum, frame):
        nonlocal stopping
        if stopping:
            return
        stopping = True
        if proc is not None:
            raise SystemExit(128 + signum)

    try:
        if handle_term:
            signal.signal(signal.SIGTERM, terminate)
        proc = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, errors="replace")
        if stopping:
            raise SystemExit(128 + signal.SIGTERM)
        stdout, stderr = proc.communicate(timeout=max(0, deadline - time.monotonic()))
        return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
    except BaseException:
        if proc is None:
            raise
        # subprocess.run(timeout=...) only kills the immediate child. Do not use
        # Popen as a context manager here: __exit__ waits without a deadline.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            raise SystemExit("check cleanup unconfirmed: inspect process group " + str(proc.pid))
        raise
    finally:
        if handle_term:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
        if proc is not None:
            proc.stdout.close()
            proc.stderr.close()


def run_inventory_command(command, timeout):
    env = dict(os.environ, CGO_ENABLED="1")
    try:
        proc = run_bounded(
            command, cwd=ROOT, env=env, timeout=timeout,
        )
        return {
            "command": command,
            "exit": proc.returncode,
            "tail": ((proc.stdout or "") + (proc.stderr or ""))[-800:],
        }
    except (FileNotFoundError, PermissionError) as exc:
        return {"command": command, "exit": 127 if isinstance(exc, FileNotFoundError) else 126,
                "tail": "Inventory command could not start: " + type(exc).__name__,
                "blocked": "command_unavailable"}
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return {
            "command": command,
            "exit": 124,
            "tail": ((stdout + stderr)[-800:] or "inventory source test timed out"),
        }


def run_inventory_source_tests(files=None):
    if os.environ.get("DUODISCOVER_INVENTORY_SKIP_TESTS") == "1":
        return {
            "state": "SKIPPED",
            "note": "This inventory skipped the source test run. A skipped suite is not a clean baseline.",
        }
    python_commands = inventory_python_commands()
    # Leave room for the survey and receipt under a 900s remote execution limit.
    try:
        budget = int(os.environ.get("DUODISCOVER_INVENTORY_SECONDS", "780"))
        if not 1 <= budget <= 780:
            raise ValueError
    except ValueError:
        raise SystemExit("DUODISCOVER_INVENTORY_SECONDS must be 1..780")
    deadline = time.monotonic() + budget
    go_limit = min(INVENTORY_TEST_TIMEOUT, max(1, budget - min(30, budget // 5)))
    go = ["go", "test", "-count=1", "./...", "-timeout", f"{go_limit}s"]
    runs = []
    for command in [go, *python_commands]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            runs.append({"command": command, "exit": None, "blocked": "inventory_deadline",
                         "tail": "Not started: shared inventory test budget exhausted"})
            continue
        limit = INVENTORY_TEST_TIMEOUT + (30 if command is go else 0)
        started = time.monotonic_ns()
        row = run_inventory_command(command, min(limit, remaining))
        row["elapsed_ms"] = (time.monotonic_ns() - started) // 1_000_000
        runs.append(row)
    failed = any(row.get("exit") != 0 for row in runs)
    return {
        "state": "FAILED" if failed else "PASSED",
        "budget_seconds": budget,
        "go": "go test -count=1 ./...",
        "python_tests": [" ".join(command) for command in python_commands],
        "runs": runs,
        "note": "Passing tests are not none_found. Inspect failures for unavailable tools or setup errors before attributing a product defect.",
    }


def last_inventory_path():
    return STATE_DIR / "last-inventory.json"


def write_last_inventory(payload):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    last_inventory_path().write_text(json.dumps({
        "at_ns": time.time_ns(),
        "baseline": payload.get("baseline"),
        "output": payload,
    }, indent=2) + "\n", encoding="utf-8")


def inventory_survey_from_file(path):
    if not path.is_file():
        return {}
    try:
        pending = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    output = pending.get("output") or pending
    return output if isinstance(output, dict) else {}


def survey_source_tests(survey):
    if not isinstance(survey, dict):
        return {}
    return ((survey.get("defect_survey") or {}).get("source_tests")
            or ((survey.get("survey") or {}).get("defect_survey") or {}).get("source_tests")
            or {})


def current_inventory_surveys():
    """Current-HEAD surveys only. A prior SHA cannot stand in for this checkout."""
    head = git("rev-parse", "HEAD")
    surveys = []
    for path in (pending_inventory_path(), last_inventory_path()):
        survey = inventory_survey_from_file(path)
        if survey and survey.get("baseline") == head:
            surveys.append(survey)
    record = latest_debug_record(live_only=True, baseline=head)
    if isinstance(record, dict) and record.get("baseline") == head:
        for event in reversed(load_debug_events(record)):
            if event.get("kind") == "runner" and event.get("step") == "inventory":
                output = event.get("output")
                if isinstance(output, dict) and output.get("baseline") == head:
                    surveys.append(output)
                    break
    return surveys


def latest_inventory_survey():
    surveys = current_inventory_surveys()
    for survey in surveys:
        if survey_source_tests(survey).get("state") == "FAILED":
            return survey
    return surveys[0] if surveys else {}


def named_strings(value):
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def cites_recent_source(text, files, readers):
    haystack = str(text or "")
    return any(item and item in haystack for item in list(files) + list(readers))


def payload_chosen_why(leads):
    for item in leads or []:
        if isinstance(item, dict) and item.get("why"):
            return str(item.get("why") or "")
    return ""


def chosen_lead_why(leads, chosen):
    for item in leads or []:
        if isinstance(item, dict) and item.get("lead") == chosen:
            return str(item.get("why") or "")
    return payload_chosen_why(leads)


def require_compared_readers_match_chosen(chosen_why, readers):
    missing = [reader for reader in readers if reader not in str(chosen_why or "")]
    if missing or len(set(readers)) < 2:
        raise SystemExit(
            "compared_readers must be readers of the chosen fact and named in the chosen lead")


def nominated_product_paths(record):
    stored = [str(path) for path in (record.get("nominated_paths") or []) if path]
    if stored:
        return sorted(set(stored))
    nominated = record.get("nominated_diff")
    mapped = (record.get("candidate_paths") or {}).get(nominated) if nominated else None
    if mapped:
        return sorted({str(path) for path in mapped if path})
    contract = record.get("contract") or {}
    return sorted({str(path) for path in (contract.get("allowed_paths") or []) if path})


def completed_nominated_paths(record):
    paths = set(nominated_product_paths(record))
    for cycle in record.get("closure_history") or []:
        paths.update(str(path) for path in (cycle.get("nominated_paths") or []) if path)
    return sorted(paths)


def parse_product_paths(value):
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = str(value or "").replace(",", " ").split()
    return sorted({str(item).strip() for item in items if str(item).strip()})


def last_chosen_topic(handoff=None):
    payload = last_handoff_payload() if handoff is None else handoff
    if not isinstance(payload, dict):
        return ""
    opportunity = payload.get("opportunity") or {}
    if isinstance(opportunity, dict):
        return str(opportunity.get("chosen") or "")
    return ""


def last_topic_closeout(handoff=None):
    payload = last_handoff_payload() if handoff is None else handoff
    if not isinstance(payload, dict):
        return {}
    closeout = payload.get("topic_closeout")
    return closeout if isinstance(closeout, dict) else {}


LEFTOVER_RENAME_SIBLINGS = (
    ("createNameLineageOK",),
    ("readLifecycleRecoveryPin",),
    ("RecoveryBoxResourceMatches",),
    ("CreatePinRepairStatus",),
    ("ReadReviewedRecoveryPostcheck", "reviewed_postcheck", "ReplayReviewedRecovery"),
    ("issuesRenameChainReaches", "NETWORK_CREATE_LINEAGE_MISMATCH", "n3NetworkIssuesForBox"),
    ("CreateLineageCurrent", "ReadNativeNetworkLedger", "createNameLineageFromProject"),
    ("historical",),
    ("never-renamed", "never renamed"),
    ("AdmitScoped", "snapshot_create leftover", "AdmitScoped leftover"),
    ("AdmitFileTransfer",),
    ("AdmitScopedPeerSet", "box_peer_set"),
    ("box_create leftover rename-target", "leftover rename-target name occupancy"),
    ("box_rename leftover rename-target occupancy",),
)


def leftover_rename_fact(*parts):
    blob = " ".join(str(part or "") for part in parts).lower()
    return "leftover" in blob and (
        "rename" in blob or "create-time" in blob or "create time" in blob
    )


def leftover_admission_fact(*parts):
    blob = " ".join(str(part or "") for part in parts).lower()
    return leftover_rename_fact(*parts) and (
        "admission" in blob or "admitscoped" in blob or "admitfiletransfer" in blob
        or "admitscopedpeerset" in blob or "snapshot_create leftover" in blob
    )


def missing_leftover_rename_readers(readers):
    haystack = " ".join(str(item) for item in readers or [])
    lowered = haystack.lower()
    missing = []
    for aliases in LEFTOVER_RENAME_SIBLINGS:
        if any(alias.lower() in lowered or alias in haystack for alias in aliases):
            continue
        missing.append(aliases[0])
    return missing


def last_remaining_defect(handoff=None):
    payload = last_handoff_payload() if handoff is None else handoff
    if not isinstance(payload, dict):
        return ""
    closeout = payload.get("topic_closeout") if isinstance(payload.get("topic_closeout"), dict) else {}
    if (payload.get("outcome") == "COMPLETED"
            and closeout.get("status") == "closed"
            and not closeout.get("remaining")):
        return ""
    inspection = ((payload.get("opportunity") or {}).get("defect_inspection") or {})
    chosen = last_chosen_topic(payload)
    if inspection.get("outcome") == "defect_found" and chosen:
        return chosen
    if closeout.get("status") in {"remaining", "blocked"} and chosen:
        return chosen
    return str(payload.get("remaining_defect") or "")


def in_fact_closure(record):
    return bool(record.get("closure_history") or record.get("phase") == "CLOSURE"
                or record.get("closure_needs_discover"))


def require_closure_opportunity(record, opportunity):
    if not in_fact_closure(record):
        return
    original = str(record.get("original_fact") or "")
    remaining = named_strings((record.get("topic_closeout") or {}).get("remaining"))
    chosen = str((opportunity or {}).get("chosen") or "")
    if original and chosen != original and chosen not in remaining:
        raise SystemExit(
            "continue the chosen fact or a remaining sibling reader; do not pick an unrelated topic")
    compared = named_strings(((opportunity or {}).get("defect_inspection") or {}).get("compared_readers"))
    missing = [reader for reader in remaining if reader not in compared]
    if missing:
        raise SystemExit(
            "closure discovery must compare remaining sibling readers: " + ", ".join(missing))


def final_verdict_flags(record):
    """Share the same strict evidence checks across all reporting surfaces."""
    verdict = record.get("last_verdict")
    if not isinstance(verdict, dict):
        verdict = {}
    status = verdict.get("status")
    return status, status == "SUCCESS" and verdict.get("success") is True, record.get("confirmed_final") is True


def candidate_confirmed(record):
    """A confirmed candidate needs boolean confirmation and a successful verdict."""
    _, success, confirmed = final_verdict_flags(record)
    return success and confirmed


def round_gain_confirmed(record):
    return record.get("status") == "COMPLETED" and candidate_confirmed(record) and not open_scope(record)


def require_topic_closeout(record, payload):
    if not candidate_confirmed(record):
        raise SystemExit("topic closeout requires a confirmed final candidate")
    if not isinstance(payload, dict):
        raise SystemExit("topic closeout needs a JSON object")
    opportunity = record.get("opportunity") or {}
    compared = named_strings((opportunity.get("defect_inspection") or {}).get("compared_readers"))
    fact = str(payload.get("fact") or "").strip()
    if not fact:
        raise SystemExit("topic closeout needs the chosen fact")
    original = str(record.get("original_fact") or opportunity.get("chosen") or "")
    allowed_facts = {original, str(opportunity.get("chosen") or "")}
    allowed_facts.update(named_strings(record.get("original_compared_readers")))
    allowed_facts.update(named_strings((record.get("topic_closeout") or {}).get("remaining")))
    allowed_facts.discard("")
    if allowed_facts and fact not in allowed_facts:
        raise SystemExit("topic closeout fact must stay on the chosen fact")
    tree = str(payload.get("tree") or "").strip()
    if tree != "confirmed-candidate":
        raise SystemExit("topic closeout must remeasure sibling readers on the confirmed candidate")
    readers = payload.get("readers")
    if not isinstance(readers, list) or len(readers) < 2:
        raise SystemExit("topic closeout needs sibling reader remeasurements")
    seen = {}
    for item in readers:
        if (not isinstance(item, dict) or not item.get("reader")
                or not str(item.get("evidence") or "").strip()):
            raise SystemExit("each closeout reader needs reader, agrees and evidence")
        if not isinstance(item.get("agrees"), bool):
            raise SystemExit("each closeout reader needs agrees true or false")
        if str(item["reader"]) in seen and seen[str(item["reader"])] != item:
            raise SystemExit("duplicate closeout reader could mask a disagreement")
        seen[str(item["reader"])] = item
    missing = [reader for reader in compared if reader not in seen]
    if missing:
        raise SystemExit("topic closeout must remeasure compared readers: " + ", ".join(missing))
    if leftover_rename_fact(fact, original, opportunity.get("chosen"), *compared, *seen):
        missing_siblings = missing_leftover_rename_readers(list(seen))
        if missing_siblings:
            raise SystemExit(
                "leftover rename closeout must remeasure sibling readers: "
                + ", ".join(missing_siblings))
    remaining = sorted(name for name, item in seen.items() if item.get("agrees") is not True)
    declared = sorted(set(named_strings(payload.get("remaining"))))
    if declared != remaining:
        raise SystemExit("topic closeout remaining must list the sibling readers that still disagree")
    status = payload.get("status")
    if status not in CLOSEOUT_STATUSES:
        raise SystemExit("topic closeout status must be closed, remaining or blocked")
    stop_reason = str(payload.get("stop_reason") or "").strip()
    if not stop_reason:
        raise SystemExit("topic closeout needs the stop reason")
    if open_scope(record) and status != "blocked":
        raise SystemExit("unresolved repair scope requires blocked closeout and NO_CHANGE with retry")
    if status == "closed" and remaining:
        raise SystemExit("closed topic closeout cannot leave a remaining sibling disagreement")
    if status == "remaining" and not remaining:
        raise SystemExit("remaining topic closeout needs the sibling readers that still disagree")
    family = opportunity.get("family") or (record.get("contract") or {}).get("family") or ""
    remaining_gain = str(payload.get("remaining_gain") or "").strip()
    if family in LATENCY_FAMILIES:
        if remaining_gain not in PERFORMANCE_REMAINING_GAINS:
            raise SystemExit("performance closeout needs remaining_gain within_noise, none or material")
        if status == "closed" and remaining_gain == "material":
            raise SystemExit("closed performance closeout cannot leave a material remaining gain")
        if status == "remaining" and remaining_gain != "material" and not remaining:
            raise SystemExit("remaining performance closeout needs a material remaining gain")
    return {
        "fact": fact,
        "tree": tree,
        "readers": [
            {
                "reader": str(item["reader"]),
                "agrees": bool(item["agrees"]),
                "evidence": str(item["evidence"]).strip(),
            }
            for item in readers
        ],
        "remaining": remaining,
        "status": status,
        "stop_reason": stop_reason,
        "remaining_gain": remaining_gain,
    }


def require_finish_closeout(record, outcome):
    if not candidate_confirmed(record):
        return
    closeout = record.get("topic_closeout") or {}
    if not closeout:
        raise SystemExit("confirmed candidate needs topic closeout before finish")
    if closeout.get("status") == "remaining":
        raise SystemExit("continue remaining sibling readers of the chosen fact before finish")
    if outcome == "COMPLETED" and open_scope(record):
        raise SystemExit("cannot complete a partial repair scope")
    if outcome == "COMPLETED" and closeout.get("status") != "closed":
        raise SystemExit("COMPLETED requires a closed topic closeout of sibling readers of the chosen fact")


def defect_survey_payload(focused=False, *, paths=None):
    reads = read_recent_product_files(paths=paths)
    files = [row["path"] for row in reads]
    if focused:
        tests = {"state": "SKIPPED", "note": "Focused discovery only. Check CI and run targeted tests."}
        prior = latest_inventory_survey()
        old = survey_source_tests(prior)
        if prior.get("baseline") == git("rev-parse", "HEAD") and old.get("state") == "FAILED":
            tests = dict(old, retained_failure=True)
    else:
        tests = run_inventory_source_tests(files)
    return {
        "source_tests": tests,
        "recent_ci": {
            "state": "UNOBSERVED",
            "note": "Inventory does not inspect CI. Missing inspection is not a passed check.",
        },
        "correctness_recovery": {
            "state": "UNOBSERVED",
            "look_for": [
                "wrong or refused behavior",
                "UNKNOWN, recover and original-effect handling",
                "failing tests and regressions",
            ],
        },
        "recent_source": {
            "state": "READ" if reads else "UNOBSERVED",
            "files": files,
            "identities": [{k: row[k] for k in ("path", "bytes", "sha256")} for row in reads],
            "reads": reads,
            "note": "Inventory reads recently changed product files and names sibling readers of the defined symbols. Passing tests are not none found.",
            "look_for": [
                "sibling readers of the same ledger fact that no longer agree",
                "diagnosis, recovery and native paths that accept different states",
                "recent latency batching that left a correctness split",
            ],
        },
        "required": [
            "inspect failing tests, recent CI and correctness or recovery symptoms before discover",
            "read recently changed product files and compare sibling readers of the same fact",
            "record defect_inspection with outcome defect_found, none_found, unobserved or blocked",
            "UNOBSERVED is not none_found",
            "passing tests or CI are not none_found",
            "a reproduced defect stays a candidate unless it is blocked or already covered",
        ],
        "note": "Inventory names the defect search. It does not claim that no bug exists.",
    }


def discovery_survey_payload(focused=False, *, paths=None, tools=None):
    handoff = last_handoff_payload()
    previous = last_chosen_topic(handoff)
    defect = defect_survey_payload(focused, paths=paths)
    recent = defect["recent_source"]
    return {
        "packages": product_packages(),
        "mcp_tools": tools if tools is not None else mcp_tool_names(),
        "recent_commits": recent_commits(),
        "recent_product_files": recent["files"],
        "recent_product_file_identities": recent["identities"],
        "recent_product_file_reads": recent["reads"],
        "previously_chosen": previous,
        "search_surfaces": [dict(row) for row in SEARCH_SURFACES],
        "search_method": list(SEARCH_METHOD),
        "defect_survey": defect,
        "note": "This survey is discovery evidence, not a closed task list. Inspect several surfaces, including defects, before choosing.",
    }


def require_lead_catalog(payload, family, record=None):
    leads = payload.get("leads")
    if not isinstance(leads, list) or len(leads) < 3:
        raise SystemExit("opportunity needs a catalog of at least three leads")
    families = set()
    surfaces = set()
    chosen_row = None
    for item in leads:
        if (not isinstance(item, dict) or not item.get("lead") or not item.get("family")
                or not item.get("surface") or not item.get("why")):
            raise SystemExit("each catalog lead needs lead, family, surface and why")
        status = item.get("status") or "candidate"
        if status not in LEAD_STATUSES:
            raise SystemExit("catalog lead status must be candidate, covered or skip")
        families.add(item["family"])
        surfaces.add(item["surface"])
        if item["lead"] == payload["chosen"]:
            chosen_row = item
    if len(families) < 2:
        raise SystemExit("catalog at least two families")
    if len(surfaces) < 2:
        raise SystemExit("catalog at least two surfaces")
    if chosen_row is None:
        raise SystemExit("chosen lead must appear in the catalog")
    if (chosen_row.get("status") or "candidate") != "candidate":
        raise SystemExit("chosen lead must be a remaining candidate, not covered or skip")
    if chosen_row.get("family") != family:
        raise SystemExit("chosen family must match the catalog lead")
    chosen_surface = payload.get("surface") or chosen_row.get("surface")
    if payload.get("surface") and payload.get("surface") != chosen_row.get("surface"):
        raise SystemExit("chosen surface must match the catalog lead")
    surveyed = payload.get("surveyed_surfaces")
    if not isinstance(surveyed, list) or len({str(item) for item in surveyed if item}) < 2:
        raise SystemExit("opportunity needs at least two surveyed surfaces")
    rejected = payload.get("rejected")
    if not isinstance(rejected, list) or not rejected:
        raise SystemExit("opportunity needs at least one rejected lead")
    compared = False
    other_surface = False
    for item in rejected:
        if not isinstance(item, dict) or not item.get("lead") or not item.get("why"):
            raise SystemExit("each rejected lead needs lead and why")
        if item.get("family") and item.get("family") != family:
            compared = True
        if item.get("cost") and payload.get("cost") and item.get("cost") != payload.get("cost"):
            compared = True
        if item.get("surface") and chosen_surface and item.get("surface") != chosen_surface:
            other_surface = True
    if not compared:
        raise SystemExit("compare at least one lead from a different family or cost")
    if not other_surface:
        raise SystemExit("reject at least one lead from a different surface")
    handoff = last_handoff_payload()
    previous = last_chosen_topic(handoff)
    remaining_defect = last_remaining_defect(handoff)
    remeasured = payload.get("remeasured_remaining_cost") is True
    revisit = None
    if previous and not in_fact_closure(record or {}):
        previous_rows = [item for item in leads if item.get("lead") == previous]
        if previous == payload["chosen"]:
            if not remeasured:
                raise SystemExit(
                    "do not reselect the last handoff topic unless remaining cost was remeasured on this baseline")
            if ((record or {}).get("debug") is True and handoff.get("outcome") == "COMPLETED"
                    and candidate_confirmed(handoff) and isinstance(handoff.get("topic_closeout"), dict)
                    and handoff["topic_closeout"].get("status") == "closed"):
                revisit = str(payload.get("revisit_reason") or "").strip()
                if not isinstance(payload.get("revisit_reason"), str) or not revisit:
                    raise SystemExit("previous repair already confirmed: choose an independent lead or give "
                                     "revisit_reason for changed risk, new evidence or requested verification")
        else:
            if not previous_rows:
                raise SystemExit("catalog must include the last handoff topic as covered or skip")
            previous_status = previous_rows[0].get("status") or "candidate"
            if previous_status == "candidate" and not remeasured:
                raise SystemExit(
                    "mark the last handoff topic covered or skip unless remaining cost was remeasured")
            if remaining_defect and previous_status in {"covered", "skip"} and not remeasured:
                raise SystemExit(
                    "do not mark an unclosed remaining defect covered or skip unless remaining cost was remeasured")
    return {
        "leads": leads,
        "surface": chosen_surface,
        "surveyed_surfaces": [str(item) for item in surveyed if item],
        "remeasured_remaining_cost": remeasured,
        "previously_chosen": previous,
        "revisit_reason": revisit,
    }


def require_recent_source_inspection(inspection, outcome, leads, chosen=""):
    checked = {str(item) for item in (inspection.get("checked") or []) if item}
    if "recent_source" not in checked:
        raise SystemExit("defect_inspection must check recent_source")
    files = named_strings(inspection.get("recent_source_files"))
    readers = named_strings(inspection.get("compared_readers"))
    if not files:
        raise SystemExit("defect_inspection needs recent_source_files that were read")
    if len(set(readers)) < 2:
        raise SystemExit("defect_inspection needs at least two compared_readers of the same fact")
    require_compared_readers_match_chosen(chosen_lead_why(leads, chosen), readers)
    if leftover_rename_fact(chosen, inspection.get("evidence"), *readers):
        missing_siblings = missing_leftover_rename_readers(readers)
        if missing_siblings:
            raise SystemExit(
                "leftover rename compared_readers must include sibling readers: "
                + ", ".join(missing_siblings))
    missing = [path for path in files if not (ROOT / path).is_file()]
    if missing:
        raise SystemExit("recent_source_files must exist on this baseline")
    recent = recent_product_files()
    if recent and not set(files).intersection(recent):
        raise SystemExit("recent_source_files must include a recently changed product file")
    evidence = str(inspection.get("evidence") or "")
    if outcome == "none_found":
        if not cites_recent_source(evidence, files, readers):
            raise SystemExit("none_found evidence must name the recent source files or compared readers that were checked")
        for item in leads:
            if not isinstance(item, dict):
                continue
            if (item.get("family") != "correctness-reliability"
                    and item.get("surface") not in {"correctness-refusal", "recovery-unknown"}):
                continue
            if (item.get("status") or "candidate") != "skip":
                continue
            if not cites_recent_source(item.get("why"), files, readers):
                raise SystemExit("do not skip a correctness or recovery lead only because existing tests passed")
    return files, readers


def require_defect_inspection(payload, family, leads):
    inspection = payload.get("defect_inspection")
    if not isinstance(inspection, dict):
        raise SystemExit("opportunity needs defect_inspection of failing tests, CI and correctness or recovery symptoms")
    checked = inspection.get("checked")
    if not isinstance(checked, list) or len({str(item) for item in checked if item}) < 2:
        raise SystemExit("defect_inspection needs at least two checked surfaces")
    checked_set = {str(item) for item in checked if item}
    unknown = sorted(item for item in checked_set
                     if item not in SEARCH_SURFACE_IDS and item not in DEFECT_CHECK_ALIASES)
    if unknown:
        raise SystemExit("defect_inspection checked surfaces must be known search surfaces")
    if "ci-tests" not in checked_set and "source_tests" not in checked_set and "recent_ci" not in checked_set:
        raise SystemExit("defect_inspection must check ci-tests, source_tests or recent_ci")
    if "correctness-refusal" not in checked_set and "recovery-unknown" not in checked_set:
        raise SystemExit("defect_inspection must check correctness-refusal or recovery-unknown")
    outcome = inspection.get("outcome")
    if outcome not in DEFECT_OUTCOMES:
        raise SystemExit("defect_inspection outcome must be defect_found, none_found, unobserved or blocked")
    evidence = str(inspection.get("evidence") or "").strip()
    if not evidence:
        raise SystemExit("defect_inspection needs evidence of what was checked")
    if outcome == "unobserved":
        raise SystemExit("unobserved defect inspection is not none_found; inspect failing tests, CI and correctness or recovery symptoms before choosing")
    inventory = latest_inventory_survey()
    source_tests = survey_source_tests(inventory)
    if outcome == "none_found" and source_tests.get("state") == "FAILED":
        raise SystemExit("inventory source tests failed; none_found is not available while those tests fail")
    if outcome == "none_found" and source_tests.get("state") == "SKIPPED":
        raise SystemExit("inventory source tests were skipped; none_found is not available until the suite runs")
    if (outcome == "none_found" and last_remaining_defect()
            and payload.get("remeasured_remaining_cost") is not True):
        raise SystemExit(
            "none_found cannot ignore an unclosed remaining defect from the last handoff")
    files, readers = require_recent_source_inspection(
        inspection, outcome, leads, payload.get("chosen"))
    reads = inventory.get("recent_product_file_reads") or ((inventory.get("survey") or {}).get("recent_product_file_reads") or [])
    read_paths = {row.get("path") for row in reads if isinstance(row, dict) and row.get("path")}
    if read_paths and not set(files).intersection(read_paths):
        raise SystemExit("recent_source_files must include a product file inventory read")
    defect_leads = [
        item for item in leads
        if item.get("family") == "correctness-reliability"
        or item.get("surface") in {"correctness-refusal", "recovery-unknown"}
    ]
    if not defect_leads:
        raise SystemExit("catalog needs an inspected correctness or recovery lead")
    if outcome == "defect_found":
        remaining = [
            item for item in defect_leads
            if (item.get("status") or "candidate") == "candidate"
        ]
        if not remaining:
            raise SystemExit("a reproduced defect must stay a candidate unless it is blocked or already covered")
        if family in LATENCY_FAMILIES:
            raise SystemExit("do not choose a latency lead while a reproduced defect remains a candidate")
        if family not in REPAIR_FAMILIES:
            raise SystemExit("a reproduced defect needs a repair family")
    if outcome == "blocked":
        blocked = str(inspection.get("blocked_reason") or payload.get("feasibility") or "").strip()
        if not blocked:
            raise SystemExit("blocked defect_inspection needs the missing prerequisite")
        if family in LATENCY_FAMILIES:
            raise SystemExit("blocked defect inspection is not none_found; do not choose a latency lead")
    return {
        "checked": [str(item) for item in checked if item],
        "outcome": outcome,
        "evidence": evidence,
        "blocked_reason": str(inspection.get("blocked_reason") or ""),
        "recent_source_files": files,
        "compared_readers": readers,
    }


def discovery_follow_up(opportunity):
    """Suggest one conditional comparison against the actual choice, never a new round."""
    chosen = opportunity.get("chosen")
    if not chosen or (opportunity.get("defect_inspection") or {}).get("outcome") != "none_found":
        return None
    if opportunity.get("follow_up"):
        return None
    rows = [row for row in opportunity.get("leads", []) if isinstance(row, dict)
            and row.get("lead") and row["lead"] != chosen
            and (row.get("status") or "candidate") == "candidate"
            and row.get("surface") != opportunity.get("surface")]
    if not rows:
        return None
    # Prefer a correctness or recovery check. Catalog order breaks ties.
    row = min(rows, key=lambda r: r.get("surface") not in {"correctness-refusal", "recovery-unknown"})
    return {"lead": row["lead"], "surface": row.get("surface"),
            "if_disproved": "Check independence, feasibility and final reserve. Record the comparison "
                            "or why you stopped. Rediscover before freeze if the winner changes."}


def record_follow_up(payload, opportunity):
    if "follow_up" not in payload:
        return
    note = payload["follow_up"]
    if not isinstance(note, dict) or note.get("outcome") not in ("checked", "blocked", "deferred"):
        raise SystemExit("follow_up needs outcome checked, blocked or deferred")
    keys = ("lead", "observation", "control") if note["outcome"] == "checked" else ("lead", "reason", "retry")
    if any(not isinstance(note.get(k), str) or not note[k].strip() for k in keys):
        raise SystemExit("follow_up needs " + ", ".join(keys))
    if not any(row["lead"] == note["lead"] != opportunity["chosen"] for row in opportunity["leads"]):
        raise SystemExit("follow_up must name a different catalog lead")
    opportunity["follow_up"] = {k: note[k] for k in ("outcome", *keys)}


def cmd_discover(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        if record.get("contract"):
            raise SystemExit("opportunity cannot change after the true evaluation is frozen")
        payload = json.loads(Path(args.opportunity).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not payload.get("chosen") or not payload.get("reason"):
            raise SystemExit("opportunity needs chosen and reason")
        family = payload.get("family") or payload.get("chosen_family")
        if not family:
            raise SystemExit("opportunity needs the chosen family")
        catalog = require_lead_catalog(payload, family, record)
        defect = require_defect_inspection(payload, family, catalog["leads"])
        opportunity = {
            "chosen": payload["chosen"],
            "family": family,
            "surface": catalog["surface"],
            "cost": payload.get("cost") or "",
            "reason": payload["reason"],
            "leads": catalog["leads"],
            "rejected": payload.get("rejected"),
            "surveyed_surfaces": catalog["surveyed_surfaces"],
            "remeasured_remaining_cost": catalog["remeasured_remaining_cost"],
            "previously_chosen": catalog["previously_chosen"],
            "revisit_reason": catalog["revisit_reason"],
            "defect_inspection": defect,
            "feasibility": payload.get("feasibility") or "",
        }
        require_closure_opportunity(record, opportunity)
        record_follow_up(payload, opportunity)
        prior = record.get("opportunity") or {}
        changed = any(prior.get(k) != opportunity.get(k) for k in ("chosen", "family", "surface"))
        if prior and changed:
            if record.get("check_restarts") and not in_fact_closure(record):
                raise SystemExit("restart-check repairs the frozen check, not the chosen objective")
            record.setdefault("discovery_history", []).append(prior)
            for key in ("baseline_dry_run", "target_share", "amdahl_bound"):
                record.pop(key, None)
        if not in_fact_closure(record) and not record.get("check_restarts"):
            record["original_fact"] = payload["chosen"]
            record["original_compared_readers"] = list(defect.get("compared_readers") or [])
        record["opportunity"] = opportunity
        if record["baseline"] == git("rev-parse", "HEAD"):
            remember_inspection(record, defect["recent_source_files"], explicit=False)
        record["closure_needs_discover"] = False
        record_target_share(record, payload)
        record["phase"] = "DISCOVER"
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0


def cmd_freeze(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        contract = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        require_baseline_dry_run(record, contract)
        record = apply_contract(record, contract, args.reason, args.rejected)
        print(json.dumps(record, indent=2))
        return 0


def require_sqlite_task(record):
    contract = frozen_contract(record)
    if contract.get("evaluator") != "sqlite-ledger":
        raise SystemExit("frozen contract has no SQLite evaluator")
    task = task_by_id(SQLITE_TASK)
    task["workload"] = contract["workload"]
    task["budget"] = contract["budget"]
    task["allowed_paths"] = contract["allowed_paths"]
    return task


def resolve_commit(sha):
    try:
        return git("rev-parse", "--verify", sha + "^{commit}")
    except subprocess.CalledProcessError as exc:
        raise SystemExit("recorded baseline is not a commit") from exc


def clean_worktree(path):
    dirty = git("status", "--porcelain", cwd=path)
    leftover = [line for line in dirty.splitlines() if line and not line.endswith("dd_ledger_measure.go")]
    if leftover:
        raise SystemExit("worktree is dirty")


def frozen_env(check=None):
    env = dict(os.environ, CGO_ENABLED="1")
    env.update((check or {}).get("env") or {})
    return env


def evaluation_object(proc):
    """A syntactically valid JSON scalar is still a broken check, never an oracle."""
    try:
        result = json.loads(proc.stdout)
        if isinstance(result, dict):
            return result
    except (ValueError, RecursionError):
        pass
    return {"correct": False, "failure_kind": "harness",
            "error": "expected a JSON object from check (stdout only, e.g. {\"correct\":true}): " + (proc.stdout + proc.stderr)[-800:]}


def run_timed(cmd, cwd, timeout, env=None):
    if timeout <= 0:
        raise SystemExit("wall clock budget exhausted")
    try:
        return run_bounded(cmd, cwd=cwd, env=env or frozen_env(),
                              timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise SystemExit("evaluation timed out") from exc


def bind_report(report, record, task, role, candidate_id, tests_ok, tamper_ok):
    report.update({
        "role": role,
        "round_key": record["round_key"],
        "task": record.get("selected_task") or task["id"],
        "baseline": record["baseline"],
        "harness_digest": record["harness_digest"],
        "workload": task["workload"],
        "candidate_id": candidate_id,
        "tests_ok": tests_ok,
        "tamper_ok": tamper_ok,
        "authoritative": True,
    })
    return report


def measure_at_commit(commit, task, timeout):
    deadline = time.monotonic() + timeout
    worktree = Path(tempfile.mkdtemp(prefix="dd-eval-"))
    try:
        subprocess.check_call(
            ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), commit],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        clean_worktree(worktree)
        tests = run_timed(
            ["go", "test", "-count=1", "./internal/state",
             "-timeout", f"{STATE_TEST_TIMEOUT}s"],
            worktree, deadline - time.monotonic(),
        )
        measure_src = worktree / "dd_ledger_measure.go"
        shutil.copy(MEASURE_GO, measure_src)
        proc = run_timed(
            ["go", "run", "./dd_ledger_measure.go", "--fixture", "proven-create",
             "--boxes", str(int(task["budget"]["boxes"])), "--repeats",
             str(int(task["budget"]["noise_repeats"])), "--check-name-tamper"],
            worktree, deadline - time.monotonic(),
        )
        payload = evaluation_object(proc)
        payload["exit"] = proc.returncode
        payload["tests_ok"] = tests.returncode == 0
        if tests.returncode != 0:
            payload["correct"] = False
            payload["error"] = (payload.get("error") or "") + (tests.stdout + tests.stderr)[-500:]
        return payload
    finally:
        subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(worktree, ignore_errors=True)


CHI2_005 = {
    1: 0.00393214, 2: 0.10258659, 3: 0.35184632, 4: 0.71072302, 5: 1.14547623,
    6: 1.63538289, 7: 2.16734991, 8: 2.73263679, 9: 3.32511284, 10: 3.94029914,
    11: 4.57481308, 12: 5.22602949, 13: 5.89186434, 14: 6.57063138, 15: 7.26094393,
    16: 7.96164557, 17: 8.67176020, 18: 9.39045508, 19: 10.11701306, 20: 10.85081139,
    21: 11.59130521, 22: 12.33801461, 23: 13.09051419, 24: 13.84842503, 25: 14.61140764,
    26: 15.37915658, 27: 16.15139582, 28: 16.92787504, 29: 17.70836618, 30: 18.49266098,
}





def chi2_005(df):
    """Lower 5% quantile. Invert the lower gamma CDF beyond the table."""
    if df <= 0:
        return None
    if df in CHI2_005:
        return CHI2_005[df]
    shape = df / 2
    normalizer = math.lgamma(shape + 1)
    lo, hi = 0.0, float(df)
    for _ in range(52):
        mid = (lo + hi) / 2
        x = mid / 2
        term = total = 1.0
        k = 0
        while term > total * 1e-15:
            k += 1
            term *= x / (shape + k)
            total += term
        cdf = math.exp(shape * math.log(x) - x - normalizer) * total
        if cdf < 0.05:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def estimate_sigma(sample_groups):
    """Appendix A.1: pooled log residuals and a 95% upper confidence bound."""
    ssr = 0.0
    df = 0
    for scores in sample_groups:
        values = [float(score) for score in scores if isinstance(score, (int, float)) and score > 0]
        if len(values) < 2:
            continue
        logs = [math.log(value) for value in values]
        mean = sum(logs) / len(logs)
        ssr += sum((value - mean) ** 2 for value in logs)
        df += len(values) - 1
    if df <= 0:
        return None, df
    chi = chi2_005(df)
    sigma = math.sqrt(ssr / chi) if ssr > 0 else 0.0
    return sigma, df


def pair_resolved(left, right, sigma):
    if sigma is None or not math.isfinite(sigma) or sigma < 0:
        return False
    mean = 0.5 * (float(left) + float(right))
    if mean <= 0:
        return False
    return abs(float(left) - float(right)) > max(2.0 * sigma, 0.01) * mean


def snapshot_identity(item, record):
    role = item.get("role") or ""
    if role in {"baseline", "final-baseline"}:
        return "baseline:" + str(record.get("baseline") or "baseline")
    candidate = item.get("candidate_id")
    if candidate:
        return "candidate:" + str(candidate)
    return ""


def snapshot_observations(item):
    median = item.get("median_ns")
    if isinstance(median, (int, float)) and median > 0:
        return [float(median)]
    samples = []
    for value in item.get("samples_ns") or []:
        if isinstance(value, (int, float)) and value > 0:
            samples.append(float(value))
    return samples


SCORE_DIRECTIONS = {"higher-is-better", "lower-is-better"}


def orient_score(value, direction):
    score = float(value)
    if direction == "lower-is-better":
        return -score
    return score


def true_score_direction(record):
    contract = record.get("contract") or {}
    if contract.get("decision") == "performance" or contract.get("evaluator") == "sqlite-ledger":
        return "lower-is-better"
    return "higher-is-better"


def yardstick_score_direction(record):
    direction = ((record.get("yardstick") or {}).get("score_direction")
                 or "higher-is-better")
    if direction not in SCORE_DIRECTIONS:
        return "higher-is-better"
    return direction


def record_target_share(record, payload):
    if not isinstance(payload, dict) or payload.get("target_share") is None:
        return
    share = float(payload["target_share"])
    if not math.isfinite(share) or share < 0 or share >= 1:
        raise SystemExit("target_share must be in [0, 1)")
    record["target_share"] = share
    record["amdahl_bound"] = 1.0 / (1.0 - share)


def archive_measurement_cost(record, *, proxy_only=False):
    """Retain spent time without transferring calibration to a different check."""
    for key, cost in (("proxy_cost", (record.get("yardstick") or {}).get("cost")),
                      ("true_cost", None if proxy_only else record.get("true_cost"))):
        if cost:
            total = record.setdefault("archived_costs", {}).setdefault(key, {"calls": 0, "ns": 0})
            total["calls"] += cost["calls"]
            total["ns"] += cost["ns"]


def round_cost(record, key):
    current = (record.get("yardstick") or {}).get("cost") if key == "proxy_cost" else record.get(key)
    past = (record.get("archived_costs") or {}).get(key)
    if not past:
        return current
    return {field: past[field] + (current or {}).get(field, 0) for field in ("calls", "ns")}


def update_cost_ratio(record):
    true_ns = record.get("last_true_eval_ns")
    yard_ns = (record.get("yardstick") or {}).get("last_elapsed_ns")
    if not true_ns or not yard_ns:
        record.pop("cost_ratio", None)
        (record.get("yardstick") or {}).pop("cost_ratio", None)
        return None
    ratio = float(true_ns) / float(yard_ns)
    record["cost_ratio"] = ratio
    if record.get("yardstick"):
        record["yardstick"]["cost_ratio"] = ratio
    return ratio


def note_true_evaluation(record, elapsed_ns, *, usable=True):
    if elapsed_ns and elapsed_ns > 0:
        record["last_true_eval_ns"] = int(elapsed_ns)
        add_cost(record, "true_cost", elapsed_ns)
        if usable:
            add_cost(record, "usable_true_cost", elapsed_ns)
        elif "meter" in record:
            add_cost(record["meter"], "unusable_true", elapsed_ns)
    if not usable:
        record.pop("last_true_eval_ns", None)
    yardstick = record.get("yardstick")
    if yardstick:
        record.pop("last_fidelity", None)
    if yardstick and yardstick.get("status") == "validated":
        yardstick["status"] = "recheck"
        record["yardstick"] = yardstick
    update_cost_ratio(record)


def refuse_climbed_confirmation(record, candidate_id):
    blocked = set((record.get("yardstick") or {}).get("do_not_confirm") or [])
    if candidate_id not in blocked:
        return
    already = any(
        item.get("candidate_id") == candidate_id
        for item in record.get("evaluations") or []
    )
    if not already:
        raise SystemExit(
            "invalidated yardstick: do not confirm a state climbed under that yardstick"
        )


def freeze_noise(record):
    grouped = {}
    for item in record.get("evaluations") or []:
        if item.get("correct") is False:
            continue
        identity = snapshot_identity(item, record)
        observations = snapshot_observations(item)
        if not identity or not observations:
            continue
        grouped.setdefault(identity, []).extend(observations)
    groups = [values for values in grouped.values() if len(values) >= 2]
    if not groups:
        return
    sigma, df = estimate_sigma(groups)
    if sigma is None:
        return
    record["sigma_hat"] = sigma
    record["noise_df"] = df
    record["noise_model"] = "a1"
    record["noise_sampling_unit"] = (
        "pooled log residuals of every snapshot evaluated more than once"
    )
    record["noise_snapshots"] = sorted(grouped)
    record["frozen_noise_ratio"] = max(2.0 * sigma, 0.01)
    if record.get("phase") in {None, "NOISE", "SCREEN"}:
        record["phase"] = "SCREEN"
    save_record(record)


def cmd_measure_ledger(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        task = require_sqlite_task(record)
        if args.explore:
            timeout = max(remaining_seconds(record, task), 1)
            commit = resolve_commit(record["baseline"])
            payload = measure_at_commit(commit, task, timeout)
            payload["authoritative"] = False
            payload["role"] = "exploratory"
            print(json.dumps(payload, indent=2))
            return 0 if payload.get("exit") == 0 else 1
        consume_eval(record, task, final_retest=args.final_retest)
        commit = resolve_commit(record["baseline"])
        started = time.monotonic_ns()
        payload = measure_at_commit(commit, task, remaining_seconds(record, task))
        note_true_evaluation(record, time.monotonic_ns() - started,
                             usable=payload.get("tests_ok") is True and payload.get("correct") is True and payload.get("exit") == 0)
        role = "final-baseline" if args.final_retest else "baseline"
        bind_report(payload, record, task, role, "baseline",
                    payload.get("tests_ok") is True, payload.get("exit") == 0)
        payload["report_digest"] = report_digest(payload)
        record.setdefault("evaluations", []).append({
            "role": role, "candidate_id": "baseline", "median_ns": payload.get("median_ns"),
            "min_ns": payload.get("min_ns"), "max_ns": payload.get("max_ns"),
            "samples_ns": payload.get("samples_ns"),
            "correct": payload.get("correct"), "semantic_digest": payload.get("semantic_digest"),
            "report_digest": payload["report_digest"],
        })
        record.setdefault("evaluation_reports", []).append(payload)
        if payload.get("exit") != 0 or not payload.get("correct"):
            record_attempt(record, {"status": "FAILED", "role": role})
            print(json.dumps(payload, indent=2))
            return 1
        save_record(record)
        freeze_noise(record)
        print(json.dumps(payload, indent=2))
        return 0


def eligible_pairs(pairs, sigma):
    kept = []
    for i, left in enumerate(pairs):
        for right in pairs[i + 1:]:
            if pair_resolved(left["true"], right["true"], sigma) and left["proxy"] != right["proxy"]:
                kept.append((left, right))
    return kept


def kendall_tau_pairs(kept, true_direction="higher-is-better",
                     proxy_direction="higher-is-better"):
    concord = discord = 0
    for left, right in kept:
        prod = (
            (orient_score(left["proxy"], proxy_direction)
             - orient_score(right["proxy"], proxy_direction))
            * (orient_score(left["true"], true_direction)
               - orient_score(right["true"], true_direction))
        )
        if prod > 0:
            concord += 1
        elif prod < 0:
            discord += 1
    denom = concord + discord
    if denom == 0:
        return 0.0, 0
    return (concord - discord) / denom, denom


def permutation_p(pairs, sigma, observed, trials=999, seed=1,
                  true_direction="higher-is-better",
                  proxy_direction="higher-is-better", tail="greater"):
    rng = random.Random(seed)
    proxies = [item["proxy"] for item in pairs]
    hits = 0
    for _ in range(trials):
        shuffled = proxies[:]
        rng.shuffle(shuffled)
        fake = [{"id": item["id"], "proxy": value, "true": item["true"], "correct": True,
                 "candidate_id": item["candidate_id"]}
                for item, value in zip(pairs, shuffled)]
        tau, compared = kendall_tau_pairs(
            eligible_pairs(fake, sigma), true_direction, proxy_direction,
        )
        if compared == 0:
            tau = 0.0
        if tail == "less":
            if tau <= observed:
                hits += 1
        elif tau >= observed:
            hits += 1
    return (hits + 1) / (trials + 1)


def valid_score(value):
    return type(value) in (int, float) and 0 <= value <= sys.float_info.max


def recorded_pairs(record):
    """Join every currently comparable state once, including later retests."""
    scores = (record.get("yardstick") or {}).get("scores") or {}
    latest = {row["candidate_id"]: row for row in record.get("evaluations", [])
              if row.get("candidate_id") in scores}
    pairs = []
    for key, row in sorted(latest.items()):
        median = row.get("median_ns")
        if (row.get("correct") is True and valid_score(median) and median > 0
                and valid_score(scores[key])):
            pairs.append(dict(id=key, candidate_id=key, proxy=scores[key],
                              true=median, correct=True))
    return pairs


def validate_pairs(pairs):
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list")
    ids = []
    candidate_ids = []
    for item in pairs:
        if not isinstance(item, dict):
            raise ValueError("pair must be an object")
        if item.get("correct") is not True:
            raise ValueError("each pair needs explicit correctness")
        if item.get("control"):
            raise ValueError("incorrect controls are not performance evidence")
        for key in ("id", "candidate_id", "proxy", "true"):
            if key not in item:
                raise ValueError(f"missing {key}")
        if not valid_score(item["proxy"]) or not valid_score(item["true"]) or not item["true"]:
            raise ValueError("need finite nonnegative scores and a positive true timing")
        for key in ("id", "candidate_id"):
            if not isinstance(item[key], str) or not item[key].strip():
                raise ValueError("need nonempty state identifiers")
        ids.append(item["id"])
        candidate_ids.append(item["candidate_id"])
    if len(set(ids)) != len(ids) or len(set(candidate_ids)) != len(candidate_ids):
        raise ValueError("candidate states must be distinct")
    return pairs


def cmd_fidelity(args):
    with state_lock():
        return fidelity_locked(args)


def fidelity_locked(args):
    record = require_live_round(load_active_record(args.baseline))
    if record.get("noise_model") != "a1" or "sigma_hat" not in record:
        print(json.dumps({"verified": False, "status": "UNVERIFIED", "reason": "noise is not frozen"}, indent=2))
        return 0
    joined = recorded_pairs(record)
    try:
        payload = json.loads(Path(args.pairs).read_text(encoding="utf-8")) if args.pairs else joined
        pairs = validate_pairs(payload.get("pairs") if isinstance(payload, dict) else payload)
        pairs = sorted(pairs, key=lambda row: row["candidate_id"])
    except (ValueError, OSError) as exc:
        print(json.dumps({"verified": False, "status": "UNVERIFIED", "reason": str(exc)}, indent=2))
        return 0
    sigma = float(record["sigma_hat"])
    if not math.isfinite(sigma) or sigma < 0:
        print(json.dumps({"verified": False, "status": "UNVERIFIED", "reason": "invalid frozen noise"}, indent=2))
        return 0
    kept = eligible_pairs(pairs, sigma)
    states = {item["id"] for pair in kept for item in pair}
    true_direction = true_score_direction(record)
    proxy_direction = yardstick_score_direction(record)
    result = {
        "pairs": len(pairs),
        "distinguishable_states": len(states),
        "sigma_hat": sigma,
        "noise_model": "a1",
        "noise_unit": "relative log-residual upper bound with a 1% pair floor",
        "true_score_direction": true_direction,
        "yardstick_score_direction": proxy_direction,
        "verified": False,
        "status": "UNVERIFIED",
    }
    if record.get("cost_ratio") is not None:
        result["cost_ratio"] = record["cost_ratio"]
    if len(states) < 6:
        result["reason"] = "fewer than 6 distinguishable states"
        yardstick = record.get("yardstick") or {}
        if yardstick.get("status") == "validated":
            yardstick["status"] = "recheck"
            record["yardstick"] = yardstick
        record["last_fidelity"] = result
        save_record(record)
        print(json.dumps(result, indent=2))
        return 0
    tau, compared = kendall_tau_pairs(kept, true_direction, proxy_direction)
    p_value = permutation_p(
        pairs, sigma, tau, true_direction=true_direction,
        proxy_direction=proxy_direction, tail="greater",
    )
    p_negative = permutation_p(
        pairs, sigma, tau, true_direction=true_direction,
        proxy_direction=proxy_direction, tail="less",
    )
    result.update({
        "kendall_tau": tau, "compared_pairs": compared, "p_value": p_value,
        "p_negative": p_negative,
    })
    yardstick = record.get("yardstick") or {}
    expected = {row["candidate_id"]: (row["proxy"], row["true"]) for row in joined}
    submitted = {row["candidate_id"]: (row["proxy"], row["true"]) for row in pairs}
    mismatch = sorted(key for key in expected.keys() | submitted.keys()
                      if expected.get(key) != submitted.get(key))
    result.update({
        "authoritative": False,
        "promotes": False,
        "diagnostic": True,
    })
    if mismatch or yardstick.get("status") in {None, "invalidated"}:
        result["reason"] = "pairs are not joined to recorded yardstick and true evaluations"
        result["missing_candidate_ids"] = mismatch
        record["last_fidelity"] = result
        save_record(record)
        print(json.dumps(result, indent=2))
        return 0
    if tau >= 0.5 and p_value < 0.05:
        result["verified"] = True
        result["status"] = "VERIFIED"
        yardstick["status"] = "validated"
        record["yardstick"] = yardstick
        record["last_fidelity"] = result
        save_record(record)
        result["note"] = "Fidelity math passed on recorded states. This command does not authorize promotion."
    else:
        result["status"] = "DRIFT" if tau < 0.5 else "UNVERIFIED"
        result["reason"] = "ranking check failed"
        if yardstick:
            if tau < 0.5:
                yardstick["status"] = "invalidated"
                climbed = [
                    candidate_id for candidate_id in (yardstick.get("scores") or {})
                    if candidate_id != "baseline"
                ]
                yardstick["do_not_confirm"] = climbed
                if tau < 0 and p_negative < 0.05:
                    yardstick["switch_kind"] = True
                    yardstick["invalidated_kind"] = yardstick.get("kind") or yardstick.get("target")
                    yardstick["invalidated_digest"] = yardstick.get("digest")
                record["search_mode"] = "direct"
            else:
                yardstick["status"] = "untested"
            record["yardstick"] = yardstick
        record["last_fidelity"] = result
        save_record(record)
    print(json.dumps(result, indent=2))
    return 0


REPORT_DIGEST_KEYS = (
    "role", "candidate_id", "samples_ns", "median_ns", "min_ns", "max_ns",
    "correct", "tests_ok", "tamper_ok", "semantic_digest", "workload",
    "round_key", "baseline", "harness_digest", "check_digest", "exit",
    "guard_medians_ns", "evaluator", "decision", "workload_ok", "query_only_ok", "unfiltered_ok",
    "history_ok", "network_ok", "surrounding_ok", "surrounding_packages",
    "surrounding_exit", "surrounding_skipped", "case_results", "scope_result_digest",
)


def report_digest(report):
    payload = {key: report.get(key) for key in REPORT_DIGEST_KEYS if key in report}
    if "case_results" in payload or "scope_result_digest" in payload:
        payload["failure_kind"] = report.get("failure_kind")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def recorded_evaluation(record, report):
    digest = report_digest(report)
    for item in record.get("evaluations", []):
        if (item.get("role") == report.get("role")
                and item.get("candidate_id") == report.get("candidate_id")
                and item.get("report_digest") == digest):
            return item
    return None


def clear_success(record):
    record.pop("candidate_success", None)
    record.pop("confirmed_final", None)


def recompute_stats(report):
    samples = sorted(report["samples_ns"])
    n = len(samples)
    median = samples[n // 2] if n % 2 else (samples[n // 2 - 1] + samples[n // 2]) // 2
    return median, samples[0], samples[-1]


def report_complete(report, record, task):
    missing = [key for key in REQUIRED_REPORT if key not in report]
    if missing:
        return False, f"missing fields: {missing}"
    samples = report["samples_ns"]
    if not isinstance(samples, list) or len(samples) != report["repeats"] or not samples:
        return False, "incomplete samples"
    if any(not isinstance(value, int) or value <= 0 for value in samples):
        return False, "invalid samples"
    median, min_ns, max_ns = recompute_stats(report)
    if (report["median_ns"], report["min_ns"], report["max_ns"]) != (median, min_ns, max_ns):
        return False, "summary statistics do not match samples"
    if not isinstance(report["max_alloc_bytes"], int) or report["max_alloc_bytes"] <= 0:
        return False, "invalid resource data"
    if report["warmup_semantic_digest"] != report["semantic_digest"]:
        return False, "warmup digest mismatch"
    boxes = int((record.get("contract") or {}).get("budget", task["budget"]).get("boxes", task["budget"]["boxes"]))
    if report.get("fixture") != "proven-create" or report.get("boxes") != boxes:
        return False, "wrong fixture or size"
    if report.get("round_key") != record["round_key"] or report.get("task") != (record.get("selected_task") or task["id"]):
        return False, "report is not bound to the active round"
    if report.get("baseline") != record["baseline"] or report.get("harness_digest") != record["harness_digest"]:
        return False, "baseline or harness mismatch"
    if report.get("workload") != task["workload"]:
        return False, "wrong workload"
    if report.get("tests_ok") is not True or report.get("tamper_ok") is not True:
        return False, "tests or tamper evidence missing or failed"
    if report.get("correct") is not True:
        return False, "correctness flag is false"
    return True, ""


def cmd_compare(args):
    baseline = json.loads(Path(args.baseline_json).read_text(encoding="utf-8"))
    candidate = json.loads(Path(args.candidate_json).read_text(encoding="utf-8"))
    result = {
        "authoritative": False,
        "success": False,
        "status": "NON_AUTHORITATIVE",
        "baseline_median_ns": baseline.get("median_ns"),
        "candidate_median_ns": candidate.get("median_ns"),
        "note": "Standalone comparison is diagnostic only and cannot produce SUCCESS.",
    }
    print(json.dumps(result, indent=2))
    return 0


def usable_samples(samples):
    return (
        isinstance(samples, list) and samples
        and all(isinstance(value, int) and value > 0 for value in samples)
    )


def guard_medians(contract, workload):
    limits = contract.get("guard_limits_pct", {})
    if not isinstance(limits, dict):
        raise SystemExit("guard_limits_pct must map workload names to percentages")
    if not limits:
        return {}
    samples = workload.get("guard_samples_ns")
    if not isinstance(samples, dict) or set(samples) != set(limits):
        raise SystemExit("missing or unexpected workload guard samples")
    medians = {}
    for name, limit in limits.items():
        if not name.strip() or not valid_score(limit):
            raise SystemExit("invalid workload guard name or slowdown limit")
        values = samples[name]
        if (not usable_samples(values) or len(values) < max(3, int(contract["budget"]["noise_repeats"]))
                or any(type(value) is not int for value in values)):
            raise SystemExit("invalid or insufficient workload guard samples")
        medians[name] = recompute_stats({"samples_ns": values})[0]
    return medians


def guard_failure(contract, baseline, candidate):
    for name, limit in contract.get("guard_limits_pct", {}).items():
        left = (baseline.get("guard_medians_ns") or {}).get(name)
        right = (candidate.get("guard_medians_ns") or {}).get(name)
        if not left or not right:
            return "missing paired guard: " + name
        if 100 * (right - left) > limit * left:
            return "slowdown exceeds frozen limit: " + name
    return None


def generic_report_complete(report, record):
    decision = (record.get("contract") or {}).get("decision")
    required = (
        "role", "candidate_id", "round_key", "baseline", "harness_digest",
        "workload", "correct", "check_digest", "evaluator",
    )
    missing = [key for key in required if key not in report]
    if missing:
        return False, f"missing fields: {missing}"
    if decision == "performance":
        if report.get("correct") is True:
            for key in ("samples_ns", "median_ns", "min_ns", "max_ns"):
                if key not in report:
                    return False, f"missing fields: {[key]}"
            samples = report["samples_ns"]
            if not usable_samples(samples):
                return False, "unusable timings"
            median, min_ns, max_ns = recompute_stats(report)
            if (report["median_ns"], report["min_ns"], report["max_ns"]) != (median, min_ns, max_ns):
                return False, "summary statistics do not match samples"
            if report.get("tests_ok") is not True:
                return False, "performance evidence requires a passing oracle"
            check = (record.get("contract") or {}).get("check") or {}
            if check.get("workload_oracle") or check.get("workload_oracle_path"):
                if report.get("workload_ok") is not True:
                    return False, "performance evidence requires a passing workload oracle"
            ok, reason = surrounding_evidence_complete(record.get("contract") or {}, report)
            if not ok:
                return False, reason
            if report.get("exit") not in (0, None) and report.get("exit") != 0:
                return False, "performance evidence requires a successful run"
        elif report.get("failure_kind") == "harness":
            return False, "broken harness is not a correctness result"
    elif report.get("failure_kind") == "harness":
        return False, "broken harness is not the intended failure"
    if report.get("round_key") != record["round_key"]:
        return False, "report is not bound to the active round"
    if report.get("baseline") != record["baseline"] or report.get("harness_digest") != record["harness_digest"]:
        return False, "baseline or harness mismatch"
    if report.get("workload") != record.get("workload"):
        return False, "wrong workload"
    if report.get("check_digest") != record.get("check_digest"):
        return False, "frozen check digest mismatch"
    if report.get("evaluator") != "frozen-check":
        return False, "wrong evaluator"
    if decision == "correctness" and report.get("correct") is True:
        ok, reason = surrounding_evidence_complete(record.get("contract") or {}, report)
        if not ok:
            return False, reason
    return True, ""


def emit_verdict(record, result):
    record["last_verdict"] = result
    save_record(record)
    printed = dict(result)
    printed["report"] = canonical_round_report(record)
    printed["next_step"] = printed["report"]["next_step"]
    print(json.dumps(printed, indent=2))
    return 0


def cmd_verdict(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        contract = frozen_contract(record)
        baseline = json.loads(Path(args.baseline_json).read_text(encoding="utf-8"))
        candidate = json.loads(Path(args.candidate_json).read_text(encoding="utf-8"))
        result = {"success": False, "authoritative": True}
        sqlite = contract.get("evaluator") == "sqlite-ledger"
        task = require_sqlite_task(record) if sqlite else None
        checker = report_complete if sqlite else generic_report_complete
        for label, report in (("baseline", baseline), ("candidate", candidate)):
            ok, reason = checker(report, record, task) if sqlite else checker(report, record)
            if not ok:
                clear_success(record)
                result.update({"status": "INVALID_EVIDENCE", "reason": f"{label}: {reason}"})
                return emit_verdict(record, result)
        screening = baseline.get("role") == "baseline" and candidate.get("role") == "candidate"
        final = baseline.get("role") == "final-baseline" and candidate.get("role") == "final-candidate"
        if not screening and not final:
            clear_success(record)
            result.update({"status": "INVALID_EVIDENCE", "reason": "mixed or wrong evidence roles"})
            return emit_verdict(record, result)
        if recorded_evaluation(record, baseline) is None or recorded_evaluation(record, candidate) is None:
            clear_success(record)
            result.update({"status": "INVALID_EVIDENCE", "reason": "report contents are not bound to a recorded attempt"})
            return emit_verdict(record, result)
        if sqlite and (baseline["semantic"] != candidate["semantic"] or baseline["semantic_digest"] != candidate["semantic_digest"]):
            clear_success(record)
            result.update({"status": "FAIL_CORRECTNESS", "reason": "ledger semantics differ"})
            return emit_verdict(record, result)
        decision = contract.get("decision") or ("performance" if sqlite else None)
        pair_id = hashlib.sha256(
            f"{baseline.get('report_digest')}:{candidate.get('report_digest')}".encode()
        ).hexdigest()
        if decision == "correctness":
            if baseline.get("failure_kind") not in {None, "oracle"} and baseline.get("correct") is not True:
                clear_success(record)
                result.update({"status": "INVALID_EVIDENCE", "reason": "baseline failure is not the intended oracle failure"})
                return emit_verdict(record, result)
            if baseline.get("correct") is True or candidate.get("correct") is not True:
                clear_success(record)
                result.update({"status": "FAIL_CORRECTNESS", "reason": "correctness repair needs a baseline failure and a candidate pass"})
                return emit_verdict(record, result)
            if baseline.get("correct") is not True and baseline.get("failure_kind") != "oracle":
                clear_success(record)
                result.update({"status": "INVALID_EVIDENCE", "reason": "baseline failure is not the intended oracle failure"})
                return emit_verdict(record, result)
            if screening:
                record["nominated_diff"] = candidate["candidate_id"]
                record["nominated_paths"] = nominated_product_paths(record)
                record["nominated_pair"] = pair_id
                record["phase"] = "SCREEN"
                result.update({"status": "NOMINATED", "reason": "screening may nominate; final confirmation is required"})
                return emit_verdict(record, result)
            if record.get("nominated_diff") != candidate["candidate_id"]:
                clear_success(record)
                result.update({"status": "INVALID_EVIDENCE", "reason": "final candidate is not the nominated diff"})
                return emit_verdict(record, result)
            record["candidate_success"] = candidate["candidate_id"]
            record["confirmed_final"] = True
            record["confirmed_pair"] = pair_id
            result.update({"status": "SUCCESS", "success": True})
            return emit_verdict(record, result)
        if baseline.get("correct") is not True or candidate.get("correct") is not True:
            clear_success(record)
            result.update({"status": "FAIL_CORRECTNESS", "reason": "performance evidence requires a passing oracle"})
            return emit_verdict(record, result)
        if record.get("noise_model") != "a1" or "sigma_hat" not in record:
            result.update({"status": "INVALID_EVIDENCE", "reason": "noise is not frozen"})
            return emit_verdict(record, result)
        sigma = float(record["sigma_hat"])
        if not math.isfinite(sigma) or sigma < 0:
            result.update({"status": "INVALID_EVIDENCE", "reason": "invalid frozen noise"})
            return emit_verdict(record, result)
        result.update({
            "baseline_median_ns": baseline["median_ns"],
            "candidate_median_ns": candidate["median_ns"],
            "sigma_hat": sigma,
            "noise_model": "a1",
            "noise_unit": "relative pair threshold max(2*sigma, 1%)",
        })
        if sqlite:
            ratio = float(task["resource_bounds"]["max_alloc_ratio"])
            if candidate["max_alloc_bytes"] > baseline["max_alloc_bytes"] * ratio:
                clear_success(record)
                result.update({"status": "FAIL_RESOURCE", "reason": "allocation exceeded the catalog bound"})
                return emit_verdict(record, result)
        guard = guard_failure(contract, baseline, candidate)
        if guard:
            clear_success(record)
            result.update({"status": "FAIL_RESOURCE", "reason": guard})
            return emit_verdict(record, result)
        gain = (baseline["median_ns"] - candidate["median_ns"]) / baseline["median_ns"]
        result["gain_ratio"] = gain
        resolved = pair_resolved(baseline["median_ns"], candidate["median_ns"], sigma)
        if not resolved:
            if final:
                clear_success(record)
            result.update({"status": "WITHIN_NOISE", "reason": "the pair is unresolved under Appendix A.1"})
        elif candidate["median_ns"] > baseline["median_ns"]:
            if final:
                clear_success(record)
            result.update({"status": "SLOWDOWN", "reason": "candidate is slower beyond the A.1 pair threshold"})
        elif screening:
            record["nominated_diff"] = candidate["candidate_id"]
            record["nominated_paths"] = nominated_product_paths(record)
            record["nominated_pair"] = pair_id
            record["phase"] = "SCREEN"
            result.update({"status": "NOMINATED", "reason": "screening may nominate; final confirmation is required"})
        elif record.get("nominated_diff") != candidate["candidate_id"]:
            clear_success(record)
            result.update({"status": "INVALID_EVIDENCE", "reason": "final candidate is not the nominated diff"})
        else:
            record["candidate_success"] = candidate["candidate_id"]
            record["confirmed_final"] = True
            record["confirmed_pair"] = pair_id
            result.update({"status": "SUCCESS", "success": True})
        return emit_verdict(record, result)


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


def inspect_patch_bytes(baseline, patch_bytes, allowed):
    with tempfile.TemporaryDirectory() as tmp:
        patch = Path(tmp) / "candidate.diff"
        patch.write_bytes(patch_bytes)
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
    return {"status": "ACCEPTED", "paths": sorted(paths), "rows": rows,
            "patch_digest": hashlib.sha256(patch_bytes).hexdigest()}


def apply_frozen_patch(worktree, patch_bytes):
    """Apply the inspected bytes in a private temporary directory on every path."""
    with tempfile.TemporaryDirectory(prefix="dd-patch-") as directory:
        patch = Path(directory) / "candidate.diff"
        patch.write_bytes(patch_bytes)
        return subprocess.run(
            ["git", "-C", str(worktree), "apply", "--whitespace=nowarn", str(patch)],
            text=True, capture_output=True,
        )


def applied_delta_ok(worktree, baseline, allowed):
    raw = subprocess.check_output(
        ["git", "-C", str(worktree), "diff", "--raw", "-z", "-M", baseline],
    )
    try:
        rows = parse_raw_delta(raw)
    except ValueError as exc:
        return False, str(exc)
    untracked = subprocess.check_output(
        ["git", "-C", str(worktree), "ls-files", "--others", "--exclude-standard", "-z"],
    )
    extra_untracked = [path.decode() for path in untracked.split(b"\0") if path]
    extra_untracked = [path for path in extra_untracked if path != "dd_ledger_measure.go"]
    if extra_untracked:
        return False, "applied delta has unexpected untracked files"
    if not rows:
        return False, "applied patch produced an empty delta"
    paths = set()
    for row in rows:
        for path in (row["path"], row["other"]):
            if path:
                paths.add(path)
        if row["status"].startswith("R") or row["status"].startswith("C"):
            return False, "rename is out of scope"
        for mode in (row["src_mode"], row["dst_mode"]):
            if mode not in {"000000", "100644"}:
                return False, f"unexpected mode {mode}"
    extra = sorted(path for path in paths if path not in allowed)
    if extra:
        return False, "applied delta is outside the allowlist"
    return True, ""


def inspect_patch(baseline, patch, allowed):
    patch = Path(patch).expanduser().resolve()
    if not patch.is_file():
        return {"status": "REFUSED", "reason": "patch path is not a file", "patch": str(patch)}
    return inspect_patch_bytes(baseline, patch.read_bytes(), allowed)


def protected_paths(contract):
    blocked = set(contract.get("oracle_paths") or [])
    blocked.update(path for path in contract.get("allowed_paths") or [] if path.endswith("_test.go"))
    return blocked


def inspect_candidate(baseline, patch, contract):
    if isinstance(patch, (bytes, bytearray)):
        result = inspect_patch_bytes(baseline, patch, set(contract["allowed_paths"]))
    else:
        result = inspect_patch(baseline, patch, set(contract["allowed_paths"]))
    blocked = sorted(
        path for path in result.get("paths") or []
        if path in protected_paths(contract) or is_gaming_path(path)
    )
    if blocked:
        return {
            "status": "REFUSED",
            "reason": "candidate edits a timer, fixture, test or oracle",
            "paths": blocked,
        }
    return result


def is_gaming_path(path):
    text = str(path or "")
    return (
        text.endswith("_test.go")
        or text.startswith("tests/")
        or "/testdata/" in text
        or text.endswith("_timer.go")
        or "/timer/" in text
    )


def cmd_inspect_patch(args):
    record = load_active_record(args.baseline)
    contract = frozen_contract(record)
    baseline = resolve_commit(record["baseline"])
    result = inspect_candidate(baseline, args.patch, contract)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ACCEPTED" else 2


SKIP_RE = re.compile(r"(--- SKIP:|\bSKIP\b)", re.M)


def metric_to_ns(value, unit):
    number = int(value)
    if unit == "ms":
        return max(number * 1_000_000, 1)
    return max(number, 1)


def parse_metric(text, key, unit, selector=None):
    """Reject ambiguous assignments and partial numeric tokens."""
    try:
        pattern = re.compile(selector if selector else rf"(?<!\w){re.escape(key)}=")
        if selector and pattern.groups != 1:
            return None
        matches = pattern.finditer(text)
        match = next(matches, None)
        if not match or next(matches, None):
            return None
        start = match.start(1) if selector else match.end()
        if start < 0:
            return None
        token = re.compile(r"[0-9]+(?=$|[\s;|)\]}]|[,:](?![0-9]))").match(text, start)
        if not token or (selector and token.span() != match.span(1)):
            return None
        return metric_to_ns(token.group(), unit)
    except (ValueError, re.error):
        return None


def named_go_test(run):
    if not run:
        return ""
    match = re.fullmatch(r"\^?(Test[A-Za-z0-9_]+)\$?", run)
    return match.group(1) if match else ""


def go_setup_failure(lowered):
    """Tool selection and module setup failures cannot verify a product defect."""
    return any(marker in lowered for marker in (
        "go: unknown option: test", "go: cannot find main module",
        "go: go.mod file not found", "go: cannot load module",
        "go: errors parsing go.mod"))


def classify_go_failure(text, returncode, check):
    if returncode not in (0, 1):
        return "harness"
    lowered = text.lower()
    if go_setup_failure(lowered) or "build failed" in lowered or "cannot find package" in lowered:
        return "harness"
    name = named_go_test(check.get("run") or "")
    named_fail = bool(name) and (f"--- FAIL: {name}" in text)
    marker = check.get("oracle_fail") or ""
    if named_fail and (not marker or marker in text):
        return "oracle"
    if marker and marker in text and returncode != 0:
        return "oracle"
    return "harness"


def oracle_unchanged(worktree, contract):
    for path, digest in ((contract.get("check") or {}).get("oracle_digests") or {}).items():
        target = worktree / path
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            return False, path
    return True, ""


SQLITE_WRITE = re.compile(
    r"\b(CREATE\s+TEMP(?:ORARY)?\s+TABLE|CREATE\s+TABLE|DROP\s+TABLE|"
    r"INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b",
    re.IGNORECASE,
)


def read_text_if_file(path):
    if not path:
        return ""
    source = Path(str(path)).expanduser()
    if not source.is_file():
        return ""
    return source.read_text(encoding="utf-8", errors="replace")


def oracle_covers_query_only(text):
    return "OpenDiagnosticSnapshot(" in (text or "")


def oracle_covers_orphan_bindings(text):
    return "NETWORK_ORPHAN_BINDING" in (text or "")


def oracle_covers_history(text):
    return ".History" in (text or "")


def oracle_covers_issues_network_diagnosis(text):
    return "NETWORK_" in (text or "")


def contract_changes_state_reads(contract):
    return any(str(path).startswith("internal/state/") for path in (contract or {}).get("allowed_paths") or [])


def contract_changes_issues_network_diagnosis(contract):
    return any(str(path).endswith("activity_network_issues.go")
               for path in (contract or {}).get("allowed_paths") or [])


def contract_needs_unfiltered_issues(contract):
    paths = " ".join(str(path) for path in (contract or {}).get("allowed_paths") or [])
    text = " ".join([
        paths,
        str((contract or {}).get("workload") or ""),
        str((contract or {}).get("primary_metric") or ""),
        str((contract or {}).get("title") or ""),
    ]).lower()
    return "activity_query.go" in paths or "issues" in text


def require_query_only_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "performance":
        return
    if not contract_changes_state_reads(contract):
        return
    oracle = ((contract.get("check") or {}).get("workload_oracle")
              or (contract.get("check") or {}).get("workload_oracle_path") or "")
    if not oracle_covers_query_only(read_text_if_file(oracle)):
        raise SystemExit(
            "performance workload oracle must cover query-only diagnostic snapshot reads of the changed state path"
        )


def require_orphan_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "performance":
        return
    if not contract_changes_issues_network_diagnosis(contract):
        return
    oracle = ((contract.get("check") or {}).get("workload_oracle")
              or (contract.get("check") or {}).get("workload_oracle_path") or "")
    if not oracle_covers_orphan_bindings(read_text_if_file(oracle)):
        raise SystemExit(
            "performance workload oracle must cover orphan binding diagnosis when issues network diagnosis can change"
        )


def contract_check_source_text(contract):
    check = (contract or {}).get("check") or {}
    for key in ("frozen_path", "source"):
        text = read_text_if_file(check.get(key))
        if text:
            return text
    return ""


def require_lineage_correctness_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "correctness":
        return
    paths = [str(path) for path in contract.get("allowed_paths") or []]
    lineage = any(path.endswith((
        "create_name_lineage.go",
        "lifecycle_recovery_pin.go",
        "activity_network_issues.go",
    )) for path in paths)
    if not lineage:
        return
    text = contract_check_source_text(contract)
    if "readLifecycleRecoveryPin" not in text:
        raise SystemExit(
            "create-name lineage correctness oracle must call readLifecycleRecoveryPin"
        )
    if any(path.endswith("create_name_lineage.go") for path in paths):
        if "CreateLineageCurrent" not in text and "ReadNativeNetworkLedger" not in text:
            raise SystemExit(
                "create-name lineage correctness oracle must cover CreateLineageCurrent or native inventory"
            )
    if any(path.endswith("activity_network_issues.go") for path in paths):
        if "n3NetworkIssuesForBox" not in text and "NETWORK_CREATE_LINEAGE_MISMATCH" not in text:
            raise SystemExit(
                "issues lineage correctness oracle must cover issues network diagnosis"
            )
    if any(path.endswith("lifecycle_recovery_pin.go") for path in paths):
        lowered = text.lower()
        if "leftover" not in lowered or "owned" not in lowered:
            raise SystemExit(
                "recovery pin correctness oracle must cover leftover owned create-time names"
            )
        if "historical" not in lowered:
            raise SystemExit(
                "recovery pin correctness oracle must cover historical operation resources after a completed rename"
            )


def require_recovery_ownership_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "correctness":
        return
    paths = [str(path) for path in contract.get("allowed_paths") or []]
    text = contract_check_source_text(contract)
    ownership = any(path.endswith("operation_recover.go") for path in paths) or (
        "RecoveryBoxResourceMatches" in text
    )
    if not ownership:
        return
    if "RecoveryBoxResourceMatches" not in text:
        raise SystemExit(
            "recovery ownership correctness oracle must call RecoveryBoxResourceMatches"
        )
    lowered = text.lower()
    if "leftover" not in lowered or "owned" not in lowered:
        raise SystemExit(
            "recovery ownership correctness oracle must cover leftover owned create-time names"
        )
    if "historical" not in lowered:
        raise SystemExit(
            "recovery ownership correctness oracle must cover historical operation resources after a completed rename"
        )
    if "never-renamed" not in lowered and "never renamed" not in lowered:
        raise SystemExit(
            "recovery ownership correctness oracle must keep never-renamed recovery ownership matching"
        )
    if ("without a create original" not in lowered
            and "no create original" not in lowered
            and "RegisterOwnedBox" not in text):
        raise SystemExit(
            "recovery ownership correctness oracle must keep never-renamed recovery matching without a create original"
        )
    if "readLifecycleRecoveryPin" not in text:
        raise SystemExit(
            "recovery ownership correctness oracle must call readLifecycleRecoveryPin"
        )
    if "ReadRecoveryTarget" not in text:
        raise SystemExit(
            "recovery ownership correctness oracle must call ReadRecoveryTarget"
        )
    if "RecoveryWitnessDigest" not in text:
        raise SystemExit(
            "recovery ownership correctness oracle must keep RecoveryWitnessDigest stable"
        )


def require_create_pin_repair_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "correctness":
        return
    paths = [str(path) for path in contract.get("allowed_paths") or []]
    text = contract_check_source_text(contract)
    pin_repair = any(path.endswith((
        "network_pin_repair.go",
        "network_pin_repair_check.go",
    )) for path in paths) or "CreatePinRepairStatus" in text
    if not pin_repair:
        return
    if "CreatePinRepairStatus" not in text:
        raise SystemExit(
            "create-pin repair correctness oracle must call CreatePinRepairStatus"
        )
    if "CheckCreatePinRepair" not in text:
        raise SystemExit(
            "create-pin repair correctness oracle must call CheckCreatePinRepair"
        )
    lowered = text.lower()
    if "leftover" not in lowered or "owned" not in lowered:
        raise SystemExit(
            "create-pin repair correctness oracle must cover leftover owned create-time names"
        )
    if "never-renamed" not in lowered and "never renamed" not in lowered:
        raise SystemExit(
            "create-pin repair correctness oracle must keep never-renamed create pin repair"
        )
    if "readLifecycleRecoveryPin" not in text:
        raise SystemExit(
            "create-pin repair correctness oracle must call readLifecycleRecoveryPin"
        )
    if ("ReadReviewedRecoveryPostcheck" not in text
            and "reviewed_postcheck" not in text
            and "ReplayReviewedRecovery" not in text):
        raise SystemExit(
            "create-pin repair correctness oracle must cover reviewed recovery postcheck"
        )


def require_leftover_admission_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "correctness":
        return
    paths = [str(path) for path in contract.get("allowed_paths") or []]
    text = contract_check_source_text(contract)
    blob = " ".join([
        str(contract.get("title") or ""),
        str(contract.get("workload") or ""),
        str(contract.get("repaired_behavior") or ""),
        " ".join(str(item) for item in contract.get("correctness") or []),
        text,
    ])
    admission_paths = any(path.endswith((
        "store.go",
        "environment_images.go",
        "network_scoped_create.go",
        "file_transfer_admission.go",
        "network_peer_scoped_admission.go",
    )) for path in paths)
    if not leftover_admission_fact(blob) and not (
            leftover_rename_fact(blob) and admission_paths):
        return
    if oracle_covers_sibling_readers(text, [{
            "path": "internal/state/file_transfer_admission.go",
            "functions": ["AdmitFileTransfer"],
    }]):
        raise SystemExit(
            "leftover admission correctness oracle must call AdmitFileTransfer"
        )
    if oracle_covers_sibling_readers(text, [{
            "path": "internal/state/network_peer_scoped_admission.go",
            "functions": ["AdmitScopedPeerSet"],
    }]):
        raise SystemExit(
            "leftover admission correctness oracle must call AdmitScopedPeerSet"
        )
    lowered = text.lower()
    if "leftover" not in lowered or "owned" not in lowered:
        raise SystemExit(
            "leftover admission correctness oracle must cover leftover owned create-time names"
        )
    if "never-renamed" not in lowered and "never renamed" not in lowered:
        raise SystemExit(
            "leftover admission correctness oracle must keep never-renamed admission"
        )
    if "historical" not in lowered and "completed rename" not in lowered:
        raise SystemExit(
            "leftover admission correctness oracle must keep completed-rename admission of the current name"
        )
    if ("without a create original" not in lowered
            and "no create original" not in lowered
            and "RegisterOwnedBox" not in text):
        raise SystemExit(
            "leftover admission correctness oracle must keep legacy admission without a create original"
        )
    if "non-UUID" not in text and "non-uuid" not in lowered and "fixed-box-uuid" not in text:
        raise SystemExit(
            "leftover admission correctness oracle must keep existing non-UUID Admit fixtures"
        )
    if oracle_covers_sibling_readers(text, [{
            "path": "internal/state/lifecycle_recovery_pin.go",
            "functions": ["readLifecycleRecoveryPin"],
    }]):
        raise SystemExit(
            "leftover admission correctness oracle must call readLifecycleRecoveryPin"
        )


def leftover_occupancy_fact(*parts):
    blob = " ".join(str(part or "") for part in parts).lower()
    return leftover_rename_fact(*parts) and (
        "occupancy" in blob or "rename-target" in blob or "rename target" in blob
        or "leftoverenametargetoccupied" in blob.replace("_", "")
    )


OCCUPANCY_EXECUTED_KEYS = (
    "create_occupancy_executed",
    "rename_occupancy_executed",
    "never_renamed_occupancy_executed",
    "historical_occupancy_executed",
)


def occupancy_execution_complete(payload):
    payload = payload or {}
    return all(payload.get(key) is True for key in OCCUPANCY_EXECUTED_KEYS)


def require_leftover_occupancy_oracle(contract, dry=None):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "correctness":
        return
    paths = [str(path) for path in contract.get("allowed_paths") or []]
    text = contract_check_source_text(contract)
    blob = " ".join([
        str(contract.get("title") or ""),
        str(contract.get("workload") or ""),
        str(contract.get("repaired_behavior") or ""),
        " ".join(str(item) for item in contract.get("correctness") or []),
        text,
    ])
    occupancy_paths = any(path.endswith((
        "store.go",
        "environment_images.go",
    )) for path in paths)
    if not leftover_occupancy_fact(blob) and not (
            leftover_rename_fact(blob) and occupancy_paths
            and "leftoverRenameTargetOccupied" in blob):
        return
    if oracle_covers_sibling_readers(text, [{
            "path": "internal/state/environment_images.go",
            "functions": ["leftoverRenameTargetOccupied"],
    }]):
        raise SystemExit(
            "leftover occupancy correctness oracle must call leftoverRenameTargetOccupied"
        )
    if not occupancy_execution_complete(dry):
        raise SystemExit(
            "leftover occupancy correctness oracle must execute create, rename, never-renamed and historical occupancy checks"
        )


def require_issues_surrounding_oracle(contract):
    if (contract or {}).get("evaluator") != "frozen-check":
        return
    if contract.get("decision") != "performance":
        return
    if not contract_needs_unfiltered_issues(contract):
        return
    oracle = ((contract.get("check") or {}).get("workload_oracle")
              or (contract.get("check") or {}).get("workload_oracle_path") or "")
    text = read_text_if_file(oracle)
    if not oracle_covers_history(text):
        raise SystemExit(
            "performance workload oracle must cover History sample rows when the timed path is an unfiltered issues read"
        )
    if not oracle_covers_issues_network_diagnosis(text):
        raise SystemExit(
            "performance workload oracle must cover issues network diagnosis when the timed path is an unfiltered issues read"
        )


def require_oracle_execution_evidence(contract, workload):
    if (contract or {}).get("decision") != "performance":
        return workload
    if not isinstance(workload, dict) or workload.get("correct") is not True:
        return workload
    missing = []
    if contract_changes_state_reads(contract) and workload.get("query_only_ok") is not True:
        missing.append("query_only_ok")
    if contract_needs_unfiltered_issues(contract) and workload.get("unfiltered_ok") is not True:
        missing.append("unfiltered_ok")
    if contract_needs_unfiltered_issues(contract) and workload.get("history_ok") is not True:
        missing.append("history_ok")
    if contract_needs_unfiltered_issues(contract) and workload.get("network_ok") is not True:
        missing.append("network_ok")
    if not missing:
        return workload
    failed = dict(workload)
    failed["correct"] = False
    failed["failure_kind"] = "oracle"
    failed["failure_excerpt"] = (
        "workload oracle did not record executed surrounding checks: " + ", ".join(missing)
    )
    return failed


def allowed_go_packages(contract):
    packages = []
    for path in (contract or {}).get("allowed_paths") or []:
        text = str(path)
        if text.endswith(".go"):
            packages.append("./" + str(Path(text).parent))
    return sorted(set(packages))


def run_surrounding_package_tests(worktree, contract, timeout):
    packages = allowed_go_packages(contract)
    if not packages:
        return {"correct": True, "surrounding_ok": True, "packages": [], "exit": 0}
    proc = run_bounded(
        ["go", "test", "-json", "-count=1", *packages, "-timeout", f"{STATE_TEST_TIMEOUT}s"],
        cwd=worktree, env=dict(os.environ, CGO_ENABLED="1", GOFLAGS=""),
        timeout=timeout if timeout is not None else STATE_TEST_TIMEOUT,
    )
    # A package can exit zero with no tests, or with every test skipped.
    completed, exercised = set(), set()
    failed_test = False
    excerpt = ""
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or not event.get("Package"):
            continue
        if event.get("Action") == "pass":
            target = exercised if event.get("Test") else completed
            target.add(event["Package"])
        elif event.get("Action") == "fail" and event.get("Test"):
            failed_test = True
            excerpt = excerpt or "failed: " + event["Test"]
    complete = len(completed) == len(packages) and completed == exercised
    ok = proc.returncode == 0 and complete and not failed_test
    if proc.returncode == 0 and not complete:
        excerpt = "missing passing tests for one or more packages"
    return {
        "correct": ok,
        "surrounding_ok": ok,
        "packages": packages,
        "exit": proc.returncode,
        "stdout_tail": (proc.stdout or "")[-4000:],
        "stderr_tail": (proc.stderr or "")[-4000:],
        "failure_kind": None if ok else ("oracle" if failed_test else "harness"),
        "failure_excerpt": excerpt or ((proc.stdout or proc.stderr or "")[-400:]),
    }


def surrounding_evidence_complete(contract, report):
    if (contract or {}).get("decision") == "correctness":
        packages = allowed_go_packages(contract)
        if report.get("correct") is True and (
                report.get("surrounding_ok") is not True or report.get("surrounding_skipped")
                or report.get("surrounding_packages") != packages
                or type(report.get("surrounding_exit")) is not int
                or report["surrounding_exit"] != 0):
            return False, "correctness evidence requires surrounding package tests of the changed files"
        return True, ""
    if (contract or {}).get("decision") != "performance":
        return True, ""
    if report.get("correct") is not True:
        return True, ""
    if contract_changes_state_reads(contract) and report.get("query_only_ok") is not True:
        return False, "performance evidence requires executed query-only diagnostic snapshot reads"
    if contract_needs_unfiltered_issues(contract) and report.get("unfiltered_ok") is not True:
        return False, "performance evidence requires executed unfiltered issues checks"
    if contract_needs_unfiltered_issues(contract) and report.get("history_ok") is not True:
        return False, "performance evidence requires executed History sample checks"
    if contract_needs_unfiltered_issues(contract) and report.get("network_ok") is not True:
        return False, "performance evidence requires executed issues network diagnosis checks"
    return True, ""


def copy_surrounding_evidence(payload, workload):
    if not isinstance(workload, dict):
        return payload
    if "query_only_ok" in workload:
        payload["query_only_ok"] = workload.get("query_only_ok") is True
    if "unfiltered_ok" in workload:
        payload["unfiltered_ok"] = workload.get("unfiltered_ok") is True
    if "history_ok" in workload:
        payload["history_ok"] = workload.get("history_ok") is True
    if "network_ok" in workload:
        payload["network_ok"] = workload.get("network_ok") is True
    return payload


def workload_oracle_digest(path):
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise SystemExit("workload oracle source is not a file")
    return hashlib.sha256(source.read_bytes()).hexdigest()


def run_workload_oracle_path(path, check, worktree, timeout):
    env = frozen_env(check)
    env["DUODISCOVER_WORKTREE"] = str(worktree)
    try:
        proc = run_bounded(
            [sys.executable, str(path)], cwd=worktree,
            env=env, timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SystemExit("workload oracle timed out") from exc
    payload = evaluation_object(proc)
    payload["exit"] = proc.returncode
    if proc.returncode != 0 and payload.get("correct") is True:
        payload["correct"] = False
    if payload.get("correct") is not True and not payload.get("failure_kind"):
        payload["failure_kind"] = "harness"
    return attach_check_output(payload, proc.stdout, proc.stderr)


def run_workload_oracle(record, worktree, timeout):
    contract = frozen_contract(record)
    check = contract["check"]
    frozen = Path(check.get("workload_oracle_path") or "")
    digest = check.get("workload_oracle_digest")
    if not frozen.is_file() or hashlib.sha256(frozen.read_bytes()).hexdigest() != digest:
        raise SystemExit("frozen workload oracle digest changed")
    return run_workload_oracle_path(frozen, check, worktree, timeout)


def failure_excerpt(text):
    lines = [line.rstrip() for line in (text or "").splitlines() if FAIL_LINE.search(line)]
    if lines:
        return "\n".join(lines[:12])[:1500]
    stripped = (text or "").strip()
    return stripped[:1500]


def attach_check_output(payload, stdout, stderr):
    text = (stdout or "") + (("\n" + stderr) if stderr else "")
    if stdout:
        payload["stdout_head"] = stdout[:1500]
        if not payload.get("stdout_tail"):
            payload["stdout_tail"] = stdout[-1500:]
    if stderr:
        payload["stderr_tail"] = stderr[-1500:]
    if payload.get("correct") is not True:
        excerpt = payload.get("failure_excerpt") or payload.get("stdout_tail") or ""
        extracted = failure_excerpt(text)
        if extracted and (not excerpt or excerpt == payload.get("stdout_tail")):
            payload["failure_excerpt"] = extracted
        elif payload.get("stdout_tail") and not payload.get("failure_excerpt"):
            payload["failure_excerpt"] = failure_excerpt(payload.get("stdout_tail"))
    return payload


def contract_check_digest(contract):
    check = contract.get("check") or {}
    if check.get("kind") == "python":
        source = Path(check.get("source") or "").expanduser().resolve()
        if not source.is_file():
            raise SystemExit("frozen check source is not a file")
        return hashlib.sha256(source.read_bytes()).hexdigest()
    repeats = int(check.get("repeats") or contract.get("budget", {}).get("noise_repeats") or 1)
    return hashlib.sha256(
        json.dumps({
            "package": check.get("package"),
            "run": check.get("run", ""),
            "metric_key": check.get("metric_key"),
            "metric_selector": check.get("metric_selector"),
            "metric_unit": check.get("metric_unit"),
            "oracle_fail": check.get("oracle_fail"),
            "env": check.get("env") or {},
            "repeats": repeats,
        }, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def has_repaired_behavior(contract):
    value = contract.get("repaired_behavior")
    return isinstance(value, str) and bool(value.strip())


def require_baseline_dry_run(record, contract):
    validate_repair_group(contract)
    validate_scope(contract)
    scope = contract.get("repair_scope")
    receipt = scope_receipt(record)
    if scope or receipt:
        if not scope or not receipt or receipt["scope_digest"] != scope_hash(scope):
            raise SystemExit("repair_scope changed since dry-run")
        population = scope_population(record["baseline"], scope["selector"])
        if scope_hash(population) != receipt["population_digest"]:
            raise SystemExit("repair population changed since dry-run")
    if (record.get("baseline_dry_run") or {}).get("repair_group") != contract.get("repair_group"):
        raise SystemExit("repair_group changed since dry-run; repeat the baseline check")
    if contract.get("evaluator") != "frozen-check":
        return
    dry = record.get("baseline_dry_run") or {}
    if dry.get("digest") != contract_check_digest(contract):
        raise SystemExit("dry-run the discovered check on the baseline before freeze")
    if not has_repaired_behavior(contract):
        raise SystemExit("frozen-check needs the repaired behavior the check will accept")
    if contract.get("decision") == "correctness":
        if dry.get("correct") is not False or dry.get("failure_kind") != "oracle":
            raise SystemExit("correctness freeze requires a baseline dry-run that fails with the intended oracle")
        require_lineage_correctness_oracle(contract)
        require_recovery_ownership_oracle(contract)
        require_create_pin_repair_oracle(contract)
        require_leftover_admission_oracle(contract)
        require_leftover_occupancy_oracle(contract, dry)
        return
    if contract.get("decision") != "performance":
        return
    check = contract.get("check") or {}
    if dry.get("guard_limits_pct", {}) != contract.get("guard_limits_pct", {}):
        raise SystemExit("dry-run the frozen workload guard limits again")
    if dry.get("workload_ok") is not True:
        raise SystemExit("performance dry-run must pass the workload oracle on the baseline")
    if dry.get("workload_oracle_digest") != workload_oracle_digest(check.get("workload_oracle") or ""):
        raise SystemExit("dry-run the discovered workload oracle on the baseline before freeze")
    require_query_only_oracle(contract)
    require_orphan_oracle(contract)
    require_issues_surrounding_oracle(contract)
    if contract_changes_state_reads(contract) and dry.get("query_only_ok") is not True:
        raise SystemExit("performance dry-run must record executed query-only diagnostic snapshot reads")
    if contract_needs_unfiltered_issues(contract) and dry.get("unfiltered_ok") is not True:
        raise SystemExit("performance dry-run must record executed unfiltered issues checks")
    if contract_needs_unfiltered_issues(contract) and dry.get("history_ok") is not True:
        raise SystemExit("performance dry-run must record executed History sample checks")
    if contract_needs_unfiltered_issues(contract) and dry.get("network_ok") is not True:
        raise SystemExit("performance dry-run must record executed issues network diagnosis checks")
    repeats = int(check.get("repeats") or contract.get("budget", {}).get("noise_repeats") or 1)
    if int(dry.get("repeats") or 0) != repeats:
        raise SystemExit("dry-run repeats must match the frozen performance check")


def run_python_check_once(path, check, worktree, timeout):
    if timeout <= 0:
        raise SystemExit("wall clock budget exhausted")
    env = frozen_env(check)
    env["DUODISCOVER_WORKTREE"] = str(worktree)
    try:
        proc = run_bounded(
            [sys.executable, str(path)], cwd=worktree,
            env=env, timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SystemExit("evaluation timed out") from exc
    payload = evaluation_object(proc)
    payload["exit"] = proc.returncode
    if proc.returncode != 0 and payload.get("correct") is True:
        payload["correct"] = False
    if payload.get("correct") is not True and not payload.get("failure_kind"):
        payload["failure_kind"] = "harness"
    payload = attach_check_output(payload, proc.stdout, proc.stderr)
    return classify_python_check_failure(payload)


def classify_python_check_failure(payload):
    if payload.get("correct") is True:
        return payload
    text = " ".join(str(payload.get(key) or "") for key in (
        "stdout_head", "stdout_tail", "stderr_tail", "failure_excerpt", "error", "reason"))
    lowered = text.lower()
    if (go_setup_failure(lowered) or "build failed" in lowered
            or "cannot find package" in lowered or "no tests to run" in lowered
            or "[no tests to run]" in lowered):
        payload["failure_kind"] = "harness"
        payload["reason"] = payload.get("reason") or "python frozen-check harness failure"
    return payload


def run_check_payload(check, decision, worktree, timeout, frozen=False):
    deadline = time.monotonic() + timeout
    if check["kind"] == "python":
        path = Path(check.get("frozen_path") if frozen else check.get("source") or "")
        if frozen:
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != check["digest"]:
                raise SystemExit("frozen check digest changed")
        elif not path.is_file():
            raise SystemExit("frozen check source is not a file")
        repeats = 1
        if decision == "performance":
            repeats = int(check.get("repeats") or 1)
        samples = []
        last = None
        for _ in range(max(repeats, 1)):
            payload = run_python_check_once(path, check, worktree, deadline - time.monotonic())
            last = payload
            if payload.get("correct") is not True:
                return payload
            samples.extend(payload.get("samples_ns") or [])
        last = dict(last or {})
        if decision == "performance":
            last["samples_ns"] = samples
        return last
    cmd = ["go", "test", "-count=1", "-v", check["package"], "-timeout", "180s"]
    if check.get("run"):
        cmd.extend(["-run", check["run"]])
    repeats = int(check.get("repeats") or 1)
    performance = decision == "performance"
    samples = []
    last = None
    env = frozen_env(check)
    for _ in range(max(repeats, 1)):
        proc = run_timed(cmd, worktree, deadline - time.monotonic(), env=env)
        last = proc
        text = proc.stdout + proc.stderr
        unmatched = "no tests to run" in text or "[no tests to run]" in text
        skipped = bool(SKIP_RE.search(text))
        metric = None
        if performance:
            metric = parse_metric(
                text, check.get("metric_key") or "", check["metric_unit"],
                check.get("metric_selector"),
            )
        if unmatched or skipped or proc.returncode not in (0, 1):
            return attach_check_output({
                "correct": False,
                "failure_kind": "harness",
                "exit": proc.returncode,
                "samples_ns": [],
                "reason": (
                    "skipped test" if skipped else
                    "unmatched test" if unmatched else
                    "go test harness failure"
                ),
            }, proc.stdout, proc.stderr)
        if proc.returncode != 0:
            kind = classify_go_failure(text, proc.returncode, check)
            return attach_check_output({
                "correct": False,
                "failure_kind": kind,
                "exit": proc.returncode,
                "samples_ns": samples,
            }, proc.stdout, proc.stderr)
        if performance and metric is None:
            return attach_check_output({
                "correct": False,
                "failure_kind": "harness",
                "exit": proc.returncode,
                "samples_ns": [],
                "reason": "missing or ambiguous operation metric; whole-command wall time is not a score",
            }, proc.stdout, proc.stderr)
        if metric is not None:
            samples.append(metric)
    return attach_check_output({
        "correct": True,
        "failure_kind": None,
        "exit": last.returncode if last else 1,
        "samples_ns": samples,
    }, last.stdout if last else "", last.stderr if last else "")


def run_frozen_check(record, worktree, timeout):
    contract = frozen_contract(record)
    return run_check_payload(
        contract["check"], contract.get("decision"), worktree, timeout, frozen=True,
    )


def cmd_dry_run(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        if record.get("contract"):
            raise SystemExit("cannot dry-run after the true evaluation is frozen")
        opportunity = require_discover_complete(record)
        contract = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        require_matching_family(opportunity, contract)
        validate_contract(contract)
        if contract.get("evaluator") != "frozen-check":
            raise SystemExit("dry-run requires a frozen-check contract")
        require_query_only_oracle(contract)
        require_orphan_oracle(contract)
        require_issues_surrounding_oracle(contract)
        baseline = resolve_commit(record["baseline"])
        worktree = Path(tempfile.mkdtemp(prefix="dd-dry-"))
        check = dict(contract["check"])
        if contract.get("decision") == "performance":
            check["repeats"] = int(check.get("repeats") or contract["budget"]["noise_repeats"])
            contract["check"]["repeats"] = check["repeats"]
        workload = None
        try:
            subprocess.check_call(
                ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), baseline],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            clean_worktree(worktree)
            timeout = stage_timeout(record, contract)
            payload = run_check_payload(
                check, contract.get("decision"), worktree, timeout, frozen=False,
            )
            if contract.get("decision") == "performance":
                oracle = Path(check.get("workload_oracle") or "").expanduser().resolve()
                workload = require_oracle_execution_evidence(
                    contract, run_workload_oracle_path(oracle, check, worktree, stage_timeout(record, contract)),
                )
                payload = copy_surrounding_evidence(payload, workload)
                if workload.get("correct") is not True:
                    payload["correct"] = False
                    payload["failure_kind"] = workload.get("failure_kind") or "oracle"
                    payload["failure_excerpt"] = (
                        workload.get("failure_excerpt") or workload.get("stdout_tail")
                        or payload.get("failure_excerpt")
                    )
        finally:
            subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shutil.rmtree(worktree, ignore_errors=True)
        check_repair_cases(contract, payload, "baseline")
        coverage = None
        if contract.get("repair_scope"):
            coverage = scope_baseline(contract, baseline, payload)
            prior = [item["round"] for item in recent_lessons()
                     if item.get("scope_selector") == coverage["selector"]]
            if coverage["selector"] == "mcp-results":
                # A new worker may have no access to local handoffs.
                changes = git("log", "-2", "--first-parent", "--format=%H", baseline, "--", MCP_PROSE)
                coverage["recent_prose_commits"] = changes.splitlines()
            if prior or len(coverage.get("recent_prose_commits", [])) >= 2:
                coverage["related_rounds"] = prior
                revisit = contract["repair_scope"].get("revisit_reason")
                if not isinstance(revisit, str) or not revisit.strip():
                    raise SystemExit("related repair scope already seen: give repair_scope.revisit_reason")
        digest = contract_check_digest(contract)
        record["baseline_dry_run"] = {
            **({"coverage": coverage} if coverage else {}),
            **({"repair_group": contract["repair_group"], "case_results": payload.get("case_results"),
                "case_reason": payload.get("reason")} if contract.get("repair_group") else {}),
            "digest": digest,
            "correct": payload.get("correct") is True,
            "failure_kind": payload.get("failure_kind"),
            "failure_excerpt": payload.get("failure_excerpt") or payload.get("reason") or payload.get("error"),
            "exit": payload.get("exit"),
        }
        for key in OCCUPANCY_EXECUTED_KEYS:
            if key in payload:
                record["baseline_dry_run"][key] = payload.get(key) is True
        if contract.get("decision") == "performance":
            record["baseline_dry_run"]["repeats"] = int(check.get("repeats") or 1)
            if workload and workload.get("correct") is True:
                guard_medians(contract, workload)
                record["baseline_dry_run"]["guard_limits_pct"] = contract.get("guard_limits_pct", {})
            record["baseline_dry_run"]["workload_ok"] = bool(workload and workload.get("correct") is True)
            if workload and "query_only_ok" in workload:
                record["baseline_dry_run"]["query_only_ok"] = workload.get("query_only_ok") is True
            if workload and "unfiltered_ok" in workload:
                record["baseline_dry_run"]["unfiltered_ok"] = workload.get("unfiltered_ok") is True
            if workload and "history_ok" in workload:
                record["baseline_dry_run"]["history_ok"] = workload.get("history_ok") is True
            if workload and "network_ok" in workload:
                record["baseline_dry_run"]["network_ok"] = workload.get("network_ok") is True
            record["baseline_dry_run"]["workload_oracle_digest"] = workload_oracle_digest(
                check.get("workload_oracle") or "")
        if coverage:
            record["baseline_dry_run"]["scope_results"] = payload["scope_results"]
        save_record(record)
        result = dict(record["baseline_dry_run"])
        result.pop("scope_results", None)
        result["status"] = "DRY_RUN"
        if not has_repaired_behavior(contract):
            result["freeze_blockers"] = ["repaired_behavior"]
            result["next_action"] = "Describe the accepted behavior before freeze. Reuse this dry-run if only that description changes."
        print(json.dumps(result, indent=2))
        return 0


def cmd_evaluate(args):
    patch_bytes = b""
    if args.patch:
        patch_path = Path(args.patch).expanduser().resolve()
        patch_bytes = patch_path.read_bytes() if patch_path.is_file() else b""
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        contract = frozen_contract(record)
        if contract.get("evaluator") != "frozen-check":
            raise SystemExit("evaluate requires a frozen-check contract")
        ok, reason = budget_remaining(record, {"budget": contract["budget"]}, final_retest=args.final_retest)
        if not ok:
            record.setdefault("attempts", []).append({"status": "REFUSED", "reason": reason})
            save_record(record)
            raise SystemExit(reason)
        if (contract.get("decision") == "correctness" and args.side == "baseline"
                and not args.final_retest
                and any(item.get("role") == "baseline" for item in record.get("evaluations") or [])):
            reason = "correctness screening already measured the baseline"
            record.setdefault("attempts", []).append({"status": "REFUSED", "reason": reason})
            save_record(record)
            raise SystemExit(reason)
        baseline = resolve_commit(record["baseline"])
        inspect = None
        candidate_id = "baseline"
        if args.side == "candidate":
            inspect = inspect_candidate(baseline, patch_bytes, contract)
            if inspect["status"] != "ACCEPTED":
                print(json.dumps(inspect, indent=2))
                return 2
            candidate_id = inspect["patch_digest"]
            refuse_climbed_confirmation(record, candidate_id)
            record.setdefault("candidate_paths", {})[candidate_id] = list(inspect.get("paths") or [])
        worktree = Path(tempfile.mkdtemp(prefix="dd-eval-"))
        try:
            subprocess.check_call(
                ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), baseline],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            clean_worktree(worktree)
            if args.side == "candidate":
                apply = apply_frozen_patch(worktree, patch_bytes)
                if apply.returncode:
                    print(json.dumps({"status": "REFUSED", "reason": "patch did not apply", "stderr": apply.stderr}, indent=2))
                    return 2
                applied_ok, applied_reason = applied_delta_ok(worktree, baseline, set(contract["allowed_paths"]))
                if not applied_ok:
                    print(json.dumps({"status": "REFUSED", "reason": applied_reason}, indent=2))
                    return 2
            oracle_ok, oracle_path = oracle_unchanged(worktree, contract)
            if not oracle_ok:
                print(json.dumps({"status": "REFUSED", "reason": "protected oracle file changed", "path": oracle_path}, indent=2))
                return 2
            consume_eval(record, {"budget": contract["budget"]}, final_retest=args.final_retest)
            timeout = stage_timeout(record, contract)
            started = time.monotonic_ns()
            payload = run_frozen_check(record, worktree, timeout)
            check_repair_cases(contract, payload, args.side)
            scope_result = check_scope_results(record, payload, args.side)
            if contract.get("decision") == "correctness" and payload.get("correct") is True:
                try:
                    surrounding = run_surrounding_package_tests(worktree, contract, stage_timeout(record, contract))
                except subprocess.TimeoutExpired:
                    raise SystemExit("surrounding package tests timed out") from None
                payload["surrounding_exit"] = surrounding.get("exit")
                payload["surrounding_ok"] = surrounding.get("surrounding_ok") is True
                payload["surrounding_packages"] = surrounding.get("packages") or []
                if surrounding.get("skipped") is True:
                    payload["surrounding_skipped"] = True
                if surrounding.get("correct") is not True:
                    payload["correct"] = False
                    payload["failure_kind"] = surrounding.get("failure_kind") or "oracle"
                    payload["stdout_tail"] = surrounding.get("stdout_tail") or payload.get("stdout_tail")
                    payload["stderr_tail"] = surrounding.get("stderr_tail") or payload.get("stderr_tail")
                    payload["failure_excerpt"] = (
                        surrounding.get("failure_excerpt") or surrounding.get("stdout_tail")
                        or payload.get("failure_excerpt")
                    )
            if payload.get("correct") is True and (contract.get("check") or {}).get("workload_oracle_path"):
                workload = require_oracle_execution_evidence(
                    contract, run_workload_oracle(record, worktree, stage_timeout(record, contract)),
                )
                payload = copy_surrounding_evidence(payload, workload)
                if workload.get("correct") is not True:
                    payload["correct"] = False
                    payload["failure_kind"] = workload.get("failure_kind") or "oracle"
                    payload["workload_ok"] = False
                    payload["samples_ns"] = []
                    payload["stdout_tail"] = workload.get("stdout_tail") or payload.get("stdout_tail")
                    payload["failure_excerpt"] = (
                        workload.get("failure_excerpt") or workload.get("stdout_tail")
                        or payload.get("failure_excerpt")
                    )
                else:
                    payload["workload_ok"] = True
                    payload["guard_medians_ns"] = guard_medians(contract, workload)
            samples = payload.get("samples_ns")
            correct = payload.get("correct") is True
            if contract.get("decision") == "performance":
                if correct and not usable_samples(samples):
                    print(json.dumps({"status": "INVALID_EVIDENCE", "reason": "unusable timings"}, indent=2))
                    return 2
                if usable_samples(samples):
                    samples = [int(value) for value in samples]
                    median, min_ns, max_ns = recompute_stats({"samples_ns": samples})
                else:
                    samples = []
                    median = min_ns = max_ns = None
            else:
                samples = samples if usable_samples(samples) else []
                median = min_ns = max_ns = None
            role = {
                ("baseline", False): "baseline",
                ("candidate", False): "candidate",
                ("baseline", True): "final-baseline",
                ("candidate", True): "final-candidate",
            }[(args.side, bool(args.final_retest))]
            report = {
                "role": role,
                "candidate_id": candidate_id,
                "round_key": record["round_key"],
                "baseline": record["baseline"],
                "harness_digest": record["harness_digest"],
                "workload": record["workload"],
                "evaluator": "frozen-check",
                "decision": contract.get("decision"),
                "check_digest": record.get("check_digest"),
                "correct": payload.get("correct") is True,
                "failure_kind": payload.get("failure_kind"),
                "exit": payload.get("exit"),
                "samples_ns": samples,
                "median_ns": median,
                "min_ns": min_ns,
                "max_ns": max_ns,
                "tests_ok": payload.get("correct") is True,
                "authoritative": True,
            }
            if scope_result:
                report["scope_result_digest"] = scope_result
            if contract.get("repair_group"):
                report["case_results"] = payload.get("case_results")
            if payload.get("guard_medians_ns"):
                report["guard_medians_ns"] = payload["guard_medians_ns"]
            if "workload_ok" in payload:
                report["workload_ok"] = payload.get("workload_ok") is True
            if "query_only_ok" in payload:
                report["query_only_ok"] = payload.get("query_only_ok") is True
            if "unfiltered_ok" in payload:
                report["unfiltered_ok"] = payload.get("unfiltered_ok") is True
            if "history_ok" in payload:
                report["history_ok"] = payload.get("history_ok") is True
            if "network_ok" in payload:
                report["network_ok"] = payload.get("network_ok") is True
            if "surrounding_ok" in payload:
                report["surrounding_exit"] = payload.get("surrounding_exit")
                report["surrounding_ok"] = payload.get("surrounding_ok") is True
            if "surrounding_packages" in payload:
                report["surrounding_packages"] = payload.get("surrounding_packages")
            if payload.get("surrounding_skipped") is True:
                report["surrounding_skipped"] = True
            for key in OCCUPANCY_EXECUTED_KEYS:
                if key in payload:
                    report[key] = payload.get(key) is True
            for key in ("stdout_head", "stdout_tail", "stderr_tail", "failure_excerpt", "reason", "error"):
                if payload.get(key):
                    report[key] = payload[key]
            report["report_digest"] = report_digest(report)
            stored = {
                "role": role, "candidate_id": candidate_id, "median_ns": median,
                "min_ns": min_ns, "max_ns": max_ns,
                "samples_ns": samples, "correct": report["correct"],
                "report_digest": report["report_digest"],
            }
            if "workload_ok" in report:
                stored["workload_ok"] = report["workload_ok"]
            if "query_only_ok" in report:
                stored["query_only_ok"] = report["query_only_ok"]
            if "unfiltered_ok" in report:
                stored["unfiltered_ok"] = report["unfiltered_ok"]
            if "history_ok" in report:
                stored["history_ok"] = report["history_ok"]
            if "network_ok" in report:
                stored["network_ok"] = report["network_ok"]
            if "surrounding_ok" in report:
                for key in ("surrounding_ok", "surrounding_packages", "surrounding_exit", "surrounding_skipped"):
                    if key in report:
                        stored[key] = report[key]
            for key in OCCUPANCY_EXECUTED_KEYS:
                if key in report:
                    stored[key] = report[key]
            record.setdefault("evaluations", []).append(stored)
            record.setdefault("evaluation_reports", []).append(report)
            if args.side == "candidate":
                clear_success(record)
            if contract.get("decision") == "performance":
                freeze_noise(record)
            note_true_evaluation(record, time.monotonic_ns() - started,
                                 usable=report.get("correct") is True and report.get("failure_kind") != "harness")
            if report.get("failure_kind") == "harness":
                record["true_evals_used"] = max(int(record.get("true_evals_used", 1)) - 1, 0)
            save_record(record)
            print(json.dumps(report, indent=2))
            return 0 if report["correct"] or contract.get("decision") == "correctness" else 1
        finally:
            subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shutil.rmtree(worktree, ignore_errors=True)


def cmd_slow_loop(args):
    patch_path = Path(args.patch).expanduser().resolve()
    patch_bytes = patch_path.read_bytes() if patch_path.is_file() else b""
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        task = require_sqlite_task(record)
        if args.candidate_baseline and resolve_commit(args.candidate_baseline) != resolve_commit(record["baseline"]):
            print(json.dumps({"status": "REFUSED", "reason": "candidate baseline does not match the round"}, indent=2))
            return 2
        baseline = resolve_commit(record["baseline"])
        inspect = inspect_patch_bytes(baseline, patch_bytes, set(task["allowed_paths"]))
        if inspect["status"] != "ACCEPTED":
            print(json.dumps(inspect, indent=2))
            return 2
        refuse_climbed_confirmation(record, inspect["patch_digest"])
        worktree = Path(args.worktree).expanduser().resolve()
        if worktree.exists():
            raise SystemExit("worktree already exists")
        subprocess.check_call(
            ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), baseline],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            clean_worktree(worktree)
            apply = apply_frozen_patch(worktree, patch_bytes)
            if apply.returncode:
                print(json.dumps({"status": "REFUSED", "reason": "patch did not apply", "stderr": apply.stderr}, indent=2))
                return 2
            applied_ok, applied_reason = applied_delta_ok(worktree, baseline, set(task["allowed_paths"]))
            if not applied_ok:
                print(json.dumps({"status": "REFUSED", "reason": applied_reason}, indent=2))
                return 2
            consume_eval(record, task, final_retest=args.final_retest)
            timeout = remaining_seconds(record, task)
            started = time.monotonic_ns()
            tests = run_timed(
                ["go", "test", "-count=1", "./internal/state",
                 "-timeout", f"{STATE_TEST_TIMEOUT}s"],
                worktree, timeout,
            )
            measure_src = worktree / "dd_ledger_measure.go"
            shutil.copy(MEASURE_GO, measure_src)
            measured_proc = run_timed(
                ["go", "run", "./dd_ledger_measure.go", "--boxes", str(int(task["budget"]["boxes"])),
                 "--repeats", str(int(task["budget"]["noise_repeats"])), "--check-name-tamper"],
                worktree, remaining_seconds(record, task),
            )
            measured = evaluation_object(measured_proc)
            role = "final-candidate" if args.final_retest else "candidate"
            bind_report(measured, record, task, role, inspect["patch_digest"],
                        tests.returncode == 0, measured_proc.returncode == 0)
            measured["report_digest"] = report_digest(measured)
            ok = tests.returncode == 0 and measured_proc.returncode == 0 and measured.get("correct")
            record.setdefault("evaluations", []).append({
                "role": role, "candidate_id": inspect["patch_digest"],
                "median_ns": measured.get("median_ns"), "samples_ns": measured.get("samples_ns"),
                "correct": bool(ok), "report_digest": measured["report_digest"],
            })
            record.setdefault("evaluation_reports", []).append(measured)
            note_true_evaluation(record, time.monotonic_ns() - started,
                                 usable=bool(ok))
            if not ok:
                record_attempt(record, {"status": "FAILED", "role": role, "candidate_id": inspect["patch_digest"]})
            else:
                save_record(record)
            print(json.dumps({
                "status": "MEASURED" if ok else "FAIL_CORRECTNESS",
                "changed": inspect["paths"],
                "test_exit": tests.returncode,
                "measurement": measured,
                "stdout_tail": tests.stdout[-2000:],
                "stderr_tail": tests.stderr[-2000:],
            }, indent=2))
            return 0 if ok else 1
        except SystemExit as exc:
            record_attempt(record, {"status": "ABORTED", "reason": str(exc)})
            raise
        finally:
            if not args.keep_worktree:
                subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cmd_open_retest(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        frozen_contract(record)
        if record.get("phase") != "SCREEN":
            raise SystemExit("final retest can open only after screening")
        if not record.get("nominated_diff"):
            raise SystemExit("final retest requires a nominated diff")
        record["phase"] = "FINAL_RETEST"
        clear_success(record)
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0


def cmd_register_yardstick(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        contract = frozen_contract(record)
        if contract.get("expensive_evaluation") is not True:
            raise SystemExit("register a yardstick only when the true evaluation is expensive")
        source = Path(args.script).expanduser().resolve()
        if not source.is_file():
            raise SystemExit("yardstick script is not a file")
        direction = args.score_direction or "higher-is-better"
        if direction not in SCORE_DIRECTIONS:
            raise SystemExit("yardstick score direction must be higher-is-better or lower-is-better")
        kind = (args.kind or args.target).strip()
        if not kind:
            raise SystemExit("yardstick needs a kind or target")
        dest_dir = STATE_DIR / record["round_key"]
        dest_dir.mkdir(parents=True, exist_ok=True)
        frozen = dest_dir / "yardstick.py"
        script_bytes = source.read_bytes()
        digest = hashlib.sha256(script_bytes).hexdigest()
        previous = record.get("yardstick") or {}
        if previous.get("switch_kind"):
            if digest == previous.get("invalidated_digest"):
                raise SystemExit("significantly negative fidelity needs a different yardstick")
            if kind == previous.get("invalidated_kind"):
                raise SystemExit("significantly negative fidelity needs a different yardstick kind")
        frozen.write_bytes(script_bytes)
        archive_measurement_cost(record, proxy_only=True)
        record.pop("last_fidelity", None)
        record.pop("cost_ratio", None)
        record["yardstick"] = {
            "target": args.target,
            "kind": kind,
            "digest": digest,
            "frozen_path": str(frozen),
            "status": "untested",
            "score_direction": direction,
            "scores": {},
            "snapshot": record["baseline"],
        }
        if previous.get("do_not_confirm"):
            record["yardstick"]["do_not_confirm"] = list(previous["do_not_confirm"])
        record["search_mode"] = "dual"
        save_record(record)
        print(json.dumps(record["yardstick"], indent=2))
        return 0


def reject_yardstick(record, candidate_id, reason, **details):
    yard = record["yardstick"]
    yard.pop("last_elapsed_ns", None)
    yard.pop("cost_ratio", None)
    record.pop("cost_ratio", None)
    record.pop("last_fidelity", None)
    yard.setdefault("scores", {}).pop(candidate_id, None)
    if yard.get("status") in {"validated", "recheck"}:
        yard["status"] = "recheck"
    yard["failed_streak"] = yard.get("failed_streak", 0) + 1
    save_record(record)
    print(json.dumps(dict(status="INVALID_EVIDENCE", reason=reason, yardstick_status=yard.get("status"),
                          failed_streak=yard["failed_streak"], **details), indent=2))
    return 2


def cmd_yardstick(args):
    patch_bytes = b""
    if args.patch:
        patch_path = Path(args.patch).expanduser().resolve()
        patch_bytes = patch_path.read_bytes() if patch_path.is_file() else b""
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        contract = frozen_contract(record)
        yardstick = record.get("yardstick") or {}
        frozen = Path(yardstick.get("frozen_path") or "")
        if not frozen.is_file() or hashlib.sha256(frozen.read_bytes()).hexdigest() != yardstick.get("digest"):
            raise SystemExit("yardstick is missing or changed; register a rebuilt yardstick")
        if yardstick.get("status") == "invalidated":
            raise SystemExit("invalidated yardstick must be rebuilt before reuse")
        baseline = resolve_commit(record["baseline"])
        candidate_id = "baseline"
        if args.side == "candidate":
            inspect = inspect_patch_bytes(baseline, patch_bytes, set(contract["allowed_paths"]))
            if inspect["status"] != "ACCEPTED":
                print(json.dumps(inspect, indent=2))
                return 2
            candidate_id = inspect["patch_digest"]
        if not yardstick_timeout(record, contract):
            return reject_yardstick(record, candidate_id, "wall clock budget exhausted")
        worktree = Path(tempfile.mkdtemp(prefix="dd-yard-"))
        try:
            subprocess.check_call(
                ["git", "-C", str(ROOT), "worktree", "add", "--detach", str(worktree), baseline],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            clean_worktree(worktree)
            if args.side == "candidate":
                apply = apply_frozen_patch(worktree, patch_bytes)
                if apply.returncode:
                    print(json.dumps({"status": "REFUSED", "reason": "patch did not apply", "stderr": apply.stderr}, indent=2))
                    return 2
                applied_ok, applied_reason = applied_delta_ok(worktree, baseline, set(contract["allowed_paths"]))
                if not applied_ok:
                    print(json.dumps({"status": "REFUSED", "reason": applied_reason}, indent=2))
                    return 2
            oracle_ok, oracle_path = oracle_unchanged(worktree, contract)
            if not oracle_ok:
                print(json.dumps({"status": "REFUSED", "reason": "protected oracle file changed", "path": oracle_path}, indent=2))
                return 2
            timeout = yardstick_timeout(record, contract)
            if not timeout:
                return reject_yardstick(record, candidate_id, "wall clock budget exhausted")
            started = time.monotonic_ns()
            try:
                proc = run_bounded(
                    [sys.executable, str(frozen)], cwd=worktree,
                    env=dict(frozen_env(), DUODISCOVER_WORKTREE=str(worktree)),
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                elapsed = time.monotonic_ns() - started
                add_cost(yardstick, "cost", elapsed)
                if "meter" in record:
                    add_cost(record["meter"], "unusable_proxy", elapsed)
                return reject_yardstick(record, candidate_id, "yardstick timed out")
            elapsed = time.monotonic_ns() - started
            add_cost(yardstick, "cost", elapsed)
            record.pop("last_fidelity", None)
            payload = evaluation_object(proc)
            scores = dict(yardstick.get("scores") or {})
            valid = (proc.returncode == 0 and isinstance(payload, dict)
                     and payload.get("correct") is True and valid_score(payload.get("score")))
            score = payload["score"] if valid else None
            if (yardstick.get("status") == "validated" and scores.get(candidate_id) != score
                    and any(row.get("candidate_id") == candidate_id for row in record.get("evaluations", []))):
                yardstick["status"] = "recheck"
            if not valid:
                if "meter" in record:
                    add_cost(record["meter"], "unusable_proxy", elapsed)
                return reject_yardstick(record, candidate_id, "yardstick needs a correct score", exit=proc.returncode)
            yardstick["failed_streak"] = 0
            add_cost(yardstick, "usable_cost", elapsed)
            yardstick["last_elapsed_ns"] = elapsed
            scores[candidate_id] = float(score)
            yardstick["scores"] = scores
            record["yardstick"] = yardstick
            ratio = update_cost_ratio(record)
            save_record(record)
            result = {
                "authoritative": False,
                "promotes": False,
                "candidate_id": candidate_id,
                "score": payload["score"],
                "correct": True,
                "yardstick_status": yardstick.get("status"),
                "elapsed_ns": yardstick.get("last_elapsed_ns"),
            }
            if ratio is not None:
                result["cost_ratio"] = ratio
            print(json.dumps(result, indent=2))
            return 0
        finally:
            subprocess.call(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(worktree)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            shutil.rmtree(worktree, ignore_errors=True)


def latest_report(record, role, candidate_id=None):
    matches = [
        item for item in record.get("evaluation_reports") or []
        if item.get("role") == role and (candidate_id is None or item.get("candidate_id") == candidate_id)
    ]
    return matches[-1] if matches else None


def completed_oracle_digest(record):
    contract = record.get("contract") or {}
    check = contract.get("check") or {}
    digest = check.get("workload_oracle_digest")
    if digest:
        return digest
    if contract.get("evaluator") == "frozen-check" and contract.get("decision") == "performance":
        return ""
    return (
        record.get("check_digest")
        or check.get("digest")
        or record.get("harness_digest")
        or ""
    )


def require_completed_evidence(record, args):
    if args.evidence_tier not in {"source", "installed"}:
        raise SystemExit("COMPLETED requires evidence tier source or installed")
    if not str(args.product_pr or "").strip():
        raise SystemExit("COMPLETED requires an independent Draft PR link")
    contract = record.get("contract") or {}
    check = contract.get("check") or {}
    if not (record.get("check_digest") or check.get("digest") or record.get("harness_digest")):
        raise SystemExit("COMPLETED requires the frozen check digest")
    oracle_digest = completed_oracle_digest(record)
    if not oracle_digest:
        raise SystemExit("COMPLETED requires the frozen check or workload oracle digest")
    nominated = record.get("nominated_diff")
    if not nominated or record.get("candidate_success") != nominated:
        raise SystemExit("COMPLETED requires the nominated diff")
    baseline = latest_report(record, "final-baseline")
    candidate = latest_report(record, "final-candidate", nominated)
    if not baseline or not candidate:
        raise SystemExit("COMPLETED requires complete final baseline and candidate evaluate JSON")
    if contract.get("repair_scope"):
        receipt = scope_receipt(record)
        for side, report in (("baseline", baseline), ("candidate", candidate)):
            if (not receipt or receipt.get(side + "_digest") != report.get("scope_result_digest")
                    or recorded_evaluation(record, report) is None):
                raise SystemExit("COMPLETED requires the exact final scope receipts")
    if contract.get("decision") == "correctness":
        for report in (baseline, candidate):
            ok, reason = surrounding_evidence_complete(contract, report)
            if report.get("correct") is True and not ok:
                raise SystemExit("COMPLETED correctness confirmation must keep surrounding package tests: " + reason)
    verdict = record.get("last_verdict") or {}
    if verdict.get("success") is not True or verdict.get("status") != "SUCCESS":
        raise SystemExit("COMPLETED requires the final SUCCESS verdict")
    if contract.get("decision") == "performance":
        if baseline.get("workload_ok") is not True or candidate.get("workload_ok") is not True:
            raise SystemExit("COMPLETED performance evidence requires a passing workload oracle")
        for report in (baseline, candidate):
            ok, reason = surrounding_evidence_complete(contract, report)
            if not ok:
                raise SystemExit("COMPLETED final confirmation must replay surrounding checks: " + reason)
        if not check.get("workload_oracle_digest"):
            raise SystemExit("COMPLETED requires the frozen workload oracle digest")
    nominated_paths = completed_nominated_paths(record)
    product_paths = parse_product_paths(getattr(args, "product_paths", ""))
    if not product_paths:
        product_paths = list(nominated_paths)
    extra_paths = sorted(set(product_paths) - set(nominated_paths))
    missing_paths = sorted(set(nominated_paths) - set(product_paths))
    extra_reason = str(getattr(args, "product_extra_reason", "") or "").strip()
    if (extra_paths or missing_paths) and not extra_reason:
        raise SystemExit(
            "COMPLETED product PR paths must match the nominated diff, or name extra files with --product-extra-reason")
    return {
        "baseline": record.get("baseline"),
        "check_digest": record.get("check_digest") or check.get("digest"),
        "workload_oracle_digest": oracle_digest,
        "baseline_evaluate": baseline,
        "candidate_evaluate": candidate,
        "final_verdict": verdict,
        "evidence_tier": args.evidence_tier,
        "product_pr": args.product_pr,
        **({"repair_group": contract["repair_group"]} if contract.get("repair_group") else {}),
        **({"repair_scope": contract["repair_scope"]} if contract.get("repair_scope") else {}),
        "nominated_paths": nominated_paths,
        "product_paths": product_paths,
        "product_extra_paths": extra_paths,
        "product_missing_paths": missing_paths,
        "product_extra_reason": extra_reason,
        "source_timing_is_not_installed_acceptance": args.evidence_tier == "source",
    }


def write_handoff(record, outcome, reason, retry, evidence=None):
    contract = record.get("contract") or {}
    check = contract.get("check") or {}
    report = canonical_round_report(record)
    record["handoff"] = {
        **({"scope_remaining": {key: contract["repair_scope"].get("deferred", {}).get(key, value)
                                for key, value in
                                record["baseline_dry_run"]["scope_results"].items()
                                if str(value).startswith("unknown:") or key in
                                contract["repair_scope"].get("deferred", {})}}
           if open_scope(record) and contract.get("repair_scope") else {}),
        "total_true_evals": total_evals(record),
        "true_cost": round_cost(record, "true_cost"),
        "proxy_cost": round_cost(record, "proxy_cost"),
        "round_budget": record.get("round_budget"),
        "elapsed_seconds": cost_receipt(record)["elapsed_seconds"],
        "outcome": outcome,
        "reason": reason,
        "retry": retry,
        "baseline": record.get("baseline"),
        "opportunity": record.get("opportunity"),
        "rejected": ((record.get("opportunity") or {}).get("rejected")
                     or record.get("rejected")),
        "nominated_diff": record.get("nominated_diff"),
        "confirmed_final": record.get("confirmed_final") is True,
        "search_mode": record.get("search_mode") or "direct",
        "cost_ratio": record.get("cost_ratio"),
        "target_share": record.get("target_share"),
        "amdahl_bound": record.get("amdahl_bound"),
        "round_key": record.get("round_key"),
        "check_digest": record.get("check_digest") or check.get("digest"),
        "workload_oracle_digest": completed_oracle_digest(record),
        "repaired_behavior": contract.get("repaired_behavior"),
        "last_verdict": record.get("last_verdict"),
        "original_fact": record.get("original_fact"),
        "discovery_history": record.get("discovery_history") or [],
        "topic_closeout": record.get("topic_closeout"),
        "closure_history": record.get("closure_history") or [],
        "remaining_defect": last_remaining_defect({
            "outcome": outcome,
            "opportunity": record.get("opportunity"),
            "topic_closeout": record.get("topic_closeout"),
        }),
        "report": report,
        "next_step": report["next_step"],
    }
    if record.get("checked_blobs"):
        record["handoff"]["checked_blobs"] = record["checked_blobs"]
    if evidence:
        record["handoff"]["product_evidence"] = evidence
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / "last-handoff.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record["handoff"], indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return record


def cmd_closeout(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        payload = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        record["topic_closeout"] = require_topic_closeout(record, payload)
        save_record(record)
        payload = dict(record)
        payload["report"] = canonical_round_report(record)
        payload["next_step"] = payload["report"]["next_step"]
        print(json.dumps(payload, indent=2))
        return 0


def cmd_restart_check(args):
    with state_lock():
        record = load_active_record(args.baseline)
        if record.get("status") in TERMINAL:
            raise SystemExit("round already finished")
        if not record.get("contract"):
            raise SystemExit("restart-check requires a frozen true evaluation")
        reason = str(args.reason or "").strip()
        if not reason:
            raise SystemExit("restart-check needs the frozen-check defect reason")
        history = list(record.get("check_restarts") or [])
        history.append({
            "reason": reason,
            "check_digest": record.get("check_digest"),
            "previous_harness_digest": record.get("harness_digest"),
            **({"coverage": scope_receipt(record)} if scope_receipt(record) else {}),
            "true_evals_used": record.get("true_evals_used"),
            "evaluations": [
                {
                    "role": item.get("role"),
                    "candidate_id": item.get("candidate_id"),
                    "correct": item.get("correct"),
                }
                for item in record.get("evaluations") or []
            ],
            "last_verdict": record.get("last_verdict"),
        })
        record["check_restarts"] = history
        archive_measurement_cost(record)
        for key in CLOSURE_RESET_KEYS:
            record.pop(key, None)
        record["true_evals_used"] = 0
        record["status"] = "STARTED"
        record["phase"] = "DISCOVER"
        record["closure_needs_discover"] = False
        record["harness_digest"] = harness_digest()
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0


def cmd_continue_closure(args):
    with state_lock():
        record = require_live_round(load_active_record(args.baseline))
        closeout = record.get("topic_closeout") or {}
        if closeout.get("status") != "remaining":
            raise SystemExit("continue-closure requires a remaining topic closeout")
        history = list(record.get("closure_history") or [])
        history.append({
            "opportunity": record.get("opportunity"),
            "contract": record.get("contract"),
            "nominated_diff": record.get("nominated_diff"),
            "nominated_paths": nominated_product_paths(record),
            "confirmed_final": record.get("confirmed_final") is True,
            "last_verdict": record.get("last_verdict"),
            "check_digest": record.get("check_digest"),
            "topic_closeout": closeout,
            "true_evals_used": record.get("true_evals_used"),
        })
        record["closure_history"] = history
        archive_measurement_cost(record)
        for key in CLOSURE_RESET_KEYS:
            record.pop(key, None)
        record["true_evals_used"] = 0
        record["status"] = "STARTED"
        record["phase"] = "CLOSURE"
        record["closure_needs_discover"] = True
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0


def product_tree(commit, *, include_design=False):
    """Use tracked regular files only. Never read a path supplied by a handoff."""
    roots = ["internal", "cmd", "scripts"]
    if include_design:
        roots.append("docs/design")
    raw = git("ls-tree", "-r", "-z", commit, "--", *roots)
    entries = {}
    for item in raw.split("\0"):
        if not item:
            continue
        meta, path = item.split("\t", 1)
        mode, kind, blob = meta.split()
        if kind == "blob" and mode in {"100644", "100755"}:
            entries[path] = blob
    return entries


CHECKED_ERROR = "--checked needs a tracked baseline product file: "


def remember_inspection(record, paths, explicit=True):
    if not paths:
        return
    tree = product_tree(resolve_commit(record["baseline"]), include_design=True)
    checked = dict(record.get("checked_blobs") or {})
    for path in paths:
        design = path.startswith("docs/design/") and path.endswith((".md", ".json"))
        if path not in tree or not (design or is_recent_product_file(path)):
            if not explicit:
                continue
            raise SystemExit(CHECKED_ERROR + path + " (use non-test internal/, cmd/, scripts/ or docs/design/*.md or *.json)")
        checked[path] = tree[path]
    record["checked_blobs"] = checked


def cmd_finish(args):
    with state_lock():
        record = load_active_record(args.baseline)
        remember_inspection(record, getattr(args, "checked", None))
        if record.get("status") in TERMINAL:
            if record.get("status") == "UNAVAILABLE" and args.outcome == "UNAVAILABLE" and not record.get("finished_at"):
                reason = args.reason or record.get("unavailable_reason")
                record["terminal_reason"] = reason
                record["finished_at"] = int(time.time())
                write_handoff(record, "UNAVAILABLE", reason, args.retry)
                save_record(record)
                print(json.dumps(record, indent=2))
                return 0
            raise SystemExit("terminal status cannot be overwritten")
        if args.outcome not in TERMINAL:
            raise SystemExit("unknown terminal outcome")
        evidence = None
        if args.outcome == "UNAVAILABLE" and candidate_confirmed(record):
            raise SystemExit(
                "UNAVAILABLE cannot finish a confirmed candidate; "
                "finish NO_CHANGE if Draft PR evidence is unavailable")
        if args.outcome == "COMPLETED":
            if not (record.get("candidate_success") and candidate_confirmed(record)):
                raise SystemExit("COMPLETED requires a confirmed final candidate")
            evidence = require_completed_evidence(record, args)
        require_finish_closeout(record, args.outcome)
        if open_scope(record) and not str(args.retry or "").strip():
            raise SystemExit("partial repair needs an explicit retry condition")
        if args.outcome == "COMPLETED":
            prior = prior_patch(record)
            if prior:
                record["prior_confirmation"] = prior
        record["status"] = args.outcome
        record["terminal_reason"] = args.reason
        record["finished_at"] = int(time.time())
        write_handoff(record, args.outcome, args.reason, args.retry, evidence)
        save_record(record)
        print(json.dumps(record, indent=2))
        return 0


def screening_reserve(record, contract):
    """Protect wall time for a final pair using current-cycle usable measurements."""
    cost = record.get("usable_true_cost") or {}
    if not cost.get("calls") or not cost.get("ns"):
        return 0
    budget = contract["budget"]
    original = record.get("round_budget") or budget
    reserve = max(int(b["reserve_final_retests"]) for b in (budget, original))
    return math.ceil(reserve * cost["ns"] / cost["calls"] / 1e9)


def yardstick_timeout(record, contract):
    ok, reason = budget_remaining(record, contract)
    if not ok:
        if remaining_seconds(record, contract) <= 0:
            return 0
        raise SystemExit(reason)
    if record.get("phase") == "FINAL_RETEST" or record.get("nominated_diff"):
        raise SystemExit("confirm the nominated patch before any more screening")
    left = remaining_seconds(record, contract)
    if left <= 0:
        return 0
    available = left - screening_reserve(record, contract)
    if available <= 0:
        raise SystemExit("preserve measured final retest time")
    return available


def screen_projection(record, advice, plan):
    """Forecast only. Costs already paid are sunk, never evidence of future savings."""
    candidates, skips, setup = plan
    if not (0 <= skips < candidates <= 1000000 and 0 <= setup <= 1000000000):
        raise SystemExit("need 0 <= skips < candidates <= 1000000 and setup seconds in [0, 1000000000]")
    result = dict(forecast_only=True, candidates=candidates, expected_skips=skips,
                  remaining_setup_seconds=setup, action=advice["action"])
    if advice["action"] not in {"calibrate", "proxy_screen", "measure_costs"}:
        return dict(result, reason=advice.get("reason", "follow current runner advice"))
    true = record.get("usable_true_cost")
    if not true:
        return dict(result, reason="measure the true check before building a proxy")
    proxy = (record.get("yardstick") or {}).get("usable_cost")
    full = true["ns"] / true["calls"]
    # A zero-cost lower bound can reject a plan, never authorize proxy use.
    fast = proxy["ns"] / proxy["calls"] if proxy else 0
    result["lower_bound_only"] = not proxy
    missing = advice["minimum_new_states"]
    probes = max(0, 6 - advice["matched"]) + candidates
    required = missing + candidates - skips
    overhead = setup * 1e9 + probes * fast + missing * full
    direct = candidates * full
    projected = direct - skips * full + overhead
    available = (advice["seconds_left"] - advice["reserve_seconds"]) * 1e9
    result.update(minimum_skips=math.floor(overhead / full) + 1,
                  direct_seconds=round(direct / 1e9, 6),
                  direct_fits=candidates <= advice["screen_slots"] and direct <= available,
                  required_screen_slots=required)
    result["proxy_seconds" if proxy else "proxy_floor_seconds"] = round(projected / 1e9, 6)
    if required > advice["screen_slots"] or projected > available:
        return dict(result, action="direct" if result["direct_fits"] else "reduce_scope",
                    reason="plan exceeds remaining screening budget")
    if projected >= direct:
        return dict(result, action="direct" if result["direct_fits"] else "reduce_scope",
                    reason="no projected net saving")
    return result


def search_advice(record):
    """Conservative feasibility estimate. Only a real verdict can nominate."""
    contract = record.get("contract") or {}
    budget = contract.get("budget") or {}
    original = record.get("round_budget") or budget
    yard = record.get("yardstick") or {}
    result = {"phase": record.get("phase"), "used": total_evals(record),
              "proxy": yard.get("status"), "action": "inspect"}
    if record.get("status") in TERMINAL:
        return dict(result, action="finished")
    if not budget:
        if not contract and not in_fact_closure(record) and not record.get("check_restarts"):
            hint = discovery_follow_up(record.get("opportunity") or {})
            if hint:
                result["after_disproof"] = hint
        return result
    limit = min(int(b["true_evals"]) for b in (budget, original))
    reserve = max(int(b["reserve_final_retests"]) for b in (budget, original))
    slots = max(0, limit - result["used"] - reserve)
    seconds = max(0, remaining_seconds(record, contract))
    result.update(screen_slots=slots, reserve=reserve, seconds_left=seconds)
    if candidate_confirmed(record):
        step = confirmed_next_step(record)
        result["action"] = step["action"]
        if step.get("recommended_outcome"):
            result["recommended_outcome"] = step["recommended_outcome"]
            result["reason"] = step["reason"]
        return result
    if not seconds:
        return dict(result, action="stop")
    if record.get("phase") == "FINAL_RETEST" or record.get("nominated_diff"):
        return dict(result, action="confirm")
    result["reserve_seconds"] = screening_reserve(record, contract)
    if not slots or seconds <= result["reserve_seconds"]:
        return dict(result, action="stop_screening", reason="protect final retests")
    measured = record.get("usable_true_cost") or {}
    if measured.get("calls") and (seconds - result["reserve_seconds"]) * 1e9 < measured["ns"] / measured["calls"]:
        return dict(result, action="stop_screening", reason="no measured true screen fits")
    if not contract.get("expensive_evaluation") or contract.get("decision") == "correctness":
        return dict(result, action="direct")
    true_cost = record.get("true_cost") or {}
    proxy_cost = yard.get("cost") or {}
    paired = {row["candidate_id"] for row in recorded_pairs(record)}
    matched = len(paired)
    latest = {row["candidate_id"]: row for row in record.get("evaluations", [])
              if row.get("candidate_id")}
    reusable = [key for key, row in latest.items() if row.get("correct") is True
                and valid_score(row.get("median_ns")) and row["median_ns"] > 0]
    missing = max(0, 6 - len(reusable))
    result["rescore_existing"] = [key for key in reusable if key not in paired][:max(0, 6 - matched)]
    result.update(matched=matched, minimum_new_states=missing,
                  true_cost=true_cost, proxy_cost=proxy_cost)
    if record.get("noise_model") != "a1":
        return dict(result, action="measure_baseline")
    if yard.get("status") == "invalidated":
        return dict(result, action="direct_or_rebuild")
    if yard.get("failed_streak", 0) >= 2:
        return dict(result, action="direct", reason="repeated invalid proxy attempts; diagnose before retry")
    if (matched >= 6 and yard.get("status") in {"recheck", "untested"}
            and (record.get("last_fidelity") or {}).get("pairs") != matched):
        return dict(result, action="check_fidelity")
    if (record.get("last_fidelity") or {}).get("status") == "UNVERIFIED" and matched >= 6:
        return dict(result, action="direct", reason="unresolved fidelity")
    if missing >= slots:
        return dict(result, action="direct", reason="insufficient calibration and screening slots")
    if not true_cost or not proxy_cost:
        return dict(result, action="measure_costs")
    usable_true = record.get("usable_true_cost")
    usable_proxy = yard.get("usable_cost")
    if not usable_true or not usable_proxy:
        return dict(result, action="measure_costs", reason="need usable timings on both paths")
    full = usable_true["ns"] / usable_true["calls"]
    fast = usable_proxy["ns"] / usable_proxy["calls"]
    floor_ns = result["reserve_seconds"] * 1e9 + (missing + 1) * full + (max(0, 6 - matched) + 1) * fast
    result.update(minimum_seconds=math.ceil(floor_ns / 1e9),
                  mean_cost_ratio=round(full / max(fast, 1), 2),
                  proxy_break_even_skips=math.ceil(proxy_cost["ns"] / max(full, 1)))
    if fast >= full or floor_ns > seconds * 1e9:
        return dict(result, action="direct", reason="cost or remaining time")
    # Optimistic lower bound: one survivor, no extra setup and every other future
    # candidate eliminated. Existing true measurements are not paid for twice.
    calibration = missing * full + max(0, 6 - matched) * fast
    minimum = math.floor((calibration + full) / (full - fast)) + 1
    result["minimum_future_candidates"] = minimum
    if floor_ns + (minimum - 1) * fast > seconds * 1e9:
        return dict(result, action="direct", reason="even optimistic break-even exceeds remaining time")
    return dict(result, action="proxy_screen" if yard.get("status") == "validated" and matched >= 6 else "calibrate")


def add_cost(container, key, elapsed):
    cost = container.setdefault(key, {"calls": 0, "ns": 0})
    cost["calls"] += 1
    cost["ns"] += int(elapsed)


USAGE_FIELDS = ("tokens", "tool_calls", "model_calls", "billed_usd_micros")


def cost_receipt(record):
    """Counters are nested components of elapsed time, never additive to it."""
    meter = record.get("meter")
    full = round_cost(record, "true_cost") or {}
    proxy = round_cost(record, "proxy_cost") or {}
    start, end = record.get("started_at"), record.get("finished_at")
    elapsed = end - start if type(start) is int and type(end) is int and end >= start else None
    receipt = dict(elapsed_seconds=elapsed, true_slots=total_evals(record),
                   restarts=len(record.get("check_restarts") or []),
                   continuations=len(record.get("closure_history") or []),
                   entry=(meter or {}).get("entry"), timed_true=full or None, timed_proxy=proxy or None,
                   untimed_true=None, unusable_true=None, unusable_proxy=None)
    if meter is not None:
        receipt.update(untimed_true=max(0, meter.get("true_started", 0) - full.get("calls", 0)),
                       unusable_true=meter.get("unusable_true", {"calls": 0, "ns": 0}),
                       unusable_proxy=meter.get("unusable_proxy", {"calls": 0, "ns": 0}))
    return receipt


def read_usage(path, records):
    """Only explicit, disjoint, whole-round counters. Never import raw transcripts."""
    if path is None:
        return {}

    def unique(items):
        data = dict(items)
        if len(data) != len(items):
            raise ValueError
        return data

    result = {}
    try:
        if not path.is_file():
            raise ValueError
        with path.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError
        rows = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(rows, list):
            raise ValueError
        for row in rows:
            if not isinstance(row, dict) or set(row) - {"round_key", "baseline", "scope", *USAGE_FIELDS}:
                raise ValueError
            key = row.get("round_key")
            if (not isinstance(key, str) or key not in records or key in result
                    or row.get("baseline") != records[key]["baseline"] or row.get("scope") != "whole_round"):
                raise ValueError
            values = {field: row.get(field) for field in USAGE_FIELDS}
            if any(v is not None and (type(v) is not int or not 0 <= v <= 2**63 - 1) for v in values.values()):
                raise ValueError
            result[key] = values
    except (OSError, ValueError, RecursionError):
        raise SystemExit("invalid whole-round usage or mismatched identity") from None
    return result


def cmd_costs(args):
    records = {}
    for key in args.round_key:
        if not re.fullmatch("[0-9a-f]{64}", key) or key in records:
            raise SystemExit("expected distinct complete round keys")
        path = state_path(key)
        if path.is_symlink() or not path.is_file():
            raise SystemExit("missing pinned round")
        row = json.loads(path.read_text(encoding="utf-8"))
        handoff = row.get("handoff") if isinstance(row, dict) else None
        if (not isinstance(handoff, dict) or row.get("status") not in TERMINAL
                or row.get("status") != handoff.get("outcome") or not row.get("baseline")
                or row.get("baseline") != handoff.get("baseline")
                or row.get("round_key") != key or handoff.get("round_key") != key):
            raise SystemExit("need a matching terminal round and handoff for every key")
        records[key] = row
    usage = read_usage(args.usage, records)
    rows, accepted = [], set()
    for key, record in sorted(records.items(), key=lambda item: (item[1].get("finished_at") or 0, item[0])):
        report = canonical_round_report(record)
        delivery = delivered_patch(record, record["handoff"], key)
        quality = report["disposition"]
        if delivery and record.get("topic_closeout") == record["handoff"].get("topic_closeout"):
            if record.get("prior_confirmation") or delivery["patch"] in accepted:
                quality = "recheck"
            else:
                quality = "confirmed_delivery"
                accepted.add(delivery["patch"])
        elif report["confirmed_gain"]:
            quality = "unverified_delivery"
        rows.append(dict(round_key=key, baseline=record["baseline"], quality=quality,
                         costs=cost_receipt(record), usage=usage.get(key)))
    totals, missing, repeat = {}, {}, {}
    for field in USAGE_FIELDS:
        values = [usage.get(key, {}).get(field) for key in records]
        missing[field] = values.count(None)
        totals[field] = sum(values) if not missing[field] else None
        repeat[field] = (sum(row["usage"][field] for row in rows if row["quality"] == "recheck")
                         if not missing[field] else None)
    elapsed = [row["costs"]["elapsed_seconds"] for row in rows]
    per_result = {k: v / len(accepted) if accepted and v is not None else None for k, v in totals.items()}
    print(json.dumps(dict(rounds=rows, distinct_confirmed_patches=len(accepted),
                          sum_round_seconds=sum(elapsed) if None not in elapsed else None,
                          reported_usage=totals, missing_rounds=missing, recheck_usage=repeat,
                          usage_per_confirmed_patch=per_result,
                          savings_proven=False, note="Selected local rounds only. External counters are supplied, not independently verified.")))


def canonical_round_report(record):
    """Map runner state to a consumer disposition. Local checks never confirm."""
    status = record.get("status")
    phase = record.get("phase")
    verdict_status, canonical_success, confirmed = final_verdict_flags(record)
    confirmed_gain = round_gain_confirmed(record)
    if confirmed_gain:
        disposition = "confirmed_success"
    elif status == "NO_CHANGE":
        disposition = "terminal_no_change"
    elif status == "UNAVAILABLE":
        disposition = "unavailable"
    elif status == "FAILED":
        disposition = "failed"
    elif phase == "FINAL_RETEST" and not (confirmed and canonical_success):
        disposition = "unconfirmed_final_retest"
    elif phase == "DISCOVER" and not record.get("contract") and total_evals(record) == 0:
        disposition = "discovery_only"
    else:
        disposition = "pending_evidence"
    return {
        **({"coverage": scope_receipt(record),
            "repair_result": ("scope_closed" if confirmed_gain else
                              "partial" if candidate_confirmed(record) and open_scope(record) else
                              "local_confirmation" if candidate_confirmed(record) else "unconfirmed"),
            "prevention_verified": False} if scope_receipt(record) else {}),
        **({"costs": cost_receipt(record)} if record.get("finished_at") else {}),
        "disposition": disposition,
        "outcome": status,
        "phase": phase,
        "true_evals_used": total_evals(record),
        "canonical_verdict": verdict_status,
        "canonical_success": canonical_success,
        "confirmed_final": confirmed,
        "confirmed_gain": confirmed_gain,
        **({"prior_confirmation": record["prior_confirmation"]}
           if confirmed_gain and record.get("prior_confirmation") else {}),
        "local_patch_confirms_round": False,
        "public_fixture_confirms_round": False,
        "stop_reason": record.get("terminal_reason") or None,
        "next_step": round_next_step(record),
    }


def patch_advice(record):
    nominated = record.get("nominated_diff")
    return dict(nominated_diff=nominated, preserve_nominated_diff=bool(nominated),
                do_not_discard_patch=True, do_not_invent_pr_evidence=True)


def round_next_step(record):
    """Machine-readable next action. Does not finish, publish or drop a patch."""
    status = record.get("status")
    if status in TERMINAL:
        return dict(patch_advice(record), state="finished", action="none",
                    confirmed_gain=round_gain_confirmed(record))
    if candidate_confirmed(record):
        return confirmed_next_step(record)
    advice = search_advice(record)
    return dict(patch_advice(record), state="in_progress", action=advice.get("action") or "inspect")


def confirmed_next_step(record):
    """Shared live confirmation advice for search and reporting."""
    closeout = record.get("topic_closeout")
    closeout = closeout if isinstance(closeout, dict) else {}
    preserve = patch_advice(record)
    nominated = preserve["nominated_diff"]
    opportunity = record.get("opportunity") or {}
    inspection = opportunity.get("defect_inspection") or {}
    required = dict(fact=opportunity.get("chosen") or record.get("original_fact"),
                    tree="confirmed-candidate", compared_readers=named_strings(inspection.get("compared_readers")))
    if open_scope(record) and closeout.get("status") != "blocked":
        return dict(preserve, state="unresolved_closeout", action="closeout", closeout_inputs=required,
                    reason="unresolved scope: record blocked closeout, preserve the patch and retry")
    if not closeout:
        return dict(preserve, state="unresolved_closeout", action="closeout", closeout_inputs=required,
                    reason="confirmed candidate needs topic closeout before finish")
    if closeout.get("status") == "remaining":
        return dict(preserve, state="unresolved_closeout", action="continue_closure",
                    reason="continue remaining sibling readers of the chosen fact before finish")
    if closeout.get("status") == "blocked":
        return dict(preserve, state="blocked_closeout", action="finish",
                    recommended_outcome="NO_CHANGE", confirmed_gain=False,
                    reason=closeout.get("stop_reason") or "topic closeout is blocked",
                    retry="resolve the blocker and recheck the affected readers")
    if closeout.get("status") != "closed":
        return dict(preserve, state="unresolved_closeout", action="closeout", closeout_inputs=required,
                    reason="unrecognized closeout status requires valid evidence")
    return dict(
        preserve,
        state="ready_for_finish",
        action="finish",
        completed_requires_draft_pr=True,
        if_draft_pr_unavailable={
            "outcome": "NO_CHANGE",
            "preserve_nominated_diff": True,
            "nominated_diff": nominated,
            "retry": "publish the nominated diff in a Draft PR when write access exists",
            "do_not_discard_patch": True,
            "confirmed_gain": False,
        },
    )


def require_round_key(record, expected):
    if not expected:
        return
    if record.get("round_key") != expected:
        raise SystemExit("round key does not match the pinned round")


BRIEF_TRANSITIONS = ("discover", "freeze", "open-retest", "closeout", "finish")


def transition_summary(record):
    """Project an already-saved transition. Never use this view as evaluation evidence."""
    def select(data, *keys):
        return {key: data[key] for key in keys if key in data}

    result = select(record, "round_key", "baseline", "phase", "status", "debug", "family",
                    "nominated_diff", "check_digest", "harness_digest", "confirmed_final")
    handoff = record.get("handoff") or {}
    report = handoff.get("report") or record.get("report") or canonical_round_report(record)
    result.update(brief=True, report=report, next_step=report["next_step"])
    if not handoff:
        result["advice"] = search_advice(record)
    opportunity = record.get("opportunity") or {}
    result["chosen"] = opportunity.get("chosen")
    if record.get("contract") and not handoff:
        result["contract"] = select(record["contract"], "decision", "evaluator", "allowed_paths",
                                    "repair_group", "repaired_behavior", "budget")
    if record.get("topic_closeout"):
        result["topic_closeout"] = select(record["topic_closeout"], "fact", "status", "remaining",
                                          "remaining_gain", "stop_reason")
    if handoff:
        summary = select(handoff, "round_key", "baseline", "outcome", "reason", "retry",
                         "remaining_defect", "nominated_diff", "elapsed_seconds", "total_true_evals",
                         "true_cost", "proxy_cost", "report")
        if "topic_closeout" in result:
            summary["topic_closeout"] = result["topic_closeout"]
        evidence = handoff.get("product_evidence")
        if evidence:
            summary["product_evidence"] = {k: v for k, v in evidence.items()
                                           if k not in ("baseline_evaluate", "candidate_evaluate", "final_verdict")}
            for side in ("baseline_evaluate", "candidate_evaluate"):
                summary["product_evidence"][side] = select(evidence[side], "role", "report_digest",
                                                           "correct", "case_results", "median_ns")
        result["handoff"] = summary
    return result


def cmd_status(args):
    record = load_active_record(args.baseline)
    require_round_key(record, getattr(args, "round_key", None))
    report = canonical_round_report(record)
    next_step = report["next_step"]
    if getattr(args, "brief", False):
        payload = dict(baseline=record["baseline"], round=record["round_key"],
                       status=record["status"], advice=search_advice(record),
                       report=report, next_step=next_step)
    else:
        payload = dict(record, report=report, next_step=next_step)
    if getattr(args, "screen_plan", None):
        payload["projection"] = screen_projection(record, payload.get("advice") or search_advice(record),
                                                  args.screen_plan)
    print(json.dumps(payload, indent=None if getattr(args, "brief", False) else 2))
    return 0


RELATED_SKILLS = (
    {
        "id": "boxweave-diagnostics",
        "path": ".agents/skills/boxweave-diagnostics/SKILL.md",
        "when": "live controller, owned Box, UNKNOWN, capacity or version mismatch",
    },
    {
        "id": "boxweave-verification",
        "path": ".agents/skills/boxweave-verification/SKILL.md",
        "when": "failing tests, CI jobs or required acceptance checks",
    },
    {
        "id": "boxweave-dev-environment",
        "path": ".agents/skills/boxweave-dev-environment/SKILL.md",
        "when": "a matching installed candidate or disposable lab is missing",
    },
    {
        "id": "boxweave-mcp-development",
        "path": ".agents/skills/boxweave-mcp-development/SKILL.md",
        "when": "MCP contract, schema or client friction",
    },
    {
        "id": "boxweave-ci-optimization",
        "path": ".agents/skills/boxweave-ci-optimization/SKILL.md",
        "when": "CI cost after correctness of the failed or slow path is known",
    },
)


def last_handoff_payload():
    path = STATE_DIR / "last-handoff.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


PENDING_HANDOFF = ("no matching terminal handoff for current round: use status for live progress "
                   "or bare handoff for history")
NO_STARTED_ROUND = "no started round for this baseline"


def cmd_handoff(args):
    expected = getattr(args, "round_key", None)
    if args.current:
        record = load_active_record(args.baseline)
        require_round_key(record, expected)
        payload = record.get("handoff")
        if record.get("status") not in TERMINAL and payload is None:
            raise SystemExit(PENDING_HANDOFF)
        if (record.get("status") not in TERMINAL or not isinstance(payload, dict)
                or not record.get("round_key") or payload.get("round_key") != record["round_key"]
                or payload.get("baseline") != record.get("baseline")
                or payload.get("outcome") != record.get("status")):
            raise SystemExit("no matching terminal handoff for current round")
        report = canonical_round_report(record)
        print(json.dumps(dict(payload, report=report,
                              next_step=report["next_step"]), indent=2))
        return 0
    if args.baseline:
        raise SystemExit("--baseline requires --current")
    payload = last_handoff_payload()
    if payload is None:
        raise SystemExit("no retrievable handoff")
    if expected and payload.get("round_key") != expected:
        raise SystemExit("round key does not match the pinned round")
    print(json.dumps(payload, indent=2))
    return 0


def debug_dir(record):
    return STATE_DIR / record["round_key"] / "debug"


def redact_debug(value, depth=0):
    if depth > 8:
        return "<truncated>"
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if SECRET_KEY.search(str(key)):
                out[key] = "<redacted>"
            else:
                out[key] = redact_debug(item, depth + 1)
        return out
    if isinstance(value, list):
        return [redact_debug(item, depth + 1) for item in value[:50]]
    if isinstance(value, str) and len(value) > MAX_DEBUG_CHARS:
        return value[:MAX_DEBUG_CHARS] + "...<truncated>"
    return value


def parse_debug_payload(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return redact_debug(json.loads(text))
    except json.JSONDecodeError:
        return redact_debug(text)


def iter_records():
    if not STATE_DIR.is_dir():
        return []
    records = []
    for path in STATE_DIR.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if record.get("round_key"):
            records.append(record)
    records.sort(key=lambda item: (item.get("started_at_ns", item.get("started_at", 0) * 1_000_000_000), item.get("round_key", "")))
    return records


def latest_debug_record(live_only=False, baseline=None):
    matches = [record for record in iter_records() if record.get("debug")
               and (baseline is None or record.get("baseline") == baseline)]
    if live_only:
        matches = [record for record in matches if record.get("status") not in TERMINAL]
    return matches[-1] if matches else None


def append_debug_event(record, event):
    path = debug_dir(record)
    path.mkdir(parents=True, exist_ok=True)
    event = redact_debug(event)
    with open(path / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")


def load_debug_events(record):
    path = debug_dir(record) / "events.jsonl"
    if not path.is_file():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def command_inputs(args):
    payload = {}
    for key, value in vars(args).items():
        if key in {"func", "signals"} or value in (None, False, ""):
            continue
        if isinstance(value, str) and value[:1] in "{[":
            payload[key] = parse_debug_payload(value)
        else:
            payload[key] = value
        if key in {"opportunity", "contract", "patch", "script", "baseline_json", "candidate_json", "pairs"}:
            path = Path(str(value))
            if path.is_file() and path.stat().st_size <= 65536:
                payload[key + "_contents"] = parse_debug_payload(path.read_text(encoding="utf-8", errors="replace"))
            elif path.is_file():
                payload[key + "_digest"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return redact_debug(payload)


def pending_inventory_path():
    return STATE_DIR / "pending-inventory.json"


def write_pending_inventory(payload):
    if COMMAND_TRACE.get() is not None:
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    pending_inventory_path().write_text(json.dumps({
        "at_ns": time.time_ns(),
        "baseline": payload.get("baseline"),
        "output": payload,
    }, indent=2) + "\n", encoding="utf-8")


def attach_pending_inventory(record):
    path = pending_inventory_path()
    if not path.is_file():
        return
    try:
        pending = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    try:
        path.unlink()
    except OSError:
        pass
    if pending.get("baseline") != record.get("baseline"):
        return
    age = time.time_ns() - int(pending.get("at_ns") or 0)
    if age < 0 or age > PENDING_INVENTORY_MAX_AGE_NS:
        return
    append_debug_event(record, {
        "at_ns": pending.get("at_ns") or time.time_ns(),
        "kind": "runner",
        "step": "inventory",
        "input": {"cmd": "inventory", "captured_before_start": True},
        "output": pending.get("output") or {},
        "exit": 0,
        "error": None,
    })


def review_record(args):
    key = getattr(args, "round_key", None)
    if key is None:
        record = latest_debug_record()
    else:
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise SystemExit("invalid recorded round key")
        path = state_path(key)
        record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    if (not isinstance(record, dict) or record.get("debug") is not True
            or (key and record.get("round_key") != key)):
        raise SystemExit("no DuoDiscover DuoDiscover round")
    return record


def record_command_event(args, output, code, error):
    record = COMMAND_TRACE.get()
    if record is None:
        return
    if getattr(args, "round_key", None) not in (None, record["round_key"]):
        return
    if record.get("finished_at") and (args.cmd != "finish" or code != 0):
        return
    append_debug_event(record, {
        "at_ns": time.time_ns(),
        "kind": "runner",
        "step": args.cmd,
        "input": command_inputs(args),
        "output": parse_debug_payload(output),
        "exit": code,
        "error": error,
    })


PAPER_METHOD_REFERENCE = {
    "note": (
        "Paper Table 3 and Table 16 are experimental results from the paper's "
        "benchmarks. They are reference context, not BoxWeave acceptance thresholds."
    ),
    "table_3": {
        "swe_efficiency": {"faster_by": "22x", "validated": "5.3 of 9.2", "tau": 0.66},
        "sol_exec": {"faster_by": "53x", "validated": "11 of 15", "tau": 0.76},
    },
    "table_16_swe_efficiency": {
        "targets_pursued": 9.2,
        "yardsticks_validated": 5.3,
        "candidates_scored": 358,
        "true_evaluations": 59,
        "confirmed_gains": 12.3,
    },
    "method_thresholds": {
        "distinguishable_states": 6,
        "kendall_tau": 0.5,
        "permutation_p": 0.05,
        "pair_floor": 0.01,
    },
}


def method_row(name, status, detail, evidence=None):
    row = {"name": name, "status": status, "detail": detail}
    if evidence is not None:
        row["evidence"] = evidence
    return row


def freeze_evidence(record, events):
    """Use append order, including traces without timestamps. Reset invalidated contracts."""
    active = seen = edited = False
    for event in events:
        if event.get("kind") != "runner":
            continue
        step = event.get("step")
        data = event.get("input") or {}
        if event.get("exit") == 0:
            if step in {"freeze", "select"}:
                seen = active = True
            elif step in {"restart-check", "continue-closure"}:
                active = False
        if (step in {"inspect-patch", "evaluate", "yardstick", "slow-loop"}
                and (data.get("side") == "candidate" or data.get("patch"))):
            edited = True
            if not active:
                return "missing", "candidate work preceded a successful freeze or followed a reset"
    if seen or (not events and record.get("contract")):
        return "met", "true evaluation was frozen before candidate work"
    blocked = record.get("status") == "UNAVAILABLE" and (
        record.get("unavailable_reason") or record.get("terminal_reason"))
    if ((record.get("status") == "NO_CHANGE" or blocked) and not edited and not record.get("contract")
            and not record.get("nominated_diff") and not record.get("candidate_success")
            and not record.get("true_evals_used")):
        return "not_applicable", "Stopping before candidate work needs no frozen evaluation"
    return ("missing" if record.get("status") in TERMINAL else "unobserved"), "true evaluation was not frozen"


def recovered_checked_refusals(record, events):
    """Only a later successful NO_CHANGE in this round can resolve a checked-path typo."""
    if record.get("status") != "NO_CHANGE":
        return set()
    resolved = set()
    finished = False
    for index in reversed(range(len(events))):
        event = events[index]
        data = event.get("input") or {}
        if (event.get("kind") != "runner" or event.get("step") != "finish"
                or data.get("outcome") != "NO_CHANGE" or event.get("exception_type")):
            continue
        if event.get("exit") == 0:
            finished = True
        elif (finished and event.get("exit") == 1 and data.get("checked")
              and str(event.get("error") or "").startswith(CHECKED_ERROR)):
            resolved.add(index)
    return resolved


def evaluate_method_scorecard(record, events=None):
    events = events if events is not None else load_debug_events(record)
    runner_steps = [event.get("step") for event in events if event.get("kind") == "runner"]
    contract = record.get("contract") or {}
    opportunity = record.get("opportunity") or {}
    inspection = opportunity.get("defect_inspection") if isinstance(opportunity, dict) else None
    yardstick = record.get("yardstick") or {}
    fidelity = record.get("last_fidelity") or {}
    expensive = contract.get("expensive_evaluation") is True
    performance = contract.get("decision") == "performance" or contract.get("evaluator") == "sqlite-ledger"
    unavailable = record.get("status") == "UNAVAILABLE" or contract.get("evaluator") in {"none", "unavailable"}
    rows = []

    if isinstance(inspection, dict) and inspection.get("outcome") in DEFECT_OUTCOMES and inspection.get("outcome") != "unobserved" and inspection.get("evidence"):
        rows.append(method_row(
            "discovery_defect_inspection", "met",
            "defect inspection recorded an observed outcome",
            {"outcome": inspection.get("outcome")},
        ))
    elif record.get("opportunity"):
        rows.append(method_row(
            "discovery_defect_inspection", "missing",
            "discovery needs an observed defect inspection",
        ))
    else:
        rows.append(method_row(
            "discovery_defect_inspection", "unobserved",
            "no opportunity was recorded",
        ))

    chosen_why = chosen_lead_why(
        (record.get("opportunity") or {}).get("leads") if isinstance(record.get("opportunity"), dict) else [],
        (record.get("opportunity") or {}).get("chosen") if isinstance(record.get("opportunity"), dict) else "",
    )
    compared = named_strings(inspection.get("compared_readers")) if isinstance(inspection, dict) else []
    recent_ok = (
        isinstance(inspection, dict)
        and "recent_source" in {str(item) for item in (inspection.get("checked") or []) if item}
        and len(named_strings(inspection.get("recent_source_files"))) >= 1
        and len(set(compared)) >= 2
        and all(reader in chosen_why for reader in compared)
    )
    if recent_ok:
        rows.append(method_row(
            "discovery_recent_source", "met",
            "recent product files and sibling readers were compared",
            {
                "recent_source_files": named_strings(inspection.get("recent_source_files")),
                "compared_readers": named_strings(inspection.get("compared_readers")),
            },
        ))
    elif record.get("opportunity"):
        rows.append(method_row(
            "discovery_recent_source", "missing",
            "none_found or discovery skipped the recent-source comparison",
        ))
    else:
        rows.append(method_row(
            "discovery_recent_source", "unobserved",
            "no opportunity was recorded",
        ))

    rows.append(method_row("freeze_before_edit", *freeze_evidence(record, events)))

    if unavailable:
        rows.append(method_row(
            "true_evaluation_cost", "not_applicable",
            "unavailable rounds do not run a true evaluation",
        ))
        rows.append(method_row(
            "dual_loop", "not_applicable",
            "unavailable rounds stay off the yardstick path",
        ))
    else:
        rows.append(method_row(
            "true_evaluation_cost",
            "met" if contract else "unobserved",
            "expensive true evaluation" if expensive else "cheap or undeclared true evaluation stays on direct measurement",
            {"expensive_evaluation": expensive, "search_mode": record.get("search_mode") or "direct"},
        ))
        if yardstick and not expensive:
            rows.append(method_row(
                "dual_loop", "missing",
                "a yardstick was registered for a true evaluation that was not declared expensive",
            ))
        elif not expensive:
            rows.append(method_row(
                "dual_loop", "not_applicable",
                "cheap source evaluation uses direct measurement; dual-loop advantage remains unvalidated",
            ))
        elif yardstick:
            rows.append(method_row(
                "dual_loop", "met",
                "expensive evaluation registered a yardstick",
                {"status": yardstick.get("status"), "kind": yardstick.get("kind")},
            ))
        else:
            rows.append(method_row(
                "dual_loop", "met",
                "expensive evaluation stayed on direct measurement because no yardstick validated",
            ))

    if not performance or unavailable:
        rows.append(method_row(
            "noise_frozen", "not_applicable",
            "Appendix A.1 noise applies to noisy performance evaluations",
        ))
    elif record.get("noise_model") == "a1" and "sigma_hat" in record:
        rows.append(method_row(
            "noise_frozen", "met",
            "Appendix A.1 noise is frozen",
            {"sigma_hat": record.get("sigma_hat"), "noise_df": record.get("noise_df")},
        ))
    elif any(item.get("role") == "baseline" for item in record.get("evaluations") or []):
        rows.append(method_row(
            "noise_frozen", "missing",
            "performance baseline was measured but Appendix A.1 noise is not frozen",
        ))
    else:
        rows.append(method_row(
            "noise_frozen", "unobserved",
            "performance noise has not been measured yet",
        ))

    if not yardstick:
        for name, detail in (
            ("yardstick_score_direction", "no yardstick was registered"),
            ("fidelity_thresholds", "no yardstick was registered"),
            ("fidelity_recheck_after_true_evaluation", "no yardstick was registered"),
            ("cost_ratio", "no yardstick was registered"),
        ):
            rows.append(method_row(name, "not_applicable", detail))
    else:
        direction = yardstick.get("score_direction")
        rows.append(method_row(
            "yardstick_score_direction",
            "met" if direction in SCORE_DIRECTIONS else "missing",
            "yardstick score direction is recorded" if direction in SCORE_DIRECTIONS
            else "yardstick score direction is missing",
            {"score_direction": direction, "true_score_direction": true_score_direction(record)},
        ))
        states = fidelity.get("distinguishable_states")
        tau = fidelity.get("kendall_tau")
        p_value = fidelity.get("p_value")
        if not fidelity:
            rows.append(method_row(
                "fidelity_thresholds", "unobserved",
                "yardstick has not been fidelity-tested yet; untested does not stop climbing",
                {"yardstick_status": yardstick.get("status")},
            ))
        else:
            validated = (
                fidelity.get("verified") is True
                and isinstance(states, int) and states >= 6
                and isinstance(tau, (int, float)) and tau >= 0.5
                and isinstance(p_value, (int, float)) and p_value < 0.05
            )
            if validated or yardstick.get("status") == "invalidated":
                status = "met"
                detail = "fidelity result recorded against paper thresholds"
            elif (states or 0) < 6 or fidelity.get("verified") is not True:
                status = "unobserved"
                detail = "fidelity has not yet validated or invalidated the yardstick"
            else:
                status = "missing"
                detail = "fidelity claimed verification without the paper thresholds"
            rows.append(method_row(
                "fidelity_thresholds", status, detail,
                {
                    "yardstick_status": yardstick.get("status"),
                    "distinguishable_states": states,
                    "kendall_tau": tau,
                    "p_value": p_value,
                    "p_negative": fidelity.get("p_negative"),
                    "verified": fidelity.get("verified"),
                },
            ))
        if yardstick.get("status") == "recheck":
            rows.append(method_row(
                "fidelity_recheck_after_true_evaluation", "missing",
                "a validated yardstick still needs a fidelity recheck after the later true evaluation",
            ))
        elif yardstick.get("status") == "validated":
            rows.append(method_row(
                "fidelity_recheck_after_true_evaluation", "met",
                "validated yardstick is current for the recorded true evaluations",
            ))
        else:
            rows.append(method_row(
                "fidelity_recheck_after_true_evaluation", "not_applicable",
                "recheck applies after a yardstick has been validated",
                {"yardstick_status": yardstick.get("status")},
            ))
        if record.get("cost_ratio") is not None:
            rows.append(method_row(
                "cost_ratio", "met",
                "cost ratio r = c_f/c_g is recorded",
                {"cost_ratio": record.get("cost_ratio")},
            ))
        elif record.get("last_true_eval_ns") and yardstick.get("last_elapsed_ns"):
            rows.append(method_row(
                "cost_ratio", "missing",
                "both costs were timed but r was not recorded",
            ))
        else:
            rows.append(method_row(
                "cost_ratio", "unobserved",
                "cost ratio needs one timed true evaluation and one timed yardstick run",
            ))

    if record.get("status") == "COMPLETED":
        verdict_status, _, final_flag = final_verdict_flags(record)
        confirmed = round_gain_confirmed(record)
        rows.append(method_row(
            "confirmation_uses_true_evaluation",
            "met" if confirmed else "missing",
            "COMPLETED requires a true-evaluation final verdict, not a yardstick score",
            {"confirmed_final": final_flag, "last_verdict": verdict_status},
        ))
    else:
        rows.append(method_row(
            "confirmation_uses_true_evaluation", "not_applicable",
            "this round did not claim a confirmed product gain",
            {"product_outcome": record.get("status"), "true_evals": len(record.get("evaluations") or []),
             "yardstick_scores": len((yardstick.get("scores") or {}))},
        ))

    if yardstick.get("status") == "invalidated":
        rows.append(method_row(
            "fallback_to_true_evaluation",
            "met" if (record.get("search_mode") or "direct") == "direct" else "missing",
            "invalidated yardstick falls back to direct measurement",
            {"search_mode": record.get("search_mode"), "switch_kind": bool(yardstick.get("switch_kind"))},
        ))
    else:
        rows.append(method_row(
            "fallback_to_true_evaluation", "not_applicable",
            "fallback applies after a yardstick is invalidated",
        ))

    missing = [row for row in rows if row["status"] == "missing"]
    return {
        "method_ok": not missing,
        "items": rows,
        "missing": missing,
        "paper_reference": PAPER_METHOD_REFERENCE,
        "note": (
            "This scorecard compares this round with the paper method thresholds. "
            "Paper benchmark numbers are reference only. method_ok is not a product gain, "
            "and one round does not prove the whole DuoDiscover feature is complete."
        ),
    }


def evaluate_debug_round(record):
    events = load_debug_events(record)
    runner_steps = [event.get("step") for event in events if event.get("kind") == "runner"]
    agent_steps = [event.get("step") for event in events if event.get("kind") == "agent"]
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    if any(event.get("exception_type") for event in events):
        add("runner_exceptions", False, "inspect recorded exceptions and distinguish bad input from a runner defect")
    if record.get("partial_trace"):
        add("trace_from_start", False, "recording started on resume; earlier actions are unobserved")
    add("debug_round_started", "start" in runner_steps, "start must create the debug round identity")
    add("inventory_recorded", "inventory" in runner_steps, "inventory is required discovery evidence")
    inventory_event = next((event for event in events
                            if event.get("kind") == "runner" and event.get("step") == "inventory"
                            and event.get("exit") in (0, None)), None)
    inventory_files = []
    if isinstance(inventory_event, dict):
        survey = (inventory_event.get("output") or {}).get("survey") or {}
        inventory_files = named_strings(survey.get("recent_product_files"))
    if "inventory" in runner_steps:
        add("inventory_listed_recent_product_files", bool(inventory_files),
            "inventory must list recently changed product files; a skill-only streak is not an empty survey")
    completed = [event["step"] for event in events if event.get("kind") == "runner"
                 and event.get("step") and event.get("exit") == 0]
    first_freeze = next((i for i, step in enumerate(completed) if step in {"freeze", "select"}), None)
    add("opportunity_before_freeze",
        "discover" in completed[:first_freeze],
        "opportunity must be recorded before the true evaluation is frozen")
    opportunity = record.get("opportunity") or {}
    leads = opportunity.get("leads") if isinstance(opportunity, dict) else None
    surveyed = opportunity.get("surveyed_surfaces") if isinstance(opportunity, dict) else None
    add("opportunity_has_lead_catalog",
        isinstance(leads, list) and len(leads) >= 3 and isinstance(surveyed, list) and len(surveyed) >= 2,
        "discovery must record a catalog of at least three leads from at least two surveyed surfaces")
    inspection = opportunity.get("defect_inspection") if isinstance(opportunity, dict) else None
    add("opportunity_has_defect_inspection",
        isinstance(inspection, dict) and inspection.get("outcome") in DEFECT_OUTCOMES
        and inspection.get("outcome") != "unobserved" and bool(inspection.get("evidence")),
        "discovery must record an observed defect inspection; unobserved is not none found")
    add("opportunity_has_recent_source_inspection",
        isinstance(inspection, dict)
        and "recent_source" in {str(item) for item in (inspection.get("checked") or []) if item}
        and len(named_strings(inspection.get("recent_source_files"))) >= 1
        and len(set(named_strings(inspection.get("compared_readers")))) >= 2
        and all(reader in chosen_lead_why(
            opportunity.get("leads") if isinstance(opportunity, dict) else [],
            opportunity.get("chosen") if isinstance(opportunity, dict) else "")
            for reader in named_strings(inspection.get("compared_readers"))),
        "discovery must read recently changed product files and compare sibling readers of the chosen fact")
    if record.get("status") == "UNAVAILABLE":
        add("unavailable_has_reason", bool(record.get("unavailable_reason") or record.get("terminal_reason")),
            "an unavailable family needs the missing prerequisite")
    state, detail = freeze_evidence(record, events)
    add("freeze_recorded", state in {"met", "not_applicable"}, detail)
    add("finish_recorded", any(event.get("kind") == "runner" and event.get("step") == "finish"
                               and event.get("exit") == 0 for event in events),
        "the round must finish with a retrievable handoff")
    add("handoff_written", (STATE_DIR / "last-handoff.json").is_file(),
        "finish must write last-handoff.json")
    if candidate_confirmed(record) or record.get("status") == "COMPLETED":
        closeout = record.get("topic_closeout") or {}
        add("topic_closeout_recorded",
            closeout.get("status") in CLOSEOUT_STATUSES and bool(closeout.get("stop_reason")),
            "a confirmed candidate must remeasure sibling readers of the chosen fact before finish")
        if record.get("status") == "COMPLETED":
            add("completed_topic_closeout",
                closeout.get("status") == "closed" and not closeout.get("remaining"),
                "COMPLETED requires sibling readers of the chosen fact to agree on the confirmed candidate")
    for step in DEBUG_AGENT_STEPS:
        add("agent_" + step, step in agent_steps,
            "debug rounds record this off-runner discovery step")
        noted_event = next((event for event in reversed(events)
                            if event.get("kind") == "agent" and event.get("step") == step), None)
        noted = None if noted_event is None else noted_event.get("output")
        noted_input = None if noted_event is None else noted_event.get("input")
        if step in agent_steps:
            add("agent_" + step + "_evidence", debug_note_complete(step, noted, noted_input),
                "required discovery notes must record the inspection evidence, not an empty acknowledgement")
    freeze_at = next((event.get("at_ns") for event in events
                      if event.get("kind") == "runner" and event.get("exit") == 0
                      and event.get("step") in {"freeze", "select"}), None)
    if freeze_at is not None:
        late = []
        for step in DEBUG_AGENT_STEPS:
            noted = next((event.get("at_ns") for event in events
                          if event.get("kind") == "agent" and event.get("step") == step), None)
            if noted is None or noted > freeze_at:
                late.append(step)
        add("discovery_notes_before_freeze", not late,
            "required discovery notes must be recorded before the true evaluation is frozen")
    if record.get("opportunity"):
        add("rejected_leads_recorded", bool((record.get("opportunity") or {}).get("rejected")),
            "the chosen opportunity needs at least one rejected lead")
    contract = record.get("contract") or {}
    evaluations = list(record.get("evaluations") or [])
    if (record.get("status") in TERMINAL and contract.get("evaluator") == "frozen-check"
            and record.get("status") != "UNAVAILABLE"):
        add("baseline_measured", any(item.get("role") == "baseline" for item in evaluations),
            "a finished frozen-check round must measure the baseline")
        if contract.get("decision") == "correctness":
            baseline_rows = [item for item in evaluations if item.get("role") == "baseline"]
            add("correctness_baseline_failed",
                bool(baseline_rows) and all(item.get("correct") is not True for item in baseline_rows),
                "a correctness check must fail on the baseline with the intended oracle")
        failed = [item for item in evaluations if item.get("correct") is not True]
        explained = True
        readable = True
        for event in events:
            if event.get("kind") != "runner" or event.get("step") not in {"evaluate", "dry-run"}:
                continue
            output = event.get("output") or {}
            if event.get("exit") not in (0, None) or not isinstance(output, dict):
                continue
            if output.get("correct") is True:
                continue
            if event.get("step") == "dry-run" and output.get("status") != "DRY_RUN":
                continue
            reason_text = " ".join(str(output.get(key) or "") for key in (
                "failure_excerpt", "stdout_head", "stdout_tail", "stderr_tail", "reason", "error"))
            if not output.get("failure_kind") or not reason_text.strip():
                explained = False
            if event.get("step") == "evaluate" and not (
                    output.get("failure_excerpt") or FAIL_LINE.search(reason_text)
                    or output.get("reason") or output.get("error")):
                readable = False
        if failed:
            add("failed_evaluation_reason_recorded", explained,
                "a failed evaluation must keep failure_kind and the check output tail")
            add("failed_evaluation_assertion_readable", readable,
                "a failed evaluation must keep the assertion or FAIL line, not only a truncated dump")
            harness_mislabeled = False
            for item in (record.get("evaluation_reports") or []):
                text = " ".join(str(item.get(key) or "") for key in (
                    "stdout_head", "stdout_tail", "stderr_tail", "failure_excerpt", "reason", "error"))
                lowered = text.lower()
                if ((go_setup_failure(lowered) or "build failed" in lowered)
                        and item.get("failure_kind") != "harness"):
                    harness_mislabeled = True
            add("python_build_failure_classified_harness",
                not harness_mislabeled,
                "a compile or build failure must be recorded as harness, not as the intended oracle")
        if contract.get("evaluator") == "frozen-check":
            dry_at = next((event.get("at_ns") for event in events
                           if event.get("kind") == "runner" and event.get("step") == "dry-run"
                           and event.get("exit") == 0), None)
            add("baseline_dry_run_before_freeze",
                dry_at is not None and (freeze_at is None or dry_at < freeze_at),
                "freeze a frozen-check only after a recorded baseline dry-run")
            dry = record.get("baseline_dry_run") or {}
            if contract.get("decision") == "correctness":
                add("correctness_dry_run_failed",
                    dry.get("correct") is False and dry.get("failure_kind") == "oracle",
                    "a correctness dry-run must fail on the baseline with the intended oracle")
            if contract.get("decision") == "performance":
                add("performance_dry_run_passed_workload_oracle",
                    dry.get("workload_ok") is True,
                    "a performance dry-run must pass the workload oracle")
                timed = [item for item in evaluations if item.get("correct") is True]
                add("performance_evaluations_record_workload_oracle",
                    bool(timed) and all(item.get("workload_ok") is True for item in timed),
                    "a passing performance evaluation must record that the workload oracle passed")
                repeats = int((contract.get("check") or {}).get("repeats")
                              or (contract.get("budget") or {}).get("noise_repeats") or 1)
                sampled = [item for item in evaluations if item.get("samples_ns")]
                add("performance_evaluations_repeat_samples",
                    bool(sampled) and all(len(item.get("samples_ns") or []) >= repeats for item in sampled),
                    "a performance evaluation must keep at least noise_repeats samples")
                reports = list(record.get("evaluation_reports") or evaluations)
                timed_reports = [item for item in reports if item.get("correct") is True]
                if contract_changes_state_reads(contract):
                    add("performance_evaluations_record_query_only",
                        bool(timed_reports) and all(item.get("query_only_ok") is True for item in timed_reports),
                        "a passing performance state-read evaluation must record executed query-only diagnostic snapshot reads")
                if contract_needs_unfiltered_issues(contract):
                    add("performance_evaluations_record_unfiltered",
                        bool(timed_reports) and all(item.get("unfiltered_ok") is True for item in timed_reports),
                        "a passing unfiltered issues evaluation must record executed unfiltered issues checks")
                    add("performance_evaluations_record_history",
                        bool(timed_reports) and all(item.get("history_ok") is True for item in timed_reports),
                        "a passing unfiltered issues evaluation must record executed History sample checks")
                    add("performance_evaluations_record_network",
                        bool(timed_reports) and all(item.get("network_ok") is True for item in timed_reports),
                        "a passing unfiltered issues evaluation must record executed issues network diagnosis checks")
    unrecovered_invalid = False
    last_invalid_reason = ""
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "verdict":
            continue
        output = event.get("output") or {}
        status = output.get("status")
        if status == "INVALID_EVIDENCE":
            unrecovered_invalid = True
            last_invalid_reason = str(output.get("reason") or "")
        elif status:
            unrecovered_invalid = False
    if unrecovered_invalid:
        add("verdict_evidence_complete", False,
            "a verdict must use the full evaluate JSON; unrecovered INVALID_EVIDENCE is a process gap"
            + (f": {last_invalid_reason}" if last_invalid_reason else ""))
    unexpected = []
    pending_inspect = False
    pending_dry_run = False
    pending_discover = False
    pending_restart = False
    pending_debug_notes = {}
    recovered_paths = recovered_checked_refusals(record, events)
    for index, event in enumerate(events):
        if index in recovered_paths:
            continue
        if event.get("kind") != "runner":
            continue
        step = event.get("step")
        exit_code = event.get("exit")
        if step == "inspect-patch":
            if exit_code not in (0, None):
                pending_inspect = True
            else:
                pending_inspect = False
            continue
        if step == "dry-run":
            if exit_code not in (0, None):
                pending_dry_run = True
            else:
                pending_dry_run = False
            continue
        if step == "discover":
            if exit_code not in (0, None):
                pending_discover = True
            else:
                pending_discover = False
            continue
        if step == "debug-note":
            note_step = str((event.get("input") or {}).get("step") or "debug-note")
            if exit_code not in (0, None):
                pending_debug_notes[note_step] = True
            else:
                pending_debug_notes[note_step] = False
            continue
        if step == "restart-check":
            if exit_code not in (0, None):
                pending_restart = True
            else:
                pending_restart = False
            continue
        if exit_code in (0, None):
            continue
        if step in {"evaluate", "verdict", "measure-ledger", "slow-loop", "yardstick"}:
            continue
        if (step == "handoff" and exit_code == 1 and event.get("error") == PENDING_HANDOFF
                and (event.get("input") or {}).get("current") is True):
            # A protected lookup while still live remains visible in trace diagnostics.
            continue
        unexpected.append(step or "runner")
    if pending_inspect:
        unexpected.append("inspect-patch")
    if pending_dry_run:
        unexpected.append("dry-run")
    if pending_discover:
        unexpected.append("discover")
    if pending_restart:
        unexpected.append("restart-check")
    unexpected.extend(
        "debug-note" for pending in pending_debug_notes.values() if pending)
    add("runner_commands_succeeded", not unexpected,
        "debug rounds must not hide a refused runner command such as an unknown debug-note")
    gaps = [row for row in checks if not row["ok"]]
    scorecard = evaluate_method_scorecard(record, events)
    return {
        "round_key": record.get("round_key"),
        "baseline": record.get("baseline"),
        "outcome": record.get("status"),
        "product_outcome": record.get("status"),
        "debug": True,
        "event_count": len(events),
        "recovered_checked_refusals": len(recovered_paths),
        "runner_steps": runner_steps,
        "agent_steps": agent_steps,
        "evaluations": evaluations,
        "checks": checks,
        "gaps": gaps,
        "process_ok": not gaps,
        "worked_as_expected": not gaps,
        "method_scorecard": scorecard,
        "method_ok": scorecard["method_ok"],
        "note": "This report evaluates the DuoDiscover process and whether measurement evidence can be explained. process_ok is not a product gain. product_outcome is the round result. method_ok compares this round with the paper method thresholds. Paper benchmark numbers are reference only.",
    }


def write_debug_report(record):
    report = evaluate_debug_round(record)
    path = debug_dir(record)
    path.mkdir(parents=True, exist_ok=True)
    (path / "debug-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# DuoDiscover DuoDiscover report",
        "",
        f"- round_key: `{report['round_key']}`",
        f"- baseline: `{report['baseline']}`",
        f"- outcome: `{report['outcome']}`",
        f"- product_outcome: `{report['product_outcome']}`",
        f"- events: {report['event_count']}",
        f"- process_ok: {str(report['process_ok']).lower()}",
        f"- worked_as_expected: {str(report['worked_as_expected']).lower()}",
        f"- method_ok: {str(report.get('method_ok')).lower()}",
        "",
        "## Checks",
        "",
    ]
    for row in report["checks"]:
        mark = "PASS" if row["ok"] else "GAP"
        lines.append(f"- {mark}: {row['name']} — {row['detail']}")
    if report["gaps"]:
        lines.extend(["", "## Gaps", ""])
        for row in report["gaps"]:
            lines.append(f"- {row['name']}: {row['detail']}")
    scorecard = report.get("method_scorecard") or {}
    lines.extend(["", "## Method scorecard", ""])
    for row in scorecard.get("items") or []:
        lines.append(f"- {row['status']}: {row['name']} — {row['detail']}")
    lines.extend([
        "",
        scorecard.get("note") or "",
        (scorecard.get("paper_reference") or {}).get("note") or "",
        "",
        report["note"],
        "",
    ])
    (path / "debug-report.md").write_text("\n".join(lines), encoding="utf-8")
    last = STATE_DIR / "last-debug-report.json"
    last.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    record["debug_report"] = {
        "path": str(path / "debug-report.json"),
        "worked_as_expected": report["worked_as_expected"],
        "gap_count": len(report["gaps"]),
    }
    return report


def debug_note_mapping(payload):
    return payload if isinstance(payload, dict) else {}


def require_debug_note(step, output, payload_input=None):
    data = debug_note_mapping(output)
    data_in = debug_note_mapping(payload_input)
    if step == "source_ci_inspection":
        checked = {str(item) for item in (data.get("checked") or []) if item}
        if not (checked & {"ci-tests", "source_tests", "recent_ci"}):
            raise SystemExit("source_ci_inspection needs checked ci-tests, source_tests or recent_ci")
        if not str(data.get("evidence") or "").strip():
            raise SystemExit("source_ci_inspection needs evidence of tests or CI")
        return
    if step == "recent_source_inspection":
        files = named_strings(data.get("recent_source_files"))
        readers = named_strings(data.get("compared_readers"))
        if not files or len(set(readers)) < 2:
            raise SystemExit("recent_source_inspection needs recent_source_files and at least two compared_readers")
        fact = str(data.get("fact") or "")
        evidence = str(data.get("evidence") or "")
        named = fact + "\n" + evidence
        missing = [reader for reader in readers if reader not in named]
        if missing:
            raise SystemExit("recent_source_inspection compared_readers must be named as readers of the same fact"
                             " in fact or evidence. Missing: " + ", ".join(missing))
        return
    if step == "related_skills":
        skills = named_strings(
            data.get("skills") or data.get("related_skills")
            or data_in.get("skills") or data_in.get("related_skills"))
        if not skills:
            raise SystemExit("related_skills needs the skills considered for this round")
        return
    if step == "family_or_cost_comparison":
        compared = named_strings(data.get("families") or data.get("compared"))
        if len(set(compared)) < 2:
            raise SystemExit("family_or_cost_comparison needs at least two compared families or costs")
        return
    if step == "lead_catalog":
        leads = data.get("leads")
        if not isinstance(leads, list) or len(leads) < 3:
            raise SystemExit("lead_catalog needs at least three leads")


def debug_note_complete(step, output, payload_input=None):
    try:
        require_debug_note(step, output, payload_input)
    except SystemExit:
        return False
    return True


def cmd_debug_note(args):
    record = review_record(args)
    if record.get("finished_at"):
        raise SystemExit("no live DuoDiscover DuoDiscover round")
    bind_trace(record)
    if (args.step not in DEBUG_AGENT_STEPS and args.step not in DEBUG_OPTIONAL_STEPS
            and not args.step.startswith("agent_")):
        raise SystemExit("unknown debug step")
    output = parse_debug_payload(args.output)
    if args.step in DEBUG_AGENT_STEPS:
        require_debug_note(args.step, output, parse_debug_payload(args.input))
    append_debug_event(record, {
        "at_ns": time.time_ns(),
        "kind": "agent",
        "step": args.step,
        "input": parse_debug_payload(args.input),
        "output": output,
        "note": args.note,
    })
    print(json.dumps({"status": "RECORDED", "step": args.step, "round_key": record["round_key"]}, indent=2))
    return 0


def cmd_debug_report(args):
    with state_lock():
        record = review_record(args)
        report = write_debug_report(record)
        save_record(record)
    print(json.dumps(report, indent=2))
    return 0


def recovered_dry_runs(events):
    recovered = []
    pending = False
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "dry-run":
            continue
        if event.get("exit") not in (0, None):
            # A missing required contract field is an invocation error,
            # not evidence that allowed paths overlapped the oracle.
            if str(event.get("error") or "").startswith("contract missing fields:"):
                continue
            pending = True
        elif pending:
            recovered.append({"later_status": "DRY_RUN"})
            pending = False
    return recovered


def recovered_discovers(events):
    recovered = []
    pending = []
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "discover":
            continue
        if event.get("exit") not in (0, None):
            pending.append(str(event.get("error") or "discover refused"))
        elif pending:
            recovered.append({"later_status": "DISCOVERED", "errors": pending})
            pending = []
    return recovered


def recovered_debug_notes(events):
    recovered = []
    pending = {}
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "debug-note":
            continue
        note_step = str((event.get("input") or {}).get("step") or "debug-note")
        if event.get("exit") not in (0, None):
            pending[note_step] = True
        elif pending.get(note_step):
            recovered.append({"step": note_step, "later_status": "RECORDED"})
            pending[note_step] = False
    return recovered


def recovered_inspect_patches(events):
    recovered = []
    pending = False
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "inspect-patch":
            continue
        if event.get("exit") not in (0, None):
            # A checkout that is not the round baseline is an identity refusal,
            # not evidence that the patch lacked a/ and b/ prefixes.
            if event.get("error") == NO_STARTED_ROUND:
                continue
            pending = True
        elif pending:
            recovered.append({"later_status": "ACCEPTED"})
            pending = False
    return recovered


def recovered_invalid_verdicts(events):
    recovered = []
    pending = None
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "verdict":
            continue
        output = event.get("output") or {}
        status = output.get("status")
        if status == "INVALID_EVIDENCE":
            pending = {
                "reason": output.get("reason"),
                "status": status,
            }
        elif status and pending is not None:
            recovered.append({
                "invalid_reason": pending.get("reason"),
                "later_status": status,
            })
            pending = None
    return recovered


def proposal_for_gap(gap):
    name = gap.get("name") or ""
    detail = gap.get("detail") or ""
    mapping = {
        "verdict_evidence_complete": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "proposal": "Keep unrecovered truncated or incomplete verdict JSON as a process gap. Do not treat a later complete verdict as still blocked by an earlier refused screening verdict.",
        },
        "runner_commands_succeeded": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
            ],
            "proposal": "Record refused runner commands and repair the skill or runner step that caused the refusal.",
        },
        "agent_source_ci_inspection": {
            "paths": [".agents/skills/boxweave-duodiscover/SKILL.md"],
            "proposal": "Require the missing discovery note before freeze, or narrow the required note if the round could not collect it.",
        },
        "agent_recent_source_inspection": {
            "paths": [".agents/skills/boxweave-duodiscover/SKILL.md"],
            "proposal": "Require the missing recent-source comparison note before freeze.",
        },
        "agent_related_skills": {
            "paths": [".agents/skills/boxweave-duodiscover/SKILL.md"],
            "proposal": "Require the missing related-skills note before freeze.",
        },
        "agent_family_or_cost_comparison": {
            "paths": [".agents/skills/boxweave-duodiscover/SKILL.md"],
            "proposal": "Require the missing family or cost comparison before freeze.",
        },
        "agent_lead_catalog": {
            "paths": [".agents/skills/boxweave-duodiscover/SKILL.md"],
            "proposal": "Require the missing lead-catalog note before freeze, after surveying several surfaces.",
        },
        "opportunity_has_lead_catalog": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "proposal": "Refuse discover until the opportunity records a multi-surface lead catalog.",
        },
        "opportunity_has_defect_inspection": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "proposal": "Refuse discover until the opportunity records an observed defect inspection. Unobserved is not none found.",
        },
        "opportunity_has_recent_source_inspection": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "proposal": "Refuse discover until recently changed product files were read and sibling readers of the chosen fact were compared.",
        },
        "inventory_recorded": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
            ],
            "proposal": "Keep inventory on the recorded round, including a matching pre-start inventory.",
        },
        "inventory_listed_recent_product_files": {
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "proposal": "Keep walking first-parent history until inventory lists recently changed product files. A skill-only streak is not an empty survey.",
        },
        "baseline_dry_run_before_freeze": {
            "paths": [".agents/skills/boxweave-duodiscover/scripts/round.py"],
            "proposal": "Refuse freeze until the matching baseline dry-run is recorded.",
        },
    }
    chosen = mapping.get(name, {
        "paths": [
            ".agents/skills/boxweave-duodiscover/SKILL.md",
            ".agents/skills/boxweave-duodiscover/scripts/round.py",
            "scripts/test_bwdev_duodiscover.py",
        ],
        "proposal": "Repair the DuoDiscover skill, runner or tests so this recorded gap cannot recur.",
    })
    return {
        "id": name or "process_gap",
        "kind": "process_gap",
        "evidence": detail,
        "proposal": chosen["proposal"],
        "paths": chosen["paths"],
        "apply": True,
    }


def candidate_patch_texts(events):
    texts = []
    for event in events:
        if event.get("kind") != "runner" or event.get("step") not in {"inspect-patch", "evaluate"}:
            continue
        contents = (event.get("input") or {}).get("patch_contents")
        if isinstance(contents, str) and contents.strip():
            texts.append(contents)
        elif contents:
            texts.append(json.dumps(contents))
    return texts


def frozen_oracle_text(record):
    contract = record.get("contract") or {}
    check = contract.get("check") or {}
    for key in ("workload_oracle_path", "workload_oracle"):
        text = read_text_if_file(check.get(key))
        if text:
            return text
    if contract.get("decision") == "correctness":
        for key in ("frozen_path", "source"):
            text = read_text_if_file(check.get(key))
            if text:
                return text
    return ""


PATCH_EXPORTED = re.compile(r"\b([A-Z][A-Za-z0-9_]{3,})\b")
HUNK_FUNC = re.compile(r"^@@ .* @@ func (?:\([^)]+\) )?([A-Za-z_][A-Za-z0-9_]*)\(")
HUNK_TYPE = re.compile(r"^@@ .* @@ type ([A-Za-z_][A-Za-z0-9_]*)\b")
TYPE_OR_FUNC_DEF = re.compile(r"\b(?:func|type)\s+(?:\([^)]+\)\s+)?([A-Za-z_][A-Za-z0-9_]*)")
GENERIC_PATCH_SYMBOLS = {
    "Name", "Tests", "Error", "String", "Count", "True", "False", "Type",
    "EXISTS", "NULL", "SELECT", "FROM", "WHERE", "SUCCEEDED", "FAILED",
    "LIMIT", "OFFSET", "ORDER", "GROUP", "HAVING", "JOIN", "LEFT", "INNER",
    "INTO", "VALUES", "UPDATE", "DELETE", "INSERT", "AND", "NOT",
}


def patch_touched_exported_names(patch_text):
    return patch_changed_symbols(patch_text)


FUNC_LINE = re.compile(r"\bfunc (?:\([^)]+\) )?([A-Za-z_][A-Za-z0-9_]*)\(")


_REPO_FUNC_OR_TYPE = None


def repo_func_or_type_names():
    global _REPO_FUNC_OR_TYPE
    if _REPO_FUNC_OR_TYPE is not None:
        return _REPO_FUNC_OR_TYPE
    names = set()
    pattern = re.compile(r"^(?:func (?:\([^)]+\) )?([A-Za-z_][A-Za-z0-9_]*)\(|type ([A-Za-z_][A-Za-z0-9_]*)\b)", re.M)
    for folder in ("internal", "cmd"):
        root = ROOT / folder
        if not root.is_dir():
            continue
        for path in root.rglob("*.go"):
            if path.name.endswith("_test.go"):
                continue
            for func_name, type_name in pattern.findall(path.read_text(encoding="utf-8", errors="replace")):
                if func_name:
                    names.add(func_name)
                if type_name:
                    names.add(type_name)
    _REPO_FUNC_OR_TYPE = names
    return names


def repo_defines_func_or_type(name):
    return bool(name) and name not in GENERIC_PATCH_SYMBOLS and name in repo_func_or_type_names()


def patch_changed_symbols(patch_text):
    names = set()
    current_func = None

    def keep(name, defined=False):
        if not name or name in GENERIC_PATCH_SYMBOLS:
            return
        if defined or repo_defines_func_or_type(name):
            names.add(name)

    for line in (patch_text or "").splitlines():
        if line.startswith("@@"):
            match = HUNK_FUNC.search(line) or HUNK_TYPE.search(line)
            current_func = match.group(1) if match else None
            continue
        if line.startswith(("+++", "---")):
            continue
        raw = line[1:] if line.startswith(("+", "-", " ")) else line
        body = raw.strip()
        func_match = FUNC_LINE.search(body)
        if func_match and not body.startswith("//"):
            current_func = func_match.group(1)
        if not line.startswith(("+", "-")):
            continue
        if not body or body.startswith("//") or body.startswith("#"):
            continue
        if current_func:
            keep(current_func, defined=True)
        for name in TYPE_OR_FUNC_DEF.findall(body):
            keep(name, defined=True)
    return names


def go_function_bodies(text):
    matches = list(GO_FUNC_DEF.finditer(text or ""))
    rows = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        rows.append((match.group(1), text[start:end]))
    return rows


def symbol_referenced(text, name):
    return bool(re.search(r"\b" + re.escape(name) + r"\b", text or ""))


GO_NON_CODE = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|`[^`]*`|\'(?:\\.|[^\'\\\n])*\'')
GO_METHOD = re.compile(r"\bfunc\s+\((?:\w+\s+)?\*?(\w+)\)\s+(\w+)\s*\(")


def correctness_sibling_readers(contract, patch_text):
    names = patch_changed_symbols(patch_text)
    if not names:
        return []
    allowed = contract.get("allowed_paths") or []
    packages = {Path(path).parent for path in allowed if str(path).endswith(".go")}
    exported = {name for name in names if name[0].isupper()}
    receivers = {}
    for receiver, method in GO_METHOD.findall(patch_text):
        receivers.setdefault(method, set()).add(receiver)
    covered = set(allowed) | set(contract.get("oracle_paths") or [])
    hits = []
    for folder in ("internal", "cmd"):
        root = ROOT / folder
        if not root.is_dir():
            continue
        for path in root.rglob("*.go"):
            rel = str(path.relative_to(ROOT))
            if rel.endswith("_test.go") or rel in covered:
                continue
            visible = names if not packages or Path(rel).parent in packages else exported
            if not visible:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if not any(name in text for name in visible):
                continue
            code = GO_NON_CODE.sub(" ", text)
            symbols = sorted(name for name in visible if symbol_referenced(code, name))
            if not symbols:
                continue
            # A different local method can explain an unqualified name match.
            # Keep it for manual inspection. Text search cannot resolve Go types.
            collisions = {name for receiver, name in GO_METHOD.findall(code)
                          if name in receivers and receiver not in receivers[name]
                          and not any(symbol_referenced(code, t) for t in receivers[name])}
            functions = [func for func, body in go_function_bodies(code)
                         if any(symbol_referenced(body, name) for name in symbols)]
            hits.append({"path": rel, "functions": functions, "symbols": symbols,
                         "ambiguous": collisions.issuperset(symbols)})
    return hits


def sibling_review_gaps(oracle_text, readers):
    gaps = oracle_covers_sibling_readers(oracle_text, [r for r in readers if not r.get("ambiguous")])
    return gaps, sorted(r["path"] for r in readers if r.get("ambiguous"))


def correctness_sibling_reader_files(contract, patch_text):
    return [row["path"] for row in correctness_sibling_readers(contract, patch_text)]


def _strip_dead_oracle_regions(source):
    source = re.sub(r"(?ms)^([ \t]*)if\s+(?:False|0)\s*:\n(?:\1[ \t]+.*\n?)*", "\n", source)
    source = re.sub(r"(?s)if\s+(?:false|0)\s*\{.*?\}", " ", source)
    source = re.sub(r"(?s)\bif\s+false\s*\{.*?\}", " ", source)
    return source


_EXIT_CALL = re.compile(
    r"(?m)^([ \t]*)(?:sys\.exit|os\._exit|os\.Exit|raise\s+SystemExit)\s*\("
)


def _truncate_after_exit(block):
    match = _EXIT_CALL.search(block or "")
    if not match:
        return block or ""
    return (block or "")[:match.start()]


def _indent_width(line):
    return len(line) - len(line.lstrip(" \t"))


def _split_local_functions(code):
    lines = (code or "").splitlines(True)
    n = len(lines)
    spans = []
    i = 0
    while i < n:
        line = lines[i]
        py = re.match(r"^([ \t]*)def\s+([A-Za-z_]\w*)\s*\(", line)
        go = re.match(r"^([ \t]*)func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\(", line)
        if py:
            indent = _indent_width(line)
            start = i
            end = i + 1
            while end < n and (not lines[end].strip() or _indent_width(lines[end]) > indent):
                end += 1
            spans.append((start, end, py.group(2), "py", indent))
            i += 1
            continue
        if go:
            start = i
            depth = line.count("{") - line.count("}")
            end = i + 1
            while end < n and depth > 0:
                depth += lines[end].count("{") - lines[end].count("}")
                end += 1
            spans.append((start, end, go.group(2), "go", 0))
            i += 1
            continue
        i += 1
    occupied = [False] * n
    functions = {}
    for start, end, name, kind, indent in spans:
        for idx in range(start, end):
            occupied[idx] = True
        body = [lines[start]]
        j = start + 1
        while j < end:
            nested_py = re.match(r"^([ \t]*)def\s+[A-Za-z_]\w*\s*\(", lines[j])
            nested_go = re.match(r"^([ \t]*)func\s+(?:\([^)]*\)\s*)?[A-Za-z_]\w*\s*\(", lines[j])
            if kind == "py" and nested_py and _indent_width(lines[j]) > indent:
                nested_indent = _indent_width(lines[j])
                j += 1
                while j < end and (not lines[j].strip() or _indent_width(lines[j]) > nested_indent):
                    j += 1
                continue
            if kind == "go" and nested_go:
                depth = lines[j].count("{") - lines[j].count("}")
                j += 1
                while j < end and depth > 0:
                    depth += lines[j].count("{") - lines[j].count("}")
                    j += 1
                continue
            body.append(lines[j])
            j += 1
        functions[name] = _truncate_after_exit("".join(body))
    module = "".join(line for idx, line in enumerate(lines) if not occupied[idx])
    return _truncate_after_exit(module), functions


def _reachable_oracle_code(code):
    module, functions = _split_local_functions(code)
    reachable = [module]
    pending = []
    seen = set()

    def collect_calls(text):
        names = []
        for match in re.finditer(r"(?:(?P<qual>[A-Za-z_]\w*)\.)?(?P<name>[A-Za-z_]\w*)\s*\(", text or ""):
            names.append(match.group("name"))
        return names

    for name in collect_calls(module):
        if name in functions and name not in seen:
            pending.append(name)
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        body = functions.get(name) or ""
        reachable.append(body)
        for called in collect_calls(body):
            if called in functions and called not in seen:
                pending.append(called)
    return "\n".join(reachable)


def oracle_covers_sibling_readers(oracle_text, sibling_readers):
    # A call site is a review lead only. Execution needs a separate replay.
    source = oracle_text or ""
    source = re.sub(r"(?m)^\s*(?:'''|\"\"\")\s*$", "", source)
    code = re.sub(r'(?m)//[^\n]*|#[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|' + r"'(?:\\.|[^'\\\n])*'|[\x60][^\x60]*[\x60]", " ", source)
    code = _strip_dead_oracle_regions(code)
    local_defs = set(re.findall(r"\b(?:def|func)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\(", code))
    code = _reachable_oracle_code(code)
    code = re.sub(r"\b(?:def|func)\s+(?:\([^)]*\)\s*)?\w+\s*\(", "", code)
    calls = set()
    for match in re.finditer(r"(?:(?P<qual>[A-Za-z_]\w*)\.)?(?P<name>[A-Za-z_]\w*)\s*\(", code):
        name = match.group("name")
        if match.group("qual") or name not in local_defs:
            calls.add(name)
    missing = []
    for row in sibling_readers:
        if isinstance(row, str):
            rel, functions = row, []
        else:
            rel = str(row.get("path") or "")
            functions = [str(name) for name in (row.get("functions") or []) if name]
        if not rel:
            continue
        symbols = [] if isinstance(row, str) else row.get("symbols") or []
        if calls.intersection(functions + symbols):
            continue
        if "activityNetworkBindingIssues" in symbols and "n3NetworkIssuesForBox" in calls:
            continue
        exported = []
        for name in symbols:
            if name and name[0].islower():
                exported.append(name[0].upper() + name[1:])
        if calls.intersection(exported):
            continue
        wrappers = {
            "checkCreatePinRepairTx": ("CheckCreatePinRepair",),
            "createPinRepairStatusTx": ("CreatePinRepairStatus", "CheckCreatePinRepair"),
            "admitScoped": ("AdmitScoped",),
            "validateEnvironmentAdmissionTx": ("AdmitScoped",),
            "readScopedCreateOriginalTxAuthority": ("AdmitScoped",),
        }
        if any(wrapper in calls for name in list(functions) + symbols for wrapper in wrappers.get(name, ())):
            continue
        missing.append(rel)
    return missing


# Guidance is read-only. It does not extend the repair scope or score a product.
DIMENSION_GUIDES = {
    "D1": "discovery.md", "D2": "exploration.md", "D3": "memory.md",
    "D4": "acceptance.md", "D5": "cost.md", "D6": "signals.md", "D7": "adaptation.md",
}


def maintenance_guides(findings):
    """Route named observations, keeping notes distinct from proposed repairs."""
    grouped = {}
    for row in findings:
        name = row["id"]
        if name in {"repair_population_review", "reconfirmed_patch", "reselected_last_handoff_topic", "handoff_written"}:
            dimension = "D3"
        elif name == "ambiguous_sibling_method":
            dimension = "D4"
        elif name in {"method_cost_ratio", "method_true_evaluation_cost"}:
            dimension = "D5"
        elif name.startswith("agent_source_ci_inspection") or name in {"inventory_recorded", "inventory_source_checks"}:
            dimension = "D6"
        elif name.startswith(("agent_recent_source_inspection", "agent_lead_catalog")) or name in {
                      "discovery_stop_review", "narrow_lead_catalog",
                      "opportunity_has_lead_catalog", "rejected_leads_recorded",
                      "missing_recent_source_inspection", "method_discovery_recent_source",
                      "opportunity_has_recent_source_inspection", "compared_readers_not_chosen_fact"}:
            dimension = "D2"
        elif name.startswith("agent_family_or_cost_comparison") or name in {
                      "missing_defect_inspection", "blocked_inspection_chose_latency",
                      "skipped_reproduced_defect", "skipped_unexcluded_defect", "tests_only_none_found",
                      "opportunity_has_defect_inspection", "method_discovery_defect_inspection"}:
            dimension = "D1"
        elif name.startswith(("method_fidelity", "method_dual_loop", "method_yardstick", "method_fallback",
                              "recovered_", "runner_commands", "trace_failure")):
            dimension = "D7"
        elif ("oracle" in name or name.startswith(("baseline_", "completed_", "topic_closeout",
              "performance_", "correctness_", "verdict_", "noise_", "method_noise", "method_confirmation",
              "freeze_", "method_freeze", "failed_evaluation"))):
            dimension = "D4"
        else:
            continue
        bucket = grouped.setdefault(dimension, {"guide": "references/" + DIMENSION_GUIDES[dimension],
                                                "proposals": [], "notes": []})
        bucket["proposals" if row.get("apply") else "notes"].append(name)
    return grouped


def evaluate_self_review(record):
    report = evaluate_debug_round(record)
    events = load_debug_events(record)
    findings = [proposal_for_gap(gap) for gap in report.get("gaps") or []
                if gap["name"] not in {"trace_from_start", "runner_exceptions"}]
    diagnostics = trace_diagnostics(record, events)
    if diagnostics["inventory_failures"]:
        findings.append({
            "id": "inventory_source_checks", "kind": "diagnostic", "apply": False,
            "evidence": diagnostics["inventory_failures"],
            "proposal": "Inspect failed or incomplete inventory checks separately from runner exits. "
                        "Check the original operation and remaining processes before retrying.",
        })
    if diagnostics["failure_count"]:
        findings.append({
            "id": "trace_failure_review",
            "kind": "diagnostic",
            "apply": False,
            "evidence": diagnostics["recent_failures"],
            "proposal": "Check the first failure against the command contract. Reproduce suspected method defects "
                        "with a passing control. A later invocation alone does not prove recovery.",
            "paths": [".agents/skills/boxweave-duodiscover/references/round-details.md"],
        })
    contract = record.get("contract") or {}
    oracle_text = frozen_oracle_text(record)
    patch_text = "\n".join(candidate_patch_texts(events))
    query_only_ok = oracle_covers_query_only(oracle_text)
    executed_query_only = any(
        item.get("query_only_ok") is True for item in (record.get("evaluation_reports") or [])
    )
    if (contract_changes_state_reads(contract) and contract.get("decision") == "performance"
            and (not query_only_ok or not executed_query_only)):
        findings.append({
            "id": "oracle_missed_query_only_reads",
            "kind": "evaluation_gap",
            "evidence": "The frozen performance oracle does not call OpenDiagnosticSnapshot, or the round recorded no executed query-only diagnostic snapshot read.",
            "proposal": "Require the workload oracle to call OpenDiagnosticSnapshot and record query_only_ok whenever a candidate may change a state read. A writable evaluation store or a source comment is not enough.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    orphan_ok = oracle_covers_orphan_bindings(oracle_text)
    patch_changes_orphans = bool(patch_text) and (
        "activityOrphanNetworkBindings" in patch_text or "NETWORK_ORPHAN_BINDING" in patch_text
        or "activity_network_issues.go" in patch_text
    )
    history_ok = oracle_covers_history(oracle_text)
    network_ok = oracle_covers_issues_network_diagnosis(oracle_text)
    executed_history = any(
        item.get("history_ok") is True for item in (record.get("evaluation_reports") or [])
    )
    executed_network = any(
        item.get("network_ok") is True for item in (record.get("evaluation_reports") or [])
    )
    if (contract.get("decision") == "performance" and contract_needs_unfiltered_issues(contract)
            and (not history_ok or not executed_history)):
        findings.append({
            "id": "oracle_missed_history_sample",
            "kind": "evaluation_gap",
            "evidence": "The frozen unfiltered issues oracle does not check History sample rows, or the round recorded no executed History check.",
            "proposal": "Require an unfiltered issues oracle to check History sample membership or order and record history_ok. An issues-page check alone cannot prove History stayed intact.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    if (contract.get("decision") == "performance" and contract_needs_unfiltered_issues(contract)
            and (not network_ok or not executed_network)):
        findings.append({
            "id": "oracle_missed_issues_network_diagnosis",
            "kind": "evaluation_gap",
            "evidence": "The frozen unfiltered issues oracle does not check issues network diagnosis, or the round recorded no executed network check.",
            "proposal": "Require an unfiltered issues oracle to cover issues network diagnosis and record network_ok. An owned-Box binding check is not a substitute for that path.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    if (contract.get("decision") == "performance"
            and (contract_changes_issues_network_diagnosis(contract) or patch_changes_orphans)
            and not orphan_ok):
        findings.append({
            "id": "oracle_missed_orphan_bindings",
            "kind": "evaluation_gap",
            "evidence": "The confirmed candidate can change issues network diagnosis, including orphan Create grouping, and the frozen oracle does not cover orphan binding diagnosis.",
            "proposal": "Require the workload oracle to cover orphan binding diagnosis whenever allowed paths include issues network diagnosis. An owned-Box binding check is not a substitute for that orphan path.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    sibling_readers = []
    if contract.get("decision") == "correctness" and patch_text:
        sibling_readers = correctness_sibling_readers(contract, patch_text)
        missing_siblings, ambiguous = sibling_review_gaps(oracle_text, sibling_readers)
        if ambiguous:
            findings.append({
                "id": "ambiguous_sibling_method", "kind": "diagnostic", "apply": False,
                "evidence": ambiguous,
                "proposal": "Check the Go receiver and actual caller before inferring missing coverage "
                            "from a method with the same name on another type.",
            })
        lineage_readers = {
            "createNameLineageOK", "createNameLineageFromProject",
            "issuesRenameChainReaches", "CreateLineageCurrent",
            "activityNetworkBindingIssues",
        }
        if (lineage_readers & patch_changed_symbols(patch_text)
                and "readLifecycleRecoveryPin" not in (oracle_text or "")
                and "internal/state/lifecycle_recovery_pin.go" not in missing_siblings):
            missing_siblings = list(missing_siblings) + ["internal/state/lifecycle_recovery_pin.go"]
        if ("CreateLineageCurrent" in patch_changed_symbols(patch_text)
                and "CreateLineageCurrent" not in (oracle_text or "")
                and "ReadNativeNetworkLedger" not in (oracle_text or "")
                and "internal/control/network_native_activity.go" not in missing_siblings):
            missing_siblings = list(missing_siblings) + ["internal/control/network_native_activity.go"]
        oracle_lower = (oracle_text or "").lower()
        if (("lifecycle_recovery_pin.go" in (patch_text or "")
                or "readLifecycleRecoveryPin" in patch_changed_symbols(patch_text))
                and ("leftover" not in oracle_lower or "owned" not in oracle_lower
                     or "historical" not in oracle_lower)):
            findings.append({
                "id": "recovery_pin_oracle_missed_historical_resource",
                "kind": "evaluation_gap",
                "evidence": "The confirmed recovery-pin candidate can change leftover owned create-time names or historical operation resources after a completed rename, and the frozen check does not cover both of those cases.",
                "proposal": "A recovery-pin correctness oracle must refuse leftover owned create-time names after a later successful rename, and must keep a historical operation resource PINNED after a completed rename whose owned name is the chain end. Treating the historical create-time resource as leftover after RenameOwnedBox hides that recovery break.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        oracle_lower = (oracle_text or "").lower()
        ownership_changed = (
            "operation_recover.go" in (patch_text or "")
            or "RecoveryBoxResourceMatches" in patch_changed_symbols(patch_text)
            or "readRecoveryTarget" in patch_changed_symbols(patch_text)
        )
        if ownership_changed and (
                "leftover" not in oracle_lower or "owned" not in oracle_lower
                or ("never-renamed" not in oracle_lower and "never renamed" not in oracle_lower)
                or ("without a create original" not in oracle_lower
                    and "no create original" not in oracle_lower
                    and "RegisterOwnedBox" not in (oracle_text or ""))
                or "ReadRecoveryTarget" not in (oracle_text or "")
                or "RecoveryWitnessDigest" not in (oracle_text or "")):
            findings.append({
                "id": "recovery_ownership_oracle_missed_legacy_never_renamed",
                "kind": "evaluation_gap",
                "evidence": "The confirmed recovery-ownership candidate can change RecoveryBoxResourceMatches, readRecoveryTarget or RecoveryTarget, and the frozen check does not keep never-renamed recovery matching without a create original, ReadRecoveryTarget, or RecoveryWitnessDigest.",
                "proposal": "A recovery-ownership correctness oracle must refuse leftover owned create-time names after a later successful rename, keep historical recovery ownership after a completed rename, keep never-renamed recovery matching both with create lineage and without a create original, read leftover ownership through ReadRecoveryTarget, and keep RecoveryWitnessDigest stable. Requiring createNameLineageOK for every current-name match breaks legacy recovery fixtures that RegisterOwnedBox without a create original. Adding a RecoveryTarget field without json:\"-\" changes RecoveryWitnessDigest and diagnostic original digest.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        pin_repair_changed = (
            "network_pin_repair.go" in (patch_text or "")
            or "network_pin_repair_check.go" in (patch_text or "")
            or "createPinRepairStatusTx" in patch_changed_symbols(patch_text)
            or "CreatePinRepairStatus" in patch_changed_symbols(patch_text)
        )
        admission_changed = leftover_admission_fact(
            contract.get("title"), contract.get("workload"),
            contract.get("repaired_behavior"), oracle_text, patch_text) or (
            leftover_rename_fact(
                contract.get("title"), contract.get("workload"),
                contract.get("repaired_behavior"), oracle_text)
            and any(path in (patch_text or "") for path in (
                "internal/state/store.go",
                "internal/state/environment_images.go",
                "internal/state/network_scoped_create.go",
                "internal/state/file_transfer_admission.go",
                "internal/state/network_peer_scoped_admission.go",
            )))
        occupancy_changed = leftover_occupancy_fact(
            contract.get("title"), contract.get("workload"),
            contract.get("repaired_behavior"), oracle_text, patch_text) or (
            "leftoverRenameTargetOccupied" in (patch_text or ""))
        executed_occupancy = any(
            occupancy_execution_complete(item)
            for item in (record.get("evaluation_reports") or [])
        ) or occupancy_execution_complete(record.get("baseline_dry_run"))
        if occupancy_changed and (
                not executed_occupancy
                or oracle_covers_sibling_readers(oracle_text, [{
                    "path": "internal/state/environment_images.go",
                    "functions": ["leftoverRenameTargetOccupied"],
                }])):
            findings.append({
                "id": "leftover_occupancy_oracle_missed_sibling_readers",
                "kind": "evaluation_gap",
                "evidence": "The confirmed leftover occupancy candidate can change leftover rename-target occupancy, and the frozen check did not execute create, rename, never-renamed and historical occupancy checks.",
                "proposal": "A leftover occupancy correctness oracle must execute leftover rename-target create and rename occupancy checks, keep never-renamed unused-name create or rename, keep completed-rename historical create-time name reuse, and call leftoverRenameTargetOccupied.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        if admission_changed and (
                oracle_covers_sibling_readers(oracle_text, [{
                    "path": "internal/state/file_transfer_admission.go",
                    "functions": ["AdmitFileTransfer"],
                }])
                or oracle_covers_sibling_readers(oracle_text, [{
                    "path": "internal/state/network_peer_scoped_admission.go",
                    "functions": ["AdmitScopedPeerSet"],
                }])):
            findings.append({
                "id": "leftover_admission_oracle_missed_sibling_readers",
                "kind": "evaluation_gap",
                "evidence": "The confirmed leftover admission candidate can change AdmitScoped leftover name matching, and the frozen check does not cover AdmitFileTransfer or AdmitScopedPeerSet leftover admission.",
                "proposal": "A leftover admission correctness oracle must refuse leftover owned create-time names after a later successful rename for AdmitScoped, AdmitFileTransfer and AdmitScopedPeerSet, keep never-renamed admission, keep completed-rename admission of the current name, keep legacy admission without a create original, keep existing non-UUID Admit fixtures, and call readLifecycleRecoveryPin.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        if pin_repair_changed and (
                "CreatePinRepairStatus" not in (oracle_text or "")
                or "CheckCreatePinRepair" not in (oracle_text or "")
                or "leftover" not in (oracle_text or "").lower()
                or "owned" not in (oracle_text or "").lower()
                or ("ReadReviewedRecoveryPostcheck" not in (oracle_text or "")
                    and "reviewed_postcheck" not in (oracle_text or "")
                    and "ReplayReviewedRecovery" not in (oracle_text or ""))):
            findings.append({
                "id": "create_pin_repair_oracle_missed_sibling_readers",
                "kind": "evaluation_gap",
                "evidence": "The confirmed create-pin repair candidate can change CreatePinRepairStatus or createPinRepairStatusTx, and the frozen check does not cover CheckCreatePinRepair, leftover owned create-time names, or reviewed recovery postcheck.",
                "proposal": "A create-pin repair correctness oracle must call CreatePinRepairStatus and CheckCreatePinRepair, refuse leftover owned create-time names after a later successful rename, keep never-renamed create pin repair, call readLifecycleRecoveryPin, and cover reviewed recovery postcheck. CheckCreatePinRepair covers checkCreatePinRepairTx. CreatePinRepairStatus covers createPinRepairStatusTx.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        candidate_report = latest_report(record, "final-candidate") or latest_report(record, "candidate")
        if (candidate_confirmed(record) or record.get("candidate_success")) and (
                not candidate_report or candidate_report.get("correct") is not True
                or not surrounding_evidence_complete(contract, candidate_report)[0]):
            findings.append({
                "id": "correctness_candidate_missed_surrounding_package_tests",
                "kind": "evaluation_gap",
                "evidence": "The confirmed correctness candidate passed the frozen check, and surrounding package tests of the changed files were missing or failed.",
                "proposal": "A correctness candidate that passes the frozen oracle must still keep existing package tests of the changed files. A leftover admission lookup that treats a non-UUID box ID as invalid admission is a candidate defect, not a confirmed repair.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        if missing_siblings:
            findings.append({
                "id": "correctness_oracle_missed_sibling_readers",
                "kind": "evaluation_gap",
                "evidence": "The confirmed correctness candidate can change identity or behavior read by "
                + ", ".join(missing_siblings)
                + ", and the frozen check does not cover those sibling readers.",
                "proposal": "A correctness oracle must cover sibling readers of the same fact that the candidate changed, including native identity verification when that path still compares the old observation, recovery pin when create-name lineage readers change, and CreateLineageCurrent or native inventory when that consumer changes. Generic field names, SQL keywords and comment words are not sibling symbols. Coverage means the oracle exercises those sibling reader functions.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
    if (patch_text and SQLITE_WRITE.search(patch_text) and not query_only_ok
            and contract_changes_state_reads(contract)):
        findings.append({
            "id": "candidate_write_without_query_only_oracle",
            "kind": "evaluation_gap",
            "evidence": "The confirmed candidate writes SQLite, and the frozen oracle does not cover query-only diagnostic snapshot reads.",
            "proposal": "Refuse or re-evaluate a read-path candidate that writes SQLite unless the workload oracle proves the same read still works on a query-only diagnostic snapshot.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    noise_refusals = []
    for event in events:
        if event.get("kind") != "runner" or event.get("step") != "verdict":
            continue
        output = event.get("output") or {}
        if output.get("status") == "INVALID_EVIDENCE" and "noise is not frozen" in str(output.get("reason") or ""):
            noise_refusals.append(output.get("reason"))
    if noise_refusals:
        findings.append({
            "id": "noise_not_frozen",
            "kind": "recovered_refusal" if report.get("process_ok") else "process_gap",
            "evidence": "A screening verdict returned INVALID_EVIDENCE / noise is not frozen.",
            "proposal": "Evaluate the frozen performance baseline twice before the first screening verdict so Appendix A.1 noise is frozen.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    if recovered_dry_runs(events):
        findings.append({
            "id": "recovered_dry_run",
            "kind": "recovered_refusal",
            "evidence": "A dry-run command was refused and a later dry-run succeeded.",
            "proposal": "Keep allowed paths out of oracle_paths. Treat a later successful dry-run as recovery of an earlier dry-run refusal.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    opportunity = record.get("opportunity") or {}
    if (record.get("status") == "NO_CHANGE" and not record.get("contract")
            and not in_fact_closure(record) and not record.get("check_restarts")
            and not record.get("discovery_history") and not opportunity.get("follow_up")
            and opportunity.get("chosen")):
        findings.append({
            "id": "discovery_stop_review", "kind": "diagnostic", "apply": False,
            "evidence": {"chosen": opportunity["chosen"], "alternative": discovery_follow_up(opportunity),
                         "stop": (record.get("handoff") or {}).get("reason")},
            "proposal": "Check the trace for an independent probe and control or a concrete blocker. "
                        "Missing structured evidence is unknown. Preserve a justified NO_CHANGE. "
                        "Reproduce any missed opportunity before proposing a method change.",
        })
    recovered = recovered_discovers(events)
    if recovered:
        errors = []
        for row in recovered:
            errors.extend(row.get("errors") or [])
        findings.append({
            "id": "recovered_discover",
            "kind": "recovered_refusal",
            "evidence": "A discover command was refused and a later discover succeeded. Original refusals: "
                        + "; ".join(errors),
            "proposal": ("Replay the rejected inputs against catalog_reminder and the documented schema. "
                         "Separate invalid inputs from misleading instructions. " if len(errors) > 1 else "")
                        + "Check the original discover refusal against the catalog contract. A later successful "
                        "discover recovers the process check. Do not change the last-handoff rule unless a "
                        "valid opportunity is still refused.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/references/round-details.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": False,
        })
    if recovered_checked_refusals(record, events):
        findings.append({
            "id": "recovered_checked_path",
            "kind": "recovered_refusal",
            "evidence": "NO_CHANGE finished after a refused inspection path. Only saved checked_blobs count.",
            "proposal": "Compare the saved paths with the actual inspections before reusing the handoff.",
            "paths": [".agents/skills/boxweave-duodiscover/references/round-details.md"],
            "apply": False,
        })
    if recovered_debug_notes(events):
        findings.append({
            "id": "recovered_debug_note",
            "kind": "recovered_refusal",
            "evidence": "A debug-note command was refused and a later debug-note of the same step succeeded.",
            "proposal": "Name compared_readers in recent_source_inspection fact or evidence, and name related skills in the note input or output. Treat a later successful debug-note of the same step as recovery of an earlier debug-note refusal.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": False,
        })
    if recovered_inspect_patches(events):
        findings.append({
            "id": "recovered_inspect_patch",
            "kind": "recovered_refusal",
            "evidence": "An inspect-patch command was refused and a later inspect-patch succeeded.",
            "proposal": "Write candidate patches with git diff so paths keep a/ and b/ prefixes. Treat a later successful inspect-patch as recovery of an earlier apply refusal.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    recovered = recovered_invalid_verdicts(events)
    for item in recovered:
        reason = item.get("invalid_reason") or "INVALID_EVIDENCE"
        findings.append({
            "id": "recovered_invalid_verdict",
            "kind": "recovered_refusal",
            "evidence": f"A screening verdict returned INVALID_EVIDENCE ({reason}) and a later verdict returned {item.get('later_status')}.",
            "proposal": "Treat a recovered refusal as process evidence. Keep the report focused on the last unrecovered verdict, and keep the skill clear that screening may refuse until noise or evidence is complete.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": bool(report.get("gaps")),
        })
    handoff = {}
    handoff_path = STATE_DIR / "last-handoff.json"
    if handoff_path.is_file():
        try:
            handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            handoff = {}
    opportunity = record.get("opportunity") or {}
    leads = opportunity.get("leads") if isinstance(opportunity, dict) else None
    surveyed = opportunity.get("surveyed_surfaces") if isinstance(opportunity, dict) else None
    if record.get("opportunity") and (
            not isinstance(leads, list) or len(leads) < 3
            or not isinstance(surveyed, list) or len(surveyed) < 2):
        findings.append({
            "id": "narrow_lead_catalog",
            "kind": "discovery_gap",
            "evidence": "The recorded opportunity has no multi-surface catalog of at least three leads.",
            "proposal": "Survey several BoxWeave surfaces, catalog at least three leads from at least two families and two surfaces, and refuse a round that only compares two nearby costs.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    inspection = (opportunity or {}).get("defect_inspection") if isinstance(opportunity, dict) else None
    chosen_family = str((opportunity or {}).get("family") or "")
    chosen = str((opportunity or {}).get("chosen") or "")
    skipped_defects = [
        item for item in (leads or [])
        if isinstance(item, dict)
        and (item.get("family") == "correctness-reliability"
             or item.get("surface") in {"correctness-refusal", "recovery-unknown"})
        and (item.get("status") or "candidate") == "skip"
    ]
    remaining_defects = [
        item for item in (leads or [])
        if isinstance(item, dict)
        and (item.get("family") == "correctness-reliability"
             or item.get("surface") in {"correctness-refusal", "recovery-unknown"})
        and (item.get("status") or "candidate") == "candidate"
    ]
    if record.get("opportunity") and (
            not isinstance(inspection, dict)
            or inspection.get("outcome") not in DEFECT_OUTCOMES
            or inspection.get("outcome") == "unobserved"
            or not inspection.get("evidence")):
        findings.append({
            "id": "missing_defect_inspection",
            "kind": "discovery_gap",
            "evidence": "The recorded opportunity has no observed defect inspection of failing tests, CI or correctness and recovery symptoms.",
            "proposal": "Inspect defects before choosing. Record defect_inspection. Unobserved is not none found.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    elif (isinstance(inspection, dict) and inspection.get("outcome") == "blocked"
          and chosen_family in LATENCY_FAMILIES):
        findings.append({
            "id": "blocked_inspection_chose_latency",
            "kind": "discovery_gap",
            "evidence": "Defect inspection was blocked and the round still chose a latency family.",
            "proposal": "Blocked inspection is not none found. Choose a feasible repair family, or record none_found only after the inspection actually ran.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    elif (isinstance(inspection, dict) and inspection.get("outcome") == "defect_found"
          and chosen_family in LATENCY_FAMILIES):
        findings.append({
            "id": "skipped_reproduced_defect",
            "kind": "discovery_gap",
            "evidence": "The round found a reproduced defect and still chose a latency family.",
            "proposal": "Keep a reproduced defect as a candidate. Do not skip it only because a latency lead is easier to measure.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    elif (chosen_family in LATENCY_FAMILIES and skipped_defects and not remaining_defects
          and (not isinstance(inspection, dict) or inspection.get("outcome") != "none_found")):
        findings.append({
            "id": "skipped_unexcluded_defect",
            "kind": "discovery_gap",
            "evidence": "Correctness or recovery leads were skipped and a latency family was chosen without a none_found defect inspection.",
            "proposal": "Do not treat skipped bug leads as proof that no defect remains. Record none_found only after inspecting failing tests, CI and correctness or recovery symptoms.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    elif (isinstance(inspection, dict) and inspection.get("outcome") == "none_found"
          and (not named_strings(inspection.get("recent_source_files"))
               or len(set(named_strings(inspection.get("compared_readers")))) < 2
               or "recent_source" not in {str(item) for item in (inspection.get("checked") or []) if item}
               or any(reader not in chosen_lead_why(leads, chosen)
                      for reader in named_strings(inspection.get("compared_readers"))))):
        findings.append({
            "id": "missing_recent_source_inspection",
            "kind": "discovery_gap",
            "evidence": "none_found was recorded without reading recently changed product files and comparing sibling readers.",
            "proposal": "Read recently changed product files and compare sibling readers of the same fact before recording none_found. Passing tests or CI are not enough.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    elif (chosen_family in LATENCY_FAMILIES and isinstance(inspection, dict)
          and inspection.get("outcome") == "none_found"
          and TESTS_ONLY_EVIDENCE.search(str(inspection.get("evidence") or ""))
          and not cites_recent_source(
              inspection.get("evidence"),
              named_strings(inspection.get("recent_source_files")),
              named_strings(inspection.get("compared_readers")))):
        findings.append({
            "id": "tests_only_none_found",
            "kind": "discovery_gap",
            "evidence": "A latency family was chosen after none_found evidence that only cited tests or CI.",
            "proposal": "Do not treat passing tests or CI as none found. Name the recent source files and compared readers in the inspection evidence.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    if (isinstance(inspection, dict)
            and named_strings(inspection.get("compared_readers"))
            and any(reader not in chosen_lead_why(leads, chosen)
                    for reader in named_strings(inspection.get("compared_readers")))):
        findings.append({
            "id": "compared_readers_not_chosen_fact",
            "kind": "discovery_gap",
            "evidence": "compared_readers were not all named as readers of the chosen lead.",
            "proposal": "compared_readers must be readers of the same fact as the chosen lead. Concatenating readers from another fact does not count as that comparison.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    coverage = scope_receipt(record) or {}
    if coverage and (coverage.get("open") or "related_rounds" in coverage
                     or coverage.get("excluded") or coverage.get("selector") == "mcp-results"):
        findings.append({
            "id": "repair_population_review", "kind": "discovery_review", "apply": False,
            "evidence": coverage,
            "proposal": "Audit recurring scope, exclusions and unfinished members. Verify caller impact "
                        "and compare a reusable regression check before counting a distinct repair.",
        })
    if round_gain_confirmed(record) and record.get("prior_confirmation"):
        findings.append({
            "id": "reconfirmed_patch", "kind": "discovery_review", "apply": False,
            "evidence": record["prior_confirmation"],
            "proposal": "Report repeat verification separately. Identify the new risk or changed input. "
                        "If only integration is pending, inspect a different lead next time.",
        })
    previous = str((opportunity or {}).get("previously_chosen") or "")
    chosen = str((opportunity or {}).get("chosen") or "")
    if previous and chosen and previous == chosen and opportunity.get("remeasured_remaining_cost") is not True:
        findings.append({
            "id": "reselected_last_handoff_topic",
            "kind": "discovery_gap",
            "evidence": "The round reselected the last handoff topic without recording a remeasured remaining cost.",
            "proposal": "Treat last-handoff retry as evidence, not the default next topic. Reselect that topic only after remaining cost is remeasured on the current baseline.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    if record.get("status") == "COMPLETED":
        closeout = (handoff.get("topic_closeout") or record.get("topic_closeout") or {})
        if closeout.get("status") != "closed" or closeout.get("remaining"):
            findings.append({
                "id": "completed_without_topic_closeout",
                "kind": "product_handoff",
                "evidence": "COMPLETED finished without a closed remeasurement of sibling readers of the chosen fact.",
                "proposal": "After a confirmed candidate, remeasure sibling readers of the chosen fact. Continue remaining disagreements in the same request. COMPLETED requires those readers to agree, or remaining work to be blocked rather than claimed complete.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
        closeout_readers = [
            str(item.get("reader") or "")
            for item in (closeout.get("readers") or [])
            if isinstance(item, dict)
        ]
        if leftover_rename_fact(
                closeout.get("fact"),
                (record.get("opportunity") or {}).get("chosen"),
                *closeout_readers):
            missing_siblings = missing_leftover_rename_readers(closeout_readers)
            if missing_siblings:
                findings.append({
                    "id": "leftover_rename_closeout_missed_sibling_readers",
                    "kind": "evaluation_gap",
                    "evidence": "The leftover rename closeout omitted sibling readers: "
                    + ", ".join(missing_siblings) + ".",
                    "proposal": "A leftover create-time name closeout must remeasure createNameLineageOK, recovery pin, recovery ownership, create-pin repair, reviewed recovery postcheck, issues diagnosis, native inventory, historical completed rename, never-renamed behavior, leftover AdmitScoped admission, AdmitFileTransfer and AdmitScopedPeerSet. Closing after one repaired reader leaves the next round to rediscover the same leftover rename fact.",
                    "paths": [
                        ".agents/skills/boxweave-duodiscover/SKILL.md",
                        ".agents/skills/boxweave-duodiscover/scripts/round.py",
                        ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                        "scripts/test_bwdev_duodiscover.py",
                    ],
                    "apply": True,
                })
        evidence = handoff.get("product_evidence") or {}
        missing = [key for key in (
            "baseline", "check_digest", "workload_oracle_digest",
            "baseline_evaluate", "candidate_evaluate", "final_verdict",
            "evidence_tier", "product_pr") if not evidence.get(key)]
        if missing:
            findings.append({
                "id": "completed_product_evidence",
                "kind": "product_handoff",
                "evidence": "COMPLETED handoff is missing: " + ", ".join(missing),
                "proposal": "Keep the COMPLETED handoff retrievable with baseline SHA, frozen check and oracle digest, full final evaluate JSON, final verdict, evidence tier and the independent Draft PR.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ],
                "apply": True,
            })
        nominated_paths = [str(path) for path in (evidence.get("nominated_paths") or completed_nominated_paths(record)) if path]
        product_paths = [str(path) for path in (evidence.get("product_paths") or []) if path]
        extra_reason = str(evidence.get("product_extra_reason") or "").strip()
        extra_paths = sorted(set(product_paths) - set(nominated_paths))
        missing_paths = sorted(set(nominated_paths) - set(product_paths))
        if not product_paths or ((extra_paths or missing_paths) and not extra_reason):
            findings.append({
                "id": "completed_product_pr_diff_mismatch",
                "kind": "product_handoff",
                "evidence": "COMPLETED product PR evidence does not match the nominated diff"
                + ("" if not extra_paths else "; extra files: " + ", ".join(extra_paths))
                + ("" if not missing_paths else "; missing nominated files: " + ", ".join(missing_paths))
                + ("." if product_paths else "; product_paths were not recorded."),
                "proposal": "COMPLETED product PR evidence must match the nominated diff. Name every extra file and why it belongs on that PR. Do not treat a broader product patch as the nominated candidate.",
                "paths": [
                    ".agents/skills/boxweave-duodiscover/SKILL.md",
                    ".agents/skills/boxweave-duodiscover/scripts/round.py",
                    ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                    "scripts/test_bwdev_duodiscover.py",
                ],
                "apply": True,
            })
    scorecard = report.get("method_scorecard") or evaluate_method_scorecard(record, events)
    for row in scorecard.get("missing") or []:
        findings.append({
            "id": "method_" + row["name"],
            "kind": "method_gap",
            "evidence": row.get("detail") or row["name"],
            "proposal": "Repair the DuoDiscover method gap recorded by this round's paper-method scorecard. Do not treat paper benchmark numbers as the acceptance threshold.",
            "paths": [
                ".agents/skills/boxweave-duodiscover/SKILL.md",
                ".agents/skills/boxweave-duodiscover/scripts/round.py",
                ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
                "scripts/test_bwdev_duodiscover.py",
            ],
            "apply": True,
        })
    apply_findings = [row for row in findings if row.get("apply")]
    return {
        "round_key": record.get("round_key"),
        "baseline": record.get("baseline"),
        "product_outcome": record.get("status"),
        "process_ok": report.get("process_ok"),
        "method_ok": scorecard.get("method_ok"),
        "method_scorecard": scorecard,
        "findings": findings,
        "maintenance_guides": maintenance_guides(findings),
        "trace_diagnostics": diagnostics,
        "prior_confirmation": record.get("prior_confirmation"),
        "apply_count": len(apply_findings),
        "optimize_duodiscover": bool(apply_findings),
        "allowed_paths": [
            ".agents/skills/boxweave-duodiscover/references/round-details.md",
            ".agents/skills/boxweave-duodiscover/SKILL.md",
            ".agents/skills/boxweave-duodiscover/scripts/round.py",
            ".agents/skills/boxweave-duodiscover/references/boxweave-practice.md",
            "scripts/test_bwdev_duodiscover.py",
        ],
        "note": "Self-review analyzes the finished DuoDiscover DuoDiscover round and proposes DuoDiscover repairs. process_ok is not evidence that DuoDiscover needs no change. Self-review also inspects the confirmed candidate patch, frozen check and workload oracle. Practice-note repairs belong in boxweave-practice.md. The paper transcription in duodiscover.md stays unchanged. It is not a product gain, not a second product round, and not authorization to change product code.",
    }


def write_self_review(record):
    review = evaluate_self_review(record)
    path = debug_dir(record)
    path.mkdir(parents=True, exist_ok=True)
    (path / "self-review.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# DuoDiscover self-review",
        "",
        f"- round_key: `{review['round_key']}`",
        f"- baseline: `{review['baseline']}`",
        f"- product_outcome: `{review['product_outcome']}`",
        f"- partial_trace: {str(review['trace_diagnostics']['partial_trace']).lower()}",
        f"- failed commands: {review['trace_diagnostics']['failure_count']}",
        f"- process_ok: {str(review['process_ok']).lower()}",
        f"- method_ok: {str(review.get('method_ok')).lower()}",
        f"- optimize_duodiscover: {str(review['optimize_duodiscover']).lower()}",
        "",
        "## Findings",
        "",
    ]
    for dimension, route in review["maintenance_guides"].items():
        lines.append(f"- {dimension} · {route['guide']} ({len(route['proposals'])} proposals, "
                     f"{len(route['notes'])} notes)")
    if review["findings"]:
        for row in review["findings"]:
            mark = "APPLY" if row.get("apply") else "NOTE"
            lines.append(f"- {mark}: {row['id']} — {row['proposal']}")
            lines.append(f"  Evidence: {row['evidence']}")
    else:
        lines.append("- No automatic finding. Check trace coverage and inspect the actual candidate and oracle.")
    lines.extend([
        "",
        "process_ok is not evidence that DuoDiscover needs no change.",
        review["note"],
        "",
    ])
    (path / "self-review.md").write_text("\n".join(lines), encoding="utf-8")
    (STATE_DIR / "last-self-review.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
    record["self_review"] = {
        "path": str(path / "self-review.json"),
        "optimize_duodiscover": review["optimize_duodiscover"],
        "apply_count": review["apply_count"],
    }
    return review


def trace_diagnostics(record, events):
    inventory_failures = []
    failures = []
    last_success = {}
    for index, event in enumerate(events):
        if event.get("kind") != "runner":
            continue
        step = event.get("step")
        if step == "inventory" and event.get("exit") == 0:
            suite = survey_source_tests(event.get("output"))
            if isinstance(suite, dict) and suite.get("state") == "FAILED":
                rows = [r for r in suite.get("runs") or [] if isinstance(r, dict)]
                inventory_failures.append({
                    "failed": sum(r.get("exit") not in (0, 124, None) for r in rows),
                    "timed_out": sum(r.get("exit") == 124 for r in rows),
                    "not_started": sum(r.get("blocked") == "inventory_deadline" for r in rows),
                })
        if event.get("exit") == 0:
            last_success[step] = index
        elif event.get("exit") is not None:
            failures.append((index, step, event))
    return {
        "partial_trace": bool(record.get("partial_trace")),
        "failure_count": len(failures),
        "inventory_failures": inventory_failures[-8:],
        "recent_failures": [
            {"step": step, "exit": event["exit"],
             "exception_type": event.get("exception_type"),
             "later_same_command_succeeded": last_success.get(step, -1) > index}
            for index, step, event in failures[-8:]
        ],
    }


def cmd_self_review(args):
    if args.triage:
        record = review_record(args)
        review = dict(trace_diagnostics(record, load_debug_events(record)),
                      mode="triage", round_key=record["round_key"], baseline=record["baseline"],
                      status=record.get("status"), phase=record.get("phase"),
                      true_evals_used=total_evals(record),
                      next_action="self-review" if record.get("finished_at") else "diagnose_then_resume")
    else:
        with state_lock():
            record = review_record(args)
            if (record.get("status") not in TERMINAL
                    or (record.get("status") == "UNAVAILABLE" and not record.get("finished_at"))):
                raise SystemExit("finish the recorded round before self-review")
            review = write_self_review(record)
            save_record(record)
    print(json.dumps(review, indent=2))
    return 0


def delivered_patch(row, handoff, key):
    """Identify an earlier local confirmation without claiming the PR is still open."""
    digest = handoff.get("nominated_diff")
    evidence = handoff.get("product_evidence")
    closeout = handoff.get("topic_closeout")
    if (row.get("round_key") != key or handoff.get("round_key") != key
            or not row.get("baseline") or row["baseline"] != handoff.get("baseline")
            or handoff.get("outcome") != "COMPLETED" or not round_gain_confirmed(row)
            or not candidate_confirmed(handoff) or row.get("nominated_diff") != digest
            or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
            or not isinstance(closeout, dict) or closeout.get("status") != "closed"
            or closeout.get("remaining") or not isinstance(evidence, dict)):
        return None
    link = evidence.get("product_pr")
    if not isinstance(link, str) or not re.fullmatch(r"https://github[.]com/vanishs/boxweave/pull/[1-9][0-9]*", link):
        return None
    paths = evidence.get("nominated_paths")
    valid = [p for p in paths if isinstance(p, str) and p.startswith((*PRODUCT_SOURCE_PREFIXES, "docs/"))
             and ".." not in Path(p).parts and "\0" not in p] if isinstance(paths, list) else []
    return {"patch": digest, "product_pr": link, "pr_state": "unknown",
            **({"paths": valid[:12]} if valid else {})}


def prior_patch(record):
    digest = record.get("nominated_diff")
    if not digest:
        return None
    for lesson in recent_lessons():
        prior = lesson.get("delivery")
        if prior and prior["patch"] == digest and lesson["round"] != record.get("round_key"):
            return dict(prior, round_key=lesson["round"], baseline=lesson["baseline"])
    return None


def recent_lessons(limit=5, *, verified_only=False):
    """Bounded local recall across intervening rounds, never authoritative."""
    paths = (path for path in STATE_DIR.glob("*.json") if re.fullmatch("[0-9a-f]{64}", path.stem))
    lessons = []
    timestamps = []
    for path in paths:
        try:
            timestamps.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    for _, path in sorted(timestamps, reverse=True)[:3 * limit]:
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        handoff = row.get("handoff") if isinstance(row, dict) else None
        if not isinstance(handoff, dict):
            continue
        delivery = delivered_patch(row, handoff, path.stem)
        selector = None
        identity_verified = (row.get("round_key") == handoff.get("round_key") == path.stem
                and row.get("baseline") == handoff.get("baseline"))
        if verified_only and not (identity_verified and row.get("baseline")):
            continue
        if identity_verified:
            selector = row.get("scope_selector")
            if not selector and delivery and MCP_PROSE in delivery.get("paths", []):
                selector = "mcp-results"
        remaining = handoff.get("scope_remaining")
        sample = {}
        if isinstance(selector, str) and isinstance(remaining, dict):
            sample = {key: reason[:160] for key, reason in sorted(remaining.items())[:3]
                      if isinstance(reason, str)}
        lessons.append({
            **({"scope_remaining_sample": sample, "scope_remaining_count": len(remaining)} if sample else {}),
            **({"scope_selector": selector} if isinstance(selector, str) else {}),
            **({"delivery": delivery} if delivery else {}),
            "round": path.stem, "baseline": handoff.get("baseline"),
            "topic": last_chosen_topic(handoff), "outcome": handoff.get("outcome"),
            "checked_blobs": handoff.get("checked_blobs") or {},
            "reason": str(handoff.get("reason") or "")[:300],
            "retry": str(handoff.get("retry") or "")[:300],
        })
        if len(lessons) >= limit:
            break
    return lessons


def exploration_hints(tree, recent, lessons, limit=3):
    """Diversify leads across packages without treating prior inspection as coverage."""
    previous = {}
    for lesson in lessons:
        checked = lesson.get("checked_blobs")
        if isinstance(checked, dict):
            for path, blob in checked.items():
                if isinstance(path, str) and path and isinstance(blob, str) and blob:
                    previous.setdefault(path, blob)
    changes = {path: ("removed" if path not in tree else
                      "unchanged" if tree[path] == blob else "changed")
               for path, blob in previous.items()}
    recent_dirs = {Path(path).parent for path in recent}
    inspected_dirs = {Path(path).parent for path in previous}
    candidates = []
    for path in tree:
        if path in recent or not is_recent_product_file(path):
            continue
        source = Path(path)
        if path.endswith(".go"):
            test = source.with_name(source.stem + "_test.go")
        elif path.endswith(".py") and not source.name.startswith("__"):
            test = source.with_name("test_" + source.name)
        else:
            continue
        if str(test) not in tree:
            test = None
        # A test with a matching name is a cheap entry point, never proof of coverage.
        # After a directory was inspected, prefer a new directory unless this file changed.
        stuck_dir = source.parent in inspected_dirs and changes.get(path) != "changed"
        priority = (changes.get(path) == "unchanged", stuck_dir, source.parent in recent_dirs,
                    changes.get(path) != "changed", test is None, path)
        candidates.append((priority, source, test))
    leads = []
    used = set()
    for _, source, test in sorted(candidates):
        if source.parent in used:
            continue
        used.add(source.parent)
        leads.append({"source": str(source), "test": str(test) if test else None,
                      "last_inspection": changes.get(str(source), "unrecorded")})
        if len(leads) >= limit:
            break
    return {"previous_files": changes, "outside_recent": leads}


def read_signal_counts(source, head, tree, tools):
    """Validate once, before source tests or writing any inventory state."""
    def unique_fields(items):
        fields = dict(items)
        if len(fields) != len(items):
            raise ValueError
        return fields

    if source is None:
        return []
    if not source:
        raise SystemExit("invalid aggregate signals: empty path")
    try:
        if not Path(source).is_file():
            raise ValueError
        with Path(source).open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise ValueError
        data = json.loads(raw, object_pairs_hook=unique_fields)
        if (not isinstance(data, dict) or set(data) != {"sha", "counts"}
                or data["sha"] != head or not isinstance(data["counts"], list)):
            raise ValueError
        seen = set()
        for item in data["counts"]:
            if not isinstance(item, dict) or set(item) != {"source", "tool", "event", "hits", "total"}:
                raise ValueError
            path, tool, event = (item[k] for k in ("source", "tool", "event"))
            hits, total = item["hits"], item["total"]
            key = (path, tool, event)
            if (path not in tree or not is_recent_product_file(path)
                    or not path.endswith((".go", ".py"))
                    or tool not in [None, *tools]
                    or event not in ("wrong_result", "failure", "retry", "slow")
                    or type(hits) is not int or type(total) is not int
                    or not 0 < hits <= total <= 10**9 or key in seen):
                raise ValueError
            seen.add(key)
        return data["counts"]
    except (OSError, TypeError, ValueError, RecursionError):
        raise SystemExit("invalid aggregate signals: check HEAD, schema, unique counts and tracked sources") from None


def ranked_opportunities(source, head, tree, survey, hints):
    counts = read_signal_counts(source, head, tree, survey["mcp_tools"])
    return rank_signal_counts(counts, survey, hints)


def rank_signal_counts(counts, survey, hints):
    """Rank inspection leads, never infer a defect from frequency."""
    recent = survey["recent_product_files"]
    previous = hints["previous_files"]
    rows = {}
    for path in recent + [x["source"] for x in hints["outside_recent"]]:
        rows[path] = {"source": path, "signals": []}
    for item in counts:
        path = item["source"]
        rows.setdefault(path, {"source": path, "signals": []})["signals"].append(item)
    for read in survey.get("recent_product_file_reads", []):
        if read.get("decision_probe") and read["path"] in rows:
            rows[read["path"]]["decision_probe"] = read["decision_probe"]
    severity = {"wrong_result": 4, "failure": 3, "retry": 2, "slow": 1}
    for path, row in rows.items():
        row["last_inspection"] = previous.get(path, "unrecorded")
        row["recent"] = path in recent
        row["signals"].sort(key=lambda x: (-severity[x["event"]], -x["hits"],
                                          x["total"], x["tool"] or ""))
    def priority(row):
        top = next(iter(row["signals"]), {})
        return (-severity.get(top.get("event"), 0), -top.get("hits", 0),
                -top.get("hits", 0) / top.get("total", 1),
                row["last_inspection"] == "unchanged", row["last_inspection"] != "changed",
                not row["recent"], row["source"] if top else "")
    ordered = sorted(rows.values(), key=priority)
    # Resolve one tie only. Never jump over an observation or a fresher inspection.
    for index, row in enumerate(ordered):
        if row["signals"] or row["last_inspection"] == "unchanged" or not row.get("decision_probe"):
            continue
        start = next(i for i, other in enumerate(ordered) if priority(other) == priority(row))
        ordered.insert(start, ordered.pop(index))
        break
    return ordered


def focused_opportunities(ranked):
    """Spend at most one duplicate directory slot on an independent signal."""
    selected = ranked[:4]
    directories = [Path(row["source"]).parent for row in selected]
    if (len(selected) == 4 and not selected[-1]["signals"]
            and directories.count(directories[-1]) >= 3
            and selected[-1]["last_inspection"] != "changed"):
        # An observation on a different row does not protect a redundant empty slot.
        cutoff = selected[-1]
        for lead in ranked[4:]:
            if (not lead["signals"] and lead.get("recent") is False
                    and lead["last_inspection"] in {"changed", "unrecorded"}
                    and Path(lead["source"]).parent not in directories):
                selected[-1] = dict(lead, focus_reason="independent_unobserved_directory",
                                    displaced_source=cutoff["source"])
                break
    if len(selected) == 4 and selected[-1]["signals"]:
        cutoff = selected[-1]
        seen = {Path(row["source"]).parent for row in selected[:3]}
        if Path(cutoff["source"]).parent in seen:
            for lead in ranked[4:]:
                if not lead["signals"] or lead["signals"][0]["event"] != cutoff["signals"][0]["event"]:
                    break
                top, alternate = cutoff["signals"][0], lead["signals"][0]
                # Keep a lead that dominates on both count and rate.
                rate_delta = alternate["hits"] * top["total"] - top["hits"] * alternate["total"]
                if rate_delta < 0 or (rate_delta == 0 and alternate["hits"] < top["hits"]):
                    continue
                if Path(lead["source"]).parent in seen:
                    continue
                if lead["last_inspection"] == "unchanged" and cutoff["last_inspection"] != "unchanged":
                    continue
                if cutoff["last_inspection"] == "changed" and lead["last_inspection"] != "changed":
                    continue
                selected[-1] = dict(lead, focus_reason="same_event_new_directory",
                                    displaced_source=cutoff["source"])
                break
    return [dict(row, signals=row["signals"][:1]) for row in selected]


def after_disproof(shortlist):
    """One conditional follow-up within the visible four. Never schedule another run."""
    if len(shortlist) < 2:
        return None
    leader = Path(shortlist[0]["source"]).parent
    for row in shortlist[1:]:
        if row["signals"]:
            reason = "next_observation"
        elif row["last_inspection"] == "changed":
            reason = "changed_source"
        elif row["last_inspection"] == "unrecorded" and Path(row["source"]).parent != leader:
            reason = "different_directory"
        else:
            continue
        return {"source": row["source"], "reason": reason}
    return None


def cmd_inventory(_args):
    focused = getattr(_args, "focus", False)
    head = git("rev-parse", "HEAD")
    bind_trace(latest_debug_record(live_only=True, baseline=head) or {})
    tree = product_tree(head)
    tools = mcp_tool_names()
    counts = read_signal_counts(getattr(_args, "signals", None), head, tree, tools)
    paths, removed = recent_product_walk()
    survey = discovery_survey_payload(focused, paths=paths, tools=tools)
    if git("rev-parse", "HEAD") != head:
        raise SystemExit("HEAD changed during inventory")
    families = load_families()
    payload = {
        "start_round": False,
        "baseline": head,
        "families": [family["id"] for family in families["families"]],
        "helpers": [helper["id"] for helper in families.get("helpers", [])],
        "related_skills": list(RELATED_SKILLS),
        "required_discovery": [
            "current SHA",
            "last handoff retry if one exists, as evidence rather than the default topic",
            "survey several BoxWeave surfaces on this baseline",
            "current source costs still paid on this baseline",
            "failing tests, regressions and recent CI",
            "correctness, recovery and refusal defects on this baseline",
            "recently changed product files and sibling readers of the same fact",
            "unobserved defect inspection is not none found",
            "passing tests or CI are not none found",
            "open PRs as remaining baseline cost, not automatic skips",
            "catalog at least three leads from at least two families and two surfaces",
            "keep a reproduced defect as a candidate unless it is blocked or already covered",
            "mark covered or saturated leads instead of reselecting them without a remeasured remaining cost",
        ],
        "survey": survey,
        "defect_survey": survey["defect_survey"],
        "recent_lessons": recent_lessons(),
        "optional_live_checks": [
            "host_status and installed commit match when MCP is connected",
            "attention and the first issues page as optional live checks, not the default topic",
        ],
        "last_handoff": last_handoff_payload(),
        "note": "Inventory is discovery evidence. It does not start a round, edit product code or merge another PR.",
    }
    previous = last_chosen_topic(payload["last_handoff"])
    if previous:
        payload["catalog_reminder"] = {
            "topic": previous, "action": "Include as covered or skip, or remeasure remaining cost before reselecting."}
    # Compare documentation blobs without promoting them to source leads or signal targets.
    if any(isinstance(row.get("checked_blobs"), dict) and
           any(path.startswith("docs/design/") for path in row["checked_blobs"])
           for row in payload["recent_lessons"]):
        tree = product_tree(head, include_design=True)
    hints = exploration_hints(tree, survey["recent_product_files"], payload["recent_lessons"])
    payload["ranked"] = rank_signal_counts(counts, survey, hints)
    shortlist = focused_opportunities(payload["ranked"])
    payload["shortlist"] = shortlist
    payload["after_disproof"] = after_disproof(shortlist)
    payload.update(hints)
    deliveries = [lesson["delivery"] for lesson in payload["recent_lessons"] if "delivery" in lesson]
    if deliveries:
        payload["delivery_review"] = {
            "confirmations": len(deliveries),
            "distinct_patches": len({item["patch"] for item in deliveries}),
            "action": "Check prior PR state and changed risk before replay. Seek an independent lead.",
        }
    recurring = recurring_paths(head, payload["recent_lessons"])
    if recurring:
        payload["variant_scan"] = {
            "recurring_paths": recurring,
            "action": "Inspect adjacent and cross-file variants before freeze. Group only one rule with "
                      "independent failures and a passing control. Recurrence alone proves no defect.",
        }
    payload["removed"] = removed
    write_pending_inventory(payload)
    write_last_inventory(payload)
    if focused:
        payload = inventory_view(payload)
    print(json.dumps(payload, indent=2))
    return 0


def inventory_view(payload):
    survey = payload["survey"]
    # Keep full evidence on disk. Avoid sending duplicate surveys into model context.
    note = "Check source and CI. Text matches are leads only. Compare an independent surface."
    history = "FULL"
    try:
        if git("rev-parse", "--is-shallow-repository").strip() == "true":
            history = "SHALLOW"
            note = ("Shallow history can hide recent product changes. "
                    "Inspect current source beyond this list, or fetch more history.")
    except subprocess.CalledProcessError:
        history = "UNOBSERVED"
    return {
        "baseline": payload["baseline"], "start_round": False,
        "source_tests": payload["defect_survey"]["source_tests"]["state"],
        "recent_lessons": [{k: v for k, v in lesson.items() if k != "checked_blobs"}
                           for lesson in payload["recent_lessons"]],
        "previous_files": dict(list(payload["previous_files"].items())[:12]),
        "outside_recent": payload["outside_recent"],
        **({"delivery_review": payload["delivery_review"]} if "delivery_review" in payload else {}),
        **({"variant_scan": payload["variant_scan"]} if "variant_scan" in payload else {}),
        "removed": payload["removed"],
        "ranked": payload["shortlist"],
        **({"catalog_reminder": payload["catalog_reminder"]} if "catalog_reminder" in payload else {}),
        "after_disproof": payload["after_disproof"],
        "failed_checks": [{"command": row.get("command"), "exit": row.get("exit"),
                           **({"blocked": row["blocked"]} if row.get("blocked") else {})}
                          for row in survey_source_tests(payload).get("runs", [])
                          if row.get("exit") != 0][:5],
        "surfaces": [row["id"] for row in SEARCH_SURFACES],
        "inspect": [{"path": row["path"], "recent_symbols": row["recent_symbols"],
                     **({"decision_probe": row["decision_probe"]} if row.get("decision_probe") else {}),
                     "possible_readers": row["sibling_readers"][:3]}
                    for row in survey["recent_product_file_reads"]],
        "history": history,
        "details": str(last_inventory_path()),
        "note": note,
    }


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


def variant_sites(path, text, token):
    """Group repeated uses by lexical owner. Never infer call resolution."""
    if path.endswith(".py"):
        import ast
        import tokenize

        tree = ast.parse(text)
        defs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        lines = {t.start[0] for t in tokenize.generate_tokens(io.StringIO(text).readline)
                 if t.type == tokenize.NAME and t.string == token}
        def owner(line):
            nodes = [n for n in defs if n.lineno <= line <= n.end_lineno]
            return ".".join(n.name for n in sorted(nodes, key=lambda n: n.lineno)) or "<module>"
    else:
        code = GO_NON_CODE.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
        pattern = re.compile(r"\b" + re.escape(token) + r"\b")
        lines = {}
        scope = "<package>"
        depth = 0
        for i, line in enumerate(code.splitlines(), 1):
            match = GO_FUNC_DEF.match(line)
            if match:
                scope = match[0].rstrip("(")
            if pattern.search(line):
                lines[i] = scope
            depth += line.count("{") - line.count("}")
            if depth == 0 and "}" in line:
                scope = "<package>"
        owner = lines.__getitem__
    sites = {}
    for line in sorted(lines):
        sites.setdefault(owner(line), []).append(line)
    return sites


def variant_paths(token, revision=None, *, tests=None):
    try:
        raw = git("grep", "-lz", "-wF", "-e", token, *([revision] if revision else []),
                  "--", "internal", "cmd", "scripts", ".agents/skills/boxweave-duodiscover/scripts")
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 1:
            return set()
        raise
    paths = {p.removeprefix(revision + ":") if revision else p for p in raw.split("\0")}
    sources = {p for p in paths if p.endswith((".go", ".py"))}
    fixtures = {p for p in sources if p.endswith(("_test.go", "_test.py"))
                or Path(p).name.startswith("test_")}
    if tests is not None:
        tests.extend(sorted(fixtures))
    return sources - fixtures


def variant_shape(path, line, token):
    """Single-line heuristic. Keep constants, selectors, callees and alias relationships."""
    import keyword
    import tokenize

    if len(line) > 4096:
        return None
    if path.endswith(".py"):
        try:
            parts = [t.string for t in tokenize.generate_tokens(io.StringIO(line.strip()).readline)
                     if t.type not in (tokenize.COMMENT, tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL)]
        except (tokenize.TokenError, IndentationError):
            return None
        fixed = set(keyword.kwlist)
    else:
        parts = re.findall(r'''//.*|/\*.*?\*/|`[^`]*`|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|==|!=|:=|<=|>=|&&|\|\||\S''', line)
        parts = [p for p in parts if not p.startswith(("//", "/*"))]
        fixed = set("if else for switch case return range var const func defer go nil true false".split())
    if token not in parts or len(parts) < 4:
        return None
    names = {}
    shape = []
    for i, part in enumerate(parts):
        if (part.isidentifier() and part != token and part not in fixed
                and not (i and parts[i - 1] == ".") and parts[i + 1:i + 2] != ["("]):
            part = names.setdefault(part, len(names))
        shape.append(part)
    return tuple(shape)


def variant_example(spec, prior, head, token):
    path, _, number = spec.rpartition(":")
    if path not in prior or not number.isdecimal() or len(number) > 8:
        raise SystemExit("example must be a matching tracked HEAD path:line")
    if int(git("cat-file", "-s", head + ":" + path)) > 524288:
        raise SystemExit("example exceeds scan size limit")
    source = subprocess.check_output(["git", "show", head + ":" + path], cwd=ROOT).decode()
    line = int(number)
    if any(line in lines for lines in variant_sites(path, source, token).values()):
        shape = variant_shape(path, source.splitlines()[line - 1], token)
        if shape:
            return Path(path).suffix, shape
    raise SystemExit("choose a code line with the identifier and a complete expression")


def matching_variants(path, source, sites, token, example):
    if Path(path).suffix != example[0]:
        return []
    lines = source.decode().splitlines()
    return sorted(i for group in sites.values() for i in group
                  if variant_shape(path, lines[i - 1], token) == example[1])


def cmd_variants(args):
    """Read-only comparison of tracked source against HEAD, before and after editing."""
    token = args.token
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", token) or args.offset < 0:
        raise SystemExit("expected a source identifier and nonnegative offset")
    head = resolve_commit("HEAD")
    prior = variant_paths(token, head)
    example = variant_example(args.example, prior, head, token) if args.example else None
    tests = []
    current = variant_paths(token, tests=tests)
    paths = sorted(prior | current)
    lessons = recent_lessons(limit=20, verified_only=True)
    rows, skipped = [], []
    for path in paths[args.offset:args.offset + 16]:
        try:
            target = ROOT / path
            if target.resolve() != target or (path in current and target.stat().st_size > 524288):
                raise ValueError("unsafe or large file")
            if path in prior and int(git("cat-file", "-s", head + ":" + path)) > 524288:
                raise ValueError("large baseline")
            old = subprocess.check_output(["git", "show", head + ":" + path], cwd=ROOT) if path in prior else b""
            new = target.read_bytes() if path in current else b""
            before = variant_sites(path, old.decode(), token)
            after = before if old == new else variant_sites(path, new.decode(), token)
        except (OSError, ValueError, SyntaxError, RecursionError, subprocess.CalledProcessError):
            skipped.append(path)
            continue
        if not before and not after:
            continue
        owners = sorted(set(before) | set(after))
        sites = [{"owner": name, "before": before.get(name, [])[:4], "now": after.get(name, [])[:4],
                  "counts": [len(before.get(name, [])), len(after.get(name, []))]} for name in owners[:12]]
        row = {"path": path, "sites": sites, "omitted_owners": len(owners) - len(sites)}
        if example:
            original = matching_variants(path, old, before, token, example)
            live = original if old == new else matching_variants(path, new, after, token, example)
            row["example_matches"] = {"before": original[:8], "now": live[:8],
                                      "counts": [len(original), len(live)]}
        for lesson in lessons:
            checked = lesson.get("checked_blobs")
            if not isinstance(checked, dict) or not checked.get(path):
                continue
            same = path in current and git("hash-object", "--no-filters", "--", path) == checked[path]
            row["previous"] = {k: lesson[k] for k in ("round", "outcome", "reason", "retry")}
            row["previous"]["source"] = "unchanged" if same else "recheck"
            break
        rows.append(row)
    if example:
        rows.sort(key=lambda row: not row["example_matches"]["now"])
    end = args.offset + 16
    print(json.dumps({"baseline": head, "identifier": token, "example": args.example, "rows": rows, "skipped": skipped,
                      "test_hints": tests[:5], "omitted_tests": max(0, len(tests) - 5),
                      "next_offset": end if end < len(paths) else None,
                      "note": "Tracked lexical leads only. Verify callers, remaining uses and a passing control. Prior outcomes are not coverage."}))


def cmd_diagnostic(args):
    """Inspect a supplied Python surface without opening or changing a round."""
    import ast

    path = Path(args.source)
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    functions = [node for node in tree.body
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    targets = [node for node in functions if node.name == args.symbol]
    if len(targets) != 1:
        raise SystemExit("need one unique top-level function")
    target = targets[0]
    calls = {node.func.id for node in ast.walk(target)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    related = [f for f in functions if f is not target and
               (f.name in calls or any(isinstance(n, ast.Call) and
                isinstance(n.func, ast.Name) and n.func.id == args.symbol
                for n in ast.walk(f)))]
    print(json.dumps({
        "mode": "diagnostic_only", "verdict": None,
        "lines": [target.lineno, target.end_lineno],
        "source": ast.get_source_segment(source, target) if target.end_lineno - target.lineno < 80 else None,
        "local_edges": [[f.name, f.lineno] for f in related[:6]],
        "omitted": max(0, len(related) - 6),
        "plan": [
            "Pin the valid input contract and caller impact. Rank two failure or cost hypotheses.",
            "Before editing reproduce the leader and try to disprove it with a neighboring case.",
            "No in-contract evidence? Leave unchanged. Otherwise patch the cause and retest both plus a negative control.",
            "For speed compare equal outputs first, then alternate repeated baseline and patch runs across sizes and early exits.",
            "Report raw evidence, misses, cost and unknowns. No formal result or delivery."
        ],
    }))


def begin_round(args):
    """Compose existing commands so debug traces keep both unabridged events."""
    from contextlib import redirect_stdout

    if not classify(args.query)["start_round"]:
        return main(["start", "--query=" + args.query])
    start = time.monotonic()
    head = git("rev-parse", "HEAD")
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(["start", "--baseline", head, "--query", args.query])
    if code:
        return code
    raw = json.loads(buffer.getvalue())
    record = raw.get("record", raw)
    result = {k: record[k] for k in ("round_key", "baseline", "phase", "debug")}
    result["status"] = raw["status"]
    expanded = len(buffer.getvalue().encode())
    if result["status"] == "RESUMED":
        if record.get("partial_trace"):
            result["partial_trace"] = True
        if args.signals:
            result["signals_applied"] = False
        result.update(route="resume", next_step=round_next_step(record), advice=search_advice(record),
                      note="No survey replay. Check prior evidence and run only a missing or stale inventory.")
    else:
        result["route"] = "recorded" if record["debug"] else "focused"
        command = ["inventory"] + ([] if record["debug"] else ["--focus"])
        if args.signals:
            command.extend(["--signals", str(args.signals)])
        output = io.StringIO()
        if git("rev-parse", "HEAD") != head:
            code = 1
        else:
            with redirect_stdout(output):
                code = main(command)
        if code:
            result["error"] = "Start saved. Check pinned HEAD and retry inventory only."
        else:
            payload = json.loads(output.getvalue())
            expanded += len(output.getvalue().encode())
            if payload.get("baseline") != head:
                result["error"] = "Inventory baseline changed. Do not use it for this round."
                code = 1
            else:
                result["inventory"] = inventory_view(payload) if record["debug"] else payload
    result["entry_ms"] = round((time.monotonic() - start) * 1000)
    result["underlying_stdout_bytes"] = expanded
    visible = json.dumps(result, separators=(",", ":"), ensure_ascii=False)
    try:
        with state_lock():
            path = state_path(result["round_key"])
            fresh = json.loads(path.read_text(encoding="utf-8"))
            if ("meter" in fresh and fresh.get("round_key") == result["round_key"]
                    and fresh.get("baseline") == head and fresh.get("status") not in TERMINAL):
                entry = fresh["meter"].setdefault("entry", {})
                for field, value in (("calls", 1), ("resumes", int(result["route"] == "resume")),
                                     ("errors", int(bool(code))), ("ms", result["entry_ms"]),
                                     ("stdout_bytes", len(visible.encode()) + 1)):
                    entry[field] = entry.get(field, 0) + value
                save_record(fresh)
    except (OSError, ValueError, SystemExit) as exc:
        print("entry counters unavailable: " + str(exc), file=sys.stderr)
    print(visible)
    return code


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("variants", help="compare tracked identifier sites and recall prior inspections")
    p.add_argument("token")
    p.add_argument("--example", help="compare a single HEAD code line PATH:LINE across readers")
    p.add_argument("--offset", type=int, default=0)
    p.set_defaults(func=cmd_variants)
    p = sub.add_parser("diagnostic", help="isolated Python probe only, no round or delivery")
    p.add_argument("source")
    p.add_argument("symbol")
    p.set_defaults(func=cmd_diagnostic)
    p = sub.add_parser("classify")
    p.add_argument("--query", required=True)
    p.set_defaults(func=cmd_classify)
    p = sub.add_parser("catalog")
    p.set_defaults(func=cmd_catalog)
    p = sub.add_parser("families")
    p.set_defaults(func=cmd_families)
    p = sub.add_parser("begin", help="start and survey once, or return saved round advice")
    p.add_argument("--query", required=True)
    p.add_argument("--signals", type=Path)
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
    p = sub.add_parser("discover")
    p.add_argument("--baseline")
    p.add_argument("--opportunity", required=True)
    p.set_defaults(func=cmd_discover)
    p = sub.add_parser("dry-run")
    p.add_argument("--baseline")
    p.add_argument("--contract", required=True)
    p.set_defaults(func=cmd_dry_run)
    p = sub.add_parser("freeze")
    p.add_argument("--baseline")
    p.add_argument("--contract", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--rejected", default="")
    p.set_defaults(func=cmd_freeze)
    p = sub.add_parser("inspect-patch")
    p.add_argument("--baseline")
    p.add_argument("--patch", required=True)
    p.set_defaults(func=cmd_inspect_patch)
    p = sub.add_parser("evaluate")
    p.add_argument("--baseline")
    p.add_argument("--side", choices=("baseline", "candidate"), required=True)
    p.add_argument("--patch")
    p.add_argument("--final-retest", action="store_true")
    p.set_defaults(func=cmd_evaluate)
    p = sub.add_parser("measure-ledger")
    p.add_argument("--baseline")
    p.add_argument("--final-retest", action="store_true")
    p.add_argument("--explore", action="store_true")
    p.set_defaults(func=cmd_measure_ledger)
    p = sub.add_parser("register-yardstick")
    p.add_argument("--baseline")
    p.add_argument("--script", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--kind", default="")
    p.add_argument("--score-direction", choices=("higher-is-better", "lower-is-better"),
                   default="higher-is-better")
    p.set_defaults(func=cmd_register_yardstick)
    p = sub.add_parser("yardstick")
    p.add_argument("--baseline")
    p.add_argument("--side", choices=("baseline", "candidate"), required=True)
    p.add_argument("--patch")
    p.set_defaults(func=cmd_yardstick)
    p = sub.add_parser("fidelity")
    p.add_argument("--pairs", help="optional audit against the complete recorded join")
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_fidelity)
    p = sub.add_parser("verdict")
    p.add_argument("--baseline-json", required=True)
    p.add_argument("--candidate-json", required=True)
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_verdict)
    p = sub.add_parser("compare")
    p.add_argument("--baseline-json", required=True)
    p.add_argument("--candidate-json", required=True)
    p.set_defaults(func=cmd_compare)
    p = sub.add_parser("slow-loop")
    p.add_argument("--baseline")
    p.add_argument("--candidate-baseline")
    p.add_argument("--worktree", required=True)
    p.add_argument("--patch", required=True)
    p.add_argument("--keep-worktree", action="store_true")
    p.add_argument("--final-retest", action="store_true")
    p.set_defaults(func=cmd_slow_loop)
    p = sub.add_parser("open-retest")
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_open_retest)
    p = sub.add_parser("closeout")
    p.add_argument("--baseline")
    p.add_argument("--evidence", required=True)
    p.set_defaults(func=cmd_closeout)
    p = sub.add_parser("restart-check")
    p.add_argument("--baseline")
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_restart_check)
    p = sub.add_parser("continue-closure")
    p.add_argument("--baseline")
    p.set_defaults(func=cmd_continue_closure)
    p = sub.add_parser("finish")
    p.add_argument("--checked", action="append", metavar="PATH",
                   help="tracked non-test internal/, cmd/, scripts/ or docs/design/ .md or .json actually inspected, repeat per file")
    p.add_argument("--baseline")
    p.add_argument("--outcome", required=True)
    p.add_argument("--reason", default="")
    p.add_argument("--retry", default="")
    p.add_argument("--evidence-tier", default="")
    p.add_argument("--product-pr", default="")
    p.add_argument("--product-paths", default="")
    p.add_argument("--product-extra-reason", default="")
    p.set_defaults(func=cmd_finish)
    p = sub.add_parser("costs", help="read selected finished rounds without starting a comparison")
    p.add_argument("--round-key", action="append", required=True)
    p.add_argument("--usage", type=Path, help="optional whole-round aggregate counters")
    p.set_defaults(func=cmd_costs)
    p = sub.add_parser("status")
    p.add_argument("--baseline")
    p.add_argument("--brief", action="store_true", help="show remaining budget and search advice")
    p.add_argument("--round-key", help="refuse if the latest round is not this key")
    p.add_argument("--screen-plan", type=int, nargs=3, metavar=("CANDIDATES", "SKIPS", "SETUP_SECONDS"),
                   help="forecast incremental screening costs without consuming budget")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("scope")
    p.add_argument("--selector", required=True)
    p.add_argument("--baseline", default="HEAD")
    p.add_argument("--expect-digest", help="return 1 when the population changed")
    p.set_defaults(func=cmd_scope)
    p = sub.add_parser("inventory")
    p.add_argument("--focus", action="store_true", help="compact discovery without running the suite")
    p.add_argument("--signals", type=Path, help="local sanitized aggregate counts for this HEAD")
    p.set_defaults(func=cmd_inventory)
    p = sub.add_parser("handoff")
    p.add_argument("--current", action="store_true")
    p.add_argument("--baseline")
    p.add_argument("--round-key", help="refuse if the retrieved handoff is not this key")
    p.set_defaults(func=cmd_handoff)
    p = sub.add_parser("debug-note")
    p.add_argument("--round-key")
    p.add_argument("--step", required=True)
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_debug_note)
    p = sub.add_parser("debug-report")
    p.add_argument("--round-key")
    p.set_defaults(func=cmd_debug_report)
    p = sub.add_parser("self-review")
    p.add_argument("--round-key")
    p.add_argument("--triage", action="store_true")
    p.set_defaults(func=cmd_self_review)
    for name in BRIEF_TRANSITIONS:
        sub.choices[name].add_argument("--brief", action="store_true",
                                      help="print the decision and retain full evidence in round state")
    p = sub.add_parser("n4-counterexample")
    p.set_defaults(func=cmd_n4_counterexample)
    args = parser.parse_args(argv)
    if args.cmd == "begin":
        return begin_round(args)
    COMMAND_TRACE.set(None)
    captured = io.StringIO()
    real_out = sys.stdout
    error = None
    code = 0
    try:
        sys.stdout = captured
        try:
            result = args.func(args)
            code = 0 if result is None else int(result)
        except SystemExit as exc:
            if isinstance(exc.code, int):
                code = exc.code
            elif exc.code is None:
                code = 0
            else:
                error = str(exc.code)
                code = 1
        except Exception as exc:
            record = COMMAND_TRACE.get()
            if record is not None:
                try:
                    append_debug_event(record, {"kind": "runner", "step": args.cmd,
                                                "at_ns": time.time_ns(), "exit": 1,
                                                "exception_type": type(exc).__name__})
                except Exception:
                    print("debug crash recording failed", file=sys.stderr)
            raise
    finally:
        sys.stdout = real_out
    output = captured.getvalue()
    if output:
        # Project only stdout. The recorded trace below consumes the original payload.
        if code == 0 and args.cmd in BRIEF_TRANSITIONS and args.brief:
            try:
                view = transition_summary(json.loads(output))
                real_out.write(json.dumps(view, separators=(",", ":")) + "\n")
            except (KeyError, TypeError, ValueError, AttributeError):
                # A display problem must never invite replaying a completed mutation.
                real_out.write(output)
        else:
            real_out.write(output)
    try:
        record_command_event(args, output, code, error)
        if args.cmd == "finish" and code == 0:
            record = COMMAND_TRACE.get()
            if record and record.get("status") in TERMINAL:
                with state_lock():
                    fresh = json.loads(state_path(record["round_key"]).read_text(encoding="utf-8"))
                    write_debug_report(fresh)
                    save_record(fresh)
    except (Exception, SystemExit) as exc:
        print(f"debug recording failed: {exc}", file=sys.stderr)
    if error:
        print(error, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
