# Doctor and Recover: operator guide

This is the operator guide for current recovery. Use the installed build's help and manifest to determine available capabilities, and the [MCP recovery contract](../design/MCP_TOOL_CONTRACTS.md#operation_recover--reviewed-recovery-pr-211-and-213) for supported remote modes. PR #177 introduced the historical Doctor/Recover implementation; D0–D5 passed exact-head CI and merged on 2026-11-24. See [current status](../STATUS.md).

## Host Shares observation (Layout v2)

Root Doctor includes `shares_observation` and the verified `shares` status
when available. A restricted observer cannot attest private input/mount
lineage. An unverified observation does not authorize repair; inspect
`sudo boxweave shares-status -project PROJECT` and the Root lifecycle
journal. See [Host Shares](../getting-started/HOST_SHARES.md) for the
fixed paths, synchronization and retention contract.

## Choose the recovery path

Start with `host_status` and the original Operation in MCP when the controller is available. Use local `boxweave build-info` and `boxweave doctor --summary` when diagnosing the installation itself; `doctor --maintenance --summary` adds lifecycle observations. Doctor is read-only. Its `diagnostic.issues` may include historical failures that are not active blockers. A healthy local MCP observation alone is not an authenticated remote-client test.

| Situation | Recommended path |
| --- | --- |
| Lost response or UNKNOWN original | `operation_get`, then `operation_recover` inspect. Unlock if later work must proceed; it retires protection without settling. Then handle leftover state with ordinary operations. Reconcile only when independent proof exists. |
| Device start refuses or becomes UNKNOWN | Inspect the original Operation and exact Box config; compare live operator grants and source availability. See [device start troubleshooting](../getting-started/DEVICES.md#troubleshooting-a-start). Do not replay an uncertain start. |
| Fixed Project capability drift | MCP project_repair_plan/apply; local recover --project-repair for offline repair. |
| Abandon eligible UNKNOWN plain Create | MCP discard_create_plan/apply; local recover --discard-create. |
| Retained Exec GC hold | MCP gc_release_plan/apply; local gc-inspect/challenge/release when stopped. |
| Remote reviewed attempt with unavailable/revoked Actor | Local stopped-controller recover --reviewed-resolve with the reviewed-attempt ID. An authorized live Actor can resume its own exact reviewed request. |
| Partial fresh installation with original intent | Local recover --install-stage; use the verified rescue executable if the installed one is unavailable. |
| Staged but not activated | Local install-status and install-activate after verified Stage. |
| Interrupted forward upgrade | Matching unified install.sh --upgrade-status / --upgrade-resume; exact original CLI recovery or eligible pre-activation cancellation when required. |
| Interrupted host preparation | Inspect `/var/lib/boxweave/maintenance/boxweave-host-prep-v1.json`, re-run matching `install.sh --plan`, and approve the remaining host-preparation digest. Do not delete the journal to force a clean start. |
| Interrupted retirement | Matching uninstaller --scoped --resume-plan/--resume; eligible pre-admission drain cancellation below. |
| Missing or damaged controller ledger | Preserve all original state; use local Doctor and the state-loss guidance below. No automatic restore or fresh install. |
| Missing native dependencies or unsupported evidence | Diagnose the actual package/service/identity problem with native-plan and the matching installation guide. Use a supported original recovery path if one exists. |

The CLI and MCP share scoped user-level recovery where implemented; neither needs a new project-document approval layer. Root-local lifecycle repair is separate because it may run before or without the controller. Local means the target controller's own host, including an authorized containing Box; it does not require physical-parent access. Review/apply checks are product requirements, not repeated approval of ordinary authorized development steps.

## Controller state loss or disaster recovery

A missing, corrupt or historical controller database is not an empty installation. The controller ledger contains durable ownership, exact operation/Actor history, revocation and network identity evidence. A structurally valid older SQLite file can omit later Operations and make already-revoked credentials appear valid. Restoring guest data or Incus storage alone does not reconstruct this authority.

For a suspected state-loss incident:

1. Preserve the current originals, including SQLite main/WAL/SHM if present, installation manifest, file/Artifact/Exec staging, protected Root journals and lifecycle receipts/fences, and matching Incus database/storage evidence. Keep any copies private and access-controlled; do not put ledger contents or credentials in issue reports.
2. Use the matching verified executable's local `build-info` and `doctor --summary` / `doctor --maintenance --summary` as appropriate. Record typed findings and exact original IDs; distinguish unverified or unavailable evidence from absence. If operationally appropriate, isolate the affected controller through its authorized local operator; do not stop unrelated native services merely to make a diagnostic pass.
3. Use only an existing reviewed recovery leaf that matches the original verified evidence. If essential state is missing, stale or inconsistent, preserve it for host-local recovery review. Do not initialize over the loss, remove lock/sidecar evidence, edit SQLite, restore an older ledger into service, adopt existing native resources, or re-run fresh installation as a repair.

On builds with the missing-ledger protection, normal installed serve and credential management require the existing canonical ledger. Inventory and revocation commands do not create a ledger even with an explicit alternative path. `CONTROLLER_LEDGER_MISSING` means preserve original evidence rather than retry initialization. The first staged installation's status preflight retains a narrow initialization exception for a matching pending fresh manifest with no surviving ledger/lock/staging evidence; it is not disaster recovery or proof of history absence. Explicit alternate developer DB initialization remains supported. Status is not a strict read-only diagnostic; use Doctor.

BoxWeave does not currently provide a general controller backup/restore protocol. A consistent SQLite snapshot, a diagnostic copy, a reviewed retirement archive and a portable Box root backup have different purposes. For host-level backup planning, account for the native database and all separately stored data, protected controller/Root state and exact build/identity; any eventual restore must independently establish freshness and safe authorization before returning to service. A backup checksum or successful database open alone is insufficient. See [P3 evidence and design boundary](../development/V1_CONTROLLER_DISASTER_RECOVERY_P3_DECISION.md).

## Current Scoped observations

The current runtime supports Scoped v2. A verified Legacy architecture is
reported as `UNSUPPORTED_LEGACY`; mixed and incomplete evidence is not healthy.
Supported older Scoped installation evidence can be recognized by the reviewed
historical preparation path; recognition does not activate an older writer. The compatibility `ready` field requires the exact
current installed scope, runtime, active guard/lifecycle, schema, read-only
ledger and local HTTP observation. It is still not authenticated MCP,
packet or retirement proof. Root-only observations remain separate:
a restricted observer can report SQLite-only scoped capacity and explicit
coverage limits without claiming Root journal or kernel evidence.
Foreign ledger rows are counted without exposing their identities.
Maintenance retains historical artifact and pinned-observer evidence but
does not certify current Scoped coverage from legacy/mixed state. Keep
original receipts and use the matching reviewed lifecycle; no automatic
migration, restart, deletion or replay.

### Current reviewed recovery boundary

The original generic issue-based reviewed apply leaf supports
`MCP_SETTLE_ORIGINAL_NO_REPLAY` on proved current Scoped originals
(start/stop/update/Exec/peer/Forward). Scoped Create/Delete settlement
uses the existing MCP route, not the local reviewed leaf. Historical
bind/pin repair is not a local reviewed apply option. An unavailable,
mixed, foreign or stale installation/ledger cannot authorize a plan.
Original receipt links and historical read-only navigation remain
available; they are not authority or a reason to replay. Exec GC review is a
separate, stream-specific user-level recovery. PR #213 supports authenticated
MCP review/apply and root-local offline CLI review/apply through the same
settlement core; see [Exec GC coordination hold](#exec-gc-coordination-hold).
PR #211 also adds the separate fixed Project repair, explicit abandoned
Create discard and stopped-controller reviewed-attempt settlement routes
described below; those are not generic issue-based apply leaves.

## Diagnose without modifying the installation

Use the exact confined Project, normally user-UID for the dedicated
boxweave service user. Prefer MCP for ordinary managed-Box work.

- On reconnect, use `operation_list` or `box_activity_get` to find the
  original Operation, then `operation_get` and, for Exec, the original
  `operation_output_get` exit code. Do not retry UNKNOWN as a new action.
- `boxweave doctor -project user-UID` reports JSON with independent
  source coverage, installed architecture, ledger and native observations,
  typed issues and stable issue IDs. Run locally as root for Root-only
  evidence; a restricted service-user report is intentionally incomplete
  for scoped Root authority. Keep the report private.
- A healthy service or a successful native config observation is not a
  packet, listener, authenticated OAuth, tunnel or storage quota witness.
  A bounded or moving inventory is not an atomic all-source snapshot.
  Historical failures and retained tombstones are not necessarily blockers.

For an UNKNOWN original, inspect the existing MCP `operation_recover`
with mode `inspect`. If later work must proceed, unlock that original.
Unlock retires protection only; the original stays UNKNOWN and Incus is
unchanged. Reconcile remains optional when independent proof exists.
Host-local repair requires the appropriate local authority; do not give
the Agent general Host access.

## Candidate PR #213: interrupted Stage and activation

If Doctor reports `STAGE_CONTROLLER_UNIT_MISSING`, the exact staged manifest and original native setup may prove that only the final controller unit is missing. For STAGE_MANIFEST_AND_UNIT_MISSING, a newer installation may also have the original root-owned pre-dispatch install intent, allowing recovery of the missing manifest and final unit. Use the verified rescue-capable executable (this is not yet a released feature); it can be run outside the installed binary path if the original installation cannot run:

```sh
sudo boxweave recover --install-stage --plan -project "$project"
sudo boxweave recover --install-stage --guided -project "$project"
# If the installed executable is missing or cannot enter recovery:
sudo /absolute/path/to/verified-rescue recover --install-stage --plan \
  -project "$project" --source-binary /absolute/path/to/original-candidate
```

The root-local recovery leaf can reconcile the ordered fresh-native prefix before publishing the exact missing local Stage artifacts. Supply the immutable original candidate with `--source-binary /absolute/path/to/original-candidate` when the binary has not yet been installed. The original root-owned install intent and exact native evidence are required; the review identifies the next action, including a missing guard intent, absent Guard, missing Guard receipt, quarantine intent/preimage, ACL, Project, Profile, or final quarantine receipt. A verified persistent effect is not repeated. If the kernel Guard table is positively absent after a reboot while all original receipts and exact empty native scope remain valid, a separate guard-restore review can recreate only the original Guard policy. A present conflicting table is never flushed or adopted. A positively observed absent effect may be completed only after a separate local approval of that exact review, using exclusive creation or the currently reviewed native ETag. Each native step returns a new review; review and approve it separately before the next step. `SETTLE_VERIFIED_NATIVE_QUARANTINE_RECEIPT` publishes only the final missing receipt after full independent native verification. Local Stage publication is a separate approval; activation remains explicit. A conflicting artifact, stale review, existing ledger, active service, nonempty native scope, unverified guard, or missing/damaged original evidence blocks this path; it never resets or adopts arbitrary native state. If the plan returns `STAGED`, the existing staged installation needs explicit activation:

```sh
sudo boxweave install-activate -project "$project" -approve-local
sudo boxweave doctor --summary -project "$project"
```

`NOT_INITIALIZED` ledger is expected before verified first activation; it is not a healthy controller yet. Native dependency bootstrap failures before an immutable Stage intent exists, malformed original records, and unsupported non-prefix native states require separate diagnosis; this leaf does not reconstruct missing authority. See [actual installed evidence](../history/development/PR213_LIFECYCLE_NATIVE_FOLLOWUP.md).

## Review one issue and apply only a supported plan

From a local operator terminal, replace the variables with the actual
installed Project, stable issue ID, reviewer and separately chosen durable
recovery key. Preserve the private exact plan:

```sh
umask 077
sudo boxweave doctor -project "$project" > doctor.json
sudo boxweave recover --plan --issue "$issue" -project "$project" > plan.json
```

Inspect the full JSON, even if the command returns nonzero. A root plan
must be version 2, REVIEW_READY, apply_available=true, with the exact
scope, original, leaf, fresh evidence and review_sha256. The plan is not
approval. It expires after two minutes for a new effect; obtain and
review a fresh plan if the evidence changes or it expires. Never apply a
historical or blocked plan. After explicit local approval, substitute the
reviewed digest, not a recomputed digest of altered JSON:

```sh
sudo boxweave recover --apply --issue "$issue" -project "$project" \
  --approve-local --reviewer "$reviewer" --recovery-key "$key" \
  --confirm-review-sha256 "$review_sha" < plan.json
```

The exact committed key and review can recover the durable receipt after
a lost response, including after expiry; a different key cannot reuse
stale evidence. The command never redispatches the original native
action. An identity binding is not settlement of UNKNOWN. Review the
receipt and durable postcheck, then run doctor again and independently
inspect the same original through MCP Operation and Activity. Native
postcheck is NOT_REPROBED_AFTER_LEDGER_COMMIT: verify current native
state or actual packet paths separately if required.

### Candidate: contained expired configuration Update

A scoped, root-reviewed plan may identify the leaf `LOCAL_RELEASE_CONTAINED_UPDATE_NO_REPLAY`. This is not a native-outcome settlement. It is limited to an exact typed configuration Update on a stopped, pinned, GPU-free owned Box, with a single retained claim, an acknowledged but unavailable native receipt, independently observed idle Project, repeated native configuration and ETag evidence, and unchanged original and ledger review evidence. The existing local review authority applies; remote MCP and automatic recovery cannot select this leaf. A successful recovery receipt means the exact claim was reviewed and released, not that the original Update succeeded or failed. Preserve the original UNKNOWN and idempotency receipt, claim history and linked audit. The new receipt is separate. A fresh independent Create or controller replacement may proceed only when the precise reviewed release and all other applicable gates verify. For candidates containing #266, independently verified reviewed contained Update history may participate in normal Scoped retirement without changing UNKNOWN. The exact original, review, claim and current or retired Box lineage must verify; unrelated or unproven originals still block. The original and linked review remain in the private retirement archive. Purge retains its separate review and evidence requirements. External native administrator races are not an atomic cross-source guarantee. Scoped installed apply and identical reviewed-request replay were demonstrated in the [A4/A5 lab acceptance](https://github.com/vanishs/boxweave/pull/249#issuecomment-7503993395); the fixed product's independent [Create after reviewed history](https://github.com/vanishs/boxweave/pull/249#issuecomment-7506328123) and [forward continuity](https://github.com/vanishs/boxweave/pull/249#issuecomment-7507989036) were subsequently demonstrated on the physical controller. Those observations do not settle the historical native outcome, authorize recovery of an unrelated UNKNOWN Create, or establish support for every expired receipt.

### Candidate #287: close a contained local UNKNOWN without settling history

Use the exact Doctor issue for a pinned power operation (Start, Stop,
Restart) or typed metadata-only Update whose native acknowledgement is
missing or whose recorded native receipt is unavailable. The new local
review leaf is `LOCAL_CLOSE_CONTAINED_ORIGINAL_NO_REPLAY`. It requires an
exact owned incarnation, canonical local intent, one matching claim,
verified pinned NIC and stopped instance (including independent power
observation), idle bounded Project operation inventory, no conflicting
ledger or traffic/GC effects, and fresh reviewed installation, original,
ledger and native witness digests. A missing receipt, a reason flag, or
current power alone never suffices.

Use `sudo boxweave doctor --summary`, then
`sudo boxweave recover --guided --issue ISSUE_ID`, or the existing saved
`--plan` / reviewed `--apply` envelope. Only a local root-reviewed
application can close this leaf. MCP inspect provides the exact original
and `LOCAL_REVIEW_CONTAINED_UNKNOWN` navigation where relevant; ordinary
remote reconcile cannot select the closure. A separately committed
`LOCAL_CLAIM_CLOSED` receipt preserves the original UNKNOWN and exact
idempotency history. Verify the durable postcheck and independently
exercise new authorized work; the historical result is not fabricated.
The existing contained Update leaf remains available for its original
narrow contract. The #287 candidate uses Schema 9; published 1.4.0 uses Schema 8. The installed candidate supports durable provenance and closure witnesses; the separately tagged disposable-lab build provides local CLI/developer injection entrypoints. Ordinary installed release builds do not expose them. See the developer README for the bounded review and fixture contract. Historical v8 originals remain readable without invented provenance.
A failed, stale or incomplete proof retains protection. Source fixtures
are not installed native acceptance (P6).

### Candidate #287: installation and Project repair continuity

A scoped Project policy repair may retain validated reviewed local
closure history and a bounded independent set of unresolved typed
Box-local power or metadata operations. The latter must retain their
original claims, have exact owned/pinned incarnation and intent lineage,
no relevant dependency or concurrent work, and independently verified
stopped, idle native observations. The original and native digests are
bound to the complete review. The fixed Project policy, Root guard,
inventory, ETag, authorization and exact original journal still apply.
This is not an UNKNOWN settlement or claim release. A pending quarantine
Create uses its separate existing proof, and cannot be mixed with the
retained-local set. Shared or unproved effects remain blocked. A failed
or changed review requires observation of the original; never replay a
dispatched Project repair.

Before first activation can initialize a missing ledger, the installer
now verifies the exact original empty staged installation. Existing
ledgers retain their original identity and do not require a fresh Stage
just because local UNKNOWN originals exist. Missing or incomplete
original installation evidence is not permission to initialize a
replacement ledger; inspect Doctor and the exact Stage recovery route.
The global Incus package migration still requires its independent
empty-daemon and foreign-consumer checks.

## Handling blocked or incomplete recovery

A blocked plan applies to that reviewed effect, not the entire recovery
workflow. Preserve the original claims and evidence, inspect the reason,
and resolve ordinary input, availability or evidence gaps where possible.
Obtain a fresh supported review when the evidence changes. Continue
independent authorized diagnosis and repairs without adding project-level
approval steps. Required caller authority, scope and durable-effect checks
remain applicable; do not force settlement through SQL edits, blind native
replay, unlocking an unrelated original, treating unlock as settlement,
or unrelated changes.
Current compatible Scoped installations support reviewed forward upgrade.
The Schema 9 candidate also supports the separate [explicit reviewed downgrade
to published v1.4.0](../getting-started/MANUAL_INSTALL.md#explicit-reviewed-schema-downgrade)
only when all retained history is representable without loss. Arbitrary older
versions and automatic rollback remain unsupported. Pre-activation cancellation preserves the
original installed version and is not a downgrade. PR #182 introduced full-only scoped retirement/resume after MCP cleanup, requiring the original fresh native preimage. The #191 candidate retains the #188 exact normal owned drain through existing originals before restoration, and separately reviewed offline retirement; see the manual installation guide. Older installations without the preimage must retain their original evidence.
Historical Legacy guided retirement/resume applies only to its matching artifacts; it is not a current #191 recovery path. The current installer now emits phase labels and separates optional OAuth configuration from installed service health. Current full retirement consults a fixed read-only native preparation observation before approval and effects, without treating it as permission to delete. Use the matching installed binary/uninstaller and original archive; a STARTED audit is navigation to --resume-plan, not a new uninstall. See [install/uninstall incident closure](../history/development/V1_INSTALL_UNINSTALL_INCIDENT_CLOSURE_2026-11-24.md).

See [the D4 execution contract](../history/development/V1_PR177_D4_REVIEWED_RECOVERY_2026-11-23.md)
and [the D5 acceptance record](../history/development/V1_PR177_D5_DELIVERY_2026-11-24.md).

## H3B operator summary and guided review

Run `sudo boxweave doctor --summary` for the fixed installed scope. JSON remains on stdout; the concise summary is on stderr. A restricted observer may have expected coverage limits; repeat as root for root-only evidence. Healthy runtime does not authorize removal. Run `sudo boxweave doctor --maintenance --summary` for observation-side maintenance blockers; use the appropriate install/uninstall plan for full effects and approval.

Run `sudo boxweave recover --guided --issue ISSUE_ID` to review an exact supported original. The existing complete JSON envelope is followed by a compact summary of the original, status, authority, planned effects, checks and expiry. Confirm the displayed full digest only if it matches the intended effect. Save the original review envelope and recovery key for the machine apply/replay interface. Explicit `--apply` reports missing/invalid arguments before reading the plan and refuses interactive stdin; redirect the exact saved JSON as before. A noninteractive pipe or file still uses the original bounded decoder and exact approval checks. For Start/Stop/Restart with a missing or unavailable original native receipt, `LOCAL_REVIEW_NO_SUPPORTED_APPLY` means neither causal settlement nor a supported contained-local proof was available for the observed facts: current power alone is insufficient. Do not repeat inspect as if it were approval. Decline, stale evidence, unsupported recovery and absent issues must not dispatch an effect. Historical UNKNOWN remains protected unless an independently verified reviewed release applies. Service/helper restoration requires separate local installed-contract review, not an automatic restart.

## Candidate H4/H5: MCP navigation and capacity

In the #188 candidate, tool errors are typed, redacted, and distinguish
caller input, pre-admission refusal, normal wait, capacity and an uncertain
effect. Follow the exact original ID in next_action; do not change an
idempotency key after a lost receipt. Scope visibility never grants effect
authority. No new MCP tool or universal repair capability.

Doctor and authenticated host_status report the same bounded capacity
budgets. LOW means at most 20% remaining; exhausted capacity does not
mean a failed controller. Retained addresses and history must not be
manually cleared. The Root history projection is independent of the
SQLite projection. See [H5 integrated acceptance](../history/development/PR188_H5_DELIVERY.md)
and [network capacity](../design/NETWORK.md). These are candidate features
until a matching release is published.


## Controller service protection

Root-local Doctor also reports controller_protection, separating effective
systemd configuration from the running process. A repairable
CONTROLLER_PROTECTION_DRIFT routes to the reviewed local installer
protection plan/apply, not an MCP mutation. For an existing installation,
a reviewed new candidate can restore the exact required service protection
before the old installed CLI's normal upgrade plan. See
[Controller service protection](../getting-started/MANUAL_INSTALL.md#controller-service-protection-in-containers).
A configured match with a stopped controller is not runtime acceptance.

## Current Project repair and explicit UNKNOWN Create abandonment

Use root-local `doctor --summary` to inspect current required Project settings. A repairable capability difference is reviewed with `sudo boxweave recover --project-repair --plan -project PROJECT`; use `--guided` instead of `--plan` for terminal approval. Noninteractive apply requires `--apply --approve-local --confirm-review-sha256 DIGEST`. The repair changes only the reported capability keys in the dedicated Project; scope/network topology differences are not automatically repaired.

For an explicitly abandoned pre-lifecycle UNKNOWN Create, run `sudo boxweave recover --discard-create --plan --operation ORIGINAL_ID -project PROJECT`. This is not ordinary reconcile. Review the native presence and observed UUID, then use `--guided` or `--apply --approve-local --reviewer REVIEWER --recovery-key KEY --confirm-review-sha256 DIGEST` with the same operation and Project. A verified stopped, never-started quarantine instance may be deleted; independently proven absence needs no native delete. Partial/completed lifecycle journals, clone/import side effects, mismatching identity, native activity or uncertain dependencies refuse the discard. Preserve the exact original review digest, reviewer and key after interruption; repeat that same reviewed request, not the original Create. Root journals retain approval and native absence proof; ledger settlement is atomic. If the prior native delete is unresolved and the instance is still present, inspect the original; no automatic replay. Successful discard records the original as FAILED with `CREATE_DISCARDED_BY_LOCAL_REVIEW`, retains native ACK and audit, and releases live claim/slot protection while retaining address and known UUID history permanently.


### MCP reviewed recovery

With the installed controller available, use `operation_recover` mode `project_repair_plan` with an empty operation_id, or `discard_create_plan` with the exact UNKNOWN Create ID. Review the proposed settings or native presence. Explicitly request `project_repair_apply` or `discard_create_apply` with the same target, exact review_sha256 and a distinct idempotency_key. Abandonment may delete the exact verified stopped quarantine instance; inspection and ordinary reconcile never authorize that deletion. A returned plan's next_action distinguishes an eligible explicit approval, a matched policy needing no change, and a blocked review requiring evidence or local review; it does not authorize apply. When the original already links to a pending reviewed discard, follow that attempt's receipt rather than creating another plan. A dispatching attempt must be polled, not resubmitted. Apply returns a separate `reviewed_attempt` operation receipt. Read that ID using operation_get; the initial receipt does not prove completion. For a temporarily unavailable HTTP endpoint during the exclusive maintenance gate, retry only the read. If the reviewed attempt remains UNKNOWN, use the identical reviewed apply request and original key to resume evidence/settlement, not a new key or original native effect. A terminal refusal requires a new review if further repair is appropriate. Keep the original Create receipt separate from the reviewed attempt. Project repair success establishes that the fixed policy matches; it does not settle an unrelated original Create. Local CLI plan/apply also supports an already stopped controller, using the same reviewed settings or exact stopped quarantine instance. It does not start or stop services. The installed Incus daemon and Guard must remain active, the controller startup lock must be available, and an exclusive cold SQLite snapshot must be verifiable. Keep the same local review and recovery key for an interrupted discard. For an interrupted remote reviewed attempt, including a revoked actor, use local root with the controller already stopped: `boxweave recover --reviewed-resolve --operation <reviewed-attempt-ID> --plan -project <project>`. Apply only the exact new review digest with `--apply --approve-local --confirm-review-sha256 <digest>` (optional `--reviewer <local-operator>`). This uses the reviewed recovery receipt ID, not the original Create ID. It can settle a proven completed effect or prove that no native dispatch occurred; it never dispatches a native mutation, impersonates a revoked actor, or releases an unproved original. A pending discard intent with a still-present instance or ambiguous journal remains blocked for exact manual review. The controller remains stopped; read the same receipt after it returns to service.


### Automatic evidence-based settlement

The controller makes a bounded read-only reconciliation attempt after eligible ordinary native workers finish and periodically scans older UNKNOWN receipts. Only an exact verified completion is settled using the same original ID and claim checks as explicit reconcile, with a separate automatic recovery receipt and controller audit attribution. A native receipt may expire, so absence of proof is not proof of failure. Unsupported or ambiguous results remain UNKNOWN without new failure receipts. No automatic discard, policy repair, native replay, or release of an unverified original occurs. Read the original again before issuing a manual recovery; it may already have been settled.


### Exec GC coordination hold

For example, use the following MCP arguments for a read-only review of stdout
(the actual original ID is returned by operation_get):

```json
{"mode":"gc_release_plan","operation_id":"ORIGINAL_EXEC_ID","stream":"stdout"}
```

After reviewing the returned evidence, the authorized apply uses:

```json
{"mode":"gc_release_apply","operation_id":"ORIGINAL_EXEC_ID","stream":"stdout","review_sha256":"EXACT_REVIEW_DIGEST","idempotency_key":"caller-chosen-unique-key"}
```

If a successful Exec has a recorded GC hold after an uncertain native DELETE, use the normal authenticated MCP `operation_recover` mode `gc_release_plan` to review the exact original and stdout/stderr stream. The review reports independent native observation and an Actor-bound digest. An explicitly authorized `gc_release_apply` uses the exact original, stream, review digest and idempotency key. No additional host-local approval or root shell is required for this supported MCP user-level repair. Read the separate recovery receipt; after a lost reply, follow the original receipt and the documented identical-request recovery contract. This releases the exact coordination hold without retrying the prior native DELETE or asserting physical expiry. While a GC effect is unresolved, the whole Box remains protected from automatic GC. After explicit reviewed release, both streams of that original native Exec remain protected, including other receipts referencing that same native operation. Unrelated eligible Exec originals on the same Box can again be collected. Do not infer that the reviewed sibling was deleted.

The root-local `gc-inspect`, `gc-challenge`, `gc-release` CLI is the offline counterpart when the controller is stopped, using the same final state transition with local authority. Host-administrative recovery remains a separate CLI capability. Neither entrypoint is a prerequisite for the other.

Distinguish a BoxWeave validation or authorization error, a transport failure, a pending client approval, an explicit client/platform refusal and a missing response. Use the actual error and original receipt to determine the affected operation and evidence; a historical client failure alone is not a BoxWeave capability restriction. Client-side approval and platform controls are external to this guide. The repository adds no extra approval workflow to an already authorized supported repair. Record incomplete acceptance accurately and continue independent authorized work.

For historical install preparation, use the exact newer candidate's root-local `recover --project-repair --prepare-upgrade --plan -project PROJECT -source-binary PATH -expect-sha256 SHA` only after stopping the controller. Review and apply with the same source, digest and explicit local approval; the original historical Project preimage must prove the supported older capability transform. This is host-level upgrade preparation, not a remote user repair or arbitrary downgrade authorization.

For a live exact predecessor missing only released Project defaults, the newer unified installer can report `UPGRADE_HISTORICAL_PROJECT_PREPARATION_REQUIRED` without pausing services. The interactive route separately approves the controller pause, the cold Project review and the fresh Forward upgrade. Verify native zstd support before accepting a compression default. If a pause, preparation or restart is interrupted, inspect the exact original installation and native state before restarting or retrying. If no Forward receipt/stage exists, recover the same immutable candidate bytes, inspect the historical preparation plan with the controller stopped, and proceed only with the matching verified state and a new review if required. A `MATCH` is a policy observation, not evidence that the version upgrade completed. Once the source can safely be restarted, collect a fresh Forward plan. If a Forward receipt or staged binary exists, use the original Forward status/resume route instead. Never force a preparation, overwrite a preimage or replay a possibly applied native change.


### Upgrade interruption before candidate publication

Start with the matching verified unified installer: `sudo sh install.sh --upgrade-status`. For a verified original with a protected staged candidate, resume using `--upgrade-resume --project PROJECT --confirm-host-sha256 HOST_REVIEW --upgrade-review-sha256 ORIGINAL_REVIEW`. Do not pass `--lan-uplink` or `--lan-protected` on resume; the original recorded review remains authoritative. The status prints the ordinary local host-confirmation digest; use the original review from the exact transaction. The receipt has a distinct domain-separated host digest for coordinator validation; do not substitute it for the wrapper confirmation. This path performs no release lookup or restaging. If the installed executable is unavailable or the original candidate is missing/unverified, preserve the evidence and use the appropriate exact original CLI procedure below. Never substitute a new target or run a fresh install. On the new `scoped-evolution-v1` lineage, a host reboot after a schema transaction commits but before the matching executable is activated can leave Guard unable to verify Shares. This boot interval is not qualified; keep the original, do not force Incus/Guard startup or change the ledger, and seek exact local diagnosis.

The newer coordinator persists the exact approved DRAINING receipt before publishing the candidate. Full receipt status must run on the exact newer coordinator, not a potentially older installed binary. During forward upgrade use the protected staged target; during downgrade use the retained newer source (or the exact still-installed source before activation). If the staged coordinator is missing, verify the independently retained original candidate's digest and use that executable for `upgrade-status`. If `upgrade-status` reports `staged_candidate=MISSING` and `recovery_hint=RESUME_WITH_EXACT_ORIGINAL_CANDIDATE_OR_CANCEL`, no replacement of the installed source has been authorized by this checkpoint. Keep the original review. Use the exact original target bytes and SHA256, not a newly downloaded different build:

```sh
sudo /absolute/path/to/original-candidate upgrade-resume -project PROJECT \
  -source-binary /absolute/path/to/original-candidate -expect-sha256 ORIGINAL_TARGET_SHA256 \
  -upgrade-review-sha256 ORIGINAL_REVIEW_SHA256 -approve-local
```

Alternatively, use the exact original newer coordinator's `upgrade-cancel-before-activation` with that review. For a downgrade, the coordinator is the newer source but the `-source-binary` and `-expect-sha256` restage arguments still identify the exact older target. Restaging is only supported in DRAINING with unchanged verified installed source and original target digest; an existing conflicting or untrusted candidate is not overwritten. SEALED, ACTIVATING and STARTING do not authorize replacement candidate flags. In SEALED, a missing stage can only be cancelled by the exact original coordinator if the original source is still proved unchanged. If cancellation released the fence but could not start the source services (`UPGRADE_CANCELLED_SOURCE_START_PENDING`), verify the unchanged installed binary/manifest and review service status/Doctor; do not replay the upgrade. This is exact-original recovery, not permission to run an older writer. The status fields are derived observations, not additional persisted receipt fields or approval.

A fresh Stage interrupted by a reboot can also lose the volatile forward coordination gate in /run. After verifying the original native scope, inactive services and persistent Stage files, reviewed Stage recovery recreates only an absent gate using the normal root-owned coordination inode contract. It never replaces a present untrusted gate or clears an upgrade fence. If the installed executable cannot enter recovery because the gate is absent, use the verified rescue candidate outside the installed binary path.

## Retirement interruption and historical compatibility

Matching newer builds distinguish a verified stopped Box-local UNKNOWN
from unresolved shared or active effects in same-schema forward and
separately reviewed offline retirement plans. Preserve original IDs, claims,
history and native observations; an eligible plan does not resolve the
original. See the [forward review](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline).
Do not interpret stopped native state alone as historical terminal failure.

Use the verified uninstaller for the installed contract and review the exact
retirement scope. Normal resume uses the original receipt:

```sh
sudo sh uninstall.sh --scoped --resume-plan
sudo sh uninstall.sh --scoped --resume
```

On a matching candidate supporting explicit local retirement approval, use
the same resume action with the current reviewed host, original review and
snapshot digests plus --approve-local. See
[Scoped retirement](../getting-started/MANUAL_INSTALL.md#scoped-retirement-requires-182).
This does not authorize another original or replace any resume evidence.


If an old drain is stuck before its first admission, PR #213 also supports
reviewed cancellation without replacing the old installed executable:

```sh
sudo sh uninstall.sh --scoped --cancel-drain-plan --project "$project"
sudo sh uninstall.sh --scoped --cancel-drain --project "$project"
sudo sh uninstall.sh --scoped --cancel-drain --project "$project" --approve-local \
  --confirm-host-sha256 "$HOST_REVIEW" --confirm-review-sha256 "$CANCEL_REVIEW"
sudo sh uninstall.sh --scoped --cancel-drain-status --project "$project" \
  --cancel-review-sha256 EXACT_CANCELLATION_DIGEST
```

The terminal route remains available. Noninteractive cancellation uses the
exact host and cancellation-review digests from the read-only plan.

This is cancellation of a proved pre-dispatch drain, not general takeover of
an already dispatched drain. Preserve the original archived receipt. When
normal retirement completes, reinstall is a separate fresh installation;
purge of completed archives is optional and separately reviewed. A verified
older Scoped preimage can be preserved through historical preparation,
forward upgrade and retirement (actual RC17 roundtrip); arbitrary older
schemas, Legacy adoption, and older writers against newer state remain
unsupported. See [C7 acceptance and limitations](../history/development/PR213_C7_ACCEPTANCE.md).

### Historical receipt and current recovery direction

For a full `operation_get`, `operation.next_action` is derived from the historical operation state, while `diagnostic.next_action` and `recovery_navigation.next_action` provide current guidance. Use the latter only when `recovery_snapshot_matches_operation=true`; otherwise read the exact original again. After a reviewed claim release the original can remain UNKNOWN while the current direction is READ_EVIDENCE and protection REVIEWED_RELEASED. This is not another approval request. Receipt-only reads and operation_list do not establish current recovery navigation.

The Forward preflight requires no active native Project operations. A retained Update containment check also depends on independent idle-Project proof, so an active native Exec may cause both blockers; neither proves the Update's historical outcome. Native operation age, disconnect, WebSocket class or cancelability alone do not establish abandonment. A supported present-quarantined Create discard is distinct from retaining that instance across replacement; the latter is not supported by the current Forward witness. For Forward receipts, `boot_power_matches` is used to validate power after a changed boot epoch; an unchanged boot instead requires complete witness equality, so equal witnesses with both values false are not by themselves a failed upgrade.

### Forward native operation blocker details

The local root Forward review may include an advisory `native_operations` summary when the scoped Incus inventory contains active operations. It counts the entire returned active set, but includes at most 16 sorted IDs for task/WebSocket operations whose native resource URLs all explicitly identify the exact reviewed Project. Incus v7.7 can include projectless operations in a Project query and the Operation response has no Project field. Such records, token-class operations and ambiguous resource identities contribute to the conservative blocker count without individual details. `scope_or_identity_unverified_count` does not assert foreign ownership. The sample omits resource names, native descriptions, errors, location and metadata (including command arguments, environment and WebSocket secrets). Status code and `may_cancel` are observations only; neither proves abandonment or authorizes cancellation. An absent summary is not a separate readiness result. The existing inventory bound, quiescence predicate, review digest and executor revalidation are unchanged. No summary is exposed by ordinary remote MCP tools. See [Incus v7.7 operation representation](https://github.com/lxc/incus/blob/v7.7.0/shared/api/operation.go) and [Project filtering](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/operations.go).
