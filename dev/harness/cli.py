"""Load only the selected development command; retain explicit legacy routes."""
import argparse
import importlib
import sys

from .common import HarnessError, ROOT, emit, local_error_result

COMMANDS = {
    "work": ("work", None, "Portable task entry and boundary records"),
    "start": ("workflow", "Start", "Plan or initialize development"),
    "resume": ("workflow", "Resume", "Review original handoff"),
    "status": ("workflow", "Status", "Summarize local work and evidence"),
    "finish": ("workflow", "Finish", "Summarize work or review explicit protocol closure"),
    "profile": ("profiles", None, "Observe a named environment profile"),
    "ci": ("ci", None, "Review exact-head GitHub run metadata"),
    "eval": ("evaluation", None, "Run deterministic harness behavior cases"),
    "doctor": ("environment", None, "Observe development prerequisites"),
    "context": ("context", None, "Discover repository assets"),
    "learn": ("learning", None, "Capture and review learning candidates"),
    "verify": ("verification", None, "Plan and record registered source checks"),
    "task": ("tasks", None, "Track a task DAG with local revision checks"),
    "checkpoint": ("checkpoint", None, "Capture or review a client-owned checkpoint"),
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="bwdev", description="BoxWeave development toolbox")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    parser.add_argument("--version", action="version", version="bwdev 0.6.0-dev.1")
    sub = parser.add_subparsers(dest="command", required=True)
    # Global options precede the command, as in the original parser. Let
    # argparse handle invalid options, missing commands and top-level help.
    probe = list(argv)
    while probe and probe[0] == "--json":
        probe.pop(0)
    selected = probe[0] if probe and probe[0] in COMMANDS else None
    handler = None
    for name, (module, member, help_text) in COMMANDS.items():
        child = sub.add_parser(name, help=help_text)
        if name == selected:
            loaded = importlib.import_module("." + module, __package__)
            handler = getattr(loaded, member) if member else loaded
            handler.register(child)
    args = parser.parse_args(argv)
    try:
        data, code = handler.run(args, ROOT)
    except (HarnessError, OSError, UnicodeError) as exc:
        data, code = local_error_result(exc), 2
    emit(data, args.json)
    return code
