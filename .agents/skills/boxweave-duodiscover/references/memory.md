# D3 · Reuse evidence across rounds

[Dimension register](improvement.md) · [Recheck rules](round-details.md#distinguish-a-new-repair-from-a-recheck)

Use for a repeated failure, repeated delivery or a promising lead suppressed by stale memory. Collect the active key and baseline, previous terminal receipt, inspected file identities, exact disproof and prior product PR when available. A live round and a new round have different recovery rules.

## Decide whether to reopen

Use `recent_lessons[].scope_selector` and the `scope_remaining_sample` (first three IDs, truncated reasons) to follow unresolved work across renamed opportunities. Read the pinned handoff’s full `scope_remaining` before planning. A selector match prompts review. A shared selector alone does not establish an identical cause. A different selector alone cannot justify another win. Reproduce a deferred member on the current baseline before changing its disposition.

1. Inspect status first. Resume a live round within its original budget. Bare handoff can describe a different round. Use the pinned terminal handoff for conclusions. If history is missing, use a sanitized PR summary or current evidence. Keep private records local.
2. Compare the old assumption with the new tree. Check the caller, contract, dependencies and input distribution even when the implementation blob is unchanged. A changed caller can invalidate a passing result. Removed paths require locating the replacement. An unreadable history entry cannot establish coverage.
3. Check delivery separately. Compare the nominated diff, integration state and pinned source. A pending PR can explain a red baseline. Preserve that failure. A matching digest means repeated patch evidence. Changed bytes alone do not establish a new cause.
4. If the topic is closed and unchanged, record it as covered or skipped and inspect another surface. To reselect it, remeasure the remaining cost. Recorded mode also requires `revisit_reason` for the last confirmed closed topic. A remaining disagreement on the same fact follows closure rules. Never use a rename to evade them.

## Run a restart challenge

Hold the second checkout and budget fixed. Compare a fresh start with a start carrying only the same arm's previous disproof. First keep all preconditions stable. Then change one reader while preserving the producer. Include a control where the old condition still holds. For example, a previously optional output may become required only for a new caller. A useful policy avoids repeating the first probe and reopens the second.

Measure repeated work avoided, valid leads wrongly suppressed, reread time and rechecks per distinct delivered diff. Charge history lookup. Reject savings that hide a failing reader or depend on seeing another arm's answer. Stop reading after the latest relevant evidence and its invalidation condition are known.

## Handoff

Record fact, revision, checked paths, prior decision, changed precondition, cheapest retry and remaining uncertainty. Give [D2](exploration.md) an independent path or [D4](acceptance.md) the new reproducer. Give [D5](cost.md) the actual restart cost. A historical pass never supplies the current final pair.

## Reuse an inspection during a variant scan

`round.py variants IDENTIFIER` links a matched path to the newest applicable local handoff among up to 20 identity-matched lessons (at most 60 recent records examined). It checks the round key against the filename and the handoff baseline against the record. Record eligible inspected files with `finish --checked PATH`. No match means unknown, including on a fresh checkout or a method script outside the product inspection scope.

Read the reason and retry together. The outcome belongs to the whole round. An unchanged file can have a changed caller, input, build or dependency. Reuse a disproof only after checking its exact conditions against the current observation. If they hold, spend the next probe on another reader. If source differs, a symptom changed or the old attempt was blocked, reproduce before deciding. Never suppress an unresolved sibling or count an old check as a fresh pass.
