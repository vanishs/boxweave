#!/usr/bin/env python3
"""Bind or verify candidate binary and wrapper digests. A pin is identity, not install approval."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from bob_lab_identity import DIGEST, SHA, file_digest


SCOPE = "CANDIDATE_PIN_RECEIPT"


def write_pin(binary, wrapper, commit, output):
    if not isinstance(commit, str) or not SHA.fullmatch(commit):
        raise ValueError("expected exact source commit required")
    binary_record = file_digest(binary)
    wrapper_record = file_digest(wrapper)
    receipt = {
        "scope": SCOPE,
        "commit": commit,
        "binary": {k: binary_record[k] for k in ("path", "size", "sha256", "mode")},
        "wrapper": {k: wrapper_record[k] for k in ("path", "size", "sha256", "mode")},
    }
    output = Path(output)
    if not output.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return receipt


def load_pin(path, expected_sha256=None):
    record = file_digest(path, limit=1024 * 1024)
    if expected_sha256 is not None:
        if not DIGEST.fullmatch(expected_sha256) or record["sha256"] != expected_sha256:
            raise ValueError("pin receipt bytes differ")
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("scope") != SCOPE:
        raise ValueError("candidate pin receipt required")
    if not SHA.fullmatch(str(value.get("commit", ""))):
        raise ValueError("pin commit missing")
    for key in ("binary", "wrapper"):
        row = value.get(key)
        if (not isinstance(row, dict) or not DIGEST.fullmatch(str(row.get("sha256", "")))
                or not isinstance(row.get("size"), int) or row["size"] < 1):
            raise ValueError("pin file record missing")
    return value, record


def check_pin(path, *, binary=None, wrapper=None, expected_sha256=None, expect_commit=None):
    receipt, record = load_pin(path, expected_sha256)
    mismatches = []
    if expect_commit is not None and receipt["commit"] != expect_commit:
        mismatches.append("commit")
    binary_path = Path(binary) if binary is not None else Path(receipt["binary"]["path"])
    wrapper_path = Path(wrapper) if wrapper is not None else Path(receipt["wrapper"]["path"])
    actual_binary = file_digest(binary_path)
    actual_wrapper = file_digest(wrapper_path)
    for label, actual, expected in (("binary", actual_binary, receipt["binary"]),
                                    ("wrapper", actual_wrapper, receipt["wrapper"])):
        if actual["sha256"] != expected["sha256"] or actual["size"] != expected["size"]:
            mismatches.append(label)
    return {
        "scope": "CANDIDATE_PIN_CHECK",
        "receipt_sha256": record["sha256"],
        "commit": receipt["commit"],
        "binary": actual_binary,
        "wrapper": actual_wrapper,
        "mismatches": mismatches,
        "verdict": "MATCH" if not mismatches else "MISMATCH",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    write = sub.add_parser("write")
    write.add_argument("--binary", type=Path, required=True)
    write.add_argument("--wrapper", type=Path, required=True)
    write.add_argument("--commit", required=True)
    write.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("--receipt", type=Path, required=True)
    check.add_argument("--receipt-sha256")
    check.add_argument("--binary", type=Path)
    check.add_argument("--wrapper", type=Path)
    check.add_argument("--expect-commit")
    args = parser.parse_args(argv)
    try:
        if args.action == "write":
            receipt = write_pin(args.binary.resolve(), args.wrapper.resolve(),
                                args.commit, args.output.resolve())
            print(json.dumps(receipt, indent=2, sort_keys=True))
            return 0
        result = check_pin(args.receipt.resolve(), binary=args.binary, wrapper=args.wrapper,
                           expected_sha256=args.receipt_sha256, expect_commit=args.expect_commit)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "MATCH" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
