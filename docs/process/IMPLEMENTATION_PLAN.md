# Current development and acceptance plan

**Current reading rule (2026-12-03):** the dated S1–S5/S2.5, BH and TC milestones below retain original scope and evidence; they are not a second release queue. Current supported behavior and [R2 scoped signoff](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372809799) / [R3.0 crosswalk](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373015983) govern the current candidate; no historical aggregate PASS or new scope waiver is inferred. Preserve applicable native safety requirements, negative witnesses and independent proof. Current schema 8 and eligible forward-v2 upgrades supersede older fresh-only/schema-7 wording.

Use [current status](../STATUS.md) for exact source, published version and installed identity. S1–S5 and S2.5 milestone cards are historical; do not restart completed phases from old handoffs. Scoped Peer N1–N5, Doctor/Recover D0–D5, installation incident closure, scoped retirement and clean reinstall have merged. Prior results retain exact evidence scope.

## Merged consolidation, acceptance still open

[PR #191](https://github.com/vanishs/boxweave/pull/191) integrated the
fresh-only schema-7 architecture into v1. See the actual current
[status and CI evidence](../STATUS.md). The former draft plan and
[progress](../development/CONSOLIDATION_PROGRESS.md) preserve historical
development decisions, not current merge state. The
[acceptance ledger](../development/CONSOLIDATION_ACCEPTANCE.md) retains
all mandatory obligations. Previous H/C01/C04/C11 and independent acceptance results are revision-bound. The two old Install tests were replaced on PR #198; exact-head verification remains outstanding. Do not treat source integration as a waiver. Formal publication [#170](https://github.com/vanishs/boxweave/pull/170)
must be reconciled with the current fresh-only architecture.

## Next authorized work after candidate acceptance

Use the [version policy](VERSIONING.md) for release preparation: classify MCP contract differences as Minor, unchanged-contract improvements as Patch, and use ordered RC iterations. The planned catalog comparison is a release-tooling improvement, not another development phase or mandatory precondition for unrelated work.

- Verify the exact authorized candidate and its immutable release assets; only then perform separately authorized Host recreation/deployment. Preserve unresolved native originals and dependencies.
- For defects or owner-approved features, open a bounded PR, inspect existing evidence, reproduce in authorized disposable Box/CI, implement/test/fix/retest, record exact receipts and limitations, and pass applicable CI before merge.
- Before stable v1 reconcile [acceptance](../verification/ACCEPTANCE.md), [risks](../verification/OPEN_RISKS.md), current installed/native evidence and [versioning](VERSIONING.md). Prior bounded substitutions remain scoped; do not infer physical acceptance.

See [phase protocol](../development/PHASE_EXECUTION_PROTOCOL.md), [workflow](../development/AGENT_WORKFLOW.md), [quality](QUALITY_GATES.md) and [historical phase cards](../history/development/phases/README.md).
