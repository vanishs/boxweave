# Script and maintenance engineering roadmap (#276)

Status: **S1 accepted at its recorded evidence boundary; S2 accepted; S3 conditional/deferred; S4–S5 accepted; S6 implementation complete, final exact-head verification pending**. Zero owner shell relay observed in the supported installed lifecycle cases below, not universal BOB acceptance. The real first UNKNOWN recovery through BOB is deferred, not passed. Baseline: `d5a502b60fef73954c34a7a45566ba299547ecdd` (v1 after v1.3.1 publication). The owner has narrowed #276 to scripts and development/release infrastructure before Controller changes. This supersedes the previous execution order, not its evidence or longer-term engineering goals.

## Scope and objectives

Improve script maintainability, lifecycle usability, isolated test reproducibility, release reliability and development cost. Preserve independently iterable install/uninstall distribution, the existing MCP product and Incus/SQLite ownership boundaries. Prefer evidence-led simplification over language changes or code-size targets. Do not modify Go production code, Controller runtime, worker scheduling, state schema/semantics, native capability policy, Guard authorization, MCP contract, or the existing forward-only version eligibility in this PR. Script/test/workflow/documentation changes must preserve those contracts. If a meaningful fix requires Controller changes, record the exact dependency and defer it to the separate Controller roadmap; do not implement it indirectly in a wrapper. No new product service, migration framework, release entitlement, or production Host mutation.

The previous full [engineering reliability and lifecycle plan](https://github.com/vanishs/boxweave/blob/4c12739ddc8ecf7e5fcab2839d247f8a3f6d9866/docs/development/ENGINEERING_RELIABILITY_PLAN.md) remains the reference for deferred E0–E9. E1/E2/E4/E5/E6/E7 and E3a/E3b/E3c are deferred Controller or cross-layer work; E3d/E8/E9 script-side investigation is brought into S0–S6 below. Incus compatibility classification, data-contract evolution and reviewed downgrade remain future objectives, not present capabilities. Existing v1.3.1 downgrade refusal remains unchanged. Script-level testing can gather evidence for those objectives without changing implementation.

## Subsequent roadmap decision (2026-12-10)

E3a is now active in [PR #283](https://github.com/vanishs/boxweave/pull/283)
under the [schema evolution plan](SCHEMA_EVOLUTION_PLAN.md). The owner has
ended the pre-publication no-migration policy for supported Stable data.
Schema 8 to 9 is the first concrete application. This does not change the
historical script-only scope or evidence of #276. E3b (downgrade) and other
deferred Controller investigations are not activated by this decision.

## Evidence carried forward

- Initial v1.3.0 review (then-v1 `614d2b9f27cd6a932b05a53e8ee8275f844dda4e`): [worker.go](https://github.com/vanishs/boxweave/blob/614d2b9f27cd6a932b05a53e8ee8275f844dda4e/internal/state/worker.go) returned from a Claim error before registering AfterExecute, Submit launched Execute directly, and some receipt/UNKNOWN writes were best-effort. Observed source paths, not yet a reproduced orphan. [store.go](https://github.com/vanishs/boxweave/blob/614d2b9f27cd6a932b05a53e8ee8275f844dda4e/internal/state/store.go) used a single SQLite connection, Schema 8 and centralized AdmitScoped; none is in itself a measured bottleneck.
- #275 merged; v1.3.1 was published. Owner's actual 1.2.0 to 1.3.1 upgrade completed with 29 Boxes (28 running, one stopped), prior reviewed-release UNKNOWN history before the upgrade, matching native before/after witnesses and authenticated MCP readiness. Remaining interrupted-after-preparation acceptance is separate; do not treat that case as passed. The previous refusal illustrates policy defaults and historical-ledger evidence being coupled to transition eligibility.
- Current preparation distinguishes required Project capabilities and absent-only preferences in [native_scope_common.go](../../internal/install/native_scope_common.go). [nativePeerFreshQuarantineReadPolicy](../../internal/install/network_peer_fresh_quarantine.go) includes the current preparation policy check alongside strict profile, bridge, ACL and scope checks. The exact checks have a security purpose; their coupling to feature availability is an investigation subject, not authorization to weaken them. [forward_upgrade_plan.go](../../internal/install/forward_upgrade_plan.go) rejects downgrade.
- Script census at the pinned baseline: complete recursive Git blob tree; tracked .py/.sh/.rb and executable extensionless dev/bwdev; 405 files, 4,419,184 bytes (decimal units), including tests/history; exclude workflow YAML, Go and duplicate packaged assets. 329 .py files, 3,714,304 bytes; 51 .sh files, 594,849 bytes; 24 .rb files, 109,840 bytes; dev/bwdev 191 bytes. Non-test Go 3,368,354 bytes; Go tests 2,198,606 bytes. These totals do not measure runtime complexity or technical debt.

| Top script (baseline) | Bytes | Share of scripts | Responsibility |
| --- | ---: | ---: | --- |
| scripts/uninstall_core.py | 281833 | 6.38% | Host retirement, archive, resume and purge |
| scripts/accept_s2_native.sh | 134678 | 3.05% | Disposable installed native CI acceptance |
| scripts/test_uninstall_core.py | 94434 | 2.14% | Offline uninstaller negative controls |
| install.sh | 60464 | 1.37% | Release acquisition, verification and installation/upgrade orchestration |
| scripts/s25_bridgehead_lab.sh | 46932 | 1.06% | Nested/bridgehead native acceptance |
| scripts/test_bwdev_evolution.py | 46544 | 1.05% | BDH learning/evidence tests |
| scripts/n2_installed_lifecycle.sh | 45691 | 1.03% | Installed lifecycle acceptance, retained historical bodies |
| scripts/pr211_project_repair_discard.py | 45052 | 1.02% | Project repair and abandoned Create acceptance |
| scripts/ci_run_report.py | 45025 | 1.02% | Read-only CI reporting |
| scripts/release_native_approval.py | 42830 | 0.97% | Release approval packet verification |

Top ten: 843,483 bytes (19.09%). Mutually exclusive path/name grouping: host delivery sources (install.sh, uninstall.sh, scripts/uninstall_core.py) 342,727 bytes / 3 files; release_* and test_release_* 888,170 / 79; ci_* and test_ci_* 298,396 / 21; dev/ and scripts with bwdev/harness in name 706,303 / 66; .github/triage/ 265,386 / 51; historical docs scripts 11,498 / 3; remaining 1,906,704 / 182. This grouping is provisional, not a complete caller/use inventory. Published v1.3.1 assets install.sh 60,464 B and uninstall.sh 282,259 B: install.sh embeds Python, source uninstall.sh invokes scripts/uninstall_core.py and the published uninstaller embeds its core. Most script bytes are not Host delivery code.

## Design precedents (documentation-level, not source audits)

| Reference | Useful pattern | Limit of analogy |
| --- | --- | --- |
| [Kubernetes kubeadm upgrade](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/), [version skew policy](https://kubernetes.io/releases/version-skew-policy/), [upgrade phases](https://kubernetes.io/docs/reference/setup-tools/kubeadm/kubeadm-upgrade-phase/) | Separate maintenance commands, staged changes and explicit version eligibility | No cluster orchestration or force recovery imported |
| [K3s installation](https://docs.k3s.io/installation), [uninstall](https://docs.k3s.io/installation/uninstall), [rollback](https://docs.k3s.io/upgrades/roll-back) | Self-contained install/uninstall and distinction between installation and data rollback | K3s uninstall deletes local workload data; backup restore can lose subsequent state; neither is our downgrade contract |
| [Cephadm](https://docs.ceph.com/en/latest/cephadm/install/) | Standalone Python-capable deployment tooling distinct from service daemons | No container orchestrator or assumption of arbitrary cross-version support |
| [PostgreSQL pg_upgrade](https://www.postgresql.org/docs/current/pgupgrade.html) | Dedicated migration program, explicit preflight and recovery limits for each migration mode | Different storage engine; old snapshot restore is not a lossless downgrade |
| [GitLab Omnibus architecture](https://docs.gitlab.com/omnibus/development/architecture/), [development setup](https://docs.gitlab.com/omnibus/development/setup/), [reconfigure](https://docs.gitlab.com/omnibus/development/reconfigure_in_detail/) | Configuration and maintenance logic organized separately; rapid package/recipe iteration | No new Chef-style configuration engine or automatic blanket reconfiguration |
| [Incus API extensions](https://linuxcontainers.org/incus/docs/main/api-extensions/) | Detect supported features, not infer them from version strings | Extension availability alone proves neither permissions nor safe native resource semantics |

Use these as options to compare against actual BoxWeave call paths. Do not copy another project's migration, version window or recovery policy wholesale.


## Script design decisions to investigate

### Long-term BoxWeave-on-BoxWeave development orchestration

This is a **project-wide, reusable development capability**, not an acceptance helper tied to #276, a single PR, a single lab, or one development phase. S1 is the first delivery milestone, not the lifetime or coverage boundary. The owner uses BoxWeave-on-BoxWeave deliberately to discover real product defects and missing capabilities through normal development. Preserve that feedback loop. Normal repeated development work in authorized nested labs should not require the outer Host operator to relay shell commands or manually transfer intermediate values at every step.

Keep the distinct product Plan, Apply, Verify, Resume and other review/recovery stages: these are useful operator safeguards, not defects to remove. The candidate development-only composition layer should organize supported test scenarios around the existing interfaces and report actual phase outcomes. It must not replace operator-facing commands or their approval semantics, introduce an alternate privileged path, or make the outer controller manage inner controllers. See [layer-relative host and ownership](../design/NESTING.md). Each supported layer has its own identity, credentials and authority; use actual layer-local authorized interfaces. When an operation requires a genuine approval, retain that approval through its supported route; do not synthesize it. A denied action remains denied.

Design for continued use across subsequent PRs, candidate versions and independent lab environments, at supported nesting depths. **Scope is the entire BOB development workflow, not just maintenance or staged approval.** Inventory actual development-tool consumers and avoidable repetitive operator work: installation/lifecycle/recovery, diagnostics, Artifact Handoff and native transfer, authenticated Python MCP client scenarios (including Box creation), build/candidate delivery, fixture setup, test execution, evidence collection and cleanup. These are examples, not an exhaustive list. Existing human-facing tools, credential interfaces and authorization checks remain valid; use only supported, already authorized access. Compare the existing native tools and maintained test helpers with reusable scenario entrypoints for ordinary permitted development. Do not add credential acquisition or hidden delegation mechanisms to make otherwise refused operations executable. Extend supported scenarios based on real needs, not a universal command executor. Prefer reusable existing development infrastructure over PR-number-specific scripts. Keep development tooling separate from production release behavior. Demonstrate repeatability across distinct candidates and independent lab contexts where supported, with actionable failures, original evidence continuity and minimal routine operator intervention. Document supported scenarios, remaining gaps and how future PRs reuse the capability in the appropriate existing developer documentation; do not create mandatory new ceremony or duplicate guides.

**P0 enabling deliverable, not optional polish.** The owner requires the normal development loop to be Agent-operated, rather than repeatedly delegating shell commands, intermediate data handling and verification to the owner. Establish a useful, repeatable test path before undertaking broad script refactoring. Minimize manual interaction on ordinary authorized disposable-fixture work; do not add repository-specific approval prompts where none are required. Reuse existing supported test entrypoints and CI fixtures; use scenario-level invocation and concise outcomes for test cases whose effects are already within the fixture's authorized scope. The test runner must exercise the actual product contract, not simulate success.

Acceptance is operational: demonstrate at least one real repeatable install/upgrade/recovery/retirement test cycle (separate applicable cases as needed), with a subsequent candidate iteration, from the intended development workflow; identify which cases can run without owner command entry, which require actual approval, and which remain blocked. Also assess representative non-maintenance workflows (artifact transfer and authenticated MCP functional tests) using their existing authorized test interfaces. Compare caller steps, owner interactions, elapsed time and diagnostic usefulness against the current flow. Record which cases are covered, legitimately require operator action, or remain unsupported; do not make passing one maintenance scenario the definition of BOB coverage. Zero owner shell-command relay is the goal for routine supported cases; do not claim universal autonomy or count a refused/unavailable case as passed. If a real approval is required, request that decision only through its supported route, not a long list of commands to execute. Prefer existing hosted test coverage for its intended CI scope where useful. Treat unresolved capability/authority gaps as blockers of the affected acceptance case, not as invitations to change execution path to evade a refusal.

Install, upgrade, uninstall, recover and resume use distinct observations and reviewed effects. Reduce duplicate caller-side orchestration while preserving the exact existing contracts. First inventory install.sh, uninstall_core.py, existing guided CLI/MCP paths, artifact_handoff.py, mcp_lab.py, mcp_testkit.py, mcp_acceptance.py, n2_installed_lifecycle.py, dev transfer helpers and maintained test fixtures; expand the inventory from actual callers. Reuse supported guided entrypoints and shared test helpers where they already cover the scenario. Separate read-only plan/status, explicitly authorized mutation, postflight and recovery of the exact original transaction.

The owner reports that multi-step Agent tests are difficult to operate, including tool refusals around intermediate artifacts and authorization inputs. Treat observed refusal as a distinct outcome, not as a reason to relocate or conceal the same refused action. Script improvements are for ordinary authorized testing, reproducible validation and avoiding accidental credential exposure, not for defeating platform/Agent controls. Do not build a proxy for refused actions, collect credentials from unapproved sources, silently synthesize approval, or turn a review into authorization. Preserve explicit review and approval boundaries; when a required authority is unavailable, stop with actionable status and the existing supported operator route. Existing approved CI fixture paths may be reused on their documented disposable scope; a successful lab result does not authorize a real Host effect.

Use stable, non-secret scenario inputs, explicit target/source identity and readable phase outcomes where supported. Keep only necessary protected artifacts in their intended local scope; do not log secrets or raw credential material. Preserve original IDs and receipts for correlation and recovery. Investigate stale/changed review, refusal/decline, unavailable credentials, lost replies, interruption, repeat invocation, supported resume and no-effect negative controls. No automated replay of ambiguous native actions, blind cleanup or generic root command runner. Do not invent a parallel approval protocol or expose new remote maintenance authority.

### Source organization and distribution

At the baseline install.sh contains roughly 1,076 lines of inline Python; source uninstall.sh is a small launcher importing scripts/uninstall_core.py via Python invocation; the packaged Release uninstall.sh already embeds its core. scripts/test_uninstall_core.py imports uninstall_core directly and tests it offline. The owner accepts investigating consistent importable source and standalone bundles, with the final choice based on S2 evidence. Initial recommendation: **retain importable Python source and self-contained published output**, rather than manually embedding nearly 5,000 lines of uninstaller source. Compare:
- Current asymmetric source organization, preserving existing direct import and offline tests.
- Both source wrappers manually embedding Python (simpler checkout single-file use, weaker normal import/test ergonomics).
- Both using importable implementation sources and deterministic self-contained packaging, with a convenient source entrypoint (candidate direction if actual iteration and release cost improves).

Inspect all consumers, source invocation behavior, bundle generation and exact-source/release verification before deciding. Keep one authoritative implementation per tool, maintain immutable historical assets and licensing, preserve help/no-args/read-only behavior and Python standard-library dependency. Do not publish additional assets, change public CLI, or force a Go rewrite merely for symmetry. Consider common utilities only after proving the same purpose and authorization. If no meaningful benefit, keep current structure. Verify source and bundled entrypoints against same cases and exact release bytes.

### PR-source RC validation

The existing [release operations](../process/RELEASE_OPERATIONS.md#operator-entrypoint) and [versioning](../process/VERSIONING.md#tag-only-rc-distribution) support an open same-repository PR targeting v1 as an RC source. Protected v1 remains the release controller, optional rc_expected_source pins the exact commit; the allocated RC tag does not change the Stable selector or tracked VERSION. RC packaging and distribution checks are not N2/S2.5 native acceptance, and documentation-only changes do not themselves require a release (explicit experimental source selection follows its own policy). Use existing authorized publication workflow only when a real packaged candidate is needed; record exact PR SHA, RC tag, asset checksums, CI runs and isolated installed test evidence. Never execute topic code with production publication credentials. Do not publish on every edit or alter Stable. A PR RC may outrank Stable and is not a rollback mechanism: use a disposable authorized test Host, not the owner's production Host. Distinguish local regression, ordinary CI, RC distribution, and installed native acceptance. No release is authorized by this planning edit.

## Per-stage evidence loop

For each stage, sync/reconcile current v1, trace actual callers, inspect existing tests, and reuse relevant evidence. Reproduce a concrete gap where necessary, compare practical alternatives including no change, adjust scope/order, implement the smallest justified changes, and verify against focused negative controls and applicable installed evidence. Record real results and known gaps. Close, defer or split tasks whose benefit does not justify added complexity. Require a new owner decision for material scope, safety, compatibility, release or product-contract changes. No mandatory extra procedural framework. Preserve supported historical recovery/receipt readers and relevant CI evidence. Do not infer from filename or size that a script is redundant.

## Active phases (script-only; S0–S2 accepted, S3 conditional, S4–S5 accepted, S6 final verification)

S1 is the first enabling milestone for the long-term BoxWeave-on-BoxWeave development capability, including future PRs; it is also the foundation for the rest of #276. S0 must be focused enough to produce an actionable first fixture and should not delay the first useful end-to-end test by auditing unrelated scripts. Broader inventories can be expanded during their respective stages. S3 is a supporting validation track from the earliest useful candidate, not a late one-off release exercise.

| Phase | Priority | Investigate and decide | Candidate work and acceptance |
| --- | --- | --- | --- |
| S0 | P0 | Full script/caller inventory, distribution entrypoints, Go command interfaces used by scripts (read-only inspection), install/uninstall/recover/resume workflow friction, real CI/RC and BDH dependencies. Classify observed defects, duplication, mandatory invariants, historical readers and hypotheses. | Produce revised order and bounded S1 scope. No Controller changes; no claim of reproduced faults without evidence. |
| S1 | P0 / enabling | Investigate a durable, reusable BoxWeave-on-BoxWeave development orchestration layer, existing guided paths, approved CI fixture helpers and test entrypoints. Inventory maintenance and non-maintenance scenarios, actual authorization requirements, redundant human work, and a maintainable location independent of any PR. | Demonstrate real repeatable candidate test cycles across candidates and independent supported lab contexts, with minimal routine owner shell relay, concise phase outcomes and unchanged Plan/Apply/Verify/Resume contracts. Validate read-only/no-effect, decline/stale/refusal, correct target, authorized success, interruption and original receipt continuity; document reuse and gaps for future PRs, including Artifact Handoff, authenticated MCP testing and other representative non-maintenance workflows. |
| S2 | P0 | Install/uninstall source organization, package generation, independent iteration, Python/Go interface duplication and compatibility. Compare current architecture, embedding both and deterministic bundles from importable sources. | Only justified script refactoring; maintain source and standalone Release behavior, focused mock tests and actual installed lifecycle checks. Preserve uninstall retirement/purge/archives and recovery contracts. |
| S3 | P1 | PR RC candidate validation workflow and reuse existing protected release plumbing; identify exact-head artifact reuse and distribution-vs-acceptance gaps. | Run relevant authorized experimental RC validation when needed, using a disposable Host and exact source/asset evidence. No Stable publication or automatic new publication authority. |
| S4 | P1 | Release scripts, repeated verification/reads, authenticated request handling, historical states and dependencies. | Simplify justified repeated work, retain immutable candidate integrity, approvals, recovery and protected controller identity. Test relevant release workflows; preserve provenance. |
| S5 | P1 | CI shell/Python acceptance fixtures and legacy bodies, real workflow callers, duplicate coverage and cost. | Consolidate proven common setup/teardown and reusable checks; retire only confirmed obsolete paths without losing historical proof or active recovery readers. Compare before/after acceptance coverage and cost. |
| S6 | P2 | BDH and auxiliary scripts; actual usage, existing alternatives, test value and redundant tooling. | Simplify justified helpers/tests/docs, preserve useful workflows and independent authorized evidence. Review overall script architecture and remaining gaps; final focused CI and applicable installed acceptance. |

Execution order S0 -> S1 -> S2 -> S4 -> S5 -> S6; S3 remains a conditional validation track, not a required intermediate publication. Use it only for a demonstrated distribution-proof gap with separate publication authorization. The phase IDs are new for the narrower PR; the previous E phases remain archived for follow-up. Controller work is not a prerequisite to close this script PR, and unresolved Controller defects must be handed off rather than hidden or treated as passed.

## S0 handoff

Owner authorized S0 on 2026-12-09 Pacific (called E0 in the request; current script-only numbering applies). First map actual callable development, transfer, maintenance and test entrypoints, explicit review boundaries and CI/Box consumers, then select the shortest useful supported repeatable test path for S1. Establish the baseline for caller steps and owner interaction; prioritize this enabling milestone over broad script inventories. Record any Controller-side limitations separately for future E phases. No production or test implementation changes in this S0 record.

## S0 — focused source investigation (2026-12-09 Pacific)

Investigated pinned v1 `d5a502b60fef73954c34a7a45566ba299547ecdd`; PR base is current. Read repository guidance, dev registry, canonical development/verification Skills, current developer and acceptance documentation, a complete recursive Git tree and targeted script/workflow sources. The earlier 405-script census remains the inventory baseline. This is a source/caller survey, not a live BOB benchmark, a reproduction of client refusals, or evidence of native success. No lab mutation, credential operation, release dispatch or Controller modification was performed.

### S0.1 Existing reusable capabilities and gaps

| Area | Actual entrypoint / consumer at baseline | Finding / next investigation |
| --- | --- | --- |
| Portable MCP tests | [mcp_acceptance.py](../../scripts/mcp_acceptance.py), [mcp_suite_profiles.py](../../scripts/mcp_suite_profiles.py), [tests/mcp](../../tests/mcp/README.md), [MCP Python acceptance](../verification/MCP_PYTHON_ACCEPTANCE.md) | Already provides an optional one-command runner, offline selection and smoke/affected/full profiles; documentation reports 19 full cases / 273 steps / 579 assertions. Reuse existing scenario definitions and authorized test interfaces rather than building a second MCP client or credential system. |
| MCP single-call / scenario composition | [mcp_lab.py](../../scripts/mcp_lab.py), [mcp_testkit.py](../../scripts/mcp_testkit.py), [mcp_suite.py](../../scripts/mcp_suite.py), [mcp_suite_batch.py](../../scripts/mcp_suite_batch.py) | Existing inspect/smoke, typed call, read-only recovery, scenario validation/run, batches, journals and reports. Mutation policy and authentication remain unchanged. Map missing non-mutating diagnostic and reporting ergonomics before adding a helper. |
| Hosted portable MCP | [mcp_suite_ci.py](../../scripts/mcp_suite_ci.py) and [N2 workflow](../../.github/workflows/v1-n2-installed-lifecycle.yml) | CI already calls the local acceptance implementation and shares profile selection; native specialists have separate evidence. Do not duplicate portable test coverage or assume hosted PASS proves nested installed behavior. |
| Artifact delivery | [artifact_handoff.py](../../scripts/artifact_handoff.py), [Artifact Handoff guide](../getting-started/ARTIFACT_HANDOFF.md) | Existing independent recipient uses authenticated artifact reads, exact identity, size, digest and exclusive verified publication. Existing Host-local export is a distinct authorized route, not equivalent to independent recipient evidence. Improve ordinary input validation/reporting and source selection only if a confirmed gap remains; retain existing access boundaries. |
| Artifact and MCP tests | [test_artifact_handoff.py](../../scripts/test_artifact_handoff.py), [test_mcp_acceptance.py](../../scripts/test_mcp_acceptance.py), [test_mcp_suite.py](../../scripts/test_mcp_suite.py) | Source shows authenticated local HTTP/replay, identity, no-overwrite, interruption and error-path tests, and test lifecycle/uncertain cleanup checks. They are existing coverage, not executed results for this revision. Reuse tests before adding new cases. |
| Source and candidate transport | [developer guide](README.md), [dev-environment Skill](../../.agents/skills/boxweave-dev-environment/SKILL.md), [transfer_plan.py](../../dev/transfer_plan.py), [staged_batch.py](../../dev/staged_batch.py) | Git is preferred for tracked files; current native tools for other bounded transfers; legacy planner is explicit/optional. Staged batch already provides exact-tree export and verification. Avoid a second general transfer protocol. |
| Build | [ci_native_build.py](../../scripts/ci_native_build.py), [CI developer tools](CI_DEVELOPER_TOOLS.md), [S2 workflow](../../.github/workflows/v1-s2-native.yml) | Existing exact-source build/reuse checks and local build procedure. Keep local, hosted and packaged identity distinct; reuse rather than duplicate the build pipeline. |
| Maintenance | [install.sh](../../install.sh), [uninstall.sh](../../uninstall.sh), [uninstall_core.py](../../scripts/uninstall_core.py), [Doctor/Recover](../process/DOCTOR_RECOVER.md) | Installer already has guided and resume routes; uninstaller source is importable and release is standalone. Product reviews are meaningful. Survey status/diagnostic ergonomics and ordinary test fixtures without altering review/authorization or composing actions that have been refused. |
| Actual installed fixtures | [n2_installed_lifecycle.py](../../scripts/n2_installed_lifecycle.py), [n2_installed_lifecycle.sh](../../scripts/n2_installed_lifecycle.sh), [accept_s2_native.sh](../../scripts/accept_s2_native.sh) | N2 and S2 have explicit clean hosted VM checks; the Python N2 helper documents disposable Box applicability, subject to its own prerequisites. The shell lanes are not general BOB runners. Preserve test scopes and evidence; do not transplant hosted privileges or automatic confirmation paths. |
| PR RC | [release operations](../process/RELEASE_OPERATIONS.md), [versioning](../process/VERSIONING.md), [release_rc_distribution.py](../../scripts/release_rc_distribution.py) | Existing protected v1 workflow selects a same-repository PR source and binds exact candidate identity. RC remains distribution-only; investigate actual exact-head availability when S3 is authorized. No new release mechanism needed at this point. |
| BDH entry and validation | [dev/README.md](../../dev/README.md), [dev/INDEX.md](../../dev/INDEX.md), [Makefile](../../Makefile), [quality-gate](../../.github/workflows/quality-gate.yml) | Optional bwdev discovery and verification already exist; Make includes MCP, uninstaller, BDH and all-Python test discovery. Keep ordinary direct tools first-class. No new daemon, mandatory harness, generic root runner or credential broker. |

### S0.2 Decision: reuse first, add only demonstrable gaps

The source evidence changes the starting hypothesis. A substantial composition layer already exists for portable MCP acceptance, file transfer, exact-source builds and CI diagnostics. A new universal BOB wrapper would duplicate those responsibilities and obscure differences between recipient, client, lab and Host authority. Prefer the existing maintained runners plus narrowly justified development-only improvements that do not change their authority. The desired consistent caller experience is a goal, not a reason to combine unrelated privileges.

First candidate work, subject to confirming the actual gap: improve discovery of the supported scenarios and concise preflight/status/reporting for ordinary development, using existing scenario/profile validation and actual evidence. Compare current direct use, a small shared non-sensitive reporting helper, and no change. Avoid adding a new command framework unless a concrete use case cannot be served by the existing tools. Preserve raw results where appropriate for authorized local review; report precise reasons for blocked, skipped, failed and passed cases separately. Existing supported authenticated tests may be executed within their own authorized scope; lack of access or an actual refusal is not a test-tool defect to route around.

### S0.3 Baseline and revised sequence

The owner reports repeated shell relay and manual input during BOB development. The specific historical platform refusal messages and invocation counts are not available as independently inspected evidence in this source pass. Do not claim that all reported friction comes from redundant repository checks, or promise that changing repository scripts resolves external tool refusals. Establish an actual baseline with permitted offline planning/validation and read-only diagnostics, then compare a normal supported test run where available. Record scenario, exact source, environment, tool interface, call/owner-action count, actual result, evidence class and reason for any remaining block. Do not reproduce denied effects merely to collect a baseline.

Revised order: S0 source survey -> S0 observed baseline where available -> S1 smallest justified reusable improvement and focused verification -> S2 organization/package investigation, with S3 exact-candidate RC only when needed and authorized -> S4/S5/S6 by actual findings. Keep deferred Controller work separate. The source survey is complete at this focused level; full per-script caller audits, installed repeatability, quantitative interaction metrics and RC verification remain pending. S0 stays in progress until the baseline/first scoped decision is recorded. No production code change or publication has occurred.

### S0.4 — Common Python composition feasibility and observed baseline

Follow-up to the owner's proposal for a common Python development tool. Pinned source remains v1 `d5a502b60fef73954c34a7a45566ba299547ecdd`. This is an architecture feasibility decision, not an implementation or authorization to expand tool access.

**Concrete reuse boundaries.**

| Existing implementation | Observed reusable interface | Boundary / limitation |
| --- | --- | --- |
| [dev/harness/cli.py](../../dev/harness/cli.py) | Lazy command registration, per-command run returning data and status, JSON output | Natural candidate for a thin discoverable entry; retain direct scripts; no compulsory BDH lifecycle |
| [dev/harness/common.py](../../dev/harness/common.py) | Repository identity, bounded Git observation, path validation and local error classification | Local helper errors are not proof of remote admission or platform authority |
| [scripts/mcp_suite.py](../../scripts/mcp_suite.py) | Validated bounded MCP scenarios, typed input references, assertions, captures, original-operation waits, journals, failure classification and call/time counts | MCP-specific runner, not a general shell/file/maintenance workflow engine; UNKNOWN remains blocked |
| [scripts/mcp_suite_profiles.py](../../scripts/mcp_suite_profiles.py) | Existing manifest/profile selection and offline plan counts | Offline plan is not installed execution |
| [scripts/mcp_acceptance.py](../../scripts/mcp_acceptance.py) | Existing scenario acceptance entry and shared implementation used by CI | Preserve established authorization and test scope; no new credential or privilege broker |
| [scripts/artifact_handoff.py](../../scripts/artifact_handoff.py) | Importable handoff implementation, verified artifact identity, exclusive local publication | Independent recipient read-only transfer has its own authorization and evidence; do not substitute another identity or silently chain a refused effect |
| [dev/staged_batch.py](../../dev/staged_batch.py) | Exact source-tree snapshot/export and registered checks | Keep source/delivery evidence separate from installed product behavior |

The selected portable manifests contain 19 distinct cases (v1: 7, P4: 7, P5 readonly: 1, P7: 4). Recounted six actual scenario definitions at this revision, rather than extrapolating from documentation:

| Scenario | Defined steps | Assertions | Original-operation waits | Captured fields |
| --- | ---: | ---: | ---: | ---: |
| project-review-clean | 4 | 21 | 0 | 6 |
| inventory-readonly | 10 | 28 | 0 | 4 |
| filesystem-artifact-roundtrip | 8 | 12 | 5 | 3 |
| filesystem-staged-transfer | 16 | 36 | 9 | 2 |
| lifecycle-observation | 23 | 53 | 9 | 4 |
| artifact-staging-lifecycle | 12 | 40 | 6 | 3 |
| Total | 73 | 190 | 29 | 22 |

These are static scenario-definition counts, not observed tool calls (polls and preflight can increase calls), elapsed time, or an estimate of saved owner actions. They demonstrate substantial existing composition coverage. The actual scripts were not executed for this count.

Read-only connected-tool baseline, 2026-12-09 Pacific: three direct invocations, no owner shell relay, no credential operations, no resource modifications. L1 test1 host_status returned an internal tool failure; cause not established. L1 test3 host_status succeeded, reporting build 1.2.0-0.gpu.9, commit ab17504f04064269f8befaa4ce14a91963082100, Schema 8, Incus 7.7, ready and mcp_ready true, one owned Box and a retained UNKNOWN requiring review. It reported trusted-client approval unavailable; this is not a usable approval path. L1 test3 box_list returned one item and no continuation. This is connected read-only observation against an older installed candidate, not proof that current v1 or the future Python tool works. No attempt was made to settle the outstanding operation or to use a different execution path for an unavailable authority. test1 availability and test3's historical issue remain distinct from the script source findings.

**S0.5 — S1 scoped decision.** Compare three approaches: independent helpers (little shared UX), a small common Python library plus explicit scenario-oriented entrypoints (preferred hypothesis), and a generic workflow language/executor (defer; existing MCP scenario runner already covers its useful domain). Investigate optional integration with bwdev's existing lazy command interface instead of introducing another mandatory entrypoint. Reuse existing modules and their error contracts, typed ordinary inputs, source/target identity, non-sensitive status/reporting and existing artifacts; do not build a new workflow interpreter, permission model, credential acquisition system, generic privileged command bridge, or automatic approval mechanism. A common invocation interface does not make independently authorized effects interchangeable. Preserve explicit operator decisions and genuine external access limits.

Proposed first implementation slices, each contingent on focused investigation:
- S1.1: select a small common result/discovery interface for existing read-only and offline development functions; compare direct runner, thin optional bwdev adapter and no change. Demonstrate source/candidate identity, clear evidence kind, machine-readable outcomes and actionable failure classification without duplicate state storage.
- S1.2: evaluate reuse of existing MCP profile planning and reports; exercise ordinary permitted read-only workflows, then existing independently authorized acceptance cases within their documented scope. Compare actual caller invocations, owner interventions, assertions and elapsed time. Avoid a new MCP transport or second scenario format.
- S1.3: assess non-maintenance workflows (artifact verification, staged source delivery and build evidence) individually against existing supported interfaces; implement only a confirmed ordinary ergonomics gap. Preserve independent recipient/Host identities and access boundaries. No alternate route for an actually refused effect.
- S1.4: review existing maintenance diagnostics and test fixtures, keeping Plan/Apply/Verify/Resume and actual approval semantics intact. Determine which ordinary supported test cases can be validated with existing automation and which require operator decisions. Test interruption, stale evidence, refusal and wrong-target controls; report unresolved native/authorization gaps.
- S1.5: document the reusable BOB entrypoints in existing developer guidance, compare actual repeated candidate runs when supported, and decide whether to extend or simplify the approach. Carry live validation to S1/S3, not an endless S0 survey.

S0's focused discovery and architecture decision are complete. The observed baseline is partial (only connected reads, no live Python scenario execution). Broad release/CI/BDH caller audits remain in S2–S6 as appropriate. S1 implementation, installed cross-candidate repeatability, end-to-end owner-interaction comparison and actual RC publication remain pending; none is claimed PASS. This scope decision follows the owner's common Python proposal while retaining original tool interfaces and the script-only PR boundary.

### S1 — first implementation and outstanding acceptance

Owner requested S1.1–S1.5 in order. Current baseline and PR remain script-only. The first useful shared entrypoint is a small optional offline adapter in dev/harness/bob.py, registered under bwdev, rather than a new general execution engine. It provides local source identity, a catalog of existing tools, and the existing MCP profile plan in a consistent result envelope. It does not add authority, credential handling, automated maintenance effects or a route around client/tool refusals.

| Slice | Work completed in this change | Outstanding |
| --- | --- | --- |
| S1.1 | Optional bwdev entry, catalog, source observation, explicit local/offline evidence kind and error codes | Exact-checkout regression/CI |
| S1.2 | Fixed invocation of the existing offline MCP profile planner; selectors and output scope checked; direct-vs-adapter parity test added | Execute parity in full checkout; actual installed independently authorized Python acceptance |
| S1.3 | Reviewed artifact, staged source and build interfaces; surfaced original entries and guides without duplicating data movement | Measure actual remaining non-maintenance workflow friction; no new live transfer wrapper |
| S1.4 | Original install/uninstall/recover entrypoints and documentation preserved; no effects or approvals added | Real supported installed lifecycle and interruption/wrong-target acceptance; not yet performed |
| S1.5 | Documented entry and focused tests, retained direct tools | Repeated candidate comparisons, actual owner-interaction metrics and applicable CI/native acceptance |

Six focused unit tests passed in a local temporary fixture with the exact new Python module and tests, a minimal substitute for the existing common helper and mocked planner output (catalog, selector and result boundaries). The full-repository planner parity test is added but not run locally: this environment cannot resolve github.com for a repository checkout. This is not full-source or installed evidence. No release or lab changes performed. S1 remains open. Do not count the discovery/plan layer as end-to-end BOB automation or claim that it resolves prior client refusals.

### S1 follow-up — owner acceptance criterion and offline report composition

Owner clarification: zero human shell intervention is the target for the whole BOB development workflow, not just a phase, individual command, or PR-specific fixture. #276 is not fully resolved to the owner's standard until representative repeated development cycles demonstrate this outcome. Record actual owner shell commands/relay separately from genuine approval decisions, Agent calls, tool failures and remaining unsupported workflows; do not count an unexecuted or blocked scenario as zero-intervention success. Keep existing human-facing Plan/Apply/Verify/Resume, authentication and approval semantics intact. This criterion does not grant authority to bypass client/platform restrictions. See the updated canonical developer guide.

Previous candidate `4dcc5abb866299b8c406c0ed3fa8d92f9d357743`: [Quality Gate run 48494435653](https://github.com/vanishs/boxweave/actions/runs/48494435653) succeeded, including complete offline Python regression, static checks, Go race tests and both architecture builds. S2 native run 48494435559 was in progress at observation; not a final native verdict.

S1.2/S1.5 improvement: portable acceptance already writes a stable run index, but comparison required manual extraction of stage outcomes and counters across runs. Add optional offline bob mcp-report for one to eight explicitly selected report directories, using their existing index.json and a bounded validated field projection. Preserve the recorded verdict and evidence kind; do not treat the read as new live proof, infer missing owner-action counts, read credential records or replay any original. Compare selected cases only, not performance equivalence. Added regression tests for missing/corrupt indexes, source mismatch, incomplete recorded success, blocked states, symlink refusal, size bounds and CLI output. Current change awaits full repository CI; no new local test execution is claimed.

### S1 implementation batch — reusable MCP foundation

Build and validate coherent batches of reusable modules before remote CI. The first batch combines original observation/Exec verification, staged transfer and copy, sealed Artifact verification/publication and compact journal inspection. The optional typed workflow compiler composes these existing module contracts into the existing scenario runner; it does not introduce another transport, arbitrary command executor or persistent task controller. Its offline catalog and reviewed plan bind exact stage inputs, candidate identity and source digests. Preserve the independently usable tools.

Native historical-candidate witnesses: two independent installed controllers passed the existing staged-transfer and cross-Box-copy cases (75/76 recorded stage calls; 59.930/62.787 seconds); the new composed upload/seal/publish/copy scenario subsequently passed in the independently installed f440056b74eab6a14fba7b539d2d764227fe9870 lab (21 steps, 30 scenario calls, 70,013 bytes, independently verified Artifact digest, 45.378-second enclosing fixture cycle, exact cleanup). Ordinary owner shell relay was zero in these witnessed runs. These are local native development-tool observations, not acceptance of the current candidate or a real independent recipient.

Remaining batches cover workspace/source/build/test integration and the existing installed lifecycle paths, then broader cross-candidate composition and end-to-end verification. B2 witness: the next local source commit 1bd9ec5e1dfb9aefbea48b44ed430c294ef52c48 was bundled (11,177,920 bytes), transferred to an independent retired lab, verified, checked out at its exact tree and built using the existing pinned Go 1.26.10 CGO candidate recipe. All four selected Python check groups and candidate build/SQLite smoke passed; local binary 40,191,760 bytes, SHA-256 1a56e097f99239a7cd8caebd5910a43698a74cae270e77be273ae15894ac545d. No release claim.

B3 witness: read-only installed status/maintenance Doctor and fresh plan returned; Doctor reported three review blockers. Fresh plan preflight reported KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED. Upgrade of the historical installed lab returned not ready (UPGRADE_NATIVE_QUARANTINE_UNVERIFIED); matching historical retirement wrapper refused the unrecognized ledger.sqlite.artifact-stage state file; retirement-resume refused absent matching original audit. These are recorded native refusals, not successful lifecycle acceptance. The adapter now projects typed diagnostics, preserves private evidence, and retains independent original authorization and approval. No Apply, Recover mutation or retirement was performed. Full installed lifecycle and cross-candidate acceptance remain open.

B3 follow-up: the actual historical Doctor's policy MATCH was version-relative.
The new advisory triage tool compared six observed capabilities to the exact
candidate source: five matched, one differed (GPU policy). It also confirmed
the historical retirement source did not mention the rejected Artifact Stage
layout marker, while the candidate source did. This is source/evidence
comparison, not a proof of the sole upgrade blocker or permission to use a
different uninstaller. The matching installed local project-repair plan
returned MATCH, repairable=false, nine observed settings. The tool retains
that state separately from upgrade readiness and recognizes absent original
retirement evidence. The known LXC fresh-plan policy-bytes warning is an
observation requiring review, not by itself a refusal. No native policy,
state layout or original journal was altered. B3 remains partial.

Historical retirement follow-up: the exact f440056b installed Controller
already includes the Artifact Stage runtime introduced by af24ec55, but
its matching uninstall reader does not recognize the directory. The
native stage-aware retirement fix is already present in 584ad92d
(including bounded ownership, content and archive verification). The
current maintenance contract requires the matching verified wrapper and
binary; do not substitute an unrelated newer uninstaller for historical
state. BOB now classifies this definite refusal as NOT_READY, emits only
fixed known stage markers, and reuses that projection in triage. The
retirement regression explicitly creates the real controller directory
names independently of the uninstaller inventory, so a missing reader
entry cannot silently disappear from the test. The old installed lab
still requires a supported forward transition or a separately reviewed
matching maintenance correction; no retirement effect is claimed.


B3 composition follow-up: the local maintenance-preflight adapter now
consumes an exact successful workspace build receipt, rechecks the source
tree, binary and wrapper digests, and composes the existing native plan.
The independent retired lab successfully observed the retained candidate
and LXC policy-byte review warning without installation. The continuation
review binds the original journal, controller Project/commit and work
identity. Eight original Operations from the prior 21-step native witness
were re-observed as SUCCEEDED through the authorized read-only local MCP
acceptance client. The new recovery-review adapter inspected the exact
previous Artifact original and observed native NOT_REQUIRED/ORIGINAL_TERMINAL,
without replay. UNKNOWN/missing-receipt and review-only outcomes have
focused regression coverage, not a live UNKNOWN reconciliation witness.
These are reusable foundation tools; native lifecycle effects, real
interruption/recovery acceptance and B4 unified execution remain open.

B4 initial general composition: `bob_local.py pipeline-catalog/plan/run/inspect`
provides a single typed ordered stage manifest over workspace, MCP workflow,
continuation, native-lane description and terminal lifecycle preflight.
Compile-time dependencies bind the reviewed plan; exclusive intent/result
files and receipt digests preserve incomplete steps without automatic replay.
Use existing adapters rather than a second MCP runner. The N2 hosted lane
retains its fresh hosted Ubuntu VM predicates; a nested lab is not such a VM.
Actual lifecycle mutation/positive recovery and repeated current-candidate
acceptance remain open.

B4 continuation extension: explicit successful nonfinal stage pauses bind
the completed prefix and exact remaining manifest; the same pipeline can
resume only the unstarted suffix. An exclusive directory lock and durable
intent/result/pause records prevent overlapping local execution and reject
a missing/uncertain result, changed plan or changed receipt. This is not
automatic recovery of an interrupted mutation or an approval mechanism.

B4 source handoff extension: the portable source receipt records exact
commit/tree and bundle bytes independent of sender paths. Local source export,
receipt-checked preparation and checks/build on the prepared tree compose
as typed stages; a transferred bundle and receipt can be imported at an
independent Box. Use the existing native transfer for cross-Box delivery
rather than the small in-memory staged-upload helper. The receipt does not
confer transport authority or prove source trust. This remains development
source handoff, not full lifecycle acceptance.

B4 candidate handoff extension: portable receipt export/import carries
the exact original build receipt digest, source identity, version,
architecture and matching binary/wrapper digests across environments.
The recipient verifies the explicitly reviewed bytes and uses a private
exclusive copy; this is not a local build proof or release attestation.
The typed pipeline composes candidate import with terminal native
maintenance preflight without rebuilding or changing native authority.

Consolidation: use one reviewed-object reader for portable source/candidate
receipts, including duplicate-key rejection. Pipeline receipts now bind the
actual bounded MCP journal bytes; inspection and continuation recheck that
binding. Existing unbound historical journals remain evidence, not new
resume inputs. All new test modules are discovered by the existing
ci-python target; no additional CI lane is needed for these regressions.

B3/B4 historical preparation follow-up: add an explicitly selected
`upgrade-preparation` maintenance plan and terminal preflight stage over the
existing candidate-native cold Project review. Verify exact distinct installed
commit, Project, stopped state and IDLE Forward status; no service pause,
restart, policy application or implicit fallback. Keep the actual documented
host review and original transaction contracts. A missing or active stopped
state observation is a typed NOT_READY / NOT_RUN result, not an approval.

The prior published PR head 1af2f3e38de24fd916fbe4c35a7e5460c7ee555e
passed [required quality gate](https://github.com/vanishs/boxweave/actions/runs/48525929637)
and [disposable real native acceptance](https://github.com/vanishs/boxweave/actions/runs/48525929618),
including nested S2.5 and installed lifecycle lanes with original assertions.
This is current-head native fixture evidence, not a complete BOB pipeline
witness or evidence that the historical lab has been upgraded. The optional
portable MCP suite step also completed, but its advisory verdict is separate.

Actual local BOB negative witness: Exec 310580d602964e26fcf3ea766fd96b7e
exit 0 re-imported the reviewed prior da77c065 candidate and independently
checked the exact historical f440056b installed source in the retained lab.
The candidate-import stage passed and terminal preparation stopped at
CONTROLLER_NOT_VERIFIED_STOPPED (native plan NOT_RUN), with no approval
granted; recorded pipeline inspection returned REVIEW_REQUIRED. Fresh
post-observation retained the running historical controller and IDLE Forward
state. The evidence is retained in the development lab under
/tmp/pr276-b3-preparation-witness-jc4hm67r. Zero owner shell relay for this
witness; it is a blocked-branch test against historical candidate bytes, not
positive preparation, installation, retirement, or whole-BOB acceptance.
Focused BOB local tests (36) and uninstaller tests (86) passed; a fresh normal
PR CI run is required for the new source batch.

The first typed stage set is not the final general orchestration layer. S1.3 is partial; S1.4 and S1.5 remain open. The whole-BOB zero-human-shell goal remains unverified. No new authorization path, RC publication or Controller changes.

### S1 B3/B4 — clean lifecycle control and typed execution adapter

The independent v1.3.1 clean install/empty scoped retirement control passed
with no owner shell relay (PR #276 comment 7583909537). It used the original
matching released wrappers, local plan files and temporary Python, not the
new BOB adapter. Add the reusable local lifecycle-plan/apply/inspect entry
with exact source and native review binding, an explicit separate approval
decision, bounded postconditions and no replay of an uncertain original.
This does not grant authority to the read-only pipeline or replace native
approval. Initial execution support is intentionally limited to fresh install
and empty scoped retirement. Positive installed acceptance of this adapter,
upgrade, recovery and broader cross-candidate orchestration remain open.

S1 actual typed lifecycle witness in disposable pr276-fresh-uninstall-lab:
fix the distinct machine-id/native Host digest domains after the initial
read-only adapter refusal. v1.3.1 Install and empty Uninstall passed through
bob_local; v1.3.0 Install and v1.3.0 -> v1.3.1 forward Upgrade passed; the
installed Project Repair restored one intentionally absent snapshot capability
and independently observed MATCH. All effects used explicit local approvals
of their original native plans. No owner shell relay. No UNKNOWN original
was settled by Project Repair. Original operation IDs: install
9c8be73161d4a9d446554f3f83df976c, retirement
7097d76ba31a142e06f1bc721404369d, upgrade
b0db2577e3a88fc2c031ead6b687ff04, project repair
2b7e36815f339c379a915e4e6a04fda3.
The typed independent-recipient Artifact handoff stage uses the existing
client/copy contract. Installed authenticated acceptance remains separate.

### S1 remaining integration and evidence boundaries

Issue-bound recover-issue uses the exact installed binary, current issue and
original ID, private native stdout JSON, original expiry, explicit local
reviewer and distinct durable recovery key. The native durable postcheck is
reported separately from independent MCP/Native settlement, preserving an
UNKNOWN that has only been reviewed and released. The clean installed lab
Doctor reported no issues and zero active Operations; no positive UNKNOWN
fixture was available there. Do not manufacture a ledger original or emulate
the hosted-only native acceptance environment.
The lifecycle-review pipeline stage binds an earlier build/import receipt
where needed and returns the same native review receipt accepted by the
separate lifecycle-apply command. Pipeline review cannot authorize apply.
A real read-only Project repair pipeline observed MATCH/NO_CHANGE_REQUIRED.
The live independent-recipient Artifact attempt was blocked at the platform
check of the separate local test credential creation call; no original
Operation or successful credential was observed. Do not repeat or relocate
that refused credential action. The existing independently authorized
Volume acceptance fixture now also exercises the BOB recipient adapter on
its already sealed file, without new credentials or remote mutations.
Its actual installed CI result is pending; wire and source tests are not
installed proof.

### S1 evidence reconciliation and developer entrypoints

The exact af07e380 head passed [Quality Gate 48549932138](https://github.com/vanishs/boxweave/actions/runs/48549932138)
and [Native Acceptance 48549932242](https://github.com/vanishs/boxweave/actions/runs/48549932242).
[Installed scoped job 149164344516](https://github.com/vanishs/boxweave/actions/runs/48549932242/job/149164344516)
records BOB_INSTALLED_ARTIFACT_RECIPIENT=PASS for 1,048,576 bytes.
[Portable advisory job 149164344011](https://github.com/vanishs/boxweave/actions/runs/48549932242/job/149164344011)
records MCP_PORTABLE_PROFILE=PASS and exit 0. This proves the existing
independently authorized CI contexts, not the earlier refused local client
preparation. Original D4 Guided Recover and D5 authenticated postcheck
passed, but neither proves first execution through BOB recover-issue. The
separate positive fixture edit was refused by the platform (PR comment
7588790349); no code was committed for that edit. That acceptance gap is
still open, and must not be represented as a completed effect.

Original local Apply indexes were re-read in the two retained disposable
labs (read-only evidence Operations 932c1087311a88832242db94b1ed0622 and
a0ac1c6ccf83641fe8a882030c964848). All seven recorded effects returned exit 0
and PASS. Elapsed seconds measure only the native Apply subprocess, not
planning, review, verification, transport, provisioning or total Agent time.

| Lab | Actual case | Apply seconds | Verified checks | Owner shell relay |
| --- | --- | ---: | ---: | ---: |
| fresh-uninstall | v1.3.1 fresh install | 6.489 | 6 | 0 |
| fresh-uninstall | v1.3.1 empty retirement | 7.533 | 4 | 0 |
| fresh-uninstall | v1.3.0 fresh install | 6.484 | 6 | 0 |
| fresh-uninstall | v1.3.0 to v1.3.1 upgrade | 8.140 | 7 | 0 |
| fresh-uninstall | Project policy repair | 1.168 | 3 | 0 |
| repeat | v1.3.0 fresh install | 6.439 | 6 | 0 |
| repeat | v1.3.0 Pipeline review and empty retirement | 7.787 | 4 | 0 |

Each direct lifecycle case has a separate Plan and authorized Apply;
Apply performs its bounded verification. The pipeline repeat uses its
manifest plan/run and the same separate Apply receipt. The original native
control also had zero owner shell relay but required temporary Python
parameter glue. The reusable CLI removes that per-case glue, not native
review or legitimate approval. A comparable full caller-count and
wall-clock baseline was not recorded; do not infer a speedup or fabricate
counts. The unsupported nonempty retirement, native maintenance Resume and
full positive UNKNOWN adapter coverage remain explicit boundaries.

Expose local-composition and mcp-workflow through the existing offline
bwdev bob catalog and index the common developer guide in dev/INDEX.md.
This is discovery only; no change to execution, credential or approval
paths. S1 remains open and the PR stays draft.

### S1 sign-off — 2026-12-10 Pacific

The owner accepts the synthetic UNKNOWN recovery orchestration witness and
requests S1 sign-off if no other enabling work remains. The original
installed-native evidence boundary is retained; the historical outstanding
statements above describe their respective earlier checkpoints.

| Slice | Sign-off evidence |
| --- | --- |
| S1.1 discovery | Exact-source catalog and planner parity regressions; common developer entrypoints indexed. |
| S1.2 MCP | Installed transfer/copy and composed workflow witnesses; portable hosted profile PASS. |
| S1.3 source, build and Artifact | Independent exact-tree source preparation, build and reviewed candidate import; installed independent-recipient 1 MiB witness in the existing authorized hosted fixture. |
| S1.4 lifecycle | Seven successful installed effects across two disposable labs and two release candidates; negative and interruption tests; synthetic issue review/Apply/Verify/Inspect accepted by the owner. |
| S1.5 reuse and evidence | Typed pipeline, explicit stage-boundary continuation, original receipt checks, recorded execution projection, developer guide and recorded owner-relay counts. |

Independent synthetic test lab pr276-bob-transport-test-lab ran the new
end-to-end adapter test at tree edde9b66fc72f2735d279763b317591801c1c2c7
(remote commit 0ea0cd8896830c96279aa119d6edd7acde6b45f5). The real
Python subprocess uses only temporary synthetic JSON; native dispatch,
installed identity and observations are test doubles. No actual UNKNOWN
ledger or native recovery effect was created. The final targeted rerun
(operation 4d9dd9183f5ad0d4133cc16901cf9e35, guest exit 0) passed 15
bwdev BOB, 55 local BOB, 12 Artifact Handoff, 4 MCP Workflow and 5 MCP
Transfer tests (91 total), with clean source and diff checks.

**Deferred evidence and coverage limits:** real first BOB UNKNOWN Apply
and independent original/Activity/native verification; nonempty retirement
and native interrupted-maintenance Resume through the adapter; positive
candidate-receipt-to-install/upgrade pipeline integration beyond the
separate build/import and actual direct lifecycle witnesses; and a matched
whole-workflow caller/time baseline. Existing native human-facing contracts
remain supported independently. Preserve the earlier refusal evidence;
none of these limits is converted to PASS by the milestone decision.
Do not claim universal autonomy. No additional enabling implementation is
required for S1 under this acceptance scope. Start S2 separately, retaining
normal PR-wide exact-head quality and native gates before merge. Latest
implementation-head CI was not yet complete at this sign-off.

## S2 — source organization and distribution investigation (2026-12-10 Pacific)

Owner requested S2 research first and authorized incorporating subsequently
discovered S1 omissions in S2. S1 sign-off above remains valid within its
accepted evidence boundary. Inspected exact PR head `7ab0fcbd8c51cd8c849c70d2f86772d15923a9a0`;
GitHub compare against current v1 reports 22 ahead, zero behind (base
`d5a502b60fef73954c34a7a45566ba299547ecdd`). This is a focused source
and caller investigation, not a comprehensive repository-wide caller scan,
executed test result or new installed-native evidence.

### S2.1 Findings and compatibility constraints

| Source/caller | Observation and implication |
| --- | --- |
| [install.sh](../../install.sh) | 1,077 lines including shell framing; inline stdlib Python, unconditional bottom-level main invocation and exception handling. The wrapper already works as a single file outside a checkout. Separate importable implementation would improve normal unit test access. Preserve argv, stdin/terminal behavior, exit codes and all native review and postflight logic. |
| [uninstall.sh](../../uninstall.sh), [uninstall_core.py](../../scripts/uninstall_core.py) | 11-line checkout launcher and 4,969-line importable core (line counts include trailing split entry). Existing core is directly tested. The executed core digest participates in reviewed preview identity; source and bundled core digests must match. No evidence justifying a wholesale module split yet. |
| [v1_release_manifest.py](../../scripts/v1_release_manifest.py), [v1-release.yml](../../.github/workflows/v1-release.yml) | Release assembly copies exact installer bytes and embeds exact uninstaller core bytes with an executed-core digest. Existing asset size limits, seven-asset inventory, manifest/checksums, release seal and public readback must remain valid. |
| [test_v1_release_manifest.py](../../scripts/test_v1_release_manifest.py), [pr188_h3a_oauth.py](../../scripts/pr188_h3a_oauth.py) | Tests include exact installed-wrapper bytes, standalone help, retired-route refusals, embedded core identity and missing source-core handling. Installer guided and OAuth tests currently extract the heredoc and remove the invocation tail before executing it. Direct import is a concrete maintainability improvement. |
| [release_rc_distribution.py](../../scripts/release_rc_distribution.py) | Protected controller's candidate_data materializes a fixed set of regular bounded Git blobs, including install.sh and scripts/uninstall_core.py, not arbitrary topic scripts. Switching the root installer to a thin launcher would break this older controller's ability to distribute a self-contained installer unless coordinated with the protected packager. Avoid introducing a bootstrap dependency or executing candidate Python in the publication controller. |
| [n2_installed_lifecycle.sh](../../scripts/n2_installed_lifecycle.sh), [n2_installed_lifecycle.py](../../scripts/n2_installed_lifecycle.py), [v1-s2-native.yml](../../.github/workflows/v1-s2-native.yml), [Makefile](../../Makefile) | Existing checkout entrypoints are invoked directly; scripts/** is included in native workflow path filters and ci-python discovers test_*.py. ci-shell currently checks shell syntax, not generated/core byte parity. Keep established entrypoint names and native test scopes. |
| [quick start](../getting-started/QUICK_START.md), [manual install](../getting-started/MANUAL_INSTALL.md) | Public interface downloads and verifies a standalone Release script; no additional installed Python package or source checkout should be required. Existing exact-release historical assets remain immutable. |

### S2.2 Architecture comparison and provisional choice

- Retain the current layout: no distribution compatibility cost, but keep
  brittle installer heredoc extraction in tests and asymmetric source
  ergonomics. Valid fallback if extraction cannot preserve behavior.
- Make both source entrypoints thin launchers and generate standalone
  artifacts only at packaging time: cleaner tracked source, but changes
  existing standalone install.sh behavior and protected RC candidate-data
  and exact-source reconstruction assumptions. Not preferred for this PR.
- **Preferred candidate:** one authoritative importable installer core
  (scripts/install_core.py) and a deterministic checked-in generated
  standalone root install.sh; retain the existing importable uninstaller
  core and checkout launcher plus existing release bundling. Keep release
  packager copying install.sh unchanged. Mark generated code, provide a
  small stdlib regeneration/check tool, and fail CI on drift. The generated
  installer is a distribution copy, never an independently maintained
  implementation. This trades additional tracked bytes for avoiding an
  otherwise unnecessary protected-controller rollout, preserving standalone
  source consumers and making the installer directly testable. Do not
  introduce a shared runtime module merely because two files have similar
  utility names. Revisit if regeneration and parity cost outweigh benefit.

The selection is provisional pending complete caller tracing (including
release reconstruction and historical maintenance readers), extraction
and compatibility tests. No installer or uninstaller implementation has
changed in this research checkpoint.

### S2.3 S1 cross-check and retained evidence

BOB source_identity requires an exact clean Git checkout and records its
tree. bob_workspace, bob_preflight, bob_candidate and bob_lifecycle also
record install.sh wrapper bytes; retirement binds uninstall.sh while the
native review separately records uninstaller core identity. This is not
proof of an existing exploit or failed S1 test: the exact tree already
binds tracked files. However, the new source/package layout must keep the
portable candidate receipt and lifecycle binding meaningful. Explicitly
test source/core/generated-wrapper mismatch, changed retirement core,
wrong commit, stale receipt and old receipt rejection/compatibility.
Where justified, add explicit core identity or parity checks in the
existing BOB interfaces rather than a second receipt system. Do not
silently reinterpret or replay an old review. Prioritize a positive
candidate-import-to-install/upgrade pipeline witness and supported
interrupted-maintenance/nonempty-retirement coverage when exercising S2
in disposable labs. Real first UNKNOWN BOB Apply remains deferred unless
an eligible original and supported authorized test context are available;
the accepted synthetic witness is not real native proof. Record whole
workflow interaction/time comparisons where actually measured.

### S2 execution order

| Step | Deliverable / exit criteria |
| --- | --- |
| S2.1 | Focused source/caller and protected packaging investigation (this record); finish remaining caller/contract trace before changing distribution. |
| S2.2 | Extract installer to importable core without behavior changes; deterministic generated standalone root wrapper, drift check, direct-import tests; preserve normal CLI and independent install/uninstall iteration. |
| S2.3 | Audit uninstaller boundaries and actual duplication with installer; retain existing large core unless focused changes have demonstrated value. Preserve retirement, purge, archive, digest and resume semantics. |
| S2.4 | Verify deterministic generation and exact release byte/manifest compatibility, isolated standalone help and safe negative controls, missing/changed source, source-versus-bundle parity and existing historical reader/reconstruction paths. |
| S2.5 | Recheck BOB receipts and candidate/lifecycle composition; fix demonstrated S1 gaps, extend focused regressions without changing authority boundaries. |
| S2.6 | Exact-head local/CI checks and applicable disposable installed lifecycle evidence (fresh, upgrade, retirement, resume as supported); record original operations, independently verified outcomes, and deferred coverage. Use S3 only if an actual authorized packaged candidate is needed. |

S2 research is started; implementation and verification are pending.
No Go production, native policy, MCP, authority, Host or publication changes
were made in this checkpoint.

### S2.2–S2.4 implementation checkpoint

S2.2 implemented at `e0f739ead7b033846b7bfb3b79238bc25e595a5e` (tree
`9ae1cfe090c034c1ab1be149d359bb58e86530c9`). The installer implementation
is now importable from scripts/install_core.py; the generated standalone
install.sh retains its original shell invocation and Python exception
semantics. Four test callers previously unpacking the heredoc now import
the implementation (the guided fixture loads a fresh module because it
replaces globals). The regeneration/check tool and ci-shell parity check
keep the generated distribution bytes synchronized. The fixed RC
candidate-data paths and release assembly stay unchanged.

Verified in the retained independent source-test Box
pr276-bob-transport-test-lab (operation
`14d11c96853bee25458400f7e0c6ec03`, guest exit 0), exact checkout
`e0f739ead7b033846b7bfb3b79238bc25e595a5e`: generation check, shell syntax, diff check, 165 targeted
wrapper/uninstaller/manifest/stable/RC tests and nine OAuth wrapper
tests passed. The lab contains no installed controller witness; these
are source and offline packaging tests, not S2.6 native acceptance.

S2.3 audit decision: retain the uninstaller core and its independent
execution/digest contract. The installer reads root-private 0600 metadata
with exact owner/link checks and returns raw digest; uninstaller JSON
readers and receipt writers have distinct caps, state validation and
durable fsync semantics. Installer maintenance_service_lock verifies
the open inode during a service transition; scoped_lock also checks
the forward-upgrade fence and applies to different retirement scopes.
Native commands differ in environment, timeout and failure semantics.
Machine-ID hashing is similar but tiny and does not justify a shared
runtime dependency or change to historical receipt identity. Keep the
independent packaging and verifier reconstruction intentionally separate;
no runtime uninstaller source or receipt format changes. Historical
Legacy/offline reader paths remain supported or explicitly refused
as before; source size alone does not establish redundant behavior.

S2.4 adds focused deterministic generation, drift/missing-core and
heredoc-collision negative controls, inert import, actual standalone
checkout-vs-packaged safe CLI comparison, exact-source rejection even
when tampered asset checksums are recalculated, and a fixed-data RC
fixture containing the new installer core without adding it to the
protected materialization list. No release workflow, asset format,
authorization or historical artifact changes. Exact-head regression
results for this follow-up will be recorded separately. S2.5 BOB receipt
review and S2.6 installed lifecycle remain separate.

### S2.5 — BOB receipt continuity and S1 follow-up

Source investigation at `35e2589f763ea4e55e08972c940f682ff2210fe1` identified a
new-layout verification gap: the existing exact-clean-tree check binds the
tracked implementation, but the separately portable wrapper record lacked
explicit generated-core identity and no render check was performed by BOB.
The existing retirement wrapper record also identified only the launcher.
In addition, a pipeline maintenance preflight did not bind its earlier
stage receipt digest on consumption as the lifecycle path attempted to do.

Use the existing receipt model: include the core byte identity with the
wrapper, verify the installer render without executing the core, preserve
historical inline-installer receipts for their exact source, and reject
generated-layout receipts missing a core. Record retirement core identity
in the local review and rebind before execution; historical reviews remain
historical, not newly executable. Bind both pipeline consumers to the
recorded stage receipt digest during parsing. No new approval, credentials,
effect path, recovery capability or Go/runtime contract is introduced.

Add focused regression for clean committed wrapper/core drift, historical
receipt compatibility and fresh/upgrade candidate-import-to-lifecycle review.
Distinguish harmless synthetic subprocess and review evidence from installed
native execution. Nonempty retirement, native Resume and real first UNKNOWN
Apply remain S1 coverage limits; no new native effect is required to test
source identity. S2.6 remains the installed lifecycle acceptance phase.

### S2 sign-off and S3 disposition

Exact head `a0b39d5f7515b0be798cf1391385f767ce0a4873` passed both
[Quality Gate 48594465102](https://github.com/vanishs/boxweave/actions/runs/48594465102)
and [Native Acceptance 48594464890](https://github.com/vanishs/boxweave/actions/runs/48594464890).
[Local S2.6 evidence](https://github.com/vanishs/boxweave/pull/276#issuecomment-7593647020)
records actual candidate build/import, fresh installation, empty retirement,
predecessor installation and Forward upgrade, exact independent postchecks,
and real cross-Box candidate/receipt copy with a same-version different-build
refusal. Four actual effects, zero owner shell relay. The previously
deferred first UNKNOWN, nonempty retirement and native interrupted Resume
coverage is still deferred. The two-architecture manifest and real
candidate lifecycle cover the S2 change without public RC creation.
S3 is deferred as an independent phase: re-evaluate after S4 only if
protected publication or independent public asset evidence is actually
needed. Do not publish the older controller merely to test the new one.

### S4 — release script simplification and reliability

Baseline `a0b39d5f7515b0be798cf1391385f767ce0a4873` was 28 commits
ahead and zero behind v1 `d5a502b60fef73954c34a7a45566ba299547ecdd`.
The independent source-only Box pr276-bob-transport-test-lab scanned 47
release implementation Python files (539,547 bytes; scope: release_*,
v1_release*, v1_stable*, ci_candidate*, ci_read*, unified_release*),
workflow consumers and repeated function names (operation
`0fea8ad11dbf1d62f191637d4618cee1`, exit 0), followed by exact callers
and metadata comparison/transport paths
(`23f53e90b34737cbc6ccfd39b1baad9c`, exit 0).
The historical CI efficiency and release streamline plans already implemented
many earlier optimizations; do not reintroduce a second evidence cache or
treat similarly named functions as equivalent.

| Step | Result |
| --- | --- |
| S4.1 | Inventory the four current release workflow callers, protected preparation/build/acceptance/publication/closeout, legacy input routes, request bridge, existing pagination, metrics and cache boundaries. Baseline 106 targeted tests PASS. |
| S4.2 | Construct asset identities from the same already verified bytes and digests; preserve the tuple-returning verifier and stable-only entrypoint, source reconstruction and every independent later effect check. Cache only validated immutable closeout metadata blob contents by SHA, following existing commit/tree cache patterns. |
| S4.3 | Share one original artifact list/detail comparison across seven release call sites. Keep all eight metadata fields, direct authenticated GET, caller-specific producer/window/expiry and archive verification, and original error reasons. No mutable artifact caching or extra reads. |
| S4.4 | Bring the protected request bridge onto the existing bounded GET-only read helper, strict JSON and sanitized metrics. Transient rate/server/transport reads may retry; ordinary permission/404, redirects and partial responses fail closed. Dispatch POST is still one attempt; partial reply is explicitly uncertain. No new token, endpoint permission, approval or retry of effects. |
| S4.5 | Audit historical compatibility and dependency closure. Retain legacy original artifact readers, six-file historical manifests, immutable journal formats/approval receipts and original recovery/closeout paths. Do not unify independent source reconstruction with packaging, or eliminate required final independent package/architecture/public evidence. |
| S4.6 | Regress exact source and negative controls; retain original operation and CI evidence. No real publication or protected writer dispatch in S4. Final exact-head ordinary PR CI remains required. |

S4.2 commit `564d1978ea3e7debd28d14ad4f07a2aed1db5238`
(tree `4f5cffb66ea724b1a691b6dc545708598716395b`).
The verified snapshot returns the original asset identity shape. A normal
seven-asset identity previously read each asset once for validation and
again to hash it; the new test counts seven reads, one per file, and
rejects a later independently observed change. No atomic filesystem
snapshot or whole-release speedup is claimed. Closeout commit/tree reads
were already cached; the additional cache reduces only duplicate
immutable blob GETs. The fixture checks two successful commit verifications
and two subsequent file reads using two distinct blob GETs, with changed
blob identity forcing a new read and invalid modes/sizes still rejected.
Baseline 106 tests (operation `e73a4e23e50d5c0e1dcaf68933ba4b11`) and
first implementation 108 tests (`420fc8a897dbc2b3dd05cd345f1dd8d4`)
passed. Two initial checkout attempts failed before tests (unresolved pack
delta, unsupported fetch option); a fresh shallow exact-source checkout
resolved the ordinary transport issue without changing the source.

S4.3–S4.4 commit `55059a8c66e5e507d433c1b9d81088c0c0fbab84`
(tree `6e00d952ab5ac0153663fd0962266d935cec5117`).
The artifact helper reduces duplicated implementation, not the count of
fresh identity checks. The controlled bridge transport fixture observes
one authenticated logical GET, three attempts, two bounded waits, and
success on transient 429/503; 401/ordinary 403/404 are not retried.
Incomplete POST body is a single uncertain effect with zero retries;
strict duplicate JSON keys and partial GET responses are rejected.
No anonymous fallback, request-trigger or workflow permission changes.
Existing retained native crosswalk witness still reports 33 GETs and
zero lane ZIP downloads (fresh: 33 GETs, 30 ZIPs), and the prepared pair
and full-seal reuse assertions remain intact.

S4.5 retention decision: legacy artifact acquisition still has actual
consumers in N2 and the read-only legacy candidate workflows. Protected
Stable final acceptance still independently reacquires the original three
archives; removing it would weaken the accepted contract. Preparation,
publication and request bridge transports have distinct endpoint/effect
boundaries; reuse the existing read helper rather than create one generic
writer. Anonymous public visibility and bytes are independent proof, not
unnecessary API calls. Preserve the explicit controller compatibility path
allowlist; this broad development PR is not declared a compatible migration
of an unsettled release. A read-only journal snapshot at blob
`1c0e5f9c4a38231099b16e19d686809a769d6e08` showed nine PUBLISHED/COMPLETE
and one RETIRED intent, no unsettled intent. Recheck before merge, not a
permission or evidence guarantee for a later invocation.

S4.6 exact implementation checkout operation
`2ddd5a51fcfc86f5fe8ccddb27bc2403`, guest exit 0, generator parity and
clean checkout, 121 targeted tests (11.077 s), 375 full release discovery
tests (26.625 s), 101 distribution/source/metrics tests (10.336 s), all
PASS; these groups overlap and are not a unique total. No new published RC,
protected writer effects, version change or production Go/MCP changes.
Ordinary CI and next genuine publication remain separate evidence classes.

### S4 sign-off

Final implementation/documentation head `cd21936f523cc9c344e260cade17b6717990c75c`
passed [Quality Gate 48629820593](https://github.com/vanishs/boxweave/actions/runs/48629820593)
and [Native Acceptance 48629820431](https://github.com/vanishs/boxweave/actions/runs/48629820431).
The local full Python run encountered only the missing C compiler in the
disposable source Box; after installing its development dependencies,
all four previously unrun WAL tests passed. See
[the final evidence](https://github.com/vanishs/boxweave/pull/276#issuecomment-7598155863).
S4 accepted at the recorded scope, without RC or protected writer dispatch.

### S5 — CI and test-fixture consolidation

Entry head `cd21936f523cc9c344e260cade17b6717990c75c`, 31 commits ahead
and zero behind v1 `d5a502b60fef73954c34a7a45566ba299547ecdd`. Source Box
inventory found 49 top-level shell files and 140 test_*.py files.
Operation `08d3c81505d71e94e7391ed8abcf5664` records workflows, actual
script names and repeated fixture methods. The prior efficiency work
already provides the exact native matrix partition, optional N3 build
adoption and same-run source/distribution reuse. Do not add another
scheduler or reinterpret a skipped/native proof.

| Step | Disposition |
| --- | --- |
| S5.1 | Audit actual workflow/fixture consumers, historical paths and baseline cost. |
| S5.2 | Group existing offline native preflight checks behind one local/CI entrypoint, retaining all original actual native assertions and independent runner contexts. |
| S5.3 | Share private temporary Git setup/cleanup across the three CI regression classes; resolve the S2 crosswalk fixture's checkout-relative input paths; fail early on missing cc for complete Python discovery. |
| S5.4 | Retire only the confirmed disconnected historical RC10 test-source closure; preserve original Git objects and historical witness inventory. Keep active and still-referenced helpers. |
| S5.5 | Verify exact coverage, source and negative paths; compare the real cost of grouping and keep native CI acceptance independent. |

S5.1 comparison in the same source-only Box (operation
`e450db37279699823c27d0e32219e213`, guest exit 0):

| Offline test group | Original separate processes | Grouped unittest | Tests |
| --- | ---: | ---: | ---: |
| N2 | 1.546 s | 1.359 s | 28 |
| S25 | 3.055 s | 2.712 s | 40 |
| S2 crosswalk | 0.406 s | 0.320 s | 35 |
| P3 | 1.204 s | 1.114 s | 18 |

These are single local elapsed samples, not hosted runner billing or a
whole-run speedup. Moving the small common tests to a new upstream
matrix prerequisite would add scheduling/dependency risk for modest
savings; retain the separate runner contexts. P3 was measured but its
separate evidence calibration steps remain unchanged. A first comparison
failed because the crosswalk test read VERSION relative to cwd; the
corrected checkout-root comparison passed (original operation
`1d17c284feea424bc92a9923a92d0662`).

S5.2 commit `8334f5adfef10430fc4532b847100014ca7db438` adds
`scripts/ci_native_preflight.py` and a negative/coverage regression.
Four fixed groups retain the original shell syntax checks, AST/compiler
checks and selected test modules; the Python groups use one unittest
process each, with explicit checkout-root cwd and scripts import path.
Compilation of S25 Python inputs is in memory, not an extra bytecode file
requirement. The original S25 Go agent build remains in CI, as do the
real installed lane, lane assertion, identity and crosswalk/receipt steps.
No new workflow job, token permission, native mode, release producer or
protected publication path. Legacy RC workflow-local checks stay
unchanged. Full Python Make entry now reports missing cc before
discovery, rather than after the long suite.

S5.3: shared `scripts/ci_test_git.py` creates and registers cleanup for
each new temporary Git repository before initialization. Fixed local
fixture identity, no user-level configuration changes, independent
private Git repos and no ambient signing/hooks on these synthetic
commits. Source check, source evidence and change-scope tests retain
their own scenario data and assertions. The crosswalk fixture reads
VERSION/workflows from the exact source directory, not the invoking cwd.

S5.4: operations `5f3a36b65c58a63df64d5ceb69ea0ba3`,
`f8f4674382688ad131ac2b81706fd829` and
`1a894702c8f4bec5840e9534ae4ce731` establish that the two RC10
test entrypoints are pinned to the historical
docs/s5b-rc10-closeout-20261121 branch and old source baseline, and no
current workflow/test/nonhistorical reference invokes either. Their only
implementation references are within this five-file closure:
- [scripts/s5b_rc10_residual_native.sh](https://github.com/vanishs/boxweave/blob/cd21936f523cc9c344e260cade17b6717990c75c/scripts/s5b_rc10_residual_native.sh)
- [scripts/s5b_rc10_residual_native.py](https://github.com/vanishs/boxweave/blob/cd21936f523cc9c344e260cade17b6717990c75c/scripts/s5b_rc10_residual_native.py)
- [scripts/s5b_rc10_specialized_recovery.sh](https://github.com/vanishs/boxweave/blob/cd21936f523cc9c344e260cade17b6717990c75c/scripts/s5b_rc10_specialized_recovery.sh)
- [scripts/s5b_rc10_specialized_recovery.py](https://github.com/vanishs/boxweave/blob/cd21936f523cc9c344e260cade17b6717990c75c/scripts/s5b_rc10_specialized_recovery.py)
- [scripts/s5b_rc10_cli_auth_probe.go](https://github.com/vanishs/boxweave/blob/cd21936f523cc9c344e260cade17b6717990c75c/scripts/s5b_rc10_cli_auth_probe.go)

Remove the disconnected test-only closure from current tracked source;
the linked exact Git objects remain available with the original
[historical witness inventory](../history/development/CONSOLIDATION_P0_SCRIPT_WITNESSES.md).
No claim that each historical witness has newly passed or has a
one-to-one modern replacement. S5B1 still has an actual conditional
caller in S25, and the original S2 script has five workflow callers plus
N2 use; retain them. Do not remove current native recovery or old receipt
readers based on names or file age. Broad legacy workflow/fixture
retirement without current coverage proof remains deferred.

### S5 sign-off

Final head `7ff14742968435fcba25bfca176023ecedd0fa59` passed
[Quality Gate 48636753077](https://github.com/vanishs/boxweave/actions/runs/48636753077)
and [Native Acceptance 48636753029](https://github.com/vanishs/boxweave/actions/runs/48636753029).
The exact local source operation `b2694c0fc8ac379bbcc490d69cb70ee8`
passed complete Python discovery (1,354 tests, 133.729 s), OAuth (9),
four native preflight groups, cross-directory crosswalk and focused
regressions. See [S5 evidence](https://github.com/vanishs/boxweave/pull/276#issuecomment-7599070694).
S5 accepted; the retired RC10 files remain available by exact Git identity.

### S6 — bounded BDH and auxiliary-tool reconciliation

Entry head `7ff14742968435fcba25bfca176023ecedd0fa59`, 34 commits ahead
and zero behind v1 `d5a502b60fef73954c34a7a45566ba299547ecdd`.
The Labels/Topics product proposal is a separate Controller, SQLite and
MCP design discussion; it is outside this script-only PR.

| Step | Disposition |
| --- | --- |
| S6.1 | Review active canonical Skills, BDH catalog, local planning, existing auxiliary callers and observed current defects. |
| S6.2 | Reconcile discovery of the S5 offline native preflight using the existing asset ID, BOB catalog and bilingual routes. Keep all eight canonical Skills. |
| S6.3 | Reconcile existing verification planning with the S1–S5 source/test closures; retain advisory source-only evidence and the nonempty runner. |
| S6.4 | Review auxiliary helper retention and final script boundaries; update the developer/verification references only where needed. |
| S6.5 | Run exact-source checks, bounded BDH scope review, full Python regression and applicable hosted acceptance; record final evidence in PR #276 without unnecessary CI-triggering documentation churn. |

S6.1 observed inventory (source-only Box operation
`1de66b35d0a8de0cd806c4f6e5b67df2`, guest exit 0): 170 tracked assets
across dev/.agents/.claude, 42 Python files, eight canonical Skills.
The optional doc auditor reviewed 144 documents, zero findings. The
current BOB catalog found all eleven existing routes, but did not list the
new S5 preflight. The exact query "CI native preflight" returned useful
verification/native-input guidance without the preflight script path.
An independent caller audit and full BDH baseline
(`ec7084c6f4df36b71543db8c9608bdeb`, guest exit 0) established that
seven representative changed source inputs (bob_pipeline.py,
install_core.py, generate_install_wrapper.py, uninstall_core.py,
release_request.py, ci_native_preflight.py, ci_test_git.py) received only
scope and format recommendations. This is an advisory coverage defect,
not missing mandatory hosted tests or a product failure.

S6.2–S6.3 active BDH commit `79b10acacc481698e2d698f5fdad740484eb219a`:
add the native-preflight route and actual existing script path under
tool.ci-native-inputs, preserve stable IDs, canonical Skill identities,
explicit-only BDH activation and foreign-task controls. Register existing
nonempty test groups for BOB, installer/uninstaller, release manifest,
Stable gate, release fixtures and native-preflight; select them by actual
source/test inputs. The shared CI Git fixture selects its affected source
checks. No new runner, framework, workflow job, native effect, credential
operation or required gate. Documentation and historical paths do not
trigger these source fixture families. Broad release/BOB family matches
are advisory, not a claim of exact minimal transitive closure; direct
smaller checks remain valid. The canonical verification evidence
reference points to the existing prerequisite and preflight guidance.

S6.4 retention decisions: retain the Go failure index (actual CI report
consumer), staged_batch (explicit source delivery), transfer_plan
(historical explicit offline fallback), BOB local composition, typed
MCP workflow, mcp_lab, mcp_testkit and artifact_handoff (distinct
observed discovery/acceptance/delivery contracts). Do not collapse them
into a generic execution proxy, remove prior evidence readers or retire
the opt-in legacy BDH protocol without a proven replacement and usage
boundary. Historical records are not active queue entries. Keep the
eight canonical Skill bodies and their client locators; no broad Skill
rewrite, user-level setup or telemetry. The only active Skill-reference
change is the concrete source verification pointer above.

Final architecture assessment: the installer has one editable Python
core and a deterministic standalone wrapper; the independent uninstaller
core retains its original semantics. BOB source/build/candidate receipts
and explicit reviewed native stages remain separate from MCP transport
and hosted/public release proof. Release helpers share verified payload
identities, immutable blob reads and the bounded read transport without
caching mutable authorization/effects. Native preflights share offline
checks, not independent runner or installed state; five disconnected
historical test sources have been retired. BDH is optional navigation and
focused source verification, not a development authorization layer.
These boundaries are deliberate; a single cross-layer executor or one
universal maintenance/release fixture is not justified. S3 remains
conditional; no experimental/public RC is needed merely for a BDH change.
The genuine first UNKNOWN BOB recovery, nonempty retirement, interrupted
native Resume and matched whole-workflow operator-cost comparison remain
the recorded S1 limits. Do not report universal zero-owner-shell success,
a new protected publication or untested Controller changes as delivered.
Final exact-head validation and overall scope/CI evidence are recorded in
the PR follow-up; no merge or publication is implicit in this checkpoint.
