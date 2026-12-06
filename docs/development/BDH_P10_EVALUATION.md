# BDH P10 — comparative evaluation and P6-R2 correction

Status: feasible local comparative evaluation and P6-R2 correction complete; independent authenticated Agent/client trials UNAVAILABLE, not accepted as PASS. P10's real Agent usefulness claim remains open. P11 independent integration work may proceed with this explicit evidence gap; do not claim full Agent evaluation or silently waive any owner-required acceptance. Incoming P9 a73ea8a06adb886778138f9199ffe614eceaa05e, original v1 e17381e4b21fde0116210bcb7b6bd02aa575de82, corrected implementation cd355b19470286238a22f20fe2f114e10c880b32.

## Method and baseline

Reused owned L0 research Box d5a72ae4-7654-426b-a4de-edb5728ce788, original v1 checkout /tmp/bdh-pr244-p0.blvQV9/repo, isolated current checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo, and a detached P9 worktree in /tmp/bdh-pr244-p10-9v7p9q_o. Exact commits and clean worktrees checked. No new native effects in the evaluation. A new 24-query corpus, selected before measurement and not used in P6 development, defines acceptable first/top-three asset IDs or empty controls. H24 is the new exact optimization lookup and excluded from common-capability comparison. H22 empty result is a navigation control, not an owner authentication test. Three process invocations per query/mode with CLI startup; median wall time per query then median across queries. Size is stdout bytes, not tokens. This is a single evaluator's deterministic lookup benchmark, not a blind or independent model trial. Report the adverse cases, not just the previous 18/18 development set.

Original Operation cdb0fc6ba6c2d8cff2208a755d3ce97a completed guest exit zero, both streams consumed. Frozen H corpus SHA-256 e58e5f11877667fc59600d9805975dd3d778481d39935e26551c639f95a90d24. [Corpus H](../../dev/evals/p10_paraphrases.json); [corpus J](../../dev/evals/p10_fresh.json); [all measured sanitized rows](BDH_P10_QUERY_RESULTS.json). The original and correction rows come from private local result files, not reconstructed outcomes. Measured original file hashes and operation IDs are retained below.

| Lane | H first | H top-three | H common first/23 | H common top-three/23 | Total stdout bytes | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 detailed | 9/24 | 11/24 | 9 | 11 | 16197 | 80.2 |
| P9 detailed | 10/24 | 13/24 | 9 | 12 | 17950 | 70.45 |
| P9 compact | 10/24 | 13/24 | 9 | 12 | 12925 | 70.05 |

P9 gains were small on shared paraphrases; H04 regressed first-result quality relative to v1. Chinese receipt, dirty workspace, prerequisite, upgrade and link cases missed. English generic words misrouted workflow-red, controller upgrade, unrelated soup and explanation-only queries. These are actual deficiencies in P6's fixed-phrase/lexical approach; the 18 development cases did not demonstrate general retrieval accuracy.

## P6-R2 correction and second evaluation

Use paired engineering concept patterns (CI plus failure, Box plus file delivery, operation plus recovery, workspace plus continuation, compiler plus prerequisite, controller plus upgrade, documents plus links, MCP plus schema, stable plus release), not new per-task workflow or model dependency. Remove common conversational tokens and incidental BDH optimization terms from ordinary token matching; preserve exact optimization locator, ordinary source/path matching and existing explicit/deprecated filtering. No action on lookup. Preserve the P9 implementation in dev/legacy/p10/context.py, exact original v1 and P5 context already archived. H corpus becomes a regression set and is no longer held out after correction. A second 12-query corpus J was fixed after the correction commit, before running it; not used to change the code, but selected by the same evaluator who knew the design, not blind. Do not generalize 100% to arbitrary input.

Original Operation 3e38bc44133ec5c8df51b76bdd1aa686, guest exit zero, both streams consumed. J corpus SHA-256 c05d65f2fb357ebc11f8f7e7af57950b0f33cc549ed8292c9ed93b8a188c0897.

| Lane | First | Top-three | Total bytes | Median ms |
| --- | ---: | ---: | ---: | ---: |
| Corrected H detailed | 24/24 | 24/24 | 23399 | 77.15 |
| Corrected H compact | 24/24 | 24/24 | 15704 | 77.05 |
| v1 J detailed | 4/12 | 7/12 | 8416 | 80.55 |
| P9 J compact | 4/12 | 7/12 | 6494 | 79.4 |
| Corrected J compact | 12/12 | 12/12 | 7867 | 76.9 |

Corrected H compact is 32.9% smaller than corrected detailed at identical results; it is 21.5% larger than P9 compact because misses now return useful assets. J compact similarly grew with useful results. Do not compare output volume or time at unequal success as an efficiency gain. Sequential sessions are not matched load conditions; no causal speed, token or Agent productivity estimate. The six additional stress probes observed two unrelated false positives: job interview tips returned verification/CI report, release a song returned release/maintenance. Packing boxes, family calendar, Chinese school essay and explanation-only optimization returned empty. Retain these adverse observations: this is engineering navigation when a relevant task needs it, not a general intent classifier. Avoid more ad hoc keyword tuning solely to pass a handful of examples. Exact maintenance never appeared in negative controls. No claim that arbitrary external client skill activation is correct.

## Actual task navigation and original evidence

Original Operation 324c410b9ee1f009e677e05ae3c53c59, guest exit zero, both streams consumed. Four fixed target-file oracles (CI reporter, Operation contract, installer manual, doc audit); direct route knows exact path, each lookup route selects at most three assets then the test opens only the oracle's target if present. Three invocations each. This checks actual accessible source, not a model independently choosing, reading, interpreting or executing it; direct oracle is a lower bound, not an unassisted Agent. No fabricated completion for missing targets.

| Task | v1 | P9 compact | Corrected compact | Direct known path |
| --- | --- | --- | --- | --- |
| CI report script | miss | miss | found | found |
| Operation contract | found | found | found | found |
| Upgrade manual | miss | miss | found | found |
| Doc audit | found | found | found | found |
| Total | 2/4 | 2/4 | 4/4 | 4/4 |

Corrected lookup overhead 2804 stdout bytes across all four, followed by 111082 actual target bytes. Direct route reads the same target bytes without lookup output; direct local read medians 0.04–0.09 ms, corrected lookup + read 70.04–73.36 ms. Prefer direct source if known. Old/P9 misses are not smaller successful tasks. Three target documents/scripts are unchanged by this correction; doc-audit differs from v1 due to P9 historical isolation. No agent context cost estimated from whole-file byte counts. Actual offline original CI snapshot independently replayed in both v1 and corrected source: same original 47701870974, 35 original jobs, FAIL, LIVE_HEAD_CHANGED. Different report bytes (179630 vs 186522), actual outputs not identical; same selected oracle, 123.9 vs 115.8 ms single runs, no speedup claim. This reuses an existing private snapshot, not current hosted evidence.

Retained P3 four-file fixture independently confirmed exact 79657 bytes/hash 4ffff9555f1359aeba648e267cab7158dd29fd959867a69948909ec415209f1a and native output mode 0644; P5 retained handoff file hash rechecked. No repeated transfer or Exec for previously completed effects. Reuse prior scoped evidence for frozen P0 tasks, not fabricated three-arm independent trials:

| P0 task | Feasible actual evidence | Remaining independent outcome |
| --- | --- | --- |
| T1 CI failure | P4 exact original, P10 both-snapshot replay and target navigation | Agent diagnosis and current-head choice |
| T2 transfer | P3 actual Git/native same-payload, 3/1 chunks, copy, negative controls; P10 retained bytes | Independent task execution/cost comparison |
| T3 resume | P5 original receipts, byte cursor, resource refusal and independent GitHub read; retained work rechecked | Independent agents or actual crash recovery |
| T4 installer | P3 actual prerequisite limitation, P4 source/native plan, P10 exact upgrade manual navigation | Native build/install and independent decision |
| T5 bilingual/explicit | P6/P8/P10 exact and negative lookup, protected path checks | Actual model intent/activation |
| T6 ordinary/unrelated | P9 no retired default imports, P10 stress false positives disclosed | Independent model non-activation |
| T7 missing utility | P0 exit127 recovery, P3 Go/Make/Incus observation, P6 explicit Go minimum check | Independent task choice |
| T8 retention | P9 full v1 tree and P10 recheck | External client scanner isolation |

## Availability and outstanding acceptance

Actual current research Box PATH contains Python, not codex, claude, gemini, node, npm or gh; available connector inventory has no independent model execution action. No authenticated independent model runner was available. Do not install unconfigured clients, seek unrelated credentials, use paid services, substitute controlled role labels or treat the present assistant as multiple independent agents. Local canonical/Claude locator and metadata checks are not external client discovery. Native skill activation, plain-language owner intent, unassisted vs old vs revised independent real-development outcomes, interventions, complete calls/tokens, benefit and non-regression across clients remain UNAVAILABLE/NOT_MEASURED. This is an outstanding evidence gap, not PASS. If an authorized independent client becomes available, use the existing frozen P0 matrix and matched isolated starting sources/permissions/model budgets; require independently checked outcomes, record misses and complete overhead. Do not expose expected patches or tune on the evaluation set. Use direct canonical file as fallback when real client discovery is unavailable.

## Final local verification

Exact corrected implementation cd355b19470286238a22f20fe2f114e10c880b32, original Ops above and sanitized export d6410f52351876d584fcda80419be8e5 (guest exit zero, stdout 20240 characters, consumed). Original result files results.json SHA-256 5b99baec9f72b15aac56d31592a0b6b33a135c4341a1979921c8f49414023cf1, correction-results.json SHA-256 0b069c56e442360fc002f64393a02dc8fba5fce88184e7da7faaa1edb0c91644. The published data is parsed and serialized into a combined JSON artifact, not a byte-identical copy of those original files.

| Check | Result |
| --- | --- |
| New paraphrase regression | 1 parameterized test, 24 cases PASS |
| Full BDH regression | 213/213 PASS, 42.336 s |
| Eval | 24/24 PASS |
| Doc-audit unit tests | 6/6 PASS |
| Full current-document audit | 103 documents, zero findings |
| Format | PASS, 2099 selected tracked files |
| Whole-PR whitespace | PASS |
| Baseline assets and destinations | 340/340 |
| Full original tree | all original paths remain, 12 changed originals retained mode/blob |
| Intermediate P9 context snapshot | exact original blob |

No retired code, product behavior, key guidance or CI rules changed. Hosted observation on corrected head returned 39 of 39 checks, {"completed/skipped":1,"in_progress":3,"completed/success":3,"queued":12,"pending":20}; no final integration or release signoff. The report and evaluated corpus/rows are documentation artifacts following tested code. P10 local work complete; independent Agent comparison remains open due to actual availability. P11 rechecks final exact source, all affected regressions and applicable CI/native acceptance; report outstanding P10 evidence separately, no silent waiver or implied merge permission.
