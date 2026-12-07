#!/usr/bin/env python3
"""Optional, read-only Markdown review. Findings are advisory, never a gate."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = {".md", ".mdx"}
HISTORICAL = {
    "dev/LEARNING_INBOX.md",
    "dev/skills/box-development/SKILL.md",
    "dev/skills/task-resume/SKILL.md",
    "dev/skills/verification/SKILL.md",
    "dev/skills/continuous-learning/SKILL.md",
    "dev/skills/harness-improver/SKILL.md",
    "docs/development/RELEASE_CONTROLLER_CORRECTNESS_RECOVERY_PLAN.md",
}
CATALOG = "docs/design/MCP_TOOLS.md"
DISCOVERY = "internal/control/server_test.go"
SCHEMA = "internal/state/store.go"
SELECTOR = "V1_PUBLISHED_RELEASE"
INLINE = re.compile(r"\]\((<[^>\n]+>|[^\s)]+)")
REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
HISTORICAL_WORDS = re.compile(
    r"\b(?:historical|original|earlier|previous|legacy|formerly|dated|example|"
    r"at that|at the time|pre-release|prerelease|candidate|proposed)\b|\bRC\d+\b", re.I
)
CLAIMS = {
    "tool_count": re.compile(r"\b(?:current|public|registered) (?:MCP )?(?:tool catalog|catalog|inventory)\s*(?:[—:=]|has|contains|is)?\s*(\d+)\s+tools?\b|\b(?:current|exact)\s+(\d+)\s+(?:public |MCP )?tools\b", re.I),
    "schema": re.compile(r"\b(?:current|supported)\s+(?:database |SQLite )?schema(?: version)?\s*(?:[=:]|is)?\s*`?(\d+)\b", re.I),
    "stable": re.compile(r"\b(?:verified public release|current stable(?: release| distribution)?|latest stable(?: release)?)\s*(?:[=:]|is)?\s*\[?`?(v\d+\.\d+\.\d+)\b(?![-.\d])", re.I),
}


def historical(path):
    return path.startswith(("docs/history/", "dev/legacy/")) or path in HISTORICAL


def markdown(path):
    return PurePosixPath(path).suffix.lower() in MARKDOWN


def visible_lines(text):
    """Ignore fenced examples; return original line numbers."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE.match(line)
        if fence:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not line[match.end():].strip():
                fence = None
            continue
        if match:
            fence = match[1]
            continue
        yield number, line


def anchors(lines):
    seen = Counter()
    found = set()
    for _, line in lines:
        match = HEADING.match(line)
        if match:
            # Common GitHub heading slugs; not a complete Markdown renderer.
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match[1])
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            number = seen[slug]
            seen[slug] += 1
            found.add(slug + (f"-{number}" if number else ""))
        found.update(re.findall(r'(?:id|name)=["\']([^"\']+)["\']', line))
    return found


def paragraphs(lines):
    """Exact repeated substantial prose, normalized only for whitespace."""
    chunk = []
    start = 0
    last = 0
    for number, line in [*lines, (0, "")]:
        prose = bool(line.strip()) and not re.match(r"\s*(?:[#|>]|[-+*]\s|\d+[.)]\s|\[.*\]:|<|---)", line)
        if chunk and (not prose or number != last + 1):
            text = " ".join(" ".join(chunk).split())
            if len(text) >= 120 and not HISTORICAL_WORDS.search(text):
                yield start, text
            chunk = []
        if prose:
            if not chunk:
                start = number
            chunk.append(line.strip())
        last = number


def read(root, path):
    file = root / path
    if not file.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"path leaves repository: {path}")
    return file.read_text(encoding="utf-8")


def one(pattern, text):
    matches = re.findall(pattern, text, re.M)
    return matches[0] if len(matches) == 1 else None


def facts(root):
    """Use checked-out sources, not a second hardcoded inventory or version."""
    unavailable = []
    values = {}
    names = None
    for key, path, pattern in (
        ("schema", SCHEMA, r"^const SchemaVersion\s*=\s*(\d+)\s*$"),
        ("stable", SELECTOR, r"^(v\d+\.\d+\.\d+)\s*$"),
        ("inventory", DISCOVERY, r"expected\s*:=\s*\[\]string\s*\{([^}]+)\}"),
    ):
        try:
            value = one(pattern, read(root, path))
        except FileNotFoundError:
            value = None
        if not value:
            unavailable.append(f"{key}: source pattern unavailable ({path})")
        elif key == "inventory":
            names = re.findall(r'"([a-z][a-z0-9_]+)"', value)
            if not names or len(names) != len(set(names)):
                names = None
                unavailable.append(f"inventory: ambiguous source ({path})")
            else:
                values["tool_count"] = str(len(names))
        else:
            values[key] = value
    return values, names, unavailable


def audit(root, paths, selected):
    # Current documents form the duplicate-comparison corpus. Historical
    # documents are read only when explicitly selected or used as anchor targets.
    documents = {
        path: list(visible_lines(read(root, path)))
        for path in sorted(paths)
        if markdown(path) and (path in selected or not historical(path))
    }
    headings = {path: anchors(lines) for path, lines in documents.items()}

    def target_anchors(path):
        if path not in headings:
            headings[path] = anchors(visible_lines(read(root, path)))
        return headings[path]
    directories = {p.as_posix() for path in paths for p in PurePosixPath(path).parents}
    values, expected, unavailable = facts(root)
    findings = []

    def add(kind, path, line, detail):
        findings.append(dict(kind=kind, path=path, line=line, detail=detail))

    groups = defaultdict(list)
    for path, lines in documents.items():
        if not historical(path):
            for line, paragraph in paragraphs(lines):
                groups[paragraph].append((path, line))
        if path not in selected:
            continue
        for number, line in lines:
            links = INLINE.findall(line)
            ref = REFERENCE.match(line)
            if ref:
                links.append(ref[1])
            for url in links:
                try:
                    target = urlsplit(url.strip("<>"))
                except ValueError:
                    continue
                if target.scheme or target.netloc or target.path.startswith("/"):
                    continue
                name = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(target.path))) if target.path else path
                if name not in paths and name not in directories:
                    add("missing_path", path, number, name)
                elif (target.fragment and name in paths and markdown(name)
                      and unquote(target.fragment) not in target_anchors(name)):
                    add("missing_anchor", path, number, name + "#" + unquote(target.fragment))
            if historical(path) or HISTORICAL_WORDS.search(line):
                continue
            for key, pattern in CLAIMS.items():
                for match in pattern.finditer(line):
                    value = next(x for x in match.groups() if x is not None)
                    if key in values and value != values[key]:
                        add("fact_drift", path, number, f"{key}: says {value}; source says {values[key]}")
        if path == CATALOG:
            rows = [(n, m[1]) for n, line in lines if (m := re.match(r"^\|\s*`([a-z][a-z0-9_]+)`\s*\|", line))]
            names = [name for _, name in rows]
            for name, count in Counter(names).items():
                if count > 1:
                    add("catalog_duplicate", path, next(n for n, x in rows if x == name), name)
            if expected is not None:
                missing, extra = sorted(set(expected) - set(names)), sorted(set(names) - set(expected))
                if missing or extra:
                    add("catalog_inventory", path, 1, f"missing={missing}; extra={extra}")
            for n, line in lines:
                m = re.match(r"^## Public catalog\s*[—:-]\s*(\d+) tools\b", line)
                if m and int(m[1]) != len(set(names)):
                    add("catalog_count", path, n, f"heading says {m[1]}; unique rows={len(set(names))}")
    for locations in groups.values():
        if len({p for p, _ in locations}) < 2:
            continue
        for path, line in locations:
            if path in selected:
                others = ", ".join(f"{p}:{n}" for p, n in locations if p != path)
                add("duplicate_prose", path, line, f"also at {others}")
    findings.sort(key=lambda item: (item["path"], item["line"], item["kind"], item["detail"]))
    return {"documents_checked": len(selected), "facts": values,
            "unavailable_fact_sources": unavailable, "findings": findings}


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", help="tracked Markdown files or directories, relative to repository root")
    parser.add_argument("--include-history", action="store_true", help="include historical link checks")
    parser.add_argument("--json", action="store_true", help="machine-readable advisory report")
    args = parser.parse_args(argv)
    try:
        raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
        paths = {p.decode("utf-8") for p in raw.split(b"\0") if p}
        available = {p for p in paths if markdown(p)}
        if args.paths:
            selected = set()
            for value in args.paths:
                prefix = posixpath.normpath(value)
                matching = {p for p in available if p == prefix or p.startswith(prefix + "/") or prefix == "."}
                if not matching:
                    raise ValueError(f"no tracked Markdown matches: {value}")
                selected.update(matching)
        else:
            selected = {p for p in available if args.include_history or not historical(p)}
        report = audit(root, paths, selected)
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Documentation audit could not complete: {error}\n")
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    else:
        for finding in report["findings"]:
            print(f"{finding['path']}:{finding['line']}: {finding['kind']}: {finding['detail']}")
        for note in report["unavailable_fact_sources"]:
            print("NOTE:", note)
        print(f"Advisory audit: {report['documents_checked']} documents, {len(report['findings'])} findings (review, not a gate).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
