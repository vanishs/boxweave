# DuoDiscover unfiltered-issues round, 2026-12-24

This records the decision-boundary repair after `08c035a5` and one fresh bare
`DuoDiscover` round. It is not installed or release acceptance, not a product
gain, and not evidence of dual-loop or AT-AT success.

## Implementation

- Decision-boundary SHA: `6fedd4dba0104815e3e52d9e233238a8719f5c20`
- Product code: unchanged
- Independent PR #354: not merged and not used
- Replay fixtures: `.agents/skills/boxweave-duodiscover/references/pilots/unfiltered-issues/`
- Candidate: add `INDEXED BY operations_state_time` to the unresolved-operations branch in `internal/state/activity_query.go`

## Metric correction

`parse_metric(..., "TOTAL_MS")` previously took the last match. On a full
successful `TestActivityP1History100kOptIn` log, lines 96 and 172 both emit
`TOTAL_MS`. The last match is `P1_CONCURRENT_100K_READS=64 TOTAL_MS=...`.
The `d760c3a4` / complete-round ~1.3 s samples are concurrent mixed-read
timings, not issues-walk timings. Earlier independently extracted issues-walk
samples on `b7806aac` remain about 240 ms and 236 ms.

The runner now rejects zero or multiple metric matches. A frozen selector must
name the intended record.

## Decision-boundary changes

- Performance checks freeze a workload oracle for the timed path. Timing and
  the independent correctness comparison stay separate.
- Compile errors, skips, unmatched tests and unrelated failures are harness
  evidence. A correctness nomination needs the intended failing check.
- Appendix A.1 noise pools repeated measurements of one frozen baseline state,
  including between-run drift. Identical batches `[100,100]` and `[200,200]`
  no longer estimate zero noise.
- `open-retest` requires `SCREEN` and a nominated diff.

`python3 -m unittest scripts.test_bwdev_duodiscover` PASS, 55 tests.

## Fresh bare round

Installed lab controller `1.10.0` at `e598e173` does not match `6fedd4db`.
ATAT inventory returned `UNAVAILABLE`.

Discovery timings on `6fedd4db`, not frozen-round evidence:

| Lead | Observation | Decision |
| --- | --- | --- |
| Concurrent mixed reads, 64 calls | 1335 ms and 1328 ms | Not chosen; mixed work |
| Issues walk with WorkRef | 233 ms and 234 ms, 4 pages | Different filtered work |
| Overview 2000-result walk | 21 ms and 22 ms | Cheaper, different work |
| C8 50k first page | median 38.0 ms | Cheaper, different work |
| Isolated overview, 64 calls | 127 ms at 1 worker, 123 ms at 8 workers | Not the slow path |
| Isolated unfiltered issues, 64 calls | 1226 ms at 1 worker, 1222 ms at 8 workers | Chosen |
| Drop UNKNOWN | hides unresolved operations | Negative control only |
| Raise `MaxOpenConns` | 1 vs 8 workers took the same issues time | Wait cost unproven |

The chosen opportunity is unfiltered issues reads. Equivalent work is 64
unfiltered `ReadActivity` issues calls. Those calls are the MCP `issues` view.
They are not host attention. `host_status.attention` and Doctor both read
`BlockersOnly` issues and skip retained address-fence and peer dependencies.
The recoverable cost is the unfiltered issues query itself, not an 8-worker
wait. A query-only change in `activity_query.go` is feasible. `store.go`
stayed out of the allowlist.

Correction after live inspection on controller `1.10.0` at `e598e173`:
`host_status.attention` showed the `pr348-feat-l2` UNKNOWN
`a2d11f97f844a86921699e1e36b9f0b2`. The first unfiltered issues page of 20
items was retained dependencies. The same UNKNOWN appeared on the second
page because issues order by `at_ns ASC` and peer rows use `at_ns=0`. That
is a current usability lead. It is not installed evidence for this skill
SHA, and it is not a reason to drop UNKNOWN or to treat the unfiltered
1.2 s source fixture as host-attention cost.

## Frozen evaluation

- Workload: 64 unfiltered issues reads after a 20k seed
- Metric: unique `DD_UNFILTERED_ISSUES_64_MS`
- Workload oracle: stable IDs, order, UNKNOWN visibility, pagination, isolation
- Check digest: `b3be99de6173f5e6adb7e1c0eb334910d5b21151176de68a7c5967847b9276bd`
- Workload oracle digest: `57fb175e47cbf5c243d728a97204ea4500eefb2e61f0c462b51469124835b893`

| Role | Timed sample | Evaluate wall |
| --- | --- | --- |
| baseline | 1211 ms | 11.656 s |
| baseline | 1230 ms | 11.604 s |
| candidate, `INDEXED BY operations_state_time` | 1230 ms | 11.867 s |

The 1.2 s figure is the timed segment only. Each evaluate also compiled the
package, seeded history, and ran the untimed workload oracle.

A.1 freeze: `sigma_hat` `0.1755`, `df` 1, sampling unit `repeated measurements
of one frozen baseline state`. The candidate kept the oracle and screened
`WITHIN_NOISE`. No candidate was nominated. Final retest was not opened.

Outcome: `NO_CHANGE`. Retry only with a semantics-preserving query or index
that keeps UNKNOWN visible. Do not drop UNKNOWN. Do not change `store.go`
without measured wait.

## Limitations

- Dual-loop advantage remains unvalidated. The frozen evaluation was cheap
  enough for direct measurement.
- AT-AT remains unavailable without authorized evaluated traces.
- Two baseline samples give a wide noise bound.
- Source timings are millisecond-quantized, not installed evidence.
- No product PR was opened.
