#!/usr/bin/env python3
"""Classify a saved lab matrix. Does not dispatch, recover or invent PASS.

Empty samples, missing required counters, UNKNOWN, MCP errors, table-name
presence and Start SUCCEEDED are not isolation or refuse proof.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")
CLAIMS = frozenset({"PASS", "FAIL", "OPEN", "BLOCKED"})
KINDS = frozenset({"success", "expected_refuse", "isolation", "observe"})
REFUSE_BLOCK = frozenset({"UNKNOWN", "TIMED_OUT"})
ISOLATION_EXPECT = frozenset({"deny"})
ISOLATION_OBSERVED = frozenset({"delivered", "dropped", "refused", "timeout"})
ISOLATION_BLOCKED = frozenset({"dropped", "refused"})


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def _name(value, label):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError(label + " required")
    return value


def _claim(value):
    if value is None:
        return None
    if value not in CLAIMS:
        raise ValueError("claimed verdict must be PASS, FAIL, OPEN or BLOCKED")
    return value


def _int_or_none(value, label):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(label + " must be a non-negative integer")
    return value


def _counter_map(value, label):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(label + " object required")
    out = {}
    for key, item in value.items():
        _name(key, label + " name")
        if item is None:
            out[key] = None
            continue
        if type(item) is not int:
            raise ValueError(label + " values must be integers or null")
        out[key] = item
    return out


def classify_row(row):
    if not isinstance(row, dict):
        raise ValueError("matrix row object required")
    name = _name(row.get("name"), "row name")
    kind = row.get("kind")
    if kind not in KINDS:
        raise ValueError("row kind must be success, expected_refuse, isolation or observe")
    claimed = _claim(row.get("claimed"))
    gaps = []
    sample_count = _int_or_none(row.get("sample_count"), "sample_count")
    if sample_count is None or sample_count == 0:
        gaps.append("empty_sample")
    required = row.get("required_counters") or []
    if not isinstance(required, list):
        raise ValueError("required_counters list required")
    counters = _counter_map(row.get("counters"), "counters")
    for key in required:
        _name(key, "required counter")
        if key not in counters or counters[key] is None:
            gaps.append("missing_counter:" + key)
    required_fields = row.get("required_fields") or []
    if not isinstance(required_fields, list):
        raise ValueError("required_fields list required")
    fields = row.get("fields") if isinstance(row.get("fields"), dict) else {}
    if row.get("fields") is not None and not isinstance(row.get("fields"), dict):
        raise ValueError("fields object required")
    for key in required_fields:
        _name(key, "required field")
        if key not in fields or fields[key] in (None, ""):
            gaps.append("missing_field:" + key)
    state = row.get("operation_state")
    error = row.get("mcp_error")
    if error not in (None, False, ""):
        gaps.append("mcp_error")
    if kind == "success":
        if state != "SUCCEEDED":
            gaps.append("operation")
        guest_exit = row.get("guest_exit")
        if type(guest_exit) is not int or guest_exit != 0:
            gaps.append("guest_exit")
    elif kind == "expected_refuse":
        if state in REFUSE_BLOCK:
            gaps.append("unknown_is_not_refuse")
        elif error not in (None, False, ""):
            pass
        elif state != "FAILED":
            gaps.append("refuse_requires_failed")
        if row.get("attributed") is not True:
            gaps.append("refuse_unattributed")
    elif kind == "isolation":
        # Table names, Start SUCCEEDED and a caller-stamped traffic.pass are
        # recorded only. Isolation needs an observed deny probe with packets.
        traffic = row.get("traffic") if isinstance(row.get("traffic"), dict) else None
        if row.get("traffic") is not None and traffic is None:
            raise ValueError("traffic object required")
        expected = traffic.get("expected") if traffic else None
        observed = traffic.get("observed") if traffic else None
        packets = _int_or_none(
            traffic.get("packet_count") if traffic else None, "packet_count")
        bytes_seen = _int_or_none(
            traffic.get("byte_count") if traffic else None, "byte_count")
        if expected not in ISOLATION_EXPECT:
            gaps.append("isolation_requires_deny_probe")
        if observed not in ISOLATION_OBSERVED:
            gaps.append("isolation_open")
        if (packets is None or packets == 0) and (bytes_seen is None or bytes_seen == 0):
            gaps.append("empty_packet_sample")
        if observed == "timeout":
            gaps.append("timeout_is_not_isolation")
        if expected == "deny" and observed == "delivered":
            gaps.append("isolation_broken")
        elif expected == "deny" and observed in ISOLATION_BLOCKED:
            pass
        elif observed in ISOLATION_OBSERVED:
            gaps.append("isolation_open")
        if row.get("nft_tables_present") is True and (
                expected != "deny" or observed not in ISOLATION_BLOCKED):
            gaps.append("table_name_is_not_isolation")
        if row.get("operation_state") == "SUCCEEDED" and (
                expected != "deny" or observed not in ISOLATION_BLOCKED):
            gaps.append("start_success_is_not_isolation")
    elif kind == "observe":
        if state in REFUSE_BLOCK:
            gaps.append("unknown")
    supported = "PASS" if not gaps else (
        "FAIL" if "isolation_broken" in gaps else (
            "BLOCKED" if "unknown" in gaps or "unknown_is_not_refuse" in gaps
            else "OPEN"))
    if claimed == "PASS" and supported != "PASS":
        verdict = "FAIL" if supported == "FAIL" else "OPEN"
        gaps.append("claimed_pass")
    elif claimed in {"FAIL", "OPEN", "BLOCKED"}:
        verdict = claimed
    else:
        verdict = supported
    return {
        "name": name,
        "kind": kind,
        "claimed": claimed,
        "operation_state": state,
        "nft_tables_present": row.get("nft_tables_present"),
        "gaps": gaps,
        "verdict": verdict,
    }


def classify_matrix(matrix):
    if not isinstance(matrix, dict):
        raise ValueError("matrix object required")
    rows = matrix.get("rows")
    if not isinstance(rows, list):
        raise ValueError("matrix rows list required")
    if not rows:
        return {
            "scope": "LAB_HARNESS_MATRIX",
            "verdict": "OPEN",
            "gaps": ["empty_matrix"],
            "rows": [],
            "dispatch": False,
            "recover": False,
        }
    classified = [classify_row(row) for row in rows]
    verdicts = [row["verdict"] for row in classified]
    if "FAIL" in verdicts:
        verdict = "FAIL"
    elif "BLOCKED" in verdicts:
        verdict = "BLOCKED"
    elif "OPEN" in verdicts:
        verdict = "OPEN"
    elif all(item == "PASS" for item in verdicts):
        verdict = "PASS"
    else:
        verdict = "OPEN"
    claimed = _claim(matrix.get("claimed"))
    gaps = []
    if claimed == "PASS" and verdict != "PASS":
        gaps.append("claimed_pass")
        verdict = "OPEN" if verdict != "FAIL" else "FAIL"
    return {
        "scope": "LAB_HARNESS_MATRIX",
        "verdict": verdict,
        "claimed": claimed,
        "gaps": gaps,
        "rows": classified,
        "dispatch": False,
        "recover": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = classify_matrix(load_json(args.matrix))
        print(json.dumps(result, indent=2, sort_keys=True))
        if result["verdict"] != "PASS":
            return 1
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
