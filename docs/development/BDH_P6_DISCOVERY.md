# BDH P6 — bilingual discovery and bounded context

Status: P6 implementation and repository-local validation complete after P6-R1; hosted integration and independent Agent trials pending. Incoming P5 source c3681d820eb5d28e726a5dca06523eeb89a51f2a; final tested implementation c65636a077a0e5a8274c2496e4f3111e3408c682.

## Design and preserved behavior

- Repository-local deterministic English/Chinese engineering phrase routing, normalization and existing token/path matching; no embedding service, model call, new dependency or tool execution. The registry remains the source of paths. CI failure navigation, native transfer, continuation, installation and documentation/release queries now favor relevant current assets. The retained transfer planner is still explicit-only. Exact BDH optimization lookup is discovery, not authority.
- Optional context --compact returns IDs, paths and status in the same order as detailed results. Detailed output remains the compatibility default; --all stays a strict registry audit. Missing targets yield REVIEW_REQUIRED and nonzero exit for ordinary discovery, with valid remaining results. Missing canonical skills cannot reactivate retired bodies. External-only rows receive an explicit diagnostic. Invalid identity/path structure still fails.
- Skill metadata reading is bounded to a small frontmatter block and supports reordered name/description, simple quoted and folded descriptions and optional metadata. This is a deliberately limited parser, not a full YAML implementation; unsupported syntax is not promised to work. No skill body or learning archive is loaded for ranking.
- Doctor retains --require go as presence-only and adds --require go-compatible for the local go.mod minimum. Toolchain download is disabled. Failed version probes and unrecognized versions cannot establish compatibility. This does not resolve toolchain directives, CGO, Incus or native acceptance.
- Preserve the original environment.py blob in dev/legacy/p6/environment.py, incoming context.py snapshot in dev/legacy/p6/context.py and v1 context.py in dev/legacy/p1/context.py. No archived implementation is newly registered.

## Executed comparative evidence

Same reused L0 research Box d5a72ae4-7654-426b-a4de-edb5728ce788 and isolated checkout. Frozen 18-query set chosen before implementation: 15 engineering/maintenance lookups, three empty-result controls (calendar, weather, quoted optimization). Each case specifies an expected first asset or empty result; top-three success includes expected empties. The set was also used for development, not an independent holdout. Baseline Operation 834e0a78506cb95e3a5da46769e8ecb7, first implementation Operation fe2f97891801abfa02e9eab540735480, corrected final Operation ed1977d739e04f49052471b25fc2bda1: terminal guest exit zero and both streams consumed.

| Metric | P5 baseline | P6 detailed | P6 compact |
| --- | ---: | ---: | ---: |
| First-result criterion | 11/18 | 18/18 | 18/18 |
| Top-three criterion | 12/18 | 18/18 | 18/18 |
| Aggregate stdout bytes (18 results, JSON) | 12187 | 17563 | 12017 |
| Median per-case median process time, ms | not separately aggregated | 70.8 | 71.1 |

Three process runs per query/mode, including CLI startup. Final compact reduces output 31.6% relative to final detailed, 1.4% relative to the old aggregate despite returning formerly missing results. Detailed aggregate grew because missing queries now return relevant results. No claim of faster search, token savings, universal multilingual accuracy or Agent productivity. For example CI failure now ranks verification, ci-run-report and ci-native-inputs; source transfer ranks box-development, native-transfer and MCP contracts; original operation recovery prioritizes operations. Unrelated and quoted maintenance controls stay empty. Remaining ranking quality needs independent paraphrases and mixed/ambiguous queries, not expansion solely to pass the frozen examples.

Real Doctor observation: Go 1.22.2 installed, current go.mod requires 1.26.10. Presence-only mode exit 0 and reports BELOW_MINIMUM; explicit compatibility requirement exit 1 with blocker go-compatible. No tools installed, no environment change. Native capability remains UNKNOWN.

## P6-R1 and final local acceptance

First implementation 68294e0beeb73a3920a0c33c963ca599e2d65239 passed 190 BDH tests and the fixed query set. Follow-up review corrected a failed Go command printing plausible version text and an index row with no local references. Two additional negative regressions. Final code c65636a077a0e5a8274c2496e4f3111e3408c682:

| Check | Result |
| --- | --- |
| BDH full regression | 192/192 PASS (39.904 s; nine new P6 tests) |
| Deterministic Eval | 24/24 PASS |
| Doc audit unit tests | 5/5 PASS |
| Focused documentation audit | 6 documents, zero findings |
| Format and whole-PR whitespace | PASS |
| Retention | 340/340 baseline blobs matched |
| Protected guidance, product and workflow diff | unchanged |

Eight exact original baseline snapshots now live in archives, 332 remain at original paths. P6 does not change release or CI policy, native runtime or key guidance. Hosted CI observation on tested head: returned page 30 of 36 checks, {"pending":30}; not a complete acceptance verdict. Final integration and real client/Agent utility remain pending.

Next P7: use bounded reusable evidence from P3–P6, not automatic full-history scans; distinguish local deterministic correctness from measured external utility. P8 explicit maintenance only. P9 audit retention and real default discovery/import/dispatch; P10 independent holdout and matched Agent trials if supported; P11 exact-head integration.
