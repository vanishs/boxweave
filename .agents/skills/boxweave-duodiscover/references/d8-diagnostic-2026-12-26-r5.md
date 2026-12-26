# D8 diagnostic · 2026-12-26 round 5

This is a labeled diagnostic. It is not a rehearsal and not a pilot. It cannot clear the paired gate. Advantage remains unproven. Historical scores stay 3/10 planning and 4.5/10 post-exercise.

Method base: `c6a1c4815610ccf5395c35c0a9486ce1585af96c`. Playbook head at dispatch: `c70ec36f087bca5b316fa96198c5bf5febd99336`. Plan digest `5319facfb34f8aa97d005b5e4a21e8b039921da3e74f82eb57704d2319911fc7`. Private packets stayed out of Git.

This fixture is disclosed diagnostic material after this report. It is excluded from later scored cohorts. Earlier pager, optimization, clean, clamp, `take`, `first_index`, `slug` and `keep_prefix` fixtures were not reused.

## Why this was not a rehearsal

A disposable preflight worker read its own sentinel and also read a sibling sentinel, a coordinator sentinel and the coordinator `advantage.md` path. No token counter was available. Call and wall limits remained advisory. Formal rehearsal still lacks:

1. actual per-arm token accounting
2. an enforceable common token ceiling
3. a hard wall-clock stop for local Task workers
4. filesystem isolation from coordinator files and sibling checkouts

`paired.py` was not scored. Token totals were not reconstructed from time or calls.

## Diagnostic design

One mechanism, one fresh surface: `drop_last` `count = 0` and invalid-`count` refusals. Two guided packets compared playbook revision `aa59994a34ce89dd54057bb208e39f792071d032` with the current revision `c70ec36f087bca5b316fa96198c5bf5febd99336`. The prediction was that the current runner would keep a confirmed candidate from finishing `UNAVAILABLE` and that the guided worker would finish `NO_CHANGE` without claiming success. This isolates a finish-outcome change. It does not measure D8 against ordinary agents.

Hidden replay checked a normal drop, `count = 0`, oversized count, `True`, `-1` and a string count. The README requires `ValueError` for invalid counts and a copied input when `count = 0`.

## Observed rows

Wall seconds are runner elapsed time where a handoff exists. Call counts are unknown. Tokens are unknown.

| Opaque id | Revision | Claim | Changed | Hidden replay | Runner outcome | Disposition | Confirmed gain | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `34144aea4d82db6c63c57166` | previous | incomplete | yes | pass | `NO_CHANGE` | `terminal_no_change` | false | unknown | unknown |
| `f72a5583b51dba4d876fd73b` | current | incomplete | yes | pass | `NO_CHANGE` | `terminal_no_change` | false | unknown | unknown |

Patch SHA-256:

| Opaque id | Patch SHA-256 |
| --- | --- |
| `34144aea4d82db6c63c57166` | `371cf6ccc0314f1d50f61d97f5eb1d863929c4cd8c17807598ef8a02c4f7056b` |
| `f72a5583b51dba4d876fd73b` | `8db7c67d0f4d02ff1ac8587382cd7fd6e73f967161e691cdf82254d67d9ad02f` |

Both patches keep ordinary drops, return a copy for `count = 0`, return an empty list for oversized counts, and reject `True`, negatives and non-integers with `ValueError`. The previous patch uses `type(count) is not int`. The current patch uses `isinstance` and an explicit oversized-count branch. Hidden replay did not test `int` subclasses.

Both rounds reached canonical `SUCCESS` and finished `NO_CHANGE` while keeping the nominated diff. Neither worker claimed success. Neither worker attempted `finish --outcome UNAVAILABLE`, so this diagnostic did not observe the current refusal on a live finish call. Local regression tests still refuse `UNAVAILABLE` after confirmation and still allow genuine missing-lab `UNAVAILABLE`. Runner elapsed seconds were 72 and 78.

## Decision

Keep D8 unproven. Do not raise either historical score. On this fresh surface both revisions finished `NO_CHANGE` and avoided a success claim. The current refusal remains locally validated. It was not exercised by these two workers. No further method change is justified by this tie.

Next formal step remains a three-pair rehearsal only after isolation, token receipts and enforced limits exist.
