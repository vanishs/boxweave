"""Read-only environment inspection; never install dependencies."""
import os
import re
import shutil
import subprocess
import sys

from .common import observe

REQUIREMENTS = ("git", "go", "make", "base", "gofmt", "incus", "systemctl", "go-compatible")


def go_compatibility(root, installed):
    """Observe the local compiler minimum only; no toolchain downloads."""
    try:
        module = (root / "go.mod").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {"status": "UNKNOWN", "required": None, "installed": None}
    required = re.search(r"(?m)^go\s+(\d+\.\d+(?:\.\d+)?)\s*$", module)
    actual = re.search(r"\bgo(\d+\.\d+(?:\.\d+)?)(?=\s|$)", installed or "")
    def version(value):
        return tuple(int(n) for n in (value.split(".") + ["0"])[:3])
    status = ("UNKNOWN" if not required or not actual else
              "COMPATIBLE_MINIMUM" if version(actual[1]) >= version(required[1]) else
              "BELOW_MINIMUM")
    return {"status": status, "required": required[1] if required else None,
            "installed": actual[1] if actual else None,
            "note": "Local minimum only; toolchain directive, CGO and native capability require separate review."}


def register(parser):
    parser.add_argument("--require", choices=REQUIREMENTS,
                        action="append", default=[])


def run(args, root):
    tools = {}
    for name, argv in (
        ("git", ["git", "--version"]),
        ("go", ["go", "version"]),
        ("make", ["make", "--version"]),
    ):
        if not shutil.which(name):
            tools[name] = {"status": "MISSING"}
            continue
        try:
            result = subprocess.run(argv, cwd=root, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=10, check=False,
                                    env=dict(os.environ, GOTOOLCHAIN="local"))
            tools[name] = {
                "status": "AVAILABLE" if result.returncode == 0 else "UNKNOWN",
                "version": result.stdout.splitlines()[0] if result.stdout else None,
            }
        except (OSError, subprocess.TimeoutExpired):
            tools[name] = {"status": "UNKNOWN"}
    for name in ("gofmt", "incus", "systemctl"):
        tools[name] = {"status": "AVAILABLE" if shutil.which(name) else "MISSING", "version": None}
    source = observe(root)
    required = set(args.require) | {"git"}
    compatibility = go_compatibility(root, tools["go"].get("version")
                                     if tools["go"]["status"] == "AVAILABLE" else None)
    blockers = sorted(name for name in required if name not in ("base", "go-compatible")
                      and tools[name]["status"] != "AVAILABLE")
    if "go-compatible" in required and compatibility["status"] != "COMPATIBLE_MINIMUM":
        blockers.append("go-compatible")
    if not source["commit"] or source["worktree"] == "unknown":
        blockers.append("git-worktree")
    if "base" in required and not source["base_commit"]:
        blockers.append("origin/v1")
    return {
        "status": "BLOCKED" if blockers else "OBSERVED",
        "python": sys.version.split()[0], "source": source, "tools": tools,
        "blockers": blockers, "native_capability": "UNKNOWN",
        "go_compatibility": compatibility,
        "note": "Tool presence is not native readiness or acceptance.",
    }, 1 if blockers else 0
