# UNKNOWN recovery and maintenance consolidation

## Scope and current checkpoint

Owner-requested cross-layer follow-up, 2026-12-11. Initial exact v1 base
`110297c9bffeb84a0d086e702734e1e84d2299f6` (PR #285 merge, after #283
and #276). P0.0–P0.3 initial investigation and baseline, and P1 common proof and
compatibility design, are complete. Production implementation and new
installed acceptance remain open under P2–P7.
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
P1 design is complete; P2–P7 remain open. Complete individual per-action and installed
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

## P1 — common proof and compatibility contract

Design checkpoint, exact P0 head `8850da2f9342130a9085f786b9a42f2ea86dec70`,
unchanged production base `110297c9bffeb84a0d086e702734e1e84d2299f6`.
This is the contract for P2–P7, not a claim that these new routes are
implemented. The implementation may refine internal names with a recorded
reason and equivalent tests. The existing #283 exception remains valid.

### P1.1 — separate outcome, disposition, protection and operability

Source findings: `state/store.go` AdmitScoped checks credential and exact
replay before fresh-work barriers; transitionWithDetail and Recover persist
state, event and specialized transfer/Forward state transactionally.
`state/recovery.go` ReleaseRecoveryClaim records RELEASED and an UNKNOWN
event, not a changed outcome or physically deleted claim. It specifically
excludes several shared and child actions. However, general admission
predicates ignore a RELEASED row for some claims, while Peer does not;
`recovery_navigation.go` and `diagnostic_ledger.go` have their own legacy
release exceptions. `forward_upgrade_witness.go` recognizes a narrower
reviewed contained Update or exact retained originals. Therefore raw
EXISTS(RELEASED) is not a cross-domain closure contract.

Keep the original operation state vocabulary and exact same-key receipt.
UNKNOWN means the original result is unproved, not that a Box is unusable,
that its native task is active, or that historical evidence can never
return. Keep the original Tracking ID, safe intent/digest, key digest,
resource IDs, claims, actor/token IDs, recorded native ID, event and audit
lineage. Never fabricate an original result to restore usability.

| Dimension | Proposed internal values and invariant |
| --- | --- |
| Historical outcome | Existing state. UNKNOWN may settle SUCCEEDED/FAILED only via sufficient causal proof; closure alone never changes it. |
| Incident disposition | ACTIVE (default for unresolved UNKNOWN), CLOSED_OUTCOME_UNKNOWN (reviewed abandonment after verified containment/current baseline), SETTLED (proved result). Derived IN_PROGRESS for live original/attempt; use existing historical projections for non-UNKNOWN. |
| Effective protection | RETAINED; RELEASED_REVIEWED for exact proved claim scope; UNPROVEN when evidence is incomplete. Physical claim rows are historical lineage, not deletion targets. GC, dependent and Root holds are separate and cannot be cleared by an unrelated closure. |
| Present operability | NOT_CHECKED, BLOCKED, BASELINE_VERIFIED for a named current effect scope, with observation time and witness. Actual formerly blocked workflow success is a separate acceptance result, not inferred from claim release. |

A recovery attempt has its own operation ID, key, outcome and links to
the original; no success inference from attempt admission or an UNKNOWN
attempt. A closure receipt binds an authorized reviewer, original ID,
exact released claim/effect set, disposition, reason code, ledger
revision/digest and native/Root proof digest, and linked recovery
attempt. A completed closure is one atomic logical commit; partial
closure must retain protection until the applicable domain finalizer
proves its whole intended release. Prefer one closure per original
covering all its conflicting effects; do not add partial per-claim
release semantics until a concrete domain requires and tests it.
A closed original remains inspectable; subsequent new operations
have new keys. Never reopen by replay; future contradictory evidence
requires a new explicit diagnostic/review, not silent claim resurrection.

### P1.2 — common effect-scope and conflict proof

Use a private typed proof in internal/state with a native/Root observation
adapter, not a second lock manager, a public override, or a permissive
action allowlist. Reuse `normalizeAdmissionResourceKeys` (bounded internal
keys, sorted/deduplicated; legacy single-resource digest unchanged),
`DiagnosticOriginal` and domain-specific lineage. The current
`readDiagnosticOriginalTxAuthority` binds exact original, actor/token,
claim rows, ordered events and audits under a read transaction; its
credential-active flag deliberately differs by observation purpose.
Version new proof digests rather than changing existing v1 digest
semantics. `maintenanceLocalIntent` already rejects duplicate/ambiguous
JSON, noncanonical power requests and nonlocal Update fields; preserve
its conservative behavior until a wider typed proof is actually tested.

Represent two independent evidence dimensions:
- Requested effect domain: NO_EFFECT_PROVED only with actual no-dispatch
  or domain no-effect proof; BOX_LOCAL, LINKED_RESOURCES, PROJECT_SHARED,
  HOST_SHARED, UNPROVEN. Typed intent/immutable identity and complete
  dependency enumeration determine domain, not the native receipt,
  error_class, injection origin, number of claims, or desired admission.
- Current effect condition: LIVE, QUIESCENT_VERIFIED, TERMINAL_VERIFIED,
  CONTAINED_VERIFIED, or UNPROVEN. Native ACK is evidence of dispatch,
  never evidence of completion; absence of ACK is not no effect.

A proof includes project, operation/attempt IDs, action/intent schema,
target name/UUID/incarnation, exact sorted claims and dependent IDs,
ownership/pin/fence witnesses, effect-domain version, event/audit digest,
coverage status, independent native/Root proof and observed freshness.
Separate immutable lineage from mutable authorization and current native
condition; the original actor may be revoked, while a currently
authorized reviewer can perform an approved local recovery. For remote
recovery preserve its own actor/token requirements. Never expose raw
claims, actor/token identities, private intent/output or raw evidence
in public diagnostics.

Conflict algorithm for a specific requested effect:
1. Authenticate, honor exact replay before fresh-work checks. Determine
   the requested effect and actual dependency closure, including
   reservations, name reuse, attachment and parent/child relationships.
2. Read all potentially overlapping operations/claims, GC, transfers,
   lifecycle and shared policy reservations in one consistent SQLite
   snapshot. Use bounded complete sets; at the existing 128-original
   boundary detect item 129, refuse the affected proof and give a
   diagnostic/paginated inventory route, never silently truncate.
3. A verified terminal/closed incident does not itself conflict, but
   its surviving native object and independent holds still do. Live
   or unproved conflicting effect remains protected. Distinct proven
   domains may progress if the requested action does not touch their
   dependencies. Unknown scope is conservative over its possible
   domain; never narrow by guessing from a name or missing row.
4. For a fresh write or closure, revalidate exact snapshot, actor,
   claims, all overlapping live/UNKNOWN attempts and reservations in the
   same writer transaction used to admit or finalize. Native observations
   occur outside that transaction under the existing appropriate guard/
   reservation, followed by domain-specific reobservation and freshness
   check. A drift or concurrent admission causes conflict/replan, not
   retry of the effect. Preserve existing Root/native checks and locks;
   no SQLite-only proof of native quiescence.
5. Return a stable bounded conflict reason, exact authorized original
   or dependent ID, domain, proof completeness, supported next action
   and its prerequisite. Separate advisory readiness from apply
   authority. A conflict proof is not an authorization, settlement or
   closure; use the appropriate domain finalizer.

Existing source seams:
`checkGenericRecoveryScopeTx` checks resource, UUID/incarnation,
shared peer/delete, overlapping claims, linked parent and GC.
`deleteLocalSiblingsTx` independently proves exact scoped Create/pin
lineage, complete distinct siblings, zero Peer/Forward/GC dependencies
and exact binding/fence counts; Root checks stopped/idle native state.
`readLocalOriginalLineageTx` currently requires POSTCONDITION_UNVERIFIED
and unique native ID. P2 should split requested-scope lineage from
historical ACK requirements, allowing missing-ACK local proof only
after independent identity, inventory and quiescence/containment
checks; keep the existing narrow success path and negative controls.
`automaticRecoveryBarrier` currently excludes the entire Project for
any unsettled operation_recover; replace only when the reviewed
attempt's exact reserved scope and dependency proof allow independent
recovery. Fair keyset progress must remain; closed originals must not
consume active reconciliation slots indefinitely.

### P1.3 — domain-specific proof and recovery boundaries

| Intent/variant | Conservative effect scope and closure requirement |
| --- | --- |
| Start, Stop, Restart | Exact pinned Box; canonical intent and identity, native active-task inventory, stable stopped/idle or independently verified current power baseline. Missing or expired ACK does not prove historical power outcome. |
| Update: description, supported boot.autostart, user metadata | Exact Box if canonical typed patch and immutable ownership verified; reobserve owned config and actual current baseline. |
| Update: CPU, memory, disk, nesting, internet, GPU, other options | Linked/shared or unproved until exact capacity, storage, policy/device/privilege domain is established. Preserve the reviewed contained GPU Update path; no blanket single-Box classification. |
| Create, Clone, Import | Reserved target name and possibly new UUID, source/image/snapshot/artifact, lifecycle/ACL/pins and capacity. Exact original stage/ownership, native presence or absence plus Root binding and reservation; use actual reviewed discard/adoption/containment route. Missing native ACK alone neither proves absence nor authorizes deletion. |
| Delete, cascade | Target, private dependent children, pins and shared policy; retain #283 narrow pinned-only sibling case. Confirm exact children and Root effects before retiring parent, no generic RELEASED. |
| Exec, readiness | Exact Box plus arbitrary guest effects, active Exec and outputs/GC. Undispatched OBSERVING is no effect; dispatched probe/Exec may be uncertain. Establish current guest/native quiescence and isolate dependent resources as needed; never invent exit code. Existing output/GC review independent of result. |
| File create, mkdir, batch; transfer begin/range/finalize/abort | Box/path and transfer/staging, source/destination or artifact. Verify range/digest, exact staging and destination ownership, finalization/abort poststate and no live transfer; matching file bytes not causal proof. |
| Snapshot create/delete/restore/update; backup create/export/delete | Box and exact child identity, archive/artifact/staging and storage. Use typed child verifier; restore may alter Box baseline, export may affect destination. |
| Rebuild; image publish/import/promote/export/delete/alias | Box/source/target/fingerprint, aliases, storage and artifacts. Verify exact domain poststate and consumers, including separate staging or synchronous commit path; do not treat matching alias as causal proof. |
| Artifact begin/chunk/commit/abort/delete/from_file/export_local | Exact artifact reservation, prefix, digest, staging/host delivery and source/destination. Verify publication/abort and external delivery evidence separately; never assume external delivery from local absence. |
| Volume create/copy/resize/update/attach/detach/delete; snapshot/backup, export/import, file variants | Exact volume/name, pool, dependent child, attachments/Box and artifact. Verify actual consumer/attachment set, child and storage identity, transfer/staging poststate; no cross-volume or pool-wide bypass. |
| Peer grant/revoke; Forward create/delete | Exact endpoints, policy/Root/ACL/NIC/conntrack or listener/proxy. Peer implementation can stop all owned NICs, so Project-shared until different native implementation is proved. Native and Root journal continuity and exposure verification are required. |
| Cancel; Recover; GC; Project repair; maintenance Root stages | Separate attempt/target or stream, parent and shared scope. Verify reviewed receipt and current protection independently; cold resolution of an interrupted reviewed attempt must not replay the original or recurse indefinitely. Keep Root/installation stage journals authoritative. |

These are proof obligations, not newly enabled actions. Each owning
implementation phase inventories internal variants and tests exact
domain adapters; unsupported/unproved variants keep their existing
protection and receive concrete diagnostics. For historical outcome
abandonment the operator chooses closure rather than indefinite
forensics. Establish a new current baseline by supported observation,
isolation, repair or separately authorized compensation. A real
foreign or uncontainable effect remains protected, with the exact
missing prerequisite. Do not equate stopping a Box with rollback of
its prior guest, storage or network effects.

### P1.4 — durable provenance, schema and injection contract

Schema v8 has exact frozen DDL/fingerprint, operations, operation_events,
operation_resource_claims and recovery_audit. The registry currently
recognizes only v8, so do not silently ALTER it, overload safe_detail
with unversioned structured data, or presume legacy RELEASED is adequate.
Choose an additive next schema (v9) in the same SQLite ledger, with
typed incident metadata keyed by original operation ID and a linked
closure witness keyed by the original and recovery-attempt identity.
These are adjunct records, not a second operation journal or claim
store. P2 implements exact v9 declaration and explicit v8->v9 registered
migration/preservation checks; P4b implements and verifies supported
upgrade/resume of retained originals. No schema change in this design
checkpoint. Older rows without provenance remain readable with
LEGACY_UNSPECIFIED (not falsely asserted SYSTEM); absent closure means
active/legacy-specific handling. Preserve existing error_class, safe
detail, all original rows and frozen v8 definition. No blanket backfill
of old RELEASED as new closure; recognize only each validated existing
domain-specific legacy release. Include the new records in diagnostic
and upgrade witnesses and fail closed on malformed or missing expected
metadata. Old binaries retain their exact-schema refusal; compatibility
means supported forward migration and additive wire reads, not arbitrary
downgrade. Any change in this storage choice must preserve typed durable
queryability and migration guarantees.

Proposed additive diagnostic fields: unknown_source (SYSTEM, USER_CLI,
DEV_TOOLS, LEGACY_UNSPECIFIED), unknown_reason (bounded safe reason code
string), synthetic (boolean for known provenance; omit for unknown
legacy provenance), incident_disposition, claim_protection, operability
and scope/next_action projection. SYSTEM assigned by trusted real
UNKNOWN writer including restart and specialized transitions; source
and reason cannot drive eligibility. Retain existing error_class and
safe_detail; reason is not a replacement for a cause/error classification.
Use bounded non-secret UTF-8-safe reason codes (1–64 ASCII letters,
digits, underscore, dot or hyphen; no whitespace/control/raw command,
path, token or free-form secret-bearing payload). Human-readable
explanation is derived from the code and safe diagnostic evidence.
Examples: USER_CLI with reason TEST_MISSING_ACK, DEV_TOOLS with reason
TEST_UNCLASSIFIABLE; SYSTEM uses existing controlled cause codes or a
stable fallback. Prefer CLI --reason / environment UNKNOWN_REASON only
in the explicit developer command adapter, with conflict on mismatched
values; no global environment switch that changes all operations.

Injection is a distinct authorized local CLI or trusted developer
harness action (proposed `recover inject-unknown`), restricted to a
positively identified disposable owned fixture and explicit review.
Do not accept a user-provided --source, expose an ordinary remote MCP
injection mode, or attach injection metadata to unrelated native
operations. Source is assigned by separate trusted entrypoint paths
with a nonspoofable local authority boundary. Create a fresh fixture
original with real typed intent, claims, own stable key and original
receipt, through normal admission and the same UNKNOWN transition
used by the core; no actual dispatch for the synthetic scenario, no
invented native ID, no altering an existing terminal/live original.
Persist synthetic provenance and scenario marker transactionally with
UNKNOWN and related state; if interrupted, the durable original must
be recoverable or remain protected, never silently produce a real
dispatch. Admission/claim gate must prevent native worker dispatch of
synthetic fixture operations; normal scheduler cannot accidentally
consume the fixture. Normal scope/recovery must not trust the marker
as sufficient evidence of present native state. Preserve reason and
source on exact injection replay; conflicting changed payload fails
under the same key. For real fault cuts, use a separately controlled
lab fault harness and true system transitions, not synthetic records
disguised as native evidence. Reuse the same core and recovery
mechanism after transition; actual P6 installed acceptance distinct.

### P1.5 — readiness, consumer integration and test gate

Use one Go private proof/classification and conflict/disposition
projection where the SQLite/domain facts are shared. Keep independent
native and Root checks in their domain adapters; do not centralize
privileged execution. Convert raw release predicates deliberately,
not via global text replacement. A read-only snapshot remains an
observation, never an admission token. Return structured scope,
affected original ID, reason, next supported action and evidence
coverage; retain existing public field values or project compatible
legacy equivalents plus additive fields. Only advertise implemented
routes. `recovery_navigation.go` links originals and attempts;
`cmd/boxweave/maintenance_readiness.go` consumes typed ledger/native
observations but currently marks unresolved Create HARD and recognized
Update INFO. `forwardPersistentBlockersForRetained` checks operation,
claim, transfer/range and GC separately. P3/P4/P5 must consume the same
effective disposition with action-specific readiness, not infer it
from free-form strings or erase unrelated holds.

| Consumer | Required migration |
| --- | --- |
| Admission / automatic / explicit recovery (P2) | Same-key replay before gates; exact scoped conflict checks, atomic closure/attempt receipt, no history rewrite, restart and fair independent recovery. |
| CLI/MCP/Doctor (P3) | Same evidence semantics, different authority. Expose inspect, reconcile when causal proof exists, review/apply current-baseline closure and supported postcheck. Preserve existing navigation and exact original-vs-attempt identity. |
| Install/repair/upgrade/uninstall (P4) | Safe independent phase allowed only with its own actual proof. Complete scope for guard/retirement/purge; schema migration preserves claims/metadata/audit and retained originals. |
| Python/shell/BOB (P5) | Consume versioned structured status and blocker IDs; use exact authorized review/apply and postcheck, no independent permissive rule or manual relay. Legacy exact version adapter refuses unknown semantics. |

Required test matrix, including positive and negative pairings:
- Local A UNKNOWN with same-target denial and independent B admission;
  two or more local originals, missing ACK and expired ACK; approved
  independent recovery while another review is active, with actual
  shared/linked overlap still denied. New work between plan and apply
  invalidates the review. Exact 128/129 and complete inventory checks.
- Canonical and malformed/duplicate/unknown intent fields, incomplete or
  cross-layer claims, different UUID/incarnation or reused name, foreign
  native object, shared Root/GC/transfer/child barriers, active task,
  stale native observation, changed audit/digest, revoked reviewer,
  missing/corrupt ledger. No proof-by-source or by missing ACK.
- Original settlement with causal proof versus reviewed closure with
  historical UNKNOWN retained; linked attempt idempotency and partial
  failure/restart, closure receipt durability and no recurring original
  blocker; same-key original receipt preserved, no effect replay,
  claim rows intact. Legacy release remains bounded to its actual
  validated semantics. Verify closed history cannot bypass independent
  live hold; actual formerly blocked work succeeds after closure.
- Fresh v9 and supported v8 migration, legacy absent metadata, source
  assigned by trusted path, invalid/oversize reason, unauthorized fixture,
  synthetic no-dispatch, missing ACK simulation and actual fault cuts,
  restart and same-key/conflicting injection. Mixed local/shared
  originals and maintenance resume must preserve exact history.
- Readiness/Doctor and CLI/MCP/BOB agreement on the same fixture;
  read-only paths do not mutate; actual native/Root final acceptance,
  formerly blocked workflow and preserved unrelated resources in P6.

P1 supplemental source characterization: L0 disposable source-research
Box `pr216-p0-research`, original operation
`ce3b40347293c7310607933078264b71`, guest exit 0. Verified worktree
production paths equal the exact base (only plan differs; no untracked
files). Ran 16 top-level Go tests, 37 including subtests, all passed:
local intent/lineage/multiple originals, pinned sibling Delete,
automatic authority/scope, diagnostic snapshot/revision, malformed
Create, manual release/replay/ownership, restart, Root legacy release
refusal, missing Create ACK, historical ledger authority and recovery
navigation/link/redaction. This is baseline characterization, not
proof that new closure or injection is implemented. P0 additionally
recorded the missing-ACK negative controls and Python regression.
The new contract matrix is an implementation obligation for P2–P6;
do not report those prospective tests as passed. No native production
effect or existing lab ledger change was performed.

P1 design exit: the five substeps above define the common outcome,
claim/effect conflict, per-family proof, durable injection/compatibility
and consumer/test contract. Existing narrow proofs retained; remaining
production implementation and new behavior tests start in P2, wire
integration P3, schema/maintenance acceptance P4, tools P5, native P6.
Keep the PR Draft; no merge, release or live operational change.

## P2 implementation checkpoint — scoped missing-ACK independence and replay

The first core patch uses the exact P1 head
`b3942608ba430b2638d7dc1848b2c4c7c9987eab`. Split local typed
scope proof from strict historical-ACK lineage only for pinned sibling
Delete. A genuine missing-ACK class, exact dispatch event and no
VERIFYING ACK event, canonical local intent, owned UUID/incarnation,
single exact claim, pin and complete dependency set are required.
The controller and Root still require the complete native operation
inventory, twice-observed stopped/idle exact native instance and
unchanged configuration under the existing Project reservation.
An absent ACK is not no-effect or historical settlement. Keep the
strict ACK predicate for existing retained upgrade/retirement readers.
Do not accept a removed ACK on an acknowledged original, missing
dispatch evidence, shared/malformed scope or active sibling.
Original UNKNOWN state, claims and lineage remain untouched.

Exact automatic recovery replay now precedes the fresh reviewed-recovery
barrier, preserving an already committed receipt even during a later
Project repair reservation. Fresh automatic reconciliation remains
blocked by shared reviewed reservations. Do not weaken the current
reviewed global ledger witness until exact scoped review is implemented.

Targeted source verification in the owned disposable source lab:
operation `1e45bfd044997d354a26294f19a71723`, guest exit zero;
9 top-level Go tests, 51 including subtests passed, across state and
native. Includes existing controls, genuine missing ACK, absent
dispatch event, corrupted acknowledged ID, active native inventory,
running instance, replay under a later actual reviewed Project
reservation and continued denial of fresh automatic work. No actual
native mutation or installed recovery acceptance asserted.

### P2 checkpoint — contained local closure transaction

The next core patch adds a distinct private reviewed closure leaf
LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY, proof CLOSE_CONTAINED_LOCAL
and receipt disposition LOCAL_CLAIM_CLOSED for exact pinned, typed
power and metadata-only Update originals. It uses the existing
reviewed original/ledger/native-witness digest and expiry boundary.
It refuses remote/unreviewed apply, shared or unproved intent, linked
children, traffic/GC dependencies, concurrent reviewed work and stale
scope. The existing v8 paired release audit and original history are
committed atomically with the separate reviewed receipt; no original
state, key, claim row or native ID changes. This is a scoped intermediate
implementation using the existing audit format, not the v9 closure
witness or the completed cross-domain release contract.

The strict fresh Create checks and automatic candidate scan recognize
only the linked exact closure pair/receipt/claim/event lineage, not the
new outcome string by itself. The ordinary claim gate still reads the
historical RELEASED marker; it must be consolidated with the typed
closure witness in the remaining P2 work. Reviewed Postcheck and
recovery navigation recognize the linked separate receipt. Native
observation is the existing confined stopped/idle witness, not a new
historical settlement. No public plan/apply route is enabled yet;
the native observer/privileged worker wiring and external navigation
are required before this is usable in CLI/MCP (P3).

Targeted source tests: operation
`fa6606467a8b7d66be0626041144821f`, guest exit zero; 5 top-level Go
tests, 43 including subtests passed, on exact source based on
`4f8d1676ec7d10ca4d76a64299fef9838d7ce9de`. Positive missing ACK,
expired ACK and local metadata closure cases preserve UNKNOWN and
same-key receipt/claim history after startup recovery, return a distinct
idempotent closure receipt, allow fresh Create admission and a normal
new same-Box Worker to complete with a simulated native callback.
Negative cases include shared intent, same-target work, changed proof,
expired review and existing D4 revoked-actor boundary, remote/no review, extra claim,
concurrent reservation, audit commit interruption and history drift.
The fixture digest and Worker callback are not installed native proof.
The legacy contained Update, reviewed commit, replay and navigation
regressions pass. New behavior must be validated with actual native
observation, real postclosure work and full installed proof in P6.

### P2 source implementation and validation checkpoint

The P2 source core is implemented. The product UNKNOWN v9 definition
adds typed incident and local-closure witness records, with frozen
fingerprint `e4f0c599b8e794d666e81126645697c826e199c2cc8b2d1737df7f8538e9db14`
and explicit verified forward-only v8-to-v9 migration
`schema-8-to-9-unknown-incidents-v1`. Historical v8 rows and evidence
digests are retained; new provenance is atomic with UNKNOWN transition
and bounded to trusted source and reason, including restart and
readiness. Legacy provenance is unspecified, not inferred. The
illustrative labels v9 migration remains distinct in the isolated demo.

The synthetic admission core uses private store-bound exact-fixture
permits, internally selected CLI/developer source, a reason-bound
idempotency digest and normal admission/credential/claim checks. The
original is inserted and transitioned to UNKNOWN within one transaction,
without native receipt or dispatch event. A same-key different reason,
source, fixture or ordinary admission cannot silently replay it.
Source fixtures exercise the core; no public or installed fixture
enrollment/dispatch adapter is enabled at this checkpoint. Missing or
altered expected typed provenance or closure evidence fails closed.
The separate reviewed closure receipt, audit, claim and typed witness
are committed atomically. A valid closure enables fresh proved work
without rewriting the historical UNKNOWN, and partial/damaged witness
does not release the claim.

Ordinary resource admission, scoped Create, pinned sibling Delete,
Peer admission/Root stage/handoff/recovery, image clone source,
volume reads, Exec GC, readiness and generic reconciliation use
the strict effective protection rules. The existing legacy contained
Update and older reviewed releases retain their defined compatibility
rules. Readiness now proves the complete bounded blocking set and
permits exact independent pinned local originals, including multiple
UNKNOWNs, while refusing same target, active, malformed, dependency
or shared effects. Automatic reconciliation and explicit settlement
retain actual overlap checks; keyset traversal is fair and exact
committed replay survives later shared reservations. Persisted pending
reviewed Create-discard/Project-repair reservations genuinely share
scope; they still fence fresh recovery commits. Internal cold repair
proof reads are not blocked by their own reservation.

Validation in the disposable L0 source worktree on the previous PR
checkpoint `f2808aa1d332986cca5f1146de2b1e9aa562b360` plus the staged
P2 changes:
- Targeted migration/provenance/closure/replay/legacy tests: 9 top-level,
  59 including subtests, PASS (operation
  `56a613f79f2df5a3b8c3d75ec635825e`).
- Full internal/state regression after shared admission and Root gate
  consolidation: PASS, 232.254s (operation
  `dcc45ea2f17e008f8031613b13d75ee6`). A cold reviewed Project repair
  regression was found and fixed before this pass.
- Subsequent focused readiness/multiple-original automatic recovery
  and v9 tests: 6 top-level, 22 including subtests, PASS (operation
  `a7e669aa67815f35677653fb8e46a729`).
- Final cross-package source regression: internal/control,
  internal/native, internal/recovery, internal/diagnostic all PASS;
  isolated schema-evolution demo Python tests 3 PASS; diff whitespace
  check PASS (operation `8187ba709aeb333d8bf0e5d0f4907f6e`).
  Every cited command returned guest exit zero. These are source
  tests with fixture/native callback proofs, not installed acceptance.

Phase boundary: the ordinary installed baseline remains schema v8
until P4b coordinates schema activation, supported upgrades, cold
reopen, forward lineage and CI. The v9 core and migration are tested on
a migrated SQLite fixture; do not advertise v9 as installed or turn
on public injection here. Transitional private v8 local closure audit
pairs are not fabricated into v9 witnesses; P4b must explicitly
validate continuity or retain protection. P3/P5 own public
Recover/Doctor, trusted local fixture enrollment, native/Root
observation and CLI/developer adapter wiring; P4 owns maintenance
consumers and installed migration. Unsupported or unproved effect
variants retain their barriers; P6 verifies actual native behavior
and continuity, P7 full exact-head quality gates. P2 source checkpoint
complete; P3-P7 remain open. Keep Draft; no release or merge.


## P3 implementation checkpoint — Recover/Doctor and local review

P3.1 route audit: authenticated MCP inspect/reconcile, reviewed Project
policy, abandoned Create and Exec GC retain their existing exact
authorization and original/attempt identity. The local CLI's
issue-bound plan/guided/apply and stopped-controller resolution retain
separate root review authority. Scoped Create/Delete, Peer, Forward,
volume and environment proof are not replaced by a generic release.
The new power and typed metadata-only closure uses the existing
confined stopped/idle observer; ordinary MCP and automatic recovery
cannot choose its local-review leaf. Other unproved domains keep their
existing inspection and specialized review routes.

P3.2: Activity active/history, Doctor active count/history and Recovery
navigation consume the same strict effective release predicate. The
raw release audit is still private writer evidence; a damaged typed
witness cannot make an original historical, nor can provenance change
eligibility. Add bounded source/reason/synthetic provenance to exact
UNKNOWN navigation, Recover diagnosis and local Doctor/plan. Legacy
unknown provenance remains unspecified. Separate immutable original
history, active protection and current native operability.

P3.3: reuse the existing contained-local native observer and P2
transaction for the explicit host-local leaf
LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY. Only the exact pinned,
typed local power/metadata intent with missing/expired native receipt,
stopped and idle current evidence, no conflicting scope and fresh
review can enter this branch. Plan checks the writer predicates before
advertising REVIEW_READY; reviewed apply reobserves native proof and
rechecks root-local authority and exact binding before the existing
transaction. The older reviewed expired Update contract is retained.
Native postcheck after commit and actual work remain independent; a
local closure is not a historical settlement or native replay.

P3.4: MCP exact-original inspection points to host-local review via
LOCAL_REVIEW_CONTAINED_UNKNOWN; no new remote approval mode or
fixture-injection authority. Existing review digests, scope, expiry,
separate keys, replay and read-only plan semantics remain. Typed v9
provenance/closure is fixture-only until the installed schema route in
P4b. Trusted local CLI/developer injection enrollment and BOB
composition remain P5, installed native scenarios P6.

P3.5 source checkpoint evidence (guest exit zero):
- State focused Activity, navigation and v9 provenance/closure
  regressions: 3a6b8581636bbd5dd7078eda2bb4443a.
- Six-package targeted state/recovery/diagnostic/control/CLI/native
  regression: 5ed92da3fc993a914cafa56ce19c0fc5.
- Reviewed service round trip on a pinned SQLite fixture (including
  native drift, authority drift, expiry, refused remote approval,
  original replay, and fresh admission), HTTP authorization, local
  review envelopes and generated catalog/schema (37 tools):
  943f46ef1cda767040e32836855aa10b.
  These are source/mock-native observations, not installed native proof.
  Broader regression and exact staged-tree checks are recorded separately
  on the PR. Keep Draft; no publication or merge.

## P4a source checkpoint — installation and independent repair

P4a.1 audited the original Stage/recover prefix, Activate, restricted
status/serve ledger opening, runtime health, native package migration,
current and historical Project repair, Root inventory, admission,
offline reviewed settlement, and repair journal replay. Fresh Stage
requires absent artifacts and empty owned native scope; the existing
reviewed prefix protocol never adopts a ledger or repeats an uncertain
native effect. Global Incus package migration still requires an empty
daemon and no foreign Project; that shared effect is not made independent
by a Box-local UNKNOWN.

P4a.2 maintenance ledger ClaimProtection now uses the common effective
release predicate. A separate narrow reviewed local/Update history
projection controls shared Project repair; generic RELEASED alone is
not proof. All originals, claims and existing history witness remain
in the ledger and review digest. v8 and fixture v9 retain their separate
proof contracts; installed schema activation belongs to P4b.

P4a.3–4 Project repair admission and Root plan/apply/resume share the
same ledger scope: exact supported closed history, the existing single
quarantine Create route, or a bounded (128) set of retained, disjoint,
pinned, typed local power/metadata originals. The retained set requires
exact lineage including missing/expired ACK, one matching claim, no
shared dependencies or same-Box live work, and independent current
native stopped/idle observation of every exact incarnation and Project.
Bind original and native digests to the full maintenance witness; the
normal Root guard, complete inventory, fixed policy, ETag and review
checks remain. Project repair does not settle or release these retained
originals. Mixed pending Create plus retained local sets, unproved
shared effects, malformed evidence and active native work refuse.
Historical preparation remains offline and only recognizes supported
closed history. Cold local settlement and live Root observation use
the same projection, excluding only the exact reviewed reservation.

P4a.5 the first activation's missing-ledger exception now requires an
independently verified original empty Stage, exact manifest/binary/unit
and no missing Stage artifacts before invoking restricted status.
Existing ledgers are not sent through this initialization route;
ordinary runtime and exact health checks still apply. A partial Stage
requires its existing explicit reviewed recovery. Existing Root repair
journal, same-key replay and observation-only resume remain unchanged;
native package migration journal is not replayed or weakened.

P4a.6 source evidence:
- Initial three-package focused regression, including v8/v9 closure
  projection, stage and activation: 3abfcc87c9aa23dd9537f90e5a9bcf26
  (guest exit zero).
- Extended three-package focused regression including multiple retained
  locals, original protection after repair, shared intent refusal,
  damaged closure, native witness drift, cold/local reviewed paths,
  exact reservation digest across restart and activation:
  1b207a6c807162ce34bd949648803f5d (guest exit zero).
- The above are fixture and source checks, not installed native
  proof. Record exact staged-tree and installed evidence separately
  on the PR. Do not mark actual installation/repair acceptance passed
  without the independent installed observation.

### P4a.6 installed checkpoint — completed (2026-12-11)

Exact production source tested: `2a4b949554b3053d832de46d34b7c5d205eeaa9c`,
tree `3306e3d37731692608950ae40ae42ff7d9f798a1`; local development
candidate SHA256 `3573e7b9255b024515bf209908cd8f49e719dd6cf8262e9164f66f800c44304a`,
build-info version 0.0.0-s1-dev, schema 8, Go 1.26.10, amd64.
No release version or schema 9 activation is implied.

- Full seven-package regression operation
  `5cecac9a66b5682e1a832973c2009cf6`: six packages PASS; state
  failed only TestP1DiagnosticLargeLiveAndCold with resource-aware
  DIAGNOSTIC_DB_CAPTURE_LIMIT (93,144,968 source bytes).
  Isolated rerun plus 37-tool catalog check PASS, guest exit zero,
  `65043dd30fba0af7bae602989afd6ad9`. Do not describe the original
  combined run as all green. Final exact-head Ready CI remains P7.
- Exclusive native candidate copy `7a80ef697362b8af0a0be56609881435`;
  digest and real fresh plan PASS `21030ff1f2e804b34f8a185f05d4ccfc`.
  Reused owned disposable L0 Box pr276-fresh-uninstall-lab
  (ea60e955-0327-4abe-92f4-cbd4804b2685), inner Incus 7.7,
  user-1001, previously retired controller with its archives retained.
  Real matching wrapper Stage, Activate, installed status and
  restricted Doctor ready PASS `61f2ff6e66041d7ba68800b3a95afdb1`,
  guest exit zero. Manifest binary/commit exact, active service,
  restart_required=false. Quota, packet, OAuth and external reachability
  are not certified by these checks.
- Authenticated MCP created two exact pinned owned stopped Boxes,
  p4a-local-one (703db505-a75a-4b3e-8117-af096f75d468) and
  p4a-local-two (772072cb-bce5-42bf-a603-35f40ae90e5d):
  `a6515f6705bc0947c1c5675eb8fd4c20`, exit zero.
- Deliberately simulated missing-ACK fixtures, not genuine lost
  native dispatches: a one-off lab-only helper compiled against the
  exact tested source called OpenExistingRecovery, OwnedBox, AdmitScoped,
  Claim and Unknown(DISPATCHING, NO_NATIVE_OPERATION_RECEIPT), under
  the existing exclusive serve lock as UID 1001 with the controller
  stopped; no SQL row edits, no native call, no invented ACK. Helper
  bound to this disposable hostname and the two exact Box identities.
  Seeder source SHA256
  `ef385204f2d3c3b671eac93617b637833e5a8756b5c250e16e6bb7286b1b16e8`;
  binary SHA256
  `7b89283b45d9ee564f80857f1849df3cec7c2d65d245f1c90c9a150bc4128897`.
  Build `5d88822c7016223658f80233cc42ae4d`, copy
  `f4d9085ff5f3b9046a1594a2a542a135`, seed/restart
  `e79660da94c8348904e0f21cc080a3c8`, exit zero. Original
  IDs `34359377d7c41b7252f2b0bd58f8bf89` and
  `abd585a2c9bf4876719d1b5265fcd446` retained UNKNOWN, no native
  receipt and one exact claim each. Fixture is separate from the P5
  trusted schema-v9 injection adapter and P6 real interruption matrix.
- Real restricted.snapshots policy drift and review: local CLI plan
  and authenticated MCP plan matched; missing local approval refused.
  Actual CLI and authenticated MCP Project repair each restored allow
  while the original rows, tracking IDs, claims and event sequences
  remained unchanged. Operation `4f8f579e79241b08b8fbd0d46ead6f3c`
  completed both real repair effects but its final test assertion
  incorrectly expected unredacted error text. Corrected structured
  diagnostic check `136cf9f9b3952ed314db1d9b7890daa3` exit zero:
  both new same-Box starts returned UNKNOWN_BLOCKER / NOT_ADMITTED
  with their exact original IDs; MCP repair attempt
  `4a1da969379fcafeb191682a9bf3e3d4` SUCCEEDED; same-key replay
  returned same receipt and preserved intent/dispatch/verified
  journal inode and content hashes. Repeated install-activate with
  existing UNKNOWN ledger PASS; both Boxes still stopped.
- Stopped-controller real offline Project repair also PASS in
  `29d7ba0f7b24a2c71492ddf55f4bc75e`; its following missing-ledger
  setup assertion incorrectly expected no SQLite sidecars. Corrected
  negative test `99ebea3099e163d6fd5e6cfd05c06775` exit zero:
  while the controller was stopped and the original serve lock
  exclusively held, temporarily rename only the original ledger
  within its directory; install-activate refused
  CONTROLLER_LEDGER_MISSING without creating a replacement. Restore
  original file; ledger, WAL, SHM and serve lock exact inode/length/
  SHA256 preserved. Restart authenticated MCP and compare original
  rows, claims and events: PASS. No old retirement archive removed.

P4a source and representative installed acceptance complete. Existing
partial Stage recovery and native package migration safeguards remain
unchanged; source tests cover the reviewed prefix and shared-effect
refusal. No package migration or fresh-stage interruption is claimed
as newly reproduced here. Genuine native response loss, complete
fault/recovery matrix and final exact-head CI remain P6/P7; P4b owns
schema activation and upgrade continuity. No production host, other
Project, release or merge effects.

## P4b source checkpoint — product Schema 9 and scoped upgrade continuity

P4b.1–2: activate the registered product UNKNOWN Schema 9 declaration and
the distinct scoped-v2-schema9-unknown-forward-v1 lineage. Accept exact
published v8 lineage with absent historical manifest state_schema or
explicit 8. The target manifest must explicitly record v9. The ordinary
startup reader still refuses a mismatched schema; only the reviewed
existing-file coordinator can apply the registered edge. Preserve all
historical table/sequence bytes logically, credentials and replay;
new adjunct tables start empty. A private Box Labels demo sharing the
number 9 is not a product endpoint.

P4b.3–4: keep the existing exact native Project evolution, source-version
snapshot and network-audit readers, ownership and topology checks.
Review a complete bounded disjoint set of pinned contained local
UNKNOWN originals, including durable missing-ACK lineage, not a generic
UNKNOWN exception. Bind each native digest and, for a cross-schema
review only, its original ledger seal. The worker independently
rederives the full same-project set, rejects incomplete/forged seals,
dependencies, foreign/live/shared work, and checks the full sealed
logical preservation witness before and after the atomic transaction.
The original UNKNOWN and its protection remain. Same-schema retained
Create/Update routes remain separately supported; they are not
automatically admitted across schema change. A never-published
experimental v8 typed local closure has no v9 private witness and
must refuse before the migration fence; do not silently re-lock or
manufacture historical evidence.

P4b.5: existing DRAINING/SEALED/MIGRATING/ACTIVATING/STARTING/COMPLETE
receipt, exclusive locks, exact candidate and irreversible boundary
are retained. The same typed seal set is independently rechecked at
both migration endpoints; a committed target is observed without a
second dispatch. No generic downgrade or rollback after MIGRATING.

P4b.6: align candidate smoke, wrapper schema/receipt validation,
ordinary installed checks and the guarded hosted matrix. Test published
1.0.0/1.1.0/1.2.0/1.3.2 -> actual product v9, with the v1.3.2
real coordinator cut/resume and subsequent v9 -> v9 upgrade; fresh-v9
is its own independent lane. The historical private demo remains an
isolated source example; its former installed lane is replaced by
the actual product cut, not a duplicate build of the example. The
earlier Draft deferral policy was superseded by normal applicable CI in 7909736; do not claim a hosted matrix result from source checks. Record exact native evidence below.

## Implementation sequence and exit criteria

| Phase | Work / exit criteria |
| --- | --- |
| P0.0 | Clarify owner acceptance, distinguish outcome certainty from restored operability, freeze starting source and identify proof boundaries. |
| P0.1 | Inventory operation actions, claims, UNKNOWN writers, restart/reconcile and scope barriers against committed implementation, including native/Root journal families. Record gaps rather than claim coverage from a grep. |
| P0.2 | Trace actual recovery and maintenance routes end to end: MCP/CLI, automatic, install/repair, upgrade, uninstall, scripts and BOB/tool navigation. Identify circular dependencies, unsupported leaves, mismatched diagnostics and available alternatives. |
| P0.3 | Exercise representative baseline defects and existing positive/refusal controls in an owned lab; prioritize actionable implementation and final acceptance. Record fixture versus installed evidence separately, and carry remaining real-native reproductions into their owning implementation phases/P6. |
| P1 (design complete) | Common scope, conflict and readiness proof. Review typed intents, claims, DB transactions, native IDs, lifecycle/GC/fence and dependent children. Consolidate repeated classification where justified. Tests for independent/same-target, multiple originals, live/new work, malformed/incomplete evidence, foreign state, review drift and restart. |
| P2 | Operation lifecycle and recovery core: dispatch/receipt/verification cuts, startup, automatic fair reconciliation, resource admission and explicit settlement/retention. Correct actual global-blocking defects across ordinary operations. Preserve exact replay, no-effect refusal, cancellation, original history and claim semantics. Audit the existing #283 isolated Delete proof and all related Root/native checks. |
| P3 | MCP and CLI Recover/Doctor: map supported leaves and privileges, unify proof/result/next-action semantics, original-vs-attempt identity, inspection, plan/apply/resume, idempotency, authorization and offline routes. Fix misleading errors, missing navigation, incompatible fields or inconsistent readiness. Regenerate catalog/schema/help as required, retain compatible public contract or document justified migration. |
| P4a | Install and repair: partial stage/activation, service/runtime and Project policy repair, native migration and independent local UNKNOWN. Demonstrate preserved originals, exact installation identity and no replacement initialization over missing state. |
| P4b | Upgrade including native Project and schema evolution: same-schema and supported older released baselines, multiple retained originals and mixed effects, real stop/resume/rollback boundaries. Prove history/claims/IDs survive migration and fresh evidence is required for any release. Retain existing version/receipt policy; no generic downgrade support implied. |
| P4c | Uninstall, drain, offline retirement, archive and purge: complete scope and exact owned effects, support safe independent progress while retaining unresolved originals and required protection. Test local/shared conflicts, pending/reviewed historical states, interruption and resume. Keep destructive approval separate and verify original archive before removing authority. |
| P5 | Shell/Python wrappers, BOB and tooling: align structured diagnostics and exit/receipt truth, candidate identity, plan/apply/status/resume/verify and recovery routing; eliminate duplicate parsers/rules or manual relay where evidence permits. Agent can complete the supported authorized workflow through tools without a human copying IDs/digests, invoking shell, or transferring files. Preserve explicit product review and authorization; no secret disclosure or automatic approval of unrelated effects. |
| P6 | Actual installed integrated matrix and fault recovery: reproduce in isolated owned Box with real controller, SQLite and native Incus, compare original and unaffected resources, assert exact final poststate, verify repeated same-key and interrupted recovery. Source fixtures and actual native scenarios have distinct evidence; neither substitutes for the other. |
| P7 | Cross-layer final review, docs/README, current Doctor/Recover and install/uninstall/upgrade guides, applicable MCP catalog/schema, BOB/BDH and canonical Skills. Retire outdated duplicated advice only after verified replacement. Batch coherent local changes, inspect original CI Job/Step failures before submission, and run normal applicable CI on Draft and Ready commits; final exact-head/base full applicable CI and installed acceptance, without re-running solely to mark Ready. No merge or formal publication until separately authorized. |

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

### P4b installed and published-source acceptance checkpoint (2026-12-11)

Exact installed candidate source: `d91539c4e3f6d5017b9a6dec54a926acc9dea259`,
tree `63bba0300a8d0256c62f6346ef12b5a7b163f4c9`. Local amd64 RC1 and RC2
candidate SHA256: `1d30cee585522da360301e8617b3c34688292a46e336da364384e36e00abe714`
and `f38bce402d589378ed782e86225524b00887a01628a9204ad6da5709f8bf1da3`.
No release was published. Real candidate SQLite smoke and build:
`d77f89f36847624368f51612a5153cff`, guest exit zero.

- Real v1.3.2 install in owned disposable L0 Box
  `6459bd3f-41c5-4ab6-9c63-6491a4d93f0d` with Incus 7.7:
  `d71c47e9b85c52426f59d177527b4b20`. Three pinned stopped owned Boxes
  created via MCP (`5342d6f319493359380a92480ab21117`); two deliberately
  simulated missing-ACK UNKNOWN originals seeded by State API while the
  controller was stopped under its exclusive serve lock
  (`fc3a56b77854de1b867ae4c544d0e7e3`). Original IDs
  `214d76c59d0573585ee6a887ad6d72b7` and
  `ed7681f64870fbbfb081ad35d6cdff23`. These are simulated ledger
  uncertainty, not genuine lost native dispatch.
- Real reviewed v8 -> v9 coordinator interruption at durable MIGRATING,
  wrapper status and Resume, then independent MCP Box update and real v9
  -> v9 upgrade/replay: `aaccd46c601fe017b8800b8be90fda17`, guest exit
  zero. Review `75fd8e7fedfeeec9d4d6b188b4b8e20be79a15d33f7b5b7f659b67f09b8a08fc`
  and `7c39320e1478c64a44fba3140de5d37e9e3b67a9545228b1459a57d1190e1b37`.
  Same inode, all 25 historical tables and SQLite sequence witness,
  exact original rows/claims/events/audit, owned native identity,
  Project config and state retained across both transitions.
  New adjunct tables initially empty. Original legacy provenance explicit;
  same-Box requests refuse with their exact original ID. Independent
  update `4e8bb4a069a4c20e60a787910371aaaf` succeeds and replays without
  another effect. Final RC2 active; evidence retained in lab.
- Real released v1.2.0 install in independent owned L0 Box
  `bb2b4235-e2f0-4c20-8c3a-182da7e27cdd`: verified original binary/wrapper,
  signed distribution Incus 7.7 bootstrap
  (`950e169f5f26a63cc2c9920d0b6cb1a8`), fresh install
  (`72ee82584b5c1e4286d1af14b6973268`). Source Project had no Boxes.
  Upgrade review first refused missing zstd; installed the distribution
  package and repeated exact review
  (`6982616b00bcf4e03c11ed9bff87c024`). Wrapper real upgrade
  (`444b85f0dc64aee624466919d3dcf29d`, exit zero) changed exactly
  backups.compression_algorithm and images.compression_algorithm to zstd,
  restricted.containers.interception to allow, without other Project
  changes; SQLite inode/integrity/FKs verified, actual schema 9, three
  services active. Review
  `2af31338b6e23d3d6fa93431d0c13fcd643f8bb201c9b92abacac49912f8bd3f`.
- Published-binary private-ledger matrix (not a full installed matrix):
  `a89ffa6bcac3b743c1cfad5113c07887`, exit zero. Independently verified
  SHA/commit/lineage of each actual release 1.0.0, 1.1.0, 1.2.0, 1.3.2;
  each initialized its own v8 SQLite file; ordinary v9 opener refused
  without mutation, exact product migration and repeat passed, old binary
  refused v9 without effect, inode, actor, original receipt and replay
  preserved. New opt-in product Go test, distinct from private demo.
- Broad initial Go/Python run `807f1934da36be8d4454ff2afb81889d` failed
  on obsolete single UNKNOWN event/legacy uncorroborated release fixtures,
  legacy provenance assumptions, and two Python schema-8 witness checks;
  MCP catalog 37 tools passed. Follow-up adjusts tests to use the actual
  challenge/release writer and validate provenance separately, keeps the
  original compatibility event ordering, aligns both installed witness
  consumers with active schema 9, and corrects the known schema-8 refusal
  advice to preserve the original and use reviewed upgrade rather than
  fresh reset. All targeted failed-case reruns passed
  (`b48a990ba0e5277b933e66c50057c99d`, guest exit zero).
- Full installed 1.0.0/1.1.0 and fresh-v9 hosted lanes remain to be
  executed; private ledger proof is not native installation proof.
  P6 real fault/maintenance integration and P7 final Ready exact-head
  CI are still required. No production host mutation, merge, downgrade,
  or publication. Retain both native lab originals.

### P4b.6 local acceptance complete (2026-12-11)

Supersedes the open local lanes in the preceding checkpoint. Actual
released binary and wrapper SHA/commit were verified before each source
installation. All five planned local lanes now have actual installed
upgrade evidence; hosted Ready execution and P6/P7 remain distinct.

| Source | Exact owned outer lab | Original install operation | Actual upgrade operation (guest exit 0) |
| --- | --- | --- | --- |
| 1.0.0 | `684623b1-eb18-4927-8088-98793ece9ab5` | `074e26867820bd576c5ab5b7fd738a58` | `ee50ce1acec731d1246bb77bd096c706` |
| 1.1.0 | `4d0f5016-b06a-4cce-a15d-e39abadad737` | `970c9ab635ee3c508edc15805a6d3765` | `e038048231ab55f4a3e46e114f4304f8` |
| 1.2.0 | `bb2b4235-e2f0-4c20-8c3a-182da7e27cdd` | `72ee82584b5c1e4286d1af14b6973268` | `444b85f0dc64aee624466919d3dcf29d` |
| 1.3.2 | `6459bd3f-41c5-4ab6-9c63-6491a4d93f0d` | `d71c47e9b85c52426f59d177527b4b20` | `aaccd46c601fe017b8800b8be90fda17` |
| fresh-v9 | `9fd4d0c0-0da4-4cb8-9d1d-55d3f091239c` | `97be945a36ff81f0805c32ff102ccb71` | `5226c0fb8c187a1e6d33494c93956c8b` |

1.0.0 and 1.1.0: actual signed distribution Incus bootstrap and
released install, authenticated MCP Create/Ready/Exec of one running Box
each, real reviewed wrapper upgrade, exact four Project changes
(backups/images compression zstd, interception allow, GPU allow), unchanged
other configuration, ledger inode, Box UUID, native PID and original
receipt identity; same actor, same-key Create replay, prior Exec output
and a fresh read of the persisted guest file all verified. SQLite
integrity/FK check and initially empty UNKNOWN adjunct tables passed.
The source 1.0.0 Box `f3e694e4-3196-4fd0-9a1b-873d55b4e9dd` retained
Create `395b82e2e03608719186ca48f45f0594`, review
`38c0192ef47b367a91e835bc943d9adea461d88986eb4b37914807b957d24797`.
The source 1.1.0 Box `73b18cd7-b7fd-4e93-afd9-a0e4afc5a57d` retained
Create `11563e746ef8f1f3959afc355cfba41b`, review
`1f4f1d071ee50d0c9e4dcb828dcd691191c9c03e1910cab2302787e5b7852135`.

Fresh-v9: real RC1 clean installation, independent workload Create/Ready/
Exec, reviewed RC1 -> RC2 without schema route or Project delta, same
running Box `a7faf57b-683a-4240-95ff-cac32c85a23a`, Create
`24ad7c82fde50bf17e38f4dae46b388c`, review
`09bda19163b80cc1033855ff03eaca5a940353b984ba67fc82ac6d8ac418347d`.
Same PID/UUID/inode/actor/receipt/replay and original output plus fresh
file read; SQLite integrity and FK checks passed. Actual installed
candidate remains `d91539c4e3f6d5017b9a6dec54a926acc9dea259`, not the
later test/diagnostic-message follow-up. The 1.2.0 native lane had an
empty Project; its real migration, config evolution and service/inode
proof do not claim a running guest witness. Running workload continuity
is independently demonstrated on 1.0.0/1.1.0/fresh-v9; retained UNKNOWN
and real coordinator cut/resume on 1.3.2. Do not conflate local nested
acceptance with hosted VM jobs or claim a genuine lost native dispatch
from seeded UNKNOWN originals. No hosted guards were bypassed.

Source follow-up: previous combined regression
`6a07ecf8d5aa82601731dd70eb95cb29` ran all 1,400 Python tests PASS.
Go reported one obsolete rebuild-notice assertion and a large live
snapshot test with actual 93,165,568-byte DB+WAL exceeding the measured
resource budget; catalog invocation used an obsolete nonexistent path.
Updated the assertion to require preserved ledger/reviewed upgrade
advice; use a resource-aware large snapshot test precondition and verify
source equality if a measured insufficient-budget refusal occurs.
Neither product admission nor capture bounds changed. Increased only
the disposable source lab memory from 2 GiB to 4 GiB
(`974adeb79bb2ec1385d19aedf0d7ccb6`), targeted tests passed with no
skip and actual catalog check passed
(`ecaa1f4fedb7b94d3f9ffdbf64800fd6`). Final seven-package regression
including the four published-binary fixtures and the correct MCP catalog
check (37 tools) all PASS, guest exit zero
(`3aaa6bd4a3a261eb33904fafda492f52`), same exact source tree before
and after `73ce89b03d5d2659e1e9ef8e261f91936334a3fe`. Python sources
are unchanged from the preceding successful 1,400-test run.
Prior GitHub run 48903087315 on `a39f4e2` independently built and
smoked both amd64 and arm64; both Go jobs failed the now-corrected
old-schema assertion. Draft source feedback final verdict intentionally
deferred. Schema hosted run 48903087320 had only impact-scope completed,
native lanes skipped; retain final applicable Ready exact-head CI.

P4b.1–P4b.6 development and representative local installed acceptance
complete. Proceed to P4c only within the owner's requested scope.
P6 actual fault/maintenance integration and P7 exact-head full CI,
including hosted native matrix, remain open; no merge or publication.
Retain the isolated labs and original evidence.

### P4b-D — explicit reverse schema compatibility (owner extension)

The owner requested an actual schema9 -> published 1.4.0/schema8 downgrade
in addition to the completed forward matrix. The exact published amd64
reader (commit 47f383dc0ad5bd5759fca607fd9d19a06ab4d146) was acquired
and probed in the isolated fresh-v9 native lab. Original planning with
the old binary refused the installed executable identity; planning with
the existing v9 binary refused the inactive target schema (operation
`da0d0997b516bc1ab9d337131e68851f`, guest exit zero for the diagnostic
script, both plan attempts exit 1). No downgrade was performed then.

The reverse edge is explicit and conservative. Frozen v8 tables and
historical rows remain unchanged; only empty v9 UNKNOWN adjuncts can be
removed. Typed incident/closure history or unrepresentable legacy
release evidence refuses before migration, with a second transactional
check under the maintenance fence. Never drop nonempty provenance to
make an old reader start. The exact published 1.4.0 amd64/arm64 reader
identity is the initial compatibility adapter, not blanket support for
all older releases. A new source coordinator owns the reverse migration
and is retained through the cold activation handoff; the old target
cannot be expected to interpret the new review. Explicit --downgrade
intent, immutable source and target, exact review, source/target schema
fingerprints, existing fence and native/ledger continuity all remain
required. No native Project policy downgrade is implied.

Takeover from the original uncommitted work in
`/tmp/pr287-downgrade.UxSvCK/src`, base `a37691b`: corrected the
obsolete frozen-registry expectation and added wrapper tests for exact
reader identity, explicit intent, source-coordinator dispatch and
resume. Targeted Go state/install/CLI command PASS (no matching CLI
tests), operation `0f503d799905c6150499c06d74a121d6`, guest exit 0;
four wrapper-generation tests also PASS. Guided installer regression
PASS (35 tests), operation `24714850df8b9b7aeb6f688f5b9737dc`,
guest exit 0. These are source tests, not actual installed reverse
acceptance. Still required: build exact candidate, reviewed native
downgrade with the published target, original running Box and history
continuity, service and authenticated MCP readiness, interruption/resume
and final documentation. Do not certify or publish before acceptance.

#### P4b-D installed acceptance — completed

Exact reviewed reverse activation with the unmodified published v1.4.0
amd64 binary (SHA256
`d3934380b50f9f64916730963120ff023cedc32361961f691add700e0f0cf504`)
passed in owned nested lab `9fd4d0c0-0da4-4cb8-9d1d-55d3f091239c`.
Initial native refusal found a CLI registration omission, corrected in
`cee0d5d`; registration regression `4296621c9b418f1e87651d713f440610`
exit 0. These local candidate version strings are not publications.

| Actual installed lane | Source commit | Operation (guest exit 0) |
| --- | --- | --- |
| Schema 9 -> published v1.4.0/8 | `cee0d5d` | `5760f2147efce50ab47db81d9e78c835` |
| v1.4.0/8 -> 9 -> 8, actual coordinator SIGKILL at MIGRATING and exact Resume | `cee0d5d` | `e2dd641d4d7b114726ea94ea95a475b2` |
| 9 -> 8, actual SIGKILL after atomic cold COMPLETE handoff / fence release and exact startup Resume | `99655b9` | `9c57b3328011133faf3f0aec26a2a495` |

In each reverse lane: read-only plan, all 25 historical tables including
sequence, ledger inode/device, SQLite integrity and FK checks, exact
Project config, original live workload UUID
`a7faf57b-683a-4240-95ff-cac32c85a23a` and PID 4328, original Create
`24ad7c82fde50bf17e38f4dae46b388c`, receipt identity, original Exec
output, same actor/token and same-key Exec replay, fresh authenticated
Exec, Doctor and all three services passed. No guest restart or native
Project policy change. Test-only v1.4.1-rc.3 forward upgrade from the
published v8 installation also passed before its fault cut (operation
`6f5d375fb781a531b5d8ff3e5feb5a99` exit 1 overall solely because the
next test credential file was too permissive; corrected private mode
and executed the separate passing post-fence lane above).

A v9-aware fence cannot remain visible to the unmodified v8 reader.
The corrected handoff atomically moves the verified cold COMPLETE
receipt to a separate Root-owned historical record; retain the exact
source coordinator through verified old-reader startup. With source
coordinator present, post-release status reports
RESUME_DOWNGRADE_TARGET_STARTUP and Resume completes startup without
replaying the migration or reusing the cold witness for new work.
After successful startup, remove only the verified retained source;
the historical record is no longer an active admission fence. Final
handoff receipt review `b9d84d38526f927a19b5bbab493a7d1b99a636f4a7884d698cc8a60c238edfbe`
remained byte-equivalent in decoded content after Resume. Candidate
`99655b9daa889fc90420dde499c3cf71a2f9223c`, tree
`4b1a8b6a013ca0b91c25d73aaf94159d70fa43fd`; Go focused and 36
guided Python tests passed (operations
`86ae8d288b9cfe272f062ef14f66b411`,
`4ef5bf9ca9c42504032e16ffb01d6917`, exit 0). Lab scripts, original
receipts and logs retained under /tmp/pr287-downgrade-takeover in the
native lab (credential files remain private).

This is actual installed amd64 acceptance of the requested clean-compatible
reverse edge, not a universal downgrade guarantee. Nonempty unrepresentable
v9 UNKNOWN history remains a tested source-level refusal, not an installed
fault-injection lane. The arm64 adapter is identity-bound; actual installed
arm64 reverse acceptance and complete hosted Ready CI are not asserted.
P4b-D local native acceptance complete. P4c, P5, P6 and P7 remain separate;
keep Draft, no merge, release or production host change.

## P4c checkpoint — Schema 9 retirement and reviewed local history

Rechecked reverse-migration combined regression
`ee52839d18d2c40f8a9e0f64438120d0`: state/install/CLI and 36+4 Python
tests all exit zero. Prior draft Quality Gate 48914344406 fails only
the intentional Draft-not-final-acceptance step; both architecture
builds passed. Final Ready CI remains P7.

P4c.1 audit: the uninstaller's private SQLite inspection and drain
gate still excluded product schema 9. Maintenance/Root retirement
recognized only the older reviewed Update release, not the new typed
local closure. The exceptional offline route required a recorded ACK
even for independently contained missing-ACK originals.

P4c.2 implementation: accept exact product v9 on the scoped route
(the installed Go observer remains the full schema/ownership authority);
bind typed incident/closure rows to the independent Python observation.
Add a retirement-specific history witness for the authoritative v9
closure predicate, exact typed intent and claim, original/recovery
identity, review/audit/provenance and current pinned or subsequently
verified deleted owner. A closed outcome remains UNKNOWN. Normal
Drain and final Root retirement retain this history, including across
exact subsequent Delete; missing/corrupt closure evidence still blocks.
Preserve synthetic admission's separate salted digest, recording its
fixture review digest in the original event chain for independent
later verification. This does not enable a runtime injection adapter.

P4c.3 exceptional offline review accepts an exact mixture of supported
closed history and independently contained retained missing-ACK
originals on distinct owned pinned Boxes in schema 9. Missing ACK
is not a result or authority: use the same strict local scope/event
and dependency proof as forward maintenance, require full native
stopped/idle inventory and separate destructive archive approval.
A broken prior release cannot be reclassified as an unreviewed
original. Ordinary Drain remains blocked by unresolved originals.
An active reverse handoff source coordinator blocks uninstall even
after the old-reader fence has been released; do not erase historical
handoff evidence through an unrelated cleanup.

Source verification: initial scoped drain (16) and uninstaller (86)
PASS; the new synthetic fixture exposed the missing salted intent
witness. Corrected and reran focused Go closure/retirement/offline
and provenance tests, 17 drain + 87 uninstall + 8 offline Python
tests, operation `34f7f1fef6843945e0131fa53bb4e8ed`, exit zero.
Expanded Go mixed retained/closed, missing dispatch, shared intent,
foreign claim, broken closure and exact Delete lineage tests PASS
`57ebe16d1d66a30484fed99969ada493`, exit zero. These are source
fixtures; actual installed normal Drain, exceptional offline archive,
and separately reviewed purge remain required. No merge or release.

### P4c installed checkpoint — normal and exceptional retirement

Owner accepts representative installed Box-in-Box native tests as P4
acceptance; no additional physical-host lane is required. Exact candidate
`e63a01ccb8c473c2220d37d61688e4630eedba55` (tree
`63fd17551c6c2202765e5d4ab6efd1fa1fd4d89d`, test-only version
1.4.1-rc.4, amd64, SHA256
`3ad589f29e2a13f14ba47d6cd1a0975d7643864698c71e233dbc16aa244d9d28`).
Build/verified wrapper package `348abc4e09ef0f1466f1b488aaa87b50` exit 0.
Both same-schema upgrades completed with verified local Doctor and
installed identity; outer scripts exited 1 only because their trailing
test used the unsupported `version` subcommand. Independent build-info,
three active services and native scope verified in
`d4809e4baac14eecce5ac2843bd53aa2` and
`9afcf5f1cc2931c8bd6bd36bbf75baf3`, both exit 0.

- Actual reviewed normal Drain of a running owned Box, Stop/Delete,
  archive and full retirement on `684623b1-eb18-4927-8088-98793ece9ab5`:
  `db58be55a4a70bb9933280df5b661e97`, guest exit 0. Archive
  `/var/lib/boxweave-retired/retired-rl5iqlw0` preserves original and
  fresh Stop/Delete operations and Exec outputs; no owned Box remains,
  controller binary absent, Incus active. Read-only archive verification
  and separately reviewed Purge plan `5161d0c4feb3856b84f5409da0a0b6fc`,
  exit 0. Schema 9 integrity/FKs PASS. Purge plan ready (41 files,
  8 directories), exact review
  `b2b441e8a0777f48b114c42fc25679e701059bd349041be4e88262fd7a3245ff`.
  Actual irreversible Purge was not submitted: the tool safety check
  blocked automatic terminal approval. Preserve the archive; do not
  bypass the terminal requirement. No deletion is asserted.
- Mixed missing-ACK fixtures from P4b (simulated lost ACK, not actual
  native dispatch loss) in `6459bd3f-41c5-4ab6-9c63-6491a4d93f0d`:
  real exact Root-local reviewed closure of original
  `214d76c59d0573585ee6a887ad6d72b7`, linked recovery
  `9bcf85c43ff8a9bb7db4644903a5f46c`, while
  `ed7681f64870fbbfb081ad35d6cdff23` retains protection. Both remain
  UNKNOWN without invented ACK. Normal Drain correctly refuses only
  the retained original. Stopped exceptional offline plan accepts
  the complete mixed scope (three stopped owned instances). Operation
  `f81f8cafb57cea4481127f215ef24d13`, guest exit 0.
- Initial archive preimage script failed on a WITHOUT ROWID table
  before any retirement effect (`04b72d7d18bc1e66fab72dcbc4aa807b`).
  Corrected canonical row comparison and fresh exact review
  `bfdc64f4d3be58719fbe6dfab2cf68ae`, exit 0; actual offline full
  retirement `b9adb57d1a97296735269f7dd8cdd584`, exit 0, outcome
  COMPLETE, no business replay or original outcome changes, Incus
  active, native Project empty. Original archive retained at
  `/var/lib/boxweave-retired/retired-t2qgftkv`.
- Independent archive-copy verification
  `d9330f7bba1d17f2b86a4a14b7469fd7`, exit 0: Schema 9 integrity
  and FKs pass, all 3 original/recovery operation rows, 10 events,
  2 claims, 2 recovery audits, 0 incident rows (legacy originals),
  1 typed closure row equal to preimage. No fictional Stop/Start
  results were added. Installed binary absent; native scope empty;
  archived source and root evidence retained.

Combined relevant regression `e6d75ca724298d54f51a9b50faae2eba`
was submitted, terminal result not yet checked at this checkpoint.
Additional normal Drain of closed UNKNOWN history and interruption/
resume evidence remain separate from these passed lanes. Purge plan
and source test evidence are not a claim of actual erase. No production
host change, merge, or release.

### P4c / P5 continuation — normal CI and BOB reviewed transport

Owner directs ordinary CI for code submissions, including Draft PRs.
`7909736` removes Draft-only source/native deferral and intentional
required-check failure; real applicable source and native tests run.
Documentation/release scope exclusions remain. 74 focused Python tests
and YAML checks (36 files) passed, original operation
`a6f4174fa226dea67e89e22adf572f45`, exit zero. Earlier Draft failures
remain historical, not new acceptance.

P4c full relevant source regression on `e63a01c`:
`e6d75ca724298d54f51a9b50faae2eba` Go state/install/CLI and
17+8+87 Python tests all PASS; outer command exited 2 only on the
trailing nonexistent test-file glob. Third isolated lab
`4d0f5016-b06a-4cce-a15d-e39abadad737` exact reviewed upgrade to
`e63a01c` succeeded, preserving native/runtime witnesses and all
three active services (`22c4e9ed030310562da31abf942dfded`, exit 0).
No additional closed-history fixture was admitted: original local
acceptance credential returned HTTP 401 and the tool safety check
blocked creating a replacement credential. Preserve the lab. No
authentication bypass, no claim of actual closed-history Drain or
Purge. Source interruption/resume evidence remains distinct.

P5 first transport checkpoints:
- `a7fcb0d` adds the exact local closure leaf to the existing BOB
  reviewed recovery transport. Explicit approval and exact stdin plan
  remain required. LOCAL_CLAIM_CLOSED, UNKNOWN and REVIEWED_RELEASED
  are checked together, with separate successful recovery identity;
  other disposition/state combinations and native replay refuse.
  Independent original and activity observation still required.
- `bd1b2e5` extends existing retirement transport to the online
  normal Drain route. Reuse native exact effect enumeration, bind
  original plan/host/binary/snapshot, and verify final empty-retirement
  handoff using the private archived original Drain receipt and
  review. The two review hashes can legitimately differ. No generic
  offline/destructive approval change. All 64 BOB tests passed
  (`ac7b0a1e815ef492ad93895d91ec3bfd`, guest exit zero).
- Read-only replay of the actual installed normal Drain plan and
  archived handoff in the retired 1.0.0-origin lab passed with
  exact `bd1b2e5` source (`5ce617d67982402f2a9ae0f0e990211f`,
  exit zero). This is real recorded receipt validation, not a new
  BOB-driven native retirement or live proof.

Next P5: structured Doctor issue navigation, authorized disposable
fixture enrollment/injection adapter, recovery/maintenance continuation
and remaining upgrade/retirement routes and independent postchecks.
P4c and P5 are not yet signed off. Full current-head CI and integrated
native P6/P7 remain open. No production changes, merge, or release.

### P4/P5 — hosted regression correction and Doctor navigation

Owner requests inspection of existing CI failures before each new source
submission. A cancelled enclosing run can contain an original failed Job;
inspect Job/Step conclusions as well as the workflow result and preserve
original run IDs before superseding the head.

Original run 48919153219 / job 150453911385 had a real
scoped-pr211-local assertion failure despite cancellation. Current run
48920127954 on 81af407 reproduced it. Seven observed failing native lanes
(pr211-local, pr211-mcp, pr211-automatic, update-ack-receipt,
update-transport and update-ack-wal before/after) assumed a single UNKNOWN
event or a single restart suffix. Schema 9 deliberately stores a
provenance marker and the original compatibility event. Update the
independent installed assertions to check the exact SYSTEM incident
row, recomputed provenance digest, event order, timestamp and original
reason. Preserve the pre-restart prefix and no-replay assertions.
Also audit related S2/S5 shell crosschecks; legacy schema 8 retains its
own frozen expected counts. Do not weaken original event evidence or
claim hosted reruns passed before their results.

Separate nested S2.5 failure job 150457116477: inner fresh Activate
refused ACTIVATION_FRESH_LEDGER_SCOPE_UNVERIFIED. The original log
does not contain the underlying Stage review reason. Propagate
controlled Stage state/reason/next from the same independent read-only
preflight, with no relaxation of its fresh-ledger guard. This is a
diagnostic improvement, not a proven nested install fix. Reproduce and
resolve the exact underlying reason in P4 before signing off.

P5: the existing BOB lifecycle-plan recover-issue route can now resolve
an omitted issue ID from an explicitly selected original Operation
through current scoped Doctor. Require exact source/installed identity,
observed database, nontruncated active inventory, one retained UNKNOWN,
and one matching nonhistorical routed issue. Valid Doctor exit 1 can
carry diagnostics, not approval. Missing, foreign, closed or ambiguous
originals refuse; the native Recover review remains authoritative.
No auto-apply and no arbitrary first-issue selection.

Local evidence: operation 75c960ebd1ea493db48b61bb269ce558 exit zero
(159 PR191 tests including 10 WAL oracle tests, 65 BOB tests, 1
provenance test with negative controls); f305219305ce1df8c462b0aeaa0bd226
focused install/Stage tests exit zero. Source-only evidence. P4/P5
not signed off. No production effects or release.

### P5 continuation — independent MCP recovery observation

Exact source cfcf5ed hosted cohort: schema evolution 48921445212, Quality
Gate 48921445229, installed Forward 48921445256 PASS. In native
run 48921445349, S2.5 nested job 150461554616 and all seven previously
failing event-oracle lanes PASS. The earlier nested activation refusal
was not reproduced; its underlying Stage cause remains unconfirmed,
so do not claim the diagnostic change fixed a proven runtime cause.
New failing Stop ACK job 150461731932 uses the obsolete one-UNKNOWN
event sequence at pr191_scoped_stop_ack.py:53. Correct to the exact
two-event provenance + original reason chain using the independent
Schema 9 evidence helper, and retain existing operation identity,
native receipt absence, competing admission and claim assertions.
Negative controls cover deleted and damaged provenance.

P5 adds a separate read-only recovery-observe CLI route. Bind the
original review bytes, installed and source identity, dispatch intent
and successful durable local result; an expired review is only a
historical evidence input, not Apply authority. Observe the original and
the distinct recovery via operation_get and original Activity through
an already authorized loopback client. Check scope, exact operation
identity, linked recovery disposition and review, claim protection,
incident and audit agreement. Preserve independent private receipt
records and report native live and operability verification as false.
No mutation, token issuance, automatic approval or original replay.
Incomplete or disagreeing evidence fails closed.

Local operation 5901049a5c48282795d20c57466c3c59 exit zero:
68 BOB tests, 160 PR191 tests, Python syntax and diff checks PASS.
New observer tests use isolated file and MCP response fixtures; no
live authenticated observation claimed. P5 fixture-enrollment/injection
adapter and integrated continuation remain open; P4 closure-only Drain
and actual Purge evidence remain open as previously recorded.


## Current closeout sequence — supersedes the remaining task order (2026-12-11)

Baseline: PR #287 head 61eabf5, exact staged delivery confirmed.
P0/P1 design and P2/P3 implemented core are not to be reopened unless
a concrete regression or missing contract is demonstrated. Preserve
P4a installed repair/activation evidence, P4b published-source upgrade,
same-schema and exact published 1.4.0 reverse migration/resume evidence.
Prior local amd64 and hosted results retain their exact source and lane
identity; do not infer other architecture or current-head acceptance.
Owner accepts real inner Host inside an owned Box, without requiring a
separate physical Host. The earlier S2.5 failure did not reproduce; all
seven earlier event-oracle failures and S2.5 passed on cfcf5ed. Stop ACK
oracle correction and BOB independent recovery observation are on
61eabf5. Previous hosted native run 48921445349 failed only Stop ACK
job 150461731932. Current cohort at checkpoint: schema 48923457215
PASS; Quality Gate 48923457231, Forward 48923457322 and native
48923457294 running without observed failed Jobs/Steps. Do not infer
final completion.

Implement in order P5.1 -> P5.2 -> P5.3, then remaining P4
acceptance and P6/P7. Independent CI investigation may proceed at
any point. P4 labels below are closeout task IDs, not new meanings for
the original historical P4a/b/c phases.

| Closeout ID | Remaining work and objective exit |
| --- | --- |
| P4.1 | Real normal Drain on a disposable installed Box containing only reviewed closed UNKNOWN history; verify the exact original and closure evidence in archive, empty native scope, no original replay and unaffected Incus. Existing normal clean and mixed offline retirement are already evidenced; do not repeat without a reason. |
| P4.2 | Resume interrupted retirement and archive integrity, then independent Purge. Reuse existing source interruption/Purge negative tests, obtain missing native evidence under original approval boundary. Purge has an independently authorized terminal confirmation requirement; preserve original archive and mark actual execution blocked if that authority is unavailable. Never automate or circumvent a refused confirmation. |
| P5.1 | Design and implement trusted disposable fixture enrollment, exact Host/Project/store/Box incarnation and atomic Create identity, actor and permission binding, bounded explicit review and revalidation. Negative cases: ordinary existing workload, foreign fixture, mismatched/revoked actor, stale/drifted proof and unauthorized entrypoint; no effect. Start with private core identity checks; no production authority inferred from labels, names, caller digest or reason text. |
| P5.2 | Add distinct local CLI and trusted developer entrypoints, fixed source attribution, bounded reason and stable key. Use authorized fixture enrollment only, no remote injection tool. Existing core transactional admission creates a synthetic original and never dispatches native work. Prove replay, changed key payload conflict, protection and persistence; verify production/default paths cannot mint a permit. |
| P5.3 | Complete supported BOB workflow from authorized fixture setup through injection, scoped Doctor, native reviewed Recover, independent MCP observation and new-work witness. Reuse existing reviewed lifecycle and recovery-observe adapters; add missing resume/retirement/downgrade navigation only where required, not generic execution. No human shell relay or secret copying for supported already-authorized work; independent approval remains independent. |
| P6.1 | Installed integration matrix: synthetic CLI/DEV_TOOLS and genuine controlled native cuts, exact original/claim/provenance retained, independent Box works and conflicting Box refuses, both MCP reconcile and local reviewed closure, shared/unknown evidence refuses. Run applicable maintenance consumers on the same valid evidence where possible. |
| P6.2 | Restart and interruption/resume, same-key/revoked actor/expired plan/drift, independent actual new work after recovery. Compare original history and native poststate; retain exact current candidate identity and label source fixtures separately. Reuse previous native upgrade/downgrade and retirement evidence, rerun only changed or unproved assertions. |
| P7.1 | Reconcile public docs/README, CLI help, MCP schemas/catalog, BDH and canonical Skills to implemented behavior. Review scope/authorization, upgrade/downgrade data preservation and any remaining actual blockers. No unsupported promises. |
| P7.2 | Exact-head/base final full applicable CI and integrated acceptance; inspect all Job/Step results, including cancelled cohorts, retain original evidence, report genuine unavailable approvals/lanes separately. Merge/publication only on separate owner direction. |

Lab strategy: preserve existing archived native evidence; prefer a new
independently authorized disposable fixture for P5/P6 and its subsequent
P4.1 closeout. Earlier lab token returned 401 and replacement credential
creation was refused by the tool safety check; do not bypass that refusal
or assume an old token works. Source tests are independent of this
blocker. If no authorized fixture access exists, record the precise
missing lane and continue unrelated source/document work.

### P5.1a — private enrollment identity prerequisite

The current private unknownFixturePermit is only constructed by source
fixtures; no runtime adapter is enabled. Strengthen its binding to the
exact successful original Create ID, actor and token, store and resource.
Require fresh atomic original Create lineage (not a recovered or
unproved Create), verify the existing full pinned lifecycle lineage
and address fence claims inside the same admission transaction. Require
the same enrolled actor/token for this first scoped design; new
credential enrollment is not implicit. Existing active-credential
checks and exact idempotent replay remain unchanged. A private permit
still does not establish disposable authorization by itself; P5.1b
must implement trusted enrollment and independent scope review before
any installed CLI/DEV_TOOLS entrypoint can mint it.

Focused source tests on the staged worktree:
operation e7d57626138ae51f7ba95a8359a5481f, guest exit 0.
TestP51UnknownFixtureCreateLineage (9 cases), TestUnknownV9 and
TestReviewedLocalRetirementHistoryV9 PASS. Negative controls include
wrong Create, actor/token, store, missing Create event/claim/receipt
and foreign fence. No installed injection, native mutation or
acceptance is claimed. P5.1a complete at source level, P5.1b remains
the next task. P4.1/P4.2 remain open.

Prepublication CI recheck on 61eabf5: Quality Gate and Forward also
PASS; native job 150468276371 in run 48923457294 passed the corrected
Stop ACK event and restart/no-replay assertions, then failed at
pr191_p2_offline.py:288 because the old test required unconditional
refusal of missing-ACK offline retirement. P4c now permits only an
exact contained, stopped, owned local original in this exceptional
archive-first path. Update the installed oracle and its required
sentinels: normal online Drain still refuses the retained UNKNOWN;
read-only exceptional offline review must bind the exact original,
retained claim, absent receipt, unchanged state and exact native Box,
with no audit/fence/archive created or native/ledger changes. Keep
the existing foreign/conflict negative lanes. No actual retirement or
Purge is performed by this plan-only test. Source regression
92c83cc3d896ee9fcc2979583d634582: 161 PR191 tests PASS, gate shell
syntax and whitespace checks PASS. Hosted rerun is still required.

### P5.1b–P5.3 source implementation checkpoint

- P5.1b: the separately tagged `boxweave_lab` build exposes a root-local
  enrollment review and apply. Enrollment requires an empty Schema 9
  installation with the existing verified maintenance identity, inactive
  controller, exact offline lock, active direct actor and no existing
  operations. The exclusive root-owned enrollment is volatile and expires
  after one hour. Subsequent reviews bind the original Create, project,
  Box incarnation, actor, exact ledger digest and installed identity.
  All fixture Boxes must be stopped and independently observed; at most
  three fresh fixture Boxes, no ordinary workloads or shared effects.
- P5.2: distinct `lab-unknown-inject` and `lab-unknown-developer` local
  routes assign USER_CLI and DEV_TOOLS respectively. The initial bounded
  contract covers box_start, box_stop and box_restart. A two-minute
  review, explicit approval, stable key and bounded reason are required.
  Fresh admission revalidates the reviewed ledger and identity in the
  restricted worker and transactional state path. The synthetic original
  retains its claim without dispatching native work or inventing an ACK.
  Exact replay returns the same original; changed reason/source conflicts.
  Revoked actors and stale, foreign or drifted scope are refused.
  Ordinary builds have no injection entrypoint or lab permit minting API;
  the marked lab build fails the ordinary exact release candidate check.
- P5.3: BOB typed receipt chaining adds enrollment plan/apply, fresh
  fixture creation, injection plan/apply, recovery review/apply and an
  independent post-recovery new-work witness. The existing lifecycle
  and recovery-observe implementations remain the recovery authority.
  The exact original injection receipt is required when applying its
  recovery plan. New work has a distinct stable key and must succeed
  natively; both before and after it the original UNKNOWN and its
  reviewed release must be independently confirmed. No automatic
  approval, native retry, arbitrary command or credential issuance.
  Controller stop/start remain separate authorized maintenance steps.

Source checkpoint: tagged Go race tests, focused default state,
installation and CLI tests, 73 BOB tests, 29 CI source-evidence tests,
format and diff checks passed (operation
`922c8b505a12ccdbfef428afca3d79f5`). Source tests are not a live
authenticated installed-lab acceptance. P6 must exercise the tagged
candidate and complete the actual recovery/new-work witness; P4's
remaining retirement evidence is unchanged. No broader generic
maintenance executor or production injection is introduced.

Pre-publication CI on cf8d7a2: quality, schema evolution and installed
Forward passed. S2 had 29 successful jobs, including the corrected Stop
ACK lane, and one S2.5 nested startup failure (run 48924708853, job
150472393121): STAGE_NATIVE_OPERATIONS_ACTIVE. Activation now performs
a bounded read-only re-observation only for this specific transient
condition, preserving all other refusals and refusing persistent active
native operations at timeout. Focused source tests pass; hosted rerun
is required.

### P4 closeout — reuse exact native retirement evidence

P4.2 installed acceptance is complete from existing authorized hosted
disposable lanes, not from a new deletion of the retained local archive.
The 93873f4 cohort (native run 48927298144) repeated both required
retirement lanes successfully:
- job 150481073684: PR182_SCOPED_INTERRUPTED_RESUMED,
  PR182_SCOPED_NATIVE_RESTORED, PR182_SCOPED_FOREIGN_UNCHANGED,
  PR182_SCOPED_COMPLETE, PR188_H2C_PURGE_INTERRUPTED_RESUMED and
  RC14_SCOPED_PURGE all PASS; actual PURGED receipt.
- job 150481073789: P2_R3_SCOPED_OFFLINE_PREFIX_RESUMED,
  ARCHIVED_UNKNOWN_UNCHANGED, NATIVE_RETIRED, PURGE,
  FOREIGN_UNCHANGED and POSTNATIVE_RESUMED all PASS;
  actual PURGED receipt and interrupted Purge PASS.

The earlier cf8d7a2 run 48924708853 jobs 150472582401 and 150472582394
independently passed the same native lanes. Existing local archives
remain untouched. These hosted lanes are separate from the local
terminal confirmation refusal; no attempt to bypass it was made.

P4.1: extend the exact hosted Stop ACK lane after both existing refusal
and read-only exceptional review assertions. Its independently observed
real missing-ACK original remains UNKNOWN. Start the exact normal
controller, select the exact original through scoped Doctor, apply only
the typed LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY review with existing
local approval and check the original and recovery independently through
the already-authorized MCP client. Require no native retry and unchanged
original identity, incident and event prefix. The ordinary online Drain
review must include only the one typed closed history and exact fresh
Stop/Delete effects; approve the original review and snapshot through the
existing native wrapper. Check the separate archive handoff receipt,
all original/recovery/event/claim/audit/incident/closure rows, SQLite
integrity and foreign keys, exact two additional successful operations,
retired Box identity, empty scope and unchanged Incus PID. Preserve the
new fixture archive; Purge is already evidenced independently.

No additional hosted runner lane or production injection path is added.
Required new markers: PR287_P4_TYPED_LOCAL_CLOSURE_NO_REPLAY,
PR287_P4_REVIEWED_CLOSED_HISTORY_DRAIN_COMPLETE,
PR287_P4_REVIEWED_CLOSED_HISTORY_ARCHIVE_EXACT and exact linked IDs.
Source regression 8fe83aaf0bb3855ab8abd2e566acf3b4: 163 PR191 and 73
BOB tests PASS; gate syntax and diff check PASS. Negative controls
exercise changed effect sets and tampered archived evidence. P4.1 is
implemented but awaits this new installed CI witness. Do not sign off
P4 as a whole on source tests. P5 source checkpoint and P6/P7 remaining
acceptance are unchanged.

### P4 sign-off and P6 entry (2026-12-11)

P4.1 installed witness is now complete. Exact source
81eb832e31d7ef212cec4b0f6863c80403d4bd43, hosted native run
48928551070 job 150485245602: both original retained-UNKNOWN refusal
and exceptional offline read-only review passed. All three PR287 P4
markers passed: typed local closure with no replay, normal Drain
complete, exact closed-history archive. Original
dc114f7fc8a3dd7f82540caca5fafe83, separate recovery
f1ce2d286a9afbf2ad8f3d5d9b6b2f30, Box
ad32537b-5d80-4dc5-a365-e55c761dfcab; fresh Drain Stop and Delete
29db1643f7dab4da6463bba6761f63cc and 9f7754d4ef5c877e86a5fdfcad083c70.
Together with the P4.2 exact installed witnesses, P4 is accepted.

P5 implementation and focused source evidence are complete; its live
tagged disposable installation and full receipt chain are P6 evidence.
Do not infer that source mocks exercised a real installed lab.

P6.1 genuine original baseline, same 81eb832 hosted cohort:
- 150485245444 PR211 local repair/discard, interrupted commit and new
  Create; 150485245416 MCP reviewed discard, reconnect, revoked actor
  offline takeover and fresh Create; 150485245404 automatic native
  recovery without Exec replay and independent discard/new Create: PASS.
- 150485245596 legacy generic release refusal with original retained:
  PASS.
- 150485245665 genuine Exec crash/restart, retained original and exactly
  one guest effect: PASS.
- 150485245602 genuine missing Stop ACK, restart without replay,
  typed local closure and independent authenticated observation: PASS.
These cover the existing real-fault paths, not synthetic entrypoints.
S2.5 nested startup job 150485071169 also passed on this source.

P6 real closed-history extension: on the exact same Stop ACK fixture,
after typed local closure and independent observation, run fresh Start,
Exec with a fixed non-sensitive output and Stop through the existing
authorized MCP client. Require distinct new operation IDs, native
receipts, running/stopped witnesses on the same incarnation, recorded
guest exit zero and exact stdout, no original/recovery/claim/audit/
incident/closure row changes, and independent original UNKNOWN +
REVIEWED_RELEASED observation. Continue the original exact Drain and
archive check with the added successful history. Required markers
PR287_P6_REAL_CLOSED_HISTORY_NEW_WORK and PR287_P6_REAL_NEW_WORK_ORIGINAL.
Source regression operation d84ae2811d80f79f50e0e884d315a4e4:
163 PR191 and 73 BOB tests PASS. The new hosted witness remains pending.

Next P6.1: exercise the separately tagged lab build on a fresh
disposable acceptance installation through its supported root-reviewed
enrollment, distinct USER_CLI and DEV_TOOLS routes, and BOB flow.
Keep the ordinary sealed/release candidate and genuine fault lanes
unchanged. Need exact source/binary identity, active authorized fixture
actor, explicit review, synthetic provenance, no dispatch, conflicting
admission refusal, independent Box work, closure and actual new work.
P6.2 still requires the remaining synthetic restart/replay, expired or
drifted review, revoked actor and post-recovery continuity witnesses.
No production or local archived workload changes.

### P6.1b / P6.1c / P6.2b — installed witness implementation

Predecessor d99c775 hosted cohort 48929895756 failed three jobs.
150489662374: real closure and fresh Start/Exec succeeded, then the
new test incorrectly requested the default base64 output and indexed
text. Explicit format=text matches the existing MCP contract and
retains exact stdout/exit checks; no product operation failure was
observed. 150489662477 and 150489662481: read-only download of the
Incus signing key timed out (curl 28) before native install; apply
bounded transient retry (two retries, 75s retry window, 35s each
transfer) in the shared N2, S25, schema and Forward preparation paths,
retaining existing key fingerprint checks and no package mutation retry.

Add one independent PR/development-only scoped-unknown-lab hosted lane
to the existing exact-head N2 matrix. Ordinary 29 release lanes and
prepared release checks remain unchanged. Build the separately marked
boxweave_lab candidate locally in that clean VM only, validate exact
build-info, install with the original reviewed install flow, and use
the N2 fixture's existing authorized direct actor. Never reuse the
ordinary sealed candidate as a lab build. This is a dedicated authorized
hosted test, not a workaround for the previously refused local credential
issuance or local Purge confirmation.

P6.1b: actual empty enrollment, three new stopped owned fixtures,
native USER_CLI and BOB DEV_TOOLS injection. Verify distinct exact
originals, actor/incarnation, bounded reason, source, retained claim,
absent native receipt, no dispatch events, independent Activity and
original reads; conflicting Start must return the exact UNKNOWN_BLOCKER
and the independent third Box must perform real Start/Stop.
P6.1c: use the actual BOB enrollment/fixture/injection/recovery receipt
adapters and explicit local review, then independent durable observation
and a new native Start. Also close and exercise the CLI original; preserve
all original/recovery/incident/closure rows. No automatic approval,
credential issuance or retry after uncertain effect.
P6.2b: use exact same-key replay and actual controller stop/start,
changed reason/source rejection, real intervening synthetic admission
to invalidate a review, real two-minute review expiry, and the original
disposable actor's explicit revocation after authenticated witnesses.
Check unchanged ledger/native evidence on refusals. Replay/drift/expiry
must be exercised before new business work because that work intentionally
ends the initial fixture-only admission contract. Revoke last; do not
re-enroll or issue a replacement actor. The hosted VM is disposable.

Require every PR287_P6 marker plus distinct linked original/recovery/new
operation identities in the existing gate. Native proof is pending the
new hosted lane; source-only tests are not a substitute. Source checks:
2 oracle tests with negative controls, 49 CI native tests, 163 PR191
tests, 73 BOB tests PASS (52b52ea50d4fadb0485375beda7bff55).
The initial format command lacked the existing Go PATH; corrected
command 4ccffd1c04151b8d7b13cc77236c7fa9 PASS on 2361 tracked files
and workflow YAML/shell syntax. P6.1b/c/2b are implemented for installed
execution, not signed off until their actual CI results.

## R1–R8 integrated closeout review (2026-12-11)

Review the final combined design, rather than treating the intermediate
P-phase additions as independent products. Exact review base: PR head
33a3c3343138fccbd006789b057a5b18919713f6; v1 has no additional commits
at the start of this review.

### Reused installed acceptance

The final P6 native cohort 48932115146 passed in full. Dedicated tagged
fixture job 150496874316 passed all ten P6 markers, including actual
USER_CLI and DEV_TOOLS injection, restart/replay, drift and expiry
refusals, conflict isolation, BOB recovery/new work, and revoked actor
refusal. Genuine missing-ACK job 150496874966 passed independent
recovery observation, native Start/Exec/Stop, normal Drain and exact
archive retention. Its distinct original/recovery and new-work IDs
match the Drain transcript. P4/P5/P6 installed evidence remains valid
for that exact candidate; changes below require the new candidate's
regression. Forward 48932115122 and schema 48932115242 passed. Quality
Gate 48932115219 failed only the CI report inventory count in Python
job 150496650404; fix the complete expected job set, not just a count.

### Findings and corrections

| Review | Result and scope |
| --- | --- |
| R1 | Compare common release SQL, navigation and reviewed postcheck. Require the exact audit pair/time, original closure event, separate successful recovery without extra claims and valid digests; postcheck uses effective protection rather than a raw RELEASED audit. Seven isolated Update witness scenarios include valid, incomplete and damaged receipts; all must agree across navigation, admission and postcheck. |
| R2 | Trace effectiveClaimReleasedPredicate through fresh admission, Delete siblings, Readiness, automatic recovery, diagnostic/Activity, network, image, volume and Exec GC consumers. Preserve independent ownership and effect fences. Readiness also checks GC by exact native name, as Delete does; a historical UUID/name mismatch must not create independence. Two new negative scenarios cover both aliases. |
| R3 | Inspect frozen v8/v9 DDL and reverse migration compatibility; do not change either published schema fingerprint. Refuse downgrade on a surviving synthetic-fixture event marker or synthetic-only error class even when typed adjunct rows are absent. Two new negative controls verify refusal before mutation and preserved v9 original replay. |
| R4 | Review maintenance local proof, retained versus reviewed-released history, and archived retirement lineage. Retain the independent exact retirement intent/owner/delete proof. Remove only redundant original-event and audit-count subqueries now guaranteed by the common Update release predicate; keep recovery-specific outer-join binding. Existing real retirement/downgrade evidence is distinct from this source review. |
| R5 | Check actual Go RecoveryLink and ActivityReview wire fields against BOB. Independent observation requires equal complete links in all three views, exact local reason, same Box for local closure, no native recovery receipt, matching audit decisions at the recovery timestamp, typed incident agreement and nontruncated Activity. Malformed/missing/mismatched evidence is not a successful recovery observation. |
| R6 | Remove a repeated schema-version lookup in the common release predicate and the equivalent retirement subqueries; preserve the direct typed reader. Correct obsolete phase comments. No benchmark-based performance claim, arbitrary refactor or changed production injection capability. |
| R7 | Align English/Chinese README, status, operations/security/Doctor guides, developer index and canonical Skills. Compare complete CI route inventory with validated manifest; ordinary 29 release lanes remain unchanged. Add explicit lab-marker rejection to candidate smoke and an independent transcript checker for unique linked original/recovery/new-work IDs, ordering, and missing/duplicated/mismatched evidence. |
| R8 | Check current and previous actual CI Jobs/Steps, exact source tree, complete source regressions and new focused changes. Save the coherent batch to #287 without publication or merge. The final hosted exact-head/base gate remains required; a status-only Ready transition does not require new execution. |

Local verification of the accumulated edits (guest exit zero):
- prior full Python 1427 tests, Go full race, s1lab and tagged tests;
  operation 9ed04c4815b45ff62815d27f1d02973c for the earlier full race;
  operation c13eb815ccb4caa383858a1606e5f86f for full Python.
- deep R1 changes: full Go across all packages, tagged focused race,
  37-tool catalog and format checks, dba3aa1544ee5c9b05718a361ee176b0.
- remaining R2–R4/R6: downgrade/retirement/Readiness/automatic recovery/
  Exec GC focused tests, 9ed8c0b5aef5933439a7f99d59e5d81a and
  f02c8c046472d65f4c592b1ed1fb70dc.
- R5 after exact typed reason/receipt check: 73 BOB tests and 3 independent
  transcript checks, 25f37da59a8ce46430fe6520c777f6e7.
The earlier exact original hosted markers were independently replayed
through the new transcript checker as indexing evidence only. Retain
the final real CI job/source identity; source tests and transcript
checks do not constitute a new installed acceptance. R8 is pending
the new exact-head hosted gate.

### CI trigger follow-up

The owner requested eliminating the redundant full CI when an already
verified Draft becomes Ready without changing source. Restore the ordinary
opened/synchronize/reopened trigger set across Quality, S2, Schema and
Forward; retain full applicable checks and strict merge protection.
Historical Ready-specific evidence remains labeled with its original run.
A new commit containing this correction requires its own applicable CI.
