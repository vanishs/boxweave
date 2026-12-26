# DuoDiscover design-review pilot, 2026-12-24

This records the bare-command pilot after the owner design review on PR #357.
It is not installed or release acceptance, not a product gain, and not evidence
of dual-loop or AT-AT success. Earlier helper-round and family-pilot records
remain historical evidence.

## Baseline

- Implementation SHA: `093021174b4243cf4cad7ff2c6b9a4487581e248`
- Branch: `cursor/duodiscover-round-f4b0`
- Lab controller observed during discovery: `1.9.0` at `8657266b153181eec9ccaaeb457d946ec33bb9a2`
- Product code: unchanged
- Independent PR #354: not merged and not used

## Commands

```sh
python3 -m unittest scripts.test_bwdev_duodiscover
python3 .agents/skills/boxweave-duodiscover/scripts/round.py classify --query 'DuoDiscover'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py atat-inventory
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline 093021174b4243cf4cad7ff2c6b9a4487581e248
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract round1-contract.json --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome UNAVAILABLE --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py start --query DuoDiscover --baseline 093021174b4243cf4cad7ff2c6b9a4487581e248
python3 .agents/skills/boxweave-duodiscover/scripts/round.py freeze --contract round2-contract.json --reason '...'
python3 .agents/skills/boxweave-duodiscover/scripts/round.py inspect-patch --patch drop-reread.diff
go test -count=1 ./internal/control -run NativeNetwork -timeout 180s
python3 .agents/skills/boxweave-duodiscover/scripts/round.py finish --outcome NO_CHANGE --reason '...'
```

State dir for the pilot: `/tmp/dd-pilot-09302117`.

## Competing opportunities

| Opportunity | Family | Why considered | Decision |
| --- | --- | --- | --- |
| Installed `box_activity_get view=native_network` | installed-native | User-facing path; source re-reads the ledger after the native scan | Round 1 choice; unavailable on this lab |
| Source `ReadNativeNetworkLedger` helper | source-latency | Locally repeatable | Rejected: optional helper, already measured, #354 independent |
| MCP tool friction | mcp-usability | AT-AT path | Rejected: `atat-inventory` found 21 scenario manifests, no authorized traces, no lab journals in Git |
| Offline MCP scenario validation | engineering-efficiency | Cheap and deterministic; 1.497 s and 1.461 s for 21 files | Rejected: engineering cost, not product latency |
| Keep the post-scan ledger re-read | correctness-reliability | Cheap source check of the same user path | Round 2 continuation |
| Maintainability cleanup of the helper | maintainability | Skill still carries an optional SQLite helper | Rejected: prior correctness tests still reuse it |

Unmatched lab observation, not frozen-baseline evidence: `native_network` reported owned 56, native 56, unsettled operations 2, `cross_source_atomic` false. Host attention still had an UNKNOWN operation.

## Round 1

Bare `DuoDiscover` started a round. Discussion did not. The frozen contract was installed-native with evaluator `none`. Outcome: `UNAVAILABLE`. Retry when an installed candidate matches the frozen SHA and a disposable native lab can run without disturbing unrelated Boxes.

Round key: `460a699265f500a8c00ebc3dd6663475a702f37ab8fa1f48cc5ab0ff6ba05c04`

## Round 2

A second explicit invocation created a new round identity in the same second as round 1. It did not repeat the SQLite ledger helper. Frozen contract: keep the post-scan `ReadNativeNetworkLedger` re-read.

Candidate search: a patch that replaced the second ledger read with `after := ledger`. Isolated-index inspection accepted the in-scope path (`patch_digest` `a5f3124b4adaad78d30e6f339ded1e2acfca9c8b55f89e32a3ebd867fb6e815c`). The candidate was rejected without applying it: the source comment requires a second read because a consistent snapshot at the start is not a license to infer that pins stayed unchanged during native I/O.

Independent source retest of the unchanged tree: NativeNetwork tests 0.917 s and 0.885 s, both exit 0. Discovery samples were 0.902 s and 0.876 s. Outcome: `NO_CHANGE`.

Round key: `57da279ce73bb5c735fc013440b6a74a471436e99165432f4d3722a8b382ee39`

## Separate claims

- Entry: usable. Bare instruction starts; discussion stays read-only; a finished round does not permanently deduplicate the next explicit invocation.
- Discovery: the round compared families and did not collapse onto the ledger helper.
- Evaluation reliability: isolated-index inspection accepted an in-scope but incorrect candidate; correctness rejection stayed separate from path allowlisting. This pilot claimed no SUCCESS.
- Method advantage: dual-loop and AT-AT remain unvalidated. No expensive true evaluation or compliant traces were available.
- Product gain: none.

## Cost

Discovery plus two rounds stayed under 15 s of measured source/engineering work, excluding agent reasoning. No installed candidate was built.

## Handoff

- Hypothesis: installed native_network remains the highest-impact open opportunity.
- Rejected this snapshot: ledger helper as the default round; AT-AT without traces; dropping the post-scan ledger re-read; treating CI or unit-test time as product speedup.
- Retry: matching installed candidate plus disposable lab.
- Exact revision: `093021174b4243cf4cad7ff2c6b9a4487581e248`
