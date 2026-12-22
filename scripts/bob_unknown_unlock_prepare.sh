#!/bin/sh
# Fetch an exact BoxWeave checkout, install the pinned Go toolchain if missing,
# and build a local candidate inside an owned nested lab. Does not install
# BoxWeave or change the outer controller.
set -eu

if [ "$#" -ne 4 ] || [ "$1" != "--exact-owned-lab" ]; then
  echo "usage: $0 --exact-owned-lab REPO_URL SOURCE_SHA DESTDIR" >&2
  exit 2
fi

REPO_URL=$2
SOURCE_SHA=$3
DEST=$4
CHECKOUT=/root/unknown-unlock-src

refuse() {
  echo "$1" >&2
  exit 1
}

[ "$(id -u)" = 0 ] || refuse "root required"
[ "${#SOURCE_SHA}" = 40 ] || refuse "exact 40-character source SHA required"
[ ! -e "$DEST" ] || refuse "destination already exists"
command -v git >/dev/null || refuse "git required"
command -v python3 >/dev/null || refuse "python3 required"
command -v gcc >/dev/null || refuse "gcc required"

if [ ! -d "$CHECKOUT/.git" ]; then
  git clone --no-checkout "$REPO_URL" "$CHECKOUT"
fi
git -C "$CHECKOUT" fetch --depth 1 origin "$SOURCE_SHA"
git -C "$CHECKOUT" checkout --force --detach "$SOURCE_SHA"
[ "$(git -C "$CHECKOUT" rev-parse HEAD)" = "$SOURCE_SHA" ] || refuse "checkout HEAD differs"
[ -z "$(git -C "$CHECKOUT" status --porcelain --untracked-files=all)" ] || refuse "checkout is dirty"

GO_PIN=$(awk '/^go [0-9]+\.[0-9]+\.[0-9]+$/ {print $2; exit}' "$CHECKOUT/go.mod")
[ -n "$GO_PIN" ] || refuse "go.mod pin missing"
if [ -x /usr/local/go/bin/go ]; then
  PATH="/usr/local/go/bin:$PATH"
  export PATH
fi
if ! command -v go >/dev/null || [ "$(go env GOVERSION)" != "go$GO_PIN" ]; then
  ARCH=$(dpkg --print-architecture)
  case "$ARCH" in
    amd64) GOARCH=amd64 ;;
    arm64) GOARCH=arm64 ;;
    *) refuse "unsupported architecture $ARCH" ;;
  esac
  TMP=$(mktemp -d)
  curl -fsSL --retry 2 --connect-timeout 15 --max-time 180 \
    "https://go.dev/dl/go${GO_PIN}.linux-${GOARCH}.tar.gz" -o "$TMP/go.tgz"
  rm -rf /usr/local/go
  tar -C /usr/local -xzf "$TMP/go.tgz"
  rm -rf "$TMP"
  PATH="/usr/local/go/bin:$PATH"
  export PATH
fi
[ "$(go env GOVERSION)" = "go$GO_PIN" ] || refuse "Go version differs from go.mod pin"

sh "$CHECKOUT/scripts/bob_lab_build.sh" "$CHECKOUT" "$SOURCE_SHA" "$DEST"
echo "BOB_UNKNOWN_UNLOCK_PREPARE=PASS source=$SOURCE_SHA dest=$DEST"
