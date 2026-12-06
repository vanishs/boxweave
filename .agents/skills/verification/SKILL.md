---
name: verification
description: Diagnose a failing test or GitHub Actions CI job, select relevant source or native checks, or verify a BoxWeave development result.
---

# Verification and CI recovery

Use the exact repository, source SHA and original run/job/attempt when investigating CI. Read the actual failed step before selecting a reproducer. Prefer the smallest informative check, then the applicable integration/acceptance checks. Missing, skipped, pending or stale evidence is not PASS.

- For CI navigation, use [CI developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md) and existing `scripts/ci_run_report.py` (read-only; inspect help for the exact input). Use existing authorized GitHub tooling when simpler.
- For local source checks, consult [quality gates](../../../docs/process/QUALITY_GATES.md) and the Makefile. `python3 dev/bwdev --json verify plan` is an optional advisory scope check.
- For MCP acceptance, consult [the Python acceptance guide](../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md). Source checks cannot substitute for installed/native or release evidence.
- Record exact source and actual results; preserve original receipts and continue independent work during waits.

This is the active skill. The prior version remains at its original path for historical compatibility; additional candidate tools and knowledge will be reconciled in the BDH modernization.

## Candidate helpers

The Go failure index and staged batch helper remain available for explicit use when useful. See `python3 dev/go_failure_index.py --help` and `python3 dev/staged_batch.py --help`. An export limitation is not a failure of a previously completed check; an index is not an acceptance oracle. Prefer ordinary Git and direct tests when simpler.

Read only when relevant: [test and evidence selection](references/evidence.md) or [CI and asynchronous recovery](references/ci-recovery.md).
