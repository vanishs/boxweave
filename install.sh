#!/bin/sh
# BoxWeave reviewed install entrypoint. No args -> help, no host action.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
CORE="$SCRIPT_DIR/scripts/install_core.py"
if [ ! -f "$CORE" ]; then
    echo "BoxWeave installer: source wrapper requires scripts/install_core.py; use the complete checkout or the self-contained matching Release install.sh." >&2
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    want_help=0
    want_python=0
    for arg in "$@"; do
        case "$arg" in
            -h|--help) want_help=1 ;;
            --install-python|--interactive|--apply|--plan) want_python=1 ;;
        esac
    done
    if [ "$want_help" -eq 1 ] || [ "$#" -eq 0 ]; then
        echo "BoxWeave installer requires Python 3. Confirm a host preparation or pass --install-python to install it."
        exit 0
    fi
    if [ "$(id -u)" -ne 0 ]; then
        echo "boxweave-v1 installer: Python 3 is missing; local root required to install it" >&2
        exit 1
    fi
    if [ "$want_python" -ne 1 ]; then
        if [ -t 0 ] && [ -t 1 ]; then
            printf "Python 3 is missing. Install it now? [y/N] "
            read -r answer
            case "$answer" in
                y|Y|yes|YES) want_python=1 ;;
            esac
        fi
    fi
    if [ "$want_python" -ne 1 ]; then
        echo "boxweave-v1 installer: Python 3 is missing; confirm installation or pass --install-python" >&2
        exit 1
    fi
    export DEBIAN_FRONTEND=noninteractive
    apt-get -o APT::Update::Error-Mode=any update
    apt-get install -y --no-install-recommends python3
fi
exec python3 "$CORE" "$@"
