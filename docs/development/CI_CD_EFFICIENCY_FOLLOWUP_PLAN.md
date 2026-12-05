# CI/CD efficiency and reliability — follow-up (P10–P15)

## Baseline and scope

Continuation of [#224](https://github.com/vanishs/boxweave/pull/224), merged into v1 at `656dadddb2591f26d12b2d6e91cb5aec64c92656` (accepted head `dd1e7ee87a7ed402761cab475377a6db180c7947`). P1–P8 implementation and PR acceptance are complete; P9 protected push [47496890907](https://github.com/vanishs/boxweave/actions/runs/47496890907) must be verified separately. Do not treat pending checks as PASS. Preserve strict required gates, original native oracles, exact source/ABI/receipt/artifact provenance, release authority and independent public bytes. Keep optional shared build with local fallback; owner-enabled BOXWEAVE_PR_NATIVE_SHARED_BUILD=1 remains unchanged.

Read the [original plan](CI_RELEASE_EFFICIENCY_RELIABILITY_PLAN.md), [CI developer tools](CI_DEVELOPER_TOOLS.md) and original evidence:
- [P1–P7 handoff](https://github.com/vanishs/boxweave/pull/224#issuecomment-7433641693), [partial rerun PASS](https://github.com/vanishs/boxweave/pull/224#issuecomment-7433691699).
- [Lab checkpoint and prototype](https://github.com/vanishs/boxweave/pull/224#issuecomment-7433853910), [consolidated plan](https://github.com/vanishs/boxweave/pull/224#issuecomment-7433989628).
- [P8 implementation](https://github.com/vanishs/boxweave/pull/224#issuecomment-7434216179), [ABI and negative prefilter research](https://github.com/vanishs/boxweave/pull/224#issuecomment-7434342332), [P8 full hosted results](https://github.com/vanishs/boxweave/pull/224#issuecomment-7434420123).

P8 native run 47494572119 and quality 47494572135 succeeded; 20/32 verified N3 uses, 12 local fallbacks (system and packages fingerprint), zero run identity refusals; 23 original jobs and 72 mapped markers; 17,238,833-byte archive, 35s producer. Combined observed execution 148.267 runner-minutes vs disabled 151.350 and earlier enabled 154.883. Native wall 924 vs 719/1118s. Different runner conditions prevent causal wall-time claims. Twelve rejected downloads imply 206,865,996 potentially avoidable bytes, not a deployed saving. Original corrected-head consumer-only rerun passed; do not repeat merely to recover evidence. Original early refusal bodies were not captured; do not claim retrospective root cause.

## Proposed work

Order is flexible and dependency-driven; start by inspecting merged source and current P9 results. Batch coherent changes; use focused tests, then applicable hosted acceptance. Avoid full CI just to record research.

| Phase | Work and acceptance |
| --- | --- |
| P10 | Targeted native development route: inspect and reuse local TARGETED_NATIVE_DEVELOPMENT_PLAN.md and lane planning prototype (owned lab workspace recorded in #224). Dedicated nonpublishing manual caller, exact authorized topic source and single known lane, fresh disposable Ubuntu VM, read-only permissions, same actual N2 assertions and explicit dev context, no canonical crosswalk receipt, no release inputs/authority. Test all 32 input plans and negative routes, PR/RC parity, demonstrate actual authorized hosted lane when available. Never substitute it for full acceptance. |
| P11 | Shared N3 reliability and compatibility: classify system/package digest differences; research actual Go/CGO compiler/linker/header/library closure and runtime ELF loader/symbol compatibility, unexpected overrides and kernel/native assertions. Keep full strict checks unless an evidence-backed refined rule is independently validated across hosted environments. P2 static fingerprint stays separate. Negative-only fixed-schema digest hint may avoid incompatible downloads; matches never grant trust or skip original archive/identity verification. Test optional producer checkout/setup/upload failures, timeout and fallback, second verification, stale/foreign/expired inputs. |
| P12 | Critical path and scheduling: overlap independent setup/verified acquisition where safe; compare parallel canonical quality and two-architecture builds while preserving final acceptance dependencies. Examine S2 critical lane, apt/bootstrap variance, shared-build dependency and invariant preflight (local median only 1.58s per batch; low priority). No preinstalled state that invalidates clean native checks. Measure matched cohorts and actual dependency/queue/execution separately. |
| P13 | API and evidence reuse: exact paginated snapshots and invocation-local observations, bounded authorized reads, no credential/IP rotation or uncertain write retries. Audit legacy PR retained-job selector (maximum raw attempt), historical diagnostic/release inventories; reproduce reachable routes, preserve stricter current-attempt production contract. Mixed lane+consumer reruns, third attempts, retained skipped/failure and missing/expired originals. Categorize static evidence reuse fallback, improve exact recipe-change detection without loosening input/toolchain checks. Measure real prepared candidate reads, bytes and transport costs only at genuine authorized release. |
| P14 | Diagnostics and developer tooling: extend ci_run_report.py/ci_native_perf.py rather than duplicate; distinguish dependency-ready, runner queue, approval and execution; portable sanitized summaries, actual original logs/IDs/attempts, matched lane durations, HTTP/transfer counts, unknown rather than inferred. First-page connector limits are integration issues, not product bugs. Reuse lab prototype where useful. Document nonroot developer execution, scoped caches and optional Box profiles/skills; no mandatory harness. |
| P15 | Integrated effectiveness: compare matched cohorts against #224 baseline, full acceptance with unchanged required oracles, quantify wall time and observed runner execution (not billed minutes), transfer, API and fallback rates; check ordinary feature push/PR, protected v1 push, manual Quality/read-only distribution, fork and historical named routes as naturally exercised. Retain production non-cancelling serialization. Decide next bounded optimization or integrate stable increments; no endless cycles or arbitrary 100% reuse requirement. |

## Stage-specific verification retained from P9

Verify exact merged tree and real protected v1 quality-gate, same-tree original PR static-evidence adoption or precise safe fallback, source/distribution routing. Version/selector-only evidence and P5 prepared-candidate savings, original release seals/native receipts, protected approval, independent public bytes and metadata closeout are deferred to the next genuine authorized RC/Stable or metadata transaction. No synthetic release or replay of completed intents. Keep P9 outcome recorded on #224.

## Scope coordination

- #216 owns transfer/archive/pagination and capacity research; #217 R3/R4 owns Exec result semantics and live progress/wait/recovery, with R6 coordination for measured archive performance.
- #225 owns completed release recovery and approval UX; do not reopen or duplicate it.
- License/notice packaging and MCP documentation synchronization stay separate.
- No confirmed new product runtime correctness defect identified by #224; usability observations remain research, not established bugs.

This document is a planning handoff, not implementation or authorization to publish a release. Preserve original evidence; use comments for status rather than needless commits. Update the plan when actual investigation changes priorities.
