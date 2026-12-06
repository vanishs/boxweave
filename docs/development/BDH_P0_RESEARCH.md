# BDH P0 — initial investigation and baseline

Status: P0 in progress (R1). Source: e17381e4b21fde0116210bcb7b6bd02aa575de82 (v1, verified 2026-12-06). The PR remains planning/research only; no runtime migration or protected-guidance change is claimed.

## Source and asset census

[BDH_P0_ASSET_BASELINE.json](BDH_P0_ASSET_BASELINE.json) captures the exact paths, blob identities and sizes from the non-truncated baseline Git tree. The 253 entries comprise 100 dev assets (19 harness files, five skills, 57 learning revisions, 19 other files), 12 regression scripts, 91 named BDH/historical evidence files and 50 current integration references. Counts are the census selector's scope, not a proof that all indirect historical references have been found. All entries are marked REVIEW_REQUIRED pending semantic disposition. P0 follow-up must traverse the inbox, historical cross-references, callers and tests to expand omissions. P2 owns detailed extraction, correction and knowledge destinations; P9 verifies byte-preservation and no accidental activation.

## Executed baseline — BoxWeave-on-BoxWeave

Reused owned L0 research Box pr216-p0-research (d5a72ae4-7654-426b-a4de-edb5728ce788) with a fresh isolated checkout /tmp/bdh-pr244-p0.blvQV9/repo. Existing workspaces were not replaced. Git HEAD was verified against the above baseline; Python 3.12.3. Local session cannot resolve github.com, so clone and tests ran inside the existing Box. This was a source-tool development run, not nested controller or native product acceptance.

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

