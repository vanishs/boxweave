#!/bin/sh
# Create a loopback MCP token receipt for an installed nested controller.
set -eu

if [ "$#" -ne 2 ] || [ "$1" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab RECEIPT" >&2
  exit 2
fi
RECEIPT=$2
test "$(id -u)" = 0
test -x /usr/local/bin/boxweave
test ! -e "$RECEIPT"
umask 077
TMP=$(mktemp)
runuser -u boxweave -- env -u INCUS_CONF -u INCUS_CONFIG_DIR HOME=/var/lib/boxweave/home \
  XDG_CONFIG_HOME=/var/lib/boxweave/home/.config \
  /usr/local/bin/boxweave token-create -project user-1001 -ttl 24h > "$TMP"
install -m 0600 "$TMP" "$RECEIPT"
rm -f "$TMP"
chmod 0600 "$RECEIPT"
test -s "$RECEIPT"
echo "PR333_INNER_TOKEN=PASS receipt=$RECEIPT"
