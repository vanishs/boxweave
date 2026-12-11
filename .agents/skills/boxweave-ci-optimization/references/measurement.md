# Measure the requested CI outcome

Use the current [CI developer tools](../../../../docs/development/CI_DEVELOPER_TOOLS.md) and [exact-run reporter](../../../../scripts/ci_run_report.py). Match source/tree, base, workflow route/event, stage, required checks, test fixtures, runner architecture and actual attempts as far as relevant. Compare different source or environment conditions explicitly. Do not force fresh runs to reconstruct existing evidence.

| Question | Evidence and interpretation |
| --- | --- |
| How long until a PR is ready? | Earliest relevant run creation to required settlement, with exact complete applicable gate census. A completed-job execution window excludes initial queue and unfinished jobs. Do not count a single green workflow as whole-PR readiness. |
| What is the expensive work? | Sum original completed non-skipped job intervals, including failures where relevant; report execution seconds or runner-minutes, not invoiced minutes. Distinguish elapsed span, union and overlap. Do not count retained rerun aliases as new work. |
| What is delaying a job? | Use actual route dependencies and timestamps, latest known prerequisite completion and original step times. Dependency-to-start and created-to-start can overlap; neither proves runner queue or approval delay. Unknown stays unknown. |
| Does build/evidence sharing pay? | Compare actual producer, verified acquisition, effective consumption, fallback, remaining local builds and all required assertions. Artifact existence and a green optional step do not prove adoption. Include producer/transfer/validation overhead. |
| Are API and transfer costs lower? | Count sanitized actual original invocation metrics and coverage; separate HTTP attempts, CLI invocations, response bytes and signed download bytes. Don't double-count overlapping subtotals, extrapolate partial log metrics, or infer billed/Token costs. |

## Existing reports

Use the exact-run capture command in the [developer guide](../../../../docs/development/CI_DEVELOPER_TOOLS.md) when complete data are needed, or a direct authorized original job read for a single known question. Inspect an already saved private snapshot offline using the original source/event/PR/base. Use the existing observe-log and ci_read_metrics.py paths for selected original log observations; unknown counters are not zero. Native first-attempt compare-native accepts exact before/after snapshots and sanitized metrics; do not confuse a later partial rerun with the original cohort. Preserve complete counted inventories and actual identity; do not switch credentials to evade limits or publish raw logs.

## Interpret conflicting improvements

Separate a disposable Draft iteration from the actual final Ready run. A Draft-to-Ready transition may retain the same SHA but has different scope and original run IDs; a deferred matrix and a non-success required draft verdict are not reduced final acceptance. Count all actual executions across the development sequence and compare the applicable complete Ready cohort. Do not call a Draft-to-Ready reduction a reduction in the cost of a full acceptance run. Use exact observed job inventories and scope logs, not inferred draft state or a run's overall color.

Compare both latency and aggregate execution, not only one metric. An earlier integrated CI optimization reduced S2 consumer time while aggregate execution rose; an initial shared-build experiment increased total execution despite an intended reuse benefit. See the historical [#224 investigation](../../../../docs/development/CI_RELEASE_EFFICIENCY_RELIABILITY_PLAN.md) and [#235 follow-up](../../../../docs/development/CI_CD_EFFICIENCY_FOLLOWUP_PLAN.md) only if relevant. Neither is a current timing guarantee. Preserve a baseline, estimate the bottleneck and overhead, verify the same required evidence, then report benefit, regression or unknown separately for each metric. A model of a dependency overlap is a hypothesis, not measured wall-time improvement.
