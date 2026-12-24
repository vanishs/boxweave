#!/bin/sh
# BoxWeave reviewed uninstall entrypoint. No args -> help, no host action.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
CORE="$SCRIPT_DIR/scripts/uninstall_core.py"
if [ ! -f "$CORE" ]; then
    echo "BoxWeave uninstaller: source wrapper requires scripts/uninstall_core.py; use the complete checkout or the self-contained matching Release uninstall.sh." >&2
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    want_help=0
    for arg in "$@"; do
        case "$arg" in
            -h|--help) want_help=1 ;;
        esac
    done
    if [ "$want_help" -eq 1 ] || [ "$#" -eq 0 ]; then
        echo "BoxWeave uninstaller requires Python 3."
        exit 0
    fi
    if [ "$(id -u)" -ne 0 ]; then
        echo "BoxWeave uninstaller requires Python 3; local root required to install it" >&2
        exit 1
    fi
    export DEBIAN_FRONTEND=noninteractive
    apt-get -o APT::Update::Error-Mode=any update
    apt-get install -y --no-install-recommends python3
fi
exec python3 "$CORE" "$@"
