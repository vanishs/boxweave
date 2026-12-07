"""Optional bounded projections of explicitly selected feedback evidence.

No history scans, writes, remote requests, execution, or promotion. These are
caller-supplied reports, not independently authenticated observations.
"""
import hashlib
import json
import re
import stat
from pathlib import Path

from .common import HarnessError

KINDS = ("doctor", "context", "verification", "ci", "operation", "note")
MAX_INPUT = 512 * 1024
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#-]{0,159}")
ASSET = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+")
VERSION = re.compile(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?")
CI_STATES = ("PENDING", "REVIEW_REQUIRED", "REPORTED_SUCCESS", "FAIL", "CANCELLED", "SKIPPED")
OP_STATES = ("ADMITTED", "QUEUED", "RUNNING", "VERIFYING", "SUCCEEDED", "FAILED",
             "CANCELLED", "UNKNOWN", "BLOCKED", "RECOVERING")
DOMAINS = ("BDH", "PRODUCT", "PLATFORM", "ENVIRONMENT", "CLIENT", "UNCLASSIFIED")
OUTCOMES = ("HELPED", "MISLED", "RECURRED", "UNCERTAIN", "CORRECTED")
NOTE_CODES = ("RESOURCE_CONTENTION", "CALL_COUNT", "OUTPUT_VOLUME", "SOURCE_DRIFT",
              "RETRIEVAL_MISS", "PREREQUISITE", "USER_CORRECTION", "OTHER")


def require(condition, message):
    if not condition:
        raise HarnessError(message)


def mapping(value):
    require(isinstance(value, dict), "Expected object in selected report")
    return value


def sequence(value):
    require(isinstance(value, list), "Expected list in selected report")
    return value


def choice(value, allowed):
    require(isinstance(value, str) and value in allowed, "Unsupported observation value")
    return value


def number(value):
    require(type(value) is int and 0 <= value <= 2**63 - 1, "Invalid observation count")
    return value


def enum_or_unknown(value, allowed):
    return value if isinstance(value, str) and value in allowed else "UNRECOGNIZED"


def unique_keys(pairs):
    data = {}
    for key, value in pairs:
        require(key not in data, "Duplicate JSON key")
        data[key] = value
    return data


def load(path):
    # Explicit local files only, not URLs, directories, pipes or final symlinks.
    p = Path(path)
    require(stat.S_ISREG(p.lstat().st_mode), "Selected evidence must be a regular file")
    with p.open("rb") as stream:
        raw = stream.read(MAX_INPUT + 1)
    require(len(raw) <= MAX_INPUT, "Selected evidence exceeds 512 KiB")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HarnessError("Invalid selected JSON report") from exc
    return mapping(data), hashlib.sha256(raw).hexdigest()


def source_match(report, expected):
    require(mapping(report).get("commit") == expected, "Reported source differs from expected SHA")


def project(kind, data, source, ref):
    # Only controlled fields are projected. Never include logs, arbitrary
    # messages, job names, command arguments, environment values or file paths.
    binding = "CALLER_ASSOCIATED"
    if kind == "doctor":
        source_match(data.get("source"), source)
        binding = "REPORTED_SOURCE_MATCH"
        compatibility = mapping(data.get("go_compatibility"))
        facts = {"status": choice(data.get("status"), ("OBSERVED", "BLOCKED")),
                 "go": choice(compatibility.get("status"), ("UNKNOWN", "BELOW_MINIMUM", "COMPATIBLE_MINIMUM")),
                 "blocker_count": len(sequence(data.get("blockers"))),
                 "worktree": enum_or_unknown(data["source"].get("worktree"), ("clean", "dirty", "unknown"))}
        for key in ("installed", "required"):
            value = compatibility.get(key)
            facts[key] = value if isinstance(value, str) and VERSION.fullmatch(value) else None
    elif kind == "context":
        assets = sequence(data.get("assets"))
        ids = [mapping(row).get("id") for row in assets]
        require(all(isinstance(x, str) and len(x) <= 96 and ASSET.fullmatch(x) for x in ids),
                "Invalid asset identity")
        facts = {"status": choice(data.get("status"), ("OBSERVED", "REVIEW_REQUIRED")),
                 "asset_count": len(ids), "first_ids": ids[:3],
                 "finding_count": len(sequence(data.get("findings", [])))}
    elif kind == "verification":
        require(data.get("kind") == "verification" and data.get("schema_version") == 1,
                "Expected registered verification record")
        source_match(data.get("source_before"), source)
        after = mapping(data.get("source_after"))
        result = choice(data.get("result"), ("PASS", "FAIL", "BLOCKED", "UNKNOWN"))
        code = data.get("exit_code")
        require((result == "PASS" and type(code) is int and code == 0)
                or (result == "FAIL" and type(code) is int and code != 0)
                or (result in ("BLOCKED", "UNKNOWN") and code is None), "Inconsistent local result")
        binding = "REPORTED_SOURCE_MATCH" if after.get("commit") == source else "REPORTED_SOURCE_DRIFT"
        facts = {"result": result, "exit_code": code, "output_bytes": number(data.get("output_bytes")),
                 "clean_binding": bool(binding == "REPORTED_SOURCE_MATCH"
                                       and data.get("binding") == "CLEAN_HEAD_OBSERVED"
                                       and data["source_before"].get("worktree") == after.get("worktree") == "clean")}
    elif kind == "ci":
        require(data.get("scope") == "ADVISORY_CI_DIAGNOSTICS" and data.get("source") == source,
                "Expected exact-source CI report")
        require(ref.isascii() and ref.isdecimal(), "CI reference must be the original run ID")
        rows = [mapping(row) for row in sequence(data.get("runs"))]
        matches = [row for row in rows if type(row.get("id")) is int and str(row["id"]) == ref]
        require(len(matches) == 1, "Missing or ambiguous original CI run")
        row = matches[0]
        jobs = sequence(row.get("original_executions"))
        binding = "REPORTED_SOURCE_MATCH"
        facts = {"state": choice(row.get("state"), CI_STATES), "attempt": number(row.get("attempt")),
                 "association": choice(row.get("association"), ("LIVE_HEAD_CHANGED", "LIVE_BASE_CHANGED",
                     "EXACT_CURRENT_ASSOCIATION", "UNVERIFIED", "PR_NOT_BOUND", "NOT_PR")),
                 "original_execution_count": len(jobs),
                 "failed_execution_count": sum(mapping(job).get("state") == "FAIL" for job in jobs)}
        # Supplied observation totals are not all-run traffic. Missing is null.
        reads = mapping(row.get("supplied_read_totals", {}))
        for key in ("http_attempts", "response_bytes", "signed_download_bytes", "legacy_commands"):
            value = reads.get(key)
            facts["supplied_" + key] = number(value) if value is not None else None
    elif kind == "operation":
        op = mapping(data.get("operation"))
        require(op.get("operation_id") == ref and re.fullmatch(r"[0-9a-f]{30,64}", ref),
                "Original Operation identity mismatch")
        facts = {"state": enum_or_unknown(op.get("state"), OP_STATES)}
        diag = mapping(data.get("diagnostic", {}))
        facts["guest_exit_code"] = diag.get("guest_exit_code") if type(diag.get("guest_exit_code")) is int else None
        facts["output_metadata"] = enum_or_unknown(diag.get("output_metadata"),
                ("UNPROVED", "RECORDED_NOT_LIVE_VERIFIED"))
        if "transfer_progress" in data:
            progress = mapping(data["transfer_progress"])
            require(progress.get("transfer_id") == ref, "Transfer identity mismatch")
            total = number(progress.get("total_bytes"))
            prefix = number(progress.get("verified_prefix_bytes"))
            require(prefix <= total, "Invalid transfer prefix")
            facts.update(total_bytes=total, verified_prefix_bytes=prefix,
                         chunk_bytes=number(progress.get("chunk_bytes")),
                         transfer_state=enum_or_unknown(progress.get("state"),
                             ("OPEN", "COMMITTED", "ABORTED", "EXPIRED", "UNKNOWN")),
                         stage_released=progress.get("stage_released")
                         if type(progress.get("stage_released")) is bool else None,
                         snapshot_matches_operation=progress.get("snapshot_matches_operation")
                         if type(progress.get("snapshot_matches_operation")) is bool else None)
    elif kind == "note":
        # A human/agent classifies an actual correction or observation in an
        # existing PR/handoff; this is an explicit claim, not a new ledger.
        require(set(data) == {"domain", "outcome", "code"}, "Expected three controlled note fields")
        facts = {"domain": choice(data.get("domain"), DOMAINS),
                 "outcome": choice(data.get("outcome"), OUTCOMES),
                 "code": choice(data.get("code"), NOTE_CODES)}
    else:
        raise HarnessError("Unsupported signal kind")
    return {"kind": kind, "source": source, "reference": ref, "binding": binding, "facts": facts}


def summarize(inputs):
    require(1 <= len(inputs) <= 8, "Select 1..8 evidence files")
    groups = {}
    for kind, source, ref, path in inputs:
        require(kind in KINDS and SHA.fullmatch(source) and REF.fullmatch(ref),
                "Expected kind, exact source SHA and bounded non-secret evidence reference")
        data, digest = load(path)
        signal = project(kind, data, source, ref)
        identity = (kind, source, ref)
        variants = groups.setdefault(identity, [])
        match = next((v for v in variants if v["signal"] == signal), None)
        if match is None:
            variants.append({"signal": signal, "input_sha256": [digest]})
        elif digest not in match["input_sha256"]:
            match["input_sha256"].append(digest)
    rows = []
    conflicts = 0
    for variants in groups.values():
        conflicts += len(variants) > 1
        for row in variants:
            rows.append(dict(row, conflicting_projection=len(variants) > 1))
    return {"status": "REVIEW_REQUIRED" if conflicts else "PROJECTED",
            "inputs": len(inputs), "distinct_projections": len(rows), "conflicting_identities": conflicts,
            "signals": rows,
            "note": "Selected caller reports only; reference/source matches are not authenticity or current acceptance. "
                    "Conflicting observations are retained; no authority, promotion or automatic persistence."}, int(bool(conflicts))


def register(parser):
    parser.add_argument("--input", nargs=4, action="append", required=True,
                        metavar=("KIND", "SOURCE_SHA", "EVIDENCE_REF", "FILE"),
                        help="Select one existing JSON report (repeat at most eight times)")


def run(args, root):
    return summarize(args.input)
