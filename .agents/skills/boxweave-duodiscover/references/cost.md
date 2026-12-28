# D5 · Reduce work without weakening evidence

[Dimension register](improvement.md) · [Transition output replay](matched-replay.md#transition-output-replay) · [Workload guards](round-details.md#workload-guards)

Use when yield ties, repeated steps consume the budget or a new check is expensive. Collect a command sequence including failures, the outcome, remaining time, evaluation slots and final reserve. Record actual tool, model and review costs separately where available.

## Entry accounting

`begin` returns `route`, elapsed `entry_ms` and `underlying_stdout_bytes` for the successful nested commands. The latter counts UTF-8 stdout before the combined display, including formatting. Measure the emitted response in bytes separately. Neither number includes the agent prompt, tool wrappers, cache charges, subsequent reads or failed retries. Entry time excludes interpreter startup. Never convert bytes or calls into estimated tokens. Preserve the skipped-suite state and separate fresh runs from resumes.

## Screen economics

For expensive performance work, measure the real baseline first. Before spending on a proxy, add `--screen-plan N K S` to an existing `status --brief` call. N is the remaining candidate count **after** calibration, K is a conservative number of true screens the proxy could avoid (leave at least one survivor), S is outstanding setup time in whole seconds including extra worktree or orchestration overhead. State the basis for each assumption. If uncertain, bound the range and use the cheaper safe direct route when a benefit is unsupported. Do not add a planning call for a simple fix.

- Example: `round.py status --brief --screen-plan 4 2 5`. At ten seconds per true call and one per proxy, six valid true states awaiting proxy scores give ten proxy calls including the four candidates. Setup adds five seconds. Two survivors need twenty seconds. The projection is 35 seconds versus 40 direct, before the common final reserve. One skip instead of two loses money. These are illustrative inputs.
- The projection charges missing true calibration states, missing proxy pairs, new probes and surviving true screens. Compare `minimum_skips` with K. Without proxy timing the optimistic floor can veto setup but cannot approve proxy screening. Timings use current-cycle usable observations. Failed calls and past setup still count in elapsed and cumulative cost. This forecast excludes unreported overhead, model charges and uncertainty. Never treat it as realized savings.
- `projection` may narrow the proposed plan without changing formal state. If direct fits and is no slower, take it. On `reduce_scope`, shrink the candidate pool or stop, preserving all correctness checks. Never let a forecast override confirmation, blocked closure or fidelity. Revisit only when new evidence changes the decision.
- Use `rescore_existing` to locate exact available patches with valid current true results. Recheck patch identity before scoring. Missing or superseded inputs cannot be assumed reusable. `minimum_future_candidates` assumes zero additional setup and one survivor. Below this optimistic threshold prefer direct. A second consecutive invalid proxy result recommends direct evaluation. Diagnose the failure before retrying. A valid observation clears that streak.
- The runner caps proxy subprocess time using the usable true mean times the protected retest count, rounded up. It refuses new proxy screens at the reserved slot boundary, on nomination or during final replay. Unknown timings give no wall-time estimate. Allow additional margin for teardown, noise and verification. No part of this estimate guarantees a completed final pair.

## Locate the avoidable cost

1. Separate setup, inventory, investigation, evaluator preparation, screening, final pair, closure and review. Identify the most expensive step that changed no decision. Check whether it protected a risk anyway. Do not remove a required check merely because it usually passes.
2. Choose one intervention. Examples include rejecting stale input before a suite starts, reusing one history walk within an inventory, combining related read-only probes, or reducing repeated CLI output. Preserve fresh observations when the revision or inputs change.
3. Protect the end of the round first. Use `status --brief` to inspect available slots and time. Include failed attempts and archived cycles. Stop screening when the reserve is reached. A cheap deterministic check is normally best measured directly. Send expensive candidates to [D7](adaptation.md) only if there is time to validate the proxy.
4. Use [short decision views](round-details.md#read-decisions-without-repeating-the-history) for interactive transitions. Preserve complete evaluation JSON. On an interrupted mutation inspect saved state before repeating it. If the agent needs another read to recover omitted context, charge that read.

## Distinguish spent time from usable measurements

The raw `true_cost` and yardstick `cost` totals include recorded failed calls. `usable_true_cost` and yardstick `usable_cost` feed mean timing comparisons. A new failed measurement clears the current paired speed ratio. Inspect missing timings and interrupted calls separately. Include wasted time in the search budget and report it alongside the ratio. A slower failed baseline must not make the proxy appear more attractive.

The terminal handoff includes recorded costs archived across restarts, closure cycles and proxy replacement. Calibration statistics stay local to the current check and proxy. Interrupted calls without a timing receipt remain unknown.

The inventory waits share one deadline. For remote work check [interrupted checks](round-details.md#interrupted-checks). Treat setup and cleanup as real elapsed cost even when absent from timing samples.

## Compare the same work

Run the original and change on equivalent clean inputs. Keep the control where a real failure requires the expensive path. For input preflight, a stale manifest should invoke zero suites and preserve the previous receipt. A valid full inventory must still run the suite. For timing, alternate matched blocks and retain raw observations, medians, spread and the slowest relevant case. For output, compare byte counts with the same command order and dispositions. Never estimate tokens from bytes, calls or seconds.

Keep a change only at equal evidence quality and accepted yield under the predeclared risk limit. Reject savings caused by skipped branches, displaced reviewer effort or worse tail behavior. Use [D4](acceptance.md) to resolve any discrepancy before comparing speed.

## Reconcile finished rounds

Read `report.costs` in finish, pinned status or the handoff. No extra command is needed for one normal round. Time from start to finish includes waiting and failed work, but excludes later review. Entry counters cover observed `begin` calls, including resumes and returned setup errors. Manual commands, interrupted writes and work outside the runner can be missing. Entry, timed checks and elapsed time overlap. Do not add them.

- `timed_true` and `timed_proxy` are observed calls and nanoseconds, including archived cycles. The `unusable_*` fields are subsets excluded from speed calibration. A correctness baseline can intentionally fail, so this is not a wasted-work count. `true_slots` is a budget counter. A harness refund can reduce it without erasing cost. `untimed_true` counts started true calls without recorded timing. It gives no duration. Missing legacy instrumentation stays unknown.
- To review several rounds, choose all relevant keys in advance, including unsuccessful runs. Use `round.py costs --round-key KEY1 --round-key KEY2`. This is a read-only local report. Live, missing, mismatched and duplicate keys are refused. Include interrupted work separately if no terminal handoff exists. Never hide it by reporting only the completed subset.
- Optionally append `--usage PATH` for an explicitly authorized local JSON array, at most 64 KiB. Each item needs the exact `round_key`, `baseline` and `"scope": "whole_round"`. Optional nonnegative integer fields are `tokens`, `tool_calls`, `model_calls` and `billed_usd_micros` (one million per USD). Use actual non-overlapping whole-round provider or executor counters, including setup, failed work and review. Keep token definitions and pricing comparable. Omit missing fields or use null. Never estimate, copy a shared session total to several rounds or include raw logs. The command does not save supplied usage. Identity checks do not authenticate these numbers.
- A missing metric in any selected round makes its aggregate unknown. `sum_round_seconds` adds round durations and is not elapsed time for concurrent work. The denominator counts distinct confirmed patch digests with matching delivery and closed scope. Known prior confirmations and repeats count as rechecks. Their costs stay in the numerator. Zero accepted patches gives no per-patch price. Different patches can address one underlying issue. A valid abstention can protect quality even with zero patches.
- Report quality before price. Check actual task scope, negative controls, surrounding tests, final retest and delivery evidence. A recorded PR link does not verify current merge or CI state. Patch counts cannot establish unique causes, equal quality or comparative savings. `savings_proven` remains false.

## Handoff

Record stage, removed work, primary unit, denominator, failed attempts, before and after, extra reads and protected behavior. Leave unmetered values unknown. Report actual whole-session costs to an authorized comparison coordinator separately. Local output savings earn no comparative win.
