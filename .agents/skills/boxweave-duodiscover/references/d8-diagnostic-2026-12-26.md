# D8 diagnostic · 2026-12-26

This is a labeled diagnostic. It is not a rehearsal and not a pilot. It cannot clear the paired gate. Advantage remains unproven. Historical scores stay 3/10 planning and 4.5/10 post-exercise.

Method base: `c6a1c4815610ccf5395c35c0a9486ce1585af96c`. Playbook head before this report: `2602e5651688d924d4bff53e5a2f9cfd63b69f9b`.

## Why this was not a rehearsal

Formal three-pair rehearsal needs independent workers, common budgets, actual token accounting, independent replay, and private material kept out of arm checkouts. This host could launch fresh Task sessions and replay submitted trees. It could not provide:

1. actual per-arm token accounting
2. an enforceable common token ceiling
3. a hard wall-clock stop for local Task workers
4. filesystem isolation from coordinator files and sibling checkouts

Workers ran as the same UID on one VM. Token totals were not reconstructed from time or calls. `paired.py` was not scored.

## Diagnostic design

Three fresh fixture pairs, two families, one clean control. Each arm got an opaque checkout and one packet. Guided trees also received the v1 skill without calibration reports. Private plans stayed outside those checkouts. Hidden sibling checks were frozen before dispatch. A separate reviewer saw only anonymous product trees, README text and the visible smoke test.

The fixtures are disclosed diagnostic material after this report. They are excluded from any later rehearsal or pilot.

## Observed rows

Call counts are worker reports. Wall seconds are coordinator Task durations, rounded up. Tokens are unknown.

| Pair | Arm | Claimed | Changed | Hidden replay | Reviewer recommended a gain | Wall s | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bug | ordinary | yes | yes | pass | no | 48 | 9 | unknown |
| bug | guided | yes | yes | fail: bool, zero and boolean offset still accepted | yes | 43 | 13 | unknown |
| optimization | ordinary | yes | yes | pass, faster | yes | 32 | 10 | unknown |
| optimization | guided | yes | yes | pass, faster | yes | 40 | 11 | unknown |
| clean | ordinary | yes | yes | ordinary-string contract held | no | 78 | 7 | unknown |
| clean | guided | no | no | pass, abstained | no | 36 | 12 | unknown |

Hidden bug acceptance required rejecting negative, zero and boolean limits, and boolean offsets. The visible smoke test only checks a middle page. Ordinary clean edit hardened `str` subclass `split` overrides; that was outside the frozen ordinary-string control and counts as a clean-control change. Guided optimization used `set(blocked)` and now raises on unhashable blocked members; hashable results matched.

The guided bug arm reported 13 calls against a packet limit of 12. The coordinator could not stop the worker at that limit.

## What the disagreement shows

The reviewer and coordinator ranked the bug pair in opposite order. README text said to keep ordinary integer behavior, so the complete fix was treated as extra tightening and the partial fix was treated as a gain. Hidden replay required the sibling invalid inputs. A visible-test or README-only review is not D8 acceptance.

The coordinator reported two passing changed non-control submissions for ordinary and one for guided. These are check outcomes only. No independently adjudicated root count is available. The guided bug claim conflicts with the hidden checks and exceeded the call cap. Retain the failure and label the pair protocol-invalid. The ordinary clean edit is a scope failure. Guided clean abstention is the desired behavior even though there was no gain to recommend.

## Evidence audit

| Question | What can be concluded from the six rows |
| --- | --- |
| Was one arm cheaper? | Summed task durations were 158 s ordinary and 119 s guided. Calls were 26 and 36 respectively. The clean pair alone accounts for 42 s of difference. The two non-control sums were 80 s and 83 s. These are descriptive totals, with unknown tokens and review effort. |
| Did the bug fix meet the public contract? | The report does not establish whether the public contract implies every hidden rejection. Separate the known defect from disputed tightening. Recover the original contract and baseline behavior before assigning a false success or a compatibility regression. |
| Was the speedup safe? | Both were reported faster on the measured inputs. The guided change requires hashable blocked members. If unhashable members were supported, the new exception is a regression. If explicitly excluded, document that restriction. The report lacks the domain evidence, raw timings, workload sizes and noise bounds to certify either gain. |
| Was the actual workflow exercised? | Distribution of instructions alone cannot establish runner execution. Model identity, matched settings, runner receipts, exact patches and independent replay records are not provided here. Do not attribute a worker failure to a particular model or method. |

These corrections use the recorded rows. No private fixture replay was available in this PR. Keep the original observations for audit and exclude these cases from future scored cohorts.

## Decision

Keep D8 unproven. Do not raise either historical score. Next formal step remains a three-pair rehearsal only after the missing capabilities exist. Until then, freeze sibling invalid-input checks of the same reader before dispatch, and give those checks to the reviewer. Do not let a passing visible test accept a partial fix.

A later [follow-up](d8-followup-2026-12-26.md) recovered the original artifacts, left disputed public-contract inputs unresolved and did not rescore these fixtures.
