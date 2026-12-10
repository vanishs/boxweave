"""Summarize existing portable MCP acceptance reports; never run or resume tests."""
import json
import math
import os
from pathlib import Path
import re
import stat

from .common import HarnessError

MAX_INDEX = 1024 * 1024
HEAD = re.compile(r"[0-9a-f]{40}")
CASE = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
KINDS = {"INSTALLED_LOCAL_MCP", "INSTALLED_HOSTED_MCP", "HOSTED_MCP_PRECONDITION_NOT_MET"}
VERDICTS = {"PASS", "FAIL", "ERROR", "INTERRUPTED", "SKIP", "RUNNING",
            "BLOCKED_UNKNOWN", "BLOCKED_BUSY", "BLOCKED_TIMEOUT", "BLOCKED_UNSETTLED", "BLOCKED_UNCERTAIN"}


def unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate report field")
        value[key] = item
    return value


def read_index(directory):
    # Read only the named report index, never an issuance record or journal.
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected report directory")
    fd = os.open(directory / "index.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_INDEX:
            raise ValueError("invalid report size or file type")
        raw = stream.read(MAX_INDEX + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_INDEX
                or before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size):
            raise ValueError("report changed during read")
    return json.loads(raw, object_pairs_hook=unique)


def number(value):
    return type(value) in (int, float) and 0 <= value <= 10**12 and math.isfinite(value)


def summarize(index):
    if (not isinstance(index, dict) or type(index.get("schema_version")) is not int
            or index["schema_version"] != 1 or index.get("profile") not in ("smoke", "affected", "full")
            or index.get("evidence_kind") not in KINDS or index.get("verdict") not in VERDICTS
            or not number(index.get("elapsed_seconds"))):
        raise ValueError("invalid acceptance index")
    candidate = index.get("candidate", {})
    if not isinstance(candidate, dict):
        raise ValueError("invalid candidate")
    source = index.get("source_commit", candidate.get("commit"))
    if source is not None and (not isinstance(source, str) or not HEAD.fullmatch(source)):
        raise ValueError("invalid source")
    if "commit" in candidate and candidate["commit"] != source:
        raise ValueError("conflicting source")
    cases = index.get("selected_cases")
    if cases is not None and (not isinstance(cases, list) or len(cases) > 256
            or any(not isinstance(case, str) or not CASE.fullmatch(case) for case in cases)
            or len(set(cases)) != len(cases)):
        raise ValueError("invalid selected cases")
    stages = index.get("stages")
    if not isinstance(stages, list) or len(stages) > 3:
        raise ValueError("invalid stages")
    rows = []
    for stage in stages:
        if (not isinstance(stage, dict) or stage.get("id") not in ("setup", "cases", "teardown")
                or stage["id"] in [row["id"] for row in rows] or stage.get("verdict") not in VERDICTS):
            raise ValueError("invalid stage")
        calls, elapsed = stage.get("tool_calls"), stage.get("elapsed_seconds")
        if calls is not None and (type(calls) is not int or not 0 <= calls <= 10**12):
            raise ValueError("invalid call count")
        if elapsed is not None and not number(elapsed):
            raise ValueError("invalid duration")
        rows.append({"id": stage["id"], "recorded_verdict": stage["verdict"],
                     "tool_calls": calls, "elapsed_seconds": elapsed})
    if index["verdict"] == "PASS" and (not source or not cases or not rows
            or "cases" not in [row["id"] for row in rows]
            or any(row["recorded_verdict"] != "PASS" for row in rows)):
        raise ValueError("incomplete recorded success")
    complete_counts = bool(rows) and all(row["tool_calls"] is not None for row in rows)
    return {"source_commit": source, "profile": index["profile"],
            "recorded_evidence_kind": index["evidence_kind"], "recorded_verdict": index["verdict"],
            "selected_cases": cases, "elapsed_seconds": index["elapsed_seconds"], "stages": rows,
            "reported_stage_tool_calls": sum(row["tool_calls"] for row in rows) if complete_counts else None,
            "owner_shell_interventions": None}


def collect(directories):
    if not 1 <= len(directories) <= 8:
        raise HarnessError("Select one to eight existing acceptance report directories")
    reports = []
    for position, directory in enumerate(directories, 1):
        try:
            reports.append({"report": position, **summarize(read_index(directory))})
        except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
            reports.append({"report": position, "error": "REPORT_MISSING_OR_INVALID"})
    complete = all("error" not in row for row in reports)
    same_selection = complete and all(row["selected_cases"] for row in reports) and all(
        (row["profile"], row["selected_cases"]) == (reports[0]["profile"], reports[0]["selected_cases"])
        for row in reports)
    return {"reports": reports, "same_selection": bool(same_selection),
            "comparison_scope": "RECORDED_INDEX_ONLY_NOT_LIVE_PROOF"}, complete
