# MCP tool contracts

Use the [public catalog](MCP_TOOLS.md) for tool inventory and [exact discovered input/output schemas](MCP_SCHEMA.json) for fields, annotations and advertised constraints; use [network](NETWORK.md) for native policy, [installation](../getting-started/MANUAL_INSTALL.md) for lineage/compatibility, and [status](../STATUS.md) for release context. Historical PR and phase labels below identify the origin of contracts or evidence, not a new release or development queue.

Current contracts: live tools/list is authoritative for the installed build. Each logical mutation requires a caller-generated reusable idempotency key within the advertised UTF-8 byte limits. JSON Schema string-length keywords count characters; the [strict admission boundary](../../internal/control/strict_tool.go) independently checks bytes. Recovery inspect does not require a key; reconciliation does. Activity and recovery are bounded original-operation interfaces, not a task engine or remote Host repair. See [catalog](MCP_TOOLS.md), [operations](OPERATIONS.md) and [Doctor/Recover](../process/DOCTOR_RECOVER.md).

## How to read the generated reference

The generated JSON is the exact source fixture's discovered tool objects, including
nested schemas, optional annotations and descriptions. Omission of a Schema keyword
does not imply unrestricted input or a default; conditional modes may require
fields that are absent from the top-level required list. The SDK read-only hint
is not a permission decision. Consult installed discovery for the actual build.

Tool-level hints conservatively describe all reachable modes, not the selected
mode or the caller's authority. The fifteen read-only tools advertise
read-only/idempotent and non-destructive hints. Mutating tools require the
existing original-key contract; only the fixed readiness observation is
advertised as non-destructive. In particular, restart/stop interrupt workloads
and mixed recovery can delete a reviewed abandoned Create quarantine, even
though inspect and the three plan modes are read-only. The open-world hint is
true for Create (which may retrieve an official image) and arbitrary guest
Exec (which may interact with external entities). Other tools address the
controller's confined owned resources; the hint is not a promise that an
existing workload cannot communicate over the network. These hints neither
grant nor reduce authority or replace runtime admission, review and
postcondition checks. See the [pinned MCP annotation definitions](https://modelcontextprotocol.io/specification/2025-11-25/schema#toolannotations).

Static resource dimensions are sourced from the shared resource policy; the
[Exec validator](../../internal/native/exec_input.go) also enforces byte budgets and
cross-field constraints that JSON Schema cannot fully express. File transfer
plans are bounded by the [staging constants and range validation](../../internal/state/file_transfer_stage_io.go);
the verified original's negotiated chunk/range limits are authoritative for that
transfer. Read Artifact limits from `artifact_read`; live capacity and backend
constraints come from `host_status` and verified native observations, not a static
schema. The following prose retains behavioral contracts and examples rather
than serving as a second parameter catalog.

## Box and Volume resource dimensions

Current product input ranges and creation defaults come from the [shared resource policy](../../internal/resourcepolicy/limits.go) and are advertised in the generated schemas for Box create/clone/import/update and Volume apply. Omission or numeric zero on Create retains the historical default normalization. Update omits unchanged dimensions; explicit zero is invalid, and root disk and detached Volume resize require a strictly larger size than the observed current positive native size. GiB/MiB are binary units. Fresh dimension refusals have safe field-level INVALID_INPUT when the field validation is reached; existing exact replay and resource blockers retain their ordering. Native no-growth or unverified current-size refusals record ROOT_DISK_GROWTH_REQUIRED or VOLUME_GROWTH_REQUIRED before dispatch, not an inferred native effect. No shrinking or automatic capacity allocation. Input descriptions report current bounds; no new hard schema restriction that would prevent existing original replay. These per-resource product ranges are not aggregate Incus Project limits, native backend capabilities, physical reservation or quota attestation. Operator Project/backend policy can impose stricter limits; inspect exact observed configuration and original, not just nominal capacity. No new configuration knob or changed default. See [P7 decision](../development/V1_RESOURCE_POLICY_P7_DECISION.md).

## Shared GPU candidate

Released in the v1.3.0 baseline (also available in v1.2.0); the original heading is retained for link compatibility. Native GPU eligibility and workload evidence remain separate.

The existing tools (no new tool names) expose typed GPU configuration on exact owned Linux Boxes. `host_status.native.project_permissions["restricted.devices.gpu"]` is the audited native permission. `gpu_inventory.state` is OBSERVED, PARTIAL, UNAVAILABLE or PROJECT_DENIED. Cards are sorted by PCI; at most 32 eligible cards are returned, with total observed/eligible counts and exclusion reason counts. Eligible cards require a unique canonical PCI/vendor/product identity, driver and matching controller-local DRM render character-device metadata. A zero count in an unavailable/denied inventory is not proof of no hardware. Eligibility is not a promise of Start, nested delegation, access or usable driver.

`box_update.gpu_devices` is presence-aware: omit or null preserves the current configuration (another change is required for an otherwise empty update); [] removes the exact managed attachment; one selection with lowercase full PCI BDF and four-digit vendor/product IDs requests that card on a stopped container. No wildcard, raw device, create-time GPU, multi-card or running change. Multiple Boxes may use the same card. The native compiler uses the PCI-only physical selector required by Incus 7.7 and an exact identity marker; readback compares local and expanded configuration. No GPU is represented by `gpu_config_state: NONE` with omitted empty `gpu_devices`; CONFIGURED exposes the exact typed selection; UNVERIFIED is drift/incomplete evidence, not permission to adopt or remove foreign state.

An original receipt is followed through `operation_get`. Syntactically invalid selections are rejected at validation; admitted pre-dispatch failures can have FAILED and error_class GPU_REQUIRES_STOPPED, GPU_INVENTORY_UNVERIFIED, GPU_RENDER_DEVICE_MISSING, GPU_RENDER_DEVICE_UNVERIFIED, PROJECT_GPU_DENIED, GPU_CONFIG_UNVERIFIED or GPU_DETACH_REQUIRED as applicable. Check native-operation identity and readback rather than assuming all refusals are NOT_ADMITTED. An expired native receipt or UNKNOWN remains original-effect uncertainty; do not replay with a new key.

BoxWeave MCP Start/Restart revalidate managed GPU configuration, policy and inventory; GPU-free power does not require inventory. Native Incus host-boot autostart is outside this MCP dispatch path and is not covered by that preflight or the same-boot GPU upgrade witness. GPU-configured reboot behavior remains unverified; choose `boot.autostart` explicitly according to the workload's needs. Stop and normal owned Delete remain available when hardware is absent. Default profile, Create/Clone/Import and image-based Create must independently prove GPU-free. Portable root images/backups do not grant devices. Snapshot restore and rebuild require verified GPU-free configuration (detach while stopped first). Forward maintenance preserves native configuration under the existing exact review/witness contract. See [security](SECURITY.md), [usage](../getting-started/USE_BOXWEAVE.md#use-a-shared-gpu-matching-gpu-capable-build), and [acceptance evidence](../development/GPU_SUPPORT_PLAN.md).

## H4A typed refusals and recovery navigation (candidate)

Current released behavior; retain the historical section identifier for links to original acceptance evidence.

Legacy successful structured responses are preserved. An MCP tool error has `isError: true`, one redacted JSON text content item, and the same object in `_meta["io.boxweave.error"]`. Fields: `code`, `category`, `admission`, `message`, optional `original_state` and safe `field` for field-specific input errors, and `next_action`. Do not interpret an error as a successful mutation receipt. SDK schema failures are redacted.

- `INVALID_IDEMPOTENCY_KEY` / `INVALID_INPUT`: correct the request.
- `RESOURCE_BUSY` / `NORMAL_WAIT`: poll the authorized exact original; the refused request was not admitted. A missing response never permits a new key.
- `UNKNOWN_BLOCKER`: inspect the exact original through `operation_recover`. Unlock retires protection without settling or replaying. No implicit replay.
- Capacity, name conflicts, dependency review and native preconditions have distinct or conservatively bounded codes. Missing or foreign identities remain non-enumerating.
- `BOX_PAUSED` / `RESOURCE_PRECONDITION` / `NOT_ADMITTED`: the owned Box is Frozen. Resume or stop it before Exec, guest files, wait_ready, start, restart, `box_update`, snapshots, volume attach/detach, clone, rebuild, image publish, delete or new forwards. Exact original replay is unchanged.
- `BOX_REQUIRES_STOPPED` / `RESOURCE_PRECONDITION` / `NOT_ADMITTED`: rename, snapshot restore, backup create, clone, rebuild and image publish need a Stopped Box. Exact original replay is unchanged.
- `host_status.peer_mode` reports the installed architecture; the current runtime supports only Scoped v2. Readiness and attention are bounded observations; historical modes require their matching installed contract, not a current fallback. `operation_get.diagnostic` and `recovery_navigation` preserve original IDs. The public `recovery_navigation` object reports `operation_state`, `operation_updated_at_ns`, `claim_protection`, `recent_recoveries`, `links_truncated`, `legacy_window_bounded`, `approval_capability` and `output_availability`. SAFE_RECOVER can point to evidence-bound reconciliation; local approval and unsupported paths do not become remote effects.

The handler checks UTF-8 byte length before admission, in addition to advertised schema character bounds. See [H4A acceptance](../history/development/PR188_H4A_BOX_ACCEPTANCE.md).

## `operation_recover` — reviewed recovery (PR #211 and #213)

Exec GC: `gc_release_plan` accepts the original successful Exec `operation_id` and exact `stream` (stdout or stderr). It is read-only, re-observes the native instance/stream and returns `gc_release.review_sha256` and `expiry_inferred` bound to the authenticated Actor and the exact original GC claim. Explicitly approve `gc_release_apply` with those same original fields, the exact `review_sha256`, and a new `idempotency_key`. A successful response is a separate durable terminal recovery receipt (`GC_RELEASED`), not a successful native DELETE or verified expiry. Repeating the identical approved request returns that receipt; a changed observation, foreign Actor/Project, stale review or different use of the same key is refused. No automatic approval or retry of the original effect. The claim transition and audit commit atomically with the recovery receipt; the local CLI's challenge-based release uses the same final transaction. The sibling stream and original Exec receipt are untouched. Unresolved GC deletion protects the whole Box. After explicit reviewed release, automatic GC remains prohibited for both streams of that original native Exec (including any other receipt referencing that native operation); unrelated eligible Exec outputs on the same Box may be collected.


All modes use the existing authenticated management Actor and its owned Project.
The Tool count stays at 37; an accepted request is not a native completion.
Every `operation_recover` result includes the public `diagnosis` object and `native_retried`. `diagnosis` is the bounded original view: `original_operation_id`, `original_action`, `original_state`, `claim_protection`, `disposition`, `reason`, `native_observation` and `evidence_source`, plus optional Box, incarnation, unknown-incident and GC fields when they apply. `native_retried` is false: recovery never retries the original native effect. Inspect remains read-only and still returns this pair.

| Mode | operation_id | Additional input | Result |
| --- | --- | --- | --- |
| `inspect` | Exact original | Optional Exec stream | Read-only evidence |
| `unlock` | Exact UNKNOWN original | Separate idempotency_key | Durable unlock receipt; original stays UNKNOWN |
| `reconcile` | Exact original | Separate idempotency_key; optional stream | Durable reconciliation result |
| `project_repair_plan` | Empty string | No key, stream or review digest | project_policy |
| `project_repair_apply` | Empty string | Exact review_sha256 and separate idempotency_key | reviewed_attempt |
| `discard_create_plan` | Exact UNKNOWN Create | No key, stream or review digest | discard_create, including required `address_history` |
| `discard_create_apply` | Same original Create | Exact review_sha256 and separate idempotency_key | reviewed_attempt |
| `gc_release_plan` | Exact successful Exec | Exact stdout or stderr stream; no key or review digest | gc_release review |
| `gc_release_apply` | Same original Exec | Same stream, exact review_sha256 and separate idempotency_key | Separate durable GC recovery receipt |

Inspect and plan modes reject nonempty work_ref and agent_ref. Apply modes accept those optional
correlation labels, not arbitrary native settings or paths. Check the
Project repair plan's repairable flag or discard plan's REVIEW_READY state and exact native presence before approving. Abandonment
may delete an exact verified stopped, never-started quarantine instance; it
is not reconciliation and is never automatic. A proved absent instance needs
no native delete. Poll the returned reviewed_attempt ID with operation_get;
keep it distinct from the original Create. On lost response or UNKNOWN,
reuse the identical approved request and key, not a new original effect.
A pending reviewed attempt may require a stopped-controller local resolution
if its Actor has been revoked. See [operator guide](../process/DOCTOR_RECOVER.md#mcp-reviewed-recovery).

Candidate #287: an authorized UNKNOWN inspection and recovery navigation
may expose `unknown_incident` with bounded `unknown_source`,
`unknown_reason` and optional `synthetic` provenance. Historical records
without typed provenance report `LEGACY_UNSPECIFIED`; absent synthetic
does not mean false. Provenance is not authority, and ordinary remote
MCP has no injection selector. The Activity and Doctor lists use the
same effective claim-release predicate as admission. A malformed
closure witness remains an active blocker, not historical released
work. `LOCAL_REVIEW_CONTAINED_UNKNOWN` directs the operator to the exact
host-local Doctor issue and reviewed plan/apply; it is not a remote
approval or a new MCP mutation mode. For the supported local closure,
the separate receipt `LOCAL_CLAIM_CLOSED` leaves the original state
UNKNOWN and preserves its idempotency receipt. Native poststate and
actual restored work must be checked independently. See the
[operator guide](../process/DOCTOR_RECOVER.md#candidate-287-close-a-contained-local-unknown-without-settling-history).

`unlock` is the generic protection release. It accepts any UNKNOWN
original, including unseen `error_class` values, and writes a separate
`UNKNOWN_UNLOCKED` receipt. The original stays UNKNOWN. Unlock does not
settle, replay, adopt, delete or change Incus. After unlock, admission,
capacity, readiness, Delete, Doctor, upgrade and uninstall treat that
original as history. CLI `boxweave recover --action unlock` uses the same
ledger transaction. An unreleased UNKNOWN receipt next action is
`INSPECT_RECOVERY`. After inspect, an unproved original points to
evidence; unlock remains a separate explicit request. Contained-local
close and reconcile remain optional settlement or historical leaves;
they are not required to unlock.

Read `operation_get` on the **original** ID to distinguish uncertainty from
an active hold. For UNKNOWN, `recovery_navigation.claim_protection` is
`RETAINED` while protection remains and `REVIEWED_RELEASED` once removed.
If it is `UNVERIFIED` or `recovery_snapshot_matches_operation` is false,
read again before acting. A separate `GC_REVIEW_RETAINED` refers to Exec
output cleanup, not the outcome of the command. A successful unlock's
`operation_id` identifies `reviewed_attempt`, not the original work.

Reconciliation still requires action-specific proof. Scoped Create/Delete
need the original native ID and completed Root lifecycle journal; scoped
Peer requires Root journal and policy evidence. Pinned lifecycle checks
include NIC identity; endpoint forwarding requires native success and
dependency proof. An eligible failed-Start Create can settle as FAILED
with independently verified stopped ownership, never as SUCCEEDED.
FAILED alone does not prove ownership. These are not unlock prerequisites.

Unlocked UNKNOWN Artifact and file-transfer objects also become history:
they no longer occupy live stage reservations or block upgrade. The
unverified object cannot continue chunk or commit. Abort, and Artifact
delete, remain the cleanup path and do not rewrite the original UNKNOWN.

UNKNOWN records outcome uncertainty, not a resource state. Conflict protection
comes from the actual claims and supported independence proofs. Read-only
readiness need not dispatch native work, while Exec readiness retains its
native receipt and point-of-use checks. Bounded controller reconciliation
may settle eligible proved outcomes, but never replays an original or
automatically repairs policy, abandons a Create or releases unproved claims.

## H4B capacity budgets (candidate)

Current released bounds, subject to native capacity and the installed contract.

`host_status` and Doctor show live Box slots, IPv4 union upper bound (durable held plus native-only blocked), scoped identity retirement reserve, retained/active/revoked Peer directions, and grant-history upper bound after reserving future revokes. Low means at most 20% remaining; advisory, not a controller fault or allocation proof. Existing fields remain. No new MCP tool or automatic Scoped release. See [capacity and reclamation proposal](../history/development/PR188_H4B_RECLAMATION_DESIGN.md).

## `box_file_apply`

Input: exact owned `box_id`, safe guest path, and exclusive create modes `create`, `mkdir` or `batch_create`. Replace and delete remain `UNSUPPORTED`. **No patch mode**.

`box_file_list`, `box_file_read` and exclusive `box_file_apply` create support stable never-started and stopped-again rootfs access for an exact owned ordinary restricted container with a compatible Incus installation, ready root pool, one root disk and no saved state, ephemeral/privileged/custom raw.lxc or extra devices except NICs and the exact fixed-generation default Shares disk. The Shares exception requires matching local/effective device definitions and an independently verified published readonly view at session observation and revalidation. Stopped file sessions remain rootfs access, not a promise that the running guest mount topology is present. The original PR #202 P1 witness used Incus 7.7/dir; later restricted 7.7/Btrfs CLI read evidence is also scoped to its tested behavior. Neither witness is a driver/version allowlist; actual confined native SFTP admission determines eligibility. Running/Ready support is unchanged. Unsupported stopped configurations and incompatible lifecycle observations fail closed; no implicit boot, native snapshot, mount or external-concurrent-writer guarantee. Existing response shapes, max list limit 50 (default 20), max read/create payload 64 KiB and original durable create rules remain. The installed nested witness and evidence limits are in [P1](../history/development/NATIVE_FILESYSTEM_P1.md). This is current released file-apply behavior.

**Actual official Incus v7.6.0 SDK test:** [final P0 contract evidence](../history/verification/P0_SDK_LAST_GATE_RESULTS_2026-11-08.md) proved SFTP `O_CREATE|O_EXCL` rejects existing files, and directly demonstrated the dangerous `read ALPHA → other writer BETA → ordinary overwrite GAMMA` and `read GAMMA → other writer DELTA → ordinary delete` sequences. Neither `CreateInstanceFile` nor `DeleteInstanceFile` accepts a conditional revision/ETag. **Retain the wire modes**, but `replace/delete` must fail `UNSUPPORTED` when native atomic same-file condition cannot be enforced; the current tested Incus API has no such guarantee. Never fake CAS by pre-reading a hash. Concurrent exclusive-create/symlink/hardlink/race tests are still required at implementation. Do not add a guest patch daemon or custom Incus REST wrapper.

- `create`: fail if path already exists; create only a verified regular file within size limit. Official SDK SFTP `GetInstanceFileSFTP` + `O_CREATE|O_EXCL` **passed one real existing-file refusal**, preserving original bytes. Plain `CreateInstanceFile` overwrite mode uses `O_CREATE|O_TRUNC` and is **forbidden** for exclusive create. Guest path, inode type, symlink/hardlink and simultaneous-create isolation must still pass negative tests before v1 feature acceptance.
- `replace`: accept complete new content with required observed original hash/revision. Check the exact native target and compare immediately before the write; never claim atomic compare-and-swap if guest concurrent writers can defeat it. Fail UNSUPPORTED when safe point-of-use guarantees are unavailable.
- `delete`: delete exactly one verified regular guest file only with required original revision/hash. No recursive delete, special files, symlink/hardlink/host-path access, or uncontrolled race.

Report native post-state, observed SHA/hash coverage and errors; do not invent success for a partial write. File list/read are bounded/paginated and must not claim a verified full-file SHA from an inconsistent partial read. Complex code patching is done via an authorized guest Git or shell invocation under `box_exec`, **not** an independent in-controller patch engine.

A staging-file rename by itself only guarantees whole-file visibility, **not** compare-and-swap against a concurrent guest writer. Do not weaken the existing conditional `replace/delete` contract based on an upstream example; return `UNSUPPORTED` when native point-of-use safety cannot be proven. An Incus file response identifying a symlink or directory is not ordinary regular-file bytes.

## `box_file_transfer` (P4 candidate)

The following bounded transfer contract is available in the v1.3.0 baseline.

Each call is a separate durable Operation with its own idempotency key. Copy takes source and destination objects (box_id, path), exclusive new regular file. `copy_tree` exclusively copies a directory tree between owned Boxes: regular files and directories only, no overwrite, no symlink or special-file follow, with a 128 MiB / 4096-entry / depth-32 cap. Caps and source types are checked before the destination directory is created. A failure after that mkdir is a partial remainder and stays UNKNOWN; recovery inspect reports `FILE_TREE_POSTSTATE_UNPROVED` and does not treat destination directory existence as a completed copy. That UNKNOWN remains Box-local to the source and destination; it does not fence `box_wait_ready` on an unrelated Box. Preflight is not an immutable snapshot: the actual copy rechecks caps and source metadata, and a later source change or interruption cannot be retried onto the existing destination. Begin takes destination, size and lowercase full sha256; its operation ID is transfer_id. Chunk takes transfer_id, offset, content_base64 and chunk sha256. Commit/abort take transfer_id. Poll the original begin through operation_get.transfer_progress. Limits: 128 MiB/file, up to 1 MiB/chunk except final remainder, 256 MiB reserved, 16 unreleased stages, 4096 range attempts, one-hour expiry. Only contiguous verified prefix accepted. Exact same Layer/Box incarnation; another authorized Actor can continue with its own keys. Commit verifies whole digest. No overwrite, guest deletion, atomic visibility or native fsync guarantee. Ambiguous native result remains UNKNOWN; no silent replay. Startup reconciles interrupted ranges only after re-observing the verified prefix and exact pending bytes in the private stage. Copy and commit recheck the original Actor credential immediately before native exclusive open; revocation after dispatch cannot undo an effect. Progress reports optional bounded blocked_reason when no next range is available (including pending, unknown, expired, stale identity, exhausted attempts and awaiting commit). The verified prefix is durable ledger evidence, not a live file snapshot. The default wire chunk quantum remains 64 KiB; C4/C9 begin may negotiate a quantum of 1..1048576 bytes and attempt budget. The 64 KiB default is retained for historical plans and omitted inputs. Bulk guest-file sessions are bounded at two minutes; other file sessions keep the 30-second limit. Persisted plans must fit the attempt budget. After a failed range consumes an attempt, progress no longer advertises and admission no longer accepts a new range when remaining slots cannot cover the remaining bytes. Abort and exact original replay remain available. Downloads use box_file_read. See [installation compatibility](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline); file transfer does not provide a schema migration.

## `box_activity_get`

Activity is part of the [public catalog](MCP_TOOLS.md).

Typed input: `box_activity_get(view?: "overview"|"issues"|"evidence"|"native_network", box_id?, operation_id?, work_ref?, agent_ref?, limit?:1..50, cursor?)`. Omitted `view` defaults to `overview`; `operation_id` is mandatory for `evidence` and forbidden on other views. `box_id` filters an exact UUID, including a historical/deleted UUID, without granting access to any foreign Project. Optional correlation labels only narrow the authenticated Layer. `cursor` paginates `overview`, `issues` and `native_network`, and is HMAC-bound to token, Layer, view and filters. A changed filter or forged cursor fails closed; no arbitrary SQL or caller-provided Project. `native_network` refuses `work_ref` and `agent_ref`.

Public result is `{tracking_id, activity:{source,scope,as_of_ns,coverage,coverage_details,truncated,attention_complete,history_truncated,next_cursor?,operations?,issues?,evidence?,native_network?}}`. `history_truncated` reports whether the bounded history sample omitted older rows. `coverage_details` reports `authorized_project_only`, `sqlite_snapshot_only`, `native_live_verified`, `cross_page_snapshot_stable`, `attention_complete`, `page_truncated` and `history_sample_bounded`. `overview` lists newest authorized originals. `issues` unifies effective unresolved Operations, Project-wide Peer barrier, Exec-output-GC blockers, active and unresolved Peer grants, address fences and forward claims. Unfiltered `issues` pages list blockers before retained Peer, address-fence and forward dependencies, so a later UNKNOWN is not hidden behind a full first page of retained rows. The public `evidence` object reports `original`, `recovery_navigation`, `events`, `reviews`, `resource_keys`, `gc`, `peers` and `limitations`. `evidence` includes the exact authorized original, ordered events, reviewer **decisions only**, resource claims, bounded Exec/GC metadata and current verified Peer backlink; raw review proofs, guest command/streams, host-root journal, native effect and external Git/task state are not exposed. `native_network` compares the Project SQLite ledger with a live native inventory scan, including static leases, and never proves a cross-source atomic snapshot. The public `native_network` object reports `owned`, `native`, `unowned_native`, `orphan_bindings`, `orphan_fences`, `unsettled_operations`, `entire_project_inventory_scanned` and `cross_source_atomic`. Inspect `operation_get`, `operation_output_get` and, where appropriate, `box_get` for independent follow-up.

**The result is a bounded read-only SQLite snapshot per invocation, never proof of current kernel/network or guest completion.** `attention_complete=false` is intentional; even an empty page cannot certify no unseen native/Host/unknown work. `truncated` with `next_cursor` enables another bounded page; mutable network rows can change between pages, so this cursor is not a long-lived whole-database snapshot. A Token revoked while the query is running must not receive a result; OAuth grant/Actor labels are never substitute credentials. An original UNKNOWN or uncertain native reply must never trigger a new idempotency key or replay.

[Source implementation, official SDK and SQLite acceptance](../history/development/V1_ACTIVITY_PUBLIC_MCP_P0_IMPLEMENTATION_2026-11-19.md) · [Schema v5 adoption/rebuild warning](../history/development/V1_ACTIVITY_LINEAGE_IMPLEMENTATION_AND_REBUILD_NOTICE_2026-11-19.md).

## Correlation and recovery results

[Agent Operation Continuity](AGENT_OPERATION_CONTINUITY.md) adds optional bounded `work_ref`/`agent_ref` from SDK-native `_meta` or supported existing Tool arguments, never a new Agent API. Authenticated actor remains independent. Original labels are immutable on same idempotency key, and the same work label doesn't grant permissions. Existing `operation_list` gains authorization-first indexed actor/work/agent/state/time filters; `operation_get` and output retain original permissions/IDs. Typed `next_action` hints contain only safe reads, inspect, or optional reviewed recovery, never speculative replay of the original effect. [TC-001–TC-010](../history/verification/CONTINUITY_ACCEPTANCE.md) are additive to original S2 tests.

## `box_exec` and operation tools

`box_exec` uses nonempty typed argv, guest-root UID 0 by default, bounded guest cwd/environment/time/output and no implicit host shell. A caller may explicitly invoke a shell **inside the owned Box**. It is a durable async mutation, with original exit/status/output obtained via `operation_get` and paginated `operation_output_get`. Nonzero observed exit is a completed failed command, not native UNKNOWN. Optional `mode` is `recorded` (default, omitted) or `attached`. Recorded mode keeps Incus `RecordOutput` and becomes readable after the command ends. Attached mode uses Incus `WaitForWS` with `interactive=false` and `record-output=false`; the controller holds the sockets, writes bounded private output files, and does not offer a TTY or mid-run stdin. The same Box stays serial: one recorded or attached command at a time.

`operation_get(operation_id,wait_ms=0)` supports a capped 20000-ms read-only long poll; cancellation or timeout of the wait does not cancel the operation. Include a **small redacted diagnostic summary** (phase, failure classification, coverage/post-state evidence, original Tracking ID) in this result; no `diagnostic_get` tool or general host-log reader.

`operation_cancel` is a separately journaled and authorized request. An
`ADMITTED` target or a `box_wait_ready` target still `OBSERVING` without a
native operation ID can be cancelled before dispatch. A running `attached`
`box_exec` can be stopped while this controller still holds the original
sockets: SIGTERM, then SIGKILL if the command is still running. Cancel
success means the original command ended with a trusted exit code; the
original stays SUCCEEDED with that exit, not CANCELLED. If attached
observation fails while this controller still holds the sockets, it
attempts SIGKILL before dropping the session. After controller restart,
startup records a still-present native terminal exit for attached Exec
while that Incus receipt exists. If the guest command is still running
at restart, a short post-restart watch keeps recording that exit until
the receipt expires. The watch is a bounded best-effort capture, not a
guarantee that every Incus receipt is still present. Attached UNKNOWN
originals are scanned fairly so a recorded UNKNOWN backlog cannot hide
them. Later inspect can settle from that persisted attached exit after
the receipt expires. A verified attached exit remains valid if archive
capture fails; `operation_output_get` then reports structured unavailable
or truncated output. Running recorded
Exec, missing attached sockets after controller restart, native work and
UNKNOWN stay unsupported. Cancel cannot roll back guest side effects or
unlock UNKNOWN.

**Operation receipt locator (P3).** Ordinary mutations return a flat `operation_id`. Cancellation additionally returns the same top-level locator as `cancel_operation.operation_id`, which identifies the cancellation attempt, never `target_operation_id`. Mutating recovery modes return the same locator as `recovery.operation.operation_id` (reconcile/GC release) or `reviewed_attempt.operation_id` (unlock or reviewed project repair/discard); inspect and plan do not return an admitted-attempt locator. A single `operation_get` always returns the queried `operation_id` at the top level as well as any selected receipt. Batch items retain their own identities. The legacy nested receipts, state, duplicate marker and evidence remain authoritative; conflicting identities must be refused. An admitted-result error can point to that exact attempt via `next_action.operation_id`; credentials are rechecked before any private error details are returned. Read-only waits do not change an original, and a pending receipt recommends a bounded 1000-ms read wait, not a new effect.

For newly observed verification failures, the original UNKNOWN event may retain a fixed, redacted `VERIFY_*` reason in `box_activity_get(view=evidence)` event `safe_detail`. The existing `operation_get.diagnostic.cause_domain` may be refined using that same durable event and exact receipt snapshot (for example `NATIVE_TERMINAL_FAILURE`, `NATIVE_OBSERVATION`, `NATIVE_IDENTITY`, `LIFECYCLE_LEDGER`, or `LIFECYCLE_NATIVE`). This is historical observation, not fresh Incus state, proof of no effects, or recovery authority. Local Doctor's bounded ledger summary uses the same fixed cause classification on its own authorized SQLite snapshot. Legacy, stale or unavailable evidence retains the conservative original error-class classification. The original error class, state, claims and recovery checks are unchanged. A terminal native failure can still have partial effects and remain UNKNOWN; a missing receipt does not prove failure or expiry at execution time.

The diagnostic adds optional `command_success`: true only for observed zero exit, false only for observed nonzero exit, omitted when unknown or not applicable. `diagnostic.exec_mode` is `recorded` or `attached` when the original intent is known. Public diagnostic fields include `evidence_source`, `wait_outcome`, `native_receipt`, `status_class`, `guest_exit_code`, `guest_outcome`, `output_metadata`, `stdout_recorded` and `stderr_recorded`. Operation state and guest exit remain independent. Output metadata is not a proof that bytes are currently accessible; use `operation_output_get` for verified pagination and explicit availability. A read wait budget expiry is not a guest command timeout. Running recorded Exec still has no verified live-output path before terminal metadata. Running attached Exec can be read from the controller-held output files; `ended=false` means more bytes may still arrive. Do not infer absence or use arbitrary native log paths.

For `box_exec`, report separately: observed zero exit, observed nonzero exit, and unproven/missing exit metadata. Never default absent exit data to 0, retry arbitrary commands from PID-error text, or mask a native/transport failure behind an output-cap warning. Continued native execution/output/exit observation must survive an MCP caller disconnect; `operation_get` is a read of the durable original, not a new execution.

**Native Exec cancellation/output findings:** With `RecordOutput:true` and **no** stdout/stderr writers, the official SDK returned an Operation ID before a delayed command finished, recorded native stdout/stderr paths and preserved nonzero exit metadata. A **new SDK client connection** obtained original output via native `/logs/exec-output` using SDK `DoHTTP` (**HTTP 200**). For a detached Exec, `op.Cancel()` returned **not cancellable** and the command still ran; when a live SDK `Control` WebSocket was retained, `InstanceExecControl{Command:"signal",Signal:15}` terminated the guest command with exit **143**. Thus active Exec cancel is supported **only when the owned control connection exists and termination is independently observed**; otherwise report unsupported/not confirmed, not cancellation success. The caller's HTTP disconnect and process restart are separate from native command lifecycle. See [real probe](../history/verification/P0_SDK_LAST_GATE_RESULTS_2026-11-08.md).

## Delete lifecycle and remote failure visibility

`box_delete` confirms deletion of the **exact owned Box UUID** and all its **owned** dependent native endpoint forwards (TCP/UDP/Unix stream, including verified managed socket cleanup) and private peer grants. The backend must lock these claims against concurrent edits, journal each native cleanup phase, verify owned dependent removal and native Box absence before committing a terminal tombstone. It must never silently delete foreign network state, free uncertain UNKNOWN locks, or claim all-or-nothing atomicity across SQLite and Incus. On partial failure, keep the original operation record and expose verified remaining Box/forward state through existing read tools. Known incomplete operations finish as `FAILED` with `partial_effects=true`; ambiguous native completion remains `UNKNOWN`. A modern pinned-only Delete with no Peer/Forward dependencies can proceed despite separately verified, stopped Box-local sibling UNKNOWNs, while retaining their original claims. The Project exclusion and independent native/Root checks remain; shared, active, unproven or same-target effects still block. This does not release or resolve the sibling operation. For P0 the forward is an **instance-owned `proxy` device** and cannot survive as a separate native network-forward object after instance deletion; retire only verified stale local ownership claims. An orphan *network-forward object* deletion capability is conditional on a separately approved future backend; do not require it for P0.

`operation_get` returns a small, structured and redacted causal summary: current/failed step, safe native error category, observed Box/owned forward status, missing evidence and safe recovery hint, alongside version/build and original IDs. It is not arbitrary host diagnostics. Local operator doctor/journal remains an out-of-band escalation if the error cannot be safely localized from MCP. A duplicate `box_delete` with the same idempotency key **only queries the original receipt**, never re-dispatches another destructive call.

`host_status.runtime` adds best-effort bounded controller-visible Linux measurements. An empty watchdog list is inconclusive. This read never opens the watchdog device. See [runtime health](../runtime-health.md) for scope and units.

`host_status` identifies installed controller VERSION/build SHA and observed Incus version/API features. Required public identity and readiness fields include `go_version`, `schema_version`, `mcp_ready` and `readiness_class`. The public `attention` object reports `next_tool`, `next_view` and `approval_capability`. The public `native` object reports `service_ready`, `default_profile_ready`, `selected_storage_pool_ready`, `selected_storage_space_checked`, `selected_storage_separate_mount`, `selected_storage_quota_verified`, `default_nic_configured`, `external_forward_policy` and `required_extensions`. `host_resources` is a redacted CPU/memory/disk/NIC summary of this controller host; nested controllers may observe the outer host. Serials, MACs, UUIDs, WWNs and firmware serials are omitted. GPU inventory stays on `gpu_inventory`. `host_status.native.host_apparmor` is this controller process AppArmor observation: label, mode, whether it is enforcing, and whether an `unconfined` printout may be namespace-relative. `host_status.native.project_permissions` remains the audited Project permission map, including nesting and lowlevel. `box_get.nesting` and `box_get.apparmor_profile` report this Box configuration, including the unset default; they are not the guest runtime AppArmor label. `box_get` and `endpoint_forward_list` reflect observed native state and known stale/partial records honestly; a mere HTTP or SQLite success is not a verified live-service state.

Nested start or create-start failures that match an AppArmor transition denial, a BPF denial, or both keep the original UNKNOWN/FAILED receipt and add a fixed `operation_get.diagnostic.summary`. The summary tells the caller to keep the original error, not disable Host or ancestor AppArmor, and not use unconfined or privileged guests. Public MCP create/clone/import/update input advertises `lxc.apparmor.profile` as `unset`, `unchanged` or `generated` only, and does not advertise `security.privileged`. Schema admission rejects those omitted values. Remaining native Apply and stopped-file checks still refuse privileged guests and unapproved raw.lxc. Pre-dispatch refusals for missing nesting, missing lowlevel, or `unchanged` without an enforcing parent name the matching `host_status` field. MCP does not change daemon, Project or AppArmor settings.

## `box_peer_set` and native forwards

- On the published LAN boundary of v1.8.0 and later, enabling internet also exposes ordinary unicast LAN destinations over the approved exit. Disable it to deny both LAN and WAN. An explicit `box_update(internet=false)` also requires verified removal of the Box's tracked original-direction external flows. NIC readback alone cannot settle an uncertain disable. Inspect the original and preserve the claim if flow verification fails. A confirmed directional Peer grant does not block `box_update`, `box_start`, or `box_stop`, including the internet switch and ordinary restart. Unresolved Peer originals still require dependency review before lifecycle changes. On a pinned Box, ordinary `box_stop` and `box_start` retain confirmed loopback network Forwards with verified creation lineage and exact native devices. Every live Forward must qualify. Unix endpoints, external or wildcard listeners and unsettled claims still block power changes. Any live Forward blocks `box_restart`, `box_update` and `box_update` rename. `box_stop` mode=pause and `box_start` mode=resume retain confirmed loopback Forwards on the same terms as ordinary stop/start. With no Forward claims, an unexpected local or inherited proxy blocks start and restart. Stop remains available for containment. A stopped Box retains its ledger and proxy configuration while its listener is inactive. Published v1.7.1 also fences those actions while a confirmed Peer grant exists. `box_delete` keeps the existing dependent-delete cascade: it journals child revokes for owned confirmed grants and forwards, then deletes the Box. No MCP tool selects the exit or edits protected prefixes.
- `box_peer_set(source_box_id,target_box_id,allow,idempotency_key)` changes **only** the directional private access state of two verified owned Box UUID/incarnations. On Bridge, native ACL group selectors are unsupported, so test NIC-attached rules against **current IP bindings plus anti-spoof**; address change, reuse, absent IPv6 proof or partial rule change must fail closed. It has no CIDR/IP/port/protocol expression parameters. Native bridge/OVN/NIC safety must be proven; current effective grants are read in `box_get`. Deny foreign identities, address reuse, unsupported network enforcement and host-global ACL manipulation.
- `endpoint_forward_create(box_id,endpoints,idempotency_key,confirm_external_exposure?)` publishes exactly one owned Box service to the current Host using an instance-owned non-NAT Incus proxy. `endpoints` contains independent `listen` and `connect` objects. TCP/UDP use `type`, `port` (1–65535), and optional `address` (defaults to 127.0.0.1; connect is restricted to that guest IPv4 loopback). Unix stream listen accepts only `{"type":"unix"}`; the controller allocates `/var/lib/boxweave/endpoints/<forward_id>.sock`. Unix connect accepts `type` and a canonical absolute guest `path` or `@abstract` name. UDP listen requires UDP connect; TCP and Unix listen may connect to any of the three types. Stream/datagram conversion does not preserve generic message boundaries; Unix-to-Unix can relay supported file descriptors, not arbitrary peer credentials. External IP publication requires explicit acknowledgement and trusted Host policy; LAN reachability needs a separate LAN probe. No reverse publication, arbitrary Host path, network-forward object, or URL/domain proxy. Verified successful create receipts return historical `forward_id` and resolved `endpoints`; `endpoint_forward_list` reports current exact device/socket identity, not reachability. `endpoint_forward_delete` removes only that exact owned claim. The old `port_forward_*` tools and flat request fields are not supported on this fresh baseline.
- Native private Box isolation remains default fail-closed. Native endpoint forwarding creates an **explicitly exposed** service and must not silently broaden rights to other Boxes.

## Auth and source visibility

One approved full-management capability per independently revocable Actor credential (manual Bearer or OAuth Grant); **no** admin/viewer roles and **no** application OAuth permission Scope. All reads, mutations and guest-root Exec require live authentication and exact Layer/owned-UUID protection. Same-Layer original Operation evidence is visible to another approved Actor for recovery, but original Actor idempotency and credential liveness cannot be borrowed.

Pre-dispatch Token revocation blocks new/queued-undispatched mutations, not proved-dispatched work. On unsafe/incapable native operation, fail closed with Tracking ID and classified error; logs remain local. No Caddy, HTTP-route, generic ACL or dedicated diagnostic API.

## Tagged-SDK execution nuances

- An authenticated typed MCP handler receives the actor in **`req.Extra.TokenInfo`**, while `auth.TokenInfoFromContext` is for HTTP handlers; authorize each invocation and reject missing/revoked metadata.
- For an immediate async `box_exec` receipt, avoid `RecordOutput=true` combined with non-nil output writers until proved safe: Incus's official SDK can synchronously wait and delete native recorded logs in that path. Prefer SDK stream + bounded worker retention.
- Default read-only `operation_get(wait_ms)` to bounded native `GetOperation` polling until `GetOperationWait`'s shared HTTP transport timeout side effect is tested.
- These choices follow [source-level second-pass review](../history/research/SDK_GAP_CLOSURE_2026-11-07.md), not a private Incus REST implementation.

## Required native black-box checks

Verify the whole Agent create/read/file/async recovery/fix/retest cycle, file race/symlink/hardlink refusals, anonymous/expired/revoked or forged Token denial, authenticated peer-Actor positive takeover plus distinct idempotency, A-to-B directional peer grant/revoke, TCP/UDP port behavior, foreign Project/Box refusal, UNKNOWN no-replay, nested L1/L2 boundaries and exact native proof.


### Readiness source contract (2026-11-20)

`box_wait_ready(box_id,idempotency_key,checks?,timeout_seconds?,work_ref?,agent_ref?)` admits a bounded OBSERVING original without holding the ordinary Box lock; checks running/exec/ipv4/ipv6, default running+exec, 1..600 seconds (default 300). Poll `operation_get.readiness`. Per-check status, deadline, observed guest exit and explicit ready only after proof. Fixed native timeout-bounded Exec, no recorded streams/user argv. UNKNOWN if probe receipt uncertain, TIMED_OUT on elapsed deadline without uncertain effect. A proved Box-local UNKNOWN on a distinct pinned Box, including `box_exec`, does not fence readiness of an unrelated Box. An unsettled `box_file_transfer` whose source and destination Boxes are distinct from the readiness target also does not fence that unrelated Box. Same-Box UNKNOWN still blocks. No automatic replay. See current S4-C checkpoint.

## MCP-native file Resources (P2)

The static template `boxweave://boxes/{box_id}/{incarnation}/fs/{+path}` exposes bounded regular-file reads, not a private inventory. All box_file_list, box_file_search and box_file_read modes return inline JSON text and structured content by default. Set `include_resource_links=true` to additionally advertise eligible typed ResourceLinks on negotiated protocols 2025-06-18 or newer. Omitted or false emits no typed links; the preference is a top-level boolean (including batch calls). Canonical URI strings, metadata, row selection and coverage remain independent of link emission. Links advertise a separate whole-file retrieval, not the requested page or digest. Client authorization/approval for separately retrieving or materializing a Resource is unchanged. Follow canonical percent-encoded links; exact owned UUID, incarnation, active credential, and lifecycle/native state are revalidated for each read. A link is not authority or a snapshot. Whole-file reads are limited to 64 KiB raw / 512 KiB encoded result; text or base64 blob, no partial success. For larger files or Tools-only clients use existing `box_file_read` pages. Responses are private, no-store, zero TTL; no streaming, subscriptions, extra Tools or existing-file editing is introduced. See [P2 scope and evidence](../history/development/NATIVE_FILESYSTEM_P2.md).

## P3 browse/search and new targets

Strict list/stat/tree/batch_stat and filename/literal text/RE2 search report bounded coverage; incomplete scans are not proof of absence. Stat, tree, batch_stat and search include numeric `uid`/`gid` when the guest observation provides them; ordinary list omits those fields. Names are not resolved from guest passwd. Legacy list and read remain compatible. New directory and ordered batch creates are exclusive; one original records attempts and outcomes, with a verified prefix on collision and UNKNOWN for ambiguous effects. Batch limit 16 items / 64 KiB aggregate, existing 4096-byte safe-intent cap; credential revalidation before subsequent items. No snapshot, atomic batch, overwrite or rollback guarantee. Read modes bytes/text, lines (first_line; start_line alias), head/tail and digest accept exactly one canonical URI or box_id/path reference. Batch items support ordered mixed modes and exact owned Box references under one 64 KiB return / 32 MiB scan budget; same-Box paths and batch_read aliases remain. Byte pages (including legacy reads) add next_offset only when an additional page is admissible under the existing 1 GiB maximum starting offset. A nonterminal page beyond that continuation boundary reports incomplete_reason=offset_limit; neither ended nor complete is fabricated. ReadAt must return the exact page length implied by the observed size. Page SHA-256 covers returned bytes only; independently observed pages are not a snapshot. Digest retains the 32 MiB aggregate scan budget and checks cancellation between bounded reads; a cancelled observation supplies no partial digest. Partial scans and prefix digests are explicitly labelled; line coverage excludes native buffer read-ahead, which is separately charged to the scan budget. Read-only literal preview returns base/proposed digests and applied:false, not an editing receipt. No actual existing-file mutation or CAS enabled; preview retention remains separately reviewable. See [P3 evidence and open gates](../history/development/NATIVE_FILESYSTEM_P3.md).

## P1 observability

`box_get` accepts optional `view=metrics`, mutually exclusive with `detail=true`; omitted view preserves the basic and detail contracts. Basic state is distinct from the authenticated management Actor detail view, which may expose native InstanceFull including sensitive configuration and observed_at when the required native extension exists. The metrics result contains `metrics` and `observed_at` from exact InstanceFull, without native configuration. CPU usage is nanoseconds (cumulative), allocated time is nanoseconds per second, memory and disk sizes are bytes, and network fields are native cumulative counters. Optional `rates_per_second` reports interval averages between eligible reads on one controller. No host PID, addresses or raw sample history. See [runtime health](../runtime-health.md) for coverage, devices, interval limits and resets. Stopped runtime counters are omitted, while observed disk usage can remain. Unavailable state is explicit. At most 64 disks and network interfaces each; truncation is reported. The public Box object reports required `description`, `name`, `box_id`, `project`, `native_state`, `guest_ready`, `cpu`, `memory`, `root_disk_size`, `nesting`, `internet` and `apparmor_profile`. `guest_ready` is tri-state and is not inferred from native Running.

`box_log_read` takes `box_id`, `mode` (`list`, `instance`, `console`), optional `offset`, `limit`, and `log_name` only for instance. `list` defaults to 64 names, max 128; data defaults to 32 KiB, max 64 KiB; offsets are entry indices or raw byte positions, max 8 MiB. Data is base64. `log` includes next_offset, eof, coverage, `consistency` and observed_at; instance/console data pages also carry page_sha256 of exactly the returned raw bytes (including the empty digest), independent of text/base64 encoding. List has no byte digest. Native log requests have a 30-second bound and cancellation checks during prefix skipping and page reads; a blocking underlying read still depends on transport cancellation. Independently observed pages may rotate or change; `consistency` is `LIVE_MAY_ROTATE`. `OFFSET_LIMIT_REACHED` is not EOF. Empty successful console output is not an invented log. Native unsupported/error is reported through standard tool errors. No host paths, log removal, or Exec output passthrough. Exact ledger and native identity checks before/after the read and final token recheck apply.

### Environment source contract (P2/P4)

- image_list(mode=catalog/owned/detail, cursor/limit or image_id) separates operator local aliases from private publication records. Catalog is an alias-only, live scoped view, not a cache inventory or snapshot; empty pages can omit catalog. It never fetches remote image data. Local selection and listing require a full matching alias target and container fingerprint with no BoxWeave publication marker (empty native alias type is compatible with older responses). Ambiguous duplicate native identities are not advertised. Default Box Create checks boxweave-default, then boxweave-ubuntu-24.04, then the fixed images:ubuntu/24.04 source; an invalid existing default or missing explicit alias is not a fallback request. host_status.native.default_image_local_ready describes local default alias selection, not cache contents or guaranteed boot. An explicitly selected trusted remote alias is independent of local discovery. Promotion checks expiry and the exact pin both before and after download; listing expiry is descriptive, not a guarantee. No new mode, raw cache visibility or ownership adoption. See [image selection guide](../getting-started/USE_BOXWEAVE.md#choose-an-image). Image ID is the publication original ID. image_apply(action=publish, source_box_id, idempotency_key) publishes stopped root data; delete takes image_id. Active/unresolved consumer claims block deletion. Image ownership survives source deletion.
- box_create(image_id=...) is mutually exclusive with image. box_clone(source_box_id, name, resource overrides, start, internet, idempotency_key) copies root data, not source native config or grants. Internet defaults false. The clone's original action is box_create; its operation ID also identifies its retained private intermediate image. Guest identity and nested credentials are copied as data, not rewritten. No attached volumes or snapshots are duplicated.
- box_rebuild(box_id, image=local:alias or image_id, idempotency_key) replaces root data of a stopped exact Box without changing UUID, pins or current policy. No automatic snapshot deletion, start or product rollback. Old readiness and execution evidence is historical. Preserve UNKNOWN if the exact effect cannot be proved.

Owned aliases are controller-local metadata: image_apply(action=alias, image_id, alias, idempotency_key) atomically sets a unique alias (empty clears); image_list(mode=detail, alias=...) resolves it. Native effects select immutable image_id. Alias mutations have no native receipt. P4 adds artifact import and snapshot-source selection (see below). Ordinary catalog selection for Box creation is supported; C5 also supports explicit pinned catalog promotion into an independent private image (not adoption of the original). Installed P2 acceptance passed on product source 31c6760cd31fa803dad36e7b9778e8905c4f314f (N2 job 142041924110). See the development plan for exact scope and remaining P4 variants.

### Independent filesystem volumes (P3)

volume_list(mode=list/detail/attachments/usage, volume_id or cursor/limit) projects independently owned resources from durable originals and verifies exact native volume identity and attachment. volume_apply(action=create/copy/snapshot_copy/resize/attach/detach/delete) uses the canonical original ID as new volume ID, a unique label name, native selected pool, and controller-derived device/name. Create defaults to 1 GiB; resize grows only. Copy preserves detached filesystem contents and configured size with a fresh identity, excludes snapshots. `snapshot_copy` creates a new independent Volume from an exact detached Volume snapshot without changing the original Volume or snapshot history. Attach uses a guest mount path, no host source; one attachment at a time, native supported hotplug or stopped attach. Optional `readonly=true` is verified against the native disk device and recorded in the original and attachment view; omitted or false keeps the writable default. Detach preserves data. Copy/resize/delete require detached; deletion refuses snapshots and any existing native Volume backups. Box deletion retains independently attached volume. Sync create/resize/delete acknowledge the native synchronous response and verify poststate, without inventing native IDs. Async copy and attachment retain actual native IDs. Report native usage availability separately from configured size; configured quota is not proof of enforcement. UNKNOWN retains the original claim. Installed native lifecycle acceptance passed at product source 1231bf6d6ec8ff3e1800f99e131980f007571772 (N2 job 142071020743); source-level original recovery tests passed, dedicated installed fault injection remains unproven.

### Explicit lifecycle and Volume composition (C6)

Use the existing create, clone or import entry point with `start=false` and
`boot.autostart=false`, then wait for its original to succeed before attaching
owned volumes. Poll each original via `operation_get`, start the Box only
after its required attachments settle, and use `box_wait_ready` for fresh
readiness. If needed, set the final autostart choice separately with
`box_update` after attachments. Each effect has an independent idempotency
key and receipt; a later failure leaves the earlier successful resource
available. There is no implicit rollback or single-request initialization.

`box_start(mode=restart)` is a separate durable `box_restart` action for an
already running owned Box. Success requires the exact successful native
restart task as well as the verified Running state and lifecycle pins.
Original recovery does not reissue the restart. Readiness does not carry
over from the previous boot.

`box_stop(mode=pause)` is durable `box_pause` and freezes a running Box.
`box_start(mode=resume)` is durable `box_resume` and unfreezes a paused Box.
Success is observed Frozen or Running. Exec, guest files, wait_ready, start,
restart, volume attach/detach and new forwards are refused while Frozen with
`BOX_PAUSED` / `NOT_ADMITTED` before a new Operation is recorded. Exact
original replay still returns the original receipt. `box_stop` without pause can stop a
Frozen Box and uses an immediate native stop, because a Frozen guest cannot
complete graceful shutdown. A paused Box must be stopped before delete.
Pause/resume keep the same Forward rules as ordinary start/stop,
including LAN preflight that treats a Frozen Box as a live private NIC.
Rename, snapshot restore, backup create, clone, rebuild and image publish
require a Stopped Box and refuse earlier with `BOX_REQUIRES_STOPPED` or
`BOX_PAUSED` / `NOT_ADMITTED`.

`box_update.name` renames a stopped Box. The UUID stays the owned identity.
Rename cannot combine with other update fields, requires the new name to be
free, and keeps historical operation resource keys on the previous name.
Later lifecycle, pin, share, delete and UNKNOWN recovery checks follow the UUID plus the
verified rename chain to the current name. An unsettled rename remains
Box-local to that UUID; it does not fence `box_wait_ready` on an unrelated
Box. Exact original replay still
returns the original receipt after a later rename, including a clone retry
whose source Box was renamed after the original clone.

`volume_apply` supports `snapshot_create` (exact detached `volume_id`),
`snapshot_restore` and `snapshot_delete` (exact detached `volume_id` and
managed `snapshot_id`). Restore replaces detached volume data. It refuses a
non-latest or same-time ambiguous target or a configuration that could prune siblings. Effective Volume-over-pool zfs.remove_snapshots, linstor.remove_snapshots and truenas.remove_snapshots must be false or empty; qcow2 restore is refused. These checks do not alter native configuration. Incus
returns a synchronous restore acknowledgement and no async operation ID.
Create and delete keep native async receipts and verify detached parent and
snapshot poststate. `volume_list(mode=snapshots, volume_id=..., cursor=..., limit=...)`
lists managed snapshots only. Use `operation_list(resource_type=volume_snapshot,
resource_id=...)` to navigate related originals. Volume copy still excludes
snapshot history. `volume_apply(action=snapshot_copy)` creates a new
independent Volume from that snapshot; the source Volume must be detached
and the original snapshot remains. An unsettled `snapshot_copy` claims only
those Volumes and does not fence `box_wait_ready` on an unrelated Box.
Missing or replaced native snapshot identity is not
adopted. There is no implicit snapshot deletion on volume delete.

### Root snapshots, backups, import and independent artifacts (P4)

- `box_snapshot_apply(action=create/delete/restore, box_id, snapshot_id, name, expires_at)`: create uses a stopped or running, stateless detached-root source and is crash-consistent; Frozen Boxes are refused with `BOX_PAUSED` before admission. name and RFC3339 expiry are optional create-only inputs. Successful create original is snapshot_id. An unsettled snapshot create remains Box-local and does not fence `box_wait_ready` on an unrelated Box. Delete/restore identify the exact owned child; disk-only restore still requires a stopped Box and retains current Box UUID and policy. No attached independent volumes or stateful restore. `box_get(view=snapshots, box_id, cursor, limit)` lists managed children, observed availability and root-only coverage; detail=true is not combined with this view.
- `box_backup_apply(action=create/export/delete, box_id, backup_id, name, expires_at)`: create a portable root-only instance backup (zstd when the prepared Project sets backups.compression_algorithm=zstd (the absent-only preparation default); gzip for other settings, preserving the historical managed gzip choice); successful create original is backup_id. Export produces an independent sealed artifact whose ID is the export original; it survives backup and source deletion. No source snapshots or independent volume data. `box_get(view=backups)` lists managed children as above. Native snapshot/backup mutations retain native receipts; export is a verified synchronous stream, not a fabricated native operation ID.
- `artifact_apply(action=begin/chunk/commit/abort/delete)`: begin declares kind (instance_backup, image, volume_backup or file; file upload limit 128 MiB), size in bytes and full lowercase SHA-256; the original ID is artifact_id. Chunk takes artifact_id, exact next offset, size, SHA-256 and canonical content_base64. Commit verifies complete digest; abort removes open staging; delete removes sealed bytes. Every mutation requires an idempotency key. Seal is not native archive-format validation. Limits: 2 GiB per artifact, 8 GiB reserved per layer, 16 objects, 8192 ranges, 1 MiB per upload chunk. Controller accounting is not physical quota enforcement.

Portable root import keeps complete validation and projection passes, the 16 GiB expanded tar limit, the 500,000-entry and 1 MiB individual metadata limits; aggregate logical header sizes are also limited to 16 GiB (including sparse logical sizes). Input gzip uses a single member; input zstd uses a single ordinary frame, a 64 MiB decoder window limit and one decoding worker. Concatenated, skippable, dictionary-dependent and trailing frames are refused. The earlier fast-gzip change applies only to newly generated private root images using gzip. Current builds also support explicit zstd image publication and the prepared Project's native compression default (see below); source fingerprints, exact image exports and sealed Artifact bytes are unchanged. Promote and image export downloads retain the single staging slot and combined 2 GiB temporary cap, with actual anonymous-file filesystem preflight and periodic space checks. IMAGE_STAGE_SPACE_LOW and IMAGE_STAGE_SPACE_UNVERIFIED are pre-publication denials where no native mutation was issued; no physical reservation or quota proof. See [P5 measurements and decisions](../development/V1_ARCHIVE_OBSERVATION_P5_DECISION.md).

**Staging capacity (PR #216).** `host_status.stage_capacity` separates per-Project Artifact reservations from controller-wide unreleased file-stage reservations (limits, reserved bytes and object counts), actual private staging filesystem observation and 64 MiB safety margin. Filesystem values may refer to the same backing filesystem; do not add them. UNVERIFIED has no available-bytes value. These observations are not an atomic native snapshot or guaranteed physical reservation. New known-size begin/range admissions compare requested bytes to observed free space with the margin; unknown-size export requires the margin and retains its existing maximum logical reservation. Existing reservations, including UNKNOWN, remain authoritative. Fresh refusals have typed `STAGE_RESERVATION_CAPACITY`, `STAGE_FILESYSTEM_SPACE_LOW`, or `STAGE_FILESYSTEM_UNVERIFIED`, with NOT_ADMITTED and READ_STATUS navigation. Exact replay precedes preflight; read, abort, delete and recovery remain available. Physical quota, concurrent writers and external storage effects can still refuse actual writes. Artifact detail with insufficient remaining range slots reports RANGE_ATTEMPTS_EXHAUSTED even if a nonzero number of attempts remains. Artifact interrupted effects remain UNKNOWN with ARTIFACT_EVIDENCE diagnostics; no automatic retry or implicit release. See [P4 decision](../development/V1_BULK_DATA_P4_DECISION.md). The top-level stage_capacity_status is OBSERVED when the ledger summary completed, UNVERIFIED when it could not be read or validated (stage_capacity is then omitted, not zero). Each filesystem status remains independent. Invalid individual retained Artifact sizes refuse fresh reservations and yield UNVERIFIED, rather than being coerced or offset against valid reservations. Missing successful export size evidence retains the conservative maximum fallback. The preflight and worker use the same private-directory ownership/mode checks; the export writer re-observes its pinned stage filesystem on the first and approximately every 16 MiB of sequential writes. These are advisory observations, not a physical reservation. A storage refusal during an unproved effect retains the original and reservation; an image export with independently proved exact stage discard may use its existing FAILED settlement.

- `artifact_read(mode=list/detail/read, artifact_id, cursor, limit, offset, length)`: list is paginated; detail reports size, verified prefix, digest, state and available export lineage. The verified prefix is returned as `verified_bytes`. Detail also returns `verified_ranges` and `range_attempts_remaining`. Only sealed artifacts expose bytes. Read pages default to and are capped at 128 KiB raw; range includes offset, next_offset, eof, SHA-256 and inline content_base64. No MCP file attachment or guest-file path. Limits are returned explicitly as `max_artifact_bytes`, `max_upload_chunk_bytes`, `max_read_chunk_bytes` and `max_ranges`.
- `box_import(artifact_id, ...box_create settings)` accepts a sealed portable gzip/zstd instance_backup or an eligible image artifact as described in C5, projects only validated root data to a private image, then uses scoped create. It does not replay source native configuration, devices, permissions, snapshots or independent volumes. New UUID/network identity, Internet false by default; intermediate owned image remains under the original operation_id. Shifted native backup header owners are normalized only with validated consistent maps and complete owner coverage; no source idmap is applied to target.
- `image_apply(action=import, artifact_id)` accepts sealed portable instance_backup, unified gzip/zstd image (metadata.yaml/rootfs, safe ordinary templates checked and ignored), or verified controller-produced split image as described in C5; owned image survives artifact deletion. `image_apply(action=publish, source_box_id, snapshot_id)` and `box_clone(source_box_id, snapshot_id, ...)` optionally select an exact owned snapshot. No adoption of the original catalog image, arbitrary host path or inherited peer grants. Preserve UNKNOWN originals; no blind replay.

Exact P4 product source ebc9cad16462bc22d01ab49314d13885cabcd78a passed N2 installed native and independent nested authenticated MCP import witnesses, including root and non-root file ownership. See [integrated development evidence](../history/development/V1_ENVIRONMENT_VOLUME_OBSERVABILITY_PLAN.md). At that exact P4 source, installed discovery had 37 Tools and Schema 8.
\n
## MCP usability refinements (PR #204)

Exec argument counts, byte budgets and timeout bounds are advertised in the generated reference. The [shared Exec validator](../../internal/native/exec_input.go) enforces actual UTF-8 byte limits, combined argv size, environment-key constraints, supported absolute cwd and safe field-specific errors. JSON Schema string lengths alone do not establish byte validity. Larger programs use existing exclusive guest upload tools.

operation_output_get and box_log_read accept optional format=text or base64. Omission preserves the original base64 wire contract. Text is emitted only for an exact valid UTF-8 byte page (including empty text); invalid or split UTF-8 returns base64 with format_fallback=PAGE_NOT_VALID_UTF8. Offsets, EOF/ended, availability and retention remain byte-based. Format does not apply to log-name listing.

Successful original creation receipts expose explicit box_id, image_id, volume_id, snapshot_id, backup_id or artifact_id as applicable. They identify the historical created resource, not proof of current existence or readiness. Non-successful originals and non-creation actions do not synthesize IDs. The durable operation_id, action, existing box_uuid, ledger and authorization are unchanged. For clone/import, the new Box ID is explicit and the documented intermediate image retains the original Operation ID. No extra Tool or SQLite schema change.

### SDK metadata and resource controls (C1)

- `box_create`, `box_clone`, `box_import`, and `box_update` accept optional `description` (at most 512 UTF-8 bytes; empty clears on update). `boot.autorestart` requires `instance_auto_restart`, and updates require a stopped Box. This boolean controls unexpected exit recovery separately from daemon autostart. Shared resource settings: `limits.cpu.allowance_percent` (1–100), `limits.cpu.priority` (0–10), `limits.processes` (positive), `limits.memory.enforce` (`hard` or `soft`), `limits.memory.swap` (boolean), `boot.autostart.delay` and `boot.autostart.priority` (nonnegative). Omission preserves the existing behavior; explicit zero/false where valid is not omission. Observed native settings are configuration, not proof of enforced performance.
- `box_stop` accepts optional `timeout_seconds` (see its generated field description for range/default), recorded in the original intent. This is a graceful shutdown timeout, not the overall Operation deadline. Optional `force=true` requests an immediate native stop, cannot combine with `timeout_seconds`, keeps the existing forward/peer rules, and succeeds only after observed Stopped. Force does not delete the Box. A paused Box is stopped immediately even when `force` is omitted, because the guest cannot complete graceful shutdown; the original intent still records the caller's timeout/force fields. `mode=pause` freezes a running Box and cannot combine with timeout or force.
- `image_apply` publish accepts `description`, `expires_at` (RFC3339 whole seconds), and `compression_algorithm` (`gzip`, `zstd` or omitted native Project default, normally zstd after current preparation). Compression requires the native extension. Metadata is verified against the owned image; compression selection is a request, not a returned proof of archive encoding. Portable import and export also support checked single-frame zstd; no implicit conversion of exact exports.
- `volume_apply` create/copy accepts `description` (at most 512 UTF-8 bytes); omission preserves previous native defaults. Explicit empty is valid. Readback must match before ownership is recorded.
- Box reads expose observed description, architecture, native status code and known timestamps. Image and volume reads expose verified native metadata; snapshot/backup children expose observed expiry and available native flags, and snapshot size only when supported. Unavailable native values are omitted, not invented. Host status reports selected optional extensions without treating them as readiness gates. Metrics include selected OS information when native state provides it.
- Box create/update use the existing 65536-byte durable encoded-intent limit; unrelated action limits remain unchanged. Existing omitted fields retain their historical canonical JSON.

C1 native permission detail: explicit memory swap (including false) requires the existing restricted Project low-level permission on Incus 7.5+. Autostart delay requires that permission on Incus 7.7+; 7.5/7.6 allow it under the ordinary restricted policy. The controller checks before native create/update and before clone/import image publication. A denied option is a typed pre-dispatch PROJECT_LOWLEVEL_DENIED; no Project permission is changed.

### Operation navigation and output (C2)

- Historical operation reads expose typed `resources` with source, target, affected or created roles when supported by the recorded action and intent. Created IDs require a successful original. References are historical, not current availability or authorization. Exact file references include the Box incarnation and path; canonical resource URIs do not grant access.
- `operation_list` accepts optional `box_id` and the pair `resource_type` / `resource_id`; these narrow the authorized historical query and compose with existing filters and opaque cursors. Resource types: box, image, snapshot, backup, volume, volume_snapshot, volume_backup, artifact, transfer, forward. Decimal-string `created_at_ns` and `updated_at_ns` preserve nanosecond precision on historical reads.
- `operation_get` accepts one `operation_id` or up to 16 distinct `operation_ids`. Optional `sections` selects receipt, diagnostic, recovery, readiness and transfer; omission retains the original full view. Batch items retain request order and distinguish found from not-found-or-not-authorized; no cross-layer disclosure. Exec read navigation specifies `stream=both`.
- `operation_output_get` accepts `stream=both` with independent `stdout_offset` and `stderr_offset`; limit is per stream (maximum 65536 bytes). The result includes separate pages in `streams`. Single-stream requests retain their existing result shape. `tail=true` is mutually exclusive with nonzero offset / independent offsets and reports the verified whole stream or explicitly bounded prefix, never assumes the archived prefix is the true end. Live vs archive source, byte offsets, fallback encoding, truncation and guest exit remain distinct. Public result fields include `ended`, `availability`, `unavailable_reason`, `tail_scope`, `exit_code` and `command_success`.

## C3 selectable observations and scoped batch lists (PR #208)

C3 preserved the existing catalog and default response shapes.

- `box_get(include=[...], section_limit?, section_cursors?)` selects distinct sections: metrics, snapshots, backups, volumes, peers, forwards, operations, readiness. Include is mutually exclusive with detail, view and legacy cursor/limit. Each section reports source, coverage and observation time; list sections have an independent cursor (default 10, max 20). A next_cursor is a continuation, not evidence of completeness; PARTIAL, UNAVAILABLE and UNSUPPORTED are explicit. The result is not an atomic multi-source snapshot.
- Metrics are native point observations; stopped metrics remain partial. Snapshot/backup children use managed ledger IDs and exact native names/creation times. Volume observations independently verify owned volume identity and attachment; only attached volumes are selected before pagination. Peer directions are current ledger claims, not live ACL/packet proof. Forward native_verified is exact local/expanded proxy-device evidence, not connectivity. Operation pages preserve the C2 scoped cursor. Readiness combines the native guest-ready signal and most recent historical readiness original, not an implicit new readiness probe.
- `box_list(name?, name_prefix?, status?, box_ids?, metrics?, limit?, cursor?)` defaults to 20 records and permits up to 100 per page. Exact name or name prefix filters the owned ledger before pagination and cannot be combined. Status filters an observed bounded ledger page; even an empty matching page can carry a continuation. Explicit box_ids accepts up to 16 distinct UUIDs in input order, incompatible with name/name_prefix/status/limit/cursor. Opt-in items expose OBSERVED, NOT_FOUND_OR_NOT_OWNED or UNAVAILABLE/UNSUPPORTED, with per-item sample and metrics coverage. Missing metrics alone do not establish a missing instance. The legacy boxes array includes only independently observed matching Boxes. One scoped SDK session is reused per request, not globally cached. Each observed Box in `boxes` and opt-in `items[].box` reports the same required identity fields: `description`, `name`, `box_id`, `project`, `native_state`, `guest_ready`, `cpu`, `memory`, `root_disk_size`, `nesting`, `internet` and `apparmor_profile`.
- `volume_list(mode=list,box_id=...,name=...,attachment=...)` filters verified owned Volumes before pagination. `name` is the exact owned Volume name. `attachment` is `attached` or `detached`; `detached` cannot combine with `box_id`. The Box selector requires an exact owned Box; other volume modes reject box_id, name and attachment. Existing volume identity/UsedBy checks remain separate from the Box observation.

Authorization, exact resource identity and final token recheck remain required.
C3 did not change mutation admission, fresh dispatch/verification or the ledger schema.

## C4 file and Artifact composition (PR #208)

Exclusive regular-file create (including batch items) accepts either
content_text or content_base64, not both. Omission or empty content creates
an empty file. Optional permissions is an integer 0..511, verified after
handle chmod; no special permission bits. Same decoded bytes and permissions
produce the same durable intent.

Search accepts up to 16 include/exclude relative-path globs each, type
(file/directory/symlink/special), and min_size/max_size byte bounds. It
filters before reading content; skipped_entries and partial coverage are
explicit. File hits include canonical uri. Byte read mode accepts format
text/base64; invalid or split UTF-8 preserves exact bytes with fallback_reason.

artifact_apply action=from_file takes source_box_id and source_path and seals
a file-kind artifact (0..128 MiB). box_file_transfer mode=from_artifact takes
artifact_id and destination (box_id,path); only sealed file kind is eligible.
No base64 relay, overwrite or archive-kind promotion. Original receipts link
the resource IDs. Artifacts survive source deletion.

artifact_apply action=export_local delivers one exact owned SEALED file-kind or exported volume_backup
Artifact to the installed Layer's fixed private Host directory
/var/lib/boxweave/delivery. Supply artifact_id, reviewed size (0..128 MiB),
full sha256, idempotency_key, optional delivery_subdir (existing private
relative directory, at most four components) and delivery_filename
(default ID.bin). Components are 1..96 ASCII letters, digits, underscores,
hyphens or dots, not starting with a dot. Other modes reject these fields.
The durable original holds the Artifact claim, checks the original
credential before publication, verifies source and independently rereads
the exclusive 0600 output. operation_get reports artifact_delivery only
on SUCCEEDED; it records a verified historical copy, not current Host
file existence or provenance. Exact replay never republishes. A proven
refusal is FAILED; unconfirmed publication or staging residue is UNKNOWN
and never automatically replayed. Shared CLI/MCP limits are 1 GiB,
128 files including private crash partials and 32 subdirectories. No
arbitrary Host read, overwrite, directory creation, removal or execution.
See [Artifact handoff](../getting-started/ARTIFACT_HANDOFF.md).

File and archive begin accept optional chunk_bytes and max_range_attempts,
bounded by their respective maxima (file max 1 MiB; archive max unchanged). Archive range length may be shorter than
its negotiated maximum; file ranges use the pinned quantum except final
remainder. Progress exposes pending range, final original, verified prefix
and remaining attempts; file progress also reports remaining_ranges. Exact private-stage range recovery is readback
based; ambiguous ranges remain UNKNOWN. See
[installed C4 evidence](../history/development/MCP_CAPABILITY_COMPOSITION_C4.md).

## C5 Image conversion (PR #208)

- image_apply action=promote takes catalog_alias and the exact full
  source_fingerprint from image_list(mode=catalog). It creates an
  independent private Image, not an alias or adoption of the original.
  The publication marker is a fresh Operation ID. Expired or changed
  catalog sources are refused; duplicate original keys do not republish.
- image_apply action=export takes image_id. The original produces a
  sealed kind=image Artifact with source_image_id, source_fingerprint,
  format and independent sha256. Source deletion does not delete it.
  The controller bounds aggregate native download and Artifact size to
  2 GiB, checks the native digest, and seals only synced verified bytes.
- Unified gzip and zstd exports retain exact native bytes, labelled incus_unified_gzip or incus_unified_zstd after verification of actual compression and SHA-256 fingerprint. Native split SquashFS
  exports use incus_split_squashfs_v1: 40-byte header (8 bytes BWISPL1
  plus LF, two big-endian uint64 lengths, 16-byte NUL-padded canonical
  architecture), then metadata archive bytes and SquashFS root bytes.
  Source fingerprint hashes the two original native parts; Artifact SHA
  also covers the header. Only verified controller-produced split
  exports are eligible for split import; arbitrary uploaded split
  envelopes are not supported. Native rootfs data is passed to Incus,
  never extracted into the controller's filesystem.
- image_apply import and box_import accept sealed image or root-only
  instance_backup Artifacts. box_create also accepts artifact_id,
  mutually exclusive with image/image_id. The existing scoped-create
  workflow verifies the private intermediate Image and its source
  claim. The intermediate Image remains under the create original ID.
  Normal unified archive templates are checked for safe ordinary
  entries but ignored; fresh metadata is generated, not copied or
  executed. Template-driven guest behavior is not reproduced.
  Independent attached Volume contents are not included.

C5 preserved the existing catalog and ledger schema.

See [C7 integrated acceptance](../history/development/MCP_CAPABILITY_COMPOSITION_C7.md) for exact-revision source, installed MCP and CI evidence, including remaining conditional native coverage.

## C10 — Managed volume and snapshot metadata

`volume_apply(action=update)` changes
the description of an exact detached owned Volume; description is required,
and an explicit empty string clears it. The configuration and identity are
preserved. `volume_apply(action=snapshot_create)` accepts an optional future
`expires_at`. `volume_apply(action=snapshot_update)` takes the exact
`volume_id` and `snapshot_id` with at least one of description or expires_at.
Omission preserves that field; an explicit empty description clears it.
Expiry accepts an RFC3339 timestamp at whole-second precision, normalized
to UTC; the requested expiry must be in the future when dispatched.
There is no implicit expiry removal. Applicable Incus snapshot extensions
and existing restricted Project capability checks remain required.

Volume snapshot listings expose optional observed description, expiry and
configured size, not guessed values or physical usage. Metadata updates
use a synchronous native ACK and independently compare an expected-state
digest recorded before ETag-conditioned dispatch. Recovery requires both
that original ACK and exact identity/poststate, with no replay. Existing
Volume snapshot restore/copy/attachment semantics are unchanged.

`box_snapshot_apply(action=update)` accepts the exact owned Box and snapshot
ID and a future whole-second RFC3339 expires_at. This changes expiry only
via Incus snapshot_expiry and verifies native terminal success, exact
snapshot creation identity and observed expiry. requested_expires_at on
the original snapshot remains the immutable create request, not the latest
observed expiry. Uncertain archive updates retain their original claims and
the existing archive recovery boundary. Operation resource relations include
the updated Volume or snapshot and its parent.

## C11 same-call fields and request-local observations (PR #208)

Mutation admission and exact original replay expose decimal-string
created_at_ns/updated_at_ns and authorized historical resource relationships
when available from existing durable intent. Created resources require
verified original completion; historical references are not ownership
or availability evidence. Original numeric timestamps remain for compatibility.

Typed instance options add boot.stop.priority (0..1000) and
boot.host_shutdown_timeout (1..600 seconds) to create/update/clone/import.
Omission preserves defaults/current values; explicit zero priority is valid.
The host shutdown timeout is distinct from box_stop timeout. Incus 7.7+
requires existing Project lowlevel permission for host shutdown timeout
and autostart delay; the controller never expands that permission.
box_clone does not accept artifact_id; box_create/box_import are the archive routes.

Existing native observations also expose Box type/ephemeral/stateful,
Image public/auto_update/cached, Snapshot architecture/last_used_at/ephemeral,
and Volume type/configured_size_bytes/attachment_state where verified.
Configured size is not used capacity. False values remain explicit; absent
native timestamps/metadata are not manufactured.

Request-local native sessions share already verified Project/Server data
for scoped observations. Image and Volume lists retain per-resource identity
and volume attachment verification. Volume snapshot batches verify the parent
before and after child observations. Matching InstanceFull archive/forward
data may be projected at the same point; absent full data retains direct
observation paths. Copy completion shares the exact terminal target
observation and only performs a corrective description PUT when needed,
using ETag and an independent post-write read. Snapshot expiry is verified
from the existing completion poststate. No observation is reused across
mutation dispatch phases or separate requests.

operation_output_get shares scoped transport for native stdout/stderr reads,
keeping per-stream retention, raw byte offsets, limit, encoding, tail scope,
availability and archive fallback. Native bytes require an exact final Box
identity and authorized ledger check before response. endpoint_forward_list
groups confirmed claims by owned Box incarnation and retains two exact
instance observations and exact local/expanded device comparison.
Native_verified remains configuration evidence, not packet proof. Each listed claim reports `native_device`.
Final token recheck remains independent. C11 preserved the existing catalog and ledger schema.

### Current recovery navigation and typed preflight diagnostics

On full operation_get, the original receipt's next_action reflects its durable historical state. Use the current diagnostic and recovery navigation when the snapshot matches; a reviewed-released original can still be UNKNOWN and direct the reader to evidence rather than further approval. An unmatched/unavailable snapshot requests another exact read. The original receipt and idempotency are not changed by these projections. GPU capability/selection/state refusals, explicit Project capability refusals and REBUILD_SNAPSHOTS_PRESENT classify as ADMISSION_PRECONDITION in the existing durable diagnostic. The last is a verified pre-dispatch snapshot dependency, not a native rebuild outcome or authorization to remove snapshots. The generic safe native preflight refusal remains conservative; no raw native message is exposed.


## Independent Volume backup lifecycle

`volume_apply(action=backup_create, volume_id=..., expires_at=...)` creates a managed portable, volume-only backup of an exact detached filesystem Volume. Expiry is optional future whole-second RFC3339; omission uses native default. `backup_delete` requires the exact parent volume_id and backup_id. Both are asynchronous and share the parent Volume claim. The immutable successful original supplies the backup_id, with exact original native task references for the parent and child and independent creation timestamp/expiry or deletion-absence verification. A failed or UNKNOWN original does not create ownership. Recovery only settles from the same successful native task and verified poststate, never replays effects.

`volume_list(mode=backups, volume_id=..., cursor=..., limit=...)` returns managed backup records (limit 1..50, default 20); optional backup_id selects exact detail without cursor/limit. Available is a native identity observation; missing or unverifiable identity is unavailable, not successful deletion or a new resource; elapsed expiry alone does not prove native deletion. Native expiry does not rewrite the original ledger. No native names or foreign backups are returned. Existing native backups block parent deletion, including those not in the ledger. Use `operation_list(resource_type=volume_backup, resource_id=...)` for historical originals. Backup export/import is described below.


## Independent Volume portability

- `volume_apply(action=export, volume_id=..., backup_id=...)` takes the exact detached owned filesystem Volume, optionally a managed named backup of that Volume. Omit backup_id for native direct streaming (requires direct_backup); direct exports use gzip and create no named backup. Both paths require custom_volume_backup and the existing backup capability. Success creates a SEALED independent Artifact of kind volume_backup, format incus_volume_backup, with source_volume_id and optional source_backup_id, verified bytes, size and SHA-256. The created artifact_id is the export original ID; no native Operation ID is fabricated. A held Volume claim covers the complete stream, source checks and private stage validation. The original actor and credential must still be active in the transaction sealing a Volume archive, Volume file or Box file export. A verified private-stage discard on Volume export failure may settle FAILED; ambiguity stays UNKNOWN.
- `volume_apply(action=import, name=..., artifact_id=..., size_gib=..., description=...)` requires an exact SEALED volume_backup Artifact and an explicit size within the existing Volume policy. It creates a new independent Volume with fresh native name/ownership marker, selected target pool, creation time and requested size/description. Source storage config and source identity are not forwarded. The validated archive is reconstructed and streamed to the native import API without local extraction or a second controller disk copy. The native task must report success for the exact target; readback verifies identity, size, description, detached state and no snapshots or backups. Both target name and source Artifact remain claimed until settlement. Recovery verifies the same original native restore and postcondition, never replays. Source Artifact is retained. Existing root/image imports do not accept volume_backup.
- Initial portable subset: non-optimized custom filesystem, volume-only, gzip/zstd/plain tar, regular files, directories, bounded relative in-volume symlinks and preceding regular-file hardlinks. Ordinary permissions and user xattrs are retained. Native custom Volume backup headers contain disk owners; the native index precedes Volume data. When it records a nonempty last disk idmap, each UID/GID is translated to its guest value with bounded nonoverlapping ranges and complete owner coverage; inconsistent next maps or uncovered owners are refused before native dispatch. The source map is never applied as target configuration. Unshifted headers are retained as-is; unsupported special entries, setuid/setgid, non-user xattrs and opaque PAX fields are explicitly refused. Complete archive validation enforces canonical paths, no non-directory ancestors, no duplicate entries, metadata, terminator and trailer, 16 GiB expanded/logical limit and 500000 entries; zstd decoder memory capped at 64 MiB. Input/output archives use existing 2 GiB Artifact limit. No snapshot restore, optimized/block archives or cross-backend guarantee. Storage size is configured capacity, not physical quota proof.
- Use existing artifact_read for download, artifact_apply begin/chunk/commit for upload and delete for cleanup. Uploaded kind/digest is not format validation; import validates it again. Exported volume_backup is also eligible for reviewed Host export_local under the existing 128 MiB delivery limit; larger archives use ordinary artifact_read ranges. No increase to local-delivery limits. Box file transfer still accepts only file kind.


## Independent Volume file workflows

- `volume_list(mode=files, volume_id=..., file={mode,path,...})` observes one exact detached owned filesystem Volume without creating or starting a Box. Nested file modes: list (cursor, limit), stat, tree (depth, limit), read (offset, length, format=base64/text), digest (byte_budget), search (search_mode=filename/text/regex, query, depth, limit, optional include/exclude/type/min_size/max_size). Root "/" is admitted for browse/search/stat, not regular-file reads or mutations. File observations return in the file object; no new resource URI or resource subscription. The shared Box/Volume SFTP engine uses canonical paths, component Lstat, bounded incoming directory bytes, request time and aggregate scan budgets. No symlink traversal, device access or host paths. Stat may identify the final symlink without following it. Volume stat, tree and search include numeric uid/gid when observed; ordinary list omits them. Result coverage and page/digest scope are explicit; no snapshot promise. Initial path policy retains the existing Box file restrictions, even on Volume directories.
- Each Volume observation holds a request-local per-Volume read gate coordinated with durable admission in the single active Store; existing unresolved claims refuse the read, fresh intersecting mutations refuse admission, exact receipt replay remains available. Reads do not leave a durable claim after process exit. Native exact identity and detached state are checked at session boundaries. External native administrators are not governed by this process-local gate; no concurrent native administrator safety claim.
- `volume_apply(action=file_mkdir,volume_id=...,file={path})` creates one directory. `file_create` takes file={path,content_text or content_base64,optional permissions (integer 0..511)} and creates one regular file, max 64 KiB. Missing content creates an empty file. No overwrite, recursive mkdir, rename or arbitrary removal. The original retains only digest/size/path/requested permissions, not raw content. SFTP success has no native Operation ID; a durable synchronous acknowledgement and independent postread are required. Proven pre-effect refusals are FAILED, uncertain writes remain UNKNOWN with their original claim. Recovery observes only the acknowledged original; never resubmits a write.
- For larger files, use `artifact_apply(begin,kind=file,size,sha256,optional chunk_bytes/max_range_attempts)`, chunk, commit to seal ordinary bytes (1..128 MiB); empty files can use inline creation. `volume_apply(action=file_import,volume_id=...,artifact_id=...,file={path})` publishes one verified SEALED file Artifact to a fresh regular path, up to 128 MiB, with both Volume and Artifact claims. `file_tree_import`, `file_tree_export` and `file_tree_copy` exclusively copy a directory tree among a detached Volume and a Box or another detached Volume, with the same 128 MiB / 4096-entry / depth-32 caps as `box_file_transfer` `copy_tree`. Destination directory existence is not recovery proof that the tree copy finished. Recovery inspect reports `FILE_TREE_POSTSTATE_UNPROVED` even when the original has no synchronous acknowledgement, because that acknowledgement is recorded only after a completed copy. An unsettled Volume tree copy does not fence `box_wait_ready` on an unrelated Box. It does not accept archives and does not consume the source Artifact. Source is privately reopened and size/digest verified before dispatch. `file_export(volume_id,file={path})` seals an independent file-kind Artifact (0..128 MiB), records source_volume_id/source_path, and shares bounded staging/digest/verified-discard mechanics. Download via artifact_read ranges or existing reviewed export_local; cross-Volume or Box/Volume transfer uses a reusable file Artifact, not a helper Box. A sealed file is opaque bytes, not a Volume backup.
- SFTP native permission errors and unsupported extension are explicit; existing no-overwrite and partial-effect limits remain. No guarantee of atomic visibility, power-loss durability, physical quota, or automatic cleanup of uncertain destination bytes. See the [Volume acceptance record](../development/VOLUME_PORTABILITY_PLAN.md#p5-scoped-integration-closeout--2026-12-09) for demonstrated attachment/idmap, normal restart, native stream interruption/contention and file-size cases, and the explicitly unverified combined-crash and backend/quota boundaries.


## Volume capacity observation

`volume_list(mode=usage, volume_id=...)` adds an optional bounded capacity sample only after verification of the exact owned native Volume and attachment. No extra capacity requests are made for list/detail/attachments or file workflows. All native reads use the existing confined client and the Volume's derived pool and configured Project; no caller-supplied pool or Project, unrelated inventory, host source path or elevated fallback.

- `configured_size_bytes` remains the configured size, not physical utilization. The existing `usage.used` and `usage.total` fields contain positive native Volume counters where available. Incus 7.7 omits zero used and encodes unknown total as zero; the typed SDK cannot establish a meaningful zero here. Omit those counters rather than imply an empty Volume or a zero capacity. `usage_status=native_reported` means at least one counter is reported, not necessarily both; unavailable means neither can be verified.
- `capacity.pool_space` contains status, scope=shared_native_pool, and available native positive total_bytes/used_bytes counters from GetStoragePoolResources. Shared pool figures can reflect a backing filesystem much larger than the controller's own root allocation. They are not Volume writable headroom, nor a guaranteed allocation budget. Do not subtract them to manufacture filesystem availability.
- `capacity.project_disk` and `capacity.project_pool_disk` project only the own Project's disk and exact selected pool disk entries from GetProjectState. allocated_bytes is native configured aggregate allocation, including applicable instances and custom volumes, not physical disk usage. A present valid zero allocation is allowed. limit_status=configured includes limit_bytes; not_configured means the native -1 sentinel (not proof of unlimited actual storage). Missing entries are not_reported, unavailable native calls are unavailable. No other resource keys or pool inventory are exposed.
- quota_enforcement=unverified and filesystem_available_status=unavailable explicitly distinguish the absent per-Volume quota/actual available-space witness from the configuration and shared counters. These observations do not allocate, reserve or enforce capacity. consistent_snapshot=false; native identity/configuration and attachment are rechecked after collection. Optional unsupported/denied probes are omitted or unavailable, not retried with elevated permissions. No quota-changing or filesystem-mount side effects.


### Instance-local user metadata

`box_create`, `box_clone` and `box_import` accept an optional
`user_metadata` object of string values; `box_get` and `box_list`
observe that map from the exact owned instance's local Incus configuration.
For example, `{"user_metadata":{"project":"boxweave","stage":"development"}}`
maps directly to `user.project` and `user.stage` (do not include the
`user.` prefix in the input). Profile-only values are not instance-local
metadata. These values are visible to the guest; never put secrets here.
They confer no ownership, authorization, or trustworthy agent identity.

`box_update` accepts `{"user_metadata":{"set":{"stage":"testing"},"remove":["project"]}}`.
Set and remove are disjoint; no empty values or implicit replacement.
The resulting map has at most 32 keys, 1–64 ASCII bytes (alphanumeric first,
then alphanumeric/dot/underscore/hyphen) and nonempty UTF-8 values of at
most 256 bytes without control characters. The reserved `boxweave` /
`boxweave.*` suffixes and legacy cloud-init suffixes `network-config`,
`user-data`, `vendor-data`, `meta-data` are neither exposed nor writable
through this API (case-insensitive exclusion). Other native configuration is
preserved. A native map outside the bounded contract is reported as
`user_metadata_coverage: UNVERIFIED`, without a truncated map; an observed
empty map is `{}`. The explicit patch uses the existing native ETag and
durable original Operation; no mirror or additional database table.

`box_list` accepts up to 16 conjunctive exact case-sensitive predicates in
`user_metadata_filter`; an empty filter value means key exists. This
uses the bounded owned UUID scan, not Incus regex input; the page limit
counts scanned Boxes, not matches. Continue using `next_cursor` even on
empty match pages. Cursors bind actor, layer, name, native status and
filter; they do not establish a frozen snapshot or an authorization grant.
Do not combine with explicit box_ids. Unverified observations are reported
in items, not claimed as matched Boxes.

Start/Stop, Rebuild and disk-only Snapshot Restore preserve the current
instance metadata. Clone/Import project root files and take only explicitly
provided initial metadata, rather than copying the source configuration.
Delete removes the native instance. No old SQL label API is shipped.

## Public MCP description policy

Descriptions guide client/model tool selection; they do not grant authority,
change validation or replace observed results. The installed SDK advertises
the current Server Instructions at InitializeResult.instructions (negotiated
protocol 2025-11-25), tool descriptions, annotations and input/output schemas.
See the [registered Instructions](../../internal/control/strict_tool.go).
The official MCP [Server Instructions guidance](https://blog.modelcontextprotocol.io/posts/2025-11-03-using-server-instructions/)
recommends centralizing common guidance; clients may omit or truncate it.
SDK delivery does not establish that a model has seen or followed the text.

Use three complementary levels:

1. Server Instructions: product/resource terminology, confined Project,
   original Operation lifecycle, idempotency and interruption/UNKNOWN safety,
   common tool navigation (including directional Peer and Host-local endpoint
   publication), evidence limits and actor/correlation boundary.
   Keep the first paragraph independently useful and within 512 UTF-8 bytes.
2. Tool descriptions: purpose first, exact action/mode names where necessary,
   distinctive effects, applicability, dependencies, special limits and
   navigation. Keep high-impact refusals, destructive consequences, original
   effect/guest-exit distinctions and a short standalone mutation fallback
   even if the client ignores Instructions. Do not repeat all parameter fields.
3. Schema descriptions: field-specific meaning, units, omitted/default/
   null/zero behavior, conditional requirements and mode distinctions. Keep
   bounds sourced from runtime constants; do not add or remove hard constraints
   merely to improve prose. Do not assume all conditional constraints are
   represented by JSON Schema. Tool annotations summarize all reachable modes;
   preserve conservative effects and actual runtime authorization.

Use Box, Image, Volume, Artifact, Operation, Project, Host (current controller's
host), guest (inside the Box), and exact tool names consistently. Prefer
original receipt, observed native state, verified guest exit, and explicit
partial coverage over vague completion language. Keep tool names, schema
structure, annotations, and runtime behavior unchanged for a wording-only
revision. Regenerate the catalog from actual authenticated discovery and compare
the complete old/new discovery recursively after removing description fields;
any other difference needs separate review. Verify the initialization and
standalone tool safety hints using the official SDK. Record character counts
as character counts, not tokenizer or model behavior measurements.

The client must still enforce the actual authorization and tool contract.
Do not use prose to introduce capabilities, imply implicit approval, hide
uncertainty or replay native work. For tool changes beyond presentation,
follow the existing versioning and acceptance policy.

## Box devices

[Device configuration](../getting-started/DEVICES.md) describes box_device_get
and box_device_apply. Mutations reuse box_update identity, claims and
recovery. Physical changes also reserve the parent across concurrent Boxes.
`box_device_apply` refuses a duplicate physical guest NIC name or a
protected parent before admission. Caller field errors use `INVALID_INPUT`.
Stale configuration, grant denial and missing host evidence are separate
preflight failures. Removal needs the full before image but no active grant.
Only stopped non-stateful containers can change configuration. Unix-block supports all four actions with operator-managed storage safety. Configuration success gives no I/O proof. An existing optional native device rule can receive hotplug events while running without a new MCP config mutation.

In the PR #415 candidate, managed power rechecks configured grants before the root LAN audit and again before native dispatch. A verified revoked source produces `DEVICE_GRANT_DENIED`. A failed start with an absent required USB Unix-node rule settles as `DEVICE_REQUIRED_HOTPLUG_MISSING` only with the exact native task, matching single-device inventory, stopped owned container and verified lifecycle evidence. Other uncertain effects retain UNKNOWN. The candidate errors must not be assumed on earlier installed builds.
When Incus runs in a user namespace, applying or starting a unix-char device
that sets `mode`, `uid` or `gid` is a determinate native preflight refusal.
