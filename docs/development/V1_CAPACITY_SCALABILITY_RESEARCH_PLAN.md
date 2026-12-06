# BoxWeave v1 — product reliability, usability and long-running scalability

Status: P0 research and the justified current-policy P1–P7 implementations completed in [#216](https://github.com/vanishs/boxweave/pull/216), incorporating [#217](https://github.com/vanishs/boxweave/pull/217). Baseline: v1 at `ad10f238268489fd817608833a860edefd76a3e3` (after #235); #215 has merged. The [P8 consolidated acceptance and remaining decisions](V1_CAPACITY_SCALABILITY_P8_ACCEPTANCE.md) records exact accepted code head, CI evidence, limitations and merge/release distinction. The research checkpoints below are historical, not open tasks. This does not authorize the deferred capacity/architecture proposals or publication.

This is the consolidated plan and historical record for both former PRs. The [RC21 evidence and original R1–R6 findings](RC21_PRODUCT_FOLLOWUP_RESEARCH.md) retain the detailed sources, receipts, observed constraints, investigation alternatives and acceptance ideas. Its original phase sequence is historical, superseded by the implementation outline below. Read only the sections relevant to the task. Historical source observations must be rechecked on the current candidate.

## Goal

Improve long-running product reliability, recoverability, MCP/CLI usability and measured workload performance. Identify arbitrary historical hard-coded limits that unnecessarily restrict real workloads or make a healthy long-running installation eventually unusable. Prefer useful capacity controls, native streaming and scalable observation rather than simply increasing every constant. The owner suggested 2 TiB Artifacts as a potential target; treat it as a research question, not a pre-approved implementation value or performance guarantee.

**P0 is investigation only.** Read sources, official documentation, SDK contracts, historical decisions and runtime capabilities; use temporary scripts and isolated Box experiments to establish facts. Do not implement product changes, change defaults, introduce new configuration/API contracts or modify CI in P0. Develop later based on the evidence and actual cost/benefit. Research need not run full CI.

This plan is guidance, not a new development gate. Adapt the proposed phases, combine related investigations and skip temporarily blocked experiments while continuing independent work. Do not add mandatory process, coverage thresholds, documentation traversal, approval workflows or new release gates. Use existing BoxWeave tests and the optional #215 coverage suite where useful, but neither is a prerequisite for investigation or subsequent development. Preserve real resource ownership, authorization, accurate operation evidence and existing native protection.

## 1. Starting inventory (source observations, not final recommendations)

These are representative findings from the preliminary v1 source scan. P0 should verify exact definitions, all callers and mode-specific semantics against the current branch and installed candidate. Page size, work budget, resource lifetime quota, concurrent reservation and immutable audit history are different things. A limit may be necessary even if Incus/MCP has no equivalent. A fixed default is not necessarily a hard capacity cap.

### A. Artifact, file transfer and time budgets

| Limit | Observed v1 value | Research question |
| --- | --- | --- |
| Artifact archive size | 2 GiB | Larger configurable limits; 2 TiB scenario; exact native/export/import paths |
| Artifact reserved bytes per layer | 8 GiB | Reservation accounting, actual storage filesystem and headroom, concurrent/temporary copies |
| Managed Artifact count | 16 | Configurable object/inode/ledger budget; distinguish OPEN, SEALED, deleted, unresolved |
| Artifact upload ranges/attempts | 8192 | Derive feasible plan and bounded retry budget; avoid millions of per-chunk ledger operations |
| Artifact upload chunk | 1 MiB | Keep request/response bounds; research efficient larger data path |
| Artifact read page | 128 KiB | Keep inline budget; distinguish complete transfer from individual read |
| File transfer size | 128 MiB | Larger streamed copy/stage/from_artifact paths; file Artifact uses separate transfer cap |
| File transfer reserved bytes | 256 MiB | Configurable staging space and concurrent admission; inspect actual scope |
| Unreleased transfer stages | 16 | Separate active concurrency from retained/terminal objects |
| File transfer attempts | 4096 | Feasible plan, default chunk 64 KiB vs explicit 1 MiB, bounded failure attempts |
| File upload lifetime | 1 hour from begin | Activity-based expiry/renewal without losing original evidence |
| Native guest transfer session | 2 minutes | Actual end-to-end, inactivity and cancellation semantics |
| Artifact worker default | 2 minutes | Full digest I/O and resumable verification feasibility |
| Artifact export worker default | 15 minutes | Progress, storage speed, cancellation and interrupted finalization |

Sources: [artifact_ledger.go](../../internal/state/artifact_ledger.go), [artifact_export.go](../../internal/state/artifact_export.go), [artifact_worker.go](../../internal/state/artifact_worker.go), [file_transfer_stage_io.go](../../internal/state/file_transfer_stage_io.go), [file_transfer_reservation.go](../../internal/state/file_transfer_reservation.go), [file_transfer_copy.go](../../internal/native/file_transfer_copy.go), [artifact_tools.go](../../internal/control/artifact_tools.go). The earlier [environment plan](../history/development/V1_ENVIRONMENT_VOLUME_OBSERVABILITY_PLAN.md) described the archive limits as provisional candidate limits, not measured native or physical quota limits.

The current 1 MiB upload / 128 KiB read sizes imply 2,097,152 upload chunks / 16,777,216 read pages for a 2 TiB object, without retries. Increasing only ArtifactMaxBytes cannot make this workload practical. Check how native same-layer operations bypass inline relay, how begin/chunk/commit journals grow, and where the existing separate file-transfer cap applies. Export reservations presently reserve conservative maximum bytes; do not multiply that value without examining admission/accounting.

### B. Image, Backup and archive parsing

| Limit | Observed | Research question |
| --- | --- | --- |
| Image Promote / split archive size | 2 GiB | Coordinate with archive and staging budgets; separate native format validation |
| Expanded backup/archive budget | 16 GiB | Protect decompression, available space, logical and physical sizes; do not infer from target disk alone |
| Archive entry count | 500,000 | Scalability for many small files; bounded parser, inode and memory budget |
| Backup metadata | 1 MiB | Actual supported native format/metadata sizes; retain unless evidence warrants change |
| Split image metadata | 16 MiB | Same; distinguish metadata parsing from payload streaming |
| Promote concurrency | one per controller process | Investigate memory, temporary files and native concurrency before changing |

Sources: [backup_image.go](../../internal/native/backup_image.go), [image_promote.go](../../internal/native/image_promote.go), [image_split.go](../../internal/native/image_split.go), [environment_images.go](../../internal/state/environment_images.go), [archive_children.go](../../internal/state/archive_children.go). Preserve path, archive format, root-only import semantics and ownership validation. A sealed digest is not proof of valid archive content. An expanded limit is not itself a physical quota; compressed size, filesystem contents and temporary projection may all differ.

### C. File observation and MCP response size

| Limit | Observed | Research question |
| --- | --- | --- |
| File read start offset | 1 GiB | Can bounded pages address the entire file with checked 64-bit offsets? |
| Search/line/digest scan budget | 32 MiB | Continuation and complete streaming digest; correct partial-coverage semantics |
| File directory scan | 4096 entries | SFTP ReadDirContext buffers whole directory; examine SDK/server behavior and streaming/cursors |
| Tree/search depth | 16 | Configurable bounded depth/continuation; avoid unbounded recursion |
| File read single/aggregate response | 64 KiB raw | Preserve small bounded pages; investigate useful tuning |
| File preview file size | 64 KiB | Likely useful default/protection; justify change by actual workload |
| Native MCP Resource file read | 64 KiB | Keep bounded by default; not intended as general large-file transfer |
| File list/workflow wire budget | 512 KiB | Account for structured and text duplication; preserve inline response bound |
| File session timeout | 30 seconds | Distinguish per-call time from long streaming work |
| Batch read/stat | up to 16 items | Efficiency tuning only; not resource capacity |

Sources: [file_workflow.go](../../internal/control/file_workflow.go), [file_read_workflow.go](../../internal/control/file_read_workflow.go), [file_browse_search.go](../../internal/control/file_browse_search.go), [file.go](../../internal/native/file.go), [file_observation.go](../../internal/native/file_observation.go), [file_directory.go](../../internal/native/file_directory.go), [file_preview.go](../../internal/control/file_preview.go), [file_resources.go](../../internal/control/file_resources.go). A page limit alone is not an obstacle if complete continuation works. MCP pagination for protocol lists does not automatically provide cursors for arbitrary tool-specific scans; design those explicitly if helpful. Preserve ResourceLink opt-in behavior.

### D. Box, Volume and scoped networking

| Limit | Observed | Research question |
| --- | --- | --- |
| Box count per Project | 1024 | Native capacity, address pool, allocator, ACL compilation, full audit, resource quotas and maintenance scale |
| Box CPU | 1–64 | Native limits.cpu semantics and administrator/project policy; avoid equating configured entitlement with physical allocation |
| Box memory | 128–262144 MiB | Native memory limits and project aggregate quota; sensible configurable bounds |
| Box root disk | 2–2048 GiB | Native storage capabilities, units, project policy and quota attestation |
| Volume create/resize | 1–2048 GiB | Native pool/backend/project policy; preserve grow-only product semantics unless separately justified |
| Retained Peer directions | 32 | Includes retained/revoked records; not just currently active ACL edges |
| Retired scoped identities | 8192 | Long-running churn; safe identity retention/reuse and scalable audit |
| Peer policy history | 8192 | Immutable root policy chain, future revoke headroom, safe checkpoint/compaction study |

Sources: [networklimits/limits.go](../../internal/networklimits/limits.go), [peer_history.go](../../internal/networklimits/peer_history.go), [network_peer_scoped_stage.go](../../internal/state/network_peer_scoped_stage.go), [network_peer_scoped_apply.go](../../internal/install/network_peer_scoped_apply.go), [scoped_identity_capacity.go](../../internal/state/scoped_identity_capacity.go), [box_tools.go](../../internal/control/box_tools.go), [network_scoped_create.go](../../internal/state/network_scoped_create.go), [volumes.go](../../internal/state/volumes.go). Do not confuse policy-audit limits with available addresses or native resource count. The current history admission reserves future revoke events for live directions; retain equivalent ability to revoke, even at capacity. Do not delete audit/identity history simply to free a slot. Investigate existing supported native and durable checkpoints before proposing a new mechanism.

### E. Logs, diagnostics, maintenance and history

| Limit | Observed | Research question |
| --- | --- | --- |
| Exec output public read budget | 16 MiB per stream | Native output may be larger; continuation and offset semantics, retention separate |
| Instance/console log offset | 8 MiB | Native log reader, rotation, seek/stream support and bounded response |
| Log/output page | 64 KiB | Reasonable individual response bound |
| Diagnostic DB + WAL copy | 32 MiB aggregate | SQLite consistent snapshot under current lock, alternatives without prolonged writer freeze |
| Diagnostic lock budget | 2 seconds | Preserve responsiveness; avoid simply inflating file cap |
| Maintenance individual row sets | 8192 | Retired identities, pending originals, Peer/Forward evidence; bounded complete iteration |
| Maintenance summary | 100,000 rows / 64 MiB | Stream deterministic digest or safe snapshot; check every dependent lifecycle path |
| Recovery original history scan | 1024 | Evidence completeness, efficient query/cursor or streaming; distinguish real admission limit from scan refusal |
| Operation batch / waits | 16 / 20 sec | Reasonable per-request defaults; tune separately from total duration |
| List pagination | commonly 20–100, tool-specific | Keep; investigate only if inefficient or incomplete |

Sources: [box.go](../../internal/native/box.go), [box_logs.go](../../internal/native/box_logs.go), [diagnostic_snapshot.go](../../internal/state/diagnostic_snapshot.go), [maintenance_observe.go](../../internal/state/maintenance_observe.go), [diagnostic_recovery.go](../../internal/state/diagnostic_recovery.go), [mcp_ux.go](../../internal/control/mcp_ux.go). Investigate forward/upgrade digest, delete dependency, GC, repair, startup and uninstall paths for related hard-coded limits not yet enumerated. A 32 MiB database file is not necessarily a limit on normal SQLite operation; it is a bound on this diagnostic snapshot path. Trace precisely which caller refuses and what remains possible.

## 2. P0 — deeper research only

P0 should use the above inventory and the retained RC21 findings as starting hypotheses, not a predetermined solution. Reconcile the post-#215/#235 source and installed candidate; distinguish confirmed behavior, observed constraints, test-harness issues and hypotheses. The useful deliverable is a grounded decision table with code paths, external contract evidence, representative measurements, tradeoffs and recommended changes or retention. No implementation commits in this phase; research notes, scripts and measured evidence may be saved.

### P0.1 — complete source and history audit

Search all relevant production Go, schema/SQL, Python install/maintenance, CLI, configuration and documentation, not just the obvious constants. Identify hard admission, native call, request/response, offsets, aggregate bytes/counts, concurrency, history, time and cleanup limits. Trace their use across MCP schemas, Control, State, Worker, Native, root-local/CLI, recovery and install/upgrade. Check whether a constant is already configurable, mode-specific, a default, a real technical constraint, a defensive budget or a historical provisional cap. Link exact file/line and candidate revision; review earlier decisions and tests. Classify each as keep, tune/configure, replace with scalable algorithm, remove redundant cap, or unknown/needs evidence. Search for conflicting caps and duplicated validations.

### P0.2 — Incus, MCP, Linux/storage, SQLite and SDK research

Use the official docs and version-matched source. Pin the actual Incus and MCP Go SDK versions used by the v1 candidate; check native extension availability and storage backend differences. The following are research starting points, not claims that every feature is already supported by BoxWeave:

- [Incus Project configuration](https://linuxcontainers.org/incus/docs/main/reference/projects/), [instance options](https://linuxcontainers.org/incus/docs/main/reference/instance_options/), [storage](https://linuxcontainers.org/incus/docs/main/explanation/storage/), [Btrfs driver](https://linuxcontainers.org/incus/docs/main/reference/storage_btrfs/), [API](https://linuxcontainers.org/incus/docs/main/rest-api/), [Incus source](https://github.com/lxc/incus).
- [MCP 2025-11-25 specification](https://modelcontextprotocol.io/specification/2025-11-25), [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools), [resources](https://modelcontextprotocol.io/specification/2025-11-25/server/resources), [transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [pagination](https://modelcontextprotocol.io/specification/2025-11-25/server/utilities/pagination), [official Go SDK](https://github.com/modelcontextprotocol/go-sdk).
- [SQLite online backup API](https://www.sqlite.org/backup.html), [WAL](https://www.sqlite.org/wal.html), [limits](https://www.sqlite.org/limits.html), [pkg/sftp](https://github.com/pkg/sftp), [Go io](https://pkg.go.dev/io).

Compare native export/copy/migration/import with existing BoxWeave streaming, raw byte bounds and JSON/Base64 overhead. Do not assume the MCP specification defines a general file upload endpoint, native cross-Project copy grants ownership, or native quotas automatically cover BoxWeave staging directories. Investigate how real application storage budgets, sparse files, decompression and filesystem free-space accounting interact. Check numerical representation in Go int64, SQLite INTEGER and JSON clients, not just one constant.

### P0.3 — quick isolated experiments

Use owned disposable Boxes or existing authorized isolated nested labs. Prefer cheap representative probes, small generated fixtures, synthetic metadata/ledger histories, source-equivalent Go harnesses, and native SDK/CLI measurements as appropriate. Keep experiments tied to actual Go implementation where behavior depends on BoxWeave. Python is suitable for quick data generation, protocol comparisons or measurement, not a substitute for proving Go product semantics. Use actual storage availability to select test sizes; large-capacity arithmetic/sparse-file probes are not proof of full physical TB data transfer. Avoid filling shared disks, disturbing existing development environments or changing live host protections. There is no need to allocate 2 TiB just to discover basic implementation bottlenecks.

Suggested investigations:
- Measure hash/copy/verify throughput and allocations with bounded fixture sizes; test offset arithmetic around 1 GiB/2 GiB/2 TiB via sparse or synthetic data where meaningful. Measure logical size separately from actual disk consumption.
- Compare same-layer native Export/Import/Copy vs staged MCP chunks; measure bytes, calls, Operation/SQLite/WAL growth and timeout paths. Model projected TB workloads and identify which mechanism actually needs redesign.
- Inspect native archive validation, entry and metadata limits; test small controlled valid/invalid archives, not extreme hostile resource consumption. Identify independent expanded-byte, entry, disk and metadata budgets.
- Exercise directory and file paging, search/digest coverage, log offsets and rotation; determine whether continuation is real or merely reports truncation.
- Model Project Box/Peer churn with synthetic owned ledger/audit fixtures; inspect actual allocator/address bounds, retained-direction counts, revoke headroom and root policy replay. Test representative small native topology in an isolated Project; no need for thousands of real Boxes solely to validate arithmetic.
- Generate synthetic disposable SQLite histories and compare current diagnostic/maintenance queries, lock duration, consistent snapshots and digest equivalence. Measure whether larger healthy databases actually prevent Doctor/Recover/upgrade/uninstall, and identify feasible alternatives. Keep production history untouched.
- Compare configuration/default changes against existing operations, interrupted uploads, retained receipts and recovery/restart. Distinguish what needs migration from values that can simply be runtime policy.

### P0.4 — integrated reliability and usability investigations

Use the retained R1–R6 evidence file for exact source paths, original operation IDs and acceptance alternatives:

- R1: quantify whole-Box Exec output GC barriers, retained bytes after reviewed release and unrelated originals. Preserve uncertain-effect fences, protected siblings, original receipts, native file truth and immutable audit. Evaluate narrower fences only with actual concurrency and recovery evidence.
- R2: consolidate network capacity/history research with existing H4B exact-tuple reclaim/checkpoint proposals. Quantify retired identity/address holds and revoke headroom, not just active Box count. No silent reuse, bridge resize or history truncation.
- R3/R4: inventory MCP/CLI operation receipts and command outcomes, wait/progress, diagnostic/recovery instructions, and client interpretation. Distinguish terminal durable settlement from actual guest exit; preserve existing operation identity, cancellation and isolation.
- R5: investigate alias-only local image discovery and cache visibility; verify ownership, usability and compatibility before changing enumeration or import behavior.
- R6: profile archive/image/snapshot/backup operations with the same fixtures and independent stage timings; combine with transfer and storage-budget research instead of duplicating benchmarks.

### P0.5 — conclusions and revised plan

Record exact sources, current cap and unit/scope, observed test parameters and outcomes, whether the constraint is native/protocol/application-specific, consequences of removal, alternative choices, compatibility and effort. Document untested scale and blockers explicitly. Rank findings by real user impact, not by numeric size. Decide which changes are justified, which are low-value and which should stay unchanged. Update the implementation outline below based on P0 evidence. If a particular area needs more evidence, continue other research without inventing PASS. P0 is not an instruction to implement fixes during investigation.

### P0 working decisions (research checkpoints, not implementation approval)

Evidence baseline: candidate source `96b9eb4eed328cf7d8aa1fb1267d6100b89ff355`, post-#235 v1 `ad10f238`. See [checkpoint 1](https://github.com/vanishs/boxweave/pull/216#issuecomment-7437122453) and [checkpoint 2](https://github.com/vanishs/boxweave/pull/216#issuecomment-7439982647). Keep the original phase scope; refine the following decisions as Go/native measurements become available.

| Priority / phase | Working design decision | Proof still needed |
| --- | --- | --- |
| High / P1 GC | Separate the active uncertain native effect from reviewed-release history; retain the original/stream tombstone and protected sibling. Current candidate selection AND preparation check the whole Box UUID. | Exact native original/sibling/other-original cleanup; concurrent lifecycle and crash/review tests. No removal of the broad fence without equivalent protection. |
| High / P1 diagnostic | Separate live consistent ledger observation from cold/offline recovery. Compare a read transaction for a deterministic streamed observation with incremental backup when a materialized snapshot is needed. Retain the existing safe offline path until equivalence is demonstrated. | Pinned Go driver transaction/VFS behavior, source identity and permissions, cancellation, WAL growth and lock/IO budget; larger ledgers and exact existing witnesses. |
| High / P2 network | Keep independent active address, retired identity, direction and Root history budgets; preserve future revoke headroom. Explore exact tuple reclaim before authenticated compaction. | Bounded native reclaim/packet and rollback proof; owner decision for changed reuse semantics. |
| Medium / P3 UX | Preserve old receipt fields and durable Operation/guest outcome distinction; evaluate an additive canonical receipt locator and actionable next step, including read-only progress if native evidence exists. | Wire matrix, SDK/client compatibility, original/cancel/recovery IDs and missing evidence handling. |
| Medium / P4 bulk data | Prefer existing native streaming paths for same-layer copy/import/export. Keep MCP pages bounded; study an authenticated, resumable data-plane alternative only if existing paths cannot meet measured use cases. | Source inventory of all reservations, partial writes, timeout and cleanup; bounded native roundtrip, failure recovery and measured scaling. |
| Medium / P5 archive and file/log | Measure per-stage bytes/time before choosing optimization. Keep separate compressed, expanded, metadata and entry budgets; distinguish seek offsets from response page size. | Archive roundtrip/profile, stable file identity and continuation, negative validation and cancellation tests. |
| Lower / P6 catalog | Start with useful scoped discovery/default-image guidance. Do not infer ownership from cache or expand raw inventory by default. | Compare empty catalog, default cache, exact pinned alias promotion and expiry behavior. |
| Evidence-driven / P7 | Separate configured entitlement from physical quota and controller staging budget. Keep existing values unless an actual workload or contradictory validation warrants change. | Native project/pool capability, units, schema/CLI parity and migration tests. |

#### Archive and transfer dependency chain

- `internal/state/artifact_export.go:37–55` reserves maximum archive bytes for pending exports (file Artifact uses the lower transfer maximum); `executeArtifactExport` defaults to 15 minutes and writes through a bounded hashing writer. `internal/state/artifact_worker.go:88–136,253–307` defaults to two minutes and verifies full staged file identity, size and digest at commit/import. Raising an admission constant alone does not scale verification.
- `internal/native/image_export.go:14–108` stages/copies native image data and validates export fingerprints. `internal/native/image_split.go:82–112,142–196` verifies split-envelope/root digests and uses section readers. `internal/native/backup_image.go:95–301,371–461` validates portable archive contents and streams generated publication data to Incus; `image_promote.go:12–90` separately caps staged promotion bytes. Hash/read passes serve different integrity and provenance purposes: instrument bytes and monotonic elapsed time per stage before deciding whether any pass is redundant.
- `internal/state/file_transfer_reservation.go:60–100` counts unreleased stages and reserved bytes across the controller store, not a project-filtered SQL sum. P4 must explicitly document that scope and distinguish it from Artifact project reservation, actual filesystem free space and native Project quota. No silent conversion of retained stages into available capacity.
- Workload model: at 1 MiB per upload, 2 TiB requires 2,097,152 chunks; at 128 KiB per read, 16,777,216 pages. The existing 8192 attempts would permit only 8 GiB even if the size cap changed alone. A 2 TiB whole-object hash in 120 seconds would require approximately 17,476 MiB/s. These are arithmetic lower bounds, not measured throughput or a capacity commitment.

#### Dependency and runtime research

The source pins Incus v7.7.0, MCP Go SDK v1.8.0, go-sqlite3 v1.14.53 and pkg/sftp v1.13.13. The [SQLite backup contract](https://www.sqlite.org/c3ref/backup_finish.html) permits short source read locks and restarts on writes from another connection; [WAL semantics](https://www.sqlite.org/wal.html) require attention to checkpoint starvation during a long reader. A previous bounded Python experiment suggests a pinned read transaction can reduce restarts, but is not candidate Go acceptance. The [Incus REST contract](https://linuxcontainers.org/incus/docs/main/rest-api-spec/) exposes instance backup export and image paths; verify actual pinned SDK streaming behavior and native costs before adding a parallel bulk API. The [MCP 2025-11-25 transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) does not itself define a generic binary-file transfer protocol; do not conflate transport event streaming with file transfer or adopt later protocol revisions as incidental scope.

The isolated research guest `pr216-p0-research` (UUID `d5a72ae4-7654-426b-a4de-edb5728ce788`) now has an exact candidate checkout at `/tmp/pr216-source` and Go 1.26.10; setup original `7ea6ed4769943e34d5b6e69957548f35` verified terminal guest exit zero and exact revision. The installed outer Controller is RC21, not the candidate. Focused Go regression original `b11b99b93284f956ed6d69bc23ec2a3e` is not signed off; inspect original and output before dependent guest work. Concurrent Exec inventory was refused RESOURCE_BUSY / NOT_ADMITTED, not an uncertain new mutation. Full inventory and Go/native measurements remain outstanding; these working decisions do not mark P0 complete.

#### P0 Go driver experiment and additional baseline tests

Research guest, exact source `96b9eb4e`, Go 1.26.10, go-sqlite3 v1.14.53 (SQLite 3.54.1). Original `84a134d591a35350c0b88532ff085236` verified terminal and guest exit zero. Reproducible research-only program retained at `/tmp/pr216-backup-probe.go` in the P0 guest. Two separate disposable WAL databases, 16,000 rows of 4096-byte blobs and a separate counter updated by another connection every 15 ms; checkpoint before measurement, 128-page Backup.Step, 1 ms sleep between steps, 12-second context deadline checked between steps. Source file 73,760,768 bytes in each case. No production ledger used.

| Scenario | Elapsed | Steps | Increases in remaining pages | Writer commits / errors | WAL bytes | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Unpinned online backup | 12.010 s | 3712 | 799 | 800 / 0 | 3,296,032 | Deadline, incomplete |
| Pinned BEGIN + SELECT epoch | 0.540 s | 141 | 0 | 40 / 0 | 144,232 | 16,000 rows, epoch 0 matches pinned source, quick_check ok |

The increase counter is an observed proxy for restart, not a trace of every SQLite internal restart. Both runs are one measurement, not statistically controlled benchmarks. The experiment opens a normal source connection to a disposable database; it does not prove that root-local offline Doctor can safely open its existing source database. The prototype ignores the deferred Finish error and uses a loop deadline, not an independently interruptible C call. P1 must check Finish explicitly, reject incomplete destinations, handle per-step busy/locked/no-progress and context cancellation, and account for WAL growth/disk budget. The pinned driver's backup.go returns false,nil for SQLITE_BUSY and SQLITE_LOCKED as well as SQLITE_OK; distinguish no progress from successful advancement. Compare short direct read transactions for observations that do not need a materialized copy. Keep offline capture semantics and separate live trust model. The [backup API](https://www.sqlite.org/c3ref/backup_finish.html) and [WAL](https://www.sqlite.org/wal.html) contracts support this approach, subject to actual P1 security and lifecycle tests.

Additional Go source baseline (same operation): 18 matching state top-level tests PASS, package 4.905s; includes TransferPlanBounds, blocked reasons, prefix recovery, revocation/copy dispatch fences, pinned attempts, stage identity, schema8, durable takeover/commit, restart, quota/cancel/expiry/revoke, file Artifact roundtrip, corrupt export readback and independent progress. Previous baseline was 16 matching state/networklimits tests PASS (see [checkpoint 3](https://github.com/vanishs/boxweave/pull/216#issuecomment-7441215037)). These are source checks, not installed-native acceptance.

#### Additional limit and dependency audit

Original `15270091bf969531cc28b4a3da2ee716`, exit zero, reviewed initial 72-entry scan, pinned SQLite backup.go and amalgamation lock definitions. Existing diagnostic comment cites v1.14.52; checked v1.14.53 definitions RESERVED_BYTE, SHARED_FIRST, SHARED_SIZE=510, UNIX_SHM_BASE/DMS and WAL write/checkpoint/recovery offsets. Complete source equivalence and POSIX/OFD interaction remain a P1 verification matter; do not alter lock constants from a comment mismatch alone.

- P1: `maintenanceHistoryWitnessForReview` already streams rows into a deterministic SHA-256 in fixed query/order sequence but rejects after 100,000 rows or 64 MiB encoded bytes. Do not propose streaming as if absent: evaluate bounded complete iteration/time and preserve the exact v7 digest framing or explicitly version any changed framing; also handle 8192-row materialized observation limits independently. `exec_archive.go` separately caps retained private prefixes at 1 MiB per stream, 256 MiB aggregate, 4096 files and 64 sweep entries. Those are controller archive limits, not native output GC or a complete stream guarantee. Distinguish retention policy from permanent GC fences.
- P4: state TransferMaxBytes and native MaxGuestTransferBytes independently equal 128 MiB; artifact_from_file and file Artifact import also use that value. Keep the admission/native/recovery/receipt validation consistent under any future policy; an adjustable schema or one constant alone cannot change the effective ceiling. Existing transferObserved is already a bounded streaming loop with digest and exact-length writes. Research should focus on end-to-end budgets, streaming paths and staging, not replacing it with unbounded io.Copy. Current default 64 KiB chunk needs 2048 chunks for 128 MiB, while 1 MiB needs 128; 4096 attempts also bound retries. Keep plan arithmetic overflow-safe.
- P3: RecoverPlanTTL=2 minutes, recoveryLinkLimit=5, operationGetMaxBatch=16 and output default page are separate read/review bounds. Retain by default unless incomplete/expired evidence demonstrably blocks safe next action.
- P7: storage quota witness age 4 hours and slack 64 KiB are physical attestation parameters, not advertised capacity. Do not tune them simply because resource limits increase.

At that P0 checkpoint, the audit still needed literal limits and actual callers across schema/SQL/install/CLI, plus representative measured archive/transfer/profile and network/GC impact; installed native proof is not supplied by these source tests. P0 decisions are guidance rather than a mandatory new test or release gate.

#### P0 bounded native transfer evidence and resource-policy audit

Exact source checkout `96b9eb4e`, ordinary guest `pr216-p0-research`, installed L0 RC21 `32bb92b5460313d53e1288cf03b59c53355af745` (historical controller, not candidate build). Original `d17e5f6e15fcf5191863433fb8cb041d` exit zero: generated two 16 MiB fixtures, measured Python local SHA-256 and gzip level 6 using monotonic elapsed time; both decompressed digests matched.

| 16 MiB fixture | SHA-256 | gzip6 | Compressed bytes | Decompress | Verify digest |
| --- | ---: | ---: | ---: | ---: | ---: |
| Repeated text | 0.041537 s | 0.080733 s | 32,671 | 0.025339 s | 0.041274 s |
| Seeded random | 0.041976 s | 0.458600 s | 16,782,361 | 0.024077 s | 0.042136 s |

Single runs; warm local filesystem, not actual Incus backup/Publish or Go compression profiling. The compression cost differs about 5.7x for identical byte size; P5 must profile native stage and content mix rather than attribute end-to-end elapsed time to a particular copy.

Installed-native file roundtrip on that same owned guest:
- `artifact_apply(action=from_file)` original/artifact `a25ca4a1a6c4ef1e35a038c5f10ffea5`: SUCCEEDED, durable created-to-updated interval 0.509237705 s. Independent artifact detail: SEALED, kind=file, size=verified_bytes=16,777,216, verified_ranges=0; SHA-256 `c2f6286fb0fe5f0de269d2569d3224f4e7585caa219eaf8ae461a01d04c3ae58`.
- `box_file_transfer(mode=from_artifact)` original `d2984d520e4d6485b1e72f14b5e0f2aa`: SUCCEEDED, durable interval 0.543591497 s. Independent Guest verification original `b51c193ed09877fa20cd5d060eb11fbe` exit zero, both SHA-256 values matched the sealed digest, cmp passed. No payload relayed through MCP. The two intervals include admission/verification, not isolated native transfer speed; same-guest small fixture does not prove TB capacity or cross-controller transfer.
- Fixture files removed; artifact delete original `2f379ef0a32939ff8122d6580af76052` SUCCEEDED; exact detail afterward refused NOT_FOUND_OR_NOT_OWNED, consistent with deletion. No physical host filesystem inspection or other artifact touched.

P7 resource-policy scan (same fixture original): 31 grep matches retained at `/tmp/pr216-resource-policy.txt`. `internal/control/box_tools.go:535,563–564,871–872` and `internal/state/network_scoped_create.go:80` independently validate CPU 1–64, memory 128–262144 MiB and root disk 2–2048 GiB. `internal/state/volumes.go:253,305` caps create/resize at 2048 GiB. MaxProjectBoxes is used in native inventory, root audit, scoped guard and kernel proof as well as capacity admission; a larger count requires evaluating all these consumers. Separate administrator resource policy from durable receipt validity and native project/backend capability. Do not reinterpret existing admitted intents after a policy reduction. Root policy/retirement preimage JSON limits (262144 bytes) may constrain scaling before box count; trace actual serialization and worst-case member sizes in P2. These are targeted scans, not an exhaustive proof of all literals or supported backend configurations.

Additional source regression: original `b51c193ed09877fa20cd5d060eb11fbe` includes 12 passing top-level state tests (8.669s): S2 Exec GC age/ownership, interrupted delete no replay, tampered paths, manual challenge; H1/P1 maintenance and history digest; PR178 scoped root/stage forged-history refusals; P3 Volume lifecycle. Networklimits had no matching tests in this invocation. Previous checkpoint 4 additional native/control six tests passed (original `5760039f9221555bad681f21e018dbfb`). Total 52 matching top-level baseline test executions across the four focused invocations; no claim of full suite or new product acceptance.

#### P0 disposition and implementation handoff

P0 research is sufficient to start implementation planning for P1: retain the priority and working decisions above. Treat the native fault witnesses already retained in the RC21 research file as historical baseline, not a rerun of a new candidate. Do not prolong P0 by repeating full native acceptance before there is an implementation to compare. The following deliberately deferred measurements are explicit tasks in the applicable implementation phases, not PASS claims:

- P1: first reproduce exact GC same-box unrelated-original retention with isolated installed native fixture; measure protected sibling/bytes and lifecycle dependencies. Compare live pinned read/direct streaming observation to existing cold collector, prove permission, lock and digest equivalence, run larger maintenance/recovery histories. No live root-local safety change on the basis of the prototype alone.
- P2: quantify allocator/churn, policy serialization and history headroom, use existing H4B alternatives and bounded native topology, then seek owner decision if reclaim semantics change. No new native packet/reclamation or exhaustion witness during P0.
- P3: inventory actual response contracts and client behavior before selecting an additive change.
- P4: native file roundtrip establishes useful existing mechanism; measure larger bounded workloads, actual staging/disk and retry/time budget before proposing any size or public data-plane change. 2 TiB remains a research target.
- P5: collect same-host per-stage native backup/image/Promote profiles and read/digest continuation tests. Local gzip fixture is not native archive performance evidence.
- P6/P7: verify scoped catalog behavior and resource-policy/configuration consumers in affected code before change; retain defaults absent demonstrated need. Complete version-matched SDK/API checks and unscanned literal/SQL/install/CLI paths when selecting each implementation, rather than claim an exhaustive P0 inventory.

No product/config/schema/CI or publication change in P0. Research readiness is distinct from implementation or acceptance; all existing protections remain. The research guest was retained with exact checkout, prototype and logs for the implementation phases.

## 3. Unified provisional implementation outline (after research)

These are candidate work groups, not commitments to change every limit or mandatory serial gates. P0 determines which changes are justified. Start with the highest demonstrated reliability impact, and advance independent work while experiments run. A single integrated PR is retained for planning; batch coherent implementations and avoid unrelated rewrites.

| Phase | Candidate scope and inherited tasks | Useful verification |
| --- | --- | --- |
| P1 | Long-running reliability: R1 Exec output GC scope, diagnostic snapshots, maintenance/recovery history bounds and scalable evidence. | Exact original/sibling/other-Box GC, crash/review/recovery, retained bytes; larger synthetic ledgers, consistent native observations and no evidence loss. |
| P2 | Network capacity and history: R2, H4B reclamation alternatives, direction/retired identity/policy history, allocator and revoke headroom. | Churn and bounded native packet/policy tests, safe identity/authorization separation, rollback and no stranded revocations; owner decision before changing reclaim policy. [P2 decision](V1_NETWORK_CAPACITY_P2_DECISION.md). |
| P3 | MCP/CLI operation usability: R3 receipt normalization and R4 diagnostic/wait/progress/recovery, including Exec guest exit and live read-only observation. | Actual wire inventory and clients; zero/nonzero exit, timeout, unknown original effects, wait/resume/cancel, compatibility and privacy. |
| P4 | Artifact and file-transfer capacity: storage-aware reservations, justified administrator limits, streaming/offsets, feasible range accounting and progress-aware timeouts. | Native transfer/export/import and digest roundtrips, arithmetic/boundary tests, recovery and bounded real resource costs. [P4 decision and measured evidence](V1_BULK_DATA_P4_DECISION.md). |
| P5 | Image/Backup/archives and file/log observation: R6 measured archive/image stages, validation, large file/log paging/digest and Promote. | Comparable monotonic stage profiles, roundtrip hashes, bounded memory and disk, correct partial/full evidence and archive negatives. Coordinate P4 rather than duplicate transfer mechanisms. [P5 decision and evidence](V1_ARCHIVE_OBSERVATION_P5_DECISION.md). |
| P6 | R5 local Image catalog discovery and cache usability. | Visibility and ownership, alias/fingerprint behavior, native availability, independent old-client compatibility; documentation or small change as evidence warrants. [P6 decision and evidence](V1_CATALOG_DISCOVERY_P6_DECISION.md). |
| P7 | Box/Volume resource policy and configuration consistency where actual workloads justify it; schema, CLI/MCP and docs alignment. | Native project/backend capabilities and supported values, compatible defaults and actionable errors. [P7 decision and evidence](V1_RESOURCE_POLICY_P7_DECISION.md). |
| P8 | Consolidated regression, optional #215 coverage, existing applicable source/native CI, public documentation and operational guidance. | Demonstrated gains, no weakened required oracles, exact source/installed evidence, limitations and separate release decision. [P8 consolidated acceptance](V1_CAPACITY_SCALABILITY_P8_ACCEPTANCE.md). |

Original #216 P1/P2 map to unified P1/P2; old P3/P4 map to P4/P5; old P5 maps to P7; old P6 maps to P8. Original #217 R1–R6 map respectively to P1, P2, P3, P3, P6, P5. Its original P0–P6 implementation sequence is superseded, not an additional queue. This preserves all scopes without running duplicate network, GC, archive or transfer investigations.

Do not make 2 TiB upload over MCP a requirement if native same-layer streaming solves the user need better. Do not raise per-request payload sizes simply to support bigger resources. Do not introduce new arbitrary global caps, new mandatory CI or a new test-data gate without clear need. Preserve bounded per-call work, explicit administrator quotas where appropriate, actual storage headroom, authorization, safe archive parsing, reliable operation history and recovery. Report resource limits with actionable diagnostics rather than opaque busy failures where practical.

## 4. Supplemental evidence transferred from CI/CD work

These are observations to re-evaluate in P0, not proven new bugs. All three original PR discussion records remain available:

- [#216 transfer and handoff findings](https://github.com/vanishs/boxweave/pull/216#issuecomment-7434571947) and [#224 original handoff](https://github.com/vanishs/boxweave/pull/224#issuecomment-7433641693): large source patches/multi-file exports used paginated Exec output. Observed bounds were 65,536 UTF-8 bytes per argv entry, 262,144 aggregate, 65,536 per output page, plus separate native log/recovery archive limits. P4/P5: evaluate existing file/Artifact APIs, integrity-checked bundle handoff, streaming/pagination clients and measured resource costs. These bounds alone are not defects.
- [#217 R3/R4 findings](https://github.com/vanishs/boxweave/pull/217#issuecomment-7434572389): original Exec `bbd83f391568b7420f0871f7e946b97c` was durably SUCCEEDED but guest exit 1 (a correctly refused root smoke). P3: investigate clear normalized command outcome/next-action and compatible helpers, not changing durable meaning blindly. Long regressions/downloads/builds showed expected IN_PROGRESS/WAIT_BUDGET_EXPIRED and OUTPUT_PENDING; investigate read-only live stage/tail/wait/resume/correlation using actual `operation_diagnostic.go` and `operation_output_cancel.go` contracts. Not evidence of corruption or hung execution.
- [#217 R6 measurement](https://github.com/vanishs/boxweave/pull/217#issuecomment-7436717557): original successful P11/P12 scoped-s2-native jobs [145620029040](https://github.com/vanishs/boxweave/actions/runs/47502637080/job/145620029040) and [145631806238](https://github.com/vanishs/boxweave/actions/runs/47506308650/job/145631806238), both using verified shared N3. Lane-specific 447 to 648s; P4 MCP block about 138 to 194s for similar export bytes (186,563,313 vs 186,450,869). Marker intervals export 28.45 to 43.38s, import 32.41 to 42.64s, image import 30.51 to 39.64s include surrounding work; some probe output is buffered, and other stages also slowed. The final #235 original critical lane recovered to 448s lane-specific ([acceptance](https://github.com/vanishs/boxweave/pull/235#issuecomment-7436869832)). P5: use bounded owned-lab monotonic profiles for native operations, compression, streaming, admission/execution/wait/readback, similar bytes and runner/storage variation. No demonstrated causal archive defect; never reduce native assertions to improve timings or replay uncertain effects.

## 5. Boundaries and coordination

- #234 owns generated MCP catalog/schema documentation. Coordinate actual changed schemas and source-backed limits; do not duplicate its generator or drift check.
- #224/#235 own the integrated CI/CD tooling. Use the existing tools and required gates; no new CI optimization work is implied here. Historical references to #217 in merged documentation now refer to this consolidated scope.
- #225 completed release recovery. Do not reopen that transaction or change release authority.
- The consolidation preserves #217's original commit and evidence file, links all original handoffs, and updates #216 from current v1. It is not P0 completion, implementation, a capacity increase, a native test result or a release.
