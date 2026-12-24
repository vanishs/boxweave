---
name: boxweave-duodiscover
description: "Use only when the owner explicitly requests DuoDiscover for this session. Run one bounded autonomous optimization round. Never trigger on ordinary work, questions, quotations, status queries or negation."
---

# DuoDiscover

Run **one** bounded search round that may improve a predefined BoxWeave task without lowering acceptance. Borrow the paper's search discipline; do not install DuoDiscover, `/teamwork`, a standing loop, or a new service.

Use only for the current owner's actual request. A lookup, invocation, quotation, old proposal or recommendation grants no permission. Questions, quotations, status queries and read-only requests stay read-only: report catalog, last round or evidence, and do not start a round, edit, or open a PR. BDH优化 / BDH optimization is a separate instruction.

For a bare `DuoDiscover` request, complete one round. The owner does not need to name a function, metric or Issue. If every catalog task is inapplicable, report the gap and measured evidence; do not lower the catalog standards.

## Catalog

The reviewed tasks live in [tasks.json](references/tasks.json). Each task already fixes the workload, primary metric, correctness oracle, resource bound, allowed paths, wall-clock and true-evaluation budget, and reserved final retest. Tests, timers, fixtures and acceptance criteria come from the baseline. A candidate must not change them.

Choose among those tasks. Do not invent a cheaper substitute metric after seeing a candidate.

## One round

1. **Find the opportunity.** Confirm the current SHA. Inspect recent comparable CI, open PRs and authorized sanitized execution records. Compare frequency, user impact, verification cost and risk. Say why the chosen task won and which tasks were rejected. Prefer a slow task that can be repeated in isolation. Separate product latency from test cost. CI wall-clock is not product speedup. An existing independent PR is evidence, not a dependency and not a reason to merge it.
2. **Fix the true evaluation before any patch.** Record the catalog contract, then measure the same snapshot at least twice to estimate noise. Reserve the final retest budget.
3. **Search with a cheap yardstick only when the true evaluation is expensive.** Follow [DuoDiscover §2 and Appendix A.1](https://arxiv.org/html/2610.17184v1): one worker finds a hotspot, writes a cheaper local measurement that also returns a correctness flag, and tries edits in an isolated workspace. The fast loop only screens. The slow loop applies only the allowed implementation diff onto a clean baseline and runs the full correctness oracle plus the true task. After each true evaluation, re-check ranking. Compare only pairs that the true evaluation can distinguish beyond noise, exclude proxy ties, and mark the yardstick verified only with at least 6 distinguishable states, Kendall τ ≥ 0.5 and a one-sided permutation p < 0.05. Too few samples stay unverified. Drift disables the yardstick; rebuild it or measure the true evaluation directly. If the true evaluation is cheap, measure it directly and label the work ordinary optimization. The N4 1024-row fixture without Create proof is a counterexample, not evidence that the proven path became faster.
4. **Use AT-AT only with compliant traces.** If authorized sanitized traces exist, look for repeated calls, wrong tools and argument repair, and separate tool, client and environment causes. Split discovery and hold-out tasks, keep the caller model, prompt and budget fixed, and retest on tasks that were not used to optimize. Preserve task success, result quality and refusal semantics before counting calls, time or tokens. If there are no real samples, skip this path and list synthetic examples separately. Never paste raw traces, credentials or private inputs to GitHub.
5. **Hand off.** Keep the fast loop in the isolated workspace. Reuse or open one topic Issue only when a later round still needs the subject: baseline, excluded directions, retry condition and evidence links. Recheck current source next time; history is not new authority. A confirmed net product gain goes to a separate Draft PR linked to that Issue. Do not open an Issue or PR every round, leave a long-lived PR, or trigger CI for every candidate. Without write permission, keep a local handoff. Do not merge, publish or start the next round.

Zero product change is a valid result. A local faster read, a green unit test, or a skipped check is not success.

## Tools

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py classify --query 'DuoDiscover'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py catalog
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --baseline "$(git rev-parse HEAD)"
python3 .agents/skills/boxweave-duodiscover/scripts/round.py select --task native-ledger-proven-create --reason 'locally repeatable'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger
python3 .agents/skills/boxweave-duodiscover/scripts/round.py fidelity --pairs pairs.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py verdict --baseline-json baseline.json --candidate-json candidate.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py slow-loop --worktree DIR --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason 'no net gain'
```

`start` records a local round under `.tmp/duodiscover/`. A second start of an unfinished round resumes it. A new explicit `DuoDiscover` after a finished round creates a new round identity. Task selection freezes before measurement. Authoritative measurement uses the recorded baseline commit, catalog workload and trusted harness. `compare` is diagnostic only and never SUCCESS. Installed and AT-AT tasks have no SQLite evaluator. Lookup never starts a round. Only one catalog task is currently runnable. Dual-loop advantage and AT-AT remain unvalidated until a genuinely expensive task or compliant traces exist.

No ordinary development step, timer, background job or automatic promotion.
