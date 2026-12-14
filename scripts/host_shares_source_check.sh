#!/bin/sh
# Source-only Host Shares regression; no native policy or mount effects.
set -eu
cd "$(dirname "$0")/.."
go test -count=1 ./internal/hostshares ./internal/install ./internal/native ./cmd/boxweave
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts -p 'test_host_shares*check.py'
printf '%s\n' P4_SHARES_SOURCE_CHECKS_PASS
