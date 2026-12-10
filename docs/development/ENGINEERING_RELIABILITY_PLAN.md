# Engineering reliability roadmap

Status: discussion only; E0 has not started. The owner will review the direction before investigation or implementation.

Baseline: `d5a502b60fef73954c34a7a45566ba299547ecdd` (current v1 at branch creation, after v1.3.1 publication). The earlier source references below record the initial v1.3.0 review, not a new audit of the baseline. The #275 upgrade patch has merged and v1.3.1 is released; the owner's subsequent actual upgrade succeeded with 29 owned Boxes and the reviewed historical Update present before the upgrade. A process interruption after historical preparation remains an outstanding separate maintenance acceptance case. No host changes are part of this roadmap setup.

## Goal
Improve BoxWeave's reliability, operability and maintainability for long-running trusted personal/team hosts, not turn it into a multi-tenant cloud scheduler. The owner supplied a second-round v1.3.0 source review; treat its scores and cross-project comparisons as qualitative input, not acceptance evidence. The real installed upgrade failure is tracked independently in #275 and should not wait for this roadmap.

## Initial verification
At v1.3.0 and current v1 base 614d2b9f27cd6a932b05a53e8ee8275f844dda4e:
- [Worker](https://github.com/vanishs/boxweave/blob/614d2b9f27cd6a932b05a53e8ee8275f844dda4e/internal/state/worker.go): Claim error returns before AfterExecute is registered; Submit directly launches Execute; several receipt/UNKNOWN persistence failures are best-effort. Confirmed control flow, not yet a reproduced live orphan. Survey all dispatch paths and existing per-domain limits before proposing a scheduler.
- [Store](https://github.com/vanishs/boxweave/blob/614d2b9f27cd6a932b05a53e8ee8275f844dda4e/internal/state/store.go): one SQLite connection, SchemaVersion 8, strict schema verification and centralized AdmitScoped transaction are still present. These are design constraints, not proof of observed performance defects.
- The real upgrade regression in #275 illustrates diverging evidence predicates and opaque diagnostics. Survey shared rules and duplicate checks, without collapsing different authorization or native evidence boundaries.
- Other review findings (network Project-level locks, schema customization hotspots, fuzz/property coverage, security scanning, capacity benchmark limits) need exact-current-source inventory and measurements before implementation. No comparative score target or arbitrary line-count reduction.

## Phases (separate bounded PRs, evidence-first)
| Phase | Priority | Scope / completion evidence |
| --- | --- | --- |
| E0 | P0 | Inventory actual dispatch owners, Worker and alternate domain paths, startup/live recovery, existing bounds, lock domains, SQLite assumptions, schema and CI coverage. Reuse prior PR evidence; reproduce suspected failure with real SQLite transient errors, original receipts and controlled native-effect counter. Identify current workload targets for trusted agents. |
| E1 | P0 | Worker liveness and fault visibility. Ensure an admitted operation has a bounded, observable execution/settlement owner or a durable pre-dispatch outcome. Handle Claim, Submit, ACK and terminal write errors; distinguish confirmed no-dispatch, lost commit acknowledgement and ambiguous native effects. Never replay native mutations or release unproved claims. Test transient/persistent DB failures before/after Claim, ACK, final receipt, duplicate submission, shutdown/restart and actor revocation. Safe bounded diagnostics without SQL, secrets or payload leakage. |
| E2 | P1 | Bound admitted outstanding work and execution concurrency, using measured per-domain constraints. Design queue admission/backpressure, fairness, shutdown, queued cancellation, existing receipts/idempotency and no starvation; no unbounded goroutine or memory queue. Do not add a generic external scheduler or change MCP contract without separate review. Validate saturated multi-agent workloads and failure/restart behavior. |
| E3 | P1 | Forward schema evolution design. Establish a versioned schema manifest and exact predecessor eligibility, transactional migrations, interruption/recovery evidence, native/ledger identity, new-writer/old-writer fencing and downgrade refusal. Test on retained real historical DB copies under exact source/target; no destructive migration or speculative schema bump. Actual migration implementation requires a concrete needed schema change or a separately justified compatibility fixture. |
| E4 | P1 | Refactor state admission and maintenance rules incrementally. Keep a single transaction for admission, auth, idempotency, capacity, claims and event; extract composable domain helpers with preserved check order and error semantics. Share proof predicates only when contracts really match; reduce duplicate orchestration and schema modifier hotspots. Use before/after invariant and behavior tests, not arbitrary file splitting. |
| E5 | P1 | System-level concurrent workload benchmark: representative multi-agent reads/Exec/Create/Volume/network operations, queue depth, SQLite wait, P50/P95/P99 latency, throughput, RSS and recovery; include real installed fixture. Document hardware, dataset and constraints; no fabricated baseline or arbitrary SLO. |
| E6 | P2 | Add targeted state-machine property tests, fuzzing of untrusted schema/request parsing and recovery invariants, and audit existing race/security checks. Use seeded reproducible inputs and bounded CI; introduce coverage thresholds or extra scans only where useful. Preserve existing real crash/transaction fault injection. |
| E7 | P2 | Evaluate SQLite read/write separation and network lock granularity against E5. Retain single writer/FULL durability, coherent snapshots, authorization/revocation and atomic admission. Only implement measured improvements with correctness/race/fault proof. Keep Project-wide locks when shared policy requires them. |

## Cross-cutting boundaries
- Preserve MCP-only remote management and trusted-host product scope. No speculative tool expansion or multi-tenant/cluster architecture.
- Keep UNKNOWN distinct from terminal failure, exact reviewed releases distinct from active claims, and native effect proof distinct from SQLite receipt.
- Do not replace single-transaction consistency with eventual consistency just to increase throughput.
- Use current v1 at each PR start; focused local and applicable hosted/native evidence, not scores or static inspection alone.
- Start with E0/E1; decide E2/E3 sequencing from evidence. Do not bundle E1–E7 into the urgent upgrade patch or block that release.
- Existing published source review is a hypothesis register; no findings beyond the inspected controls are claimed reproduced. No production change or publication authorized here.

