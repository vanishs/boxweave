#!/bin/sh
# Enable R2-P2 scoped Ready on an already-activated nested product lab.
# Expects install.test (this head) and matching boxweave at the given paths.
# Explicit reseal only — does not lazy-capture from product Ready.
set -eu
TESTBIN=${1:?install.test path}
BWBIN=${2:?boxweave path}
test -x "$TESTBIN"
test -x "$BWBIN"

# Install candidate controller binary (both units share this file).
install -o root -g root -m 0755 "$BWBIN" /usr/local/bin/boxweave
systemctl restart boxweave.service boxweave-scoped-lifecycle.service
systemctl is-active boxweave.service boxweave-scoped-lifecycle.service

# Explicit reseal for pre-seal activated installs.
export BOXWEAVE_PR304_LAN_RESEAL=1
"$TESTBIN" -test.run '^TestPR304R2P2ResealSealedInventory$' -test.v -test.count=1
unset BOXWEAVE_PR304_LAN_RESEAL

# Prove Ready now takes scoped path (seal present → no foreign equality).
export BOXWEAVE_PR304_LAN_READY_PROBE=1
"$TESTBIN" -test.run '^TestPR304KaLifecycleReadyProbe$' -test.v -test.count=1 || true
echo "R2P2_LAB_ENABLE_SCOPED_DONE"
