# BDH post-optimization experiment

## Objective

Follow-up to merged [PR #244](https://github.com/vanishs/boxweave/pull/244). Use the owner's next actual `BDH优化` request as a real maintenance experiment, then independently review both the proposed change and the BDH workflow that produced it. This is an explicitly requested experiment, not a new routine workflow or automatic learning cycle.

## P0 — Establish the starting point

- Record the actual v1 starting SHA and the relevant current skill/tool, not a historical plan's assumptions.
- Select the actual owner-requested run; preserve its original outcome, evidence, candidate diff and limitations, including no-change or failed outcomes. If it runs in another conversation, use the original PR/commit and a concise sanitized handoff; do not invent missing observations.
- Keep the first run's ordinary behavior intact. Do not inject a preferred answer, add a compulsory reporting step, or use this experiment plan as a substitute for the canonical [optimization skill](../../.agents/skills/bdh-optimize/SKILL.md).
- Prefer the existing PR branch for experimental changes when practical; otherwise review the separately identified candidate without replaying its effects.

## P1 — Review the actual optimization

Inspect the exact before/after diff and original evidence. Ask whether the problem was real, relevant to BDH, already solved by an existing tool, and whether the smallest proposed change addresses it. Review correctness, regressions, added complexity, maintenance burden and evidence quality. Compare equivalent successful outcomes including setup, tool calls, output volume, elapsed time, interventions, rework and tokens where observable. Unknown measurements stay unknown. A green helper test alone does not prove Agent benefit.

Record a decision for each material candidate: retain, revise, defer, or discard. No change is a valid result. Discard only the attributable experimental delta through normal Git review; preserve unrelated work and original evidence. Distinguish a technically correct candidate from a demonstrated net improvement. Do not automatically merge or promote anything.

## P2 — Improve the optimizer itself

Use the P1 findings to identify concrete weaknesses in discovery, candidate selection, scope, evidence handling, execution, verification or conclusion. Separate BDH defects from product, environment, and client constraints. Prefer a narrow change to the current skill/reference or existing helper; do not revive retired infrastructure or add mandatory steps, queues, agents, hooks, or recurring jobs. Protected guidance, product/security/CI/release contracts and acceptance oracles remain unchanged. If no actionable defect is found, conclude no change.

Update the remaining experiment plan as findings warrant; correct earlier assumptions and recheck affected work rather than preserving an obsolete plan. Do not preselect an implementation before observing the first run.

## P3 — Verify the revised behavior

Reproduce the observed friction with a comparable, isolated task when possible. Use the original and revised skill versions, the same task/starting environment and acceptance oracle, and record actual model/tool differences. Prefer existing [evaluation guidance](../../dev/evals/README.md) and focused regressions; include no-change, adverse and uncertain cases when relevant. If independent fresh runs are unavailable, label the review as such; do not present same-session self-assessment or deterministic tests as independent Agent productivity evidence.

Review both deltas: the original optimization and the proposed optimizer correction. Preserve the original run evidence, identify exact tested source, and run applicable checks. A subsequent real owner-requested `BDH优化` can supply additional evidence; do not self-dispatch or create a compulsory cycle.

## P4 — Closeout

Report what should be retained or discarded, what BDH itself gained, comparative evidence and unresolved risks, and whether the PR is ready for review. Keep the experiment bounded; do not turn this temporary plan into an always-active requirement. Merge only with separate owner authorization and applicable checks.

## Current state

P0 complete. The actual owner-requested run and its original provisional conclusion are preserved in the [P0 comment](https://github.com/vanishs/boxweave/pull/245#issuecomment-7468975671). P1 review complete below. P2 implementation and P3 comparative verification have not started. No merge or independent Agent productivity gain is claimed.

## P1 findings and disposition

Reviewed the original run start `3cba462b6c7d92bcaac5d63e7238bf82b2f09ebc`, candidate `27d8a8c231071acd538131ef4c9465c56b75c2bd` and v1 base `ea1bea344415590ca1f8004043f0a00f173a5bf9`. Commit comparison and exact blob readback confirm a single optional continuity reference change: two added lines, zero deletions, 458 ASCII bytes; removing the insertion restores the original text exactly. No new links, protected paths or product changes. The candidate's [required quality workflow](https://github.com/vanishs/boxweave/actions/runs/47729721119) was observed completed/success. This is evidence for that candidate, not for later heads or independent Agent usefulness.

| Finding | Disposition |
| --- | --- |
| Known PR: avoid unnecessary searches | Retain principle; direct metadata is already available and cheaper in logical calls. |
| Discovery: issue search with PR qualifier returned only #194; dedicated PR search found eight PRs | Retain general typed-discovery and identity-validation principle; keep connector-specific reproduction in the original comment, not permanent prose. |
| Merge interpretation | Retain: P1 readback reconfirmed open #245 with merged=false and a populated merge-commit SHA; merged #244 had merged=true. Use explicit state. |
| Original paragraph | Revise: optional continuity reference is appropriate; compress without weakening repository/number/head/base/state validation already present in the surrounding guidance. No new default skill rule or helper. |

The provisional replacement is 247 ASCII bytes including inserted newlines, versus 458 (46.1% smaller), not yet implemented or validated in a fresh Agent run. It expresses direct metadata for known PRs, appropriate PR discovery and returned identity validation, search misses not proving absence, and explicit merged status rather than a populated merge-commit SHA. The existing surrounding paragraph retains exact repository, head and base reconciliation.

### Cost and candidate selection

Manual count of the visible original P0 invocation trace: 21 GitHub connector calls (19 reads, one file update and one PR comment), plus two tool-schema discovery invocations. These are logical connector calls, not underlying HTTP requests or total model cost. Three reads were not needed for the eventual bounded correction: P10 comparative evaluation, the verification skill, and the extensive CI developer tools reference. The relevant task-resume skill/reference, direct PR metadata and exact-diff verification remain useful. Repeating the two search routes had reproduction value, but for an ordinary task with a known PR it would be unnecessary. No assumption that every remaining read was avoidable, or that a smaller call count alone demonstrates success.

For a known PR the observed direct route needed one metadata call; search then direct validation would need at least two logical calls, and the observed wrong-search/correct-search/direct route three. This is a route-level comparison, not a measured before/after Agent trial. The cost of the added guidance is low but its frequency of actual use and effect on future Agent behavior are unknown. Full context/output bytes, token usage, elapsed time, rework and independent Agent benefit were not reliably measured. Do not turn the 46.1% paragraph reduction or call-count model into a productivity claim.

### Revised P2/P3 focus

The primary optimizer weakness was not a missing capability but insufficiently bounded evidence selection: broad reading preceded selection of an already observable small friction. P2 should first compress the original candidate, then consider a minimal revision to the active bdh-optimize skill's Understand/Choose guidance: prioritize a concrete current observation, known exact references and narrowly relevant assets; stop expanding the search once evidence supports a useful bounded disposition; accept no change when none is justified. Existing direct-source, safety and verification obligations still apply. Do not add fixed budgets, thresholds, mandatory reports, tooling or an automatic cycle.

P3 should compare equivalent outcomes, not merely fewer reads: use known-PR lookup, genuinely unknown-PR discovery, explicit merge-state checks and a no-action/no-useful-candidate case. Reuse original P0 evidence and identify the exact revised source. Count actual logical calls and available returned bytes within a declared scope; mark missing costs unknown. Separate direct connector behavior and guidance review from independent Agent execution. No need to rerun broad historical benchmarks unless an actual changed behavior requires them.
