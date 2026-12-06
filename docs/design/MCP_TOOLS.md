# Public MCP tool catalog — v1

The table below is the source-level public catalog, checked by the discovery test in [internal/control/server_test.go](../../internal/control/server_test.go). The installed server's tools/list and build identity determine what an actual client can call. See [detailed contracts](MCP_TOOL_CONTRACTS.md), [version policy](../process/VERSIONING.md) and [usage examples](../getting-started/USE_BOXWEAVE.md). For a non-API introduction, start with the [product overview](../product/PRODUCT.md).

**Continuity enhancement to existing Tools, not extra Tools:** [single design](AGENT_OPERATION_CONTINUITY.md) and [TC tests](../history/verification/CONTINUITY_ACCEPTANCE.md) extend S2 receipts and `operation_list/get/output_get` with authorized optional work/Agent correlation, structured evidence and safe next reads. Authenticated principal and untrusted label must never be confused.

**Git / Task Checkpoint scope:** MCP `tools/list` can expose `box_exec` and the generic `operation_*` Tools. An Agent must choose and call guest `git` commands through `box_exec` (or use its own external terminal), then interpret their output itself. BoxWeave does **not** advertise a Git-specific Tool, auto-detect Git commands, persist parsed Git HEAD/branch/dirty state, or write a Task Checkpoint. [The external client-owned Checkpoint contract](../development/TASK_CHECKPOINT_CONTRACT.md) records derived Git state only when an Agent/workflow explicitly collects and saves it; merely connecting to MCP does not restore such a file.

## Public catalog — 37 tools

| Tool | Kind | Contract |
|---|---|---|
| `box_create` | Mutation | Create owned Ubuntu-LTS-default agentless Linux Box from the supported image selector, owned image_id or sealed portable archive artifact_id (at most one). Typed resource tuning and description; start=true and boot.autostart=true by default; internet=true for ordinary image creation and false for artifact import; explicit false preserved. Readiness is a separate observation. |
| `volume_list` | Read | List or inspect exact independent custom filesystem volumes, attachments, native usage and observed managed volume snapshot metadata; optional Box attachment filter. |
| `volume_apply` | Mutation | Create, copy, grow, update description, attach (optionally read-only), detach or delete owned volumes; create, update metadata, restore or delete managed snapshots on detached volumes. |
| `image_list` | Read | Scoped operator local aliases or owned private images, bounded pages and observed availability. Empty catalog does not imply empty native cache; no remote download. |
| `image_apply` | Mutation | Publish an exact stopped Box or owned snapshot privately, promote a pinned local catalog image, export to a sealed Artifact, import an eligible sealed portable archive, delete an owned image, or set/clear a controller-local alias. |
| `box_clone` | Mutation | Copy stopped source or owned snapshot root data via private image into an independently owned Box with fresh network identity. |
| `box_snapshot_apply` | Mutation | Create/delete owned root snapshots or update their expiry; disk-only restore retains current Box UUID and policy. |
| `box_backup_apply` | Mutation | Create/delete portable root-only backups or export one as an independently sealed artifact. |
| `box_import` | Mutation | Import an eligible sealed instance backup, unified gzip image or verified controller-produced split image as a new independent Box with fresh native identity/policy. |
| `artifact_read` | Read | List/inspect independent image, backup or exported file artifacts; read sealed bytes inline with digest; see [archive contracts](MCP_TOOL_CONTRACTS.md#root-snapshots-backups-import-and-independent-artifacts-p4). |
| `artifact_apply` | Mutation | Begin/chunk/commit/abort/delete archive staging or from_file sealed opaque file export; ordered verified ranges and full digest. |
| `box_rebuild` | Mutation | Replace stopped Box root data from pinned local alias or owned image ID, retaining verified identity and policy. |
| `box_list` | Read | Paginated owned Box identities and current states, exact-name/status filters and explicit-ID batch with optional metrics. |
| `box_get` | Read | One exact owned Box's state/readiness/resources and effective directional private-peer grants; optional `detail=true` for a live authenticated management Actor returns native `InstanceFull` (State/Snapshots/Backups, potentially sensitive config) and `observed_at`; requires single-request native extension. Optional `include` selects independently bounded observation sections. Optional `view=metrics` returns a scoped point sample without native configuration; `view=snapshots` or `view=backups` lists owned archive children with pagination and observed availability. |
| `box_log_read` | Read | List bounded native instance log names; read bounded base64 bytes of an exact named instance log or console log. Current-stream offsets, per-data-page SHA-256, explicit EOF/coverage, no deletion or Exec output. |
| `box_update` | Mutation | Allowlisted CPU, RAM, safe disk growth, typed resource and boot options, description, supported nesting options and per-Box internet toggle. Never raw Incus configs or disk shrink. |
| `box_start` | Mutation | Start exact owned Box, or restart a running Box with `mode=restart`; call `box_wait_ready` separately. |
| `box_stop` | Mutation | Gracefully stop exact owned Box (timeout_seconds 1–600, default 30); verify native state. |
| `box_delete` | Mutation | Delete an exact owned Box; without confirmed dependencies it must already be stopped. With confirmed owned forwards/peers the original cleans those dependencies before stopping and deleting; journal per-step cleanup, preserve PARTIAL/UNKNOWN and verify no orphan exposure; no inner-controller discovery. |
| `box_exec` | Mutation | Durable async guest Exec, guest root by default, typed argv/cwd/bounded env, timeout and output; no host shell. |
| `box_wait_ready` | Observation (authenticated management Actor) | Asynchronous bounded wait for verified Running, fixed native Guest Exec and optional owned-NIC IPv4/IPv6; durable result through existing `operation_get`, not a guest-ready guess. |
| `box_file_list` | Read | Bounded list, stat, tree and batch_stat of guest entries with explicit coverage. Inline by default; optional include_resource_links. |
| `box_file_search` | Read | Bounded filename, literal text and RE2 search with metadata filters, coverage and canonical file links. Inline by default; optional include_resource_links. |
| `box_file_read` | Read | Bounded bytes/text, lines/head/tail, digest and ordered batch; canonical URI or owned Box/path. Inline by default, optional include_resource_links. Read-only literal preview, truthful partial coverage and admissible byte-page continuation; no mutation. |
| `box_file_apply` | Mutation | Exclusive new-file `create`, `mkdir`, ordered `batch_create`; text or base64. Conditional replace/delete are unsupported; see [file contract](MCP_TOOL_CONTRACTS.md#box_file_apply). |
| `box_file_transfer` | Mutation | Exact owned copy, from_artifact or durable staged upload (begin/chunk/commit/abort); bounded streaming, exclusive new file, up to 128 MiB with negotiated chunks up to 1 MiB. |
| `operation_get` | Read | Single or bounded batch original receipts with decimal-string nanosecond timestamps and typed historical resource relations, selectable sections and scoped async status with optional bounded wait_ms and structured **failing phase, sanitized native error, last observed Box/dependent resources, evidence gaps, safe recovery hint and controller build identity**. |
| `operation_list` | Read | Paginated owned operations, including UNKNOWN, with Box and typed historical resource filters. |
| `box_activity_get` | Read | `overview/issues/evidence`: Layer-authenticated bounded SQLite original/evidence readback; issues distinguish blockers and history; native_network adds bounded read-only same-Project native comparison; signed cursors; no native effects or task checkpoint. |
| `operation_output_get` | Read | Bounded/paginated guest Exec output, optional combined streams and tail, observed exit and source/retention details after reconnect. |
| `operation_cancel` | Mutation | Cancel only a proven queued-undispatched original; top-level operation_id identifies the separate cancel attempt. Detached running Exec/native work is not cancelable through the verified SDK path. No speculative undo or UNKNOWN resolution. |
| `operation_recover` | Read diagnose / reviewed mutation | Inspect/reconcile exact originals; fixed installed Project repair and explicit abandoned UNKNOWN Create plan/apply; separate durable recovery receipt with attempt operation_id for mutations only. No original replay, legacy adoption or blanket release. |
| `port_forward_list` | Read | List only native BoxWeave-owned TCP/UDP forwards and host binds. |
| `port_forward_create` | Mutation | Native Incus host listener protocol/address/port -> verified owned Box UUID (native status Running or Ready, not guest readiness)/guest port; default loopback is not LAN-reachable, explicit LAN/public bind authorized, native device verification and external reachability are separate. |
| `port_forward_delete` | Mutation | Remove verified owned native forwarding only. |
| `box_peer_set` | Mutation | Allow or revoke directional private access from exact owned source Box UUID to target Box UUID; no CIDR/IP/port/protocol policy DSL. Current Scoped candidate supports routine authenticated MCP grant/revoke; historical Legacy workflows are not current fallback. |
| `host_status` | Read | Read-only this-layer controller **VERSION/build SHA**, Incus version/API capabilities and bounded readiness, attention and Scoped capacity with no foreign host inventory. Includes stage_capacity_status and stage_capacity: verified/unknown ledger observation, logical reservations and separate filesystem observations, not physical quota proof. |

No `http_route_*`, `acl_rule_*`, `diagnostic_get`, Caddy API, generic host shell/file/Incus management or additional management transport. Read-only failures return Tracking ID + safe classified error; admitted Operation failures include diagnostic summary in `operation_get`. Detailed logs remain host-local.

## Exact native SDK mapping

Native-facing baseline tools map to tagged upstream APIs in [the original 20/20 mapping](../history/research/SDK_TOOLS_NATIVE_MAPPING_2026-11-07.md). The Go MCP SDK already supplies typed `mcp.AddTool`, Bearer auth middleware, Schema validation and tool-error handling. Incus `GetInstancePortForwardConn` is **not** persistent port publishing; `CreateNetworkPeer` is **not** a Box-to-Box ACL. Use native instance `proxy` devices and NIC-level ACL instead. Unproven native file CAS must remain UNSUPPORTED rather than simulated.

**Last pre-development SDK P0 gate actually executed:** [2026-11-08 native Incus + real HTTP MCP results](../history/verification/P0_SDK_LAST_GATE_RESULTS_2026-11-08.md). Real SDK v1.8.0 Streamable HTTP discovery (new and legacy), auth, concurrent Token isolation, body cap and request-cancel handling **PASSED**. Native Incus v7.6.0 Exec/recorded output retrieval after SDK reconnect and live control-socket SIGTERM **PASSED with limitations**; native API did **not** supply atomic file conditional replace/delete. P0 SDK research is complete, **not** a claim that the v1 runtime and all 20 tools passed.

## Shared semantics

See [security and Actor authorization](SECURITY.md), [durable operations and idempotency](OPERATIONS.md), [detailed MCP contracts](MCP_TOOL_CONTRACTS.md), [networking](NETWORK.md) and [nesting](NESTING.md). The catalog is an overview, not a second definition of their limits or safety policy.

## MCP usability refinements (PR #204)

The [detailed usability contracts](MCP_TOOL_CONTRACTS.md#mcp-usability-refinements-pr-204) define Exec argument limits, output formats and explicit created-resource IDs. See [composition contracts](MCP_TOOL_CONTRACTS.md) for #208 and later changes.
