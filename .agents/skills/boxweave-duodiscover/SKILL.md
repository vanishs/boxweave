---
name: boxweave-duodiscover
description: "Use only when the owner explicitly requests DuoDiscover for this session. Run one bounded autonomous optimization round. Never trigger on ordinary work, questions, quotations, status queries or negation."
---

# DuoDiscover

For the paper’s method, figures, statistical checks and worked BoxWeave examples, see the [offline DuoDiscover field guide](references/duodiscover.md). Reading it does not start a round.

Run **one** bounded search round that may improve BoxWeave without lowering acceptance. Borrow the paper's search discipline; do not install DuoDiscover, `/teamwork`, a standing loop, or a new service.

Use only for the current owner's actual request. A lookup, invocation, quotation, old proposal or recommendation grants no permission. Questions, quotations, status queries and read-only requests stay read-only: report families, last round or evidence, and do not start a round, edit, or open a PR. BDH优化 / BDH optimization is a separate instruction.

For a bare `DuoDiscover` request, complete one round. The owner does not need to name a function, metric or Issue. If every discovered opportunity is inapplicable, report the gap and measured evidence; do not lower the family standards.

## Families, not a closed catalog

The reviewed boundaries live in [families.json](references/families.json). Each family fixes evidence tier, invariants, readonly surfaces and a default budget. The agent discovers the workload, target, allowed paths and evaluator for this round, then **freezes** that contract before any candidate edit. Tests, timers, fixtures and acceptance criteria come from the baseline. A candidate must not change them.

Do not invent a cheaper substitute metric after seeing a candidate. Optional helpers such as the local SQLite ledger read are reusable evaluators, not the default round.

## One round

1. **Find the opportunity.** Confirm the current SHA. Inspect current source, recent comparable CI, open PRs, regressions and authorized sanitized execution records. Compare user impact, recurrence, expected gain, verification cost, confidence and risk. Say why the chosen opportunity won and which ones were rejected. Prefer work that can be repeated in isolation. Separate product latency from test or CI cost. An existing independent PR is evidence, not a dependency and not a reason to merge it. Delegate CI efficiency, MCP contract edits, live diagnosis and BDH work to those skills when they are the actual request.
2. **Freeze the true evaluation before any patch.** Record the family, discovered contract, allowed paths and budget. Measure the same snapshot at least twice when the metric is noisy. Reserve the final retest budget.
3. **Search adaptively.** If the true evaluation is cheap or deterministic, measure it directly and label the work ordinary optimization. Use a cheap yardstick only when the true evaluation is expensive, following [DuoDiscover §2](references/duodiscover.md#sec-2) and [Appendix A.1](references/duodiscover.md#sec-a-1): one worker finds a hotspot, writes a cheaper local measurement that also returns a correctness flag, and tries edits in an isolated workspace. The fast loop only screens. The slow loop applies only the allowed implementation diff onto a clean baseline and runs the full correctness oracle plus the true task. After each true evaluation, re-check ranking. Compare only pairs that the true evaluation can distinguish beyond noise, exclude proxy ties, and mark the yardstick verified only with at least 6 distinguishable states, Kendall τ ≥ 0.5 and a one-sided permutation p < 0.05. Too few samples stay unverified. Drift disables the yardstick; rebuild it or measure the true evaluation directly. Six-state calibration is not required for an ordinary cheap improvement. The N4 1024-row fixture without Create proof is a counterexample, not evidence that the proven path became faster.
4. **Use AT-AT only with compliant traces.** [Netflix AT-AT](https://arxiv.org/abs/2610.34679) is an offline tool update from evaluated traces, not a standing learning loop. Run `round.py atat-inventory` and follow [the AT-AT evaluation path](references/atat-eval.md). If authorized sanitized traces exist, look for repeated calls, wrong tools and argument repair, and separate tool, client and environment causes. Split discovery and hold-out tasks, keep the caller model, prompt and budget fixed, and retest on tasks that were not used to optimize. Preserve task success, result quality and refusal semantics before counting calls, time or tokens. If there are no real samples, finish the family `UNAVAILABLE` and list synthetic or lab-generated examples separately. Never paste raw traces, credentials or private inputs to GitHub. The inventory never returns SUCCESS.
5. **Hand off.** Keep the fast loop in the isolated workspace. Write a compact Git-backed or local handoff: hypothesis, rejected attempts, verified results, stale evidence, retry condition and exact revision. Reuse or open one topic Issue only when a later round still needs the subject. Recheck current source next time; history is not new authority. A confirmed net product gain goes to a separate Draft PR. Do not open an Issue or PR every round, leave a long-lived PR, or trigger CI for every candidate. Without write permission, keep a local handoff. Do not merge, publish or start the next round.

Zero product change is a valid result. A local faster read, a green unit test, or a skipped check is not success. Performance evidence requires a passing oracle and usable timings on both sides. Nomination happens only after a qualifying screening verdict. Final confirmation requires that matching nomination. `fidelity` is diagnostic and never authorizes promotion. The current noise cutoff is a global relative band versus the baseline median; it is an approximation of Appendix A.1's repeated-snapshot, 1% floor and pair-relative rule, not a claim that the paper rule is implemented.

## Tools

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py classify --query 'DuoDiscover'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py families
python3 .agents/skills/boxweave-duodiscover/scripts/round.py atat-inventory
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --baseline "$(git rev-parse HEAD)"
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract contract.json --reason 'why this opportunity'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py inspect-patch --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side candidate --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side candidate --patch candidate.diff --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py verdict --baseline-json final-baseline.json --candidate-json final-candidate.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py fidelity --pairs pairs.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason 'no net gain'
```

A discovered source problem uses a `frozen-check` contract: freeze the reproducer or existing `go test` against the baseline, list real `oracle_paths`, and keep those files out of `allowed_paths`. Screening may nominate. Only a matched final baseline and final candidate for the nominated diff can authorize `COMPLETED`. The SQLite ledger helper is optional and only after a frozen `sqlite-ledger` contract:

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py select --task native-ledger-proven-create --reason 'source helper is the frozen opportunity'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger
python3 .agents/skills/boxweave-duodiscover/scripts/round.py slow-loop --worktree DIR --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py verdict --baseline-json baseline.json --candidate-json candidate.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger --final-retest
```

`start` records a local round under `.tmp/duodiscover/`. A second start of an unfinished round resumes it. A new explicit `DuoDiscover` after a finished round creates a new round identity. Contract freeze happens before measurement. A future agent can freeze a previously unseen `frozen-check` without adding a task ID or editing this runner. Screening verdicts may nominate; they cannot SUCCESS. Authoritative helper measurement uses the recorded baseline commit and trusted harness. `compare` is diagnostic only and never SUCCESS. Installed and AT-AT families have no SQLite evaluator. Lookup never starts a round. Dual-loop advantage and AT-AT remain unvalidated until a genuinely expensive task or compliant traces exist. Missing AT-AT traces can be reported in one line.

No ordinary development step, timer, background job or automatic promotion.
