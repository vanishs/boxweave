# v1 environment, persistent volume and observability expansion

Status: design proposal / development PR entry, not an implemented or released contract.
Baseline: v1 at 086d650d4c9f9d6c8d36b3dde5779ee276100944; Incus Go SDK v7.7.0; MCP Go SDK v1.8.0; 25 public tools; Schema 8.

## Intent

The owner requests research and subsequent development of three feature groups:
- Image, Clone, Snapshot, Rebuild, Backup and Import.
- Independent persistent Volume.
- Instance Logs, Console Logs and Metrics.

Prefer native Incus capabilities and coherent agent workflows rather than exposing every SDK method. Reuse the existing operation, activity, recovery, file-transfer and ownership infrastructure where it fits. Keep existing Box, Net and File capabilities intact. This proposal authorizes no unrelated host administration, network redesign, release or implementation in this documentation-only commit.

## Working guidance: lightweight, evidence-driven

The owner explicitly requests minimal and flexible development guidance because previous development stalled behind opaque or accumulated constraints.

This document is a design aid, not a new policy layer. Its suggestions, stage boundaries, API shapes, defaults, driver assumptions, and test examples are adjustable as evidence emerges. Do not treat a historical failure, incidental lab topology, missing optional helper, documentation inconsistency, or a speculative risk as a blanket prohibition or a prerequisite to starting unrelated work. No mandatory recursive reading, BDH optimization, repeated approval of routine in-scope work, or fixed R0–R5 checklist is introduced here. Use ordinary supported tools and the smallest suitable authorized experiment. A successful native experiment is useful evidence for the behavior and environment actually demonstrated; a failure calls for investigation of the original error, not an automatic permanent exclusion.

If a path is blocked, record the exact operation, error/refusal, evidence, affected scope, and the next viable step; continue independent authorized work. Distinguish a real authority/safety boundary, a product invariant, an implementation bug, an environmental limitation, a missing tool, and an optional design preference. Do not disguise one as another. Preserve existing repository authority and safety boundaries, exact resource ownership, isolation, and durable original effects; do not bypass actual refusals or claim untested behavior. No additional security or process policy is invented by this plan. Discuss only material owner decisions that cannot be resolved by evidence or reasonable reversible defaults. Keep design changes and test evidence close to the implementation, and consolidate documentation instead of multiplying historical rules.

## Candidate tool catalog

A starting point is 35 public tools (25 existing + 10 new). The number is a proposal to review in P0, not a quota. Prefer separate tools for distinct high-impact workflows and coherent typed mode variants for related actions. Avoid a generic Incus API passthrough.

| New tool | Candidate modes / intent | Native SDK seam |
|---|---|---|
| image_list | catalog, owned, detail | GetImages, GetImage, GetImageAliases, GetImageAlias |
| image_apply | publish, import, delete, alias | CreateImage, CopyImage, DeleteImage, CreateImageAlias, UpdateImageAlias, DeleteImageAlias |
| box_clone | new Box from owned Box or snapshot | CopyInstance, CopyInstanceSnapshot, CreateInstance with copy source |
| box_snapshot_apply | create, delete, restore | CreateInstanceSnapshot, DeleteInstanceSnapshot, UpdateInstance (Restore, DiskOnly) |
| box_rebuild | reinitialize existing Box root filesystem from image | RebuildInstance, RebuildInstanceFromImage |
| box_backup_apply | create, export, delete | CreateInstanceBackup, GetInstanceBackupFile, CreateInstanceBackupStream, DeleteInstanceBackup |
| box_import | new Box from managed backup artifact | CreateInstanceFromBackup |
| volume_list | list, detail, attachments, usage | GetStoragePoolVolumes, GetStoragePoolVolume, GetStoragePoolVolumeState |
| volume_apply | create, resize, attach, detach, delete, copy | CreateStoragePoolVolume, UpdateStoragePoolVolume, DeleteStoragePoolVolume, CopyStoragePoolVolume, UpdateInstance |
| box_log_read | list, instance, console | GetInstanceLogfiles, GetInstanceLogfile, GetInstanceConsoleLog |

Candidate extensions to existing tools:

| Existing tool | Proposed extension |
|---|---|
| box_create | select owned image ID / immutable fingerprint alongside existing catalog choice |
| box_get | bounded typed snapshot/backup lists, metrics, attached volumes; preserve existing detail semantics |
| box_list | optional bounded metrics summary if efficient |
| box_file_read / box_file_transfer | explicit managed artifact references for archive transfer, if this fits current transfer semantics; evaluate a dedicated artifact read/transfer interface if it is clearer |
| host_status | scoped resource/capacity and capability summaries |
| operation_get/list/output_get/cancel/recover, box_activity_get | reuse applicable receipts, evidence, progress and recovery, not a second operation system |

P0 should compare this catalog against a smaller alternative: a typed source variant of box_create for image/clone/import, or separate read tools for large snapshot/backup collections if box_get becomes unwieldy. Select based on schema clarity, agent discoverability, destructive annotations, pagination, and native semantics, not a predetermined count. Use explicit discriminants, bounded fields, stable resource IDs and actionable errors. Keep shared idempotency/work correlation conventions. Check the current Go MCP SDK support for conditional schemas and mode-level semantics; if mixed modes would give misleading tool-level annotations, split or conservatively annotate them.

## Environment workflows

### Image
Publish an owned Box or snapshot using CreateImage with ImagesPostSource of type instance or snapshot; inspect actual stopped/running requirements. Import from a managed image artifact or supported image catalog using the appropriate native path. CopyImage is a remote image operation and is not a generic same-server duplicate. List owned images separately from public catalog/cache; keep ownership independent of alias, resolve mutable aliases to immutable fingerprints for original intent. Reuse the existing source resolver where appropriate. Candidate default: private images, explicit alias handling, reviewed image provenance and no arbitrary host-file source. Investigate native image project feature, restricted permissions, shared cache behavior, fingerprint deduplication and deletion while in use. Do not present ordinary cached base images as owned published images.

### Clone
Create a new owned Box from a Box or snapshot, with optional resource overrides and start choice. CopyInstance constructs a request from the source's writable configuration: evaluate safe native copy using an explicit target configuration/source or alternative native path. New incarnation, own network/address/ACL binding and verification before start; peer grants and port publishing are not inherited. Investigate guest filesystem identity and nested-controller state copied by clone; make the supported semantics explicit rather than claiming arbitrary nested environments are independently portable. Source running consistency, attached volumes, snapshots, resource admission and remote-operation target receipt are experiment topics. Reuse existing Scoped create/recovery lifecycle when possible.

### Snapshot
Create, inspect, delete and restore owned snapshots; investigate expiration and rename only if useful. SDK restore is UpdateInstance with InstancePut.Restore and DiskOnly, not a separate RestoreInstance method. Verify the actual effect of DiskOnly on current native configuration, network identity, root disk and attached volume data. Prefer a disk-only candidate first; do not assume stateful restore or implicit rollback of controller metadata is supported. Decide whether stopping is necessary using actual native behavior. Restore is distinct from rolling back the BoxWeave product version.

### Rebuild
Use RebuildInstance or RebuildInstanceFromImage; preserve the existing Box identity and verified configuration when supported. Investigate native stopped-instance and snapshot restrictions and report conflicts without automatically deleting snapshots. Do not silently substitute delete/create or claim that attached volume data is reinitialized. Clarify readiness and stale guest execution/file evidence after root filesystem replacement.

### Backup and Import
Distinguish native instance backup metadata from a separately exported artifact. CreateInstanceBackup / GetInstanceBackupFile provide native backup and export; direct streaming (CreateInstanceBackupStream) depends on direct_backup extension and has different receipt semantics. CreateInstanceFromBackup accepts backup Reader, pool/name and config/device overrides with extension checks. Research how to validate archive metadata and enforce the new target's approved configuration before any native import effect; no blind adoption of foreign resources or inherited network identity. Import produces a new Box, not product rollback. Portable backup format is the initial preference, not a universal storage-driver requirement. Verify instance_only, root_only and attached volume coverage. Exported artifact should be usable after source deletion, subject to its own ownership/retention; native backup attached to source is not equivalent. Consider bounded staged artifact transfer, checksum, quota, resume, expiration, cleanup and readback using the PR #202 transfer infrastructure; avoid creating a second unrelated transfer engine.

## Volume workflows

Start by researching native custom filesystem volumes in the selected pool. Create/list/inspect/resize/copy/delete use storage volume SDK methods; attach/detach use controlled instance disk-device updates with exact volume identity and verified target. A volume's lifetime is independent of a Box; ordinary Box deletion should not implicitly destroy separately owned data. Show attachments and dependency conflicts, and preserve volume data on detach. Evaluate a simple single-writer/single-Box default against actual native multi-attach support and use cases rather than imposing a blanket permanent rule. Use guest mount path and resource ID, not arbitrary host paths or raw device configuration. Investigate driver quota support, idmap, stopped/running attach behavior, and how native synchronous effects fit durable receipts. Volume snapshot/backup/import, direct volume file access, block/ISO/S3 are not requested initial features; evaluate extensions only if needed to make the requested workflows coherent.

The environment and Volume groups share a data-consistency question: establish explicit include/exclude semantics for attached volumes in clone, snapshot, rebuild, backup and import. Incus backup flags, dependent volume behavior and actual driver support need native verification. Report the actual coverage; do not assume all Box data is archived. Do not duplicate or share writable volumes implicitly.

## Logs and Metrics workflows

Use box_log_read for bounded, read-only native instance log listing/reading and console log reading, using named native log entries scoped to an exact owned Box. Reuse offset/limit/tail or cursor conventions where meaningful; report rotation, truncation and unavailable logs truthfully. Preserve the separate existing operation_output_get semantics for Exec output. No generic host log browsing or log deletion is needed for this feature.

GetInstanceFull already provides some state; evaluate GetInstanceState and GetMetrics for structured per-Box CPU, memory, storage, network and process counters with observation time, units, availability and scope. GetMetrics returns Prometheus text and may cover multiple instances; prove project/instance scoping and filter to verified owned identities before returning data. Distinguish counters from rates and samples from historical time series. Do not require a separate monitoring stack. GetStoragePoolResources and GetServerResources may provide useful bounded capacity context; avoid disclosing unrelated host or tenant inventory. Prefer existing box_get / box_list / host_status if response shape and cost remain appropriate.

## Shared implementation questions

- Resource model: propose independent IDs and lifecycle for image, volume, backup artifact and snapshot references; exact native identity, provenance, dependencies and deletion semantics. Schema 9 is a candidate only. Owner's existing fresh-install policy means no legacy schema migration or BoxWeave version rollback work is requested. Confirm current release/installation contract before editing.
- Native capability: use actual installed Incus version, extensions, restricted user Project features, supported SDK behavior and storage driver evidence. SDK presence alone does not prove runtime authorization/support. Prioritize the currently supported dir setup, but accept demonstrated other environments within their actual scope; do not introduce a driver gate merely because a historical experiment failed.
- Durable effects: reuse existing idempotent admission, tracking/operation IDs, reconciliation, progress and exact poststate checks; native sync responses, remote operation target IDs and direct streams need honest evidence. Unknown original effects are not safe to blindly replay.
- Resource/operation relationships: handle source/target concurrency and deletion dependencies across Box, snapshot, image, volume and artifact without a parallel control plane.
- Tool design: verify MCP discovery, strict typed input, response budgets, pagination, identity and understandable errors. Avoid inventing additional mandatory workflow layers.

## Flexible delivery sequence

Each block can be completed in a coherent run; combine overlapping tasks and adjust order as evidence warrants. P0 is focused research and decisions, not an obligation to finish every experiment before independent work can start.

| Phase | Outcome |
|---|---|
| P0 | Confirm SDK semantics and practical native capabilities; settle tool catalog, resource/schema model and key cross-feature decisions. Small focused native probes where useful. |
| P1 | Logs and Metrics, including scoped reading and existing-tool integration. |
| P2 | Image, Clone and Rebuild; share native creation and identity lifecycle. |
| P3 | Volume lifecycle, attachment and data coverage contract. |
| P4 | Snapshot, Backup, Import and artifact transfer; incorporate actual Volume interaction. |
| P5 | Integrated verification, documentation reconciliation and release-readiness report (not release approval). |

Use relevant focused unit/contract tests and native experiments, then integrated tests for implemented behavior. Example scenarios: publish -> create; clone -> independent network identity; snapshot -> change -> restore with current policy; backup -> export -> source deletion -> import; attach -> write -> detach -> reattach; stopped/startup-failure logs; metrics without foreign exposure; duplicate idempotency key, transport interruption, and ambiguous native outcome. These are illustrative acceptance scenarios, not new procedural gates. Report PASS only for demonstrated behavior; give concrete missing evidence and continue independent work when blocked.

## Sources and current evidence

- [Incus v7.7.0 client interfaces](https://github.com/lxc/incus/blob/v7.7.0/client/interfaces.go)
- [Instance SDK implementation](https://github.com/lxc/incus/blob/v7.7.0/client/incus_instances.go)
- [Image SDK implementation](https://github.com/lxc/incus/blob/v7.7.0/client/incus_images.go)
- [Volume SDK implementation](https://github.com/lxc/incus/blob/v7.7.0/client/incus_storage_volumes.go)
- [Native instance API types](https://github.com/lxc/incus/blob/v7.7.0/shared/api/instance.go)
- [Native backup API types](https://github.com/lxc/incus/blob/v7.7.0/shared/api/instance_backup.go)
- [Current MCP catalog](../design/MCP_TOOLS.md), [contracts](../design/MCP_TOOL_CONTRACTS.md), [operations](../design/OPERATIONS.md), [network](../design/NETWORK.md).
- Source seams: internal/native/box.go, box_detail.go, image_source.go; internal/control/box_tools.go, file_transfer_tools.go; existing Scoped create/delete and file transfer state machinery.

The preliminary research inspected tagged SDK definitions and selected product source files. It is not an exhaustive call-site audit or a native acceptance result. Tool names/count, Schema 9, artifact model, driver choices, and phase order are proposals for evidence-driven refinement. Existing canonical product contracts remain unchanged until the approved implementation updates them.
