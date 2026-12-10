"""Load only the selected development command; retain explicit legacy routes."""
import argparse
import importlib

from .common import HarnessError, ROOT, emit, local_error_result

COMMANDS = {
    "bob": ("bob", None, "Discover BOB tools, plan tests and review reports"),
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
    "scope": ("scope", None, "Read-only review of an explicitly bounded BDH change"),
    "signal": ("signals", None, "Project selected evidence into bounded optional feedback"),
}


class CommandParser(argparse.ArgumentParser):
    """Register command options only when argparse selects this subparser."""

    def parse_known_args(self, args=None, namespace=None):
        if hasattr(self, "loader") and self.handler is None:
            module, member = self.loader
            loaded = importlib.import_module("." + module, __package__)
            self.handler = getattr(loaded, member) if member else loaded
            self.handler.register(self)
        return super().parse_known_args(args, namespace)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bwdev", description="BoxWeave development toolbox")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    parser.add_argument("--version", action="version", version="bwdev 0.6.0-dev.1")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=CommandParser)
    for name, (module, member, help_text) in COMMANDS.items():
        child = sub.add_parser(name, help=help_text)
        child.loader = (module, member)
        child.handler = None
    args = parser.parse_args(argv)
    try:
        data, code = sub.choices[args.command].handler.run(args, ROOT)
    except (HarnessError, OSError, UnicodeError) as exc:
        data, code = local_error_result(exc), 2
    emit(data, args.json)
    return code
