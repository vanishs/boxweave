"""Generate the standalone installer from its authoritative Python source."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = "scripts/install_core.py"
WRAPPER = "install.sh"
DELIMITER = b"PY_BOXWEAVE_INSTALL"
HEADER = (
    b"#!/bin/sh\n"
    b"# Generated from scripts/install_core.py; do not edit directly.\n"
    b"# BoxWeave v1 distribution coordinator. Uses only Python 3 stdlib.\n"
    b"# Host writes require explicit root approval: reviewed --apply or terminal consent.\n"
    b"set -eu\n"
    b"exec python3 - \"$@\" <<'PY_BOXWEAVE_INSTALL'\n"
)


def render(core):
    if not core or not core.endswith(b"\n") or b"\r" in core:
        raise ValueError("installer core must be nonempty LF-terminated source")
    if DELIMITER in core.split(b"\n"):
        raise ValueError("installer core contains shell heredoc delimiter")
    compile(core, CORE, "exec")
    return HEADER + core + DELIMITER + b"\n"


def generate(root, *, check=False):
    wrapper = root / WRAPPER
    expected = render((root / CORE).read_bytes())
    if check:
        if not wrapper.is_file() or wrapper.read_bytes() != expected:
            raise ValueError("install.sh differs from scripts/install_core.py; regenerate")
    else:
        wrapper.write_bytes(expected)
        wrapper.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without modifying files")
    args = parser.parse_args()
    try:
        generate(ROOT, check=args.check)
    except (OSError, ValueError, SyntaxError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
