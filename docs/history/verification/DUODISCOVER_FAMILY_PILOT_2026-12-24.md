# DuoDiscover family pilot, 2026-12-24

This records the skill-first redesign pilot on PR #357. It is not installed or
release acceptance, not a product gain, and not evidence of dual-loop or AT-AT
success. Earlier helper-round records remain historical evidence. The later
design-review pilot is
[DUODISCOVER_DESIGN_PILOT_2026-12-24.md](DUODISCOVER_DESIGN_PILOT_2026-12-24.md).

## Baseline

- Implementation SHA: `b4bd2d76e67e8cc69fd14f37c4b6f12286073f0c`
- Branch: `cursor/duodiscover-round-f4b0`
- Lab controller observed during discovery: `1.9.0` at `8657266b153181eec9ccaaeb457d946ec33bb9a2`
- Product code: unchanged
- Independent PR #354: not merged and not used

## Commands

```sh
python3 -m unittest scripts.test_bwdev_duodiscover
python3 .agents/skills/boxweave-duodiscover/scripts/round.py classify --query 'DuoDiscover'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline b4bd2d76e67e8cc69fd14f37c4b6f12286073f0c
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract round1-contract.json --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome UNAVAILABLE --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline b4bd2d76e67e8cc69fd14f37c4b6f12286073f0c
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract round2-contract.json --reason '...'
go test -count=1 ./internal/control -run NativeNetwork -timeout 180s
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason '...'
```

State dir for the pilot: `/tmp/dd-pilot-b4bd2d76`.

## Competing opportunities

| Opportunity | Family | Why considered | Decision |
| --- | --- | --- | --- |
| Installed `box_activity_get view=native_network` | installed-native | User-facing path; source re-reads the ledger after the native scan | Round 1 choice; unavailable on this lab |
| Source `ReadNativeNetworkLedger` helper | source-latency | Locally repeatable | Rejected: optional helper, already measured, #354 independent |
| MCP tool friction | mcp-usability | AT-AT path | Rejected: no authorized evaluated traces |
| Offline MCP scenario validation | engineering-efficiency | Cheap and deterministic; median 1.49 s for 21 files | Rejected: engineering cost, not product latency |
| Source NativeNetwork control tests | correctness-reliability | Locally repeatable check of the same user path | Round 2 continuation |

Unmatched lab observation, not frozen-baseline evidence: `native_network` reported owned 56, native 56, unsettled operations 2, `cross_source_atomic` false.

## Round 1

Bare `DuoDiscover` started a round. Discussion did not. The frozen contract was installed-native with evaluator `none`. Outcome: `UNAVAILABLE`. Retry when an installed candidate matches the frozen SHA and a disposable native lab can run without disturbing unrelated Boxes.

## Round 2

A second explicit invocation created a new round identity. It did not repeat the SQLite ledger helper. Frozen contract: source NativeNetwork tests, direct evaluation. Warm samples: 0.931 s and 0.901 s, both exit 0. Source still contains the second ledger read and `NATIVE_PROJECT_INVENTORY_UNVERIFIED`. No candidate was applied. Outcome: `NO_CHANGE`.

## Separate claims

- Entry: usable. Bare instruction starts; discussion stays read-only; a finished round does not permanently deduplicate the next explicit invocation.
- Discovery: the round compared families and did not collapse onto the ledger helper.
- Evaluation reliability: prior isolated-index, bound-verdict and fidelity tests still pass. This pilot did not claim SUCCESS.
- Method advantage: dual-loop and AT-AT remain unvalidated. No expensive true evaluation or compliant traces were available.
- Product gain: none.

## Handoff

- Hypothesis: installed native_network remains the highest-impact open opportunity.
- Rejected this snapshot: ledger helper as the default round; AT-AT without traces; treating CI or unit-test time as product speedup.
- Retry: matching installed candidate plus disposable lab.
- Exact revision: `b4bd2d76e67e8cc69fd14f37c4b6f12286073f0c`
