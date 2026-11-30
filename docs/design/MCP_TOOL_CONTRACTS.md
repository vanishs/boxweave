# MCP tool contracts

**Current PR #204 P2 candidate:** 30 registered Tools, fresh-only Scoped v2, SQLite schema 8. Historical schema 6/7 and Legacy runtime are not supported by this candidate; no in-place migration or adoption. Dated S4/S5 records are historical requirements and evidence, not current installed signoff. The installed build identity and tools/list remain authoritative; see [current status](../INDEX.md) and [Doctor/Recover](../process/DOCTOR_RECOVER.md).

Current contracts: live tools/list is authoritative for the installed build. Each logical mutation requires a caller-generated reusable idempotency key of 16..128 UTF-8 bytes. Recovery inspect does not require a key; reconciliation does. Activity and recovery are bounded original-operation interfaces, not a task engine or remote Host repair. See [catalog](MCP_TOOLS.md), [operations](OPERATIONS.md) and [Doctor/Recover](../process/DOCTOR_RECOVER.md).

## H4A typed refusals and recovery navigation (candidate)

The 30-tool catalog adds P1 log reads and four P2 environment Tools to the prior 25-tool catalog; legacy successful structured responses are preserved. An MCP tool error has `isError: true`, one redacted JSON text content item, and the same object in `_meta["io.boxweave.error"]`. Fields: `code`, `category`, `admission`, `message`, optional `original_state`, and `next_action`. Do not interpret an error as a successful mutation receipt. SDK schema failures are redacted.

- `INVALID_IDEMPOTENCY_KEY` / `INVALID_INPUT`: correct the request.
- `RESOURCE_BUSY` / `NORMAL_WAIT`: poll the authorized exact original; the refused request was not admitted. A missing response never permits a new key.
- `UNKNOWN_BLOCKER`: inspect the exact original through `operation_recover` before considering reconciliation. No implicit replay or release.
- Capacity, name conflicts, dependency review and native preconditions have distinct or conservatively bounded codes. Missing or foreign identities remain non-enumerating.
- `host_status.peer_mode` reports the installed architecture; the current candidate supports only Scoped v2. Readiness and attention are bounded observations; historical modes require their matching installed contract, not a current fallback. `operation_get.diagnostic` and `recovery_navigation` preserve original IDs. SAFE_RECOVER can point to evidence-bound reconciliation; local approval and unsupported paths do not become remote effects.

The handler checks UTF-8 byte length before admission, in addition to advertised schema character bounds. See [H4A acceptance](../development/PR188_H4A_BOX_ACCEPTANCE.md).

## H4B capacity budgets (candidate)

`host_status` and Doctor show live Box slots, IPv4 union upper bound (durable held plus native-only blocked), scoped identity retirement reserve, retained/active/revoked Peer directions, and grant-history upper bound after reserving future revokes. Low means at most 20% remaining; advisory, not a controller fault or allocation proof. Existing fields remain. No new MCP tool or automatic Scoped release. See [capacity and reclamation proposal](../development/PR188_H4B_RECLAMATION_DESIGN.md).

## `box_file_apply`

Input: exact owned `box_id`, safe guest path, `mode=create|replace|delete`. **No patch mode**.

PR #202 P1 candidate: `box_file_list`, `box_file_read` and exclusive `box_file_apply` create support stable never-started and stopped-again rootfs access for an exact owned ordinary restricted container on Incus 7.7 with a ready dir pool, one root disk and no saved state, ephemeral/privileged/custom raw.lxc or extra devices except NICs. Running/Ready support is unchanged. Unsupported stopped configurations and incompatible lifecycle observations fail closed; no implicit boot, native snapshot, mount or external-concurrent-writer guarantee. Existing response shapes, max list limit 50 (default 20), max read/create payload 64 KiB and original durable create rules remain. The installed nested witness and evidence limits are in [P1](../development/NATIVE_FILESYSTEM_P1.md). This is candidate behavior, not a release announcement.

**Actual official Incus v7.6.0 SDK test:** [final P0 contract evidence](../history/verification/P0_SDK_LAST_GATE_RESULTS_2026-11-08.md) proved SFTP `O_CREATE|O_EXCL` rejects existing files, and directly demonstrated the dangerous `read ALPHA → other writer BETA → ordinary overwrite GAMMA` and `read GAMMA → other writer DELTA → ordinary delete` sequences. Neither `CreateInstanceFile` nor `DeleteInstanceFile` accepts a conditional revision/ETag. **Retain the wire modes**, but `replace/delete` must fail `UNSUPPORTED` when native atomic same-file condition cannot be enforced; the current tested Incus API has no such guarantee. Never fake CAS by pre-reading a hash. Concurrent exclusive-create/symlink/hardlink/race tests are still required at implementation. Do not add a guest patch daemon or custom Incus REST wrapper.

- `create`: fail if path already exists; create only a verified regular file within size limit. Official SDK SFTP `GetInstanceFileSFTP` + `O_CREATE|O_EXCL` **passed one real existing-file refusal**, preserving original bytes. Plain `CreateInstanceFile` overwrite mode uses `O_CREATE|O_TRUNC` and is **forbidden** for exclusive create. Guest path, inode type, symlink/hardlink and simultaneous-create isolation must still pass negative tests before v1 feature acceptance.
- `replace`: accept complete new content with required observed original hash/revision. Check the exact native target and compare immediately before the write; never claim atomic compare-and-swap if guest concurrent writers can defeat it. Fail UNSUPPORTED when safe point-of-use guarantees are unavailable.
- `delete`: delete exactly one verified regular guest file only with required original revision/hash. No recursive delete, special files, symlink/hardlink/host-path access, or uncontrolled race.

Report native post-state, observed SHA/hash coverage and errors; do not invent success for a partial write. File list/read are bounded/paginated and must not claim a verified full-file SHA from an inconsistent partial read. Complex code patching is done via an authorized guest Git or shell invocation under `box_exec`, **not** an independent in-controller patch engine.

A staging-file rename by itself only guarantees whole-file visibility, **not** compare-and-swap against a concurrent guest writer. Do not weaken the existing conditional `replace/delete` contract based on an upstream example; return `UNSUPPORTED` when native point-of-use safety cannot be proven. An Incus file response identifying a symlink or directory is not ordinary regular-file bytes.

## `box_file_transfer` (P4 candidate)

Each call is a separate durable Operation with its own idempotency key. Copy takes source and destination objects (box_id, path), exclusive new regular file. Begin takes destination, size and lowercase full sha256; its operation ID is transfer_id. Chunk takes transfer_id, offset, content_base64 and chunk sha256. Commit/abort take transfer_id. Poll the original begin through operation_get.transfer_progress. Limits: 64 MiB/file, 64 KiB/chunk except final remainder, 256 MiB reserved, 16 unreleased stages, 4096 range attempts, one-hour expiry. Only contiguous verified prefix accepted. Exact same Layer/Box incarnation; another authorized Actor can continue with its own keys. Commit verifies whole digest. No overwrite, guest deletion, atomic visibility or native fsync guarantee. Ambiguous native result remains UNKNOWN; no silent replay. Startup reconciles interrupted ranges only after re-observing the verified prefix and exact pending bytes in the private stage. Copy and commit recheck the original Actor credential immediately before native exclusive open; revocation after dispatch cannot undo an effect. Progress reports optional bounded blocked_reason when no next range is available (including pending, unknown, expired, stale identity, exhausted attempts and awaiting commit). The verified prefix is durable ledger evidence, not a live file snapshot. The current wire chunk quantum remains 64 KiB; persisted plans must fit the attempt budget. Downloads use box_file_read. Fresh Schema 8 only.

## `box_activity_get`

Current public Tool count is **18**, consisting of 17 existing Tools plus this separately approved read-only query; planned full count after S4 additions and S4-C readiness is **22**. No other Tool's input/output contract is changed.

Typed input: `box_activity_get(view?: "overview"|"issues"|"evidence", box_id?, operation_id?, work_ref?, agent_ref?, limit?:1..50, cursor?)`. Omitted `view` defaults to `overview`; `operation_id` is mandatory for `evidence` and forbidden on other views. `box_id` filters an exact UUID, including a historical/deleted UUID, without granting access to any foreign Project. Optional correlation labels only narrow the authenticated Layer. `cursor` paginates `overview` and `issues`, and is HMAC-bound to token, Layer, view and filters. A changed filter or forged cursor fails closed; no arbitrary SQL or caller-provided Project.

Public result is `{tracking_id, activity:{source,scope,as_of_ns,coverage,truncated,attention_complete,next_cursor?,operations?,issues?,evidence?}}`. `overview` lists newest authorized originals. `issues` unifies effective unresolved Operations, Project-wide Peer barrier, Exec-output-GC blockers, active and unresolved Peer grants, address fences and forward claims. `evidence` includes the exact authorized original, ordered events, reviewer **decisions only**, resource claims, bounded Exec/GC metadata and current verified Peer backlink; raw review proofs, guest command/streams, host-root journal, native effect and external Git/task state are not exposed. Inspect `operation_get`, `operation_output_get` and, where appropriate, `box_get` for independent follow-up.

**The result is a bounded read-only SQLite snapshot per invocation, never proof of current kernel/network or guest completion.** `attention_complete=false` is intentional; even an empty page cannot certify no unseen native/Host/unknown work. `truncated` with `next_cursor` enables another bounded page; mutable network rows can change between pages, so this cursor is not a long-lived whole-database snapshot. A Token revoked while the query is running must not receive a result; OAuth grant/Actor labels are never substitute credentials. An original UNKNOWN or uncertain native reply must never trigger a new idempotency key or replay.

[Source implementation, official SDK and SQLite acceptance](../history/development/V1_ACTIVITY_PUBLIC_MCP_P0_IMPLEMENTATION_2026-11-19.md) · [Schema v5 adoption/rebuild warning](../history/development/V1_ACTIVITY_LINEAGE_IMPLEMENTATION_AND_REBUILD_NOTICE_2026-11-19.md).

## Correlation and recovery results

[Agent Operation Continuity](AGENT_OPERATION_CONTINUITY.md) adds optional bounded `work_ref`/`agent_ref` from SDK-native `_meta` or supported existing Tool arguments, never a new Agent API. Authenticated actor remains independent. Original labels are immutable on same idempotency key, and the same work label doesn't grant permissions. Existing `operation_list` gains authorization-first indexed actor/work/agent/state/time filters; `operation_get` and output retain original permissions/IDs. Typed `next_action` hints contain only safe reads/host-local review, never speculative mutations. [TC-001–TC-010](../verification/CONTINUITY_ACCEPTANCE.md) are additive to original S2 tests.

## `box_exec` and operation tools

`box_exec(box_id,argv,cwd?,guest_uid?,guest_gid?,env?,timeout_ms?,output_limit?,idempotency_key)` uses nonempty typed argv, guest-root UID 0 by default, bounded guest cwd/environment/time/output and no implicit host shell. A caller may explicitly invoke a shell **inside the owned Box**. It is a durable async mutation, with original exit/status/output obtained via `operation_get` and paginated `operation_output_get`. Nonzero observed exit is a completed failed command, not native UNKNOWN.

`operation_get(operation_id,wait_ms=0)` supports a capped 20000-ms read-only long poll; cancellation or timeout of the wait does not cancel the operation. Include a **small redacted diagnostic summary** (phase, failure classification, coverage/post-state evidence, original Tracking ID) in this result; no `diagnostic_get` tool or general host-log reader.

`operation_cancel` is a separately journaled and authorized cancellation request. Prove queued/undispatched cancellation transactionally; for active Exec attempt native stop only when supported and confirmed. Do not treat attempted cancellation as rollback or resolve UNKNOWN without evidence.

For `box_exec`, report separately: observed zero exit, observed nonzero exit, and unproven/missing exit metadata. Never default absent exit data to 0, retry arbitrary commands from PID-error text, or mask a native/transport failure behind an output-cap warning. Continued native execution/output/exit observation must survive an MCP caller disconnect; `operation_get` is a read of the durable original, not a new execution.

**Native Exec cancellation/output findings:** With `RecordOutput:true` and **no** stdout/stderr writers, the official SDK returned an Operation ID before a delayed command finished, recorded native stdout/stderr paths and preserved nonzero exit metadata. A **new SDK client connection** obtained original output via native `/logs/exec-output` using SDK `DoHTTP` (**HTTP 200**). For a detached Exec, `op.Cancel()` returned **not cancellable** and the command still ran; when a live SDK `Control` WebSocket was retained, `InstanceExecControl{Command:"signal",Signal:15}` terminated the guest command with exit **143**. Thus active Exec cancel is supported **only when the owned control connection exists and termination is independently observed**; otherwise report unsupported/not confirmed, not cancellation success. The caller's HTTP disconnect and process restart are separate from native command lifecycle. See [real probe](../history/verification/P0_SDK_LAST_GATE_RESULTS_2026-11-08.md).

## Delete lifecycle and remote failure visibility

`box_delete` confirms deletion of the **exact owned Box UUID** and all its **owned** dependent native TCP/UDP forwards and private peer grants. The backend must lock these claims against concurrent edits, journal each native cleanup phase, verify owned dependent removal and native Box absence before committing a terminal tombstone. It must never silently delete foreign network state, free uncertain UNKNOWN locks, or claim all-or-nothing atomicity across SQLite and Incus. On partial failure, keep the original operation record and expose verified remaining Box/forward state through existing read tools. Known incomplete operations finish as `FAILED` with `partial_effects=true`; ambiguous native completion remains `UNKNOWN`. For P0 the forward is an **instance-owned `proxy` device** and cannot survive as a separate native network-forward object after instance deletion; retire only verified stale local ownership claims. An orphan *network-forward object* deletion capability is conditional on a separately approved future backend; do not require it for P0.

`operation_get` returns a small, structured and redacted causal summary: current/failed step, safe native error category, observed Box/owned forward status, missing evidence and safe recovery hint, alongside version/build and original IDs. It is not arbitrary host diagnostics. Local operator doctor/journal remains an out-of-band escalation if the error cannot be safely localized from MCP. A duplicate `box_delete` with the same idempotency key **only queries the original receipt**, never re-dispatches another destructive call.

`host_status` identifies installed controller VERSION/build SHA and observed Incus version/API features. `box_get` and `port_forward_list` reflect observed native state and known stale/partial records honestly; a mere HTTP or SQLite success is not a verified live-service state.

## `box_peer_set` and native forwards

- `box_peer_set(source_box_id,target_box_id,allow,idempotency_key)` changes **only** the directional private access state of two verified owned Box UUID/incarnations. On Bridge, native ACL group selectors are unsupported, so test NIC-attached rules against **current IP bindings plus anti-spoof**; address change, reuse, absent IPv6 proof or partial rule change must fail closed. It has no CIDR/IP/port/protocol expression parameters. Native bridge/OVN/NIC safety must be proven; current effective grants are read in `box_get`. Deny foreign identities, address reuse, unsupported network enforcement and host-global ACL manipulation.
- `port_forward_create(box_id,guest_port,protocol,host_port,host_bind?,idempotency_key)` selects only TCP/UDP and verified Box targets. **LAN reachability requires explicit host LAN-IP binding and a probe from another LAN machine; host loopback defaults cannot provide it.** Host listener default is loopback when suitable; explicit public/wildcard bind requires administrator action and collision check. Use an **instance-owned Incus proxy device** as the P0 host-port backend. Network-forward objects are separate network-scoped resources, not a silent fallback; adding them requires a new, explicit topology and orphan-cleanup decision. `port_forward_list/delete` show/remove owned native claims only; never provide custom reverse proxy/URL forwarding or arbitrary target IP.
- Native private Box isolation remains default fail-closed. Native port forwarding creates an **explicitly exposed** service and must not silently broaden rights to other Boxes.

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

`box_wait_ready(box_id,idempotency_key,checks?,timeout_seconds?,work_ref?,agent_ref?)` admits a bounded OBSERVING original without holding the ordinary Box lock; checks running/exec/ipv4/ipv6, default running+exec, 1..600 seconds (default 300). Poll `operation_get.readiness`. Per-check status, deadline, observed guest exit and explicit ready only after proof. Fixed native timeout-bounded Exec, no recorded streams/user argv. UNKNOWN if probe receipt uncertain, TIMED_OUT on elapsed deadline without uncertain effect. No automatic replay. See current S4-C checkpoint.

## MCP-native file Resources (P2)

The static template `boxweave://boxes/{box_id}/{incarnation}/fs/{+path}` exposes bounded regular-file reads, not a private inventory. Modern protocol file list/read replies may include typed ResourceLinks while preserving JSON text and structured content. Follow canonical percent-encoded links; exact owned UUID, incarnation, active credential, and lifecycle/native state are revalidated for each read. A link is not authority or a snapshot. Whole-file reads are limited to 64 KiB raw / 512 KiB encoded result; text or base64 blob, no partial success. For larger files or Tools-only clients use existing `box_file_read` pages. Responses are private, no-store, zero TTL; no streaming, subscriptions, extra Tools or existing-file editing is introduced. See [P2 scope and evidence](../development/NATIVE_FILESYSTEM_P2.md).

## P3 browse/search and new targets

Strict list/stat/tree/batch_stat and filename/literal text/RE2 search report bounded coverage; incomplete scans are not proof of absence. Legacy list and read remain compatible. New directory and ordered batch creates are exclusive; one original records attempts and outcomes, with a verified prefix on collision and UNKNOWN for ambiguous effects. Batch limit 16 items / 64 KiB aggregate, existing 4096-byte safe-intent cap; credential revalidation before subsequent items. No snapshot, atomic batch, overwrite or rollback guarantee. Read modes bytes/text, lines (first_line; start_line alias), head/tail and digest accept exactly one canonical URI or box_id/path reference. Batch items support ordered mixed modes and exact owned Box references under one 64 KiB return / 32 MiB scan budget; same-Box paths and batch_read aliases remain. Partial scans and prefix digests are explicitly labelled; line coverage excludes native buffer read-ahead, which is separately charged to the scan budget. Read-only literal preview returns base/proposed digests and applied:false, not an editing receipt. No actual existing-file mutation or CAS enabled; preview retention remains separately reviewable. See [P3 evidence and open gates](../development/NATIVE_FILESYSTEM_P3.md).

## P1 observability

`box_get` accepts optional `view=metrics`, mutually exclusive with `detail=true`; omitted view preserves the basic and detail contracts. The result contains `metrics` and `observed_at` from exact InstanceFull, without native configuration. CPU usage is nanoseconds (cumulative), allocated time is nanoseconds per second, memory and disk sizes are bytes, and network fields are native cumulative counters. No instantaneous rates, host PID, addresses or history. Stopped runtime counters are omitted, while observed disk usage can remain. Unavailable state is explicit. At most 64 disks and network interfaces each; truncation is reported.

`box_log_read` takes `box_id`, `mode` (`list`, `instance`, `console`), optional `offset`, `limit`, and `log_name` only for instance. `list` defaults to 64 names, max 128; data defaults to 32 KiB, max 64 KiB; offsets are entry indices or raw byte positions, max 8 MiB. Data is base64. `log` includes next_offset, eof, coverage and observed_at; independently observed pages may rotate or change; `OFFSET_LIMIT_REACHED` is not EOF. Empty successful console output is not an invented log. Native unsupported/error is reported through standard tool errors. No host paths, log removal, or Exec output passthrough. Exact ledger and native identity checks before/after the read and final token recheck apply.

### Environment source contract (P2 candidate)

- image_list(mode=catalog/owned/detail, cursor/limit or image_id) separates operator local aliases from private publication records. Image ID is the publication original ID. image_apply(action=publish, source_box_id, idempotency_key) publishes stopped root data; delete takes image_id. Active/unresolved consumer claims block deletion. Image ownership survives source deletion.
- box_create(image_id=...) is mutually exclusive with image. box_clone(source_box_id, name, resource overrides, start, internet, idempotency_key) copies root data, not source native config or grants. Internet defaults false. The clone's original action is box_create; its operation ID also identifies its retained private intermediate image. Guest identity and nested credentials are copied as data, not rewritten. No attached volumes or snapshots are duplicated.
- box_rebuild(box_id, image=local:alias or image_id, idempotency_key) replaces root data of a stopped exact Box without changing UUID, pins or current policy. No automatic snapshot deletion, start or product rollback. Old readiness and execution evidence is historical. Preserve UNKNOWN if the exact effect cannot be proved.

Artifact import and snapshot-source selection are coordinated with P4; alias mutation/catalog acquisition are not yet advertised. Installed acceptance remains pending.
