# DuoDiscover complete source round, 2026-12-24

This records one complete source round on the remediated evaluator, plus the
AT-AT and installed family outcomes that remained unavailable. It is not
installed or release acceptance, not a product gain, and not evidence of
dual-loop or AT-AT success.

## Implementation

- Round baseline: `d760c3a488804d8cacfd5933889b67cc85f961f5`
- Later runner fixes on this branch: a recorded oracle failure without timings
  is `FAIL_CORRECTNESS`, and an `UNAVAILABLE` finish stores a handoff
- Product code: unchanged
- Independent PR #354: not merged and not used

## Host and rejected families

`host_status` reported controller `1.10.0` at
`e598e173a82fe5de802c7e749ef9264ef020e175`. That does not match the
implementation SHA. Host attention still had an `UNKNOWN` operation. Existing
owned Boxes were left untouched.

| Family | Result | Reason |
| --- | --- | --- |
| `mcp-usability` / AT-AT | `UNAVAILABLE` | No authorized evaluated agent trajectories |
| `installed-native` | `UNAVAILABLE` | No matching installed candidate or disposable lab |
| `source-latency` issues walk | `NO_CHANGE` | Direct measurement; no semantics-preserving win |

Discovery timing only, not authoritative round evidence: the optional
proven-create helper took about 25 s wall time including fixture build, with
ledger-read median `457048525` ns. That remains cheap enough for direct
measurement.

## Source round

Round `d31936ca3a45` used family `source-latency`, evaluator `frozen-check`,
oracle `internal/state/activity_p1_stress_test.go`, allowed path
`internal/state/activity_query.go`, metric `TOTAL_MS`, required env
`BOXWEAVE_ACTIVITY_P1_STRESS=1`, and 4 repeats.

Correction: `parse_metric(..., "TOTAL_MS")` took the last match. On a full
successful `TestActivityP1History100kOptIn` log, the last `TOTAL_MS` is
`P1_CONCURRENT_100K_READS=64 TOTAL_MS=...`, not the issues-walk line
`P1_ISSUES_100K_COUNT=... TOTAL_MS=...`. The ~1.3 s samples below are
concurrent mixed-read timings, not issues-walk timings. Earlier independently
extracted issues-walk samples on `b7806aac` remain about 240 ms and 236 ms.

Search mode stayed `direct`. Those concurrent-read samples are about 1.3 s, so
a yardstick was not registered.

| Role | Samples (ms) | Median ns | Correct |
| --- | --- | --- | --- |
| baseline | 1317, 1314, 1310, 1308 | 1312000000 | yes |
| baseline | 1317, 1310, 1318, 1320 | 1317500000 | yes |
| candidate, drop `UNKNOWN` | none | none | oracle failure |
| candidate, unrelated comment | 1334, 1317, 1315, 1307 | 1316000000 | yes |
| final-baseline | 1325, 1325, 1316, 1312 | 1320500000 | yes |

A.1 freeze: `sigma_hat` `0.006114251245313998`, `df` 6. Screening the noop
candidate against the second baseline returned `WITHIN_NOISE`. No candidate
was nominated.

The `UNKNOWN`-drop candidate was recorded as `failure_kind=oracle` with empty
samples. On `d760c3a4`, `verdict` still classified that pair as
`INVALID_EVIDENCE` / unusable timings. The follow-up runner change makes the
same recorded oracle failure `FAIL_CORRECTNESS`. The regression is
`test_failed_oracle_without_timings_is_a_correctness_verdict`.

Outcome: `NO_CHANGE`. Retry only with a semantics-preserving query or index.
Do not drop `UNKNOWN`.

## Checks

- `python3 -m unittest scripts.test_bwdev_duodiscover` PASS, 49 tests, after
  the follow-up runner fixes
- `python3 scripts/check_format.py` PASS

## Limitations

- Dual-loop advantage remains unvalidated. Available source evaluations were
  cheap, so this round used direct measurement.
- AT-AT remains unavailable without authorized evaluated traces.
- Installed `native_network` remains blocked on a matching installed candidate
  and a disposable lab. The outer host was not upgraded.
- The ~1.3 s samples in this record are concurrent-read `TOTAL_MS` values
  from last-match parsing, not issues-walk measurements.
- Those samples are millisecond-quantized source measurements, not
  installed evidence.
- Hosted CI is not claimed from this local record.
- No product PR was opened.
