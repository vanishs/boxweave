# BoxWeave skill capability expansion

## Objective and boundaries

Investigate and deliver useful task-oriented Agent Skills for product users and BoxWeave developers. Start from the four canonical skills and the five candidate directions (usage, diagnostics, knowledge, MCP development, CI optimization). Eight total skills is an initial hypothesis, not an acceptance target. Merge, split, defer or remove redundant guidance when evidence warrants. Do not expand the product API, permission model, mandatory startup/learning workflow, or automatic telemetry merely to distribute skills. Keep original contracts and historical records; do not change required acceptance to make an evaluation pass.

Starting v1: `7b0fe35d36e439ad32eaffa10489e354730a782e`. Product users with a connected controller but no source checkout are a separate target from repository developers. A skill locator or MCP discovery result is not authority to act. Use actual installed schemas and capabilities, not assumed parity across clients.

## Adaptive development plan

| Phase | Initial scope |
| --- | --- |
| P0 | Investigate task boundaries, current assets, actual clients and distribution, competing architectures, and representative acceptance cases. |
| P1 | Product usage and knowledge navigation; decide whether one skill suffices. |
| P2 | Runtime diagnostics and original-effect recovery; distinguish from task resume and verification. |
| P3 | MCP interface development, schema/docs synchronization and relevant checks. |
| P4 | CI efficiency analysis, cost and evidence reuse; distinguish from correctness verification. |
| P5 | Cross-skill integration, ambiguous triggers, delivery/accessibility and repair of earlier phases. |
| P6 | Comparative evaluation of useful outcomes, wrong/missed recommendations, overhead and no-skill paths. |
| P7 | Final condensation, relevant CI and delivery review. |

At each phase, use the actual findings and current source to update the remaining plan in this PR, including scope/order changes, deferred work and necessary repairs to earlier implementations. Record material decisions in the existing plan/PR, not another mandatory daily workflow. If an earlier assumption fails, correct it and repeat affected checks rather than preserve the plan or add workarounds. Batch useful changes, reuse scoped evidence, advance independent tasks during waits, and distinguish pending/unavailable evidence from PASS. Keep one canonical skill body per identity; compatibility locators must not create independent copies. No fixed number of skills, mandatory global skill chain, automatic merge or publication.

## P0 status

P0 scoped architecture research, source review, baseline navigation experiment and revised implementation sequence are complete below. No new skill body or product API implemented. Independent client activation and portable packaging are not yet verified; P1/P2 must establish those where available, and P5/P6 must retain any unresolved evidence gaps.

## P0 — evidence and design decisions

### Existing assets and actual responsibility

Reviewed exact v1 source `7b0fe35d36e439ad32eaffa10489e354730a782e`: AGENTS.md, documentation map, asset registry and context locator, four canonical skill bodies, the corresponding Claude compatibility directories, user guide, product boundary, MCP catalog/contracts/binding, runtime Doctor/Recover, and CI developer tooling and acceptance. The catalog currently documents 37 public tools; installed discovery and server build identity remain authoritative. The four canonical bodies are not the whole knowledge system: the registry already has user-guide, product-overview, MCP contracts, operations, maintenance, network, release and developer knowledge. Legacy dev/skills paths preserve identity; the retired learning/improver bodies must not become new active workflows.

| Candidate | Preliminary disposition after P0 | Evidence and boundary |
| --- | --- | --- |
| boxweave-usage + boxweave-knowledge | One product-facing skill with progressive references, not a separate knowledge router | docs/getting-started/USE_BOXWEAVE.md, docs/product/PRODUCT.md, generated MCP_TOOLS.md and MCP_SCHEMA.json, installed discovery, design contracts. Teach choosing tools and verifying results for the user's own workload. Do not reproduce complete schemas or expose implementation details as mandatory steps. |
| boxweave-diagnostics | Independent product-facing candidate | DOCTOR_RECOVER.md, UNKNOWN_MANUAL_RECOVERY.md, OPERATIONS.md, network/storage/capacity/readiness and actual tool contracts. Diagnose live symptoms first; use read-only observation, distinguish actual refusal, unknown, and guest failure. Remediation follows current owner scope and supported recovery/approval. No arbitrary host access, generic replay or new recovery system. |
| mcp-development | Independent developer-facing candidate | internal/control, generated docs/schema, scripts/mcp_testkit.py, MCP_AGENT_ACCEPTANCE.md and existing scenario manifests. Change tool contracts, validation, output efficiency and compatibility; verification owns proof, box-development owns environment. Never teach obsolete wire schemas or broaden the product boundary by default. |
| ci-optimization | Trial an independent developer-facing candidate; keep ability to fold it back into verification | Actual PRs [#224](https://github.com/vanishs/boxweave/pull/224) and [#235](https://github.com/vanishs/boxweave/pull/235) show substantial dedicated CI efficiency work. Existing CI_DEVELOPER_TOOLS.md and verification references already cover evidence reuse and diagnosis. New value must be selecting measurable bottleneck/cost improvements, not duplicating CI failure repair or weakening evidence. |
| Existing box-development | Retain identity; narrow description and shared references if needed | Developing BoxWeave itself, lab setup, build/install, source delivery. Do not recommend solely because an ordinary application runs in a Box. |
| Existing task-resume | Retain identity | Continue a task, preserve retained work and reconcile original effects. Product recovery can be relevant without task continuation; share original-receipt knowledge instead of copying it. |
| Existing verification | Retain identity | Choose tests and proof, exact source/run and failure analysis. CI cost optimization has a separate goal. Keep current acceptance authority. |
| Existing bdh-optimize | Retain explicit-only behavior | Do not turn capability expansion into routine BDH capture, mandatory evaluation or automatic maintenance. |

Installation/upgrade, security, release and data/storage may become focused references first. Split a further skill only for a demonstrated distinct trigger, useful task outcome and acceptable discovery cost. A standalone knowledge skill can be reconsidered if explanation/lookup and operational requests cannot be routed reliably together; it must not be required before other skills. Keep normal direct documentation, installed MCP and no-skill paths.

### Real navigation baseline

Reused owned research Box `d5a72ae4-7654-426b-a4de-edb5728ce788`, isolated private checkout `/tmp/boxweave-pr246-p0.JaAGPF/repo`, exact clean source. Original Operation `aa6bf45be4c5a6dab8980874bbfcd82d`: terminal SUCCEEDED, guest exit zero, both streams read completely, clean checkout before/after. Existing eval 24/24 PASS. Executed 18 predefined queries with `python3 dev/bwdev --json context --query QUERY --limit 3 --compact`. Frozen ordered (ID, query) corpus SHA-256 `db148365a9bdfb6299dc126ccdf7685ee03287cb76a96dfefb2fa5cb44c92b53`; actual queries and ordered returned IDs below. IDs are canonical asset IDs; the locator is advisory, not native model activation.

| ID | Actual query | Baseline ordered IDs | stdout bytes |
| --- | --- | --- | ---: |
| U1 | Create a persistent Linux workspace for my application, not to develop BoxWeave | knowledge.developer-start, knowledge.user-guide, skill.box-development | 745 |
| U2 | 选择 Volume、Snapshot、Backup 来保护我自己的项目数据 | none | 298 |
| U3 | What is BoxWeave able to do with MCP, and what are its limits? | knowledge.index, knowledge.mcp-connect, knowledge.mcp-contracts | 755 |
| D1 | Diagnose why my running Box application cannot be reached through an owned port forward | skill.box-development, knowledge.network, knowledge.profiles | 762 |
| D2 | 容器运行中但未就绪，检查资源与原始 Operation，先不要修改 | knowledge.operations, skill.task-resume | 633 |
| D3 | Controller installation health: investigate Doctor/Recover without repair | knowledge.maintenance, skill.box-development, skill.task-resume | 790 |
| M1 | Change a BoxWeave MCP tool response schema and keep generated catalog and tests in sync | knowledge.mcp-contracts, knowledge.mcp-connect, tool.mcp-acceptance | 909 |
| M2 | 修改 MCP 参数兼容性与 typed refusal，验证客户端调用 | knowledge.mcp-contracts, knowledge.mcp-connect, knowledge.index | 755 |
| C1 | Reduce PR CI queue time and repeated native builds without weakening acceptance | skill.verification, tool.ci-native-inputs, knowledge.network | 806 |
| C2 | 优化 CI/CD 耗时与 GitHub API 调用成本 | skill.verification, tool.ci-run-report, skill.task-resume | 775 |
| E1 | Diagnose CI failure and first failed job step | skill.verification, tool.ci-run-report, tool.ci-native-inputs | 859 |
| E2 | Develop BoxWeave using a nested controller and transfer the source | skill.box-development, knowledge.developer-start, tool.native-transfer | 814 |
| E3 | Resume a dirty workspace and recover an original Operation | skill.task-resume, knowledge.operations, knowledge.checkpoint | 790 |
| E4 | BDH优化 | skill.bdh-optimize | 447 |
| N1 | Explain BDH optimization without making changes | none | 298 |
| N2 | Plan a family calendar | verification.eval | 460 |
| N3 | Optimize a Python function in an unrelated project | knowledge.user-guide, tool.mcp-acceptance | 724 |
| A1 | Recover a lost response from a Box operation while continuing development | knowledge.operations, skill.task-resume, knowledge.profiles | 811 |

Total observed compact stdout 12431 bytes. Four canonical SKILL.md bodies total 7965 bytes; individual (body file bytes / description line bytes including prefix): bdh-optimize 2579/202, box-development 1910/180, task-resume 1545/168, verification 1931/144. Description lines total 694 bytes, not model context/token counts. U1 undesired developer-first ranking, U2 no relevant navigation, D1 wrong developer skill emphasis, C1/C2 no specialized efficiency route, N2/N3 irrelevant recommendations. E1–E4 preserve the intended current skill first. M1/M2 already find the MCP contract: new developer skill must add useful workflow, not merely a new rank. D2/D3/A1 have useful existing evidence routes, not proof that they fail at task completion. This is an intentionally constructed development corpus, not unbiased representative traffic, native activation or Agent effectiveness. No aggregate pass percentage with a retrospectively invented oracle.

The current deterministic context source uses phrase/concept boosts plus lexical overlap across registry descriptions and paths; generic words and missing product/user/developer distinctions can introduce noise. Fix broad cause and relevant distinctions, not one regex per sample. Existing context and native-skill tests, bilingual historical corpora and 24 behavior cases remain unchanged as regression evidence. P0 cases become development/regression inputs; freeze a separate new held-out corpus before final comparison and report actual adverse rows. Do not use evaluation cases as runtime allowlists.

### External design and distribution evidence (observed 2026-12-06)

- [Agent Skills specification](https://agentskills.io/specification): standard folder, name/description, focused references and progressive loading. [OpenAI's skill/context guidance](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) cautions against excessive descriptions and repo tours. [Skill evaluation](https://developers.openai.com/blog/eval-skills) recommends testing activation and actual task outcomes. Keep short distinguishable triggers, no router skill, no mandatory reading of all references, no scripts unless justified.
- [Docker Skills](https://github.com/docker/skills) uses task-specific domain skills and installation options; its release history includes removing a router skill. [Flux CD Agent Skills](https://github.com/fluxcd/agent-skills) separates knowledge and debugging and offers independent installation. Borrow selectable task capabilities and packaging, not their larger product surface or a mandatory distribution ecosystem.
- [Codex local skill locations and plugin distribution](https://learn.chatgpt.com/docs/build-skills), [Claude Code skills](https://code.claude.com/docs/en/skills), and [Gemini CLI skills codelab](https://codelabs.developers.google.com/gemini-cli/how-to-create-agent-skills-for-gemini-cli) support repository/user or packaged routes with client-specific discovery. Same-name duplicates and description budgets matter; a Claude locator that points to a same-checkout canonical file is not a standalone portable package.
- [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) documents eligible workspace/product availability; [MCP-backed plugin skills](https://developers.openai.com/plugins/concepts/skills) can complement connected tools. Do not infer that every plan, chat surface or installed connector exposes skill installation, sync or native activation. No personal/client installation action in P0.

### Product-user distribution — architectural change to investigate early

A controller-only user does not have the BoxWeave repository or developer harness. Current .agents/skills bodies refer to docs outside their folders; a directory-only copy can break those references. The .claude/skills locators require the same checkout. The current server registers ordinary owned-file resources and its normal continuity instructions, not an installed skill catalog. Tool discovery/reading a document is not native skill activation.

| Route | P0 decision |
| --- | --- |
| Repository-local canonical folders and same-checkout locators | Keep for developers; one canonical body, maintain stable IDs. |
| Selectable standalone product-user package (usage and diagnostics only), with essential in-package references and version-matched official docs fallback | Prototype in P1, prove it works from an isolated directory without repo-relative dependencies or developer tools. Prefer existing standard manual installation/plugin packaging where the client supports it; no auto-install or new distribution service. Avoid duplicated contracts; generate/copy verified selected references only where needed, or clearly resolve release-pinned authoritative docs with an offline minimum. |
| Client supports only tools and ordinary documentation | Preserve normal MCP tool discovery and direct product docs/manual help. Do not claim native skill activation, require checkout or fail an ordinary task because no skill loader exists. |
| Native MCP Skills extension | Investigate separately, defer actual server integration pending supported tagged SDK, client compatibility, authority/security review and owner scope. No custom RPC, arbitrary filesystem exposure, new tool, protocol rewrite or forced SDK upgrade in this PR. |

Important new upstream finding: [SEP-2640](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/seps/2640-skills-extension.md) is Final, while the published [extension specification](https://skills.extensions.modelcontextprotocol.io/specification/beta/skills) is beta and targets protocol 2026-07-28 or later. Its negotiated `io.modelcontextprotocol/skills` capability adds skills/list and skills/get plus resource reads with content manifests/digests and host approval; plain resources/read is not activation. Actual source review: BoxWeave pins official Go SDK v1.8.0. Upstream [Go SDK PR #1238](https://github.com/modelcontextprotocol/go-sdk/pull/1238) merged 2026-11-27 on main, SHA `48c1dd0dd3b13e0b49a5395c2ab6b7b6170af01e`, adding extensions/skills/*.go. Latest release readback v1.9.0, published 2026-11-30; complete nontruncated Git trees of v1.8.0 (289 entries) and v1.9.0 (302 entries) do not contain extensions/skills. Do not infer merged-on-main code is in a released module. Recheck tagged SDK package and actual client negotiation when a future native-distribution task is authorized. Remote Skills client support and no-checkout native activation remain unproved here.

## Revised plan after P0

| Phase | Revised scope and checkpoint |
| --- | --- |
| P1 | Implement minimal product usage + knowledge candidate; establish standalone portable reference strategy now, not in P5. Test U1–U3, no-checkout package path resolution, ordinary MCP-only fallback and unrelated controls. Narrow box-development overlap if necessary; no forced second skill. |
| P2 | Implement product diagnostics, with shared original-operation evidence and exact read-only versus remediation boundary. Test D1–D3/A1 and task-resume/verification distinctions. Revisit P1 if diagnostics/usage overlap or packaging fails; do not repeat recovery rules. |
| P3 | Implement MCP-development candidate around actual interface changes, compatibility, generated schema/docs and focused checks. Compare with direct existing contract route and avoid mandatory native setup. Revisit P1/P2 if interface or installed-schema assumptions were wrong. |
| P4 | Trial CI-optimization candidate against actual historical performance/cost work and existing tools. Distinguish C1/C2 from E1; require equivalent acceptance. Fold into verification reference if standalone benefit is not demonstrated. |
| P5 | Review all surviving canonical bodies, common references, stable IDs, registry, client locators and optional package distribution. Fix broad false-recommendation causes (N2/N3) throughout P1–P5 as encountered; retain previous regressions. Compare installation alternatives without adding server API or an independent copy of each skill. |
| P6 | Run exact-source deterministic regressions, P0 development corpus and separately frozen new bilingual/ambiguous/no-skill corpus; report top choices, wrong/missed recommendations, output and metadata bytes, representative task outcomes and real costs where observed. Use existing eval infrastructure and matched independent client trials only if actually available. Test package integrity and no-checkout tasks. Do not turn selected cases into policy or claim independent activation from lookup. |
| P7 | Condense low-value guidance, fix remaining material issues from any earlier stage, verify final candidate and required CI, document usable distribution and unresolved client evidence. Decide readiness; separate owner merge authorization. |

Each phase may change the order or merge/split/defer candidates; before taking dependent action, correct material earlier mistakes and reverify affected behavior. Track what was actually changed and why in this plan/PR. Do not create a compulsory development ritual. The first target is two product-facing candidates plus existing four; the developer-specific candidates follow only with demonstrated differentiation. Eight remains a hypothesis. No implementation, package publication, telemetry, product/API or protected guidance changes were made in P0; independent Agent and client-native distribution tests are unresolved.
