# DuoDiscover first round, 2026-12-24

This is evidence of one explicit DuoDiscover round. It is not a standing loop, not installed or release acceptance, and not a product performance promise.

## Correction after review

The first published fidelity claim is withdrawn. That write-up counted a failed proxy with no numeric score, failed correctness controls and a no-op toward six states, and it computed Kendall τ on all rows rather than the noise-restricted pairs. The published table cannot reproduce τ = 0.467 or p = 0.138. The historical timings below remain observations of that machine and those worktrees. Yardstick fidelity for that round is **UNVERIFIED** because eligible paired performance evidence was not retained in a replayable form.

The helper now excludes incorrect controls from fidelity, uses the same noise-restricted statistic for observed and permuted τ, and refuses incomplete verdict inputs.

## Baseline and catalog

- Product baseline: `v1` `cdb1643ebb7f1601b910ec48db99e7e5e0f9bda2`
- Implementation branch tools were used only as the round harness. Product Go sources under measurement stayed at that baseline except for isolated candidate worktrees.
- Catalog tasks: `native-ledger-proven-create`, `native-network-activity`, `mcp-tool-friction`
- Selected: `native-ledger-proven-create`, because it is locally repeatable with CGO SQLite
- Rejected: installed `native_network` activity, because this environment had no dedicated installed candidate and unrelated Boxes were present; AT-AT, because no compliant sanitized traces were available
- Open independent PRs noted and left untouched: research archive #355, ledger batch candidate #354

## Fixed true evaluation

- Workload: 1024 proven Creates through `AdmitScoped` → `StageCreateBinding` → `NativeAck` → `FinalizeVerifiedScopedCreate`, then `ReadNativeNetworkLedger`
- Primary metric: median wall time of that read
- Correctness: box count, original proof, name lineage, fence proof, orphans, unsettled count; forged-name tamper must clear `NameLineageOK`; `internal/state` tests
- Noise: two independent 1024-box snapshots, medians 482.0 ms and 473.9 ms; later baseline retest 466.4 ms. Gains inside about 8% were treated as noise
- N4 unproven 1024-box native ledger: about 45 ms, `OriginalProof` required false. This is not proven-path evidence
- True evaluation cost: about 0.5 s per read after a ~24 s fixture build. The paper's expensive-evaluation premise does not hold, so the product work is ordinary optimization

## Observed candidates

Proxy: 32 proven Creates, same oracle. These rows are historical observations, not a verified yardstick.

| Candidate | Proxy median | True 1024 median | Slow-loop result |
| --- | ---: | ---: | --- |
| baseline | 6.56 ms | 498.4 ms | PASS |
| skip original proof | 2.34 ms | 349.9 ms | FAIL: tamper tests accepted forged originals |
| skip name lineage | 5.46 ms | 279.2 ms | FAIL: forged name kept `NameLineageOK`; existing `internal/state` tests still passed |
| skip fences | oracle FAIL | ranking-only 437.9 ms | FAIL_CORRECTNESS |
| batch project reads | 5.41 ms | 327.1 ms | PASS tests and tamper; final retest 311.2 ms vs baseline 466.4 ms |
| comment-only no-op | 6.56 ms | 481.4 ms | WITHIN_NOISE |

Direct true evaluation of the same candidates was also run. Because one true read is cheap, the dual-loop method advantage over same-budget direct measurement is not established.

## Outcome

- Entry: bare `DuoDiscover` starts one round; discussion does not; a second start of a finished round deduplicates
- Method: the round ran and rejected incorrect or noisy candidates. Yardstick fidelity is unverified
- Product: no product change landed in the implementation PR. The batch candidate remains ordinary source work and is not merged or depended on from #354
- Installed `box_activity_get view=native_network` was not measured
