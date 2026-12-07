# BDH P1 — implementation and local acceptance

Status: implemented and locally verified after P1-R1. Hosted CI and real authenticated client activation remain pending. Tested source: 9d126898920db08c7a4db595a860a6ecc30c51b3; v1 baseline e17381e4b21fde0116210bcb7b6bd02aa575de82.

## Design and retention

Three active skill bodies (box-development, verification, task-resume) and one explicit bdh-optimize entry now reside in .agents/skills/. Four .claude/skills/ locators point to the same bodies; optimization is manual in Claude via disable-model-invocation. These are regular files, not symlinks. Direct GitHub/MCP users can follow dev/INDEX.md and dev/README.md. Old dev/skills bodies remain byte-identical and are not loaded by ordinary context discovery. Registry IDs and explicit historical aliases are preserved. CLI imports only the selected command; ordinary context does not import the learning, episode, evolution, feedback, work or workflow modules. Explicit legacy commands remain available.

Read-only scope review requires exact starting SHA and explicit intended paths. It checks committed (including later-reverted), staged, unstaged and untracked Git-visible changes, rename endpoints and nonregular modes. Protected paths include AGENTS.md at every level, BOOTSTRAP.md, product/security/CI policy and historical archives. This is a diagnostic, not a permission mechanism or security boundary. No changes to product source, critical guidance, workflow files or acceptance policy. The legacy proposal validator is preserved for historical use; P8 must integrate the active intent and scope review.

Original cli.py, context.py and verification.py are retained byte-identically in dev/legacy/p1/. All five original dev/skills bodies, AGENTS.md, internal/install/AGENTS.md and dev/BOOTSTRAP.md have unchanged Git blob identities. Raw historical learning is unchanged.

Primary-source basis: [Agent Skills specification](https://agentskills.io/specification), [Codex skills](https://developers.openai.com/codex/skills), [Claude Code skills](https://code.claude.com/docs/en/skills), [Gemini skills](https://geminicli.com/docs/cli/skills/). Codex/Gemini .agents discovery and Claude .claude/manual metadata are documented; actual client invocation, nested-path discovery and Chinese plain-language activation remain unverified because no authenticated independent client runner is available. Use the explicit locator fallback; do not claim automatic activation.

## Evidence and correction

Tests executed in reused owned L0 Box pr216-p0-research (d5a72ae4-7654-426b-a4de-edb5728ce788), isolated checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo. Original P0 checkout retained.

- 909294c149f20c1099369ddca09e07f3674ef2aa / fa71b342009f8e25d123ab0695c51ff0: vertical slice 4 new tests, 11 CLI tests, 24 eval fixtures and format passed.
- 048eb2cb7f0be6c5b31c1092297d5f1d96323f5b / 8ebd4538da3678e335d3e3ea0208b8dd: expanded suite had two failures and one error (168 tests); wrapper exit zero did not imply pass. Original diagnosis cd3a50f8f65132c3a1819b43fda6cfa6 showed verify plan exit 1: nested CommandParser lacked handler.
- P1-R1: argparse inherited the lazy parser class for nested subcommands. Only loaders assigned at the top-level command should register lazily. Fixed the guard, added nested verify/work/learn tests, skipped deprecated legacy bodies. Corrected source 9d126898920db08c7a4db595a860a6ecc30c51b3, operation e469d5a2e2d1ee58b4d31ff70b2a46a1: guest exit zero and individual checks below passed.
- Operation 6d7d3b3aa79ca353179cff1ff7b9518f: guest exit zero, eight skill/locator file links resolved; old source copies and protected paths verified by Git. No product/native acceptance asserted.

| Check | Result | Seconds |
| --- | --- | ---: |
| Targeted P1 | 10/10 | 1.053 |
| Full BDH regression | 169/169 (includes 10 new tests) | 38.668 |
| Existing Eval | 24/24 | 1.029 |
| Doc audit tests | 5/5 | 0.229 |
| Format | PASS, 2049 tracked files | 2.327 |
| verify plan | exit 0, bwdev recommended for new skill paths | 0.094 |

All 159 pre-existing regression tests remain covered. Eval fixtures are not independent model trials. Hosted checks on the implementation head were observed pending/queued; final head still requires applicable CI.

## Local timing and retrieval

Median of three local subprocesses on the same Box, different checkout/revision, includes Python startup. Not a controlled end-to-end Agent benchmark.

| Command | P0 ms | P1 ms | P0 output bytes | P1 output bytes |
| --- | ---: | ---: | ---: | ---: |
| CLI help | 65.3 | 45.7 | 1350 | 1439 |
| Context CI failure, limit 3 | 79.8 | 67.9 | 1209 | 1466 |
| Doctor | 85.0 | 68.1 | 822 | 822 |

CI failure still ranks verification first, but task-resume displaced ci-native-inputs in third place; output grew. Box source transfer now ranks box-development first. Chinese CI query still returns no assets. Exact BDH优化 query locates only bdh-optimize; quoted/incidental mentions do not authorize or trigger mutation. P6 must improve relevance, bilingual lookup and response size; P8 must implement actual evidence-driven optimization with owner authorization. P2 should extract verified knowledge into canonical skill references while preserving old bytes. P10 must test real client behavior when feasible. No productivity or token-saving claim.

P1 local implementation acceptance complete; P2 next, with P1 reopenable on new evidence.
