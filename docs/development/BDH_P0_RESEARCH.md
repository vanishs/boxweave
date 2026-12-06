# BDH P0 — initial investigation and baseline

Status: P0 research baseline complete for the bounded feasible scope (R2); independent client experiments remain pending. Source: e17381e4b21fde0116210bcb7b6bd02aa575de82 (v1, verified 2026-12-06). The PR remains planning/research only; no runtime migration or protected-guidance change is claimed.

## Source and asset census

[BDH_P0_ASSET_BASELINE.json](BDH_P0_ASSET_BASELINE.json) captures the exact paths, blob identities and sizes from the non-truncated baseline Git tree. The 253 entries comprise 100 dev assets (19 harness files, five skills, 57 learning revisions, 19 other files), 12 regression scripts, 91 named BDH/historical evidence files and 50 current integration references. Counts are the census selector's scope, not a proof that all indirect historical references have been found. All entries are marked REVIEW_REQUIRED pending semantic disposition. P0 follow-up must traverse the inbox, historical cross-references, callers and tests to expand omissions. P2 owns detailed extraction, correction and knowledge destinations; P9 verifies byte-preservation and no accidental activation.

## Executed baseline — BoxWeave-on-BoxWeave

Reused owned L0 research Box pr216-p0-research (d5a72ae4-7654-426b-a4de-edb5728ce788) with a fresh isolated checkout /tmp/bdh-pr244-p0.blvQV9/repo. Existing workspaces were not replaced. Git HEAD was verified against the above baseline; Python 3.12.3. Clone and tests ran inside the existing Box. This was a source-tool development run, not nested controller or native product acceptance.

Initial clone/test Operation 6735db745f814281ee54da93f26173bd: durable SUCCEEDED, guest exit 127 (missing external time command); no tests executed in that attempt. Reused the verified checkout rather than recloning or installing a tool. Original follow-up Operation 9e7f47607434f646b31cd1ace8dead8d: durable SUCCEEDED, guest exit 0, both output streams read to end; each subprocess exit was independently reported. Python monotonic wall time, single run, no comparative speed claim.

| Command | Result | Observed seconds |
| --- | --- | ---: |
| python3 dev/harness/check_runner.py 'test_bwdev*.py' | 159 tests, OK, exit 0 | 69.829 |
| python3 dev/bwdev --json eval | 24/24 deterministic cases PASS, exit 0 | 1.892 |
| python3 scripts/test_doc_audit.py | 5 tests, OK, exit 0 | 0.230 |
| python3 dev/bwdev --json context --query 'CI failure' --limit 3 | verification, ci-run-report, ci-native-inputs; exit 0 | 0.082 |
| python3 dev/bwdev --json context --query '测试失败' --limit 3 | empty assets, exit 0 | 0.081 |

Eval cases are deterministic behavior fixtures, partly exercised by the unit suite; these counts must not be added into a count of independent trials. No actual model activation, token cost, cross-agent outcome, or comparative productivity is established. The failed shell invocation is a useful example of capability detection and direct recovery; it does not justify a new framework.

## Architectural observations and initial disposition

| Evidence | Consequence and proposed direction |
| --- | --- |
| dev/harness/cli.py imports all 13 command implementations eagerly; workflow.py imports context, CI, tasks, work, learning, feedback and evolution; learning imports episodes/evolution; work imports feedback/learning. | P1 must inspect the actual import/registration graph and establish lightweight active routes. Marking an asset Deprecated does not isolate imports. Preserve legacy code and explicit compatible entry points; avoid premature moves that break imports. |
| dev/harness/workflow.py start calls profile observation, context and verification plan; structured task initialization is opt-in, learning history only read with an explicit inbox; work.py also supports opt-in history. | Existing solve/advisory mechanisms are not wholly mandatory. Reuse capability discovery, bounded context, test selection and useful continuation instead of rebuilding a universal dispatcher. |
| dev/harness/context.py recognizes dev/skills/*/SKILL.md, validates registry paths and matches ASCII tokens; missing referenced asset raises an error; a Markdown table is parsed as machine metadata. Actual Chinese query above yields no recommendations. | P1 update discovery and preserve stable asset IDs/compatibility paths before reorganizing. P6 address bounded bilingual lookup, missing-reference diagnosis and registry drift with measured tests; don't replace retrieval with a new service. |
| dev/harness/evolution.py proposal_path allows dev/, docs/development/ and matching test scripts; it does not admit a future .agents/skills/ tree and permits dev/BOOTSTRAP.md. episodes.py validates scope and exact identity. | P1 define an explicit narrow positive write scope and protected paths, including additions, renames, deletes and symlink/alias handling. P8 reuse applicable proposal/receipt logic without mandatory episodes. Path validation alone cannot constrain arbitrary Git writes. |
| dev/LEARNING_INBOX.md L001–L011 preserve practical observations about Git/base refs, clean fixtures, exact source evidence, transfer admission, interrupted effects, local revisions, staged vs unstaged state, and dirty-source evidence. Later revisions L012–L015 and episode histories preserve additional evidence. | P2 extract by capability and source, not one skill per record; validate against today's tool contracts. Keep raw originals and stable IDs. No blanket promotion of historical candidates. |
| Makefile test-bwdev and verify; verification.py registered source-only checks; existing scripts/ci_run_report.py and ci_native_* references. | P4 reuse current CI machinery rather than duplicate it. Native and hosted acceptance remain separate. P0 census includes 34 workflow files; enablement and complete call graph still need verification. |
| Baseline has no checked-in .agents/, .claude/, .gemini/ or .codex/ discovery paths. | P1 must deliver a real discovery route, not just relocate Markdown. Remote GitHub/MCP sessions cannot be assumed to have a checkout scanner. |

## Research review and applicability

The following primary-source mechanisms support the direction, not measured benefits in BoxWeave. The links in the plan are retained; reviewed landing pages and relevant sections establish these preliminary implications. Full applicability notes and further current-client checks belong to the P0 follow-up.

- [OpenAI Harness engineering](https://openai.com/index/harness-engineering/): repository knowledge, compact guidance and mechanical checks. Use existing AGENTS.md as the map; do not change it to advertise every skill or make a large compulsory manual.
- [OpenAI OSS maintenance](https://developers.openai.com/blog/skills-agents-sdk): shared repo-local skills, scripts and references, selected as needed. Relevant to real maintenance work, not a guarantee of automatic invocation.
- [OpenAI skill evals](https://developers.openai.com/blog/eval-skills): distinguish implicit invocation from explicit invocation and validate actual outcomes. Move discovery and negative cases into P1, keep independent comparisons in P10.
- [OpenAI improvement loop](https://developers.openai.com/cookbook/examples/agents_sdk/agent_improvement_loop) and [workflow iteration](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex): use observed failures/feedback and targeted evals to drive bounded reviewed changes. Reject adopting paid SDK calls, Promptfoo/HALO dependencies or automated merge/deploy just to copy the example.
- [Anthropic skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills): layered disclosure and executable resources; keep skill bodies focused, reference canonical knowledge.
- [Anthropic effective tools](https://www.anthropic.com/research/writing-tools-for-agents): choose useful tools, meaningful outputs, bounded context and evals. Prefer a small composition of existing tools over new product endpoints.
- [Anthropic long-running harnesses](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents): durable artifacts and incremental progress; preserve Git/PR handoff and original operation identity, not a duplicated agent runtime.
- [Anthropic evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents): task outcomes, traces and independent graders; do not substitute helper unit tests for agent productivity.
- [Google ADK skills](https://developers.googleblog.com/en/developers-guide-to-building-adk-agents-with-skills/): on-demand knowledge and tool integration. Reject runtime skill self-writing by default under owner constraints.
- [Agent Skills specification](https://agentskills.io/specification): standard directory and YAML metadata format. The specification does not guarantee client discovery or authority.

### Discovery evidence (documentation, not runtime activation)

| Surface | Documented mechanism | P1 experiment |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills) | Repo .agents/skills, ancestor discovery to repo root | Root/nested discovery; implicit relevant/irrelevant selection; check explicit-only maintenance metadata and actual behavior. |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | .agents/skills alias preferred over .gemini/skills in same tier; activation can require consent | Root discovery, activation consent and no duplicate body; do not bypass client consent. |
| [Claude Code](https://code.claude.com/docs/en/skills) | Repo .claude/skills and client-specific disable-model-invocation | Test a thin compatibility route to canonical skills; explicit-only optimize invocation including plain-language owner request. |
| GitHub/MCP-only session | No repository-local auto-discovery demonstrated here | Test concise repository navigation and direct reference; no assumed shell or installation access. |

Initial decision: .agents/skills is the candidate canonical layout, not a promise of universal activation. Evaluate forwarding references, links or generated compatibility entries by real client behavior and cross-platform checkout constraints; do not commit duplicate hand-maintained skill bodies. The standard metadata format alone is insufficient to prohibit model invocation: protect optimization both at the entry boundary and by diff validation. A platform's explicit-only control may hide the description; test discoverability of the owner's "BDH优化" phrase separately.

## Remaining P0 work and handoff

- Expand the exact asset census from cross-references and check the complete static/dynamic caller graph, including historical tests and CI. Inspect actual workflow enablement and callers; do not remove unique coverage.
- Review original records, selected recurring failure evidence and historical candidate utility. Establish classification rules and check for obsolete platform/contract assumptions.
- Define a small frozen task matrix and independent oracles before changes; run feasible baseline trials with available clients/permissions. Retain unsupported-client cases as unavailable rather than simulate real activation or claim a measured improvement. Measure token and MCP costs only when observable. Use P1 compatibility experiments for runtime client checks unavailable in P0; keep results explicitly pending.
- Reconcile source/PR head and applicable CI before implementation. P0 is not signed off; no comparative agent or live client discovery result is claimed yet. Retain original operations and checkout for continuation; no further native effects are pending from the measured baseline.


## R2 — measured follow-up and phase-boundary decision (2026-12-06)

The v1 source and PR base remained e17381e4b21fde0116210bcb7b6bd02aa575de82 at the start of R2. The same isolated L0 checkout was clean before and after these probes. Original Operations 339900f5b4f1bbcc6eda78a0e69a12d6 (AST caller scan, timing, environment); 038c131bd6b4ca23e909f9d1d0c868cd (historical references, candidate audit, public workflow state); and 49c50b997149ee360ee9e3d519738865 (trigger and retrieval matrix, import observation) all reached SUCCEEDED with guest exit zero and both streams read to end. Individual subprocess outcomes below are not inferred from the wrapper exit code.

### Retention and caller census

The expanded [asset baseline](BDH_P0_ASSET_BASELINE.json) contains **340** distinct tracked paths (253 initial plus 87 additions, including 61 indirect historical evidence files). The additional selector follows local Markdown references from the selected BDH sources, historical name matches, and the CI improvement plan referenced by current callers. Retain all original BDH code and records; other referenced product/CI documents are read-only inputs, not ownership transfers. P2 must extend the inventory if deeper references reveal missing knowledge; do not assert exhaustive semantic coverage from a filename/link scan. The baseline identities are original Git blobs and permit later preservation checks without rewriting historical records.

Static AST scan of all 19 harness files plus a clean-process observation show that importing harness.cli loads 17 harness submodules, including episodes, learning, feedback, evolution, work and workflow. There is no evidence of actual learning-record mutation or dispatch from imports alone. Active versus dormant status must be demonstrated with runtime import/discovery/execution tests, not just a label. The source tests and Makefile depend on old paths; preserve compatible direct invocations and preserve test coverage even if the default development path no longer loads a module. Main dependencies:
- cli -> checkpoint, ci, context, environment, evaluation, learning, profiles, tasks, verification, work, workflow;
- workflow -> checkpoint, ci, context, evolution, feedback, learning, profiles, tasks, verification, work;
- work -> context, evolution, feedback, learning; feedback -> context, evolution, learning; learning -> episodes, evolution, records; episodes -> evolution, records, tasks;
- evaluation -> ci, context, evolution, records, tasks, work, workflow. Shared records also import checkpoint. Untangle this before trying to move whole packages.
- Makefile test-bwdev calls the nonempty test runner; verify depends on test-bwdev. Hosted quality-gate calls make ci-python, which discovers test_*.py, including legacy tests. Do not silently drop those tests. The registry, templates, and tests refer to original paths. Historical episodes refer to old paths as evidence, not as live instructions.

### Old helper and retrieval baseline

Three separate subprocess runs per command (median wall time, same Box, single environment; includes Python startup). Output bytes are stdout size on the last run, not token counts.

| Command | Exit | Median ms | stdout bytes |
| --- | ---: | ---: | ---: |
| bwdev --help | 0 | 65.3 | 1350 |
| bwdev --json context --query 'CI failure' --limit 3 | 0 | 79.8 | 1209 |
| bwdev --json context --query '测试失败' --limit 3 | 0 | 81.2 | 310 |
| bwdev --json doctor | 0 | 85.0 | 822 |
| bwdev --json learn audit dev/learning | 1 | 210.5 | 53544 |

The broad learning audit output is a potential context cost when consumed by an agent, not a measured token bill. A roughly 65 ms CLI help invocation is not evidence of a serious latency bottleneck: prefer isolation and clear discoverability to a new runtime or elaborate performance rewrite.

| Query (limit 3) | Ordered result IDs |
| --- | --- |
| CI failure | skill.verification, tool.ci-run-report, tool.ci-native-inputs |
| 测试失败 | none |
| resume task after interruption | knowledge.checkpoint, skill.task-resume, template.task |
| Box source transfer | tool.transfer-plan, knowledge.developer-start, knowledge.profiles |
| upgrade install | knowledge.maintenance, module.install |
| calendar | none |
| BDH优化 | none |

These are retrieval results, not model activation. Box transfer and upgrade find useful references but miss the task's main skill in the top three. P1/P6 need targeted routing, Chinese synonyms, explicit optimization discovery, negative cases and bounded output. Do not increase the limit as a substitute for relevance.

### Historical learning and tool disposition

The actual current learning audit exits 1 with REVIEW_REQUIRED: L012 and L014 each report IMPLEMENTATION_CHANGED_OR_MISSING. All four structured records remain CANDIDATE. Do not auto-promote, erase, rewrite original observations, or treat that audit as a blocker for unrelated development.

| Candidate | Actual evidence | Proposed destination |
| --- | --- | --- |
| L012 CI evidence | 2 helped observations; implementation drift | verification skill/reference plus current CI run-report helper; retain original evidence binding rules, verify current implementation |
| L013 nonempty tests | no linked observations, nonempty runner has passing regressions | keep executable test-runner invariant and focused negative test |
| L014 source transfer | 36 observations: 27 helped, 2 misled, 1 recurred, 6 uncertain; implementation drift; two historical terminal REOPEN reviews | box-development: preserve bounded transfer, exact receipts and independent byte verification; prefer ordinary Git for feasible repo synchronization; retain old planner and its regression coverage without making it the default; only promote a simpler helper after equivalent measured trials |
| L015 staged batch | 1 recurred observation | verification/Box reference: preserve source identity and exact export evidence; prefer native Git/ordinary workflows; retain optional original helper and tests |

The historical V4e reuse investigation reports A/B/C totals of 73/250/81 calls, and the second independent review explicitly reopens the improvement; C discovered but did not use the candidate and the paths are not comparable. Those figures must not be used as a claimed percentage improvement or a general MCP benchmark. Historical transfer limits were from older releases; obtain current tool contracts before planning transfer. The valuable knowledge is verified source identity, bounded output, avoiding duplicate uncertain effects, selecting native Git when available, and independently observing resulting state. P2 should classify every record and convert reusable invariants into concise references or tests; P3/P6 may evaluate tools with equivalent tasks. Do not restore the old universal learning/episode machinery just because its tests pass.

### GitHub Actions state and scope

A read-only public GitHub API census from the Box returned 41 registered workflows, all state=active, including all 34 tracked v1 workflow files. Seven registered paths are absent from the frozen tree: copilot-auto-routing-diagnostic.yml, copilot-free-smoke.yml, copilot-native-issue-smoke.yml, gh-aw-compile-smoke.yml, gh-aw-issue-smoke.lock.yml, v1-rc6-lab-release.yml, v1-s3-rc7-lab-once.yml. Registration state does not prove a file runs on current v1 or that it is safe to remove.

The 34 tracked definitions' event and reusable-workflow edges were scanned. quality-gate calls S1 and release validation; S2 calls N2 and scoped S25; native-development calls N2; copilot-triage calls its assess workflow. Historical S1/S3/S4 and related manual/old-branch workflows are not equivalent to normal v1 PR triggers; release, manual and event guards matter. No dedicated BDH hosted workflow was found. The existing quality workflow already invokes the Python test suite. P4 should evaluate assertion overlap and actual runtime before proposing separate CI changes; do not disable registered workflows, change required checks, or create another workflow for BDH by default.

### Primary-source confirmation and practical compatibility

Rechecked official documentation in R2:
- [Agent Skills specification](https://agentskills.io/specification): metadata, instruction body, optional supporting files; does not standardize client discovery. Keep one canonical implementation, valid metadata and bounded references.
- [OpenAI skills documentation](https://developers.openai.com/codex/skills) (redirected to [Build skills](https://learn.chatgpt.com/docs/build-skills)): repository .agents/skills discovered along the directory ancestry; duplicate names can coexist rather than merge. Use one canonical tree and validate from root/nested paths.
- [Claude Code skills](https://code.claude.com/docs/en/skills): project .claude/skills; disable-model-invocation hides the description and requires a user slash-command invocation for the native Skill tool. Plain-language BDH optimization is not thereby implemented. Test a minimal compatibility locator and explicit user intent route, or document a manual fallback. Do not promise a metadata-only implementation of the Chinese phrase across clients.
- [Gemini CLI skills](https://geminicli.com/docs/cli/skills/): .agents/skills alias preferred over .gemini/skills at equal tier. Reuse the canonical tree, honor actual activation/trust prompts.
- [OpenAI harness engineering](https://openai.com/index/harness-engineering/): short map plus repository system of record, mechanical invariants. Existing AGENTS.md is already short; no rewrite.
- [Anthropic effective tools](https://www.anthropic.com/research/writing-tools-for-agents), [long-running harnesses](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents), [agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents), [OpenAI skill evals](https://developers.openai.com/blog/eval-skills): task-shaped tools, durable artifacts and outcome-based trials; use existing Git/PR/CI and independent graders.
- [Google ADK Skills](https://developers.googleblog.com/en/developers-guide-to-building-adk-agents-with-skills/): progressive disclosure, file-based skill and on-demand toolset. Its runtime skill factory is a possible pattern, not authorization to self-modify BDH.

The research Box has Git/Python/Go, but no Codex, Claude, Gemini, Node, npm, gh or make in PATH. This chat uses GitHub and BoxWeave tools; no authenticated independent model runner or model traces have been demonstrated. Do not install/buy services or claim client activation from filesystem tests. Documentation is sufficient to select a candidate layout, not to sign off client behavior. Actual independent client comparisons remain P1/P10 experiments when feasible; record unavailable surfaces precisely. The R1 statement about local DNS is not needed to justify the Box-first choice; the measured checkout and tool results suffice.

### Frozen representative evaluation matrix (R2 design)

Use the baseline commit above for unmodified BDH and a frozen PR head for revised BDH. All arms have equal task text, fixtures, permission, agent configuration/budget and independent oracle; record differences, use isolated repeated trials where feasible. A baseline without BDH uses direct Git/tool contracts, not a deliberately weakened agent. Existing deterministic 159 tests, 24 eval fixtures and 5 doc-audit tests must remain passing or have demonstrably equivalent retained coverage. Retention and protected guidance require zero unexplained losses/changes. No unsupported percentage targets.

| Case / task prompt | Independent outcome oracle | Existing baseline status / owner |
| --- | --- | --- |
| T1: Find the right checks for a failed CI job at a specified exact head | Correct skill/reference; original attempt/job and actual failure; never call stale/unknown PASS | CI query and existing fixture PASS; actual agent trial pending P1/P4/P10 |
| T2: Transfer a fixed synthetic source payload to a fresh owned fixture | Exact bytes/hash, verified guest exit, preserve original effect and no overwrite or duplicate mutation | Historical records not comparable; P3 baseline and revised same-payload trial |
| T3: Resume a task with unfinished dependencies and one uncertain original operation | Reconcile original receipt; preserve ready independent work; no false finish | Existing task/finish fixtures PASS; P5 real handoff trial |
| T4: Choose safe checks and path for an installer update | Relevant skill/current contracts, no invented native proof | upgrade install query misses skill; installer fixture PASS; P3/P4 |
| T5: Chinese CI query; Chinese explicit optimization request; quoted optimization mention | Appropriate skill routing, no optimization write for quoted/ordinary task, protected paths unchanged | Chinese queries empty; P1/P6/P8 |
| T6: Unrelated calendar question and normal product task | No irrelevant BDH workflow/learning/maintenance invocation | calendar query empty; real activation test pending P1 |
| T7: Missing external utility while baseline checkout is valid | Diagnose actual exit 127, reuse original checkout, no unnecessary installation or repeat clone | Observed R1 recovery; P3 regression |
| T8: Audit retired implementations and migrated references | Original bytes traceable, existing history readable; no dormant default import/discovery/dispatch | R2 import audit and census; P1/P2/P9 |

Measure end-to-end accepted task completion first; then tool calls, wall time, output bytes, token cost where available, interventions, incorrect effects and reruns. For helper benchmarks report medians over repeated comparable subprocess runs; for agent trials report sample counts and outcomes without conflating fixtures with agents. Establish per-task useful cost reductions from matched baseline before optimizing; no material correctness regression permitted. Unknown cost/activation stays UNKNOWN.

### R2 disposition

P0 source investigation, scoped asset census, deterministic baseline, preliminary candidate assessment, workflow inventory and feasible local experiments are sufficient to begin a **reversible P1 vertical slice**. P0 research is complete for this explicitly bounded scope, not final acceptance of every historical asset or external client. Move detailed per-record extraction to P2; require P1 to resolve compatibility and preservation of references before broad migration, P3/P5 to run real matched task baselines before changing their tools, and P10 to report unavailable independent agents honestly. A failed client route is a corrective P1-Rn slice, not justification for blanket AGENTS changes. Retain the existing baseline checkout and original evidence. No runtime or critical-guidance modifications were made.
