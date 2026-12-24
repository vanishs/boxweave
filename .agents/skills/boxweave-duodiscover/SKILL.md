---
name: boxweave-duodiscover
description: "Use only when the owner explicitly requests DuoDiscover for this session. Run one bounded autonomous optimization or repair round. Never trigger on ordinary work, questions, quotations, status queries or negation."
---

# DuoDiscover

For the paper’s method, figures, statistical checks and worked BoxWeave examples, see the [offline DuoDiscover field guide](references/duodiscover.md). Reading it does not start a round.

Run **one** bounded search round that may improve or repair BoxWeave without lowering acceptance. Borrow the paper's search discipline; do not install DuoDiscover, `/teamwork`, a standing loop, or a new service. Latency is one family. Correctness, recovery, reliability, maintainability, installed behavior, MCP friction and engineering cost are also in scope.

Use only for the current owner's actual request. A lookup, invocation, quotation, old proposal or recommendation grants no permission. Questions, quotations, status queries and read-only requests stay read-only: report families, last round or evidence, and do not start a round, edit, or open a PR. BDH优化 / BDH optimization is a separate instruction.

For a bare `DuoDiscover` request, complete one round. The owner does not need to name a function, metric or Issue. If every discovered opportunity is inapplicable, report the gap and measured evidence; do not lower the family standards.

`DuoDiscover debug` starts the same one round and also records the process. Start that debug round first so the trace has an identity, then continue the ordinary steps. Record each `round.py` command automatically. After each off-runner discovery step, call `round.py debug-note` with the step name, input and output. Required agent steps are `host_status_or_mcp_unavailable`, `attention_vs_issues_or_mcp_unavailable`, `source_ci_inspection` and `related_skills`. After `finish`, read `round.py debug-report`. The report checks whether the round followed the skill. It is not a product gain. Ordinary `DuoDiscover` does not write this trace. Questions about debug stay read-only. Never put credentials, raw traces or private inputs in a debug note.

## Families, not a closed catalog

The reviewed boundaries live in [families.json](references/families.json). Each family fixes evidence tier, invariants, readonly surfaces and a default budget. The agent discovers the workload, target, allowed paths and evaluator for this round, then **freezes** that contract before any candidate edit. Tests, timers, fixtures and acceptance criteria come from the baseline. A candidate must not change them.

Do not invent a cheaper substitute metric after seeing a candidate. Optional helpers such as the local SQLite ledger read are reusable evaluators, not the default round.

## One round

1. **Find the opportunity.** Run `round.py inventory` first. Confirm the current SHA and read the last handoff. If BoxWeave MCP is connected, read `host_status`, attention and whether the installed commit matches this SHA. Compare attention blockers with the first `box_activity_get` issues page; a page of retained dependencies is not proof that blockers are absent. Inspect current source, recent comparable CI, open PRs, failing tests, regressions and authorized sanitized execution records. Use [diagnostics](../boxweave-diagnostics/SKILL.md) for a live symptom, [verification](../boxweave-verification/SKILL.md) for a failing check, [dev-environment](../boxweave-dev-environment/SKILL.md) when a matching installed candidate is missing, [MCP development](../boxweave-mcp-development/SKILL.md) for contract friction, and [CI optimization](../boxweave-ci-optimization/SKILL.md) only after a CI-cost opportunity is chosen. Those skills supply evidence for this round. They do not replace it, and they do not authorize BDH. Compare user impact, recurrence, expected gain, verification cost, confidence and risk across latency, correctness, recovery and the other families. A live UNKNOWN, a first issues page that hides the attention blocker, or a source path that current `v1` still pays are valid leads. Say why the chosen opportunity won and which ones were rejected. Prefer work that can be repeated in isolation. Separate product latency from test or CI cost. An existing independent PR is evidence that the current baseline may still pay the old cost. It is not a dependency, not a reason to merge that PR, and not a reason to skip the remaining cost. If one family is blocked, continue with a feasible independent opportunity. Do not finish the whole round `UNAVAILABLE` only because installed or AT-AT evidence is missing.
2. **Freeze the true evaluation before any patch.** Record the compared opportunity first: chosen result, reason, rejected leads and feasibility. Then freeze the family, discovered contract, allowed paths and budget. The frozen check is the true evaluation `f`. A `go test` performance check must name the operation metric, unit, required environment and repeats. The evaluator reads that metric from the test log. Whole-command wall time, a skipped test, a missing opt-in variable, an unmatched `-run`, or a compile-only success is not a score. Measure the same snapshot at least twice when the metric is noisy. Reserve the final retest budget.
3. **Search adaptively.** If the true evaluation is cheap or deterministic, measure it directly and label the work ordinary optimization. Use a cheap yardstick only when the true evaluation is expensive, following [DuoDiscover §2](references/duodiscover.md#sec-2) and [Appendix A.1](references/duodiscover.md#sec-a-1): register a hashed yardstick after `f` is frozen, score the same snapshot identity, and keep the fast loop screening only. After each true evaluation, re-check ranking against recorded yardstick scores and recorded true medians. Compare only pairs that the true evaluation can distinguish under Appendix A.1: pooled log-residual σ̂, a 1% floor, and `|fi-fj| > max(2σ̂, 0.01) * mean(fi, fj)`. Mark the yardstick verified only with at least 6 distinguishable states, Kendall τ ≥ 0.5 and a one-sided permutation p < 0.05. Too few samples stay unverified. Drift disables the yardstick; rebuild it or measure the true evaluation directly. Six-state calibration is not required for an ordinary cheap improvement. The N4 1024-row fixture without Create proof is a counterexample, not evidence that the proven path became faster.
4. **Use AT-AT only with compliant traces.** [Netflix AT-AT](https://arxiv.org/abs/2610.34679) is an offline tool update from evaluated traces, not a standing learning loop. Run `round.py atat-inventory` and follow [the AT-AT evaluation path](references/atat-eval.md). If authorized sanitized traces exist, look for repeated calls, wrong tools and argument repair, and separate tool, client and environment causes. Split discovery and hold-out tasks, keep the caller model, prompt and budget fixed, and retest on tasks that were not used to optimize. Preserve task success, result quality and refusal semantics before counting calls, time or tokens. If there are no real samples, finish the family `UNAVAILABLE` and list synthetic or lab-generated examples separately. Never paste raw traces, credentials or private inputs to GitHub. The inventory never returns SUCCESS.
5. **Hand off.** Keep the fast loop in the isolated workspace. Write a compact Git-backed or local handoff: hypothesis, rejected attempts, verified results, stale evidence, retry condition and exact revision. `finish` stores `last-handoff.json`; `round.py handoff` retrieves it. Reuse or open one topic Issue only when a later round still needs the subject. Recheck current source next time; history is not new authority. A confirmed net product gain or repair goes to a separate Draft PR. A local `COMPLETED` record is not that handoff. Do not open an Issue or PR every round, leave a long-lived PR, or trigger CI for every candidate. Without write permission, keep a retrievable local handoff. Do not merge, publish or start the next round.

Zero product change is a valid result. A local faster read, a green unit test, or a skipped check is not success. Performance evidence requires a passing oracle and usable timings on both sides. A failed oracle is recorded as a correctness failure even when timings are absent. A compile error, skip, unmatched test or unrelated failure is harness evidence, not a reproduced defect. Nomination happens only after a qualifying screening verdict. Final confirmation requires that matching nomination and cannot open from noise-only measurement. SQLite `slow-loop` measures a candidate; it does not nominate. `fidelity` is diagnostic and never authorizes promotion. Noise uses Appendix A.1 over repeated measurements of one frozen baseline state, including between-run drift. A metric key or selector must match exactly once. Performance checks also run a frozen workload oracle for the timed path, outside the timed segment. Two samples give a wide upper bound; treat that uncertainty as a limitation, not a win.

## Tools

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py classify --query 'DuoDiscover'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py families
python3 .agents/skills/boxweave-duodiscover/scripts/round.py inventory
python3 .agents/skills/boxweave-duodiscover/scripts/round.py atat-inventory
python3 .agents/skills/boxweave-duodiscover/scripts/round.py handoff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query 'DuoDiscover debug' --baseline "$(git rev-parse HEAD)"
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --baseline "$(git rev-parse HEAD)"
python3 .agents/skills/boxweave-duodiscover/scripts/round.py debug-note --step host_status_or_mcp_unavailable --input '{"mcp":true}' --output '{"commit":"..."}'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py debug-report
python3 .agents/skills/boxweave-duodiscover/scripts/round.py discover --opportunity opportunity.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract contract.json --reason 'why this opportunity'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py inspect-patch --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side candidate --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py register-yardstick --script yardstick.py --target 'hotspot'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py yardstick --side baseline
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side candidate --patch candidate.diff --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py verdict --baseline-json final-baseline.json --candidate-json final-candidate.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py fidelity --pairs pairs.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason 'no net gain' --retry 'when the lab returns'
```

`opportunity.json` records `chosen`, `reason`, at least one rejected `lead`/`why`, and optional `feasibility`. A discovered source problem uses a `frozen-check` contract: freeze the reproducer or existing `go test` against the baseline, list real `oracle_paths`, and keep those files out of `allowed_paths`. A performance `go-test` check also freezes `metric_key`, `metric_unit` (`ms` or `ns`), optional required `env`, and `repeats`. Direct measurement is the default. Register a yardstick only after freeze, and rebuild it after invalidation. Screening may nominate. Only a matched final baseline and final candidate for the nominated diff can authorize `COMPLETED`. The SQLite ledger helper is optional and only after a frozen `sqlite-ledger` contract:

```sh
python3 .agents/skills/boxweave-duodiscover/scripts/round.py select --task native-ledger-proven-create --reason 'source helper is the frozen opportunity'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger
python3 .agents/skills/boxweave-duodiscover/scripts/round.py slow-loop --worktree DIR --patch candidate.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py verdict --baseline-json baseline.json --candidate-json candidate.json
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger --final-retest
```

`start` records a local round under `.tmp/duodiscover/`. A second start of an unfinished round resumes it. A new explicit `DuoDiscover` after a finished round creates a new round identity. Opportunity is recorded before freeze. Contract freeze happens before measurement. Evaluator `direct` is refused because it is not an executable frozen check. A future agent can freeze a previously unseen `frozen-check` without adding a task ID or editing this runner. Screening verdicts may nominate; they cannot SUCCESS. Authoritative helper measurement uses the recorded baseline commit and trusted harness. `compare` is diagnostic only and never SUCCESS. `finish` stores a local handoff with the reason, rejected leads and retry condition. Installed and AT-AT families have no SQLite evaluator. Lookup never starts a round. Dual-loop advantage and AT-AT remain unvalidated until a genuinely expensive task or compliant traces exist. Missing AT-AT traces can be reported in one line.

No ordinary development step, timer, background job or automatic promotion.
