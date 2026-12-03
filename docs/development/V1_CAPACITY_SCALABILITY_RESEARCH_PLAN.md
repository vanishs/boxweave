# BoxWeave v1 — capacity management and long-running scalability

Status: research planned. No product changes or capacity promises in this initial document.

## Goal

Identify arbitrary historical hard-coded limits that unnecessarily restrict real workloads or make a healthy long-running installation eventually unusable. Prefer useful capacity controls, native streaming and scalable observation rather than simply increasing every constant. The owner suggested 2 TiB Artifacts as a potential target; treat it as a research question, not a pre-approved implementation value or performance guarantee.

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

Sources: [artifact_ledger.go](../../internal/state/artifact_ledger.go), [artifact_export.go](../../internal/state/artifact_export.go), [artifact_worker.go](../../internal/state/artifact_worker.go), [file_transfer_stage_io.go](../../internal/state/file_transfer_stage_io.go), [file_transfer_reservation.go](../../internal/state/file_transfer_reservation.go), [file_transfer_copy.go](../../internal/native/file_transfer_copy.go), [artifact_tools.go](../../internal/control/artifact_tools.go). The earlier [environment plan](V1_ENVIRONMENT_VOLUME_OBSERVABILITY_PLAN.md) described the archive limits as provisional candidate limits, not measured native or physical quota limits.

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

P0 should use the above inventory as starting hypotheses, not a predetermined solution. The useful deliverable is a grounded decision table with code paths, external contract evidence, representative measurements, tradeoffs and recommended changes or retention. No implementation commits in this phase; research notes, scripts and measured evidence may be saved.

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

### P0.4 — conclusions and revised plan

Record exact sources, current cap and unit/scope, observed test parameters and outcomes, whether the constraint is native/protocol/application-specific, consequences of removal, alternative choices, compatibility and effort. Document untested scale and blockers explicitly. Rank findings by real user impact, not by numeric size. Decide which changes are justified, which are low-value and which should stay unchanged. Update the implementation outline below based on P0 evidence. If a particular area needs more evidence, continue other research without inventing PASS. P0 is not an instruction to implement fixes during investigation.

## 3. Provisional implementation outline (after research)

The following are possible work groups, not fixed commitments or mandatory sequential gates. Actual scope, order and solution follow P0. Prefer modest improvements with real benefit before introducing broad configuration machinery.

| Phase | Candidate scope | Useful verification |
| --- | --- | --- |
| P1 | Long-running reliability: diagnostic snapshots, maintenance/recovery history bounds; scalable evidence collection. | Larger synthetic ledgers, correct consistent observations and actual isolated lifecycle checks; no loss of evidence. |
| P2 | Network capacity and history: direction/retired identity/policy history constraints, safe revoke capacity, address allocator and audit scale. | Churn simulation, small native packet/policy tests, no unsafe reuse or stranded revocations. |
| P3 | Artifact and file-transfer capacity: storage-aware reservations, optional administrator limits, streaming/offsets, feasible range accounting and progress-aware timeouts. | Actual native export/transfer/import with realistic sizes; arithmetic/boundary tests; recovery and cleanup. |
| P4 | Image/Backup and file observation: archive budgets/validation, large files/logs, complete paging/digest, promote path. | Roundtrip data and hashes, bounded memory and correct partial/full evidence; archive negatives. |
| P5 | Box/Volume resource limits and configuration consistency, only where real workloads justify it; schema, CLI/MCP and documentation alignment. | Native project/backend capabilities and actual supported values; compatible defaults and errors. |
| P6 | Combined regression, optional suite coverage and targeted CI; update public docs and operational recommendations. | Meaningful measured gains and no regressions; accurately report native evidence and remaining limitations. |

Do not make 2 TiB upload over MCP a requirement if native same-layer streaming solves the user need better. Do not raise per-request payload sizes simply to support bigger resources. Do not introduce new arbitrary global caps, new mandatory CI or a new test-data gate without clear need. Resource protection remains meaningful: bounded per-call work, explicit administrator quotas where appropriate, actual storage headroom, authorization, safe archive parsing, reliable operation history and recovery. Report resource limits with actionable diagnostics rather than opaque busy failures where practical.

Initial PR is documentation only. P0 still needs to be carried out; no TB-scale acceptance, capacity increase, CI change, deployment, or release is claimed.
