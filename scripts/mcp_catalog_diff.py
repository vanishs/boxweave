#!/usr/bin/env python3
"""Compare MCP discovery at two reviewed local commits. Runs Go source fixtures."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import mcp_catalog_docs
import release_plan


def strip_description(schema):
    """Only visit schema positions, not user keys, examples, defaults or enums."""
    if not isinstance(schema, dict):
        return 0
    chars = 0
    if isinstance(schema.get("description"), str):
        chars += len(schema.pop("description"))
    for key in ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas"):
        children = schema.get(key)
        if isinstance(children, dict):
            for child in children.values():
                chars += strip_description(child)
    for key in ("additionalProperties", "propertyNames", "items", "additionalItems", "contains",
                "if", "then", "else", "not", "unevaluatedItems", "unevaluatedProperties",
                "contentSchema", "prefixItems", "oneOf", "allOf", "anyOf"):
        child = schema.get(key)
        if isinstance(child, list):
            for item in child:
                chars += strip_description(item)
        else:
            chars += strip_description(child)
    return chars


def structure(snapshot):
    mcp_catalog_docs.reference(snapshot)
    result = deepcopy(snapshot)
    result.pop("source", None)
    init = result["initialize"]
    instructions = init.pop("instructions", "")
    if not isinstance(instructions, str):
        raise ValueError("invalid server instructions")
    chars = len(instructions)
    for entry in result["tools"] + result["resourceTemplates"]:
        if isinstance(entry.get("description"), str):
            chars += len(entry.pop("description"))
    for tool in result["tools"]:
        for key in ("inputSchema", "outputSchema"):
            chars += strip_description(tool.get(key))
    return result, dict(source=snapshot["source"], tool_count=len(result["tools"]),
                        prose_chars=chars, instructions_chars=len(instructions),
                        instructions_first_paragraph_bytes=len(instructions.partition("\n")[0].encode("utf-8")))


def different(left, right):
    # JSON booleans and numbers compare equal in Python. Array order matters.
    return sorted(key for key in left.keys() | right.keys() if key not in left or key not in right
                  or json.dumps(left[key], sort_keys=True) != json.dumps(right[key], sort_keys=True))


def tools(snapshot):
    return {entry["name"]: entry for entry in snapshot["tools"]}


def compare(before, after):
    first, first_metrics = structure(before)
    last, last_metrics = structure(after)
    structural = different(first, last)
    changed = [key for key in different(before, after) if key != "source"]
    return dict(verdict="STRUCTURAL" if structural else "WORDING_ONLY" if changed else "UNCHANGED",
                before=first_metrics, after=last_metrics, changed_sections=changed,
                structural_sections=structural, changed_tools=different(tools(before), tools(after)),
                structural_tools=different(tools(first), tools(last)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, help="full local commit SHA")
    parser.add_argument("--after", required=True, help="full local commit SHA")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        result = compare(release_plan.capture(root, args.before), release_plan.capture(root, args.after))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(result["verdict"] == "STRUCTURAL")


if __name__ == "__main__":
    sys.exit(main())
