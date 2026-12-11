"""Generate the standalone installer from its authoritative Python source."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = "scripts/install_core.py"
WRAPPER = "install.sh"
DELIMITER = b"PY_BOXWEAVE_INSTALL"
SOURCE_LAUNCHER = b'#!/bin/sh\n# BoxWeave reviewed install entrypoint. No args -> help, no host action.\nset -eu\nSCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)\nCORE="$SCRIPT_DIR/scripts/install_core.py"\nif [ ! -f "$CORE" ]; then\n    echo "BoxWeave installer: source wrapper requires scripts/install_core.py; use the complete checkout or the self-contained matching Release install.sh." >&2\n    exit 1\nfi\nexec python3 "$CORE" "$@"\n'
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


def package_source(wrapper, read_core):
    """Historical standalone assets remain byte-identical.

    Only the exact new source launcher selects the bounded core reader.
    A modified launcher cannot masquerade as a standalone package.
    """
    if wrapper == SOURCE_LAUNCHER:
        return render(read_core())
    if b"scripts/install_core.py" in wrapper and b"source wrapper requires" in wrapper:
        raise ValueError("installer source launcher differs from canonical entry")
    return wrapper


def generate(root, *, output=None, check=False):
    wrapper = root / WRAPPER
    expected = render((root / CORE).read_bytes())
    if wrapper.read_bytes() != SOURCE_LAUNCHER:
        raise ValueError("install.sh differs from canonical source launcher")
    if check:
        if output is not None:
            raise ValueError("check does not write a package")
        return
    if output is None or output.resolve() == wrapper.resolve():
        raise ValueError("standalone installer requires separate --output")
    output.write_bytes(expected)
    output.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without modifying files")
    parser.add_argument("--output", type=Path, help="standalone output outside the tracked source entry")
    args = parser.parse_args()
    try:
        generate(ROOT, output=args.output, check=args.check)
    except (OSError, ValueError, SyntaxError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
