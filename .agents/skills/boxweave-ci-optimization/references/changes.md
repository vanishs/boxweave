# Choose an improvement that preserves proof

Read only the affected implementation and current [quality gates](../../../../docs/process/QUALITY_GATES.md), [acceptance](../../../../docs/verification/ACCEPTANCE.md) and [developer tools](../../../../docs/development/CI_DEVELOPER_TOOLS.md). The existing workflows remain authoritative; never implement a new required gate as a convenience for the Skill.

| Observed bottleneck | Existing implementation seam and useful checks |
| --- | --- |
| Duplicate static work or excess trigger | [Whole-PR scope](../../../../scripts/ci_change_scope.py), [source evidence](../../../../scripts/ci_source_evidence.py), [quality workflow](../../../../.github/workflows/quality-gate.yml). Compare actual recipe/input closure, exact identities and required status. Unknown scope runs normally; do not change protected release routing or forge hosted context. |
| Dependency or scheduling delay | Current [workflow definitions](../../../../.github/workflows), [reporter](../../../../scripts/ci_run_report.py). Move independent preparation earlier only when final joins and original producer evidence remain intact. Inspect failed/skipped/missing dependencies and partial rerun behavior. No arbitrary matrix split or cancellation based on a timing model. |
| Repeated native build | [Native build](../../../../scripts/ci_native_build.py), [lane profiles](../../../../scripts/ci_native_modes.py), [comparison](../../../../scripts/ci_native_perf.py). Existing optional install test sharing (three N3 executions per lane and a separately rechecked D4/N4 binary in the original PR scoped lane) binds successful original producer, exact source/artifact and actual runtime compatibility. Preserve local independent A/B and all native assertions; fall back before execution, never reinterpret a failed native test as an acquisition failure. Do not reuse mutable host/Incus state or relax physical quota proof. |
| Slow API, repeated read or artifact transport | [Read metrics](../../../../scripts/ci_read_metrics.py), [run reporter](../../../../scripts/ci_run_report.py), [original-job normalization](../../../../scripts/ci_job_history.py), [artifact acquisition](../../../../scripts/release_artifact_fetch.py). Reuse valid invocation-local observations or private exact snapshots; retain independent re-observation, pagination, expiry, digest and authorization checks. No unsafe cache, fallback credential or hidden retry. |
| Expensive actual native operation | Profile the actual failing/slow stage using bounded original evidence. Route a demonstrated runtime defect to the product change scope, not a weaker fixture or test assertion. Use actual authorized native lab prerequisites and existing lane selection. |

Ordinary Draft and Ready commits execute the same applicable checks. A status-only Ready transition schedules none. Use the [quality gates](../../../../docs/process/QUALITY_GATES.md#what-docs-only-prs-should-and-should-not-trigger) and inspect the exact original current-head/base cohort; historical duplicate or deferred cohorts retain their original identity. Do not use a green scope-only workflow, partial rerun, or older success to authorize acceptance or loosen optional prior-run provenance. For a protected squash integration, verify the exact unique merged PR association, first parent, original base, identical tree and original job/artifact evidence. Reuse only reviewed input closures; binary identity and release authority remain separate.

For post-publication Stable metadata closeout, the current classifier already supports `STABLE_METADATA_CLOSEOUT` on the exact journal-owned metadata PR or verified v1 push. See the closeout exception in [quality gates](../../../../docs/process/QUALITY_GATES.md) for journal/tree binding and full-CI fallback; do not generalize it to arbitrary metadata edits, VERSION changes or candidate acceptance. Diagnose actual classification before proposing another trigger optimization.

For each candidate record the original evidence, expected cost/latency benefit, preserved assertion and exact input identity, change risk, fallback and the check that could disprove it. Prefer no change if an existing mechanism already solves it or the dominant bottleneck is elsewhere. Make relevant fixture regressions and a representative same-scope comparison, when possible, before a broader change. Source, hosted, installed-native and release proof remain separate; do not dispatch release experiments just to fill in timing.

Use the existing verification Skill and check selection when evaluating failures or correctness. A faster local iteration (including batching coherent commits and using an ordinary private cache) is not a substitute for applicable hosted and clean native acceptance. Report actual failed, skipped, pending and reused evidence separately. An optimization request is not permission to merge or publish.

For independent Python or BDH edits, use the shared exact-event
impact contract in the scope adapter. The initial reviewed path set
is intentionally narrow; full Python still executes, and unknown or
mixed product inputs stay full. Do not infer independence from a file
extension, an older green run or the last commit. For optional
same-tree Go race/model reuse, inspect the pinned Go/test corpus,
recipe, environment and original actual test/confirmation steps.
Retain current Python and commit-bound candidate checks where
applicable. Do not broaden the allowlist or repin changed tests
without reviewing the actual dependency closure and negative cases.

For architecture optimization, keep original uncached Go regression
proof separate from exact version/SHA binary identity. Compare
the actual independent test step and compile/smoke measurements,
including optional evidence read overhead and RC.1 adoption
frequency. Same-tree original tests may qualify only for the
reviewed native architecture environment and authenticated original
receipt; an unreviewed test corpus, missing receipt or mismatched
environment executes normally. The existing exact binary producer,
on-demand release fallback, manifest and release-native proof
are distinct and remain intact.

For release transactions, inspect `CI_READ_METRICS` and the exact
original preparation/build/crosswalk/publication/closeout jobs.
Read only the required check name with all attempts and full suite
identity/cap guards; never cache mutable check or ref success.
Use direct Tag identity after a release ID is bound, retain
authoritative absence before creation and independent final public
proof. Measure RC.1 adoption on actual eligible originals, not a
historical resume; preserve release authorization and exact
candidate/native evidence. Do not manufacture a release to
measure a read optimization.

The exact 35-workflow reconciliation is recorded in the
[integrated review](../../../../docs/development/CI_CD_INTEGRATED_REVIEW_PLAN.md#p5--route-concurrency-diagnostics-and-guidance-reconciliation).
Preserve distinct historical/manual routes unless assertion and caller
equivalence is established. Keep ordinary changed-head Native
cancellation separate from release and explicit rerun identities;
GitHub concurrency can replace pending work even with running
cancellation disabled. Report exact current PR relevance separately
from original failure/cancellation and compare actual outcome-specific
execution seconds. Use existing report fields and fixed architecture
fallback categories before considering any broader reuse eligibility.

### Reserved release candidate recovery

Prefer the existing bound seal index and exact producer IDs over repeated mutable Actions censuses after the seal is durably bound. Whole-census retries are restricted to typed snapshot drift; authorization or malformed identity is not a retryable inconsistency. For Stable Native recovery, use the protected original-lane selection and dynamic missing-lane matrix, not an Actions attempt rerun or a second candidate build. Compare actual original successful runner-seconds with new selection/crosswalk/binding overhead separately; count actual artifact GETs and bytes, not the number of jobs alone. A retained receipt or a selected plan is not an independently verified aggregate acceptance. See [release operations](../../../../docs/process/RELEASE_OPERATIONS.md#choose-the-original-recovery-route).
