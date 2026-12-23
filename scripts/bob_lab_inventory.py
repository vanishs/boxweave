#!/usr/bin/env python3
"""Classify owned Boxes, files and UNKNOWN navigation hints from saved lists."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

from bob_unknown_evidence import OID, unknown_route

BOX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PREFIX = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute receipt path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def page_cursor(receipt):
    if not isinstance(receipt, dict):
        return None
    page = receipt.get("page") if isinstance(receipt.get("page"), dict) else receipt
    return receipt.get("next_cursor") or page.get("next_cursor")


def classify(boxes=None, operations=None, prefix=None, files=None):
    if prefix is not None and not PREFIX.fullmatch(prefix):
        raise ValueError("owned name prefix required")
    owned, other = [], []
    box_cursor = None
    if boxes is not None:
        rows = boxes.get("boxes")
        if not isinstance(rows, list):
            raise ValueError("box_list receipt required")
        box_cursor = page_cursor(boxes)
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("box record required")
            box_id = row.get("box_id")
            name = row.get("name") or ""
            if not isinstance(box_id, str) or not BOX.fullmatch(box_id):
                raise ValueError("owned Box UUID required")
            item = {
                "box_id": box_id,
                "name": name,
                "native_state": row.get("native_state"),
                "nesting": row.get("nesting"),
            }
            if prefix is None or name.startswith(prefix):
                owned.append(item)
            else:
                other.append(item)
    unknown = []
    op_cursor = None
    if operations is not None:
        page = operations.get("page") if isinstance(operations.get("page"), dict) else operations
        rows = page.get("operations")
        if not isinstance(rows, list):
            raise ValueError("operation_list receipt required")
        op_cursor = page_cursor(operations)
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("operation record required")
            oid = row.get("operation_id")
            if not isinstance(oid, str) or not OID.fullmatch(oid):
                raise ValueError("original operation ID required")
            if row.get("state") == "UNKNOWN":
                unknown.append({
                    "operation_id": oid,
                    "next_check": unknown_route(row),
                    "action": row.get("action"),
                    "box_id": row.get("box_id") or row.get("box_uuid"),
                    "work_ref": row.get("work_ref"),
                })
    listed = []
    file_cursor = None
    if files is not None:
        page = files.get("page") if isinstance(files.get("page"), dict) else files
        rows = files.get("entries")
        if rows is None:
            rows = files.get("files")
        if rows is None:
            rows = page.get("entries") if isinstance(page, dict) else None
        if rows is None:
            rows = page.get("files") if isinstance(page, dict) else None
        if not isinstance(rows, list):
            raise ValueError("box_file_list receipt required")
        file_cursor = page_cursor(files)
        complete = files.get("complete")
        if complete is None and isinstance(page, dict):
            complete = page.get("complete")
        incomplete_reason = files.get("incomplete_reason")
        if incomplete_reason is None and isinstance(page, dict):
            incomplete_reason = page.get("incomplete_reason")
        if complete is False or incomplete_reason:
            file_cursor = file_cursor or incomplete_reason or "incomplete"
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("file record required")
            listed.append({
                "path": row.get("path") or row.get("name"),
                "mode": row.get("mode"),
                "size": row.get("size"),
            })
    incomplete = bool(box_cursor or op_cursor or file_cursor)
    return {
        "scope": "LAB_INVENTORY",
        "prefix": prefix,
        "owned": owned,
        "other": other,
        "unknown": unknown,
        "files": listed,
        "box_next_cursor": box_cursor,
        "operation_next_cursor": op_cursor,
        "file_next_cursor": file_cursor,
        "verdict": "INCOMPLETE" if incomplete else "COMPLETE",
        "recover": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boxes", type=Path)
    parser.add_argument("--operations", type=Path)
    parser.add_argument("--files", type=Path)
    parser.add_argument("--prefix")
    args = parser.parse_args(argv)
    try:
        if args.boxes is None and args.operations is None and args.files is None:
            raise ValueError("saved box_list, operation_list or box_file_list receipt required")
        result = classify(
            load_json(args.boxes) if args.boxes else None,
            load_json(args.operations) if args.operations else None,
            args.prefix,
            load_json(args.files) if args.files else None)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "COMPLETE" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
