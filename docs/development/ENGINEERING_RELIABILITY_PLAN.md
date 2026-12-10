# Engineering reliability and lifecycle roadmap

Status: **planning / owner discussion; E0 not started**. Baseline: `d5a502b60fef73954c34a7a45566ba299547ecdd` (v1 after v1.3.1 publication). This is the revised plan for #276, not an implementation mandate or an acceptance report.

## Objectives and boundaries

Improve reliability, operability, performance and maintainability for trusted personal/team hosts. Preserve the MCP-oriented product, Incus as the native resource manager, and atomic durable admission and settlement. Do not introduce a general cloud scheduler, another daemon, another state store or a migration framework merely to satisfy this plan.

The owner deliberately separated installation and removal from the Controller for fast maintenance iteration. Preserve independent tooling and self-contained distribution; neither eliminating Python nor reducing source bytes is an objective by itself. Aim to separate environment-history complexity from daily business logic without duplicating proof or authority. Independent tool iteration is a design goal; current release assets remain immutable and any changed distribution/compatibility policy requires review.

The v1.3.1 Controller is forward-only. Reviewed downgrade is an explicit new investigation objective, not a present capability or promise of every historical version. Existing runtime checks remain in force until a validated contract and implementation replace them. No production Host changes or publication are authorized by this planning PR.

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

## Proposed responsibility boundary

| Responsibility | Local maintenance | Controller/runtime |
| --- | --- | --- |
| Download and authenticate exact release/tool bytes, operator review, system service lifecycle | Orchestrate | Expose build/contract identity where needed |
| Historical environment preparation, structural migration, install/retirement, interrupted maintenance | Own history and reviewed effects | Do not depend on install history for ordinary business where avoidable |
| Resource ownership, native confinement, ledger invariants, security checks | Validate before/after changes | Enforce continuously at appropriate effect boundaries |
| Optional Incus features, configuration preferences and resource variants | Observe, prepare only when justified/approved | Detect capability and enforce operation-specific eligibility; preserve supported variants |
| Database evolution and compatibility | Coordinate explicit migrations and writer fencing | Own current schema/state semantics, provide exact supported validation |
| Durable operations, MCP, resource lifecycle | Observe/reconcile only through explicit maintenance authority | Own admission, dispatch, evidence and settlement |

Keep privileged maintenance local; the existing scoped root helper/Guard are security boundaries, not simply packaging artifacts. Reuse evidence predicates only when authorization, observation and postconditions really coincide. Explore a small shared contract rather than a new universal compatibility engine. Investigate Python module organization vs embedded code, delegation to existing Go commands vs a shared library/independent maintenance executable, and source/package iteration without forcing a new release asset. Measure the net costs of each option.

### Incus compatibility

Inventory Project, Profile, bridge, ACL, Box/device, Volume, Image/Backup, native API extensions, Guard and actual kernel constraints. Classify each check by its purpose and authority:
- Non-negotiable ownership/isolation/safety invariants: verify before effects; fail closed for affected actions, and block transition if global continuity cannot be proven.
- Optional capabilities (GPU, nesting, proxy, snapshots, backup, disk, interception are candidates, not pre-approved reclassifications): investigate if availability can be checked per operation without invalidating existing resources or root lifecycle assumptions.
- Preferences (e.g. compression defaults): preserve explicit operator choices and compatible observed settings; investigate removing upgrade coupling to absent defaults.
- Supported native variations: accept only equivalent verified semantics; otherwise use an explicit reviewed migration or refuse. Consider mixed old/new resources and all Create/Update/Delete/retirement paths. Never treat extra keys, ACL differences or a successful native GET as proof of equivalence.

Prefer direct compatibility, then operation-scoped limitation, then reviewed necessary migration. Compare with keeping a strict stable prepared environment. Compatibility should not become unbounded per-version branches in business code.

### Version and data compatibility / downgrade

Treat native resource semantics and SQLite as primary complexity drivers, with files, manifests, journals, artifacts, auth, helper/Guard, service configuration and host state as an explicitly verified secondary inventory. Same Schema 8 is necessary for the initial no-migration route, not sufficient. No Incus downgrade. Preserve original operations, reviewed UNKNOWN, claims, resource IDs, all current data including writes after upgrade, credentials, and native effects. Distinguish recovery of an incomplete transition, intentional downgrade after new activity, and destructive restore; the last is not lossless downgrade.

Investigate exact pairs v1.3.1 to v1.3.0 and v1.2.0 as historical test candidates, not promised support. An older target may lack a security fix or a newer format reader; do not modify immutable releases or teach a wrapper to bypass refusal. Compare forward compatibility at creation time, explicit pair eligibility, and narrow reversible migration where justified. Default initial goal: a genuinely compatible same-schema pair with unchanged Incus and preserved newer writes. Cross-schema reverse migration, supported version window, tool/Controller compatibility metadata and any public contract are decisions after investigation. Verify upgrade -> meaningful newer operations -> downgrade -> re-upgrade, including fault cuts, original receipts, data/credential continuity, native runtime and authenticated MCP. Refuse incompatible pairs with precise actionable diagnostics.

## Execution model: investigate, choose, implement, verify, revise

This roadmap is an ordered set of hypotheses, not a fixed feature checklist. Keep stable phase IDs from the original plan. Each phase uses a proportionate loop:
1. Sync/reconcile current v1, read relevant contracts and past evidence, identify actual callers, existing behavior and constraints. Gather baseline or reproduce the issue in an isolated environment when needed.
2. Compare at least the practical alternatives (including retain existing design/no change); decide smallest justified scope. State benefits, risks, compatibility impacts, complexity and evidence gaps. Update the next-phase plan based on findings before implementing; if no benefit, defer or close with rationale. Report material direction changes to the owner; seek owner decision for changed product/security/compatibility promises, extra scope or unresolved trade-offs. No mandatory approvals for routine work within agreed scope.
3. Implement only justified changes, preserve existing behavior and authority unless reviewed; remove redundant paths only after checking consumers, supported releases and recovery readers.
4. Run applicable focused regressions, fault/native acceptance and comparisons. Record exact source, environment, actual results and gaps; do not equate CI green, code inspection or mock success with installed proof. Review the net complexity and regressions before marking the phase done or moving on.

Keep findings and decisions in the PR/plan (or a compact linked phase record only when useful), not a new procedural system or mandatory per-commit report. Use bounded independently reviewable PRs as needed; no forced E0–E9 mega-PR. Carry forward valid evidence instead of duplicating it. No arbitrary code-size targets, no speculative migration, no automatic security relaxation. Ordinary work proceeds within scope after direction is agreed; real blockers remain explicit.

## Phases and current order (all pending)

| Phase | Priority | Investigation and decision | Candidate implementation / acceptance |
| --- | --- | --- | --- |
| E0 | P0 | Inventory dispatch owners, Worker/alternate paths, live/startup recovery, bounds/locks, SQLite/schema, current lifecycle/maintenance dependency map, and CI coverage. Establish realistic workload, prioritize actual defects; reproduce suspected Claim/ACK/write failure using real SQLite transient errors, original receipts and controlled effect count. | Evidence and revised sequence only, plus minimal reproducible test fixtures if useful. No general scheduler or maintenance rewrite. |
| E1 | P0 | Revalidate Worker liveness and settlement failures from E0. Compare bounded retry, durable pre-dispatch outcome, and existing recovery; identify live vs restart gaps. | If confirmed, fix execution ownership and fault visibility. Test pre/post Claim, ACK, final receipt, duplicate submission, shutdown/restart, actor revocation; distinguish no-dispatch, lost commit acknowledgement and ambiguous effect. Never replay ambiguous native mutations or release unproved claims. |
| E5a | P1 | Establish representative multi-agent baseline early, before concurrency or refactor decisions. Choose useful workload, concurrency levels, dataset and hardware. | Measure queue depth, SQLite waits, latency P50/P95/P99, throughput, RSS, recovery and real installed behavior where relevant. Report limitations; no artificial SLO or premature tuning. |
| E3c | P0 | Incus environment contract: map each preparation/readiness/runtime/upgrade/retirement check to concrete invariant. Compare strict prepared baseline, capability-based runtime compatibility and reviewed structural migration. | Only justified decoupling; prove missing optional permissions/defaults, explicit choices, mixed resource variants, existing dependent resources, ownership/ACL/Guard isolation and precise negative diagnostics. |
| E3d | P0 | Independent maintenance architecture: inventory install.sh, uninstall_core.py, Go maintenance, shared/duplicate checks, root/service boundaries, release packaging and historical paths. Compare keep Python, modular source + bundled output, and selective Go delegation/shared implementation. | Preserve independent iteration, versioned verified assets and plan/apply/verify/resume semantics. Reduce actual duplication; verify fresh install, upgrade, retirement, purge, incomplete original and interruption, including broken/unavailable Controller where supported. No forced language rewrite. |
| E3a | P1 | Data/schema evolution: inventory exact schema, logical formats, files, receipts, auth and readers/writers. Compare strict stable contracts with explicit versioned migration and compatibility window. | Prove exact predecessor/successor eligibility, transactionality, fencing, interruptions, old reader refusal and no data loss on retained sanitized/historical copies. Implement a migration only for concrete need or justified compatibility fixture. |
| E3b | P1 | Downgrade feasibility after E3c/E3d/E3a findings; assess actual native/ledger/file semantics, target security and independent tool compatibility. | Explicit supported pair(s) only after isolated installed round trip with new writes, identity/credentials, negative controls and interruption evidence. Keep existing refusal if unsafe; no arbitrary reverse migration. |
| E2 | P1 | Use E0/E1/E5a to evaluate actual admission/concurrency pressure and existing per-domain limits. Compare current bounded domains with a simpler common bound/fairness scheme. | If needed, bounded outstanding work, backpressure, fair execution and shutdown/cancellation with durable idempotency and no starvation; saturation/restart/fault tests. No external scheduler, unbounded goroutines or speculative MCP expansion. |
| E4 | P1 | Locate concrete duplication and complexity hotspots in AdmitScoped, domain state and maintenance rules; review old/current consumers and ordering. | Extract small helpers only where it improves clarity and correctness; retain single atomic admission/auth/idempotency/capacity/claims/event transaction and error semantics. Before/after invariant/behavior tests. |
| E5b | P1 | Repeat baseline at relevant changes and evaluate actual improvements, regressions and remaining constraints. | Comparable real measurements, including representative installed multi-agent reads/Exec/Create/Volume/network; document hardware, dataset and coverage. |
| E6 | P2 | Audit test coverage, state-machine invariants, parsing, races and security controls. | Targeted bounded property/fuzz/negative tests with reproducible seeds; preserve actual crash/transaction proof. No redundant scanner/coverage quota without evidence. |
| E7 | P2 | Evaluate SQLite reader/writer separation and Project/network lock granularity using E5 evidence. | Only measured improvements preserving single-writer durability, coherent snapshots, authorization/revocation, shared policy locks and atomic admission. Keep current design if adequate. |
| E8 | P1 | Release: inventory script callers, shared helpers, approval/receipt logic, authenticated/anonymous network requests, exact candidate provenance, prior failures and release-native gates. | Remove measured duplication/unnecessary requests and retired paths only after proving exact publication integrity, approval, immutable assets, retries/recovery and relevant CI. Independent script updates must not weaken release provenance. |
| E9 | P2 | CI and BDH: inspect actual workflow/test/helper references, use frequency, retained legacy bodies, duplicate tests and live-vs-history classification. Separate active native acceptance from archival code. | Simplify reusable fixture/common logic and tooling where evidence supports it; preserve coverage, exact historical readers and useful optional tools; no broad deletion or mandatory BDH expansion. Compare maintenance and CI cost. |

Proposed first path: E0 -> E1 -> E5a -> E3c/E3d -> E3a -> E3b; use measured findings to resequence E2/E4/E5b/E6/E7 and independently schedule E8/E9. E5a may be run alongside relevant isolated investigation. Urgent confirmed defects may move earlier; each phase can shrink, split, merge, defer or stop with evidence. E3a/E3b keep their previous meaning; E3c/E3d make the new environment and maintenance tracks explicit. E8/E9 are new investigation tracks, not guaranteed rewrites.

## E0 handoff

Start only after owner asks to begin. First establish an exact-current-source Worker/maintenance map and evidence register, then reproduce the most consequential suspected failure with a bounded isolated fixture. Record existing proofs and distinguish observed failure, source risk, hypothesis and verified nonissue. End E0 with a revised priority/order, proposed E1 scope, maintenance/compatibility questions and known blockers. No phase has begun; the current commit changes planning documentation only.
