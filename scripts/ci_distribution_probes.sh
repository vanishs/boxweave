#!/bin/bash
# Compile build-tagged source verifiers; no release or native acceptance.
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
CGO_ENABLED=1 "${GO:-go}" build -trimpath -o "$tmp/s2-unknown-create-bind-probe" ./scripts/s2_unknown_create_binding_probe.go
CGO_ENABLED=1 "${GO:-go}" build -trimpath -o "$tmp/s2-bound-create-finalization-probe" ./scripts/s2_p1_bound_create_receipt_fault_probe.go
"${PYTHON:-python3}" scripts/ci_source_checks.py distribution-markers
sh -n scripts/s2_p1_bound_create_receipt_fault.sh
sh -n install.sh
