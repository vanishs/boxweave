# BDH skill-native architecture: adaptive implementation plan

Status: P11 implementation and local integrated review complete (R13); final-head hosted acceptance pending; P10 independent Agent/client evidence outstanding. Not final merge signoff.
This is the plan for this explicitly requested BDH modernization PR, not a new repository-wide mandatory workflow. Follow current AGENTS.md and product contracts. P0 must verify the baseline and revise this document before dependent implementation.

## Owner direction and invariants

- Make BDH a lightweight capability layer embedded in Skills, tools and existing engineering workflows, not a separate agent runtime or task controller. Agents should benefit during ordinary development without explicitly starting BDH. Preserve useful solve, recovery, verification and evolution capabilities rather than simply declaring everything optional.
- Keep every original BDH implementation and knowledge record recoverable and traceable within the repository. Reuse or refactor active code; preserve original versions of substantially replaced or retired implementations in an inert archival location with provenance and compatibility notes. Do not delete unused functionality solely because it is inactive, or rely only on Git history as a substitute for retaining dormant assets. Preserve raw historical knowledge and evidence while extracting corrected current guidance. Do not automatically discover, import, execute or dispatch dormant assets.
- Reorganize knowledge by actual use, not historical subsystem: concise skill instructions, on-demand references, reusable tools, regression tests, or explicit improvement candidates. Correct stale assumptions against current source and observed evidence. Historical claims are not current authority.
- Practice BoxWeave-on-BoxWeave throughout environment development, validation and product feedback. Prefer an appropriate owned reusable Box and actual layer-relative nested controller when useful; direct Git/local/CI work is valid when simpler or necessary. Never manufacture native proof or inherit outer-host privileges.
- Keep root and nested AGENTS.md, dev/BOOTSTRAP.md, product/security/operation contracts, permission and release policy, and acceptance oracles read-only for routine BDH optimization. This PR also preserves those files unless the owner explicitly authorizes a separately scoped exception. Investigate workflow/product issues, but do not silently expand the scope into product changes or weaken CI. Explicit approval is required for unrelated changes to protected guidance or policy.
- Ordinary work may capture a small, useful feedback signal from existing results. Only explicit owner authorization (including the exact request "BDH优化") opens a bounded BDH evolution task; a quotation or mention does not trigger it. No unattended self-modification, recursive improvement loop, mandatory learning ledger, paid service dependency, or new runtime daemon.
- Preserve existing Git and product authority. Use relevant checks and normal PR integration. Pending, skipped or missing proof is not PASS.

## Research basis and decisions to test

Use primary sources as design evidence, not proof of BoxWeave-specific gains. P0 should read the relevant full articles, record concrete mechanisms, applicability, tradeoffs and rejected alternatives, and verify current client support.

| Reference | Design implication to evaluate |
| --- | --- |
| [OpenAI: Harness engineering](https://openai.com/index/harness-engineering/) | Put durable knowledge and executable feedback in the repository; improve the environment instead of adding repeated instructions. |
| [OpenAI: Using skills to accelerate OSS maintenance](https://developers.openai.com/blog/skills-agents-sdk) | Use repository-native skills with targeted scripts and ordinary engineering workflows. |
| [OpenAI: Testing Agent Skills Systematically with Evals](https://developers.openai.com/blog/eval-skills) | Test discovery, activation, behavior and end results; compare against an unassisted baseline. |
| [OpenAI: Agent Improvement Loop](https://developers.openai.com/cookbook/examples/agents_sdk/agent_improvement_loop) | Derive improvements from observed failures and evals; require evidence before accepting changes. |
| [OpenAI: Iterating Development Workflows with Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex) | Keep a prioritized, evidence-driven improvement backlog and revise skills with actual feedback. |
| [Anthropic: Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) | Progressive disclosure, concise metadata, references and executable scripts. |
| [Anthropic: Writing effective tools](https://www.anthropic.com/research/writing-tools-for-agents) | Task-oriented tools, meaningful errors, bounded output and measured tool usefulness. |
| [Anthropic: Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) | Durable handoff and observable incremental progress without duplicating the host agent runtime. |
| [Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Assess outcomes, traces and independent verifiers; do not confuse tool execution with task success. |
| [Google: Building ADK agents with Skills](https://developers.googleblog.com/en/developers-guide-to-building-adk-agents-with-skills/) | Load specialized knowledge on demand; investigate portable skill discovery. |
| [Agent Skills specification](https://agentskills.io/specification) | Validate standard metadata and skill structure; platform discovery paths must be verified separately. |

No external benchmark gains are assumed to transfer to BDH. Do not import third-party code or install dependencies merely to reproduce a published architecture.

## Target architecture (hypothesis, not a fixed migration prescription)

Agent-native solve loop -> discovered task-specific skills -> shared knowledge/tools -> actual Box/Git/CI results -> minimal feedback -> explicitly authorized evolve loop -> evaluated skill/tool/knowledge improvements.

Investigate one canonical standard skill tree (initial candidate: .agents/skills/) and minimal compatible discovery for other clients. Verify actual Codex, Claude, Gemini and remote MCP-only/no-checkout capabilities rather than assume that a directory is automatically discovered everywhere. Keep one authoritative skill body, no hand-maintained duplicate copies. A remote agent can use a concise discoverable reference even when native skill loading is unavailable. Retain compatibility routes and original files until evidence supports migration; avoid new mandatory entry reads. Do not change BOOTSTRAP or AGENTS merely to advertise the new entry.

Three daily skills:
- box-development: environment discovery/reuse, layer-relative nesting, source transfer and Git, operation identity and reconciliation, build/install/upgrade diagnostics and local CI iteration.
- verification: test selection, exact CI job/run/attempt diagnosis, existing CI helpers, evidence reuse, independent acceptance and truthful completion.
- task-resume: current scope and revision recovery, dependencies and next useful action, original receipts, interruption and multi-agent handoff, continued independent work.

One explicit maintenance skill (candidate bdh-optimize): consume existing feedback, separate BDH friction from product defects/client limitations, select a bounded evidence-backed improvement or no change, implement and verify, update the active asset mapping. Absorb the useful parts of harness-improver and continuous-learning. Preserve old skills and structured protocols outside default discovery if retired. Skills may refer to existing Python helpers, references or canonical docs. Do not invent a tool where ordinary Git or an existing client tool is cheaper and equally reliable.

## Adaptive execution: required for THIS PR only

The phases below are initial hypotheses, not an immutable task queue. At the start and end of **every** phase, inspect the exact current head, new owner input, changed upstream source, actual results and remaining dependencies. At each boundary:

1. Compare the completed work with its objective, acceptance criteria and frozen baseline. State actual test/eval evidence, observed overhead, limitations and newly discovered issues; distinguish evidence from assumptions.
2. Reassess whether the current architecture and later phases still solve the owner's objective. Check whether new findings invalidate an earlier design choice, asset classification, compatibility assumption, or claimed result.
3. Update this plan in the same PR: revise the scope, sequence, implementation route, acceptance details and dependencies of remaining phases as evidence warrants. Explicitly record why a phase is retained, split, combined, reordered, deferred or replaced. Do not silently relax owner invariants or independent acceptance criteria.
4. When earlier work is wrong or suboptimal, create a named corrective slice (for example P3-R1), with affected files/decisions, root cause, expected result, regression tests and dependencies. Execute it before dependent work when blocking; otherwise insert it at the earliest sensible integration boundary with an explicit disposition. A completed phase is reopenable; preserve its prior result and superseding evidence. Revalidate affected downstream work, not just the correction.
5. Keep the next actionable step clear. Continue independent useful work during actual CI waits without invalidating tested heads or treating pending results as success. Do not create unnecessary approval gates or stop solely to report a boundary; request owner input only when required scope or authority is missing.
6. Persist material findings and the revised plan in Git/PR, using one concise decision record below, not a new mandatory ledger/tool. Do not force this process into ordinary BDH use.

Corrective work is part of the implementation, not merely a list for the final review. Reserve an integration correction pass, but do not postpone known dependency-breaking errors to it. New evidence can trigger earlier correction immediately. Final acceptance requires disposition of every material correction, explicit unresolved limitations, and revalidation of affected claims.

Decision record format: phase/revision; evidence and exact source/run references; validated or invalidated assumption; correction and regression result (or explicit pending/blocker); changes to later phase scope/order/acceptance; next action. No invented results. Reuse PR/Git evidence rather than repeatedly copying logs.

## Initial staged plan

| Phase | Scope and expected evidence | Adaptive focus |
| --- | --- | --- |
| P0 | Deep investigation: freeze current source, inventory code/docs/skills/learning/episode records/tests, dependency and entry-point graph, current GitHub workflow and CI classifications, actual client discovery, baseline helper tests and representative development measurements. Read external primary sources. Produce concrete asset map, test matrix and updated design. | Decide what actually runs today, which old capabilities help, and whether skill-native integration is feasible. Revise P1-P11 before dependent changes. |
| P1 | Establish canonical skill layout and minimal compatibility/discovery approach. Prove standard metadata, links, entry paths, fallback and no duplicate active skill bodies. Define optimization scope and protected-path checks. Preserve guidance files. | If actual clients do not discover the proposed layout, correct discovery before migrating knowledge; do not claim universal automatic activation. |
| P2 | Reconcile every historical asset: extract distinct knowledge, validate against current contracts/source, deduplicate, repair, classify and map to skill/reference/tool/test/candidate or inert archive. Preserve raw records and original code. | Correct misleading historical assumptions first; revise skill content and priorities based on the asset map. |
| P3 | Refactor box-development with concrete BoxWeave-on-BoxWeave recipes and actual owned lab reuse, bounded source transfer, exact source build/install and recovery evidence. Prefer existing helpers. | Measure real MCP round trips and developer friction. Fix P1/P2 defects exposed by native use before dependent work. |
| P4 | Refactor verification: source and native check selection, exact CI diagnostics, failure localization, evidence reuse, independent acceptance. Integrate recent CI/CD tools. Examine existing workflows for unnecessary triggering and unique coverage; separate product/CI policy changes for explicit authorization. | Compare actual failures and timing; do not weaken existing oracles or conflate development lanes with acceptance. |
| P5 | Refactor task-resume: durable Git/PR handoff, original operation/CI receipts, task dependencies and useful continuation. Reuse proven checkpoint/DAG functionality only where it adds value. | Test interruption and cross-agent continuation; remove redundant mandatory ceremony without removing useful recovery capability. |
| P6 | Consolidate high-frequency tools, improve bounded outputs, discoverability, error recovery, Chinese/English retrieval where useful and shared implementation. Audit candidate helpers and avoid duplicating recent CI tooling. | Use observed use cases to choose active tools; benchmark cost and failure rate; retain unproven implementations dormant. |
| P7 | Integrate minimal feedback into skills/tools: derive sanitized signals from existing results, PR/CI logs and explicit corrections; deduplicate and preserve source. No mandatory record per task or background collection. | Measure feedback overhead and evidence quality; separate product, platform and BDH issues; adjust P8 based on signal usefulness. |
| P8 | Implement explicit bdh-optimize entry and evidence-driven evolve loop, bounded changes, protected-path diff checks and targeted evals. Preserve old learning/evolution logic where useful. | Verify positive invocation, mention/ordinary-task negative cases, no self-dispatch and no changes to protected files. Scope check is not a universal Git access-control mechanism. |
| P9 | Reconcile old code, protocols, CLI compatibility, indexes and archived knowledge. Confirm no loss and no dormant code on default discovery/import/execution paths. Verify explicit compatibility where retained. | Fix migration omissions and dead links; prove retention with path/hash/provenance mapping and tests. |
| P10 | Run matched real-development comparisons: ordinary agent workflow, pre-change BDH, new BDH. Include implicit skill selection, Box work, CI failure, task recovery, optimization and negative cases. | Use independent outcomes, repeated feasible trials and actual cost/quality metrics; disclose unavailable environments, sample sizes and contamination. Correct regressions immediately. |
| P11 | Integrated correction/revalidation, full asset and protected-path audit, applicable checks, review and merge-readiness report. | Reopen any earlier phase whose evidence no longer holds; do not present unresolved regressions as completed. Merge only after applicable integration/owner scope. |

## Asset retention and verification design

Build a single inventory with original path, baseline blob/digest, logical capability, knowledge extracted, active destination, retained original location, status (active/supporting/experimental/dormant/historical), callers and evidence. Cover all dev implementations, original skills, scripts/tests, learning histories, historical development docs and episodes. Preserve raw data and old formats; prevent stale records from becoming active instructions. Keep dormant originals free of default imports, discovery, required execution or automatic promotion. Confirm existing public references and explicit compatibility or clearly document intended changes. Avoid moving large trees unnecessarily.

P0 establishes feasible baselines and acceptance metrics before implementation. Freeze task text, starting revisions, fixture, tool permissions, agent configuration, available context/budget, and independent outcome checks. Compare within equivalent configurations; do not claim cross-client parity. Keep product correctness and authority unchanged. Record:
- retention coverage for original code and knowledge, with traceable original versions and disposition;
- discovery/activation accuracy (including irrelevant tasks and explicit optimization);
- verified task completion, false completion, recovery, duplicate effects and interventions;
- MCP/tool calls including nested calls, token/context cost when observable, elapsed time, CI time and rework, startup/feedback overhead;
- actual native results and exact source/operation/CI identity; no invented metrics.

Desired outcomes are improved usefulness and reduced unnecessary effort without material correctness or authority regressions. Quantitative thresholds must be set from P0 baselines and agreed scope, not invented percentages. Unknown metrics remain unknown. Use deterministic regressions and actual independent trials; neither alone proves all benefits. Do not force all work into Box, manufacture evaluation evidence, or run unrelated full CI on each local iteration. Use applicable quality gates for integration.

## Phase decisions and corrections

Initial revision: R0 (planning only). No phase signed off, no implementation or runtime change made. P0 is next. All later stages remain provisional and must be revised using actual phase evidence. Retention, protected guidance, owner authority and BoxWeave-first direction are invariant unless the owner explicitly changes them.

### R1 — P0 initial evidence and downstream corrections (2026-12-06)

Evidence: [initial research and measured baseline](BDH_P0_RESEARCH.md), [exact asset census](BDH_P0_ASSET_BASELINE.json). Baseline source unchanged. The census and deterministic source checks are complete for their stated scope; P0 as a whole remains open.

- P0: complete the transitive asset/reference and caller review, historical utility review, frozen representative task matrix and feasible baseline evidence. Document unavailable client tests explicitly and bind their completion to P1 compatibility experiments; do not confuse fixtures with live agent trials.
- P1: canonical discovery candidate .agents/skills; verify Codex, Claude, Gemini and remote-only routes separately. Preserve stable IDs and explicit legacy access. Prove dormant code isolation from default imports, registration and discovery, not merely a Deprecated label. Introduce protected-path and compatibility regression cases before migration. Test plain-language optimization authorization separately from native slash-command invocation.
- P2: retain all original paths/blob identities or map them to a retained original; extract knowledge by capability and validate it against current contracts. Historical claims remain evidence, not active rules. Preserve original records and distinguish duplicate content from duplicate activation.
- P3–P5: prioritize practical Box-first environment recovery, current CI tools and exact receipt-bound handoff. Reuse working capability; no universal mandatory lifecycle. Use the successful isolated checkout baseline and the missing-time failure as a concrete early regression scenario.
- P6: address reproduced non-ASCII retrieval failure and brittle missing-asset behavior. Reuse existing tools; measure gains before introducing new machinery.
- P7–P8: derive feedback and optimization from real observed signals; explicit opt-in, bounded scope, no runtime self-modification or implied publication. Existing proposal validator requires changes for canonical skill paths and protected guidance; preserve historical implementations and test both accepted and refused paths.
- P9–P11: verify preservation using census provenance, activation/compatibility outcomes and corrected knowledge; distinguish deterministic tests from real comparative agent runs. Reopen earlier phases when evidence invalidates a decision. No claims of productivity, token savings or universal activation without observed evidence.

Next: finish P0 remaining investigation and update the phase disposition before P1. The added JSON census is intentionally machine-readable evidence; it may trigger the existing conservative full source-CI classification. Do not weaken CI merely to avoid that cost. No change to AGENTS.md, BOOTSTRAP.md or runtime behavior has been made.

### R2 — P0 phase-boundary review (2026-12-06)

See the R2 results, original operation identities, and frozen T1–T8 evaluation matrix in [BDH_P0_RESEARCH.md](BDH_P0_RESEARCH.md). Retention census expanded to 340 tracked paths. The prior R1 remaining items are superseded by this disposition, not erased. P0's feasible investigation is complete; external live activation and actual agent comparisons remain unproved because the available environment has no authenticated independent model runner. Static call/ref analysis is bounded, not a proof of all dynamic callers.

Revised sequence and dependency decisions:

| Phase | R2 adjustment and correction boundary |
| --- | --- |
| P1 | Start with a reversible vertical slice: one canonical skill (verification is the candidate), real registry resolution, compatible old path references, bounded relevant/irrelevant queries and protected-path checks. Test actual discovery where supported. Measure default imports; use lazy or explicit legacy entry points without breaking explicit compatibility. Do not bulk-move assets before this proof. If client discovery fails, insert P1-R1 and test a minimal locator/fallback; do not modify critical guidance. Then establish the three skill shells and explicit maintenance route. |
| P2 | Extract and reconcile every BDH record against the current source using the expanded 340-path baseline. Classify L012/L014 drift, old limits, two transfer REOPEN results and preserved history. Extract reusable knowledge, not past approvals or obsolete constraints. Extend census if further references appear. |
| P3 | Implement Box-first practical recipes after measuring matched source transfer/checkout/recovery tasks. Prefer existing Git and MCP; preserve original receipts and never infer guest success from operation SUCCEEDED. Retain the old transfer planner without default invocation unless equivalent utility is measured. |
| P4 | Integrate current CI run-report and verification paths rather than adding a BDH-specific CI workflow. 41 API-registered workflows are active; 34 tracked at baseline. Separate historical trigger/guard scope from actual v1 PR invocation. Any CI policy change or removal needs evidence and owner-authorized scope. |
| P5 | Restore useful task continuation from existing receipts, Git/PR and dependency logic. Test actual interruption and handoff; a structured legacy ledger is not mandatory. |
| P6 | Fix the reproduced Chinese retrieval gap, relevant skill ranking and bounded diagnostics. A typical CLI startup near 65 ms does not justify a performance rewrite. Focus on avoiding excess context and redundant calls. |
| P7 | Introduce only minimal, evidence-bound feedback from existing receipts, test results and explicit corrections. Broad audit currently emits 53,544 bytes; prefer targeted summaries with traceable originals. Retain old learning code and raw histories. |
| P8 | Implement the explicitly authorized BDH optimization entry; test plain-language request, quoted mention, unrelated work and native explicit invocation separately. Claude manual invocation metadata alone cannot provide plain-language routing. Protect guidance paths, do not rely on metadata as an authority check. |
| P9 | Validate byte-preservation, historical readability, old explicit entry compatibility and actual inactive default import/discovery/dispatch. Preserve original regression coverage; reconcile any missed asset or stale link. |
| P10 | Run feasible independent matched T1–T8 task trials (unassisted, old, revised) with source/fixture/oracle fixed. Report inaccessible clients as unavailable, not PASS. If a helper regresses actual cost or outcomes, reopen the owning phase before proceeding. |
| P11 | Revalidate every corrected downstream claim, applicable CI and source/native evidence; preserve unresolved limitations. No merge-readiness claim based solely on P0 tests. |

P1/P3/P5 must capture applicable task baseline before changing the corresponding capability. At each phase boundary update this table or supersede it with a traceable decision, and name/perform corrective slices before dependent work. P0 has not modified runtime, workflows, AGENTS.md or BOOTSTRAP.md. Next actionable phase: P1 vertical slice; retain the original Box checkout for baseline comparison.


### R3 — P1 boundary and completed P1-R1 correction

[Implementation and local acceptance](BDH_P1_IMPLEMENTATION.md) records exact source, original receipts, preserved blobs, measurements and the nested-parser regression corrected before continuing. Final code 9d126898920db08c7a4db595a860a6ecc30c51b3: 169/169 regression tests, 24/24 Eval, 5/5 doc audit tests and format pass. No protected guidance/product/workflow changes. Hosted CI and real client activation not yet accepted.

| Phase | R3 adjustment |
| --- | --- |
| P2 | Reconcile 340-path census plus P1 archive map; extract validated knowledge into canonical .agents skill bodies/references, retaining old bodies and records. No duplicate Claude procedures or automatic promotion. |
| P3 | Expand box-development shell; capture matched real Box-first baseline before transfer/helper changes. Prefer ordinary Git/current MCP and actual receipts. |
| P4 | Expand verification using current CI tools, no new mandatory workflow or unauthorized CI changes. |
| P5 | Expand task-resume with real handoff tests; keep explicit legacy routes and no mandatory ledger. |
| P6 | Repair Chinese retrieval, relevance (CI third result regressed), larger output, metadata flexibility and missing assets. Preserve exact maintenance lookup and stable aliases; measure rather than assume savings. |
| P7 | Minimal evidence-bound feedback without restoring default learning imports. |
| P8 | Connect explicit owner intent, active scope review and evidence-driven optimization; preserve historical validator/readability. Test positive and negative routing. |
| P9 | Recheck retained originals, references, inactive default imports/discovery/dispatch; fix any P2 omissions. |
| P10 | Independent matched real client/Agent trials; native discovery and plain-language/explicit activation remain unproved. Record unavailable environments, use direct fallback. |
| P11 | Current-head integration, required CI and final correction/revalidation. |

P1 locally complete. P2 next; if later evidence invalidates P1, insert P1-R2 before dependent work. Owner invariants remain unchanged.


### R4 — P2 boundary and completed P2-R1 retention correction

See [P2 knowledge reconciliation](BDH_P2_KNOWLEDGE_RECONCILIATION.md) and [asset dispositions](BDH_P2_ASSET_DISPOSITION.json). Six relevant reference documents, all 57 learning and 34 episode revisions examined via deltas/state, 340 original blob/destination checks passed. P1-R1 remains covered. P2-R1 archived the missing original index/README blobs, closing the five modified-original retention map. Local source 242bd4ac35497d02db57c759c708618413e5a5a0: 169 regression tests, 24 Eval, 5 doc-audit tests, format and 11-document focused audit passed. No historical candidate promotion, no product, workflow or protected guidance change. Historical product evidence is classified, not re-certified. Hosted integration and independent live-client activation are not claimed.

| Phase | R4 adjustment |
| --- | --- |
| P3 | Start from current native box_file_transfer support and real installed discovery; compare ordinary Git, native transfer and only a justified legacy candidate on equivalent tasks. Legacy transfer planner is explicit, not default. Retain old correctness checks, never reimplement native transfer just to preserve a BDH architecture. Include exact file modes and whole-byte verification; match prerequisites, reuse a Box and verify original effects. |
| P4 | Use existing ci_run_report, source/native planning and exact original evidence. L012 drift is preserved historical evidence, not a new gate. Check bounded reads and nonempty test oracles, no CI-policy changes. |
| P5 | Practical Git/PR/receipt handoffs first; test actual phase identity, independent work and unread output. Keep task history optional. |
| P6 | Improve Chinese and relevant ranking, context size and missing asset behavior; preserve explicit transfer/maintenance and stable IDs. Use six on-demand references rather than loading original history. |
| P7 | Capture only reusable evidence-bound signals; distinguish product/client/tool friction; preserve original observations and negative results. No mandatory ledger or full archive scan. |
| P8 | Explicit maintenance uses scope review and actual benefit evidence, not inherited old candidate authority. L014 REOPENs and stale attachments stay historical, no automatic hash updates or new episodes. |
| P9 | Revalidate all retained blobs and inactive discovery/import; extend map as new indirect assets appear. Revisit any incomplete knowledge extraction with concrete evidence, not mechanical historical rewrite. |
| P10 | Matched independent agent trials where available; keep helper correctness separate from client activation and real utility. |
| P11 | Recheck all phase corrections, exact-head CI and applicable acceptance. |

Next: P3. P2-R1 completed, later corrections reopen the owning phase and revalidate affected downstream work. Owner invariants unchanged.


### R5 — P3 phase boundary

[P3 Box-first witness](BDH_P3_BOX_DEVELOPMENT.md): exact 79,657-byte input, warm Git route, live native three-range and single-range uploads, same-Box copy, original replay and collision refusal. Native calls 15 vs 9 (40% fewer for this bounded upload route, excluding GitHub fetches/common setup and controls); not comparable full Agent efficiency. All four files independently byte/mode matched, both stages released, 340/340 retained blobs verified. Final source c18d04e3a3a822149a5e6f0f6e5ed4386772922d: 169 regression tests, 24 Eval, 5 doc-audit tests, format and 5-document focused audit passed. Native controller observed RC21; the reused non-nesting Box lacks current Go version, Make and Incus. No current-version build/installed/native acceptance claimed. Owner invariants unchanged.

| Phase | R5 adjustment |
| --- | --- |
| P4 | Integrate current CI reports and exact-head/source/native evidence; use bounded reads and inspect inner subprocess results, not wrapper status. Measure actual relevant reads with setup/controls separate. Preserve all acceptance gates. |
| P5 | Exercise original receipt continuation after a real inter-call pause, exact replay and pending independent work; prefer existing Git/PR handoff over a second ledger. No claim of crash recovery from controlled pause. |
| P6 | Fix Chinese/relevance/compact context; surface native transfer, supported copy/artifact/digest routes. Consider capability-aware Go-version diagnostic (presence is not suitability), avoiding mandatory preflight/network probes. Do not revive legacy planner as default. |
| P7 | Use bounded actual feedback: chunk quantum vs observed calls, missing prerequisites, duplicate/collision results; keep evidence scope and negative results, do not invent cost/quotas. |
| P8 | Explicit evidence-driven maintenance, no historical automatic promotion. Do not extend native transfer functionality through BDH without a concrete unmet need. |
| P9 | Revalidate retained blobs, default discovery/import/dispatch and references. Keep old planner and its original tests unchanged. |
| P10 | Matched independent Agent/client outcomes still required where feasible. Add installed-capability-specific and larger input cases only if useful; distinguish warm Git, copy and caller upload prerequisites. |
| P11 | Final current-head integration and any correction slices. Revalidate every affected claim; pending CI remains pending. |

Next: P4. No open P3 corrective blocker within the source/transfer scope; if later results invalidate route selection or the practical environment guidance, reopen P3 before dependent work. Current native install/build evidence gap is explicit and should only be exercised when the assertion needs it.


### R6 — P4 phase boundary and corrections

[P4 verification evidence](BDH_P4_VERIFICATION.md) records actual historic quality EOF failure and original native crosswalk head-association rejection, direct reporter's 35 original jobs/3 HTTP reads, private offline replay and exact current source planner. Corrected source ada5d3bd387eddae2aec88ed63afef57b5c1f6e4: 176 BDH, 125 CI tooling, 20 S2 CI gate, 15 witness map, 24 Eval and 5 doc-audit tests passed; seven documents audited with zero findings and 340/340 original blobs verified. Ten new optional existing test-family routes, no additional required gate. P4-R1 corrected a current CI guide's stale skill locator with original blob preserved; P4-R2 restored two historical anchor links and completed fixture recommendations. CI policy/workflows, protected guidance and product source unchanged. Hosted checks still pending/in progress.

| Phase | R6 adjustment |
| --- | --- |
| P5 | Recover actual PR/head, exact run/job/attempt, original Box transfer/operation and unread output; distinguish old cancelled or association-rejected runs from current failure. Test a practical continuation/handoff with independent ready work. Prefer existing Git/PR/receipt evidence, no second task controller. |
| P6 | Compact relevant bilingual discovery and context, including native transfer and exact CI diagnostic routes; avoid loading entire large reports, retain original snapshots and use bounded summaries. Consider version-aware prerequisite advice; measure actual use. |
| P7 | Use bounded actual original evidence (EOF failure, head drift, local versus hosted, read counters, transfer results). Keep negative outcomes; no routine mandatory learning record or raw log publication. |
| P8 | Explicit evidence-driven BDH maintenance with scoped review. Do not interpret historical failure, run cancellation or an optional planner as authority to alter CI, rerun or publish. |
| P9 | Revalidate all original bytes, new P4 archives, active locators/anchors, default imports/discovery/dispatch. Check that existing links do not redirect ordinary work to retired skills. |
| P10 | Independent matched agent/client trials where available; compare direct connector vs reporter and cached snapshot only at equivalent diagnostic scope, account for capture/overhead; no claim of universal savings. |
| P11 | Verify exact final PR head and applicable hosted/native checks. Group coherent validated changes before push where practical to limit superseded CI; retain original failed evidence. Investigate any genuine remaining gate failure before merge, no weakening of required proof. |

Next: P5. P4 local acceptance complete. Any material later failure reopens the affected phase. Owner invariants unchanged.


### R7 — P5 phase boundary

[P5 continuation witness](BDH_P5_CONTINUATION.md): actual prior Operation rediscovery, single batch observation of three known original receipts, controlled cross-call output recovery with distinct stdout/stderr raw byte offsets, current versus historical Git/CI identity, real same-Box RESOURCE_BUSY/NOT_ADMITTED and independent GitHub read while original remained active. Final original outputs consumed, retained file hash matched; no unresolved native effect. Optional checkpoint check now refuses independently expected task or repository mismatch before returning an outdated action; original source retained and canonical locator repaired. Final source e87459d298b1673f629e99c54fef5a2c824c5a53: 183 regression tests (including seven new cases), 24 Eval, five doc-audit tests, four-document audit and format/whitespace passed. 340/340 retained blobs; protected guidance, product and CI policy unchanged. Controlled role labels are not independent agents. Hosted integration pending.

| Phase | R7 adjustment |
| --- | --- |
| P6 | Prioritize bilingual and task-relevant discovery, native transfer and exact original CI/Operation lookup. Measure context size/ranking; use independent stream offsets and bounded summaries rather than whole output; version-aware prerequisites only when useful. Do not introduce a new task service. |
| P7 | Capture only actual reusable evidence, including refusal admission state, resource contention versus logical dependencies, exact original output availability, changed CI identity and negative outcomes. Reuse existing receipts and avoid automatic full-history scans. |
| P8 | Explicit owner-authorized maintenance; do not derive authority from work_ref, agent_ref, checkpoint, old assignment or tool advice. Preserve old protocols and bounded scope. |
| P9 | Revalidate all retained blobs and canonical links, optional checkpoint flags, absence of dormant default invocation, and all prior corrections. Extend retention map only on evidence. |
| P10 | Real independent agents/client activation and matched utility remain unverified. Separate controlled cross-call handoff from actual independent-agent/crash recovery; measure original receipt recovery, independent work and refusal handling where feasible. |
| P11 | Recheck final exact head and applicable CI/native evidence; preserve historical failures and avoid unnecessary intermediate CI triggers. No merge or publication without actual required proof. |

Next: P6. P5 completed in the feasible implementation and controlled-handoff scope. Reopen P5 if later evidence invalidates its advice; owner invariants unchanged.

### R8 — P6 phase boundary

[P6 discovery evidence](BDH_P6_DISCOVERY.md): frozen 18 queries first-result criterion 11/18 to 18/18; top-three 12/18 to 18/18; compact output 12017 bytes vs 17563 detailed (31.6% reduction at equal final results), vs 12187 old aggregate. No independent holdout, general accuracy, token or speed claim. Explicit local Go minimum check detects real 1.22.2 vs required 1.26.10. P6-R1 corrected failed-probe and external-only asset diagnostics. Final code c65636a077a0e5a8274c2496e4f3111e3408c682: 192 regression tests, 24 Eval, five doc-audit tests, six-document audit, format/whitespace passed. 340/340 original blobs preserved; no product, key guidance or CI policy changes. Hosted integration pending.

| Phase | R8 adjustment |
| --- | --- |
| P7 | Use small evidence-linked feedback from actual P3 transfer, P4 CI, P5 refusal/handoff and P6 retrieval/prerequisite findings. Reuse originals, distinguish hypothesis, local regression, actual outcome and independent utility. No mandatory ledger, automatic whole-history scan, raw log copy or network/model dependency. |
| P8 | Explicit owner-requested optimization only. Use the existing scope diagnostic, actual request/evidence, narrowly selected changes and independent regression; no promotion of stale historical candidates or query-triggered mutation. |
| P9 | Recheck all preserved blobs and active paths, malformed/missing asset behavior, explicit legacy access and actual dormant imports/dispatch. Keep the old parser/environment implementation and test coverage; repair concrete omissions. |
| P10 | Evaluate independent paraphrases, mixed/ambiguous and unrelated queries separately from the development fixture; verify real skill activation and matched client outcomes where available. Compare compact vs detailed at equal accepted outcomes and include downstream reads. Avoid overfitting the 18 examples or equating bytes with tokens. |
| P11 | Exact-head CI, applicable acceptance, correction review and preservation. No merge/release claim from local evidence alone. |

Next: P7. Reopen P6 if independent evidence exposes material routing or compatibility defects; owner invariants unchanged.

### R9 — P7 phase boundary

[P7 feedback evidence](BDH_P7_FEEDBACK.md): daily Skills now retain material observations through existing PR/handoff when useful, optional read-only signal projects up to eight selected reports. Seven distinct projections from eight selections, 193555 unique input bytes to 4536 summary bytes, median 55.2 ms; no network during projection, setup costs separate, not a lossless or end-to-end comparison. P7-R1 preserves supplied counters, observed worktree and transfer snapshot/release flags. Actual original CI failure/association, transfer receipt, local check, resource-contention classification and Doctor/retrieval results remain distinguishable. Final source 2a6712e19931e9dda7dc98682d970ad6c11bb6eb: 200 regression tests, 24 Eval, five doc-audit tests, fourteen-document audit, format/whitespace and 340/340 retained blobs passed. Original learning implementations/records and protected files unchanged. Hosted integration pending.

| Phase | R9 adjustment |
| --- | --- |
| P8 | Use current explicit owner intent, bounded existing evidence or optional signal output; no new mandatory record or historical audit. Treat projected/reported/caller-associated facts as navigation, not authority or independent validation. Define a practical choose/change/check/no-change route, use scope review and actual regressions, preserve old proposal validators and avoid automatic promotion. Test quoted/unrelated/unauthorized cases and scope negatives. |
| P9 | Audit actual normal discovery/import/dispatch and explicit compatibility, all 340 original blobs plus intermediate snapshots, historical learning immutability and canonical links. Verify signal reads only chosen files and never becomes a daily requirement. Correct actual omissions. |
| P10 | Independent held-out queries and matched Agent/client trials where feasible. Measure end-to-end accepted outcome and capture/processing/downstream costs; distinguish selected projection from complete evidence, caller note from authenticated observation. Keep unobservable client or token metrics unknown. |
| P11 | Final exact-head CI and applicable acceptance, preservation and all correction evidence. No merge/publication without required proof. |

Next: P8. P7 complete for implementation and repository-local/selected-report evidence. Reopen P7 for material new defects. Owner invariants unchanged.

### R10 — P8 phase boundary

[P8 optimization evidence](BDH_P8_OPTIMIZATION.md): observed current scope accepted seven retired implementation paths and old proposal validator allowed BOOTSTRAP while rejecting canonical skills. Preserve historical validators, use current scope and actual owner request for routine work. Explicit four-part choose/change/check/no-change route, no new executor/command/ledger. Optional exact-head and clean delivery review, actual five active paths checked with no findings (0.089 s), no-change route and protected/retired negative cases tested. Final implementation 2ac9b5f664dfbde1b407bf0ffbfe73faf7baf21a: 207 regression tests, 24 Eval, five doc-audit tests, nineteen-document audit, format/whitespace and 340/340 original blobs passed. Incoming scope snapshot retained separately. No changes to product, CI rules, protected guidance or old learning/transfer modules. Lookup is not authority; independent model intent/activation and hosted integration pending.

| Phase | R10 adjustment |
| --- | --- |
| P9 | Audit actual normal discovery/import/dispatch, retained 340 baseline blobs plus intermediate snapshots (including scope), all canonical and compatibility locators, legacy source/history access, explicit commands and references to old skill paths. Verify no automatic task/learning/evolution or signal invocation. Shared support and deterministic eval imports are distinct from dormant default task execution. Reconcile concrete omissions without deleting original bytes; revalidate affected corrections. |
| P10 | Independent held-out queries and matched client/Agent tasks if available; evaluate real owner-request versus explanation/quote/negative cases separately from deterministic navigation. Compare useful outcomes including setup, feedback and downstream reads, preserve adverse evidence. No invented performance or activation claims where clients unavailable. |
| P11 | Recheck exact final source, preservation, relevant tests and complete applicable CI/native evidence. Correct remaining failures, distinguish pending and historical observations. Report merge readiness without bypassing gates or implying publication. |

Next: P9. P8 locally complete; no automatic optimization or change to owner invariants. Reopen affected phases when material new evidence warrants it.

### R11 — P9 phase boundary and isolation corrections

[P9 retention evidence](BDH_P9_RETENTION.md): 340/340 original blobs and destination paths verified; complete v1 tree comparison confirms exactly 12 modified originals, all preserved with exact mode/blob, no deleted v1 path, plus four matched intermediate implementation snapshots. Actual ordinary helper imports exclude retired learning/evolution/work and signal; shared JSON/checkpoint validation remains, explicit legacy Eval intentionally exercises old code. Canonical headers only in normal context. Corrected current docs index/template navigation, isolated old transfer instructions behind exact original references, moved two unproven helper candidates to Explicit, classified all five original skills and archives as historical for default doc audit. Final implementation c99a2a6d3e148696cbb0670218c5b8b1a65ec4d6: 212 regression tests, 24 Eval, six doc-audit tests, focused 21-document and full 102-document audits with zero findings, format/whitespace passed. Explicit legacy audit retains expected REVIEW_REQUIRED; no historical promotion. Critical guidance, product, CI policy and original retired code unchanged.

| Phase | R11 adjustment |
| --- | --- |
| P10 | Use a separate held-out query set and matched independent Agent/client trials where actually available; check canonical/native discovery and owner intent separately from helper navigation. Include ordinary tasks, current native/CI/continuation routes and explicit legacy access where useful. Compare accepted outcomes with equal scope and count setup/downstream reads. No client or utility claims from local regressions; record unavailable environments and preserve adverse cases. Reopen P6/P8/P9 for material observed regressions. |
| P11 | Revalidate exact final source and all affected corrections, preserved complete v1 tree/modes, current docs and required hosted/native evidence. Do not equate historical audit REVIEW_REQUIRED with a new gate or rewrite its evidence. Distinguish superseded and current checks; merge only on actual applicable proof and owner scope. |

Next: P10. P9 completed for local retention, isolation and compatibility scope; independent native discovery remains unproved. Owner invariants unchanged.

### R12 — P10 local evaluation and material P6-R2 correction

[P10 comparative evidence](BDH_P10_EVALUATION.md): first new 24-query corpus (23 common scenarios) showed only 9/23 to 9/23 first and 11/23 to 12/23 top-three from original v1 to P9. P6-R2 fixes compositional bilingual concepts and generic-token noise, retains P9 code, original adverse rows and new regression. Corrected H 24/24; fresh J 12/12 versus P9 4/12 first and 7/12 top-three. H is now a regression set, J selected by same evaluator after change and not blind. Six stress probes retained two unrelated false positives: navigation is not a general intent classifier. Four actual target-file oracles: v1/P9 2/4, corrected 4/4, direct known-path 4/4 with lower overhead. Offline exact CI snapshot preserves historical failure in both versions; P3/P5 fixture hashes rechecked. Exact code cd355b19470286238a22f20fe2f114e10c880b32: 213 regression tests, 24 Eval, six doc-audit tests, 103 current documents with zero findings, format/whitespace and 340/340 original assets passed. Complete v1 tree retention unchanged (12 modified originals archived, none deleted). No independent authenticated model runner available; real skill activation, actual intent and unassisted/old/new Agent comparisons remain UNAVAILABLE/NOT_MEASURED. Do not claim P10 Agent signoff or automatically relax its acceptance.

| Remaining work | R12 decision |
| --- | --- |
| P10 independent comparison | Open evidence gap. If an authorized real client becomes available, use frozen T1–T8 and comparable source/tool/model budgets, independent acceptance and full overhead; do not tune on evaluation outcomes. No invented results or requirement for daily users to run BDH. |
| P11 | Proceed with independent final integration investigation, exact current PR source and applicable hosted/native acceptance. Recheck P6-R2 and all affected source/retention/link/default-isolation evidence, distinguish historical failures and current jobs, preserve existing required checks. Explicitly present remaining P10 real-client evidence gap in merge-readiness assessment; no silent waiver, bypass, merge or release without actual owner scope and applicable proof. |

P10 feasible local work complete. Next P11 independent work; independent Agent trial remains open and is not a passed phase criterion. Owner invariants unchanged.

### R13 — P11 integrated review and delivery boundary

[P11 integrated review](BDH_P11_FINAL_REVIEW.md): reviewed P0–P10 and old skill/helper knowledge; absorb optional-wrapper recovery, exact Git manifest/delivery distinctions, original Go log navigation and resource-aware early handoff without reviving retired protocols. Correct P10's two observed ambiguous queries and mixed-task navigation, scope timeout handling, doc-audit fixture routing, and persistent original-asset regression. No concrete P7 reporter-field mismatch found; preserve existing signal design. Retain original eval guidance and incoming P10 context/scope/verification blobs. Exact tested implementation 7034e29f410665c013b3af5c8e6efcb4d9871f54: 219 BDH (six added), 125 CI tooling, 49 S2 evidence/DAG, 24 Eval, six doc-audit tests, 104-document audit (zero findings), format and whitespace passed. Explicit doc-audit fixture actual local record matched. Complete v1 comparison: 2032 original tracked blobs, no original path deleted, all 13 changed originals retained with exact mode/blob, 340/340 inventoried originals/destinations. All previously retained snapshots and old helper/history implementations preserved. Candidate validated before advancing PR to avoid additional intermediate CI triggers. One blocked combined tool request was not replayed; actual separate checks recorded. No product, CI policy or protected guidance change.

| Remaining acceptance | R13 disposition |
| --- | --- |
| P11 exact-head hosted integration | Pending until the actual final PR revision's applicable checks complete; inspect original failure if any. Do not substitute old-head success, skip required checks or invent native proof. |
| P10 independent client/Agent comparison | Outstanding and unavailable in the tested environment; no silent waiver. Independent activation, intent and end-to-end utility remain unmeasured. |
| Merge/release | Not performed. Recheck exact PR/base, final required evidence and owner's scope before merge. Publication remains separate. |

Local implementation and correction scope P0–P11 complete; independent external acceptance above remains open. Preserve this distinction and reopen only concrete material defects. No additional daily BDH requirement.
