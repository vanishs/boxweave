# Improving DuoDiscover across eight dimensions

Use this page when asked to **improve the method itself**. It is a maintainer work order and an index for future dimension guides. For a product round follow [SKILL.md](../SKILL.md). Reading this page does not start a round, authorize delegation or publish anything. Keep the [paper transcription](duodiscover.md) intact. Identify BoxWeave adaptations explicitly.

## Start from an outcome

For “improve DuoDiscover”, inspect the latest authorized evidence first. If there is no stronger current failure, prioritize D8 and investigate why extra work has failed to change accepted outcomes. For a named dimension, follow its row and any linked guide. An absent guide does not block maintenance. Pick **one** decision to improve, one primary measure and at least one competing risk. If the request only concerns assessment, return the evidence and proposed change without editing.

1. Pin the actual base SHA and read repository instructions, [practice](boxweave-practice.md), relevant [round details](round-details.md), the last matching report and affected code/tests. Check whether the issue survives at HEAD. Record unavailable evidence. Retrieve only relevant, authorized material.
2. Trace one costly miss, false claim, wasted probe or useful intervention from input through decision to verified outcome. Compare with the cheapest credible alternative. Write a falsifiable prediction before editing. State what would make you keep the current behavior.
3. Reproduce on a small fixture with a contrasting case. Keep a different case for validation. If the only evidence is an old score or an already fixed issue, investigate a new failure or return the specific missing observation.
4. Change the smallest responsible layer. Ambiguous instruction → clarify the decision in the skill. Repeated mechanical error → enforce it in the runner with a regression test. Weak example → update practice. Faulty measurement → repair the evaluator and invalidate affected comparisons. Keep detailed material off the routine execution path.
5. Replay the same checks on base and candidate. Challenge a sibling, clean input or shifted workload. Run applicable repository gates. Explain skipped or failed checks. Keep experimental product patches isolated from method edits. Report observed effects separately from predictions about future runs.
6. Save a concise handoff using the template below. Stop when the bounded question has an answer, the evidence is insufficient or the authorized budget is exhausted. A promising follow-up is a new hypothesis. Never silently expand the experiment.

## Dimension register

Stable IDs allow a future guide to replace a row's brief procedure without renumbering other work. The numbers reproduce the early planning assessment around PR #357. Both columns are historical judgments. They are neither current measurements nor targets for agents to maximize. Do not average them. D8 is an external comparison and overlaps the other seven.

| ID and question | Earlier → projected /10 | First investigation | Primary observation and guard |
| --- | --- | --- | --- |
| D1 Autonomous discovery | 6 → 7.5 | Give only a broad user outcome. Trace how the agent selects a consequential issue and tries to disprove it. | Independently reproduced distinct causes per session and time to first reproduction. Audit expected refusals and clean edits. |
| D2 Search and exploration | 5.5 → 7 | Compare ranked leads with a lead outside recent work. Trace two readers of one fact across package boundaries. | Additional confirmed causes from the alternative search per marginal minute. Deduplicate symptoms and charge abandoned probes. |
| D3 Cross-round learning | 7 → 7.5 | Restart on a changed revision with a prior disproof. Compare with an equivalent fresh start without that memory. | Repeated failed work avoided and valid leads recovered after drift. Count stale suppressions and time spent reading history. |
| D4 Acceptance credibility | 8 → 8 | Replay a known faulty diff, a real fix and a no-op. Remove one necessary hunk and check that validation fails. | False successes and missed valid fixes over adjudicated cases. Track inconclusive runs separately and preserve mandatory gates. |
| D5 Execution cost | 6 → 7.5 | Time setup, search, retries, screening, confirmation and review separately. Remove one redundant check experimentally. | Tokens, elapsed time, tool calls and reviewer seconds at matched accepted yield. Watch tail latency and untested risks. |
| D6 Real user problems | 3 → 7 | Compare inventory with and without sanitized, revision-matched signals. Validate a frequent complaint against behavior and expected rejection. | Reproduced user-impacting causes promoted into the budget. Check duplicates, missing data and displacement of rare high-impact failures. |
| D7 Dual-loop optimization | 5.5 → 7 | Inspect one inner attempt that missed. Identify the outer decision to change hypothesis, proof or search direction. Replay with that decision removed. | Recoveries attributable to adaptation under the same total budget. Detect proxy reversals, reset budgets and changed acceptance rules. |
| [D8 Demonstrated advantage over an ordinary agent](advantage.md) | 3 → 3 | Compare fresh independent agents under identical constraints and blind replay. Give the reviewer contract-backed checks and resolve disagreements before counting gains. | Unique accepted causes, discordant pairs, false claims, regressions, time, tokens and review effort. Use the existing paired gate. A visible smoke test is not that comparison. |

## How to choose between competing changes

- **Unsafe or unreliable evidence first.** A green result on an empty workload invalidates a speed claim. Repair D4 before tuning D5 or counting D8 wins. Preserve the failed example.
- **Discovery versus execution.** If neither arm reaches a reproduced defect, inspect ranking and signal quality. If both find it but only one preserves a sibling contract, inspect confirmation. If both succeed, compare the cost of steps that changed no decision.
- **Memory versus adaptation.** A prior rejection should name its scope, revision and retry condition. Try changing the contract or reader. A useful retry on new evidence is different from repeating the same failed candidate. Evaluate a within-round pivot separately from a restart.
- **Evidence of usefulness.** A count of leads, experiments, tests or generated combinations describes activity. To credit an intervention, name a different decision and show the observable result. When several changes land together, attribute the effect to the bundle until an ablation separates them.

For each dimension record evidence as **hypothesis**, **reproduced** (base failure and control), **validated locally** (candidate passes independent replay within stated scope), or **replicated** (fresh cases or sessions support the same conclusion). Mark contradicted or stale claims explicitly. D8 additionally requires its own comparison status. A passing unit test cannot advance that status.

## Handoff for the next maintainer

Copy into the appropriate PR or a dated, sanitized report. Keep sensitive records and undisclosed tasks outside the repository.

~~~text
Base and candidate SHAs / dimension / authority and limits:
Observed failure, affected user outcome and evidence link:
Hypothesis / cheapest alternative / result that would falsify it:
Primary measure and denominator / competing risk / stop condition:
Before → after, exact commands, environment and independent control:
Costs including misses / limitations / unavailable data:
Decision (keep, revert, narrow, unresolved) and why:
Evidence level / D8 status if applicable / contradictions:
Next discriminating check and condition to reopen:
~~~

## Evolve these instructions

Keep this index short enough to choose work without loading every guide. Add a sibling Markdown guide when a dimension has a recurring decision worth specifying. Link its row here and link back. Include scope, required inputs, a concrete failure, controls, procedure, cost limits, acceptance and rejection rules, and a reusable handoff. Prefer links to canonical commands over copies.

When evidence changes, update the applicable decision rule and explain what observation changed it. Record protocol version or commit, effective cohort and old versus new interpretation. Preserve historical reports, including losses. A changed threshold applies only to future sealed cohorts. If prose and executable gates disagree, document the mismatch and resolve it before scoring. Verify navigation, examples and affected tests. Preserve explicit activation, budget limits, independent validation and the separation between method work and product publication.
