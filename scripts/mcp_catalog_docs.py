#!/usr/bin/env python3
"""Generate or check the public MCP reference from authenticated source discovery."""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from release_plan import load_json, MAX_RESPONSE
from release_version_plan import ordered_entries

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = Path("docs/design/MCP_TOOLS.md")
REFERENCE = Path("docs/design/MCP_SCHEMA.json")
FIXTURE = Path("scripts/release_fixtures/catalog_capture_test.go.txt")
TARGET = Path("internal/control/release_catalog_capture_test.go")
BEGIN = "<!-- BEGIN GENERATED MCP CATALOG -->"
END = "<!-- END GENERATED MCP CATALOG -->"


def capture(root: Path, go: str) -> dict:
    """Use the same release probe, but overlay it on the current worktree.

    No git checkout, installed controller, native socket, or external token.
    The existing probe checks protocol, pagination and two independent Actors.
    Keep the release planner's exact-commit worktree and fingerprint independent.
    """
    root = root.resolve()
    if (root / TARGET).exists():
        raise ValueError(f"capture fixture path collision: {TARGET}")
    if not (root / FIXTURE).is_file():
        raise ValueError(f"missing capture fixture: {FIXTURE}")
    keep = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "GOPATH", "GOCACHE",
            "GOMODCACHE", "SSL_CERT_FILE", "SSL_CERT_DIR", "SYSTEMROOT")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    with tempfile.TemporaryDirectory(prefix="boxweave-mcp-docs-") as tmp:
        directory = Path(tmp)
        overlay = directory / "overlay.json"
        output = directory / "catalog.json"
        overlay.write_text(json.dumps({"Replace": {
            str(root / TARGET): str(root / FIXTURE),
        }}), encoding="utf-8")
        env.update(BOXWEAVE_RELEASE_CAPTURE=str(output), GOWORK="off", GOENV="off",
                   GOTOOLCHAIN="auto", CGO_ENABLED="1")
        result = subprocess.run(
            [go, "test", f"-overlay={overlay}", "./internal/control", "-count=1",
             "-run", "^TestReleaseCatalog(Capture|Pagination)$"],
            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=600,
        )
        if result.returncode != 0 or not output.is_file():
            log = result.stdout.decode("utf-8", errors="replace")
            raise ValueError(f"authenticated discovery failed (exit {result.returncode}):\n{log[-4000:]}")
        if output.stat().st_size > MAX_RESPONSE:
            raise ValueError("oversized source discovery capture")
        return load_json(output.read_bytes())


def reference(snapshot: dict) -> dict:
    """Keep wire tool objects intact, including unknown optional SDK metadata."""
    if not isinstance(snapshot, dict):
        raise ValueError("invalid discovery snapshot")
    init = snapshot.get("initialize")
    if not isinstance(init, dict) or init.get("protocolVersion") != "2025-11-25":
        raise ValueError("missing negotiated MCP protocol")
    server = init.get("serverInfo")
    caps = init.get("capabilities")
    if (not isinstance(server, dict) or server.get("name") != "boxweave"
            or not isinstance(caps, dict) or "tools" not in caps):
        raise ValueError("missing BoxWeave tool capability")
    tools = ordered_entries(snapshot.get("tools"), "name")
    if not tools:
        raise ValueError("empty public catalog")
    for tool in tools:
        if not isinstance(tool.get("inputSchema"), dict):
            raise ValueError(f"missing input schema: {tool['name']}")
        for field in ("outputSchema", "annotations"):
            if field in tool and not isinstance(tool[field], dict):
                raise ValueError(f"invalid {field}: {tool['name']}")
        if "description" in tool and not isinstance(tool["description"], str):
            raise ValueError(f"invalid description: {tool['name']}")
        if "readOnlyHint" in tool.get("annotations", {}) and type(tool["annotations"]["readOnlyHint"]) is not bool:
            raise ValueError(f"invalid readOnlyHint: {tool['name']}")
    templates = ordered_entries(snapshot.get("resourceTemplates"), "uriTemplate")
    resources = ordered_entries(snapshot.get("resources"), "uri")
    if resources:
        raise ValueError("unexpected concrete resources in empty source fixture")
    if templates and "resources" not in caps:
        raise ValueError("resource templates without capability")
    result = {"protocolVersion": init["protocolVersion"], "tools": tools,
              "resourceTemplates": templates}
    if "prompts" in caps:
        result["prompts"] = ordered_entries(snapshot.get("prompts"), "name")
    elif "prompts" in snapshot:
        raise ValueError("prompts without capability")
    return result


def json_reference(data: dict) -> bytes:
    # Object keys and discovery collections have stable order. Never sort schema
    # arrays (required/oneOf/enum/etc.) or replace their contents with summaries.
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def cell(value: str) -> str:
    return html.escape(" ".join(value.split()), quote=False).replace("|", "&#124;")


def generated_table(data: dict) -> str:
    tools = data["tools"]
    rows = [
        f"## Public catalog — {len(tools)} tools",
        "",
        "Generated from authenticated source discovery. The read-only column is",
        "the SDK annotation, not an authorization or side-effect guarantee.",
        "Conditional modes (including recovery and readiness) still follow the",
        "[behavioral contracts](MCP_TOOL_CONTRACTS.md). For all input/output",
        "schemas, annotations and resource templates, see [exact JSON](MCP_SCHEMA.json).",
        "",
        "| Tool | SDK read-only hint | Registered description |",
        "|---|---|---|",
    ]
    for tool in tools:
        hint = tool.get("annotations", {}).get("readOnlyHint")
        label = "Yes" if hint is True else "No" if hint is False else "Not advertised"
        rows.append(f"| `{cell(tool['name'])}` | {label} | {cell(tool.get('description', ''))} |")
    return "\n".join(rows)


def replace_region(original: str, table: str) -> bytes:
    if original.count(BEGIN) != 1 or original.count(END) != 1:
        raise ValueError(f"{MARKDOWN}: missing or duplicate generated region markers")
    before, _, rest = original.partition(BEGIN)
    _, found, after = rest.partition(END)
    if not found:
        raise ValueError(f"{MARKDOWN}: reversed generated region markers")
    return (before + BEGIN + "\n\n" + table + "\n\n" + END + after).encode("utf-8")


def render(root: Path, data: dict) -> dict[Path, bytes]:
    original = (root / MARKDOWN).read_text(encoding="utf-8")
    return {
        MARKDOWN: replace_region(original, generated_table(data)),
        REFERENCE: json_reference(data),
    }


def synchronize(root: Path, data: dict, check: bool) -> list[Path]:
    outputs = render(root, data)
    changed = [path for path, contents in outputs.items()
               if not (root / path).is_file() or (root / path).read_bytes() != contents]
    if not check:
        for path in changed:
            (root / path).write_bytes(outputs[path])
    return changed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift without rewriting documentation")
    parser.add_argument("--go", default="go", help="Go executable (default: go)")
    args = parser.parse_args(argv)
    try:
        data = reference(capture(ROOT, args.go))
        changed = synchronize(ROOT, data, args.check)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"MCP catalog capture/generation failed: {exc}", file=sys.stderr)
        return 1
    if args.check and changed:
        for path in changed:
            print(f"MCP catalog drift: {path}", file=sys.stderr)
        print("Run make mcp-catalog and review the generated diff.", file=sys.stderr)
        return 1
    for path in changed:
        print(f"Updated {path}")
    print(f"MCP catalog {'check' if args.check else 'generation'} PASS: {len(data['tools'])} tools")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
