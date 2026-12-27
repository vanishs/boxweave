# D5 · Reduce work without weakening evidence

[Dimension register](improvement.md) · [Transition output replay](matched-replay.md#transition-output-replay) · [Workload guards](round-details.md#workload-guards)

Use when yield ties, repeated steps consume the budget or a new check is expensive. Collect a command sequence including failures, the outcome, remaining time, evaluation slots and final reserve. Record actual tool, model and review costs separately where available.

## Locate the avoidable cost

1. Separate setup, inventory, investigation, evaluator preparation, screening, final pair, closure and review. Identify the most expensive step that changed no decision. Check whether it protected a risk anyway. Do not remove a required check merely because it usually passes.
2. Choose one intervention. Examples include rejecting stale input before a suite starts, reusing one history walk within an inventory, combining related read-only probes, or reducing repeated CLI output. Preserve fresh observations when the revision or inputs change.
3. Protect the end of the round first. Use `status --brief` to inspect available slots and time. Include failed attempts and archived cycles. Stop screening when the reserve is reached. A cheap deterministic check is normally best measured directly. Send expensive candidates to [D7](adaptation.md) only if there is time to validate the proxy.
4. Use [short decision views](round-details.md#read-decisions-without-repeating-the-history) for interactive transitions. Preserve complete evaluation JSON. On an interrupted mutation inspect saved state before repeating it. If the agent needs another read to recover omitted context, charge that read.

## Compare the same work

Run the original and change on equivalent clean inputs. Keep the control where a real failure requires the expensive path. For input preflight, a stale manifest should invoke zero suites and preserve the previous receipt. A valid full inventory must still run the suite. For timing, alternate matched blocks and retain raw observations, medians, spread and the slowest relevant case. For output, compare byte counts with the same command order and dispositions. Never estimate tokens from bytes, calls or seconds.

Keep a change only at equal evidence quality and accepted yield under the predeclared risk limit. Reject savings caused by skipped branches, displaced reviewer effort or worse tail behavior. Use [D4](acceptance.md) to resolve any discrepancy before comparing speed.

## Handoff

Record stage, removed work, primary unit, denominator, failed attempts, before and after, extra reads and protected behavior. Leave unmetered values unknown. Report actual whole-session costs to an authorized comparison coordinator separately. Local output savings earn no comparative win.
