# BDH post-optimization experiment

## Objective

Follow-up to merged [PR #244](https://github.com/vanishs/boxweave/pull/244). Use the owner's next actual `BDH优化` request as a real maintenance experiment, then independently review both the proposed change and the BDH workflow that produced it. This is an explicitly requested experiment, not a new routine workflow or automatic learning cycle.

## P0 — Establish the starting point

- Record the actual v1 starting SHA and the relevant current skill/tool, not a historical plan's assumptions.
- Select the actual owner-requested run; preserve its original outcome, evidence, candidate diff and limitations, including no-change or failed outcomes. If it runs in another conversation, use the original PR/commit and a concise sanitized handoff; do not invent missing observations.
- Keep the first run's ordinary behavior intact. Do not inject a preferred answer, add a compulsory reporting step, or use this experiment plan as a substitute for the canonical [optimization skill](../../.agents/skills/boxweave-bdh-optimization/SKILL.md).
- Prefer the existing PR branch for experimental changes when practical; otherwise review the separately identified candidate without replaying its effects.

## P1 — Review the actual optimization

Inspect the exact before/after diff and original evidence. Ask whether the problem was real, relevant to BDH, already solved by an existing tool, and whether the smallest proposed change addresses it. Review correctness, regressions, added complexity, maintenance burden and evidence quality. Compare equivalent successful outcomes including setup, tool calls, output volume, elapsed time, interventions, rework and tokens where observable. Unknown measurements stay unknown. A green helper test alone does not prove Agent benefit.

Record a decision for each material candidate: retain, revise, defer, or discard. No change is a valid result. Discard only the attributable experimental delta through normal Git review; preserve unrelated work and original evidence. Distinguish a technically correct candidate from a demonstrated net improvement. Do not automatically merge or promote anything.

## P2 — Improve the optimizer itself

Use the P1 findings to identify concrete weaknesses in discovery, candidate selection, scope, evidence handling, execution, verification or conclusion. Separate BDH defects from product, environment, and client constraints. Prefer a narrow change to the current skill/reference or existing helper; do not revive retired infrastructure or add mandatory steps, queues, agents, hooks, or recurring jobs. Protected guidance, product/security/CI/release contracts and acceptance oracles remain unchanged. If no actionable defect is found, conclude no change.

Update the remaining experiment plan as findings warrant; correct earlier assumptions and recheck affected work rather than preserving an obsolete plan. Do not preselect an implementation before observing the first run.

## P3 — Verify the revised behavior

Reproduce the observed friction with a comparable, isolated task when possible. Use the original and revised skill versions, the same task/starting environment and acceptance oracle, and record actual model/tool differences. Prefer existing [evaluation guidance](../../dev/evals/README.md) and focused regressions; include no-change, adverse and uncertain cases when relevant. If independent fresh runs are unavailable, label the review as such; do not present same-session self-assessment or deterministic tests as independent Agent productivity evidence.

Review both deltas: the original optimization and the proposed optimizer correction. Preserve the original run evidence, identify exact tested source, and run applicable checks. A subsequent real owner-requested `BDH优化` can supply additional evidence; do not self-dispatch or create a compulsory cycle.

## P4 — Closeout

Report what should be retained or discarded, what BDH itself gained, comparative evidence and unresolved risks, and whether the PR is ready for review. Keep the experiment bounded; do not turn this temporary plan into an always-active requirement. Merge only with separate owner authorization and applicable checks.

## Current state

P0 complete. The actual owner-requested run and its original provisional conclusion are preserved in the [P0 comment](https://github.com/vanishs/boxweave/pull/245#issuecomment-7468975671). P1 review complete below. P2/P2-R1 implementation and P3 scoped verification are recorded below; P4 final condensation and disposition follow. Independent Agent efficacy remains unmeasured. No merge or independent Agent productivity gain is claimed.

## P1 findings and disposition

Reviewed the original run start `3cba462b6c7d92bcaac5d63e7238bf82b2f09ebc`, candidate `27d8a8c231071acd538131ef4c9465c56b75c2bd` and v1 base `ea1bea344415590ca1f8004043f0a00f173a5bf9`. Commit comparison and exact blob readback confirm a single optional continuity reference change: two added lines, zero deletions, 458 ASCII bytes; removing the insertion restores the original text exactly. No new links, protected paths or product changes. The candidate's [required quality workflow](https://github.com/vanishs/boxweave/actions/runs/47729721119) was observed completed/success. This is evidence for that candidate, not for later heads or independent Agent usefulness.

| Finding | Disposition |
| --- | --- |
| Known PR: avoid unnecessary searches | Retain principle; direct metadata is already available and cheaper in logical calls. |
| Discovery: issue search with PR qualifier returned only #194; dedicated PR search found eight PRs | Retain general typed-discovery and identity-validation principle; keep connector-specific reproduction in the original comment, not permanent prose. |
| Merge interpretation | Retain: P1 readback reconfirmed open #245 with merged=false and a populated merge-commit SHA; merged #244 had merged=true. Use explicit state. |
| Original paragraph | Revise: optional continuity reference is appropriate; compress without weakening repository/number/head/base/state validation already present in the surrounding guidance. No new default skill rule or helper. |

The provisional replacement is 247 ASCII bytes including inserted newlines, versus 458 (46.1% smaller), not yet implemented or validated in a fresh Agent run. It expresses direct metadata for known PRs, appropriate PR discovery and returned identity validation, search misses not proving absence, and explicit merged status rather than a populated merge-commit SHA. The existing surrounding paragraph retains exact repository, head and base reconciliation.

### Cost and candidate selection

Manual count of the visible original P0 invocation trace: 21 GitHub connector calls (19 reads, one file update and one PR comment), plus two tool-schema discovery invocations. These are logical connector calls, not underlying HTTP requests or total model cost. Three reads were not needed for the eventual bounded correction: P10 comparative evaluation, the verification skill, and the extensive CI developer tools reference. The relevant task-resume skill/reference, direct PR metadata and exact-diff verification remain useful. Repeating the two search routes had reproduction value, but for an ordinary task with a known PR it would be unnecessary. No assumption that every remaining read was avoidable, or that a smaller call count alone demonstrates success.

For a known PR the observed direct route needed one metadata call; search then direct validation would need at least two logical calls, and the observed wrong-search/correct-search/direct route three. This is a route-level comparison, not a measured before/after Agent trial. The cost of the added guidance is low but its frequency of actual use and effect on future Agent behavior are unknown. Full context/output bytes, token usage, elapsed time, rework and independent Agent benefit were not reliably measured. Do not turn the 46.1% paragraph reduction or call-count model into a productivity claim.

### Revised P2/P3 focus

The primary optimizer weakness was not a missing capability but insufficiently bounded evidence selection: broad reading preceded selection of an already observable small friction. P2 should first compress the original candidate, then consider a minimal revision to the active bdh-optimize skill's Understand/Choose guidance: prioritize a concrete current observation, known exact references and narrowly relevant assets; stop expanding the search once evidence supports a useful bounded disposition; accept no change when none is justified. Existing direct-source, safety and verification obligations still apply. Do not add fixed budgets, thresholds, mandatory reports, tooling or an automatic cycle.

P3 should compare equivalent outcomes, not merely fewer reads: use known-PR lookup, genuinely unknown-PR discovery, explicit merge-state checks and a no-action/no-useful-candidate case. Reuse original P0 evidence and identify the exact revised source. Count actual logical calls and available returned bytes within a declared scope; mark missing costs unknown. Separate direct connector behavior and guidance review from independent Agent execution. No need to rerun broad historical benchmarks unless an actual changed behavior requires them.

## P2 — revised architecture and implementation

The owner emphasized both source diversity and low-cost feedback/retrieval/frequency, without returning to a burdensome BDH. Review [source diversity](https://github.com/vanishs/boxweave/pull/245#issuecomment-7469091143) and [capture direction](https://github.com/vanishs/boxweave/pull/245#issuecomment-7469140043). Distributed knowledge is not a defect. The actual P0 candidate was one connector-friction cluster, not three independent events. No global source proportions were measured.

| Option | Decision and reason |
| --- | --- |
| Unchanged optional prose | Retain for valid untagged evidence, but weak discoverability for later review. |
| Existing PR/handoff plus optional asset marker | Select. Adds only short text when a useful note is already being written; ordinary successful work needs no additional call, write or lookup. |
| Existing signal projection | Retain unchanged for selected structured reports. Source inspection shows a maximum of eight explicit files, controlled three-field notes, no asset usage census, no persistence or search. Creating files just to record every use would add avoidable cost. |
| Central index, mandatory usage log, per-use hook, scheduler or telemetry | Defer. There is no demonstrated complete client observation or high-volume retrieval bottleneck; collection and maintenance would exceed the proven need. |

The P1 paragraph is compressed from 458 to 247 inserted ASCII bytes (46.1% reduction). The ordinary Skills only offer a short optional tag inside already useful documentation. The active optimizer prioritizes current evidence and known references, permits selective lookup of historical observations, corrections, asset defects and external practices if useful, and stops searching when a bounded decision is justified. The optional evidence reference defines on-demand deduplicated counts, affected asset vs observed use, no assumed denominator, and impact/cost alongside frequency. No new script, command, file format, service, required workflow or historical migration. Existing signals.py, protected guidance, product and CI rules remain unchanged.

Actual retrieval witness: PR comment search for the original P0 heading returned #245, and the original comment was read directly. Search for RETRIEVAL_MISS initially returned no results. The [P2 pilot marker](https://github.com/vanishs/boxweave/pull/245#issuecomment-7469184659) points to the same P0 incident, not a new one. An immediate asset-marker search returned historical #192/#193 but not #245; indexing completeness, delay or query behavior is unresolved. Search is a discovery hint, not a reliable census; direct known links remain authoritative. In the selected pilot there is one distinct observed retrieval-friction incident for the affected asset; repeated descriptions and three knowledge changes do not increase its count. Actual skill-use denominator, helpful rate, overall recording coverage and independent Agent benefit are unknown.

P3 should test targeted retrieval and direct fallback, duplicate incident references, ambiguous identity and incomplete coverage, actual observed usage vs mentions, adverse and no-change cases, and the known/unknown PR routes. Compare the revised guidance with the original for equivalent outcomes and measured overhead where available. No routine capture, broad historical scan or new telemetry is required to run those checks. If the marker cannot reliably improve discovery, keep plain prose/direct evidence and revise or drop it rather than adding an index by default. Consider a small aggregation helper only if real selected-record volume makes direct counting inefficient.

## P2-R1 — bounded research, corrections and evaluation preparation

Starting head `5273c49540023f5b35d1cdaf8841f8e1bf01e457`; prior required quality workflow [47731349264](https://github.com/vanishs/boxweave/actions/runs/47731349264) observed completed/success. Research scope follows the [literature and four R1 directions](https://github.com/vanishs/boxweave/pull/245#issuecomment-7470222183). This is not new permission to collect telemetry or run background tasks.

### R1a — retrieval measurement and ordinary-task cost

Frozen selected evidence: [#192](https://github.com/vanishs/boxweave/pull/192#issuecomment-7157664834), [#193](https://github.com/vanishs/boxweave/pull/193#issuecomment-7171335596), [#245 original](https://github.com/vanishs/boxweave/pull/245#issuecomment-7468975671) and [pilot duplicate](https://github.com/vanishs/boxweave/pull/245#issuecomment-7469184659). Re-read exact comment IDs through the existing connector; original identities and bodies matched. These are intentionally selected records, not a representative sample. Three distinct historical/caller-reported observations: two positive continuity cases (both no-change, one controlled interruption) and one current retrieval-friction incident. The pilot is not a fourth incident; multiple Operation IDs in the same controlled interruption are not multiple skill uses. Neither P0 nor the marker establishes that task-resume caused the connector error.

| Observed route | Logical connector calls | Serialized connector response UTF-8 bytes | Outcome |
| --- | ---: | ---: | --- |
| Scoped PR comment search, asset ID alone | 1 | 14937 | #245, #192, #193 |
| Same search plus BDH feedback phrase | 1 | 14937 | Same three PRs |
| Original P0 heading search | 1 | 1441 | #245 only |
| Direct reads of three known original comments | 3 | 65711 | Three selected observations |
| Direct read of the pilot duplicate | 1 | 9803 | No additional observation |
| Full timelines of the three known PRs | 3 | 961073 | Selected originals plus unrelated discussion and duplicate |

The full timeline results returned 10, 61 and 5 comments respectively. For recovering these three *already known* original comments, direct reads reduced serialized response volume by 93.16% at the same logical call count. These are JSON serialization sizes observed by the orchestration caller, not network bytes, model context/token counts or elapsed time. Unknown-link discovery is a different task; search returns PRs, not matching comment IDs. Use narrow available reads where possible, and stop when the selected evidence suffices. Marker search previously missed #245 immediately after posting; it now returns it. Exact indexing delay and completeness are unknown. The stable asset ID alone worked equally well in this small cohort; no additional prefix benefit demonstrated. No new index or collection service justified. Existing signal projection still has value for selected structured reports, but creating report files just to count these three comments would add cost; no projection run or benefit claim for this corpus.

R1 correction: reduce the three ordinary skill feedback hints to a short optional asset ID and evidence reference inside existing notes, remove the special-prefix preference, and keep extended retrieval/counting guidance in the explicit optimization reference. Do not invalidate legacy markers or require re-tagging. Preserve original history.

### R1b — capability boundary and counts

| Evidence source | Available documented observation | Limit in this experiment |
| --- | --- | --- |
| [Codex advanced configuration](https://learn.chatgpt.com/docs/config-file/config-advanced) | Skill injection outcome by skill; tool invocation and timing metrics | Injection is not verified helpfulness; no actual authorized counter supplied here |
| [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage) | Native skill activation event with trigger and source; tool/usage metrics | Custom names can be masked; activation is not task success; no actual authorized event supplied here |
| [Google ADK traces](https://adk.dev/observability/traces/) and [OTel GenAI observability](https://opentelemetry.io/blog/2026/genai-observability/) | Agent/model/tool tracing and usage | No established universal BDH skill identity or access in this client |
| Current GitHub records and tool receipts | Selected comments, exact source/Operation/CI identities; tool results | Not complete client sessions, activation counts or all skill executions |

Current available connector inventory exposes no dedicated session/skill activation or trace retrieval action. No client telemetry was enabled, private session contents collected, or new persistent data created. Existing counters may be used only when actually supplied/authorized and matched to client, revision, time, coverage and population. Selected positive/friction counts are 2 and 1, not a success rate; total observed native activations and eligible-task denominator remain unknown. Do not convert file reads, mentions, search hits, masked identities, or tool calls into activations. One affected asset is not evidence of a skill failure. P3 must preserve these distinctions.

### R1c — candidate dispositions

Retain direct PR metadata and explicit merge-state correction; its root is connector discovery/result interpretation, not a product defect. Simplify optional feedback capture and target search by existing asset ID; extra mandatory prefix, full-history scan and new index are not justified by the observed sample. Retain no-change evidence from #192/#193, because effective guidance does not need a patch. Keep signal helper and historical records unchanged; no observed structured-report bottleneck. Defer native counter integration, because no authorized matching data or demonstrated integration need exists. A severe unique failure may warrant a correction even without frequency data; repeated low-impact mentions alone do not justify a change. Prefer existing assets, simplification and removal of redundant active guidance to growth. Evaluate candidate alternatives against verified outcomes, expected avoided work, recurrence, risk and maintenance cost. No numeric scoring system or fixed source quota.

### R1d — focused evaluation cases and limits

Use the existing evaluation approach described in [Testing Agent Skills Systematically with Evals](https://developers.openai.com/blog/eval-skills) and [agent evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices), not a second framework. The real evidence above already exercises exact retrieval, duplicate references, historic positive no-change cases, incomplete indexing and unknown denominator. Freeze these additional negative controls for P3; do not present them as observed independent runs: known PR should use direct metadata; genuinely unknown PR may require typed search; open PR with merge SHA must not imply merged; asset mention/read without activation event must not count as use; masked event identity must not be guessed; stale historical lesson must be checked against current source; no useful candidate must result in no change; ordinary unrelated work must not trigger BDH; conflicting same-incident observations remain visible, not counted as separate incidents. Compare equivalent verified outcomes and scoped costs with original guidance; report remaining independent activation/utility gaps. Use actual evidence or deterministic checks as appropriate, never fabricate independent Agent trials.

R1a–d research and scoped guidance corrections complete; actual independent Agent trials, hosted checks on the R1 candidate, and integrated P3 acceptance remain pending. No change to runtime code, CI rules, protected guidance, signal helper or ordinary task requirements.

## P3 — scoped comparative verification

Tested original v1 `ea1bea344415590ca1f8004043f0a00f173a5bf9` and exact P2-R1 candidate `b28ec93c504009ade02d9d454c1cc699268305de`. The candidate's [required quality workflow](https://github.com/vanishs/boxweave/actions/runs/47739076689) completed successfully. GitHub full comparison showed five commits ahead, zero behind, and seven Markdown paths only; no product, CI, protected guidance, signal implementation or eval oracle changes. A later report-only commit is not the tested candidate and needs its own applicable hosted check.

### Actual execution

Reused the existing owned research Box `d5a72ae4-7654-426b-a4de-edb5728ce788`, with a separate private temporary checkout `/tmp/bdh-pr245-p3.8eCaoX/repo` and shallow exact-source fetches. No modification of another workspace or controller. Original Operations, independently read guest exit zero and complete stdout/stderr:

| Check | Original Operation | Actual result |
| --- | --- | --- |
| Exact clean baseline and candidate `bwdev --json eval` | `0aa04b2bec8f59eb6cbf40783bc2363d` | 24/24 each, PASS |
| Compare original eval reports and measure committed skill file bytes | `f799d2c52a47e5e7177e1e138889a564` | Full parsed reports identical; 24 cases each |
| Four direct context probes and seven focused unittest modules on candidate | `ea282c8ff1296ff88685ca2ad5a31b52` | 4 query outputs inspected; 50/50 tests PASS |

Focused modules: signals 8, skill_native 10, optimize 7, paraphrases 1 (parameterized), discovery 9, resume_skill 7, ci_skill 8. Signal tests exercise duplicate projections, conflicting observations, wrong source/reference rejection and non-promotion of uncertain evidence. Optimization tests cover locator vs authorization, protected scope, no-change vs dirty candidate and stale head. The existing tests are not altered or counted as new independent Agent trials; the baseline and candidate eval runs are two executions of the same 24 cases, not 48 distinct cases.

Actual context controls: exact owner phrase BDH优化 returned only skill.bdh-optimize as an Explicit locator (no permission or effect); explanation-only and unrelated family calendar returned no asset; ordinary dirty-workspace/original-Operation continuation returned task-resume, operations and checkpoint, without the optimization skill. This checks lookup output, not external client activation.

### Connector outcomes and count controls

| Selected observation | Actual result and decision |
| --- | --- |
| Known #245 direct metadata | 1 logical call, 1817 serialized response bytes; exact head/base, open, merged=false despite populated merge SHA |
| Controlled title discovery for historical improvement PR | 1 typed PR search + 1 direct metadata read, 23753 serialized bytes combined; #193 found, exact identity and merged=true confirmed |
| Known historical comment recovery | Reuse R1 measured equivalent three-original result: 65711 bytes direct vs 961073 bytes full timelines, 3 logical calls each (93.16% less serialized response volume) |
| Re-read all four frozen P2-R1 comments by exact ID | 4 logical calls, 75514 serialized bytes, original refs and content matched; 3 distinct selected observations, 2 caller-reported historical helpful/no-change cases and 1 current retrieval-friction incident |
| Duplicate/ambiguity | Pilot refers to original P0 comment; count once. The two Operations reported for one controlled interruption do not imply two skill uses. Affected asset is not causal proof. |
| Incomplete/masked or unobserved activation data | Native activation count, eligible denominator, overall incidence frequency and success rate remain unknown. No new telemetry, trace collection or private session access. |

The title discovery task is a controlled known-oracle probe, not an independently blinded unknown-PR Agent trial. Search indexing completeness remains unknown. The counts above are for selected observations, not a global usage census. All byte numbers are scoped UTF-8 JSON serialization measured in the orchestration caller; not raw HTTP, token or end-to-end cost. No fresh full-timeline fetch was needed for the R1 comparison.

### Cost and no-change review

| Active asset | Original bytes | Candidate bytes | Delta |
| --- | ---: | ---: | ---: |
| task-resume SKILL.md | 1476 | 1564 | +88 |
| verification SKILL.md | 1861 | 1950 | +89 |
| box-development SKILL.md | 1836 | 1932 | +96 |
| bdh-optimize SKILL.md | 2473 | 2738 | +265 |
| task-resume continuity reference | 5759 | 5750 | -9 |
| optional optimization evidence reference | 4664 | 8382 | +3718 |

The three ordinary skill bodies total 5173 -> 5446 bytes (+273, about 5.28%); their brief optional hints are not a new call, required report or telemetry action. The optional evidence reference grows by about 79.72% and only needs to be read when explicitly relevant to optimization. This is a real marginal reading cost, not zero overhead. Do not assume every skill is loaded together or subtract document bytes from connector JSON bytes to claim a net token gain. Further condensation or removal of low-value guidance is a P4 review candidate if it can preserve the useful distinctions. No new automatic index, counter or script is justified by this small selected corpus.

The historical no-change cases show useful guidance with no patch needed; P3 also chooses no active-asset change after the targeted checks, rather than manufacturing a patch. P3 only records verification. Current applicability of historical observations is not established by re-reading comments; use current source and relevant new outcomes before treating them as present-version effectiveness evidence. Read-only intent, missing denominator, masked identity, severe single incident versus frequent minor friction, contradictory/stale evidence and no useful candidate were reviewed against the exact current guidance. These are source/decision-rule reviews plus the focused executable cases above, not a claim that a fresh model independently followed every instruction. No global activation or productivity score, causal speedup, token reduction or independent Agent PASS.

### P3 disposition and P4 handoff

Feasible exact-source, connector and regression verification complete; independent comparative Agent/client evaluation remains UNAVAILABLE/NOT_MEASURED in the current tool inventory. The recorded executions used the authorized existing isolated research Box; no new Box or controller setup was needed. Independent activation, complete session/skill counters, actual user interventions and end-to-end task utility are unresolved. Preserve these limitations in P4 rather than waiving or inventing evidence. Reuse the tested candidate and original results for final review, and verify the latest report-only head's applicable CI separately. No merge or publication authorized by this result.

## P4 — final condensation and merge review

Starting head `e02e4bab5acdedc1bdae582a5da8932f0ed1b37f`; P3 report-only [quality workflow 47739782774](https://github.com/vanishs/boxweave/actions/runs/47739782774) completed successfully. Full pre-P4 comparison: seven Markdown files, six commits ahead and zero behind v1. Live ruleset 26842628 remains active (strict quality-gate, PR and resolved review threads, no bypass actors); review thread list empty at inspection. No settings changes. P3's unsupported local-DNS explanation was removed from the current narrative; the original committed history and actual Box receipts remain intact.

Retain P0's direct PR lookup and explicit merge status correction, P2 selective evidence/capture, R1 narrow retrieval, optional native-counter reuse and no-change/retirement choices. Condense repeated prose rather than add new mechanisms. The daily Skills retain only brief optional existing-note tags using stable IDs; detailed feedback guidance is opt-in. The optimizer and optional evidence reference are shortened without dropping source diversity, original identity, deduplication, conflicting outcomes, incomplete denominators, client-event distinctions, privacy, cost, negative cases or protected scope. Existing signal implementation and its original projection contract remain unchanged. Provider-specific research and measured evidence remain in the prior sections and PR history, not a compulsory client integration.

| Guidance | Original v1 bytes | P3 bytes | P4 candidate bytes |
| --- | ---: | ---: | ---: |
| Three daily skill bodies | 5173 | 5446 | 5386 |
| Optimization skill | 2473 | 2738 | 2579 |
| Optional optimization evidence reference | 4664 | 8382 | 6200 |
| Continuity reference | 5759 | 5750 | 5750 |

The optional reference is 26.03% smaller than the P3 candidate; file size is not runtime token cost. Retain original P3 real retrieval comparison (93.16% smaller serialized results for three known comments at the same three logical calls) at its demonstrated scope only. No new runtime, script, reporting requirement, counter, telemetry, scheduler, automatic promotion or CI gate. The small daily text cost remains; no measured end-to-end productivity/activation gain. No full-history rescan or universal usage denominator is available.

Final disposition: suitable as a bounded documentation/knowledge improvement **if** the final exact-source checks and required current-head CI pass. No product/native/release behavior changed. Independent Agent comparison, global use frequency and actual token/time savings remain unmeasured; do not waive an owner-required independent trial or claim a general effectiveness PASS. Record exact final verification in the PR conversation, without another report-only CI-triggering commit. Leave merge to separate owner authorization and actual protection. No merge, release or self-dispatched follow-up.
