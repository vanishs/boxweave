#!/bin/sh
# Count scoped policy files and peer history directories on an A12 lab.
set -eu
test "$(id -u)" = 0
POLICY=$(find /var/lib/boxweave/scoped -maxdepth 1 -name 'policy-*.json' | wc -l)
PEERDIR=$(find /var/lib/boxweave/scoped -maxdepth 1 -type d -name 'peer-*' | wc -l)
SCOPED_FILES=$(find /var/lib/boxweave/scoped -type f | wc -l)
echo "POLICY $POLICY"
echo "PEERDIR $PEERDIR"
echo "SCOPED_FILES $SCOPED_FILES"
/usr/local/bin/boxweave build-info
sha256sum /var/lib/boxweave/scoped/lan-boundary.json
