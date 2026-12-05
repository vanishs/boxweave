---
name: verification
description: Select and run relevant tests, or diagnose an actual CI failure.
---

# Verification and CI recovery

Choose the smallest check that answers the question. Use the current workflow, source and original error. Run focused regressions first and required broader checks for integration. Preserve the actual result; local/source checks are not installed-native or release proof.

Useful entry points: Makefile, scripts/test_*.py, [quality gates](../../../docs/process/QUALITY_GATES.md), [MCP acceptance](../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md), optional `bwdev verify` and `bwdev ci`. For CI use the exact repo/PR/head/run/attempt/job; inspect original failed steps rather than guessing or repeatedly polling. Pending or skipped required evidence is not PASS. Continue independent work.

## Exact CI diagnosis

For a full original job/attempt census, use [CI/CD developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md). The direct read-only report can inspect an older exact run without changing checkout; use existing scoped GH_TOKEN, an explicitly anonymous public read, or a supplied snapshot. It separates latest lane results from prior attempts, marks missing/conditional jobs, and combines only bound, sanitized log observations. Inspect the original failure before choosing a reproducer. The older bwdev ci command remains a compact run-level view.

## Batch boundary

Git and direct tests are sufficient; use a coherent batch of local commits and preserve material work. Test scope and source must match the claim. Never weaken the oracle or bypass a protection.

## Staged source batch (candidate)

Optional `python3 dev/staged_batch.py --help` can verify/export a clean exact local range. Exit 3 is a delivery limitation, not a failed prior local check. Use ordinary Git if the exporter is unsuitable.

### Manifest-only delivery

`python3 dev/staged_batch.py --parent PARENT --tree TREE --manifest-only` compares immutable Git objects, not acceptance. No checkout mutation or publication authority.

## Go failure navigation (candidate)

Optional `python3 dev/go_failure_index.py --help` indexes failures; inspect the actual error and rerun affected checks after fixing.

### Committed local batch (candidate)

Record the exact local commit/range and actual checks; use the normal integration route.
