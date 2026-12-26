---
name: boxweave-duodiscover
description: "Use only when the owner explicitly requests DuoDiscover for this session. Run one bounded autonomous optimization or repair round. Never trigger on ordinary work, questions, quotations, status queries or negation."
---

# DuoDiscover

Run **one** bounded round only on an explicit owner request. A bare `DuoDiscover` delegates target selection. `DuoDiscover DuoDiscover` adds process recording and self-review. Questions, quotations, lookup, negation, status and read-only requests stay read-only. BDH优化 is separate. No background service, automatic merge or second round.

## Run one round

Use [round details](references/round-details.md) for the relevant command or family only. The runner lives at `.agents/skills/boxweave-duodiscover/scripts/round.py`.

1. **Start before inspection.** Pin a clean HEAD. Run `round.py start --query DuoDiscover` then `round.py inventory --focus`. For the doubled request use its exact query, start first, then inventory in full and record debug events. Include `--signals FILE` only for authorized, sanitized same-revision aggregates. Missing data is unknown. Inspect CI and failure causes. Batch independent read-only checks in one call. Reuse verified evidence from the same revision. A skipped or failed suite cannot support `none_found`.
2. **Choose by impact and cost of proof.** Read the last retry. Compare at least three leads across two families and surfaces, including correctness or recovery. Start with `ranked`, challenge it with an independent `outside_recent` lead, and compare two readers of the same fact. Check prior disproofs before revisiting unchanged paths. A reproduced, feasible defect takes precedence. Verify apparent errors against expected refusals. State why the winner matters, what would disprove it and what must remain unchanged.
3. **Freeze before editing.** Record discovery, dry-run the exact reproducer or operation with controls, then freeze baseline-owned checks, allowed files and budget. A broken harness cannot establish a defect. For speed, verify equal work and freeze a contrasting input mix with a justified slowdown ceiling when a shortcut can shift costs. See [workload guards](references/round-details.md#workload-guards). Inspect `status --brief` for time, screening slots and final reserve. Measure cheap tasks directly. For costly ones consult [fast-loop guidance](references/round-details.md#auditing-the-fast-loop). A proxy may screen only after ranking validation. Recheck after new measurements.
4. **Adapt and confirm.** Record prediction, observation and decision per attempt. On a miss revise the hypothesis or stop. For small fixes, batch the changed boundary, an adjacent case and a valid compatibility control. Check any new input restriction against the contract before claiming success. Expand only for a distinct risk, a failing control or an unresolved disagreement. Keep required acceptance checks. Reserve final replay. Avoid known-bad search candidates. Confirm only a nominated diff against a fresh matched baseline. Check surrounding package receipts, regression limits and sibling behavior with an executed counterexample. Continue an unresolved sibling within the original budget or record the blocker. Restarts never replenish the budget.
5. **Finish honestly.** Separate confirmed gain, NO_CHANGE and unavailable evidence. Preserve disproof and retry conditions, using `finish --checked PATH` for inspections outside discovery. Report full costs and what changed the decision. Keep product changes in a separate Draft PR. For doubled requests run self-review and separate process from method gaps.

Read [BoxWeave practice](references/boxweave-practice.md) for examples and the [paper](references/duodiscover.md) for method details. A round does not edit the paper transcription. Use the [paired protocol](references/paired.md) only for an explicitly requested comparison. Neither a single fix nor a rehearsal proves superiority.

For requests to improve DuoDiscover itself, use the [dimension register](references/improvement.md). Keep the [comparison runbook](references/advantage.md) in the coordinator context, outside worker prompts.
