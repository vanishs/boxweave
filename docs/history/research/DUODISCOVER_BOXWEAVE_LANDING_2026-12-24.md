# DuoDiscover landing investigation for BoxWeave

**Research recorded 2026-12-24 UTC.** This is a dated investigation of whether Google DuoDiscover can land in BoxWeave. It does not authorize installing a framework, changing product contracts, adding a scheduler, or treating local timing as installed or release acceptance. Archived records describe their original checkpoint.

Primary sources rechecked on 2026-12-24:

- Paper: [DuoDiscover: Scaling Autonomous Discovery Beyond the Evaluation Bottleneck](https://arxiv.org/html/2610.17184v1), arXiv:2610.17184v1, 2026-10-12.
- Engineering note: [Autonomous codebase optimization with Antigravity and Gemini](https://antigravity.google/blog/autonomous-codebase-optimization-with-teamwork/), 2026-12-03.
- Project page: [duodiscover.github.io](https://duodiscover.github.io/).
- Public GitHub organization [DuoDiscover](https://github.com/DuoDiscover): project site plus two result repositories. No installable orchestrator implementation was found.

The BoxWeave revisions used in this investigation:

- First landing write-up: `v1` `038a2209c2cebe5dcf8c126038d431ed6fcc8c3a`.
- Ledger baseline and first optimization candidate: `v1` `e1ce5607dd046a2ac6a5ee538cd60d9b0e242836`.
- Candidate source change: [PR #354](https://github.com/vanishs/boxweave/pull/354), `38f26344838f95ccf430d3712e597963e4cea72f`. That PR is a separate source change. This record does not merge it.

## Conclusion

BoxWeave can borrow DuoDiscover's search discipline. It should not install DuoDiscover, Antigravity `/teamwork`, or unofficial community wrappers as a product.

The useful parts are:

1. A person first fixes the metric, the behavior that cannot be traded for speed, and the allowed edit paths.
2. An agent may then choose a code target and write a cheap proxy evaluator, called a yardstick in the paper.
3. The yardstick only ranks candidates.
4. Every claimed gain is confirmed on a clean baseline with the full correctness checks and the true evaluation.

The parts that do not land are Google's `/teamwork` fleet, four-agent contest budgets, and the paper's SQLite or vLLM speedup numbers.

A later recheck changed the first proposed experiment. The native network ledger was a reasonable first measurement target, and a bounded source optimization later reduced that read. That work was ordinary profiling and repair. It did not validate the DuoDiscover method. After the batch-read change, one proven 1024-Box ledger read was about 125 ms on the measurement machine, which is too cheap for DuoDiscover's evaluation-bottleneck setting. A later method trial, if authorized, should use an owner-named expensive true evaluation.

## What DuoDiscover actually does

DuoDiscover targets systems where generating an edit is much cheaper than evaluating it. In the paper, one vLLM true evaluation took about 85 minutes and one SQLite true evaluation took about 10 minutes.

The method has three parts.

1. **Co-discovery.** Each worker chooses a code region as a target and writes a cheap yardstick for that target. The yardstick need not match the true score. It only needs to rank edits in the same order as the true evaluation. A target is worth searching only if a faithful cheap yardstick exists. A yardstick is worth climbing only if its target can move the true score. See paper §2.2.
2. **Two-loop search.** The fast loop edits and scores with the yardstick. The paper reports that this screened out more than 80% of candidates that were not worth a true evaluation. The slow loop copies only allowlisted files onto a clean baseline, runs the full tests and the true evaluation, and records the result. See paper §2.3.
3. **Fidelity testing.** After true evaluations, the orchestrator compares yardstick ranking with true ranking using Kendall's tau, counting only pairs the true evaluation can resolve beyond noise. Tau of at least 0.5 is the published bar. Appendix A.1 is stricter: noise is unmeasured until the same snapshot has been evaluated twice; validation needs at least six resolved states, tau of at least 0.5, and a permutation test at 0.05. The paper reports that 41% to 45% of initially valid yardsticks later drifted. A false yardstick gain cannot enter the reported result, because every reported gain must pass the true evaluation.

The paper's own limitations remain: if no faithful yardstick exists, search falls back to the expensive true evaluation; building yardsticks and running the first fidelity tests has a warmup cost, so very short budgets gain less. The component ablation is important for BoxWeave: adding target selection alone barely helped; yardsticks without fidelity tests made results worse; fidelity tests recovered the loss.

Appendix E.1 also found that one task-wide cheap evaluator was neither fast enough nor faithful enough. Per-target yardsticks did better.

As of 2026-12-03, Antigravity `/teamwork` was described as rolling out in the next update. Google's internal TPU, Borg and DPC4 numbers are not BoxWeave expected gains. The Borg results were offline trace replays, not production deployment.

## How those roles map onto BoxWeave

BoxWeave has no DuoDiscover system. It already has pieces that can serve as the true evaluation and the unchangeable judge.

| DuoDiscover role | BoxWeave counterpart | What cannot stand in for it |
| --- | --- | --- |
| Human-fixed goal and true evaluation | Owner-requested outcome, existing tests, [quality gates](../../process/QUALITY_GATES.md), [acceptance tiers](../../verification/ACCEPTANCE.md) | Agent-edited tests, weakened assertions, skipped checks counted as PASS |
| Allowed edit paths | Smallest change inside the granted scope; product boundary, security and MCP contracts stay in force | Contract changes, API expansion, refusal bypass, schema-fingerprint changes for a score |
| Cheap yardstick | Isolated local benchmark, query count or reduced fixture, with a correctness flag | The existing 15-second coarse guard, a single log line, CI green, or the N4 fixture without Create proof |
| Clean true evaluation | Full value comparison on an untouched baseline, existing regression, applicable native or installed evidence | Source unit tests used as installed or release proof |
| Orchestrator | A person, or a coordinator that does not edit source and only continues, stops or changes target | Automatic merge, a standing schedule, installing `/teamwork` |
| Stop when there is no gain | Existing CI optimization guidance already requires deferral or rollback when there is no net benefit | A required PR at the end of every search |

BoxWeave's evidence tiers are stricter than the paper. Source correctness, installed native behavior, physical or external effects, and publication proof stay separate. A local SQLite speedup proves only that tier. It does not replace the native scan in `box_activity_get`, packet proof, or release acceptance.

Existing CI optimization asks what already became slow. DuoDiscover would ask whether unalarmed headroom remains. They can share measurement discipline. They do not replace each other.

The paper's SQLite case included turning default mutexes off for a single-threaded workload. That passed the paper's suite. It is not automatically acceptable product behavior. Ownership, original Create proof, the before-and-after ledger reads around a native scan, and refusal semantics cannot be traded for speed.

## First landing design, before measurement

The first write-up proposed a single-worker, budgeted, fail-closed offline trial. It did not propose a fleet, BDH changes, or a standing repository system.

The proposed first target was `ReadNativeNetworkLedger`. At `038a2209`, that read loaded owned Boxes and then queried Create originals, bindings and address fences per Box. The optional N4 fixture `TestN4ProjectCapacityAndNetworkAudit1024LocalBudget` is SQLite-only, inserts 1024 Boxes without Create operations, and asserts that `OriginalProof` is false. A 15-second failure threshold in that test is a coarse guard, not an optimization target.

That fixture can fool a cheap yardstick. A candidate that skipped original-lineage checks could still pass N4. Healthy Creates take `readOwnedCreateLineage` and `requireCreateBindingReservation`. Tamper tests require `OriginalProof` to become false after the success event or original reservation is removed. N4 can be part of a cheap yardstick. It cannot be the final judge.

`readNativeNetworkActivity` reads the ledger before and after the native scan so concurrent mutation is visible. Both reads must remain.

The first write-up also said the ledger was not yet a proven user-visible bottleneck, because those reads had not been timed.

## Ledger baseline on `e1ce5607`

Local source measurement only. No repository change, no installed or packet acceptance. Machine: shared Linux VM, 4 vCPU, Go 1.26.10, CGO SQLite. Numbers belong to that machine and those fixtures.

| Fixture | Read | Samples | Median | Range | Max allocation |
| --- | --- | ---: | ---: | --- | ---: |
| N4, 1024, no Create proof | `ReadNativeNetworkLedger` | 36 | 44.50 ms | 43.38-45.68 ms | about 7.6 MB |
| N4, 1024, no Create proof | `ReadCompleteScopedNetworkAuditLedger` | 36 | 9.61 ms | 9.08-10.04 ms | about 3.6 MB |
| Proven Create, 1024 | `ReadNativeNetworkLedger` | 44 | 464.08 ms | 460.55-476.22 ms | about 17.4 MB |
| Proven Create, 1024 | `ReadCompleteScopedNetworkAuditLedger` | 44 | 8.62 ms | 8.12-9.04 ms | about 3.4 MB |

Proven Create native-ledger medians by size: 1 Box 0.44 ms, 32 Boxes 6.40 ms, 128 Boxes 27.8 ms, 512 Boxes 165.5 ms, 1024 Boxes 464.1 ms. Relative standard deviation at 1024 proven Boxes was about 0.63%. Differences below about 2%, about 9 ms, were treated as noise unless repeated measurement stayed outside that band.

The N4 fixture understated the real path because it never entered original-lineage proof. Peer-root ledger reads on the same 1024 proven Boxes stayed near 9 ms. The expensive part was native-ledger per-Box proof, not every 1024-row read. `native_network` is on-demand. Two SQLite ledger reads around a native scan were about 0.93 s at that baseline, excluding native I/O. Installed native scan time was not measured.

Relative to `038a2209`, `e1ce5607` also ran `createNameLineageOK` per Box. Older impressions were not reused as the baseline.

## First optimization candidate

CPU profiling attributed the proven path mainly to SQLite. `EXPLAIN QUERY PLAN` showed that per-Box Create and name-lineage lookups could use only `operations_layer_time (layer=?)`, so each Box scanned the project's operations. Binding and fence lookups already had usable indexes. Schema 10 has a frozen declaration fingerprint, so the candidate added no index and no schema change.

[PR #354](https://github.com/vanishs/boxweave/pull/354) changed `ReadNativeNetworkLedger` to load project Creates, bindings and fences once in the same read-only transaction, then assemble each Box with the previous caps: at most 2 Creates, 2 bindings and 4 fences. Original proof still used `readOwnedCreateLineage` and `requireCreateBindingReservation`. Unchanged names used the loaded Create rows for the same check as `createNameLineageOK`. Renames still used the original rename-chain verification.

Same machine, same method:

| Fixture | Baseline median | Candidate median |
| --- | ---: | ---: |
| Proven Create, 1024, `ReadNativeNetworkLedger` | 464.08 ms | 125.44 ms |
| N4, 1024, no Create proof, `ReadNativeNetworkLedger` | 44.50 ms | about 7.1 ms, one run of 3 reads |
| Proven Create, 1024, peer-root ledger | 8.62 ms | still about 8.5 ms |

The candidate 1024 proven-Create sample had 44 reads, range 123.3-137.3 ms. The gain was well outside the baseline noise band of about 2%.

Checks actually run for that candidate: `gofmt` on `internal/state/network_native_inventory.go`; `CGO_ENABLED=1 go test -count=1 ./internal/state` PASS; focused rename, original-proof tamper, N4 fixture and related ledger tests PASS. Control-plane audit tests that do not need a native lab passed. Tests that require a native lab were skipped by their existing guards and are not installed PASS.

Limitations of that candidate: local SQLite source reads only; installed `box_activity_get view=native_network` was not measured; each proven Box still ran original-lineage and reservation checks; MCP contracts, schema and acceptance assertions were unchanged.

PR #354 CI on `38f26344` later completed with 58 checks, 50 successful and 8 skipped, none failed. That CI result is source and applicable PR acceptance for that head. It is not installed `native_network` timing.

## Recheck after the ledger candidate

The ledger candidate showed three useful facts:

- The N4 fixture can lie. It has no Create proof and cannot be the final judge.
- With Schema 10 frozen, read cost can still fall without a schema change.
- A source speedup is not installed `native_network` proof.

It did not show that DuoDiscover works on BoxWeave. The target was chosen in advance. The agent profiled and edited. Existing tests and local timing confirmed the result. There was no agent-chosen target and yardstick, no two-loop search, no Kendall tau check, and no independent clean-room evaluator.

After batching, each proven Box still runs `readOwnedCreateLineage` and `requireCreateBindingReservation`. 125 ms may still fall, but one true evaluation is cheap enough to rerun directly. The paper's evaluation bottleneck does not hold on that path. Further ledger work belongs to ordinary profiling.

## What counts as an expensive true evaluation in BoxWeave

DuoDiscover pays off when generating an edit is much cheaper than evaluating it. Paper true evaluations ran from minutes to hours.

| Check | Observed cost in this investigation | Fit as a DuoDiscover true evaluation |
| --- | --- | --- |
| Local Go tests, ledger reads | Seconds or less | Poor. Direct true evaluation is cleaner. |
| Focused package tests, `internal/state` | Still a development inner loop | Can be part of a yardstick. Not enough as the method-trial true evaluation. |
| Applicable PR CI | PR #354: about 10.6 minutes wall clock, about 9098 seconds summed across 58 jobs | Close to the paper's SQLite true evaluation of about 10 minutes. Usable as a slow loop. |
| Installed native, packet, release | More expensive, and evidence tiers stay separate | Add only after a source or CI gain, under existing rules. A yardstick cannot replace them. |

On that PR #354 run, the longest jobs were about 9.1 minutes for `quality-gate`, 8.8 minutes for `n2-critical` scoped-s2-native, and 8.7 minutes for S25 nested startup and lifecycle. Wall clock is set by the slowest parallel job. These numbers describe that commit and those runners. They are not a long-term baseline.

If the owner later asks an agent to search for remaining performance headroom, the first real method trial should not reuse ledger milliseconds. The true evaluation should be an owner-named expensive metric, for example:

- A CI wall-clock or runner-time metric whose acceptance assertions stay equivalent. This sits next to the existing CI optimization skill and does not replace it. CI optimization investigates slowness that is already in scope. DuoDiscover would search when nobody has named the edit yet.
- An installed or native path duration, after baseline and noise are measured, with source, installed and packet evidence still separate.

Until the owner names the metric, the next hotspot should not be assumed to be remaining per-Box ledger proof, and CI should not be assumed worth an automatic search.

## If a method trial is later authorized

Keep the first trial to one worker, a fixed budget, and a possible no-change result. Do not start with a fleet, BDH changes, or repository skill changes.

The owner would first fix, and the trial would not change:

- The metric: an expensive true evaluation whose baseline and noise are already measured.
- Allowed edits: named paths. Tests, contracts and acceptance documents stay read-only by default.
- True evaluation: correctness failure is no result; gain must exceed noise; evidence tier must not be upgraded in the claim.
- Budget: at most N true evaluations, a wall-clock cap, stop on failure.
- Stop rule: no gain beyond noise means report no change and open no optimization PR.

Trial steps:

1. Freeze the baseline. Evaluate the same snapshot at least twice and measure noise.
2. Let the agent choose the target and yardstick. Profiling material may be given. The edit recipe may not.
3. The yardstick must return a score and a correctness flag, and must be clearly cheaper than the true evaluation.
4. The fast loop edits only allowed files in an isolated copy. A faster yardstick with failed correctness is discarded.
5. The slow loop copies only the allowed diff onto a clean baseline, runs the full checks and the true evaluation, and inspects timer, fixture or assertion edits.
6. After enough resolved states exist, check whether yardstick ranking still matches the true evaluation. If not, invalidate the yardstick.
7. Only a true-evaluation-confirmed gain can become a candidate patch. Opening a PR remains an owner decision.

Success is not "how much faster." Success is:

- The agent can propose a target and yardstick without a prescribed edit.
- False gains are blocked by the true evaluation or the fidelity check.
- The trial can stop with no change.

A second worker, migration of confirmed edits, or heavier use of yardsticks belongs after a single-worker trial works. Do not start with a four-agent fleet, an 8-to-20-hour contest budget, or the paper's 1.38x / 1.92x figures as BoxWeave expectations.

## How this sits next to current work

- Ordinary development keeps the smallest change and the applicable checks.
- Already located local hotspots, including remaining ledger proof cost, stay on ordinary profiling.
- CI that is already slow stays on the existing CI optimization skill and original-queue comparison.
- A DuoDiscover-style trial starts only when the owner asks for automatic search and names an expensive true evaluation.
- Trial output is first a measurement record and an optional patch, not a new required gate.
- If a source or CI gain touches a native path, installed evidence is added under existing rules.

BDH optimization starts only when the owner explicitly asks to improve BDH. This investigation is not that request.

## What this record does not do

This record does not install DuoDiscover, change product code, merge PR #354, or start a method trial. Continuation needs an owner decision among: review or merge PR #354 only; name an expensive true evaluation and authorize a single-worker method trial; or first measure baseline and noise for a candidate true evaluation.

Until that choice, the native network ledger is no longer the proposed DuoDiscover landing entry.
