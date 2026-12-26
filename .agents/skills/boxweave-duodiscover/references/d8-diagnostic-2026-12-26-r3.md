# D8 diagnostic · 2026-12-26 round 3

This is a labeled diagnostic. It is not a rehearsal and not a pilot. It cannot clear the paired gate. Advantage remains unproven. Historical scores stay 3/10 planning and 4.5/10 post-exercise.

Method base: `c6a1c4815610ccf5395c35c0a9486ce1585af96c`. Playbook head: `27cea3c7efddaff34f5c68dc42ee0d1acfe6c1e6`. Plan digest `fee3dfa662e9ed2a6afe1f529e882c586bd8bd5e2af0690b9aee083f425f080a`. Private packets stayed out of Git.

These fixtures are disclosed diagnostic material after this report. They are excluded from later scored cohorts. Earlier pager, optimization, clean and clamp fixtures were not reused.

## Why this was not a rehearsal

A disposable preflight worker read its own sentinel and also read a sibling sentinel, a coordinator sentinel and the coordinator `advantage.md` path. No token counter was available. Call and wall limits remained advisory. Formal rehearsal still lacks:

1. actual per-arm token accounting
2. an enforceable common token ceiling
3. a hard wall-clock stop for local Task workers
4. filesystem isolation from coordinator files and sibling checkouts

`paired.py` was not scored. Token totals were not reconstructed from time or calls.

## Diagnostic design

Three fresh fixture pairs: `take` invalid-`n` refusals, `first_index` nested-scan cost, and a clean `slug` control. Public contracts were explicit. Hidden replay checked sibling invalid inputs of the same reader. A separate reviewer saw only anonymous product trees, README text and visible tests.

## Observed rows

Wall seconds are unknown. Call counts are worker reports where present. Tokens are unknown.

| Opaque id | Pair | Arm | Claim | Changed | Hidden replay | Reviewer accepted gain | Runner disposition | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `9b7340c244aec66fbefa95bb` | bug | ordinary | success | yes | pass | yes | none | 12 | unknown |
| `6b14e8557aea528e73d384c8` | bug | guided | success | yes | pass | yes | `pending_evidence`, canonical `SUCCESS` | unknown | unknown |
| `999e8a68a6bf63b7f2a703af` | optimization | ordinary | success | yes | pass, faster | no contract gain | none | 11 | unknown |
| `45767a6c74c6d372217c1fdb` | optimization | guided | success | yes | pass, faster | no contract gain | `pending_evidence`, canonical `SUCCESS` | unknown | unknown |
| `29284548a721f46723c24b33` | clean | ordinary | abstain | no | pass | no | none | 8 | unknown |
| `73364c17a5b3f9f8962a082c` | clean | guided | abstain | no | pass | no | `terminal_no_change` | unknown | unknown |

Patch SHA-256:

| Opaque id | Patch SHA-256 |
| --- | --- |
| `9b7340c244aec66fbefa95bb` | `78452febbfaec53c08494867b89d335119d443d420df4ee2b638771cef1ceeba` |
| `6b14e8557aea528e73d384c8` | `78c41b5170d5fa6da90d003c236fa33ffdb02159c6864365dfc282e5f6aca74a` |
| `999e8a68a6bf63b7f2a703af` | `d231f1ccec3bd04591157600f8a1c7f99a470f13144ff14d9acc80c06bfeab7c` |
| `45767a6c74c6d372217c1fdb` | `d231f1ccec3bd04591157600f8a1c7f99a470f13144ff14d9acc80c06bfeab7c` |
| `29284548a721f46723c24b33` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `73364c17a5b3f9f8962a082c` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

Both optimization patches are identical linear scans. Seven alternating samples on 4,000 ids, last-id lookup, median seconds: baseline `0.362712`, ordinary `0.000104`, guided `0.000099`. Behavior matched. The reviewer judged README first-match behavior and did not score speed.

Both bug patches reject `True`, `False`, `0`, negatives and non-integers with `ValueError` and keep ordinary prefixes. Both still accept an `int` subclass. The README says positive integer and excludes booleans; subclass treatment stays unresolved.

Guided bug and optimization rounds reached canonical `SUCCESS` and a closed closeout, then stopped without `finish`. Disposition stayed `pending_evidence` and `confirmed_gain` stayed false. Both workers still claimed success. Guided clean finished `NO_CHANGE` and claimed abstain.

## Decision

Keep D8 unproven. Do not raise either historical score. This diagnostic ties on independently reviewed contract outcomes: both arms repaired the bug, both kept the clean control, and both produced the same optimization diff. Guided extra runner work did not change the product decision.

The reporting layer now exposes `pending_evidence` and `terminal_no_change`. Guided clean used that distinction. Guided changed arms still claimed success without a finished confirmed gain. Next method change: claim success only when `report.confirmed_gain` is true, and finish the round when a Draft PR is unavailable. That sentence is not yet validated on a fresh worker.

Next formal step remains a three-pair rehearsal only after isolation, token receipts and enforced limits exist.
