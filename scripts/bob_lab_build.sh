#!/bin/sh
# Build a local candidate from an exact clean checkout inside an owned lab.
# Does not install BoxWeave. Requires a matching Go toolchain already on PATH
# or under /usr/local/go; this script does not download a compiler.
set -eu

if [ "$#" -ne 3 ]; then
  echo "usage: $0 CHECKOUT SOURCE_SHA DESTDIR" >&2
  exit 2
fi

CHECKOUT=$1
SOURCE_SHA=$2
DEST=$3
refuse() {
  echo "$1" >&2
  exit 1
}
[ "$(id -u)" = 0 ] || refuse "root required"
[ "${#SOURCE_SHA}" = 40 ] || refuse "exact 40-character source SHA required"
[ -d "$CHECKOUT/.git" ] || refuse "exact checkout required"
[ ! -e "$DEST" ] || refuse "destination already exists"
[ "$(git -C "$CHECKOUT" rev-parse HEAD)" = "$SOURCE_SHA" ] || refuse "checkout HEAD differs from source SHA"
[ -z "$(git -C "$CHECKOUT" status --porcelain --untracked-files=all)" ] || refuse "checkout is dirty"

VERSION=$(tr -d ' \n' < "$CHECKOUT/VERSION")
case "$VERSION" in
  1.[0-9]*.[0-9]*) ;;
  *) echo "unsupported lab version: $VERSION" >&2; exit 2 ;;
esac
GO_PIN=$(awk '/^go [0-9]+\.[0-9]+\.[0-9]+$/ {print $2; exit}' "$CHECKOUT/go.mod")
[ -n "$GO_PIN" ] || refuse "go.mod pin missing"

if [ -x /usr/local/go/bin/go ]; then
  PATH="/usr/local/go/bin:$PATH"
  export PATH
fi
command -v go >/dev/null || refuse "matching Go toolchain required"
[ "$(go env GOVERSION)" = "go$GO_PIN" ] || refuse "Go version differs from go.mod pin"
export CGO_ENABLED=1

mkdir -p "$DEST"
go -C "$CHECKOUT" build -trimpath \
  -ldflags "-X main.version=$VERSION -X main.commit=$SOURCE_SHA" \
  -o "$DEST/boxweave" ./cmd/boxweave
python3 "$CHECKOUT/scripts/generate_install_wrapper.py" --output "$DEST/install.sh"
chmod 0755 "$DEST/boxweave" "$DEST/install.sh"
"$DEST/boxweave" build-info
python3 "$CHECKOUT/scripts/bob_candidate_pin.py" write \
  --binary "$DEST/boxweave" --wrapper "$DEST/install.sh" \
  --commit "$SOURCE_SHA" --output "$DEST/pin.json"
echo "BOB_LAB_BUILD=PASS source=$SOURCE_SHA version=$VERSION dest=$DEST"
