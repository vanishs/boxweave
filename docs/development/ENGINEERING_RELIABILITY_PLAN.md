# Script and maintenance engineering roadmap (#276)

Status: **planning only; S0 not started**. Baseline: `d5a502b60fef73954c34a7a45566ba299547ecdd` (v1 after v1.3.1 publication). The owner has narrowed #276 to scripts and development/release infrastructure before Controller changes. This supersedes the previous execution order, not its evidence or longer-term engineering goals.

## Scope and objectives

Improve script maintainability, lifecycle usability, isolated test reproducibility, release reliability and development cost. Preserve independently iterable install/uninstall distribution, the existing MCP product and Incus/SQLite ownership boundaries. Prefer evidence-led simplification over language changes or code-size targets. Do not modify Go production code, Controller runtime, worker scheduling, state schema/semantics, native capability policy, Guard authorization, MCP contract, or the existing forward-only version eligibility in this PR. Script/test/workflow/documentation changes must preserve those contracts. If a meaningful fix requires Controller changes, record the exact dependency and defer it to the separate Controller roadmap; do not implement it indirectly in a wrapper. No new product service, migration framework, release entitlement, or production Host mutation.

The previous full [engineering reliability and lifecycle plan](https://github.com/vanishs/boxweave/blob/4c12739ddc8ecf7e5fcab2839d247f8a3f6d9866/docs/development/ENGINEERING_RELIABILITY_PLAN.md) remains the reference for deferred E0–E9. E1/E2/E4/E5/E6/E7 and E3a/E3b/E3c are deferred Controller or cross-layer work; E3d/E8/E9 script-side investigation is brought into S0–S6 below. Incus compatibility classification, data-contract evolution and reviewed downgrade remain future objectives, not present capabilities. Existing v1.3.1 downgrade refusal remains unchanged. Script-level testing can gather evidence for those objectives without changing implementation.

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

### Maintenance workflow ergonomics

Install, upgrade, uninstall, recover and resume use distinct observations and reviewed effects. Reduce duplicate caller-side orchestration while preserving the exact existing contracts. First inventory install.sh, uninstall_core.py, existing guided CLI/MCP paths, mcp_lab.py, mcp_testkit.py, n2_installed_lifecycle.py and maintained test fixtures. Reuse supported guided entrypoints and shared test helpers where they already cover the scenario. Separate read-only plan/status, explicitly authorized mutation, postflight and recovery of the exact original transaction.

The owner reports that multi-step Agent tests are difficult to operate, including tool refusals around intermediate artifacts and authorization inputs. Treat observed refusal as a distinct outcome, not as a reason to relocate or conceal the same refused action. Script improvements are for ordinary authorized testing, reproducible validation and avoiding accidental credential exposure, not for defeating platform/Agent controls. Do not build a proxy for refused actions, collect credentials from unapproved sources, silently synthesize approval, or turn a review into authorization. Preserve explicit review and approval boundaries; when a required authority is unavailable, stop with actionable status and the existing supported operator route. Existing approved CI fixture paths may be reused on their documented disposable scope; a successful lab result does not authorize a real Host effect.

Use stable, non-secret scenario inputs, explicit target/source identity and readable phase outcomes where supported. Keep only necessary protected artifacts in their intended local scope; do not log secrets or raw credential material. Preserve original IDs and receipts for correlation and recovery. Investigate stale/changed review, refusal/decline, unavailable credentials, lost replies, interruption, repeat invocation, supported resume and no-effect negative controls. No automated replay of ambiguous native actions, blind cleanup or generic root command runner. Do not invent a parallel approval protocol or expose new remote maintenance authority.

### Source organization and distribution

At the baseline install.sh contains roughly 1,076 lines of inline Python; source uninstall.sh is a small launcher importing scripts/uninstall_core.py via Python invocation; the packaged Release uninstall.sh already embeds its core. scripts/test_uninstall_core.py imports uninstall_core directly and tests it offline. The owner asks whether the source uninstaller should also embed Python. Initial recommendation: **retain importable Python source and self-contained published output**, rather than manually embedding nearly 5,000 lines of uninstaller source. Compare:
- Current asymmetric source organization, preserving existing direct import and offline tests.
- Both source wrappers manually embedding Python (simpler checkout single-file use, weaker normal import/test ergonomics).
- Both using importable implementation sources and deterministic self-contained packaging, with a convenient source entrypoint (candidate direction if actual iteration and release cost improves).

Inspect all consumers, source invocation behavior, bundle generation and exact-source/release verification before deciding. Keep one authoritative implementation per tool, maintain immutable historical assets and licensing, preserve help/no-args/read-only behavior and Python standard-library dependency. Do not publish additional assets, change public CLI, or force a Go rewrite merely for symmetry. Consider common utilities only after proving the same purpose and authorization. If no meaningful benefit, keep current structure. Verify source and bundled entrypoints against same cases and exact release bytes.

### PR-source RC validation

The existing [release operations](../process/RELEASE_OPERATIONS.md#operator-entrypoint) and [versioning](../process/VERSIONING.md#tag-only-rc-distribution) support an open same-repository PR targeting v1 as an RC source. Protected v1 remains the release controller, optional rc_expected_source pins the exact commit; the allocated RC tag does not change the Stable selector or tracked VERSION. RC packaging and distribution checks are not N2/S2.5 native acceptance, and documentation-only changes do not themselves require a release (explicit experimental source selection follows its own policy). Use existing authorized publication workflow only when a real packaged candidate is needed; record exact PR SHA, RC tag, asset checksums, CI runs and isolated installed test evidence. Never execute topic code with production publication credentials. Do not publish on every edit or alter Stable. A PR RC may outrank Stable and is not a rollback mechanism: use a disposable authorized test Host, not the owner's production Host. Distinguish local regression, ordinary CI, RC distribution, and installed native acceptance. No release is authorized by this planning edit.

## Per-stage evidence loop

For each stage, sync/reconcile current v1, trace actual callers, inspect existing tests, and reuse relevant evidence. Reproduce a concrete gap where necessary, compare practical alternatives including no change, adjust scope/order, implement the smallest justified changes, and verify against focused negative controls and applicable installed evidence. Record real results and known gaps. Close, defer or split tasks whose benefit does not justify added complexity. Require a new owner decision for material scope, safety, compatibility, release or product-contract changes. No mandatory extra procedural framework. Preserve supported historical recovery/receipt readers and relevant CI evidence. Do not infer from filename or size that a script is redundant.

## Active phases (script-only; all pending)

| Phase | Priority | Investigate and decide | Candidate work and acceptance |
| --- | --- | --- | --- |
| S0 | P0 | Full script/caller inventory, distribution entrypoints, Go command interfaces used by scripts (read-only inspection), install/uninstall/recover/resume workflow friction, real CI/RC and BDH dependencies. Classify observed defects, duplication, mandatory invariants, historical readers and hypotheses. | Produce revised order and bounded S1 scope. No Controller changes; no claim of reproduced faults without evidence. |
| S1 | P0 | Investigate reusable maintenance scenario orchestration and existing guided paths, approved CI fixture helpers and test entrypoints. Identify which stages legitimately need explicit operator approval. | Simplify ordinary authorized test calls and phase reporting; reuse original review/status/resume contracts. Validate read-only/no-effect, decline/stale/refusal, correct target, authorized success, interruption and original receipt continuity in isolated supported scope; report authority gaps rather than bypassing them. |
| S2 | P0 | Install/uninstall source organization, package generation, independent iteration, Python/Go interface duplication and compatibility. Compare current architecture, embedding both and deterministic bundles from importable sources. | Only justified script refactoring; maintain source and standalone Release behavior, focused mock tests and actual installed lifecycle checks. Preserve uninstall retirement/purge/archives and recovery contracts. |
| S3 | P1 | PR RC candidate validation workflow and reuse existing protected release plumbing; identify exact-head artifact reuse and distribution-vs-acceptance gaps. | Run relevant authorized experimental RC validation when needed, using a disposable Host and exact source/asset evidence. No Stable publication or automatic new publication authority. |
| S4 | P1 | Release scripts, repeated verification/reads, authenticated request handling, historical states and dependencies. | Simplify justified repeated work, retain immutable candidate integrity, approvals, recovery and protected controller identity. Test relevant release workflows; preserve provenance. |
| S5 | P1 | CI shell/Python acceptance fixtures and legacy bodies, real workflow callers, duplicate coverage and cost. | Consolidate proven common setup/teardown and reusable checks; retire only confirmed obsolete paths without losing historical proof or active recovery readers. Compare before/after acceptance coverage and cost. |
| S6 | P2 | BDH and auxiliary scripts; actual usage, existing alternatives, test value and redundant tooling. | Simplify justified helpers/tests/docs, preserve useful workflows and independent authorized evidence. Review overall script architecture and remaining gaps; final focused CI and applicable installed acceptance. |

Proposed first path S0 -> S1 -> S2, with S3 used as appropriate to validate each candidate, then S4/S5/S6 in evidence-driven order. S3 is not a gate requiring a new public RC for each edit. The phase IDs are new for the narrower PR; the previous E phases remain archived for follow-up. Controller work is not a prerequisite to close this script PR, and unresolved Controller defects must be handed off rather than hidden or treated as passed.

## S0 handoff

Start only after the owner asks to begin. First map actual callable entrypoints and their current interfaces, explicit review boundaries and test consumers, then select the highest-value confirmed friction and propose an actionable S1. Record any Controller-side limitations separately for future E phases. The present commit is planning only.
