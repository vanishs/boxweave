#!/bin/sh
# Create a loopback MCP token receipt for an installed nested controller.
# Writes an owner-only file and never prints the token.
set -eu

if [ "$#" -ne 3 ] || [ "$1" != "--exact-installed-lab" ]; then
  echo "usage: $0 --exact-installed-lab PROJECT RECEIPT" >&2
  exit 2
fi
PROJECT=$2
RECEIPT=$3
refuse() {
  echo "$1" >&2
  exit 1
}
[ "$(id -u)" = 0 ] || refuse "root required"
case "$PROJECT" in
  user-[0-9]*) ;;
  *) echo "unsupported project name" >&2; exit 2 ;;
esac
[ -x /usr/local/bin/boxweave ] || refuse "installed BoxWeave required"
[ ! -e "$RECEIPT" ] || refuse "receipt path already exists"
umask 077
TMP=$(mktemp)
runuser -u boxweave -- env -u INCUS_CONF -u INCUS_CONFIG_DIR HOME=/var/lib/boxweave/home \
  XDG_CONFIG_HOME=/var/lib/boxweave/home/.config \
  /usr/local/bin/boxweave token-create -project "$PROJECT" -ttl 24h > "$TMP"
install -m 0600 "$TMP" "$RECEIPT"
rm -f "$TMP"
chmod 0600 "$RECEIPT"
test -s "$RECEIPT"
echo "BOB_INNER_TOKEN=PASS receipt=$RECEIPT project=$PROJECT"
