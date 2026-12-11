#!/bin/sh
# BoxWeave reviewed install entrypoint. No args -> help, no host action.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
CORE="$SCRIPT_DIR/scripts/install_core.py"
if [ ! -f "$CORE" ]; then
    echo "BoxWeave installer: source wrapper requires scripts/install_core.py; use the complete checkout or the self-contained matching Release install.sh." >&2
    exit 1
fi
exec python3 "$CORE" "$@"
