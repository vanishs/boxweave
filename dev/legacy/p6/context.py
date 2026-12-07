"""Discover canonical assets from the index and skill metadata."""
import re
from pathlib import Path

from .common import HarnessError, repo_path

LINK = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
TOKEN = re.compile(r"[a-z0-9]+")


def domain_rules(root):
    from .records import read_json
    data = read_json(repo_path(root, "dev/context_domains.json"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("domains"), dict):
        raise HarnessError("Invalid context domains")
    domains = data["domains"]
    for path, words in domains.items():
        if not isinstance(words, str) or repo_path(root, path).relative_to(root.resolve()).as_posix() != path:
            raise HarnessError("Invalid context domain")
    return domains


def assets(root):
    items = {}
    for line in repo_path(root, "dev/INDEX.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4 or not re.fullmatch(r"[a-z][a-z0-9-]*(\.[a-z0-9-]+)+", cells[0]):
            continue
        asset_id, summary, links, state = cells
        if asset_id in items:
            raise HarnessError(f"Duplicate asset ID: {asset_id}")
        paths = []
        for href in LINK.findall(links):
            if "://" in href or href.startswith("#"):
                continue
            path = repo_path(root, "dev/" + href.split("#")[0])
            if not path.is_file():
                raise HarnessError(f"Missing asset: {asset_id}: {href}")
            paths.append(path.relative_to(root.resolve()).as_posix())
        if not paths:
            raise HarnessError(f"No local reference: {asset_id}")
        items[asset_id] = {"id": asset_id, "summary": summary, "paths": paths, "status": state}
    if not items:
        raise HarnessError("No assets in dev/INDEX.md")
    canonical = {}
    for directory in (".agents/skills", "dev/skills"):
        for skill in sorted((root / directory).glob("*/SKILL.md")):
            if not skill.resolve().is_relative_to(root.resolve()):
                raise HarnessError("Skill path leaves repository")
            asset_id = "skill." + skill.parent.name
            path = skill.relative_to(root).as_posix()
            # The original body is retained at its original path for explicit
            # historical consumers, but is not loaded during normal discovery.
            if directory == "dev/skills" and asset_id in canonical:
                if path not in items[asset_id]["paths"]:
                    raise HarnessError(f"Unregistered legacy alias: {asset_id}")
                continue
            if directory == "dev/skills" and asset_id in items:
                if items[asset_id]["status"].lower() == "deprecated":
                    continue
            match = re.match(r"---\nname: ([a-z0-9-]+)\ndescription: ([^\n]+)\n---\n",
                             skill.read_text(encoding="utf-8"))
            if not match or match[1] != skill.parent.name:
                raise HarnessError(f"Invalid skill header: {skill.parent.name}")
            asset_id = "skill." + match[1]
            path = skill.relative_to(root).as_posix()
            if directory == ".agents/skills":
                canonical[asset_id] = path
            if asset_id in items:
                if path not in items[asset_id]["paths"]:
                    raise HarnessError(f"Skill index mismatch: {asset_id}")
            else:
                items[asset_id] = {"id": asset_id, "summary": match[2], "paths": [path],
                                   "status": "Candidate"}
            if asset_id not in canonical or canonical[asset_id] == path:
                items[asset_id]["description"] = match[2]
            if asset_id in canonical:
                items[asset_id]["canonical_path"] = canonical[asset_id]
    return list(items.values())


def register(parser):
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--query", default="")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--all", action="store_true")


def run(args, root):
    if not 1 <= args.limit <= 50:
        raise HarnessError("limit must be in 1..50")
    items = assets(root)
    words = set(TOKEN.findall(args.query.lower()))
    local = set()
    domains = domain_rules(root)
    for path in args.path:
        candidate = repo_path(root, path)
        rel = candidate.relative_to(root.resolve()).as_posix()
        words.update(TOKEN.findall(rel.lower()))
        for prefix, domain in domains.items():
            if rel == prefix or rel.startswith(prefix + "/"):
                words.update(TOKEN.findall(domain))
        directory = candidate if candidate.is_dir() else candidate.parent
        while directory != root.resolve():
            guide = directory / "AGENTS.md"
            if guide.is_file() and guide.resolve().is_relative_to(root.resolve()):
                local.add(guide.relative_to(root.resolve()).as_posix())
            directory = directory.parent
    # Follow the indexed targets linked from matching module guides only.
    # Do not recursively load the whole repository or follow external URLs.
    related = set()
    for guide in local:
        for href in LINK.findall((root / guide).read_text(encoding="utf-8")):
            if "://" in href or href.startswith("#"):
                continue
            target = repo_path(root, str(Path(guide).parent / href.split("#")[0]))
            related.add(target.relative_to(root.resolve()).as_posix())
    ranked = []
    explicit_optimize = args.query.strip().casefold() in ("bdh优化", "bdh optimization")
    for item in items:
        if item["status"].lower() in ("stale", "deprecated", "rejected"):
            continue
        active_paths = [item["canonical_path"]] if "canonical_path" in item else item["paths"]
        if item["status"].lower() == "explicit":
            if explicit_optimize and item["id"] == "skill.bdh-optimize":
                ranked.append((100, dict(item, paths=active_paths)))
            continue
        search = " ".join([item["id"], item["summary"], item.get("description", ""), *active_paths])
        score = len(words.intersection(TOKEN.findall(search.lower())))
        score += 10 * len(local.intersection(item["paths"]))
        score += 5 * len(related.intersection(item["paths"]))
        if score and item["id"] != "rules.entry":
            ranked.append((score, dict(item, paths=active_paths)))
    ranked.sort(key=lambda row: (-row[0], row[1]["id"]))
    return {
        "status": "OBSERVED", "required": ["AGENTS.md"],
        "local_guides": sorted(local),
        "assets": items if args.all else [item for _, item in ranked[:args.limit]],
        "note": "Recommendations only; an exact optimization query locates a skill, not authorization to edit. Required identifies stable repository boundaries, not a mandatory read/startup sequence.",
    }, 0
