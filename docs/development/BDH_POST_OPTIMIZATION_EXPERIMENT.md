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

Planning only. The owner has not yet initiated the experiment run in this PR. No optimization candidate, observed productivity gain, runtime change, test execution, or merge is claimed.
