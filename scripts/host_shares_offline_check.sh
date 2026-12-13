#!/bin/sh
# Offline contract checks only: no Incus, mount, service or credential commands.
set -eu
cd "$(dirname "$0")/.."
go test -v -count=1 ./internal/install -run '^(TestP4OfflineCreateConfiguration|TestShareRestoreRequiresOwnedCompletedCreate|TestOperatorSharePolicyPreservesPreparationHistory)$'
go test -v -count=1 ./internal/hostshares -run '^(TestFixedGenerationPaths|TestExactOperatorPolicy|TestExactShareDeviceShape)$'
python3 scripts/test_host_shares_check.py
printf '%s\n' 'P4_OFFLINE_CONTRACT_PASS; INSTALLED_OPT_IN_NOT_RUN'
