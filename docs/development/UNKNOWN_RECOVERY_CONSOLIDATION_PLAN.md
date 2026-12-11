# UNKNOWN recovery and maintenance consolidation

## Scope and current checkpoint

Owner-requested cross-layer follow-up, 2026-12-11. Initial exact v1 base
`110297c9bffeb84a0d086e702734e1e84d2299f6` (PR #285 merge, after #283
and #276). P0.0–P0.3 initial cross-layer investigation and source baseline
are complete. Detailed per-action proof design, implementation and
new installed acceptance remain open under P1–P7.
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

## P0.0 — owner clarification and acceptance standard

2026-12-11: The owner explicitly requires operational recovery, not
merely technically accurate refusal. UNKNOWN core behavior, CLI/MCP
and operational tools, and development documentation/tools must enable
actual repair and resumed use. A refusal that instructs the caller to
repeat the same blocked operation or to invoke a recovery path that is
itself blocked by the original is an unresolved product defect, not a
completed safety solution. Scope this to owned, authorized effects;
a real foreign-resource or missing-authority boundary is not a defect.

Separate three independent outcomes in design and acceptance:

1. Original historical result: settle SUCCEEDED/FAILED only with
   sufficient independent proof; retain UNKNOWN if the exact historical
   result cannot be established.
2. Current operational protection: retain while an actual conflicting
   effect may still be active or shared/unproved. Provide a supported
   reviewable recovery, containment, compensation, retirement or release
   route for an authorized original when current poststate, ownership
   and quiescence permit it. Such a route must not pretend the original
   succeeded. Do not impose historical certainty as a prerequisite for
   every safe present-day operation.
3. Restored operability: independently demonstrate the formerly blocked
   intended operation or an equivalent supported maintenance outcome
   can complete, including fresh native/ledger/claim checks. A successful
   recovery receipt alone, a released SQL lock alone, or a new error
   code without a usable next action is not acceptance.

Every blocked state needs a concrete, bounded next diagnostic or
supported resolution route and the conditions that make it available.
When the existing product cannot reach a safe terminal operational
disposition, treat that as an implementation gap to investigate and
repair. Do not stop development at a prohibition: distinguish actual
security/ownership and evidence requirements from obsolete developer
conventions; change the product's supported recovery when needed and
test it. A genuinely unavailable native system or unproved shared
effect may still require independent evidence, isolation or authorized
operator action; explain the exact dependency, not a blanket refusal.
No fabricated settlement, bypass, or forced destructive repair.

Acceptance must include after-recovery create/exec/update/delete or
the applicable original blocked workflow, current claim/fence and
resource postchecks, same-key original receipt continuity, restart,
and the absence of new conflicting effects. For maintenance, measure
actual install/activation, upgrade/resume, repair or retirement outcome
rather than requiring every historical UNKNOWN row to disappear.
For BOB, exercise supported authorized recover/maintenance from an
agent without human shell relay; existing review authority stays
explicit. Developers must be able to create isolated test fixtures
including synthetic uncertainty and real fault cuts, diagnose failures,
repair source and rerun tests without treating a fixture's UNKNOWN as
an absolute prohibition on development.

P0.0 complete: scope and measurable operational exit criteria recorded.
Starting PR head 2894cf9b9d051b9b9b17b31ef83aba83da2658d8, base
110297c9bffeb84a0d086e702734e1e84d2299f6. Exact isolated lab
worktree verified from the retained plan tree; no production effects.
P0.1 inventory, P0.2 route/deadlock audit and P0.3 baseline/priority
remain. Subsequent implementation phases P1–P7 remain open.

### P0.0 follow-up — distinguish historical outcome from active incident

The owner clarified that an operator may deliberately stop trying to
recover an unknowable original result and wants a supported route back
to working operation. The goal is not an unconditional unlock of an
active or foreign effect. Separate original historical outcome
(UNKNOWN until proved), active incident/claim disposition, and verified
current operability. A reviewed closure can retain historical UNKNOWN
while retiring its conflict protection. Use existing recovery audit
and linked recovery receipt foundations, extend where necessary, and
avoid rewriting UNKNOWN to invented FAILED or SUCCEEDED.

Add a first-class UNKNOWN scenario injection facility to the local CLI
and developer tools. The proposed external spelling is UNKNOWN_REASON
(not UNKNOWN_RESON), or idiomatic --reason, with structured
unknown_source (SYSTEM, USER_CLI, DEV_TOOLS; names provisional),
unknown_reason, and explicit synthetic provenance. Preserve existing
error_class and historical event detail semantics; older records
without new fields must remain readable, with source not asserted
without evidence. Source is assigned by the trusted entrypoint, not
accepted as a user assertion of system authority. Keep cause codes
distinct from bounded, sanitized operator text; prohibit secrets and
raw command/file contents in diagnostics. The exact representation and
schema compatibility are P1 decisions.

Injection is an explicit authorized lab/test effect with its own
idempotency, identity and durable receipt. Use a dedicated disposable
scope or a positively identified test fixture; never overwrite a
successful historical original, fabricate a native receipt, mutate
an arbitrary live operation, or allow a reason/source flag to bypass
normal protection. Support a deliberately missing-ACK or unclassifiable
synthetic original, and real controlled fault cuts separately.
Enter the same UNKNOWN admission/recovery mechanisms as genuine
incidents, with realistic typed intent and claim where required.
Exercise query/Doctor, restart, MCP and CLI resolution, and successful
new work after closure. Test cases distinguish synthetic provenance
from actual dispatch uncertainty, and test that source/reason alone
cannot change eligibility. A separate developer harness must not be
the production recovery implementation. No test injection capability
on ordinary remote MCP is implied by the request.

Proposed operator route (interface names to be selected in P1/P3):
inspect -> reconcile when proof exists -> review closure/containment
when historical proof cannot be obtained -> apply an explicit
disposition -> reobserve actual usability. The operator's decision
to abandon historical certainty is sufficient to choose this route;
it is not evidence of present quiescence or ownership. Recover should
actively provide the supported steps needed to establish a new safe
baseline, including exact resource isolation, verified no remaining
conflicting task, repair or explicitly authorized compensation where
needed. For genuine shared effects, use the corresponding shared
native/Root recovery and postcheck, not a generic SQL claim removal.
If an effect cannot presently be contained, retain only the necessary
scope and give the precise prerequisite/action. No mandatory indefinite
historical forensics before a safe operational closure. A truly
irreversible unavailable outcome can be archived honestly. Final
acceptance includes no recurring blocker from a closed original or its
recovery attempt and actual successful formerly blocked work.

## P0.1 — operation and effect-domain source inventory

Exact implementation remains v1 base 110297c9bffeb84a0d086e702734e1e84d2299f6.
Generated MCP schema has 37 tools, 22 not read-only (including mixed
readiness and recovery). The following maps every public write/mixed
tool family; internal action variants are not necessarily identical to
public tool names. Verify all individual variants and effect proofs
during their implementation phase, rather than assuming an entire
family is recoverable from one successful example.

| Public action family | Durable effect / claim domain | Existing paths and missing coverage to investigate |
| --- | --- | --- |
| box_create, box_clone, box_import | new name, source Box/image/snapshot/artifact when applicable, native UUID/pins/ACL, shared quarantine, capacity | Scoped original lifecycle / discard; absent ACK, clone/import dependencies, partially staged pins, contained abandonment. |
| box_delete | exact Box/incarnation, dependent Forward/Peer/pins, delete-project and private child claims | Scoped final proof and existing pinned-only sibling route; blocked by missing ACK sibling and unresolved own children; review partial cascade and retirement continuity. |
| box_start (start/restart), box_stop, box_update | Box name/UUID; changes may touch networking/storage/GPU or device grants | Native terminal and pin/poststate verification; local reviewed Update release narrower than power, missing-ACK and mixed changes. |
| box_exec | Box, native command exit and recorded outputs; arbitrary guest effects are not proven harmless | Terminal exit proof, GC review; expired/missing ACK, guest quiescence and safe abandonment route. |
| box_wait_ready | observations and possible native Exec probe | OBSERVING without dispatch is provably no effect on restart; dispatched probe can be UNKNOWN; review fresh readiness and protection. |
| box_file_apply (create/mkdir/batch_create), box_file_transfer (begin/range/finalize/abort and actual discovered modes) | guest path/Box, transfer staging/prefix, source/destination/artifact claims | create content observation is not causal proof, startup range recovery; batch, partial destination and transfer cleanup/closure. |
| box_snapshot_apply (create/delete/restore/update), box_backup_apply (create/export/delete) | exact Box and child identity, archive staging/artifact dependencies | native/domain verifier and dependent identity; generic recovery excludes several archive child actions. Audit partial effects and unsupported leaves. |
| box_rebuild, image_apply (publish/import/promote/export/delete/alias) | Box and image source/target, fingerprint, artifact and storage lineage | Environment recovery selector covers rebuild/publish/import/promote/delete; alias may commit synchronously; export and other staging proof distinct. |
| artifact_apply (begin/chunk/commit/abort/delete/from_file/export_local) | artifact reservation/range/digest/staging, linked Box and host delivery | artifact range startup recovery and independent publication evidence; review non-range, external delivery and lost final receipt. |
| volume_apply (create/copy/resize/update/attach/detach/delete; snapshot create/restore/delete/update; backup create/delete; export/import; file create/mkdir/export/import) | volume/name, attached Box, dependent snapshot/backup, source/destination artifact, storage pool effects | Dedicated volume recovery and sync ACK proofs; verify individual predicates, missing receipts, attachment conflicts and safe closure. |
| box_peer_set | two owned Boxes, NIC/address/ACL, Root shared policy and conntrack | Scoped Root recovery; whole-Project barrier is deliberate where current implementation stops all NICs. Recover exact shared state, not just claims. |
| port_forward_create/delete | exact Box plus listener reservation/proxy/native exposure | original terminal and device poststate, authorization/exposure checks; missing ACK and dependent cleanup closure. |
| operation_cancel | original target and cancellation receipt, no implied undo | observe target; original cancellation causality may be unknown, close separate cancellation incident without declaring target cancelled. |
| operation_recover | linked original and its claims, or shared Project policy / reviewed discard / GC | separate recovery receipt and replay, local reviewed resolve; do not treat a failed review as recovered or recurse indefinitely. |

Read-only tools expose original receipt, activity, native resources,
readiness and diagnostic evidence without generally admitting new
native effects. Readiness is an exception (mixed annotation).
Admission in state/store.go and network_claims.go normalizes at most
eight internal claim keys: box, acl, listener, address, nic, transfer,
image, volume, volume-name, artifact. Private project/parent and
review reservations add domain-specific claims/barriers. Relations in
operation_resources.go are historical navigation, not exclusive
ownership. Exact same-key replay precedes fresh-work gates, after
authorization. Fresh admission checks shared policy/Scoped Create,
delete-project, Peer, exact resource keys, per-Box incarnation, GC,
capacity and action-specific dependencies in the same transaction.
Current per-Box isolation is real; do not remove it or infer all
UNKNOWN rows block all operations.

UNKNOWN production paths:
- state/store.go Claim persists DISPATCHING, NativeAck advances
  VERIFYING, NativeEffectErrorUnknown and NativeAckUnknown preserve
  receipt when available; transitionWithDetail commits original
  state/event and transfer/Forward side-state in one transaction.
  Worker distinguishes pre-dispatch proof, effect error, absent
  receipt, uncertain ACK, postcondition and final receipt. Inspect
  best-effort persistence failure and restart instead of replay.
- Store.Recover converts ADMITTED/OBSERVING to proved before-dispatch
  FAILED, DISPATCHING/RUNNING/VERIFYING to UNKNOWN. cmd/boxweave/main.go
  holds exact serve flock and runs recovery before normal serving,
  then transfer/artifact ranges and Exec GC (except verified Forward
  start). Unavailable ledger is not a fresh install.
- Specialized UNKNOWN writers: control/readiness.go and
  reviewed_recovery_worker.go; state/acl_sync.go, artifact_export.go,
  artifact_host_delivery.go, artifact_worker.go, file_batch.go,
  file_create.go, file_transfer_worker.go, network_peer_root_grant_worker.go,
  network_peer_root_worker.go, network_peer_scoped_finalize.go,
  verification_observation.go and worker.go. Range recovery,
  file_transfer_settlement.go and reviewed Project repair have
  dedicated transitions. Census operations e83002384f885adb69bb21d26fe3f66b,
  167b47bed3872014b628cf0212c4f3fa,
  600b826886480eec5abf332945507b51,
  edbc5ae4f926d5ce89ac8422f9d40ab3, exit zero.
- Separate Root intent journals cover APT migration, Scriptlet
  application/rollback, fresh bootstrap/quarantine, Guard,
  conntrack, scoped Create/Delete and effect/lifecycle records,
  stage intent/prefix/receipt. These are independent durable
  authorities, not interchangeable with a business UNKNOWN flag.
  Retain phase, original/effect IDs, and verified native scope;
  map detailed transition coverage in P2/P4, including receipt
  cuts and interrupted maintenance transactions.

## P0.2 — route and operability gap audit

Trace current source rather than historical supported-command examples:

| Finding | Current route and concrete gap | Work |
| --- | --- | --- |
| Missing/expired receipt | recovery/service.go observes exact Box, then returns APPROVAL_REQUIRED for missing ACK, unavailable native receipt, unsuccessful native terminal or unproved poststate. diagnostic/recover_plan.go explicitly sets LOCAL_REVIEW_NO_SUPPORTED_APPLY for expired power receipt; only reviewed contained Update has an alternative release leaf. Approval_REQUIRED alone is not a usable repair. | P1/P2/P3: reviewed current-state closure, proof and actionable next route. |
| Incomplete recovery coverage | recovery/service.go rejects recovery-of-recovery, unsupported domains, incomplete file/GC, cancel causality and shared/native proof failures. operation_recover.go commits a separate FAILED receipt for approval/blocked/not-needed; replay same key repeats original result without reobserving. CLI generic reviewed leaves exclude scoped Create/Delete, volume/environment and nonterminal non-supported proofs, although dedicated MCP leaves exist. | P2/P3: complete actual route map, explicit original vs attempt resolution and retry/reobserve semantics. Avoid merely renaming BLOCKED. |
| Local release baseline | state/recovery.go contains historical generic challenge/release with exclusions; cmd/boxweave/recover.go exposes only scoped Exec GC via that entrypoint. Current reviewed Update release in state/operation_recover.go records a separate SUCCEEDED recovery, RELEASED audit and UNKNOWN event, preserving original and claim row. Admission already consults release audits, with protected network exceptions. | Extend supported mechanism, not revive historical generic unlock. Ensure actual affected resource and all consumers agree on closure. |
| Automatic/review coupling | automatic_recovery.go requires native ID except Scoped Peer and a narrow action allowlist; any unsettled operation_recover blocks candidate scan and commit for whole Project. reviewed_project_repair.go allows fresh work only when at most one exact UNKNOWN quarantine Create is present. Shared policy original has a genuine project-wide conflict while pending, but other unrelated review cases need separate proof. | P2: determine actual review scope, make safe independent reconciliation reachable. P4a: repair admission must distinguish contained originals from relevant active/shared work. |
| Sibling operations and shared cleanup | store.go and delete_local_siblings.go already distinguish the narrow #283 pinned-only sibling proof; it requires exact local lineage and NativeReceipt. Missing ACK fails this exception. Peer shared paths may genuinely stop all NICs. | P1/P2: derive real effect scope and prove stopped/idle/isolated when possible without demanding an unavailable historical ACK. No blanket shared cleanup bypass. |
| Install / upgrade / retirement | current retained-Create/Update/Local paths and schema restrictions, staged installation and offline archive are separate proof routes. Doctor and Python maintenance_preview classify the same observations separately. A released history may still be rejected by a downstream witness, drain count or schema gate. | P4a–c: audit actual coordinator, original/resume/verify, partial progress, exact complete poststate and compatible historical continuity. |
| BOB / tools | bob_local.py exposes lifecycle-plan/apply/inspect for install, retirement, upgrade, project-repair and recover-issue; maintenance-plan routes and preflight/triage are separate. bob_maintenance.py plan_summary reduces multiple diagnostics to codes/readiness, not a complete recovery instruction; existing plan/apply functions already carry some private receipts. | P5: retain useful existing transports, add supported injection and closure routes and automatic receipt chaining for authorized work. Fix actual missing steps; no duplicate generic executor. |

Observed baseline source/route reads:
b8f4cad6a006dfbc1f6b7d705874eb5e and
2270a1f66aca1e7178bef607ddaba6a9, guest exit zero.
P0.1 and P0.2 completed as cross-layer inventory and initial design
audit. They do not assert exhaustive independent testing of every
action variant or all Root journal transitions. Per-phase detailed
proof/coverage work remains explicitly in P1–P7.

## P0.3 — actual source baseline and prioritized implementation

Exact same production source in an isolated owned lab checkout of
the initial PR head; only the plan was edited. Go 1.26.10, linux/amd64,
CGO_ENABLED=1. Existing focused tests ran on actual source (not
a hosted installed-native cohort). Operation
5f6f7da505b726dc3fd7eb3c787b18f1 completed guest exit zero:
29 top-level Go tests (115 including subtests) across state,
recovery, install and cmd/boxweave; 99 Python tests
(3 BOB triage, 4 BOB recovery transport, 6 maintenance preview,
86 uninstall core). Relevant coverage includes missing ACK,
process crash, exact replay, automatic settlement, contained Update
release, scoped Delete sibling protection and negative controls,
Root incomplete/forged receipt refusal, review reservation,
range recovery and CLI plan, maintenance and wrapper behavior.
These tests establish current behavior, not completion of new
requirements.

Additional temporary reproducible characterization on an in-memory/
private test ledger via existing n3ScopedOwnedFixture and actual
Store.AdmitScoped / Claim / Unknown (no NativeAck), using two
separate exact owned fixture Boxes, normal typed box_stop intents
and no real Incus dispatch. The temporary test
TestPR287P0MissingAckOperabilityBaseline was run with
CGO_ENABLED=1 go test -count=1 -v ./internal/state -run
'^TestPR287P0MissingAckOperabilityBaseline$' and removed after use
rather than add a permanent regression asserting the limitation.
Operation 939ec857a7c50c223fbf91a931187794, guest exit zero,
test 0.26 s. Five observed baseline results:

1. Missing-ACK original remains UNKNOWN, same original Tracking ID
   and same-key receipt; fresh same-Box start blocked by exact original.
2. Ordinary sibling Box stop admission succeeds; provably undispatched
   test intent settles FAILED on Store.Recover. This is admission
   proof, not actual native execution.
3. Independent pinned Delete refused with ErrResourceLocked while
   missing-ACK sibling exists, even though target is distinct.
4. Automatic candidate list omits the missing-ACK power original.
5. After a second separate local missing-ACK original, fresh Project
   repair admission refuses ErrResourceLocked; both originals remain
   UNKNOWN. This is admission evidence, not proof that arbitrary
   shared repair would be safe.

Use this fixture construction to add changed-behavior positive and
negative tests in P1/P2/P4; actual native ACK absence, quiescence,
containment, shared current-state repair and post-recovery workload
execution require installed tests. No real production ledger mutation,
fault injection into a live workload, or new installed native
reproduction was performed in P0. Historical #283 installed evidence
remains independently bound to its exact source. No permission to
release its retained incidents is implied.

Prioritize implementation by dependency and operational impact:

1. P1 first: define compatible original outcome / incident disposition /
   claim protection / verified current operability, structured cause
   and trusted source, common scoped proof and versioned API. Decide
   safe injection entrypoint and acceptance contract. Use the existing
   original journal/audit and review design rather than new parallel
   ledger. Specify how each dependent consumer recognizes closure.
2. P2: core supported test injection, original settlement or explicit
   reviewed closure/containment, restart and independent operation
   progress. Reproduce missing-ACK baseline then replace limitations
   with positive post-recovery tests; include recovery-attempt resolution
   and no recursive deadlock. Shared scope retains exact authority.
3. P3: expose common capabilities through CLI/MCP, Doctor and usable
   next actions; implement operator abandon-history path through
   actual supported current-state repair. Do not advertise unimplemented
   leaves as supported. Include exact same-key replay, actor and scope
   checks and actual post-recovery operation.
4. P4a/b/c: repair/install, upgrade/schema and retirement/uninstall
   consumers, including released history, retained evidence and shared
   boundary. Confirm a resolved incident no longer globally blocks
   maintenance and that resume/purge remain exact.
5. P5: BOB and developer tools for scenario injection, investigation,
   recovery and receipt-driven continuation without human shell relay;
   P6 installed end-to-end actual/synthetic fault scenarios; P7
   docs/Skills and exact final acceptance.

P0 is the initial research and representative source-baseline gate.
P1–P7 remain open. Complete individual per-action and installed
acceptance within the responsible phases; final criterion is
restored actual functionality, not just absence of UNKNOWN labels.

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
| P0.0 | Clarify owner acceptance, distinguish outcome certainty from restored operability, freeze starting source and identify proof boundaries. |
| P0.1 | Inventory operation actions, claims, UNKNOWN writers, restart/reconcile and scope barriers against committed implementation, including native/Root journal families. Record gaps rather than claim coverage from a grep. |
| P0.2 | Trace actual recovery and maintenance routes end to end: MCP/CLI, automatic, install/repair, upgrade, uninstall, scripts and BOB/tool navigation. Identify circular dependencies, unsupported leaves, mismatched diagnostics and available alternatives. |
| P0.3 | Exercise representative baseline defects and existing positive/refusal controls in an owned lab; prioritize actionable implementation and final acceptance. Record fixture versus installed evidence separately, and carry remaining real-native reproductions into their owning implementation phases/P6. |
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
