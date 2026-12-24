# DuoDiscover search round, 2026-12-24

This records the decision-boundary repair and one bare `DuoDiscover` search on
PR #357. It is not installed or release acceptance, not a product gain, and not
evidence of dual-loop or AT-AT success. Controlled unit tests are separate from
the product outcome below.

## Implementation

- Decision and frozen-check SHA: `2e17a20f192c708959a1aa2bfa5ddaa60b776169`
- Prior runner SHA used only to reproduce the first freeze_noise crash: `ba42d545834d5397efa02bc4703a57be851c6f07`
- Product code: unchanged
- Independent PR #354: not merged and not used

## Reproduced gaps, then closed

Before the fix, a screening `baseline`/`candidate` pair with a 50% apparent
gain returned `SUCCESS`. A non-SQLite contract had no `evaluate` command.
Freeze accepted an oracle file in `allowed_paths`.

After the fix:

- Screening may `NOMINATE` only.
- Only a matched `final-baseline`/`final-candidate` pair can `SUCCESS`.
- Report contents are bound by digest, not only role and candidate ID.
- A failed or superseded confirmation clears `candidate_success`.
- `COMPLETED` requires `confirmed_final`.
- A previously unseen `frozen-check` needs no new task ID.

## Commands

```sh
python3 -m unittest scripts.test_bwdev_duodiscover
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline 2e17a20f192c708959a1aa2bfa5ddaa60b776169
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract contract.json --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline
python3 .agents/skills/boxweave-duodiscover/scripts/round.py open-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py evaluate --side baseline --final-retest
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason '...'
```

## Discovery

Installed lab remained `1.9.0` at `8657266b`, so installed `native_network` was
not spent as the round. Competing source observations:

| Opportunity | Measurement | Decision |
| --- | --- | --- |
| Installed `native_network` | Lab SHA mismatch and UNKNOWN operation | Rejected as blocked |
| MCP scenario validate | 1.550 s and 1.541 s for 21 files | Engineering cost, not product latency |
| OAuth client page test | 0.023 s test time | Not a bottleneck |
| N4 1024-box `ReadNativeNetworkLedger` | 45.7 ms, 44.3 ms, 44.2 ms | Chosen source lead |
| N4 capacity read on the same fixture | about 1.3 ms | Comparison only |

Runtime choices: family `source-latency`, evaluator `frozen-check`, oracle
`internal/state/network_n4_capacity_perf_test.go`, allowed path
`internal/state/network_native_inventory.go`. No task ID was registered.

N4 requires `OriginalProof` false. These samples are not proven-Create or
installed evidence. The previous 0.9 s Go test wall times were passing checks,
not this operation measurement.

## Round result

Baseline samples: `[47274919, 45146758, 44614142]` ns and
`[46073843, 44061807, 58834038]` ns. Frozen noise ratio: `0.321`.
Final baseline retest: `[45572537, 43597887, 44025688]` ns, median `44025688`.
All three checks passed.

No product candidate was applied. The source still queries Create, binding,
fence and name lineage once per Box. That lead is already the independent
subject of #354, and this PR cannot land product edits. Outcome: `NO_CHANGE`.

The complete frozen-check path, including a non-ledger positive control and a
rejected oracle edit, is covered by the controlled unit tests.

## Continuity

A later invocation recovered the prior `NO_CHANGE` handoff and rechecked two
assumptions: the lab SHA is still `8657266b`, and the per-Box ledger loop plus
the second `native_network` ledger read are still present. The installed retry
remains blocked. Round `d92b00db` finished `UNAVAILABLE`.

## Fresh unseen-problem invocation

A later bare invocation on `7fcce87aa0675d2696c61d400b5f52989ed55255` did not
reuse the ledger helper or a registered task ID. Runtime choices:

- family `correctness-reliability`
- evaluator `frozen-check`
- check `go test ./internal/state -run TestP4OAuthClientPageAggregate`
- oracle `internal/state/credential_inventory_scale_test.go`
- allowed path `internal/state/credential_inventory.go`

The baseline passed twice. Source already groups OAuth page counts once. The
`go test` wall samples of about 5.2 s include compile time and are not a
measurement of the page operation. Outcome: `NO_CHANGE`.

The controlled regression
`test_correctness_repair_can_complete_without_a_registered_task` separately
shows a baseline failure, candidate pass, screening nomination, final
confirmation and `COMPLETED` on an isolated fixture. That fixture is not a
product result.

## P0 follow-up on `b7806aac`

Before this fix, a seeded performance fixture with candidate
`correct=false, tests_ok=false, exit=1` returned `SUCCESS`. Removing
`nominated_diff` still allowed `SUCCESS`. Six unrecorded fidelity IDs
returned `VERIFIED`. `evaluate` substituted `[1]` for missing samples.

After `b7806aac84a2052232d858049e7f8e31eb0f9eca`:

- Performance verdicts require a passing oracle on both sides.
- Missing or malformed performance timings are rejected.
- Final confirmation requires a matching nomination.
- A material slowdown is `SLOWDOWN`, not `WITHIN_NOISE`.
- Unrecorded fidelity pairs stay unverified and cannot promote.
- `python3 -m unittest scripts.test_bwdev_duodiscover` PASS, 43 tests.

## Bare search on `b7806aac`

Installed lab remained `8657266b`, so the round did not spend itself there.
Discarded alternatives: installed `native_network`, #354 ledger batching,
OAuth page aggregate already grouped, overview walk about 24 ms.

Runtime choices:

- family `source-latency`
- evaluator `frozen-check`
- workload `TestActivityP1History100kOptIn` issues walk
- oracle `internal/state/activity_p1_stress_test.go`
- allowed path `internal/state/activity_query.go`

Baseline issues-walk samples: 240 ms and 236 ms. Frozen noise: 0.0167.
This is a source measurement of the issues walk, not installed evidence.
The samples are millisecond-quantized from the test log.

These 240/236 ms figures were independently extracted from
`P1_ISSUES_100K_COUNT=... TOTAL_MS=`. They are not last-match `TOTAL_MS`
samples. Later complete-round writeups that called ~1.3 s last-match
samples an issues-walk measurement were reading the concurrent mixed-read
line.

Isolated candidate 1 dropped `UNKNOWN` from the issues state filter.
The frozen oracle failed: `failed to recover old UNKNOWN originals: only 0`.
`evaluate` refused the failed performance run as unusable timings.

Isolated candidate 2 added an unrelated comment. Screening returned
`SLOWDOWN` (240 ms vs 247 ms). Outcome: `NO_CHANGE`. No product patch
landed.

A later invocation rechecked the lab SHA and the rejected UNKNOWN filter.
Installed `native_network` remains blocked. Retry the issues walk only if a
semantics-preserving query or index is found; do not retry dropping UNKNOWN.

## Limitations

- Dual-loop advantage is unvalidated. The issues-walk evaluation is cheap,
  so this round used direct measurement.
- AT-AT remains conditional on authorized evaluated traces; none were used.
- The current noise cutoff is a global relative band, not Appendix A.1's
  pair-relative rule.
- No product PR was opened.
