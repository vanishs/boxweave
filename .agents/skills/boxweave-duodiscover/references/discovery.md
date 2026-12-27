# D1 · Choose a consequential problem

[Dimension register](improvement.md) · [Discovery contract](round-details.md#one-round)

Use when the agent can explain what it edited but cannot explain why that problem deserved this round. Work from a broad user outcome, a pinned revision, the available survey, the last retry condition and a known-good behavior. Keep answers to evaluation tasks private.

## Decide what is wrong

For recurring reference edits, start with a caller decision and establish harm before counting omissions. A generated field reference can already satisfy the need. If a shared explanation is sufficient, prefer it. If no incorrect action or interpretation reproduces, move to another lead.

1. Describe the affected caller, input, expected result, observed result and consequence. Distinguish a misleading description from a wrong implementation. A documented optional field may legitimately be absent. A refused operation may protect ownership. Identify the authority for the expectation before proposing a change.
2. Inspect source tests, available CI and recent changes. Compare two readers of the same fact, such as the value written at completion and the value returned by a later read. State which differences the contract permits. Check whether the failing revision matches the checkout.
3. Compare at least three leads across at least two families and two surfaces. Include correctness or recovery and an independent challenger from [D2](exploration.md). Use [D6](signals.md) for observed impact and [D3](memory.md) for past disproofs. Favor a reproduced feasible defect. Among comparable leads prefer greater harm avoided, then cheaper decisive evidence. Record a specific rejection reason for each alternative.
4. Before freezing, apply the same rule to adjacent cases. If a repeated documentation omission suggests a family, enumerate the bounded population, mark examined, exempt and unknown cases, and compare the implementation too. State the exact population the claim covers. Never claim all remaining omissions are fixed on the strength of a sample.

## Verify the changed decision

Start with the changed symbol, even when the file name suggests another feature. If a ranked row has a `decision_probe`, inspect its caller at the reported line and read both branches. Identify the input that should change the decision and one neighboring input that must not. Trace the result to a visible refusal, returned state, persisted effect or retry. Check authority in the contract and compare another reader. Record the actual symbol, caller and observations in the existing lead reason. If the hint points to an unrelated name, a deliberate refusal or a covered branch, say why and move on.

For example, a change in a resource identity predicate can change whether recovery accepts a legitimate rename. Compare the original and current names against an unrelated name. A successful existing regression test shows only that its particular cases pass. A deliberately broken variant caught by that test validates the probe alone. Never report that variant as a product defect.

## After a disproof

Before freeze, distinguish a passed counterexample from a blocked observation. A skipped test, unavailable service or different revision cannot clear a lead. Preserve the observed result and the condition that would reopen it.

If time remains for a decisive probe **and** final confirmation, use one of the already planned comparisons on `after_disproof`. Prefer an unresolved wrong result or changed behavior over directory variety. Check that the new comparison can fail even when the first passes. If it relies on the same helper and assumption, use the best independent catalog entry instead. For example, after a response field proves correct, test whether a consumer chooses the right recovery action on a partial result. Compare a complete response as a control.

Record the observation and control in existing discovery evidence. If stopping, give the specific reason and retry condition. Keep a justified `NO_CHANGE` when the next probe is redundant, unaffordable or also passes. Never reopen a frozen task to change objectives. Compare distinct reproduced causes, false alarms and probe cost at equal budget. An extra directory alone earns no discovery credit.

## Challenge the selection

On one pinned input compare the old and proposed choice using equal search time. Withhold the expected cause from a fresh worker if equipped. Replay the user's symptom, a valid contrasting input and one case that should still be rejected. In a documentation case change one field in the wrong tool section as a negative control. The check should still fail for the intended section.

Count distinct reproduced causes per session, time to first reproduction and unsupported changes. Retain losses. A more diverse list alone establishes visibility only. Stop broadening when another probe cannot change the choice or would consume confirmation capacity. A skipped suite cannot support `none_found`. Use `blocked` when a prerequisite is absent and describe what would unlock it.

## Handoff

Put the chosen fact, family, surfaces, rejected alternatives, compared readers, evidence and feasibility into the existing opportunity. Give [D4](acceptance.md) a failing input and protected behavior. Pass uncertain impact to D6 and unopened variants to the retry note. Reopen selection when a changed input disproves the ordering.
