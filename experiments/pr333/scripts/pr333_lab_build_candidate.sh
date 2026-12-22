#!/bin/sh
# Build the exact PR #333 candidate and install-test binary inside an owned lab.
# Does not install BoxWeave or change host firewall defaults.
set -eu

if [ "$#" -ne 3 ]; then
  echo "usage: $0 SOURCE_SHA VERSION DESTDIR" >&2
  exit 2
fi

SOURCE_SHA="$1"
VERSION="$2"
DEST="$3"
test "$(id -u)" = 0
test "${#SOURCE_SHA}" = 40
case "$VERSION" in
  1.[0-9]*.[0-9]*) ;;
  *) echo "unsupported lab version: $VERSION" >&2; exit 2 ;;
esac

GO_TAR=go1.26.10.linux-amd64.tar.gz
GO_SHA=ccfe7ae822d2c2f41f4fe7c956199967a4dac22d0ee0d2b2bfdb440aab3b20c5
WORKDIR=/root/pr333/src
GOROOT=/usr/local/go

if [ ! -x "$GOROOT/bin/go" ] || [ "$("$GOROOT/bin/go" env GOVERSION)" != "go1.26.10" ]; then
  curl -fsSL --retry 3 --max-time 120 "https://dl.google.com/go/$GO_TAR" -o "/tmp/$GO_TAR"
  echo "$GO_SHA  /tmp/$GO_TAR" | sha256sum -c -
  rm -rf "$GOROOT"
  tar -C /usr/local -xzf "/tmp/$GO_TAR"
fi
export PATH="$GOROOT/bin:$PATH"
export CGO_ENABLED=1
go version | grep -q 'go1.26.10'

if [ ! -d "$WORKDIR/.git" ]; then
  git clone --filter=blob:none https://github.com/vanishs/boxweave.git "$WORKDIR"
fi
git -C "$WORKDIR" fetch --force origin "$SOURCE_SHA"
git -C "$WORKDIR" checkout --force "$SOURCE_SHA"
test "$(git -C "$WORKDIR" rev-parse HEAD)" = "$SOURCE_SHA"
test -z "$(git -C "$WORKDIR" status --short)"

mkdir -p "$DEST"
cd "$WORKDIR"
go build -trimpath -ldflags "-X main.version=$VERSION -X main.commit=$SOURCE_SHA" -o "$DEST/boxweave" ./cmd/boxweave
python3 scripts/generate_install_wrapper.py --output "$DEST/install.sh"
go test -c -o "$DEST/install.test" ./internal/install
chmod 0755 "$DEST/boxweave" "$DEST/install.sh" "$DEST/install.test"
"$DEST/boxweave" build-info
sha256sum "$DEST/boxweave" "$DEST/install.sh" "$DEST/install.test"
echo "PR333_LAB_BUILD=PASS source=$SOURCE_SHA version=$VERSION"
