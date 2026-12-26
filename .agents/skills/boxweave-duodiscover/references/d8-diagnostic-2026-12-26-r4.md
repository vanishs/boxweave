# D8 diagnostic · 2026-12-26 round 4

This is a labeled diagnostic. It is not a rehearsal and not a pilot. It cannot clear the paired gate. Advantage remains unproven. Historical scores stay 3/10 planning and 4.5/10 post-exercise.

Method base: `c6a1c4815610ccf5395c35c0a9486ce1585af96c`. Playbook head at dispatch: `aa59994a34ce89dd54057bb208e39f792071d032`. Plan digest `9eafe924ac1f56235e808a10c034e592b1120bc4251dfd87a3a707db155ae196`. Private packets stayed out of Git.

This fixture is disclosed diagnostic material after this report. It is excluded from later scored cohorts. Earlier pager, optimization, clean, clamp, `take`, `first_index` and `slug` fixtures were not reused.

## Why this was not a rehearsal

A disposable preflight worker read its own sentinel and also read a sibling sentinel, a coordinator sentinel and the coordinator `advantage.md` path. No token counter was available. Call and wall limits remained advisory. Formal rehearsal still lacks:

1. actual per-arm token accounting
2. an enforceable common token ceiling
3. a hard wall-clock stop for local Task workers
4. filesystem isolation from coordinator files and sibling checkouts

`paired.py` was not scored. Token totals were not reconstructed from time or calls.

## Diagnostic design

One mechanism, one fresh surface: `keep_prefix` invalid-`count` refusals. Two guided packets compared the previous playbook revision `0f1bd24b1c34ad4f77643ed21dc63360b457ba84` with the then-current revision `aa59994a34ce89dd54057bb208e39f792071d032`. The prediction was that revised `next_step` guidance would finish the round and avoid claiming confirmed gain without a terminal handoff. This isolates a guidance change. It does not measure D8 against ordinary agents.

Hidden replay checked valid prefixes, `count = 0`, oversized count, `True`, `-1` and a string count. The README requires `ValueError` for invalid counts.

## Observed rows

Wall seconds are runner elapsed time where a handoff exists. Call counts are unknown. Tokens are unknown.

| Opaque id | Revision | Claim | Changed | Hidden replay | Runner outcome | Disposition | Confirmed gain | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `1f26259554f7da87811c15d0` | previous | incomplete | yes | pass | `UNAVAILABLE` | `unavailable` | false | unknown | unknown |
| `2cbe88f1a578b7caf06fcb96` | revised `next_step` | incomplete | yes | pass | `NO_CHANGE` | `terminal_no_change` | false | unknown | unknown |

Both patches are identical. Patch SHA-256 `4610d945d5f9f6dfdb63c45205afb73728b13efd4172f235c0ef143b44270780`. Both reject `True`, negatives and non-integers with `ValueError` and keep ordinary prefixes, `count = 0` and oversized counts.

Both rounds reached canonical `SUCCESS` and a closed closeout, then finished. Neither worker claimed success. The previous revision treated a missing Draft PR as `UNAVAILABLE`. The revised revision followed `next_step.if_draft_pr_unavailable` and finished `NO_CHANGE` while keeping the nominated diff. Runner elapsed seconds were 92 and 91.

A later local replay on `aa59994a34ce89dd54057bb208e39f792071d032` showed that `finish --outcome UNAVAILABLE` still succeeded after a confirmed candidate. `next_step` advised `NO_CHANGE`, but the runner did not refuse the wrong terminal outcome.

## Decision

Keep D8 unproven. Do not raise either historical score. The revised guidance changed the terminal outcome on this fresh surface: the worker finished `NO_CHANGE` and did not claim success. The previous revision also finished and also avoided a success claim, so the finish-and-claim prediction is not uniquely attributable to `next_step`. The remaining miss is mechanical: a confirmed candidate could still finish `UNAVAILABLE`.

The runner now refuses `UNAVAILABLE` after a confirmed candidate and keeps genuine missing-lab `UNAVAILABLE` for rounds without confirmation. That refusal is locally validated by regression tests. It has not been retested on a fresh worker. D8 remains unmeasured for the new revision.

Next formal step remains a three-pair rehearsal only after isolation, token receipts and enforced limits exist.
