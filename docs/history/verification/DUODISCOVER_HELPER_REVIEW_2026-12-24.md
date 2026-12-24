# DuoDiscover helper review re-run, 2026-12-24

This records the helper repair requested on PR #357. It is not installed or release acceptance.

## Commands

```sh
python3 -m unittest scripts.test_bwdev_duodiscover
export DUODISCOVER_STATE_DIR=/tmp/dd-e2e-round
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline 785ea3a898c673e0a631523a620255ed33efb79d
python3 .agents/skills/boxweave-duodiscover/scripts/round.py select --baseline 785ea3a898c673e0a631523a620255ed33efb79d --task native-ledger-proven-create --reason 'only locally repeatable catalog task'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger --baseline 785ea3a898c673e0a631523a620255ed33efb79d --repeats 2 --check-name-tamper
python3 .agents/skills/boxweave-duodiscover/scripts/round.py slow-loop --baseline 785ea3a898c673e0a631523a620255ed33efb79d --record-baseline 785ea3a898c673e0a631523a620255ed33efb79d --worktree /tmp/dd-e2e/wt-skip --patch /tmp/dd-e2e/skip-proof.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py slow-loop --baseline 785ea3a898c673e0a631523a620255ed33efb79d --record-baseline 785ea3a898c673e0a631523a620255ed33efb79d --worktree /tmp/dd-e2e/wt-noop --patch /tmp/dd-e2e/noop.diff
python3 .agents/skills/boxweave-duodiscover/scripts/round.py measure-ledger --baseline 785ea3a898c673e0a631523a620255ed33efb79d --repeats 2 --check-name-tamper --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --baseline 785ea3a898c673e0a631523a620255ed33efb79d --outcome NO_CHANGE --reason 'noop within noise; no product patch'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline 785ea3a898c673e0a631523a620255ed33efb79d
```

The slow-loop patches were local review fixtures, not repository product changes.

## Results

- Entry: discussion did not start a round. After `finish`, a second `start` returned `DEDUPED`.
- Noise: two 1024-box proven Create reads, medians 498.3 ms and 477.2 ms. Semantic digest matched across builds after excluding generated OriginalIDs.
- Rejected control: skip-original-proof failed `internal/state` tamper tests. Slow loop status `FAIL_CORRECTNESS`.
- Comment-only candidate: tests and tamper passed. Median 463.3 ms, inside the measured noise band. No product gain was claimed.
- Final baseline retest: median 458.7 ms.
- True evaluations used: 5 of 8, with the final-retest reserve available.
- Product: no product change landed. Dual-loop superiority remains unproven. Direct measurement was used because one true read is cheap.

## Limitations

- Local SQLite evidence only.
- Installed `native_network` and AT-AT remain unavailable without a dedicated lab or compliant traces.
- The first-round yardstick claim stays unverified; see the correction in `DUODISCOVER_FIRST_ROUND_2026-12-24.md`.
