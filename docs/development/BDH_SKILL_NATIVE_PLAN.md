# BDH skill-native architecture: adaptive implementation plan

Status: P0 underway; implementation not started (R1). Baseline v1: `e17381e4b21fde0116210bcb7b6bd02aa575de82`.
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
