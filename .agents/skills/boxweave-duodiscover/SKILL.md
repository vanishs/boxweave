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

1. Start the clock before discovery. For an ordinary bare request run `round.py start` then `round.py inventory --focus` on a clean pinned checkout. For the doubled trigger start first, then inventory in full and record debug events. Read the last handoff and earlier retries. Check same-revision CI, relevant source tests and current behavior. Focused inventory skips the broad suite. Run full inventory before claiming `none_found`. Inspect `failed_checks` before classifying a failure. Never count a skipped suite as clean.
   - Compare a recently changed reader with a second consumer of the same fact. Try a boundary where the two could disagree. Inspect one independent surface beyond the recent diff. Use `outside_recent` to find a starting test and `previous_files` to avoid repeating unchanged checks without a new hypothesis. If history is shallow, verify recency independently or report the gap. Treat search hits as hypotheses. Check the claimed disagreement against the contract.
   - Prefer recurrent user harm with a cheap decisive test over the longest unrelated batch. For speed, separate work per request from contention, then measure the affected share. For repairs, seek a concrete transition that passes one reader and fails another. If a prior round rejected the same cause, name the new observation that warrants retrying it.
2. Pick the cheapest decisive experiment. Write down the observation that would disprove the idea. Check a known-good case and a failure case. Dry-run the proposed check on the original commit, then freeze the check, allowed files, workload and budget before changing product code.
3. Prefer direct evaluation for cheap checks. Use a proxy only after validating its ranking against expensive measurements. A restart or sibling follow-up still spends the original time and evaluation allowance. Preserve the final retest reserve. Stop and hand off if exhausted.
4. Reproduce the failure or measure baseline noise. Change one thing. Predict what will move and what must stay fixed. On a miss, use the result to change the hypothesis, isolate a confounder or stop. Never count a known broken patch as a search attempt. Keep one sentence per attempt with prediction, observation and decision. Replay the exact candidate and matched baseline. For repairs inspect the package list and exit status. For speedups inspect behavior outside the timed path. A name match or call site is a lead. Demonstrate the sibling behavior with an executed assertion and a counterexample.
5. Report the diff, proof, full cost, remaining uncertainty and next action. Identify the decision that changed because of a comparison, disproof or sibling replay. If none changed, say so. Explicitly distinguish unavailable evidence, no change, and confirmed improvement. If stopping before discovery selects a target, use repeatable `finish --checked PATH` for actual inspections and record the disproof and retry condition. Keep method repairs separate from product changes. For doubled requests run self-review and expose both process and method gaps.

For a comparison with an ordinary agent, follow the [paired pilot protocol](references/paired.md). A single product success cannot settle that comparison.
