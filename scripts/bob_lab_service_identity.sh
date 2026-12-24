#!/bin/sh
# Prepare the dedicated restricted BoxWeave service identity on a new Layout v2 lab.
# Does not install BoxWeave, adopt an existing account, or change outer-host policy.
set -eu

if [ "${1:-}" != "--exact-new-layout-v2" ] || [ "$#" -ne 1 ]; then
  echo "usage: $0 --exact-new-layout-v2" >&2
  exit 2
fi

refuse() {
  echo "$1" >&2
  exit 1
}

[ "$(id -u)" = 0 ] || refuse "root required"
test ! -e /var/lib/boxweave || refuse "existing BoxWeave tree"
test ! -L /var/lib/boxweave || refuse "existing BoxWeave tree"
if getent passwd boxweave >/dev/null; then
  refuse "existing boxweave account"
fi
test ! -e /usr/local/bin/boxweave || refuse "installed BoxWeave binary"
getent group incus >/dev/null || refuse "incus group missing"
test -S /var/lib/incus/unix.socket.user || refuse "Incus user socket missing"

mkdir -m 0755 /var/lib/boxweave
mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave
chmod 0700 /var/lib/boxweave/home
id boxweave >/dev/null
PROJECT="user-$(id -u boxweave)"
runuser -u boxweave -- incus project list >/dev/null
incus project show "$PROJECT" >/dev/null
incus profile show default --project "$PROJECT" >/dev/null
incus network show "incusbr-$(id -u boxweave)" >/dev/null
echo "BOB_LAB_SERVICE_IDENTITY=PASS project=$PROJECT"
