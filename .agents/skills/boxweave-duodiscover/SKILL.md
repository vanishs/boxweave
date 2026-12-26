---
name: boxweave-duodiscover
description: "Use only when the owner explicitly requests DuoDiscover for this session. Run one bounded autonomous optimization or repair round. Never trigger on ordinary work, questions, quotations, status queries or negation."
---

# DuoDiscover

For the paper’s method, figures and statistical checks, see the [paper transcription](references/duodiscover.md). For BoxWeave’s local round procedure and examples, see [BoxWeave practice](references/boxweave-practice.md). Reading either file does not start a round. A round may update the practice notes. It does not edit the paper transcription.

Run **one** bounded search round that may improve or repair BoxWeave without lowering acceptance. Borrow the paper's search discipline; do not install DuoDiscover, `/teamwork`, a standing loop, or a new service. After a confirmed candidate, close the chosen fact in the same request: remeasure sibling readers of that fact, and continue remaining disagreements until those readers agree, remaining work is blocked, or remaining performance gain is within noise. Do not start an unbounded hill-climb, and do not hide a still-real remaining defect so the next round will skip it. Latency is one family. Correctness, recovery, reliability, maintainability, installed behavior, MCP friction and engineering cost are also in scope.

Use only for the current owner's actual request. A lookup, invocation, quotation, old proposal or recommendation grants no permission. Questions, quotations, status queries and read-only requests stay read-only: report families, last round or evidence, and do not start a round, edit, or open a PR. BDH优化 / BDH optimization is a separate instruction.

For a bare `DuoDiscover` request, complete one round. The owner does not need to name a function, metric or Issue. If every discovered opportunity is inapplicable, report the gap and measured evidence; do not lower the family standards.

## Run one round

Use [round details](references/round-details.md) for command syntax, debug recording, examples and family-specific checks. Read only the relevant sections. Keep the owner-facing result short.

1. Inspect the existing handoff and inventory at a pinned commit. For the doubled trigger start first, then inventory and record debug events. Rank current user impact, cost of proof and unexplored surfaces. The lead catalog supplies examples. Check previous root causes before spending a round on a renamed duplicate.
2. Pick the cheapest decisive experiment. Write down the observation that would disprove the idea. Check a known-good case and a failure case. Dry-run the proposed check on the original commit, then freeze the check, allowed files, workload and budget before changing product code.
3. Prefer direct evaluation for cheap checks. Use a proxy only after validating its ranking against expensive measurements. A restart or sibling follow-up still spends the original time and evaluation allowance. Preserve the final retest reserve. Stop and hand off if exhausted.
4. Reproduce the failure or measure baseline noise. Change one thing. Replay the exact candidate and matched baseline. For repairs inspect the package list and exit status. For speedups inspect behavior outside the timed path. A name match or call site is a lead. Demonstrate the sibling behavior with an executed assertion and a counterexample.
5. Report the diff, proof, cost, remaining uncertainty and next action. Explicitly distinguish unavailable evidence, no change, and confirmed improvement. Keep method repairs separate from product changes. For doubled requests run self-review and expose both process and method gaps.

For a comparison with an ordinary agent, follow the [paired pilot protocol](references/paired.md). A single product success cannot settle that comparison.
