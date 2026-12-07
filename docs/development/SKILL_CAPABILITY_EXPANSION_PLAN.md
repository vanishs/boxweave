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
| P1 | Implemented and scoped local checks PASS below: usage + knowledge, portable directory, live-contract adaptation, developer-skill separation and navigation controls. Hosted candidate checks and independent client activation remain separate. |
| P1.5 | Version adaptation, knowledge drift and BDH maintenance research completed below. Integrate the minimal applicable guidance into P1/P2 before their dependent verification, not a new mandatory skill. |
| P2 | Implemented diagnostic skill, independent portable folders, mixed-version read-only witnesses, locator fixes and P1 integration repairs. Full local offline suite PASS below; exact final hosted checks and independent client effects remain separate. |
| P3 | Implemented developer-only MCP-development skill and corrected ordinary invocation versus contract-development routing; full local offline regression PASS below. Reuse existing exact catalog/acceptance mechanisms. Hosted final checks and independent Agent outcomes remain separate. |
| P4 | Implemented independent CI efficiency candidate after original historical timing comparison, corrected ambiguous failure/measurement routes, and passed full local regression below. Keep provisional until cross-skill value and outcome evaluation. |
| P5 | Integrated eight provisional skills, corrected cross-skill navigation, clarified stale-copy versus canonical drift, condensed portable guidance and documented client-specific import. Corrected candidate full offline regression PASS below. Remaining scope ambiguity and independent client outcomes are explicit P6/P7 questions. |
| P6 | Completed frozen 38-query P0/P5 comparison, actual mixed-build/read-only outcome witnesses, package and parser audit; corrected two invalid YAML headers and passed complete local regression. Independent client/Agent trial unavailable; all adverse rows and cost evidence retained. |
| P7 | Completed final scoped navigation repair, independent metadata/parser and archive checks, fresh 24-query comparison and complete offline regression. Retain measured remaining navigation errors and increased locator complexity; final hosted checks required. Eight optional canonical skills retained; independent Agent effects not measured. |

Each phase may change the order or merge/split/defer candidates; before taking dependent action, correct material earlier mistakes and reverify affected behavior. Track what was actually changed and why in this plan/PR. Do not create a compulsory development ritual. The first target is two product-facing candidates plus existing four; the developer-specific candidates follow only with demonstrated differentiation. Eight remains a hypothesis. No implementation, package publication, telemetry, product/API or protected guidance changes were made in P0; independent Agent and client-native distribution tests are unresolved.

## P1.5 — skill version adaptation, knowledge drift and BDH research

Research completed against exact PR head `1a6cece320825b54f0f36d55bec4095dcdc92e36` (P0 plan-only), v1 base `7b0fe35d36e439ad32eaffa10489e354730a782e`. P0 [quality workflow 47743960206](https://github.com/vanishs/boxweave/actions/runs/47743960206) observed PASS. The canonical product usage skill is not yet present at the remote head; no P1 implementation or acceptance is assumed. This owner-requested research is not an explicit execution of routine BDH optimization, and does not change active skill bodies, controller builds, release rules or server interfaces.

### Real mixed-version evidence

Four authorized read-only host_status calls succeeded; all reported ready and MCP-ready, SQLite schema version 8, with 37 connector-exposed tool definitions per connection. The count describes the client's available connector inventory, not an independently refreshed complete server tools/list capture. Current repository stable record identifies v1.1.0, exact released source `d49f77ab64daf456a687d48465626c3daaebe9c3`; it is not proof of installed state.

| Connection | Actual version | Actual build commit | Observed staging-capacity fields |
| --- | --- | --- | --- |
| L0 (connector label rc18) | 1.0.0-rc.21 | 32bb92b5460313d53e1288cf03b59c53355af745 | absent |
| L1 test1 | 1.1.0-rc.1 | 9a1096b0737b0d6101258b83871ea629de4e5a44 | stage_capacity and stage_capacity_status present |
| L1 test2 | 1.1.0-rc.1 | 9a1096b0737b0d6101258b83871ea629de4e5a44 | present |
| L1 test3 | 1.1.0-rc.1 | 9a1096b0737b0d6101258b83871ea629de4e5a44 | present |

Exact-source reads of MCP_TOOL_CONTRACTS.md agree: L0 source has no stage_capacity contract; L1 and v1.1.0 released source describe the PR #216 addition. Current v1 generated MCP_SCHEMA.json has 37 tools and includes these output properties; its file is absent at the three older exact build/release commits, consistent with later catalog-generation work. The matching older contract documents remain available; do not assume the absence of generated JSON means the server lacks a tool or schema. Same tool count and database schema version do not imply identical public interface. Connector label is not build identity. A missing optional result is not automatically unsupported, zero or failure; in this specific witness the matching source also supports a version-specific difference. No mutation, client refresh, actual upgrade or direct protocol rediscovery was performed. All three L1s share one build; four calls do not represent four independent versions.

### Architecture — three different correction horizons

| Layer | Trigger | Responsibility |
| --- | --- | --- |
| Runtime adaptation (bridge) | Relevant observed mismatch, unfamiliar capability, stale cache or changed target | Bind actual endpoint, build/source and affected tool; inspect available live discovery and matching version contract as needed; adapt the current authorized action or report a precise blocker. Do not edit canonical knowledge, change controller/client settings without authority, or replay an uncertain mutation. |
| Development and distribution synchronization | Actual change to affected tool, behavior, documentation or skill package | Maintain canonical contracts and generated references from the actual source, review impacted skill guidance and verify the distribution snapshot. Prefer existing focused checks; no daily full audit or new mandatory release gate. |
| Explicit BDH optimization (long-term repair) | Owner explicitly requests BDH improvement | Evaluate material observed mismatch or other evidence, distinguish stale package/client/server from current canonical defect, select bounded improvements, verify and deliver normally. Do not invoke on every mismatch. |

The bridge should initially be a short reusable version-aware decision pattern in the relevant product-facing skills and a focused reference where needed, not a ninth skill, universal router, mandatory preflight or automatic updater. A standalone compatibility skill becomes a candidate only if repeated cross-domain mismatches show distinct useful activation, lower total cost and no circular dependency. Do not create a recursive "upgrader for the upgrader".

For ordinary matching tasks, reuse known current endpoint/build and applicable discovery; do not reread every schema, release or skill package. On a material mismatch:

1. Identify the intended controller, installed build/commit (reuse host_status if already observed), actual exposed tool shape, original Operation if any, and the guidance revision when available.
2. Distinguish genuinely absent capability, optional/missing or unknown observation, stale client catalog, different endpoint, stale packaged guidance, changed behavior and actual refusal. Prefer actual supported schema plus matching release/source behavior; schema alone does not prove semantics, authorization or readiness. Use the installed-version contract or authoritative release-pinned source, not the v1 branch by default. If exact generated schema is absent at an older commit, consult authorized installed discovery, matching older contracts/source and a safe read as useful.
3. Resolve with the smallest supported action under existing authority: use a supported alternative if it has the same intended semantics, request supported client refresh/reconnect only when evidence indicates a cache issue, or report unavailable/unknown capability and continue independent useful work. If a mutation's effect is uncertain, recover original receipt before a dependent retry; never assume refresh, downgrade, upgrade, reinstall, new credentials, missing-field synthesis or bypass is required.
4. Only if useful and already leaving a note, retain asset ID, guidance/package revision when known, exact build/source and affected tool/field, symptom, original non-secret evidence, supported resolution and remaining limitation. Deduplicate by original incident, not the number of endpoints probed. Do not create automatic usage journals or private trace collection.

### Package and release provenance

Agent Skills specification permits optional compatibility text and metadata but does not enforce compatibility or an update service. Start with concise capability requirements and version-independent workflow; avoid copying mutable tool counts, defaults, parameter tables and backend behavior into each skill. Preserve stable asset IDs, a canonical source and independently inspectable package provenance (immutable source SHA, package/digest if a distributable exists, and explicit verified release association when actually available). A skill source revision is not the controller version. A product skill may work against more than one build; do not invent broad supported-version ranges, minimums or automatic minor-version compatibility from SemVer syntax. Old and new package copies must remain distinguishable; replacement is an explicit client-supported operation, not model self-modification.

Reuse generated MCP schema/catalog and existing `make mcp-catalog-check`, documentation/link audit where relevant, package closure/integrity checks and focused tests. The current docs-only CI classifier runs the generated catalog check for a change to MCP_TOOLS.md, not every skill Markdown change; a passing formatting gate does not establish semantic skill freshness. In P3 check actual affected interface and references, not a manually synchronized second schema. If a package becomes a distributed artifact, assess its actual release classification/delivery path under the existing release policy before publication. Do not assume documentation-only merge creates a binary release, rewrite immutable released files or require a binary upgrade to update guidance. Native MCP Skills extension remains deferred as in P0.

### BDH optimization research — keep the useful boundary

Current bdh-optimize already checks exact starting source, current applicability, root cause, candidate cost/benefit, negative outcomes, reuse/retirement and actual regression. The evidence reference accepts useful misleading/failed/corrected records and already separates product/client/environment issues. The optional scope diagnostic admits canonical active skill paths and references, not protected product/release policy. No new optimizer, self-trigger, drift watcher or global report system justified.

The opportunity is a targeted distinction in existing candidate selection, not a second continuous-learning loop: compare actual old/new guidance identity and installed build/source before proposing an edit. If current canonical guidance is already correct and only a user's cached package or controller version differs, choose no canonical change; explain the actual refresh/compatible usage route. If current guidance genuinely contradicts an applicable contract or supported behavior, correct only the affected skill/reference/distribution path, preserving original evidence and known old-version behavior as appropriate. If the root cause is a product/client defect or unsupported feature, use the proper separately authorized route instead of changing a skill to circumvent it. If the original evidence or version is unknown, keep it qualitative, not a universal rule. A severe real single issue can justify a bounded correction without a frequency quota. Do not use package hashes, successful tool counts, or reading frequency as evidence of Agent usefulness.

P1/P2 should implement the bridge as part of the useful task workflow and record real mismatches. In P5, review whether one concise addition to existing bdh-optimize/evidence guidance actually improves this selection; if current instructions suffice, no change. Any wider release/SDK/contract repair is separate work, not routine BDH authority. Preserve #245's low-cost approach and avoid a new mandatory feedback marker.

### Research basis and transfer limits

- [Agent Skills format](https://agentskills.io/specification): optional compatibility and metadata, progressive reference loading; metadata is not a runtime enforcement or upgrade mechanism.
- [MCP tools specification (2025-11-25)](https://modelcontextprotocol.io/specification/2025-11-25/server/tools): discovery with tools/list and optional list-change notification capability; [official Go SDK server documentation](https://go.sdk.modelcontextprotocol.io/server/) describes notification handling. Current client/protocol behavior must be observed; no universal refresh guarantee.
- [Anthropic effective context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents): retrieve high-value current context just in time instead of loading all possible references.
- [OpenAI Testing Agent Skills Systematically with Evals](https://developers.openai.com/blog/eval-skills): separate activation, process, outcome and efficiency; test real repository or scratch tasks and preserve failures.
- [Flux Schema](https://v2-9.docs.fluxcd.io/blog/2026/07/flux-schema-validation/): validate against actual versioned schemas rather than guessing fields. Reuse BoxWeave's current generated catalog and supported calls, not Flux's separate registry or distribution stack.
- [Google SRE release engineering](https://sre.google/sre-book/release-engineering/) and [canarying releases](https://sre.google/workbook/canarying-releases/): version-bound artifacts and matched comparison, with separate acceptance. Borrow traceable provenance and staged evidence; not another automatic release/rollback controller.

### Acceptance candidates for later phases

Use P1/P2 real use cases and existing evaluation infrastructure; P1.5 observations above are actual source/read-only evidence, not independent Agent trials. Freeze a separate held-out corpus before final comparison.

| Scenario | Expected decision / evidence |
| --- | --- |
| Matching build and current skill | Useful ordinary outcome without extra version scan, upgrade or BDH activation. |
| Older L0 lacks staging-capacity fields; L1 exposes them | Use matching semantics, do not fabricate zero or require a newer field; no automatic upgrade. |
| Newer build with unknown optional fields | Recognize unknown observations; do not reject a task merely because version is unfamiliar. |
| Same tool count and database schema, different public contract | Check affected schema/behavior, not count or schema-version equality. |
| Stale client cache vs actual older server | Separate endpoint/build evidence from cached definitions; refresh only as supported/needed; do not infer successful refresh from a request. |
| Newer package with old server, older package with new server | Use actual capability and applicable source; demonstrate no-checkout fallback without mandatory network reads for familiar tasks. |
| Missing generated schema in older source or unavailable source/client | Use remaining authorized matching evidence, report uncertainty and avoid unsupported effects. |
| Explicit refusal or UNKNOWN original | Retain refusal/original-operation constraints; no retry through a different route or bypass. |
| Current canonical skill already correct | No BDH patch for a stale external copy; preserve useful evidence only. |
| Confirmed canonical guidance drift | Bounded correction with current and relevant older-version regressions; no global rewrite. |
| Product contract change affecting package | Canonical catalog/reference consistency and exact package identity checks; no automatic binary publication. |

Measure correctness first, then added calls/bytes/time where observed (including the common matching-version control), wrong updates, unnecessary refreshes and false canonical repairs. Do not claim end-to-end productivity, complete compatibility, cross-client activation or independently verified effectiveness from source comparison alone. P1.5 completed as research; remote P1 implementation still absent at inspection, P2 not started. No new skill or automatic monitoring/upgrading introduced.

## P1 — product usage and knowledge candidate

P1 begins from exact P1.5 head `e83b2a46d164f9008e8874cda7e5485922df6927`, whose required quality workflow 47745022823 passed. Implement the merged usage/knowledge candidate as a single canonical `.agents/skills/boxweave-usage/` directory, a same-checkout Claude locator and an existing registry entry. The portable folder contains concise task decisions and two self-contained references; exact mutable values remain in installed discovery and matching authoritative product contracts. A no-checkout user can extract the directory from an immutable source archive and use the client's supported skill import; ordinary MCP-only use remains unchanged. No packaging service, new script, MCP extension, new API or mandatory preflight. No controller upgrade or automatic skill update.

The current candidate narrows box-development to BoxWeave's own development and adds paired product/workload, product capability and storage intent concepts to the existing optional context locator. It also removes generic planning/programming words from ambiguous unboosted multiword lookup while preserving explicit product, path-scoped and deliberate single-term discovery. This addresses P0 U1–U3 and N2/N3 without altering old evaluation expectations. Actual exact-candidate regression, archive closure and task review results follow. P2 must retain portable operation and version-adaptation behavior while improving runtime diagnostic selection; do not introduce duplicate canonical knowledge or assume a new skill is mandatory.

### P1 implementation and actual checks

Exact implementation commit `90225712fb79da93fc8d3b4f1700f94b47b32228`. The original PR base remains `7b0fe35d36e439ad32eaffa10489e354730a782e`. The following work is complete at scoped source/structural verification level:

| Work | Result |
| --- | --- |
| Product capability and workload decision guidance | One new canonical boxweave-usage skill; no separate knowledge skill. Lifecycle, execution, image, storage, file transfer, network and cleanup choices are in a task-oriented reference. |
| Runtime version adaptation | Short conditional entry and one focused matching-contract reference; no universal preflight, version allowlist, automatic update or BDH invocation. |
| No-checkout packaging | Canonical folder alone contains SKILL.md and two local references. Documentation explains source-pinned manual extraction and client-supported import; same-checkout Claude locator is not the standalone package. |
| Existing skill cooperation | Canonical registry plus one Claude locator, narrower box-development scope; keep existing task-resume, verification and explicit BDH identities and old regression expectations. |
| Locator correction | Paired product/workload, capability and storage concepts; ambiguous generic planning/programming words alone no longer force multiword recommendations. No new locator service. |
| Checks and adaptive review | Exact-source focused checks and portable archive evidence below; remaining diagnostic/secondary-recommendation ambiguity informs P2. |

Reused the owned L0 research Box `d5a72ae4-7654-426b-a4de-edb5728ce788`, creating only an isolated checkout `/tmp/boxweave-pr246-p1.8maZBG/repo` and scratch archive outside other retained work. Original Operation `f85a854863e5d3e2d57ec2ab7ab3a3e5`: terminal SUCCEEDED, guest exit zero, both streams complete (not truncated), exact candidate and clean checkout before/after. Full PR `git diff --check` PASS. Repository format PASS (2117 selected tracked files). Existing `bwdev --json eval` 24/24 PASS. Eight focused unittest modules 52/52 PASS: product_skill 2, signals 8, skill_native 10, optimize 7, paraphrases 1 parameterized historical corpus, discovery 9, resume_skill 7, ci_skill 8. Product_skill adds 12 navigation subcases and an isolated local reference closure/identity check; these are not 12 extra independent model trials. Selected doc audit 11 documents, zero findings. Original tests and acceptance oracles unchanged.

Actual `git archive --format=zip` of the canonical folder from exact implementation commit (not a tree without source identity) produced 5630 bytes, SHA-256 `4d6e947e95615be5966bd6297644343fef5195974e3ca7a6ed913fc0d9c85c08`; archive comment matched the full commit SHA. Extracted outside checkout with no .git, docs or dev directories. All three files matched exact committed bytes (SKILL.md 2270, version-and-contract.md 3507, workloads.md 3500; total 9277 bytes); all relative Markdown references resolved inside the portable folder. The ZIP is a local verification artifact, not a published asset or installed client skill. No new packaging script or mandatory distribution mechanism; later test package closure for diagnostics independently. Source-archive identity is independent of controller version.

A real read-only MCP-only owned-workspace observation was made through the existing L0 connector without requiring repository/skill installation: `box_get` for the same exact Box with readiness, volumes, snapshots and backups selected (limit 3), tracking ID `7d766bc8d3945847e374f069180a622e`. Returned verified owned identity, native Running, and four requested section envelopes. This is a bounded tool-observation witness; native Running alone does not establish guest readiness, and the presence of a section is not a complete backup/storage inventory. No additional create, restore, network change, cleanup, upgrade or skill installation was performed. Reuse P1.5's four exact-build observations for the version-mismatch source review; the new reference handles unknown/absent fields without automatic upgrade. Independent client activation, actual refresh/cache behavior and matched Agent task effectiveness are still unmeasured.

### P0 corpus rerun and cost

All 18 frozen P0 queries were rerun using the original corpus bytes and verified SHA-256. P1 changes the following rows; other rows retained their ordered asset IDs.

| ID | P1 ordered assets | Interpretation |
| --- | --- | --- |
| U1 | skill.boxweave-usage, knowledge.user-guide, knowledge.developer-start | Correct product-first; secondary developer guide still noisy because task includes a negative development clause. |
| U2 | skill.boxweave-usage, knowledge.user-guide | Previously empty; storage task now has relevant navigation. |
| U3 | skill.boxweave-usage, knowledge.product-overview, knowledge.user-guide | Product capability lookup improved. |
| D1 | skill.box-development, skill.boxweave-usage, knowledge.network | Developer-first ambiguity persists; P2 should address runtime diagnosis rather than turn usage into a general router. |
| N2 | none | Previously irrelevant verification.eval. |
| N3 | none | Previously irrelevant user-guide and MCP acceptance. |

E1–E4 retain intended first recommendations, N1 remains empty, A1 retains original-operation/task-resume routes. D2/D3, M1/M2, C1/C2 unchanged; their specialist distinctions remain P2–P4 work. The selected compact response bytes total 12431 -> 12100 (-331, about 2.66%); this is not measured token, total context or execution cost. Product lookup can legitimately grow from empty to useful. Canonical skill body files total 7965 -> 10312 bytes (+2347), description lines including prefix total 694 -> 891 (+197); new product entry 2270 bytes, optional references 7007 bytes. The existing box-development body grows by 77 bytes; do not assume all active bodies or references are injected together. These selected regression cases are not independent model-activation measurements. Retain existing negative controls and use a separate frozen corpus in P6.

P1 scoped implementation and local verification are complete. Retain only the candidate's demonstrated scope and do not claim independent Agent or native client package acceptance. The plan/report commit is documentation-only relative to the tested implementation; check its final source identity and required hosted checks separately. P2 should examine the observed D1 and U1 ambiguity, share version-adaptation principles without duplicating a full guide, and repair P1 as evidence warrants; P3/P4 still contingent on distinct usefulness. No product API, server, release-policy, protected guidance, historical records or original eval oracle changes; no merge, publication or automatic update authorized.

## P2 — product diagnostics and P1 corrective work

Started from `c12bb4a07aafc3464d9e72c1fffbbd0ab4661efb`. P1 hosted quality workflow [47745985045](https://github.com/vanishs/boxweave/actions/runs/47745985045), job [146387779719](https://github.com/vanishs/boxweave/actions/runs/47745985045/job/146387779719), failed the complete offline Python regression: 1104 tests, three failures, two skipped. Original failure cases: ordinary "packing boxes for moving house" incorrectly recommended the new product skill; the P1 guide edit broke the exact frozen blob retention assertion for USE_BOXWEAVE.md; retention discovery test assumed exactly four canonical skill headers. P1's focused checks did not cover these. Restore the original guide byte-for-byte and move the added distribution instructions to a new linked product skills guide; preserve original baseline, disposition map and exact blob oracle. Replace the fixed header count with equality of the actual header reads and canonical folder set, retaining the no-legacy/no-duplicate invariant as skills grow. Fix the actual cross-domain ranking cause; keep historical negative controls unchanged. Run the full offline Python suite rather than only the previously selected modules. The native workflow 47745985056 was still running at initial observation; do not treat it as accepted or reuse it as proof of the new candidate.

Add the independent canonical boxweave-diagnostics folder with selected symptom routes and matching-scope/recovery guidance; same-checkout Claude locator and registry entry. Separate runtime symptoms from product usage, task continuation, source/CI verification and development prerequisites. Avoid copying full tool schemas, usage version reference or recovery manual. Each product folder is individually portable; neither loads the other compulsorily. No new runtime, product API, upgrade mechanism or BDH activation. Add composed diagnostic concepts for actual symptoms plus technical subject, avoid lexical filler for matched product routes, and retain deliberate lookup and existing independent routes. This is optional navigation, not authorization. Recheck all historical navigation and product cases, mixed-version and isolated package evidence. P2 acceptance results and any corrections follow.

### P2-R1 — first candidate feedback

Original candidate `4ffe561515a4d1d228bf8430b80e89a024c420c8` was tested in isolated L0 checkout `/tmp/boxweave-pr246-p2.TzP3cz/repo`, Operation `d59cf44fa36e2580ccd3eb9d36246181`: terminal SUCCEEDED but guest exit 1; complete streams. Three original P1 integration failure cases now pass (final_review 6/6, retention 5/5). New product_skill tests exposed two false positives: generic "diagnose" and "choose" lexical overlap selected skills for cardboard boxes and a laptop backup. The frozen 18-query rerun also revealed that D1's diagnostic-first result still carried an incidental development skill. Direct route-score probe `5aff9ee3b06b8c4cb96df16ac8ad48b3` (exit zero, complete streams) proved D1 had no composed route: regex `boxes?` accepted boxe/boxes but not the singular Box. Correct the singular/plural pattern at its existing product concepts and ignore generic intent verbs in ambiguous unboosted multiword fallback. Add a regression that requires the actual network diagnostic composed route and excludes incidental developer matches, rather than accepting lexical ranking by chance. Keep both new negative cases, existing frozen corpora, the exact original retention oracle and applicable CI. First candidate's archive checks, audit 15/0 and eval 24/24 passed, but its full Python suite was intentionally not started after focused failure. Re-run the exact corrected candidate and complete offline regression before P2 acceptance.

### P2-R1 verification and adaptive handoff

Exact corrected implementation `383626803eb1dde640b191d8afcf9fac2b74aba0`; source tree `e5f73d8b4b6b9c114a19d8d69b17db8efa0aa437`. Original P1 native workflow [47745985056](https://github.com/vanishs/boxweave/actions/runs/47745985056) independently completed with 35/35 jobs success on its P1 head; this is historical evidence, not P2 native acceptance.

| Check | Observed outcome |
| --- | --- |
| Full PR whitespace and formatting | PASS; 2122 selected tracked files. |
| Original USE_BOXWEAVE.md | Exact retained blob b1f394cc2bcc972bdc1cc91972066a2dbc22ca8d restored; unchanged versus v1. Distribution guidance moved to AGENT_SKILLS.md and linked from docs/INDEX.md. Original retention map and frozen census unchanged. |
| Focused regressions | product_skill 5/5 (including new diagnostic/negative subcases and two separate package checks), final_review 6/6, retention 5/5. |
| Existing deterministic eval | 24/24 PASS. |
| Selected documentation audit | 15 documents, zero findings. |
| Complete offline Python suite | 1107/1107 PASS, no skips reported, 108.775 seconds, actual guest exit zero. |
| Independent portable folders | Both separate archives extracted without .git/docs/dev or the other skill; exact committed bytes and all local Markdown references verified. |

Original focused/structural Operation `010fb6b1e51cb36c319803b9f989e8b0`, exact clean checkout `/tmp/boxweave-pr246-p2-r1.BfG7pd/repo` on owned L0 research Box. Both streams complete. Guest exit 1 because the test Box lacked make, after all preceding focused, format, audit, eval, archive and corpus checks passed; do not label that whole operation PASS. Recovered the precise Makefile ci-python recipe and ran `python3 -m unittest discover -s scripts -p 'test_*.py' -q` in the same exact clean checkout without installing anything. Original operation `587813d28402c5555d50f6d88538c0b0`, terminal SUCCEEDED, guest exit 0, both streams read fully, exact candidate and clean checkout before/after. Output includes an expected negative-probe diagnostic string but the actual unittest result is OK with 1107 tests and no failures/skips; do not mistake the log string for a failed suite. This is actual full local offline regression, not hosted integration or release acceptance.

The archive files are scratch verification artifacts, not distributed releases or installed client Skills. Usage ZIP 5687 bytes, SHA-256 `e20f298fe16f1068d5d94e97d0b822da492b46166d9f87484974f50662ef0d9e`; diagnostics ZIP 5731 bytes, SHA-256 `55445b8c1e2b6f33c47093b4e89cfab5f023ed38072e30d8bc7ffec57d99449c`. Each ZIP comment matched exact candidate commit. Usage body 2410 and optional references 7007 bytes; diagnostics body 2130 and optional references 7152 bytes. Do not infer installed support or model activation from archive closure. Use manual source-pinned extraction/import; no second canonical body, package service, automatic installation or MCP extension.

### Actual mixed-version and diagnosis evidence

Performed six scoped read-only calls against the existing L0 and L1 test1 controllers/retained research Box. No additional controller, workload, peer, forward, storage, auth or recovery mutation.

| Observation | Result and interpretation |
| --- | --- |
| L0 host_status, tracking da0a036b95f527d3b8a3c4c31c674a45 | 1.0.0-rc.21, source 32bb92b5460313d53e1288cf03b59c53355af745, ready true, SQLite schema 8, stage_capacity absent. |
| L1 test1 host_status, tracking 060aba80bf63db98e195830ecdf8d557 | 1.1.0-rc.1, source 9a1096b0737b0d6101258b83871ea629de4e5a44, ready true, SQLite schema 8, stage_capacity present and OBSERVED. |
| L0 box_get sections, tracking 471d7c3e29bfe491f542d8244ce8141d | Exact owned Box d5a72ae4-7654-426b-a4de-edb5728ce788 native Running, readiness OBSERVED with guest_ready null and historical true; peer coverage LEDGER_ONLY; metrics OBSERVED_AVAILABLE_FIELDS, forwards and volumes OBSERVED. Running is not proof of guest readiness, and ledger-only is not packet proof. |
| L0 operation_get, tracking ec5a0db74509868fd97e39da72f0a3cb | Original P1 Exec f85a854863e5d3e2d57ec2ab7ab3a3e5 SUCCEEDED, guest exit zero, output metadata RECORDED_NOT_LIVE_VERIFIED. Metadata alone is not live output availability. |
| L0 operation_recover inspect on the same original | Original state SUCCEEDED, disposition NOT_REQUIRED, reason ORIGINAL_TERMINAL, native_observation NOT_CHECKED, native_retried false. Do not manufacture repair or claim native verification. |
| L0 port_forward_list, tracking 6384982aa65f282ecbccc3e9c98fb703 | Zero forwards for this exact owned Box, no cursor. No application reachability claim. |

These real observations plus the first P2 candidate's observed nonzero guest result despite terminal SUCCEEDED test the distinctions taught by the new guidance at source/observational level. No injected actual service failure, actual stale client cache refresh, unknown mutation replay, destructive recovery or independent model trial; none is claimed. Missing L0 stage fields are version-specific corroborated by the P1.5 exact-source review, not zero capacity. The portable diagnostic folder has enough standalone adaptation guidance and references matching canonical contracts, without copying the complete usage bridge or operator manual.

### Frozen P0 navigation rerun and cost

Original 18-case corpus SHA-256 verified as before. Compared with P1, the following ordered results changed:

| ID | P2 ordered assets | Interpretation |
| --- | --- | --- |
| U1 | skill.boxweave-usage, knowledge.user-guide | Incidental developer guide removed. |
| D1 | skill.boxweave-diagnostics, knowledge.network | Actual composed diagnostic route; no development skill. |
| D2 | skill.boxweave-diagnostics, knowledge.operations, skill.task-resume | Runtime diagnosis first while retaining original-effect/continuation knowledge. |
| D3 | skill.boxweave-diagnostics, knowledge.maintenance | Runtime diagnosis first; matching operator knowledge. |

All other ordered P0 rows unchanged from P1: U2/U3 retain product-first, E1–E4 retain intended primary assets, N1–N3 remain empty, A1 retains original-effect route; M1/M2 and C1/C2 remain P3/P4 specialist candidates. Historic final-review and retention regressions passed with original exact retention oracle. The three P1 CI failures and the two new P2 negative cases were actually addressed, not suppressed. The new composed-route test verifies that D1 is not merely an accidental lexical first result.

Selected compact locator stdout bytes P0 12431 -> P1 12100 -> P2 11844 (about 4.72% below P0, 2.12% below P1); these are navigation-response bytes, not model tokens or full task costs. Six canonical body files total 12582 bytes versus P1 10312 (+2270); description lines including prefixes total 1096 versus 891 (+205). Optional references are not automatically loaded. These numbers describe the tested corpus and files, not overall productivity or global usage. Continue broad ambiguity/held-out review in P5/P6; do not convert test phrases into an activation allowlist.

P2 scoped implementation, P1 correction and full local Python verification complete. The report-only follow-up must preserve exact tested source/implementation and receive its own hosted checks. P3 should retain the now-proved general workflow distinctions and original retention checks, not create a new mandatory gate, repeat irrelevant full native work manually or let a successful focused subset substitute for existing integration. No product API, controller/server change, release policy, protected guidance, automatic upgrade, publication or merge. Independent Agent and client-native activation remain unresolved as before.

## P3 — MCP interface development candidate

Started from exact P2 head `20172158aad4896caab3781da15562b3afe19040`. P2 hosted [required quality 47748706656](https://github.com/vanishs/boxweave/actions/runs/47748706656) and [S2 non-release native 47748706660](https://github.com/vanishs/boxweave/actions/runs/47748706660) both completed successfully. Retain that evidence for its exact head, not as final P3 acceptance.

Reviewed current registered typed SDK route (strict_tool.go, mcp_ux.go, domain handlers, ToolFailure), current MCP binding/contracts and version policy, [#234 generated catalog implementation](https://github.com/vanishs/boxweave/pull/234) and its detailed source acceptance, existing source fixture, testkit and optional scenario suite. No separate internal/control/AGENTS.md exists at this head; root repository guidance and actual source apply. Existing generated source discovery already supplies complete SDK metadata, validates pagination/independent Actors, and provides read-only drift check; no second schema exporter or compatibility checker is justified. Existing release classification is not a skill responsibility. P3's distinct value is the engineering decision path connecting the intended wire change, runtime/ownership and original-effect semantics, compatibility cases, generated references, affected product Skills and appropriate proof. The candidate does not implement an API change or rewrite product contracts.

The baseline P2 locator probe on the exact tested implementation 383626803eb1dde640b191d8afcf9fac2b74aba0 (P2 final head differs only in plan report) ran in retained research Box Operation b14e2a5e92f828fb49f4513d2fc6702c, exit zero and complete streams. M1/M2 find contract knowledge first, but not an interface-engineering workflow. Explicit compatibility review returned knowledge.index first; actual cached schema mismatch correctly found diagnostics, ordinary MCP file contract found contract knowledge. Add one developer-only canonical Skill and two selective source references, same-checkout Claude locator and registry/docs map links. It is not part of the independent product-user packages. Add composed development/review intent + MCP interface/contract subject, preserving other matched routes; avoid incidental lexical specialist activation on lookup. No broad router, new script (other than tests), or mandatory Skill chain. Actual regression, source discovery/selected fixture evidence and further corrections follow.

### P3-R1 — live-use ambiguity feedback

First implementation `f8490f10e42ca45e25ba16a8c1ad1d21867f3b50` passed the complete offline Python suite (1110 tests, exit zero), 24/24 existing eval, 26 focused tests, format, link audit and the original 18-task corpus. Before delivery, an additional eight-query ambiguity probe (original Operation `177921343d5583d56ae9b380510031b5`, guest exit zero, complete streams) exposed five wrong interface-engineering routes: ordinary owned-volume creation, changing invocation parameters to allocate memory, Chinese owned-volume creation, reporting a client schema change after upgrade, and asking what changed in the schema. The first candidate treated the presence of "tool"/"parameter" plus an unrelated edit verb as interface development and treated past-tense "changed" as an edit request. Require an actual contract/implementation subject or a new interface capability plus edit intent; preserve the ordinary resource operation route and direct compatibility review. Add the observed adverse cases and positive neighboring interface changes to regression. Recheck existing expectations and complete offline suite before acceptance. This is navigation improvement, not a permission or natural-language execution classifier.

### P3-R1 verification and adaptive handoff

Exact corrected implementation `a94e143f717af57f48ad8e7ba2eae8d0756c6c35`, tree `67442da906c4287dcde80c55cc56f5e540c04faa`. Owned L0 research Box `d5a72ae4-7654-426b-a4de-edb5728ce788`, isolated checkout `/tmp/boxweave-pr246-p3-r1.uziFeI/repo`; original Operation `61fd78995e98e40df2d4e24711356eb5` terminal SUCCEEDED, actual guest exit zero, both streams complete, clean checkout before/after. First candidate `d6c0bca245839ffd8f81ef35f53c867f` also completed with guest exit zero and complete streams; the later adverse probe justified the correction despite its green regression suite.

| Check | Observed result |
| --- | --- |
| Full PR whitespace and repository format | PASS; 2127 selected tracked files. |
| Focused regression | 26/26 PASS: MCP skill 3 (parameterized positive/negative routing and canonical references), product skill 5, final review 6, retention 5, catalog generator 7. The five adverse invocation/lookup probes from P3-R1 now pass the retained expectations, as do neighboring true interface changes. |
| Existing deterministic eval | 24/24 PASS. |
| Complete offline Python | 1110/1110 PASS, no skips reported, 109.484 seconds, actual guest exit zero. |
| Selected documentation audit | 13 documents, zero findings. Developer skill links resolve to existing in-repository source and references; this is intentionally not a no-checkout product package. |
| Original historical retention | USE_BOXWEAVE.md exact blob b1f394cc2bcc972bdc1cc91972066a2dbc22ca8d unchanged. Historical retention checks pass. |
| Existing MCP scenario selection | Actual offline `python3 scripts/mcp_acceptance.py --plan affected --tag file`: five cases, 51 planned steps, 109 assertions, one expected error, OFFLINE_VALIDATED_NOT_NATIVE. No scenario mutation or installed acceptance claimed. |

The P2 exact-head hosted quality job [146396332521](https://github.com/vanishs/boxweave/actions/runs/47748706656/job/146396332521) completed successfully, including Verify generated MCP catalog and exact schemas and Complete offline Python regression. The entire P3 delta changes only skills, documentation, optional locator and its tests; no runtime Go source, tool schemas, contracts, generator or release policy. Direct candidate-versus-P2 byte comparisons matched MCP_SCHEMA.json (SHA-256 7e38e5596ebea8607cc7e36c8520d6d50e8f17ffb2e5c34962b3020e67cd3302), MCP_TOOLS.md (5125e8f9bd89326ce75d20a797039fe11ec1881943b8f37626905a1a01e89d37), MCP_TOOL_CONTRACTS.md (08db0f61ac2f54282cb99013acb29dad2e552bb3e4c7bde99a5ac67d2583dd01) and scripts/mcp_catalog_docs.py (881c6ff278f4afec6a4c43ec18e053f388b52f16f8f6f3cc7c6ed8a77602aef5). Reused unchanged P2 source-capture evidence plus actual generator regressions and offline selection; no fresh Go discovery capture or installed contract mutation was performed in P3. This deliberately avoids redundant native or release testing for unchanged product source; the applicable hosted check remains required.

Concrete source review: current exact generated box_file_apply mode enum is create/mkdir/batch_create, with composed oneOf variants and unknown-property rejection; operation_get separates operation_id from operation_ids with oneOf; operation_recover advertises non-read-only tool-level annotation while inspect and plan modes have read-only semantics under their matching contract. These illustrate why source/registered schema/behavioral contracts must be read together rather than trusting a description or tool count. The new developer workflow directs actual interface work to those implementation seams, relevant typed refusal tests and existing generator instead of asking the Agent to reinvent a schema validator, use a runtime diagnostic as a developer task, or blindly run every scenario. No independent Agent outcome or actual interface-change experiment is established by this source review.

### P3 navigation comparison and next phase

Re-executed all 18 original P0 queries using the verified corpus hash, exact candidate. Only M1 and M2 ordered results changed versus P2; both now return skill.mcp-development, knowledge.mcp-contracts, tool.mcp-acceptance. Product usage, live diagnosis, continuation, CI failure, explicit optimizer, and negative controls retain the P2 ordered results. Compatibility review has a dedicated positive route, ordinary contract lookup remains contract-first, and the added adverse controls prevent activating the developer skill merely because a user adds a volume, changes invocation parameters, reports a past interface change or asks about a schema difference.

Selected compact stdout bytes P0 12431 -> P1 12100 -> P2 11844 -> P3 12004 (3.43% below P0; 1.35% above P2). The 160-byte increase from P2 is relevant engineering workflow/acceptance navigation, not evidence of total cost or productivity. Seven canonical body files total 14584 bytes, description lines including prefix total 1284 bytes; new skill body 2002 and optional references 7975 bytes. No fixed count or aggregate skill size target. Distinguish optional metadata, loaded body and references; do not infer model tokens from these file sizes.

P3 scoped development, P3-R1 correction and full local regression complete. P4 must test CI cost versus failure-repair intent and compare actual useful decision workflows, not merely ranking or output size. P5/P6 should examine remaining ambiguous and mixed-domain locator behavior, optional context limits and independent matched Agent evidence where available. The specialist routes are advisory deterministic heuristics; passing their development corpus is not proof of general activation accuracy. Product Skills and developer Skills retain their separate distribution boundaries. No changes to protected guidance, product contracts, installed controllers, publication or merge. Final report-only commit requires applicable hosted checks; independent client activation and end-to-end Agent utility remain unresolved.

## P4 — CI efficiency candidate and historical decision evidence

Started from exact P3 head `29d951d7e943848265bd88832c5e8cb55965c07a`. Observed P3 required quality run [47751397760](https://github.com/vanishs/boxweave/actions/runs/47751397760) completed success during investigation; native run [47751397699](https://github.com/vanishs/boxweave/actions/runs/47751397699) initially in progress. No superseding effect or new native acceptance inferred.

Reviewed current verification skill and references, CI developer tools, quality gates, reporter/metrics/source reuse/native comparison implementation, merged #224 and #235 research. Existing verification owns proof and failure navigation, including exact reuse prerequisites. CI efficiency has a distinct objective: define comparable latency/cost metrics, identify measured bottlenecks, assess net benefit with preserved acceptance, and decide against changes that fail to help. The existing tools already support the analysis; no new profiler, cache or workflow required. Keep an independent developer-only candidate for evaluation, not a final fixed count of eight skills.

### Actual historical readback

Authorized read-only GitHub reads of three run identities and complete first-attempt job inventories (per_page=100, returned count equals total_count) provided the following observed values. #224 P8 disabled/enabled runs share head dd1c1d3e6b3deea7e26e1b75b0212a03dc36074b and base 135b766b43fa4f838bfc13e9de8dd55b283af932 per historical record. Disabled run later had a consumer-only attempt 2, so use attempt 1 only for comparison.

| Original run (attempt 1) | Completed non-skipped jobs | Sum execution seconds | First-start to last-completion seconds |
| --- | ---: | ---: | ---: |
| [47489459454 disabled](https://github.com/vanishs/boxweave/actions/runs/47489459454) | 34 (1 skipped) | 8473 | 715 |
| [47491147486 enabled](https://github.com/vanishs/boxweave/actions/runs/47491147486) | 35 | 8706 | 1115 |
| [47506308654 P12 quality](https://github.com/vanishs/boxweave/actions/runs/47506308654) | 9 (8 skipped) | 628 | 382 |

All non-skipped original jobs succeeded. The native comparison shows +233 execution seconds (+2.75%) and +400s execution window (+55.94%) in the enabled sample. The scoped-s2-native lane itself changed 663s to 761s, observed jobs 145578617398 and 145584303856. These are original completed intervals, not billing, whole-PR wall time, runner queue or causal effects. No current raw log counters or adoption marker census collected; the historical #224 P8 record reports 0/32 vs 1/32 actual N3 adoption and same 23/72 crosswalk evidence. Therefore do not infer producer existence implies cost saving, or prioritize broader sharing over actual acquisition/consumption evidence. #235 later corrected sharing and diagnostic paths; these P8 records are an example of decision methodology, not a verdict on the present implementation. P12 Quality's 628s aggregate / 382s span independently corroborates the historical report and illustrates parallel execution not a sum-of-jobs critical path. No new dispatch, rerun, release or change of settings.

New canonical ci-optimization entry and two selective references (measurement and existing implementation choices) connect these distinctions into an outcome-oriented workflow. Existing verification remains unchanged. The locator requires CI subject and cost/efficiency goal with optimization/measurement intent, preserves normal failure navigation, and retains both routes when actual mixed correctness/cost work is requested. Add canonical-reference, boundary and mixed tests; check full regressions and report any additional correction before acceptance.

### P4-R1 — additional ambiguity feedback

First candidate `8087fb2050024391ca6c5fcd1f40fc637b99208f` passed 30 focused tests, 24/24 eval, 10-document audit, formatting and all existing P0 query regressions. Original operation `b4d56448865f40f1c50dc077bd76e523`, isolated checkout `/tmp/boxweave-pr246-p4.bw47nZ/repo`, guest exit zero and complete streams. Additional twelve-query probe found missed short efficiency requests (CI/CD optimization, CI too slow), wrong specialist route for a CI job timeout, and noisy routes for simple timing/critical-path and API-limit observations and cache correctness review. Correct by distinguishing explicit efficiency goals or slow-CI symptoms, original timeout/failure, direct metric lookup and correctness. Do not treat optimization of application code merely running in CI as optimization of CI itself. Preserve read-only explanatory intent; a recommended skill is not permission to mutate. Add regression cases and rerun full existing offline Python suite for the corrected candidate. General cross-domain lexical noise outside these task routes remains a P5 review item.

### P4-R1 verification and adaptive handoff

Exact corrected implementation `e80a4b5b1e8eca8341c7dd2f748f9292ffd16520`, tree `a0140d335a93b700b665c17e34e133e9133adee2`, isolated clean L0 research checkout `/tmp/boxweave-pr246-p4-r1.2UEzmV/repo`. Original Operation `b2373beda60c4bedc3be4508dc78584b` reached terminal SUCCEEDED with actual guest exit zero, complete untruncated stdout/stderr and clean exact checkout before/after. No duplicate execution used to recover its result.

| Check | Observed result |
| --- | --- |
| Full PR whitespace and format | PASS, 2132 selected tracked files |
| Focused regression | 31/31 PASS: CI optimization 4, existing CI skill 8, MCP skill 3, product skill 5, final review 6, retention 5 |
| Existing deterministic eval | 24/24 PASS |
| Full offline Python | 1114/1114 PASS, 110.551s, no skips reported |
| Selected documentation audit | 10 documents, zero findings |
| Original 18-query corpus | Verified original SHA-256; only C1/C2 ordered results changed from P3 |
| P3 hosted evidence | Quality 47751397760 success; native 47751397699 in_progress at this read, not proof for P4 |

The corrected candidate distinguishes actual timeout/failure and cache correctness, direct metric/critical-path and API-limit queries, explicit short bilingual optimization requests, mixed failure/cost intent and unrelated optimization. The newly added checks retain original failure navigation and all prior regression expectations. General lexical fallback is still heuristic, not an execution or authorization classifier. For example the first candidate returned incidental task-resume and CI tools for a Python function merely running in CI; the specialist is excluded by the final negative regression, but wider irrelevant fallback should be examined in P5 rather than claimed fixed here.

C1/C2 now each return skill.ci-optimization, tool.ci-run-report, tool.ci-read-metrics; all other 16 ordered rows match P3. P0 compact stdout bytes 12431 -> P1 12100 -> P2 11844 -> P3 12004 -> P4 12075 (2.86% below P0, 0.59% above P3); not measured model tokens or total task cost. Eight canonical SKILL.md bodies total 16428 bytes, description lines including prefixes 1486 bytes; new body 1844 bytes, optional references 7007 bytes. No fixed skill-count target or requirement to load references. The historical decision evidence above establishes the distinct cost-analysis problem and useful existing workflow, not independent measured Agent benefit or CI speedup caused by this skill.

P4 implementation and scoped local acceptance complete. Keep the candidate independent for P5/P6 comparison, not unconditional final adoption. P5 should examine remaining cross-skill conflicts and routing growth, reduce duplicated guidance and assess whether the P1.5 version drift/BDH guidance needs a genuinely useful bounded repair. No workflow, native fixture, product, release, protected guidance, CI script or acceptance oracle changes in P4. No fresh native performance experiment or independent Agent trial; no merge/publication. Final exact-head hosted checks remain separate.

## P5 — integrated skill architecture and corrective work

Started from exact P4 head `c83c57545dfb0b7f9291f99913ef2f59199cd67b`, tested implementation e80a4b5b1e8eca8341c7dd2f748f9292ffd16520. P4 required quality 47753091601 initially in progress; S2 47753091593 queued. P5 examines eight canonical bodies and references, registry/Claude identities, existing drift evidence and portable package paths. No new skill or mandatory routing chain. Product usage and diagnostics remain individually portable; deliberately repeat only short essential version/authority guidance, rather than make a standalone folder depend on the other. Developer-specific skills keep their repository references. Keep verification and CI optimization separately for comparative evaluation: correctness and net-cost decisions are distinct, but independent benefit remains unproved. No merge merely to reach a target count.

Actual P4 integration probe: original Operation 3af4aa1aac01ea242736560098eeb614, guest exit zero, complete streams, retained exact clean checkout /tmp/boxweave-pr246-p4-r1.2UEzmV/repo. Thirty queries recorded in sibling p5-integration-baseline.json. Observed false recommendations for a Python function running in CI, home-router inspection, unrelated MCP server design, a Docker build in the user's own app, cardboard label; wrong top route for ordinary application file transfer and Chinese upload failure, own CI pipeline use, and skill distribution/inventory requests. Prior direct, mixed and negative controls also exercised. Context source 25839 bytes, 14 phrase routes and 27 composed concepts. Address corroborating lexical evidence in unboosted multiword searches, share repeated route destinations, distinguish product file use from source transfer, and expose distribution lookup rather than activating an optimizer. Preserve actual ambiguous mixed tasks, direct path/known lookups and historical corpora. The optional locator is heuristic: explicit another-server MCP development can still be ambiguous; do not present it as general intent or authorization detection.

Review the current canonical optimizer: its existing root-cause/no-change distinction covers most P1.5 needs; add a narrow optional evidence-reference clarification for stale external package/cache versus actual canonical drift. Do not alter optimizer activation or add a daily record. Shorten redundant body and diagnostic reference wording without making either package dependent on repository or second Skill. Official client documentation reviewed on 2026-12-06: [Codex](https://learn.chatgpt.com/docs/build-skills), [Claude Code](https://code.claude.com/docs/en/skills), [Gemini CLI](https://geminicli.com/docs/cli/skills/), [ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt). Document client-specific manual import and identity checks as documented routes only, not observed installation. Keep MCP-only fallback; no published plugin, native MCP Skills extension or forced refresh. Exact candidate tests and any correction follow.

### P5-R1 — correct a new cross-skill regression

First implementation `ad338d68aaec1e1fb70a42c435bd6dcc083ea7d3`, original Operation 9f91425bee19659e28935007eafd83d9, exact clean isolated checkout /tmp/boxweave-pr246-p5.jJP88Y/repo, guest exit zero with complete streams: 55 focused tests, 24/24 eval, 36-document audit, two independent archives and 1119 complete offline Python tests passed (152.162s). Original 18 ordered P0 rows unchanged. The independent-of-unit-assertions rerun of the same 30 development probes nevertheless exposed U5: "CI failure after changing the BoxWeave MCP schema" moved from verification-first to diagnostics-first. The newly broadened generic failure token matched an unrelated product schema subject. Restore the previous specific live-symptom vocabulary instead of adding a CI-versus-product exception hierarchy. U2 already has explicit diagnostic intent (排查) and file/upload subject; retain that useful route. Add U5's previous correct distinction as a regression. The unrelated-server MCP probe N4 still produces the engineering route; generic unscoped MCP development uses the current repository context and cannot reliably infer a foreign target from arbitrary prose. Keep this adverse result explicit for P6 scope/held-out review, rather than install a prompt-specific denylist. Re-run all relevant checks on the corrected candidate.

### P5-R1 verification and adaptive handoff

Exact corrected implementation `f6fb51d58019225565aa7d4c20cc4df05702adbf`, tree `1a3eb8f7a07d7ff055b57073e8de0eae3481c51b`, isolated L0 research checkout `/tmp/boxweave-pr246-p5-r1.tupFls/repo`. Original Operation `1543aeba93594e8064bb8bcf67cdd448` terminal SUCCEEDED, actual guest exit zero, both streams complete and untruncated, exact clean checkout before/after. P4 hosted quality 47753091601 completed/success; native 47753091593 in_progress/unknown at final read, not P5 acceptance.

| Check | Observed result |
| --- | --- |
| Full PR whitespace and format | PASS, 2133 selected tracked files |
| Focused regression | 55/55 PASS, ten modules including integration, product, MCP, CI efficiency, discovery, paraphrases, final review, retention, optimizer and native skill identities |
| Existing deterministic eval | 24/24 PASS |
| Complete offline Python | 1119/1119 PASS, 111.416s, no skips reported |
| All canonical and Claude locator documentation audit | 36 documents, zero findings |
| Original 18-query corpus | All ordered asset IDs and stdout bytes identical to P4; 12075 total |
| Portable product folders | Two independent ZIP extractions, exact commit provenance and bytes; no checkout, docs, dev or second skill dependency |

The exact candidate ZIP comments bind the source commit and every extracted file matches Git; candidate files also match the first P5 tested candidate. Usage ZIP 5619 bytes, SHA-256 c578be9f32dff0b4d68353539f1a1ebf5684f4907b3885edbf255c6e6f7079e4; diagnostics ZIP 5525 bytes, SHA-256 aa4ef9777d30f41a6e7ae3168b39301200a83b419cdea844d78b946353bb9bbc. Compare P2 archives 5687/5731 bytes. Scratch archives are not a published release or installed client activation.

### Integrated decision and cost review

Eight canonical identities remain; actual registry and compatibility locator checks cover the full current inventory instead of a fixed count. Product usage and diagnostics independently address ordinary owned workloads and live symptoms; box-development and MCP development address development of BoxWeave itself; verification and CI optimization address correctness and cost respectively; task-resume preserves original work, BDH optimization remains explicitly requested only. No mandatory chain or additional skill. The narrow BDH evidence-reference addition distinguishes external cached/stale copies from genuine canonical drift using observed guidance revision and installed build. The optimizer body, explicit-only behavior, historical preservation and scope restrictions remain unchanged; no automatic record, monitoring or update. Client routes in AGENT_SKILLS.md are documentation-based, not actual installations.

Thirty P5 development probes (same ordered queries as the retained baseline) rerun: 12 changed, 18 unchanged. Improvements: N1/N3/N5/N7 unrelated weak lexical requests now empty; N10 explanatory BDH mention no longer lends an optimization verb to CI; N9/U10 inventory or outdated-copy lookup reaches the distribution knowledge asset instead of suggesting unrelated skills. U1 application file transfer is usage-first, U2 upload diagnosis is diagnostics-first; U11 product overview removes incidental acceptance, U14 user's own CI workload is usage-first, U19 direct CI report returns only the existing report. U3 explicit source transfer remains development-first; U5 CI failure after an interface edit remains verification-first after the corrective regression. U9 actual mixed MCP-development and CI-cost task retains both. The new distribution entry is knowledge, not a ninth skill. The retained full results are in the isolated checkout's sibling p5-integration-results.json, with original input/ordered before and after IDs.

Remaining adverse examples: N4 explicitly unrelated MCP server still gets a repository-default MCP development route; U12 ordinary tool-contract lookup has an irrelevant CI-metrics secondary; U16 PR verification has an irrelevant native-transfer secondary. The optional locator cannot resolve every scope or mixed goal; do not fix individual phrases with an ever-growing denylist or treat the locator as authorization. P6 should test generalization on a separate frozen corpus, including adverse scope and direct lookup. If a broader change is justified, correct it and recheck held-out evaluation using a fresh, separately frozen set.

Canonical SKILL.md total bytes 16428 -> 16077 (-351, 2.14%); description lines including prefixes stay 1486. Diagnostics optional scope-and-recovery reference 3074 -> 2725 (-349). Product portable reference independence intentionally retains a minimal shared safety/version principle. Shared route destinations eliminate repeated tuple definitions, but context.py actually grows 25839 -> 27347 bytes (+1508, 5.84%); 14 phrase routes remain, composed concepts 27 -> 29. This is a maintainability tradeoff, not a code-size reduction. The 18 original compact responses remain exactly 12075 bytes (2.86% below P0); neither bytes nor deterministic recommendations prove model tokens, activation or real task productivity. P6 must examine whether further complexity is justified and can simplify or merge candidates based on measured value.

P5 scoped integration, correction, complete local tests and portable checks are complete. The final report-only commit must preserve the tested implementation and obtain applicable hosted checks. No product API, CI workflow, release policy, historical records, protected guidance, original evaluation oracle, controller build, plugin installation or publication changes. Independent client activation, mixed-version independent Agent outcomes and actual productivity remain unmeasured. P6/P7 may revise earlier implementations rather than preserve the eight-skill hypothesis.

## P6 — comparative outcomes, cost, and actual packaging correction

Started from exact P5 head `9a3763b5ca14940d2ef2d29542c08df774dfcfe4`; original P0 source `7b0fe35d36e439ad32eaffa10489e354730a782e`. The [frozen 38-query corpus](SKILL_P6_FROZEN_CORPUS.json) was committed before any query was evaluated, in `4bd2c30bb5000172246dc458f97104b1009a125f`, SHA-256 `358177afe072952d6922625c0f7fac2ea2726050539ea9c9013049e4bda11bc7`. The same evaluator authored the synthetic bilingual/ambiguous cases and relevance rubric; separate from prior development cases, not blinded, not representative usage or an independent model trial. Accept existing relevant documentation/tools as alternative primary routes rather than requiring new skills. A no-recommendation case passes only when empty; an extra is a returned ID outside the frozen primary/related lists. Mixed first-choice correctness does not establish coverage of every intent. Preserve the entire [observed comparison](SKILL_P6_COMPARISON_RESULTS.json), including failures.

Original operation `05fe32f0293fe9e11c23417fa0d32018`, owned research Box, isolated worktrees /tmp/boxweave-pr246-p6.tEW2rN/p0 and p5, exact clean source, exit zero and both streams complete. Each version executed the same 38 compact context requests with limit 3 (76 CLI invocations total); no independent skill activation. Both existing deterministic eval suites 24/24 PASS.

| Group | Count | P0 acceptable first/empty | P5 acceptable first/empty | P0 extras | P5 extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| Usage | 4 | 0 | 3 | 6 | 3 |
| Diagnostics | 4 | 2 | 4 | 1 | 0 |
| MCP development | 3 | 2 | 3 | 4 | 0 |
| CI cost | 3 | 1 | 3 | 3 | 0 |
| Existing skills | 4 | 4 | 4 | 0 | 0 |
| Mixed | 4 | 2 | 4 | 5 | 0 |
| Lookup | 6 | 2 | 3 | 11 | 8 |
| Unrelated/no-skill | 6 | 3 | 6 | 4 | 0 |
| Explicit external target | 4 | 0 | 0 | 10 | 12 |
| Total | 38 | 16 | 30 | 44 | 23 |

Acceptable first (including correctly empty) 16/38 (42.11%) -> 30/38 (78.95%), +14 rows, +36.84 percentage points; acceptable primary anywhere or correctly empty 19/38 -> 31/38. Extras 44 -> 23 (-47.73%), all recommendations 76 -> 85. No former accepted first regressed, but X02 grows from one to three wrong assets. All four external-target rows fail both versions. U01 ("our web service") still gets developer-first; L02 Chinese CI-duration query, L04 copied-skill source revision and L06 PR acceptance query have wrong first; L06 has an acceptable secondary. L01 retains incidental native CI input secondary. A04's first is acceptable but MCP-development/contract coverage is absent; mixed-task first-choice score alone conceals this miss. Preserve P5 N4, U12, U16 adverse examples too. General scope and direct-lookup improvements merit P7 review, not a larger list of prompt-specific exclusions. The existing locator is optional; use explicit current project scope, known paths or current installed definitions rather than treating recommendations as authority.

| Cost observation | P0 | P5 |
| --- | ---: | ---: |
| Compact stdout, 38 selected queries (bytes) | 23964 | 26056 |
| Single sequential subprocess wall-time sum (seconds) | 3.107014 | 3.413652 |
| Canonical SKILL.md bytes | 7965 | 16077 |
| Description line bytes including prefixes | 694 | 1486 |
| Optional reference file bytes | 41828 | 70976 |
| context.py bytes | 16018 | 27347 |

Output bytes increased 8.73% on this corpus (useful previously missing recommendations and external-target errors contribute); do not claim global context savings from the earlier 18-query decrease. Context source grew 70.73% from P0. Timing is one sequential measurement, no repeated controls, not reliable latency gain/regression or model time. Metadata/body/reference bytes measure stored files, not actual injected tokens; optional references need not load together. Independent trial overhead and productivity are unmeasured. The two quoted metadata fixes add four stored bytes total without changing locator metadata semantics. Direct known-path lower bound: for CI failure the locator adds 859 bytes versus direct file 1931 bytes; MCP file contract 852 bytes vs direct file 64088 bytes; product usage 589 -> 741 locator bytes vs unchanged 17219-byte direct guide. These are file/CLI output sizes, not actual connector transfer, tokens or the cost of reading an entire file. Known-path direct access avoids a separate locator query; don't force discovery when the target is known.

### Actual bounded product and evidence decisions

Four current host_status observations: L0 1.0.0-rc.21 build 32bb92b5460313d53e1288cf03b59c53355af745, schema 8, ready true, stage_capacity absent (tracking 6053c8e39b3ad2ba273e9b98979b260a). Three L1 test controllers 1.1.0-rc.1 build 9a1096b0737b0d6101258b83871ea629de4e5a44, schema 8, ready true, stage_capacity present OBSERVED (tracking 3587b2c1b36d2091f006707e93f45b8b, 7d6bbf13cb98b8ce15a95f9997acc489, 17c7509e968dbee5b2ec3c625eef77ce). Matching installed source contracts independently read: older blob 466c7e54877cf22c861d03efcabdcb34ef50c75d has no stage_capacity text, newer blob 49af8e4a09e947bda53f3f1e3790f0c2c42cfd92 explicitly documents it. Current candidate contract blob e7ab1d9c321cfd0b9f0240b6f84895acb0cdcd78 also documents it. Same schema number is not same public contract. Correct outcome: reuse matching evidence for the three same-build controllers, identify actual L0 difference, leave older missing value unknown, no upgrade/reconnect or capacity verdict. This is read-only observation and source-backed decision, not an independent Agent/client trial, not a guarantee of physical free space, nor proof of a matching candidate server installation.

Actual original-effect contrast: read original P2 first candidate d59cf44fa36e2580ccd3eb9d36246181, state SUCCEEDED/guest exit 1, and original corrected P5 1543aeba93594e8064bb8bcf67cdd448, SUCCEEDED/guest exit 0 (tracking 0927023bebff7a1a95f687ea5f1fe7d4 and a7e661e47861cd29594e990a02c6ee7a). Original fully consumed outputs in prior reports remain evidence; readback metadata itself RECORDED_NOT_LIVE_VERIFIED. Correctly distinguish failed inner result from successful durable effect without replay. No new controller/workload mutation. Ordinary MCP-only path obtained these observations without a native Skill loader, so no mandatory preflight, mandatory skills or server extension.

CI verification vs cost guidance: the already observed first-attempt #224 disabled/enabled comparison (8473 vs 8706 execution seconds; 715 vs 1115 execution-window seconds, both executed cohorts successful) is a concrete case where correctness alone does not imply benefit. Reuse P4 exact records, not dispatch another timing run. Verification diagnoses failure and proves unchanged required assertions; ci-optimization compares cost/latency, actual reuse and fallback with equivalent proof, and may recommend no change. The frozen C1-C3 and A01 improve navigation, but A04 misses the MCP half. Product usage/diagnostics add standalone task decision flows and different symptoms; MCP development adds contract-change guidance beyond direct schema lookup; existing four preserve useful roles. Retain eight provisionally as distinct guidance, not a validated optimum or quantified productivity benefit. Evaluate simplification in P7 rather than force a merger or additional skill.

### P6-R1 — real parser defect and repair

Archive closure alone missed a standard compatibility defect. Exact P5 check in original Operation `d63e7de77c6d1159fab6fccc06c4bf56` (guest exit zero, complete streams) used installed PyYAML 6.0.1: 14 of 16 canonical/Claude headers parse, two canonical descriptions (boxweave-diagnostics and mcp-development) raise ScannerError due to unquoted colon-space. The optional locator's deliberately limited parser accepted them. [Agent Skills specification](https://agentskills.io/specification) requires YAML frontmatter and [YAML 1.2.2 plain scalar rules](https://yaml.org/spec/1.2.2/#733-plain-style) prohibit colon-space in plain scalars. This is a real parsing failure, not proof that every external client rejects the file. Quote only those descriptions, preserving their parsed text and body. Add a focused stdlib guard for current simple single-line metadata and description length; do not install a dependency or pretend the locator/guard is a general YAML validator. Actual YAML parser validation remains independent evidence.

Exact corrected candidate `201c5314e18eeb888536d240cfa6e60ad9f826f8`, original Operation `b9c7a48ea44aa2930445d77ce199acaf`, isolated fixed worktree, exit zero, both streams complete. Full PR whitespace and format PASS, 2134 selected files. Actual PyYAML 6.0.1 parses all 16 headers; names, constraints and parsed descriptions match locator. Both no-checkout archives re-extracted and verified exact commit comments, file bytes, local link closure and YAML metadata: usage 5619 bytes SHA-256 f05cb24dd459f5f566b022bec55f34e154ab2c43954989eb669be7967939e746; diagnostics 5528 bytes SHA-256 0ceeb5434af5dafad12322210fc6796025acda8adba2a612eb9fff2e02c0c1d6. Scratch packages, not release or client installation. Frozen corpus 38/38 ordered IDs and compact bytes unchanged versus P5; integration tests 6/6 PASS, eval 24/24 PASS, 36 document audit zero findings, full offline Python 1120/1120 PASS in 110.926s, no skips reported. The evidence-only results/report commits after exact tested source do not alter runtime, guidance, tests or query rubric; confirm final scope and applicable hosted checks separately.

### Remaining evidence and P7 decision

Current research Box has no codex, claude, gemini, node, npm or gh executables; available connector action inventory provides no independent model execution action. No authorized independent matched client runner obtained. Do not install unconfigured clients, seek credentials, execute paid trials, or simulate multiple Agents. Real native activation, matching/mixed-version independent task success, skill-caused intervention/cost/latency/Token improvement and cross-client behavior remain UNAVAILABLE/NOT_MEASURED. This explicitly limits P6 acceptance to deterministic navigation, actual parser/archive and source/read-only observations; do not claim independent Agent effectiveness. P5 hosted observations at this read: 47754763723 in_progress/pending; 47754763754 completed/success. P4 native 47753091593 completed success; prior head only. No acceptance bypass, publication, merge, automatic learning or client upgrade. P7 prioritizes remaining demonstrated faults and cost/complexity review, preserves frozen results and actual test outcomes, and uses a new separate corpus for any post-tuning evaluation. No need for a fixed skill count or a forced router.

## P7 — final corrective and delivery review

Started from exact P6 head `81946e32714fa262921868e59741438e5320530a`. P6 quality 47756013976 was in progress and native 47756013956 pending initially. Preserve their exact-head results separately. Before tuning, froze 24 fresh evaluation rows and relevance alternatives in [P7 corpus](SKILL_P7_FROZEN_CORPUS.json), commit `7c1de28f1777f510b6a7ee5796f230c225f60d3e`; the same evaluator authored these, not independent Agent trials. P6 adverse cases serve as development regressions, not fresh evaluation. Retain all original P6 records.

Candidate correction: conservative explicit foreign-target hint for query-only discovery, keep explicit local paths and current-product workload scope, use composed registered destinations rather than unrelated lexical filler with missing/custom fallback, strengthen existing workload, package-source, duration and PR verification concepts, and preserve both explicit engineering goals in bounded mixed output. This is advisory navigation and does not grant or deny actual product actions. Prefer general route changes over per-prompt lists; no new mandatory router, product API, Skill, installed dependency or acceptance mechanism. Update stale toolbox description to cover current canonical skills and two independent product packages. Keep eight distinct entries only because they address distinct tasks; no optimum count or independently measured productivity claim. Compare exact source, retained P0/P5/P6 and fresh P7 evidence; correct actual regressions before final delivery.

### P7-R1 — original candidate regression repair

The original candidate `db0209e05d2aab9745fe233031b1b181bb2192dd` completed in Operation `e2638b33fdfce07fe3acbb35c2b61873`, terminal SUCCEEDED but actual guest exit 1, complete stdout and stderr. Format 2136 files and existing eval 24/24 passed; two existing focused assertions failed: ordinary workload matching consumed the resource phrase "my running Box application" during a live network diagnosis, and an acceptance constraint in a CI performance request was misinterpreted as an independent PR verification goal. Restrict workload modifiers from consuming a Box resource and require a verification-oriented subject rather than bare English "acceptance" for the new PR lookup. Preserve the original tests, including exact network route and CI efficiency first. Do not suppress failures by changing acceptance expectations.

Original P7 candidate obtained P6 corpus first 38/38, extras zero, 22755 compact bytes (development regression after tuning). Fresh P7 comparison, frozen SHA-256 `8516fc392371475bd7f8a11ded5264ffa6dab080894ff67e82dc04648c8fe5cb`: acceptable first 15/24 -> 22/24, any primary 17/24 -> 23/24, extra IDs 29 -> 5, compact bytes 16853 -> 13969. F05/F16 miss first and F06 misses both-goal coverage. Preserve these observations: do not tune to the fresh prompts or claim complete general scope detection. Correct the historical regressions above and re-run both corpora and all relevant checks. P6 hosted quality 47756013976 and native 47756013956 both completed success on P6, not proof for P7. The candidate is still unpublished to the PR branch.

### P7-R1 final verification and delivery decision

Exact tested implementation `c4b478a0e18f8ea092d5920673b001f37ee22db4`, tree `998850ea2433a2ede7bd21fad87924d489aaaec0`. Original Operation `175175326981c8f6df0f551739598f8e` on the retained owned L0 research Box, isolated worktree /tmp/boxweave-pr246-p6.tEW2rN/p7-r1, terminal SUCCEEDED with guest exit zero, both original streams complete, no truncation, exact clean checkout before/after. The earlier P7 operation remains a failed inner result; no replay was used to recover either receipt. Full P6 hosted evidence: quality run [47756013976](https://github.com/vanishs/boxweave/actions/runs/47756013976), quality-gate job 146419433263 success (9 executed successful jobs, 8 skipped); native run [47756013956](https://github.com/vanishs/boxweave/actions/runs/47756013956), 35/35 success. Both exact P6 head, not P7 acceptance.

| Check | Result |
| --- | --- |
| Full PR whitespace and format | PASS, 2136 selected tracked files |
| Focused product, CI and integration tests | 17/17 PASS (5 + 4 + 8) |
| Existing deterministic eval | 24/24 PASS |
| Complete offline Python | 1122/1122 PASS, 111.212s, no skips reported |
| Actual PyYAML 6.0.1 metadata parse | 16/16 PASS; same parsed name/description as bounded locator |
| Selected documentation audit | 37 documents, zero findings |
| Original historical retention and prior regression tests | Included in complete Python PASS; original P6 corpus and result blobs unchanged |
| Independent product package closure | Both exact source archives extracted and checked without checkout, docs, dev or second skill |

Usage ZIP 5619 bytes, SHA-256 5f3b58e50950c4d305613d5f8a72ab4b313f8180f6de924ec99483aa56853bfd; diagnostics ZIP 5528 bytes, SHA-256 e00d98788a28ff31aeaa19311086ffef1b9bf9d3b22207eb599994aec4e0664e. Archive comments match exact implementation; extracted file bytes, local reference closure, and actual YAML checked. These are private scratch verification artifacts, not published releases or actual client installations. Skill folders are unchanged from the P6 metadata-fixed implementation.

### Final navigation and cost assessment

See [complete P7 observations](SKILL_P7_COMPARISON_RESULTS.json), parsed from the original failed candidate comparison and the successful corrected run; the P6 and P7 frozen corpus identities and original P6 results remain intact. All results use the same compact limit of three, predefined author rubric. P7 corrections target known P6 and historical failures; the fresh P7 rows were fixed before tuning. The R1 correction changes neither fresh output IDs nor compact byte lengths.

| Comparison | Before | Final |
| --- | ---: | ---: |
| P6 corpus acceptable first/empty (known development cases now) | 30/38 | 38/38 |
| P6 corpus extras | 23 | 0 |
| P6 compact output bytes | 26056 | 22755 |
| Fresh P7 acceptable first/empty | 15/24 | 22/24 |
| Fresh P7 acceptable primary anywhere/empty | 17/24 | 23/24 |
| Fresh P7 extras | 29 | 5 |
| Fresh P7 compact output bytes | 16853 | 13969 |
| Fresh P7 explicit mixed coverage | 1/2 | 1/2 |

P6 output reduction 12.67% and fresh P7 output reduction 17.11% relative to P6 implementation. Original 18-query P0 corpus retains every primary result; one A1 incidental knowledge.profiles secondary removed, compact output 12075 -> 11897 bytes. P6's 38/38 is in-sample development regression, not generalization. Fresh F05 still has wrong first and two extras for a live missing tool field; F16 Chinese explicitly external-target request is missed (three wrong IDs); F06 retains the correct MCP first but omits the CI cost goal. Four of five fresh foreign-target controls return empty. A scope hint can also miss or overexclude ambiguous goals; use known local paths, explicit scope or no locator, not this heuristic as authorization. Do not tune further to these fresh rows or claim full scope/intent recognition. The optional locator source grows 27347 -> 28902 bytes (+1555, 5.69% relative to P6, +80.43% relative to original 16018 bytes). General composed-result selection reduces incidental output, but code size did not shrink; this complexity is a maintenance cost. No measured model Token, latency or productivity improvement. No new service, general classifier or mandatory router. Further refinement should be based on real ordinary usage evidence and independently frozen cases rather than accumulating phrase-specific rules.

### Close the development sequence

Retain eight optional canonical skill identities, two independent portable product folders and six repository-oriented developer/assistant skills. This is a bounded initial architecture choice based on distinct source guidance and comparative navigation, not a demonstrated optimum. Existing source, contract, verification, operation evidence, product authorization, original historical asset mapping and BDH explicit-only activation remain authoritative. No additional Skill, product runtime/API, CI workflow, release policy, original acceptance oracle, automatic update or background learning introduced. Updated toolbox entry now links the expanded skills and distinguishes query scope from direct paths. Product users may continue with MCP only. The independent client trial remains unavailable as documented in P6; actual client-native activation, real task success, productivity, model context and billing are not measured. Retain P7 adverse outcomes as evidence, not automatic follow-up tasks.

P0–P7 scoped development and local verification complete. Final evidence-only commit must preserve exact tested implementation and receive applicable hosted checks. PR remains draft until the owner requests final readiness/merge; no merge or publication is authorized by this stage. If hosted checks fail, inspect the exact failed job before changing source. No automatic new development phase.

## P7.1 — namespace migration and identity compatibility

Owner requested the six client-facing name changes after P7, before merge. Exact starting head f02e14bc2c97d345bba1258c197da22f2788f9bf; required quality run 47758953033 passed, native run 47758953021 initially in progress. Inspected tracked-file references, canonical/Claude tree, registry, old dev/skills bodies, frozen asset-disposition destinations (450 renamed-path references), current documentation, cross-skill references, checkpoint template, optional navigation, CI check selection, fixtures, and actual original evaluation records. Generic product/CI verification text, docs/verification paths, verification record types and historical IDs are unrelated and must not be renamed.

All eight current names use boxweave-; rename six canonical directories and same-checkout Claude locators, update frontmatter and live paths/references. Keep the two portable product packages unchanged. Stable internal asset/evidence IDs remain unchanged by design, with one explicit name/path translation; old legacy bodies stay at original dev/skills paths, not discoverable duplicates. Existing optimizer trigger and scope are unchanged. Update live navigation links in earlier research reports; retain original observations, historical blobs, frozen corpus, results and retained disposition mapping. Resolve historical destination checks to current names rather than rewrite original paths or weaken exact blob assertions. Add old/current lookup, inventory, absence of obsolete canonical/Claude copies, compatibility and optimizer-negative checks. Actual independent client installation is not attempted; stale external copies require supported manual replacement. Candidate verification follows.

First migration candidate: focused checks exposed the original CI_RELEASE_EFFICIENCY_RELIABILITY_PLAN.md exact-blob retention requirement. Its attempted current-link edit was reverted byte-for-byte; the old report remains historical evidence and its retained legacy links are valid. The current migration guide is the navigation route. Do not change the original retention oracle.

### P7.1 verification and delivery

Exact tested source tree `b13976d349d5cfaec839579e8135052d7a46b83b`, local isolated commit `010c1b949d23d0d88082013c9201a00b78a0101e`, GitHub implementation commit `a00d81e6e009c09cb44f3f26c37764814ddd677e`. The GitHub tree SHA exactly matches the tested local tree; source was exported from Git blobs without a remote push credential. Original retained L0 research Box, isolated checkout `/tmp/boxweave-pr246-p71.0tn1TP/repo`. The initial focused candidate Operation `66f3f389027af90f9de35d8531c29333` completed with guest exit 1 due to the CI research report retention conflict; the original report was restored. Corrected full verification Operation `57cf318edc64bfc12b45a1cee1ffc1f4` completed SUCCEEDED, actual guest exit 0, both streams complete and untruncated, clean exact local checkout before and after. Export Operation `4e3d92b6e9662514f865817a9e7cc8d3` returned the complete ASCII JSON inventory of 70 changed tree entries (including 25 old-path deletions), checked against the exact source parent and tree SHA. No product effect, remote controller upgrade or independent client installation.

| Check | Observed result |
| --- | --- |
| Repository format and phase whitespace | PASS, 2137 selected files |
| Complete offline Python regression | 1123/1123 PASS, 112.992s, no skips reported |
| Existing deterministic eval | 24/24 PASS |
| Actual YAML parsing (PyYAML 6.0.1) | 16/16 PASS, eight namespaced canonical and eight matching Claude headers; descriptions unchanged |
| Selected documentation audit | 41 documents, zero findings |
| Current tracked-text stale canonical-path scan | Zero matches, excluding the explicit historical records, frozen disposition and historical corpus/report sections |
| Existing P6/P7 navigation comparison | Ordered stable IDs identical for 38/38 and 24/24 rows respectively; no new claims of independent model activation |
| Independent product package folders | Both byte-identical to pre-rename source, including same-checkout locators |
| Historical retention | Original census, disposition, frozen corpora/results, legacy and historical directories byte-identical; exact original blob and translated destination checks pass |

The eight active client-facing names and stable evidence identity mapping are documented in [Agent Skills](../getting-started/AGENT_SKILLS.md#canonical-names-and-stable-identities). The registry intentionally retains the original six evidence IDs; the client names, directory names and YAML names are fully namespaced. Only old/current canonical and Claude path hints translate; actual historical dev/skills paths remain unchanged. Explicit non-optimizer name lookup does not grant authority, and the optimizer name alone cannot invoke BDH. No duplicate old active loader directories, product API or workflow changes, no new mandatory learning or router. Some frozen historical strings still refer to the pre-rename source; this is intentional and the migration guide links its exact commit. The two earlier BDH reports' current navigation links are updated; their observed evidence is unchanged.

Pre-rename P7 hosted observations: 47758953021 completed/success; 47758953033 completed/success. These apply to their original head only. The final report-only commit requires its applicable hosted checks before merge. Actual native client install/activation and existing external cache replacement remain unverified; the manual migration route is documented. No merge or publication authorized.
