# UNKNOWN recovery and maintenance consolidation

## Scope and current checkpoint

Owner-requested cross-layer follow-up, 2026-12-11. Initial exact v1 base
`110297c9bffeb84a0d086e702734e1e84d2299f6` (PR #285 merge, after #283
and #276). This Draft PR opens the work; P0 initial source inventory is
complete, detailed classification and implementation remain open.
Do not treat historical verification as a new candidate's acceptance.

Make uncertainty local to the actual affected effect and dependency
domain whenever independently demonstrable. Preserve the durable original
and exact claims, but do not require unrelated effects or safe maintenance
phases to wait for a permanently unprovable historical result. Cover
ordinary product operations, automatic and explicit recovery, Doctor,
install, uninstall/retirement/purge, upgrade/schema evolution, repair,
MCP and CLI contracts, shell/Python wrappers, BOB and developer/operator
tools. Investigate each phase before implementing; revise this plan when
actual dependencies or evidence disprove an assumption.

Current contracts: [operations](../design/OPERATIONS.md),
[security](../design/SECURITY.md),
[UNKNOWN recovery](../process/UNKNOWN_MANUAL_RECOVERY.md),
[Doctor/Recover](../process/DOCTOR_RECOVER.md),
[maintenance and upgrade](../getting-started/MANUAL_INSTALL.md),
[MCP contracts](../design/MCP_TOOL_CONTRACTS.md).
Prior work: [MCP diagnostics](MCP_RECOVERY_DIAGNOSTICS_PLAN.md),
[reviewed retirement](REVIEWED_UNKNOWN_RETIREMENT_PLAN.md),
[unified upgrade](UNIFIED_INSTALL_UPGRADE_PLAN.md),
[historical upgrade continuity](HISTORICAL_UPGRADE_CONTINUITY_PLAN.md),
[metadata and retained UNKNOWN evidence](BOX_LABELS_PLAN.md).
Read the original relevant source/receipts, not just phase summaries.

## P0 initial evidence and prioritized questions

Source inventory in an isolated checkout of the exact base, read-only
against Git/native production state. Original Box operations
a342a025a5783cc5399b5281fbca1825,
7e7dc4a4a0d7f37b06b295bfc3ac8162,
e36b1055f09270bb2867d6f1d52213a5,
a042641e9a781ed7313bc1223a004efc,
85a95c2763fd68657a26e0e3a8da5f59 all recorded guest exit zero.
Text search found 663 tracked files containing UNKNOWN case-insensitively
across cmd/internal/scripts/dev and wrappers, including tests and
unrelated uses of the word. This is an inventory boundary, not 663 defects.
The following are concrete starting points, not authority to remove gates.

| Area | Observed current source and question |
| --- | --- |
| Admission and independent work | `internal/state/store.go`, `delete_dependencies.go`, `delete_local_siblings.go`, `internal/control/delete_dependencies.go`, `internal/install/network_peer_scoped_delete.go`. Current pinned-only Delete already has an independently proved narrow sibling exception: complete bounded unsettled inventory, exact local original, no traffic/GC dependencies, distinct sibling, native stopped/idle proof. #283 P3.3c recorded successful installed Deletes with three unchanged sibling originals. Preserve this proof. Review all remaining global barriers, target/shared dependencies and Root executor checks; do not undo the existing fix or extrapolate it to arbitrary cascade. |
| Automatic reconciliation | `internal/state/automatic_recovery.go`: `automaticRecoveryBarrier` rejects a project if any reviewed recovery is unsettled (including UNKNOWN). The keyset scan itself is fair across unprovable originals. Investigate why each recovery attempt freezes its scope and whether exact nonoverlapping recovery can progress safely; retain the original reviewed snapshot/fence when genuinely shared. |
| Common impact proof | `internal/state/maintenance_local_original.go` already distinguishes BOX_LOCAL from UNPROVEN via canonical typed intent and exact claim/ownership lineage, not action name alone. It is narrower than the historical GPU retained Update path. Map every supported action, including all file, Exec, artifact, image, volume, backup, snapshot, metadata and network effects. Reuse/extend existing proof only where demonstrated; do not classify an arbitrary one-claim operation as local. |
| Upgrade | `internal/install/forward_upgrade_witness.go`, `forward_retained_local.go`, `forward_retained_update.go`, `forward_upgrade_plan/apply/receipt.go`, `internal/state/forward_upgrade_witness.go`. The current paths separately support one absent acknowledged Create, one specially reviewed Update or a complete bounded set of local originals (max 128, unique Box and exact claim). Schema transition currently requires no blocking originals and no retained exception. Identify combinations/real dependencies rather than multiplying exceptions; prove compatible preservation across schema and native Project evolution. |
| Install/repair | `stage_recovery.go`, native migration recovery, scoped fresh/Root lifecycle and policy repair journals, `recover_install_stage.go`, `recover_project_policy.go`, install_core.py. Distinguish partial installation intent, missing/corrupt ledger, incomplete original upgrade, unrelated workloads and Box-local UNKNOWN. Preserve exact install/activation and guard prerequisites; investigate why safe independently verified phases may be refused. |
| Uninstall | `scripts/uninstall_core.py` has normal drain, separate exact stopped-Box offline archive, resume and purge. `scoped_drain_sql_blockers` currently recognizes exact reviewed Update history; exceptional offline archive separately binds all targets/originals and removes only matched blocker strings. Review partial progress, mixed local/shared originals, retained evidence and final retirement conditions. An uncertain original is not a license to destroy its Box or remove shared guard/controller state while an unresolved effect needs it. |
| Diagnostics | `cmd/boxweave/maintenance_readiness.go` and Python `maintenance_preview` independently project similar blockers (including UNKNOWN Create HARD and reviewed Update history INFO). Inspect drift between preview, actual coordinator, typed issue and next action. A Project-wide warning is not proof of a Project-wide effect conflict. |
| Explicit recovery | `internal/control/operation_recover.go`, `internal/recovery/*`, `internal/state/*recovery*.go`, CLI `cmd/boxweave/recover*.go`. MCP inspect/reconcile, GC plan/apply, Project repair and Create discard; local reviewed leaves, stage repair and stopped-controller reviewed-attempt resolution. Document actual per-action eligibility, live/offline authority, original vs recovery attempt IDs, replay and postcheck parity. CLI and MCP may share proof and transaction without sharing privileged authority. |
| Wrappers and BOB | `install.sh`, `uninstall.sh`, `scripts/install_core.py`, `uninstall_core.py`, `bob_local.py`, `bob_maintenance.py`. BOB plan currently projects structured readiness plus legacy diagnostic strings; read-only plan routes explicitly include install, upgrade, retirement/resume, Project repair, historical upgrade preparation. Audit actual apply/resume and recovery navigation, structured blocker IDs, exact versioned candidate/standalone packaging, safe internal plan/receipt handling and zero manual shell relay. |

## Shared requirements

Distinguish original operation outcome, current resource state, claim
protection, evidence availability, and actual maintenance readiness.
UNKNOWN stays UNKNOWN until evidence justifies a transition; historical
UNKNOWN can coexist with reviewed release or retention. Missing proof
is not absence. Retain the original ID, Tracking ID, key, intent,
ownership/incarnation, event history, native receipt and relevant Root
journal/claims. No automatic original replay, generic force-unlock,
manual SQL repair, arbitrary native deletion, credential resurrection
or adoption of foreign state. No weakening of actual guards, shared
network/ACL/fence isolation, storage ownership, identity, approval,
quiescence, schema compatibility or archive provenance.

Propose a common effect-domain and conflict model (names provisional):
proved no effect, exact local resource, linked/dependent resources,
shared Project/Host effect, unproved or incomplete evidence. Classify
the actual typed intent, claim and independent native/Root proof,
including in-flight work and newly admitted conflicts; not UNKNOWN count
or action name alone. Impact classification is not settlement or
permission. Determine action-specific blockers and return exact affected
original IDs, scope, reason, supported next observation/recovery, and
preserved claims. Keep operation outcomes and review/attempt outcomes
separate. Use existing shared Go evidence, transactions, wire contracts
and coordinator routes wherever possible rather than introducing a new
global gate or persistent lock service.

Local unknowns should not globally stop unrelated workload operations,
read-only diagnostics, safe repair, upgrade or retirement phases if
required independent proofs hold. Full upgrade/replacement must retain
usable ledger/native evidence and claims across versions. Complete
retirement and purge still need verified complete relevant effect scope
and explicit existing review; distinguish safe partial progress and
retained archive from full removal. Genuine shared or unproved effects
continue to block conflicting changes. Do not claim universal successful
recovery for intrinsically unobservable effects.

## Implementation sequence and exit criteria

| Phase | Work / exit criteria |
| --- | --- |
| P0.1–P0.3 | Full action/claim/Root/maintenance matrix; trace every UNKNOWN writer, restart/reconcile path, admission and shared barrier; review existing evidence and reproduce representative remaining defects in an owned lab. Record current behavior and intended behavior per effect; prioritize measured unnecessary blocks. Initial inventory above is not this complete audit. |
| P1 | Common scope, conflict and readiness proof. Review typed intents, claims, DB transactions, native IDs, lifecycle/GC/fence and dependent children. Consolidate repeated classification where justified. Tests for independent/same-target, multiple originals, live/new work, malformed/incomplete evidence, foreign state, review drift and restart. |
| P2 | Operation lifecycle and recovery core: dispatch/receipt/verification cuts, startup, automatic fair reconciliation, resource admission and explicit settlement/retention. Correct actual global-blocking defects across ordinary operations. Preserve exact replay, no-effect refusal, cancellation, original history and claim semantics. Audit the existing #283 isolated Delete proof and all related Root/native checks. |
| P3 | MCP and CLI Recover/Doctor: map supported leaves and privileges, unify proof/result/next-action semantics, original-vs-attempt identity, inspection, plan/apply/resume, idempotency, authorization and offline routes. Fix misleading errors, missing navigation, incompatible fields or inconsistent readiness. Regenerate catalog/schema/help as required, retain compatible public contract or document justified migration. |
| P4a | Install and repair: partial stage/activation, service/runtime and Project policy repair, native migration and independent local UNKNOWN. Demonstrate preserved originals, exact installation identity and no replacement initialization over missing state. |
| P4b | Upgrade including native Project and schema evolution: same-schema and supported older released baselines, multiple retained originals and mixed effects, real stop/resume/rollback boundaries. Prove history/claims/IDs survive migration and fresh evidence is required for any release. Retain existing version/receipt policy; no generic downgrade support implied. |
| P4c | Uninstall, drain, offline retirement, archive and purge: complete scope and exact owned effects, support safe independent progress while retaining unresolved originals and required protection. Test local/shared conflicts, pending/reviewed historical states, interruption and resume. Keep destructive approval separate and verify original archive before removing authority. |
| P5 | Shell/Python wrappers, BOB and tooling: align structured diagnostics and exit/receipt truth, candidate identity, plan/apply/status/resume/verify and recovery routing; eliminate duplicate parsers/rules or manual relay where evidence permits. Agent can complete the supported authorized workflow through tools without a human copying IDs/digests, invoking shell, or transferring files. Preserve explicit product review and authorization; no secret disclosure or automatic approval of unrelated effects. |
| P6 | Actual installed integrated matrix and fault recovery: reproduce in isolated owned Box with real controller, SQLite and native Incus, compare original and unaffected resources, assert exact final poststate, verify repeated same-key and interrupted recovery. Source fixtures and actual native scenarios have distinct evidence; neither substitutes for the other. |
| P7 | Cross-layer final review, docs/README, current Doctor/Recover and install/uninstall/upgrade guides, applicable MCP catalog/schema, BOB/BDH and canonical Skills. Retire outdated duplicated advice only after verified replacement. Batch Draft work under #285 cadence; final Ready exact-head full CI and applicable installed acceptance. No merge or formal publication until separately authorized. |

## Representative acceptance scenarios

- A proven stopped Box-local UNKNOWN on A while independent B and other
  safe workloads continue; actual A-conflicting operations refuse with
  exact original ID. Include multiple local originals and independent
  explicit/automatic recovery; shared resource overlap still refuses.
- Native dispatch-before-receipt, receipt-before-finalization, response
  loss, original task active, native proof absent or drifted, same-key
  repeat, interrupted recovery and revoked actor. No repeat side effect.
- Use both deliberately seeded valid synthetic ledger fixtures (source
  flow evidence only) and actual fault injection/controlled native
  interruption (installed outcome evidence). Do not edit a real
  workload's ledger or label injected records as real incidents.
- Install/repair, upgrade and uninstall with clean, historical released,
  recoverable, contained-retained, unresolved shared and unproved
  originals. Observe exact independently allowed phases and actual
  blocking dependency. For supported schema migrations, compare original
  IDs/events/claims and native identities before/after; verify rollback
  or resume after an interrupted reviewed phase.
- Verify MCP and CLI recovery of supported originals, separate reviewed
  attempt, stopped controller path, plan expiry/drift and unavailable
  proof. Same outcome semantics, different legitimate authorization
  boundaries. Test BOB from the outer authorized tools without manual
  shell relay. Verify no actual mutation in read-only inspection/plan.
- Preserve original #283 real test3 evidence and any retained diagnostic
  GPU originals; do not modify that environment as part of P0. Nested
  GPU runtime compatibility is not a required new product capability.
  Use new disposable nonproduction fixtures unless the owner authorizes
  a specific retained environment; do not claim foreign-resource cleanup.
- Reuse existing test suites and lane witnesses. Run relevant source
  checks per coherent batch; final full applicable quality, race,
  architecture, S2, schema and Forward checks. Add narrowly scoped
  installed cases for new contracts; no weakening of acceptance to
  shorten CI.
