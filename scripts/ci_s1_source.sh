#!/bin/bash
# Standalone source probes; no installed/native acceptance.
set -euo pipefail
go_cmd="${GO:-go}"
tmp="$(mktemp -d)"
chmod 0700 "$tmp"
trap 'rm -rf "$tmp"' EXIT

case "${1:-}" in
  cgo)
    test "$("$go_cmd" env CGO_ENABLED)" = 1
    if CGO_ENABLED=0 "$go_cmd" build -o "$tmp/nocgo" ./cmd/boxweave > "$tmp/nocgo-build.log" 2>&1; then
      echo "FAIL: nonfunctional CGO-disabled SQLite binary unexpectedly built" >&2
      exit 1
    fi
    grep -q ERROR_BOXWEAVE_SQLITE_REQUIRES_CGO_ENABLED "$tmp/nocgo-build.log"
    ;;
  smoke)
    test "$(id -u)" -ne 0
    # S1 is a clean, uninstalled source probe, not an installed-controller test.
    test ! -e /var/lib/boxweave && test ! -L /var/lib/boxweave
    "$go_cmd" build -o "$tmp/boxweave" ./cmd/boxweave
    "$tmp/boxweave" status -db "$tmp/ledger.sqlite" -project no-project -incus-socket /nonexistent > "$tmp/status.json"
    grep -q '"ready": false' "$tmp/status.json"
    credentials="$("$tmp/boxweave" token-create -db "$tmp/ledger.sqlite" -ttl 1h)"
    token="$(printf '%s\n' "$credentials" | sed -n 's/^token=//p')"
    token_id="$(printf '%s\n' "$credentials" | sed -n 's/^id=\([^ ]*\).*/\1/p')"
    test -n "$token"
    test -n "$token_id"
    "$tmp/boxweave" token-revoke -db "$tmp/ledger.sqlite" -id "$token_id"
    if timeout 10s "$tmp/boxweave" serve -db "$tmp/ledger.sqlite" -project no-project -incus-socket /nonexistent -listen 127.0.0.1:18650 > "$tmp/serve.log" 2>&1; then
      echo "FAIL: uninstalled controller unexpectedly started" >&2
      exit 1
    else
      rc=$?
    fi
    # Reject the actual missing-layout gate, not a timeout or arbitrary failure.
    if [ "$rc" -ne 1 ] || ! grep -Fq 'LAYOUT_DIRECTORY_MISSING' "$tmp/serve.log"; then
      cat "$tmp/serve.log" >&2
      echo "FAIL: unexpected uninstalled startup refusal (exit $rc)" >&2
      exit 1
    fi
    echo S1_STANDALONE_SCOPED_STARTUP_REFUSAL=PASS
    ;;
  *)
    echo 'Usage: bash scripts/ci_s1_source.sh cgo|smoke (smoke requires non-root)' >&2
    exit 2
    ;;
esac
