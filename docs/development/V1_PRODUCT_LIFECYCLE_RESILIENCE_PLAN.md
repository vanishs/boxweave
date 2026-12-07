# v1 product lifecycle resilience — adaptive development plan

Status: **draft, P0 complete; P1 implementation and focused regression complete; full-package regression pending or requires investigation; P2–P6 pending**. Base: `160cc2b848eed35b50820f8113818123d6c41cea` (protected v1, #246 merged). Owner requested this follow-up after the product review on 2026-12-06 Pacific. This PR is not a release request.

## Goal and scope

Make BoxWeave easier to operate over a long lifetime, preserve durable data and authorization, and close demonstrable user-facing gaps without expanding the controller's trust boundary. Start with high-value credential lifecycle defects. Evaluate portable custom-volume backups and controller disaster recovery as separately gated product decisions. Prefer existing tools, native SDK and local operator interfaces over a new service.

Respect [AGENTS.md](../../AGENTS.md), [product scope](../product/SCOPE.md), [security](../design/SECURITY.md), [operations](../design/OPERATIONS.md), [MCP contracts](../design/MCP_TOOL_CONTRACTS.md) and the [upgrade contract](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). The owner's request to open this PR permits investigation and justified current-policy development; it does not automatically settle every proposed new public capability, recovery authority, migration, or retention policy.

### Do not reopen completed work without new evidence

- [#216 acceptance](V1_CAPACITY_SCALABILITY_P8_ACCEPTANCE.md) and [pre-merge review](V1_CAPACITY_PREMERGE_REVIEW.md): preserve current network policy, address/identity holds, Peer history, exact GC, receipt navigation, storage budgets, file/archive coverage, catalog and resource-policy improvements. Address reuse, Peer reclamation/checkpoints, larger data plane, higher transfer ceilings, live Exec streaming/cancellation and physical staging reservation remain deferred. No cap increase as a workaround.
- #217 was consolidated into #216; #234 generated MCP schema/catalog; #224/#235 CI/CD and #242 triage are separate. #244/#246 Agent Skills/BDH are separate; avoid modifying their assets. #150 is closed not planned. Do not resurrect old PRs or release plans merely because historical docs mention them.
- Preserve the 37-tool baseline unless an explicitly approved compatibility design demonstrates a necessary addition. No Web console, role/Scope expansion, generic backup scheduler, cross-controller control plane, host administration MCP, foreign adoption, weakened authorization, or release changes.

## Evidence at planning time

| ID | Current-source observation | Evidence classification |
| --- | --- | --- |
| E1 | OAuth DCR client registration counts all clients against 200; count and insert are separate statements. No corresponding public or local client lifecycle command found in the inspected paths. | Source-backed constraint; concurrency and exhaustion consequences need isolated reproduction. |
| E2 | `ListOAuthGrants` orders newest first, LIMIT 100, no cursor; Active is based on revocation and epoch, not refresh/access expiry. CLI exposes list/revoke only for grants and create/revoke for ordinary tokens. | Source-backed manageability gap; clarify active vs usable before changing semantics. |
| E3 | Refresh retains digest-only consumed-token tombstones and access-token records; preserving stable Actor identity and replay detection is intentional. Rate limiter persists attempts, including rejected ones. | Potential growth/availability issue; measure under legitimate workload, do not delete safety evidence. |
| E4 | Root-only Box backup/export/import exists. Independent filesystem volumes support copy/snapshot/restore but not portable export/import in current MCP contract. | Confirmed capability gap; new feature feasibility/approval pending. |
| E5 | SQLite loss/corruption fails closed; Doctor copies bounded diagnostic evidence, which is not a controller restoration protocol. Root/native evidence and current upgrade/retirement recovery are separate. | Recovery design gap to investigate; not a confirmed production incident. |
| E6 | Operation tables already have scoped indexes; #216 improved large diagnostic captures. | No measured current performance regression; benchmark before any database redesign. |
| E7 | Quick start, unified installer, OAuth and client setup guides already exist. | Test actual first-use journey before proposing changes. |

Immutable source references from preceding review: [OAuth store](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/internal/state/oauth.go#L186), [CLI](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/cmd/boxweave/main.go#L602), [store schema](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/internal/state/store.go), [OAuth tests](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/internal/state/oauth_test.go), [Volume contract](../design/MCP_TOOL_CONTRACTS.md), [Doctor/Recover](../process/DOCTOR_RECOVER.md), [Quick start](../getting-started/QUICK_START.md), [Connect MCP](../getting-started/CONNECT_MCP.md). Compare from e17381e4 to the base above reported no internal/cmd/go.mod/go.sum/install.sh/MCP contract changes. Revalidate exact source and deployed version at P0.

Upstream leads independently checked on 2026-12-06: [MCP 2026-07-28 specification announcement](https://blog.modelcontextprotocol.io/posts/2026-07-28/), [MCP Python SDK OAuth clients](https://py.sdk.modelcontextprotocol.io/client/oauth-clients/) describes DCR deprecation in favor of Client ID Metadata Documents (CIMD), [Incus custom volume backup](https://linuxcontainers.org/incus/docs/main/howto/storage_backup_volume/) documents export/import including portable versus backend-specific formats and volume-only mode, [Incus server backup](https://linuxcontainers.org/incus/docs/main/backup/) explains separate external storage coverage. Documentation is not proof of pinned Go SDK, restricted Project, deployed client or native backend support. Verify normative protocol revisions and pinned native APIs before implementation.

No recorded exact SQLite reproduction receipt or latest Stable runtime reproduction is available from the earlier conversation. Treat previous simulation claims as unverified; P0 must produce new reproducible evidence. No release or host mutation is authorized by this planning record.

## Adaptive delivery order

After each phase: record exact base/head, observations, original receipts (or reproducible test invocation), decisions and residual limitations. Re-evaluate all later phases against new findings, including removal/merging/reordering of unnecessary work; repair earlier code when new evidence exposes a mismatch. Keep the phase plan proportional, not a mandatory workflow engine. Verify changed code locally with relevant existing tests, batch coherent changes for normal PR CI, avoid repeated full native runs solely for planning. Pending is not PASS.

### P0 — Deep source, history and isolated evidence

- Inventory real OAuth DCR/consent/token lifecycle, limits, identity references, schema constraints, local CLI, authorization/replay behavior, current SDK/protocol and supported client capabilities. Confirm installed versions and use only owned disposable labs or synthetic fixtures. Establish baseline for registration at the limit, concurrent admission, listing beyond 100, expiration/revocation status and legitimate refresh growth, without stressing public endpoints or existing controllers.
- Read existing #216 decisions, volume lifecycle and archive validation, native SDK custom-volume backup features and controller/Root state inventory. Inspect existing tests and prior backup proposals; classify confirmed defects, expected refusals, unverified risks and scope choices separately.
- Define measurable acceptance targets for subsequent phases and reassess whether each warrants code. Record support matrix and migration compatibility. No security weakening, destructive production tests, or implementation claim.

### P1 — Credential lifecycle and current-policy fixes (highest priority)

- Fix reproduced admission consistency issues transactionally. Improve secret-free local credential/client/grant inventory with complete bounded navigation and explicit validity/expiry/revocation status; preserve existing CLI/output compatibility or introduce a documented additive mode. Provide precise capacity and recovery guidance.
- Design narrow safe client retirement and expired-record management. Preserve stable Actor IDs, exact operation replay, revocation and refresh-family replay detection; never remove referenced credential/identity evidence or silently reuse identities. Keep admin actions host-local.
- Evaluate CIMD versus DCR fallback using current standards and actual client evidence. If appropriate, propose a narrowly reviewed compatible implementation; metadata fetching would require separate security analysis and safe network/identity policy, no arbitrary host fetching. Never advertise unsupported metadata behavior. If not justified, keep existing DCR and document the decision.
- Acceptance: current and old supported clients, registration limit/concurrency, expiry, revoke and restart, exact original replay after refresh/revoke, SQLite fault rollback, no disclosure of raw credentials, local privilege boundary. Reuse current OAuth positive and negative tests. Any schema migration needs explicit compatibility and recovery design before implementation.

### P2 — Portable independent Volume backup/import feasibility and bounded implementation

- Compare pinned Incus SDK and actual restricted Project capabilities. Start with detached owned filesystem volumes, portable volume-only archive, new independent destination identity, no source snapshots/configuration/attachment inheritance, no automatic mount or overwrite. Determine if existing `volume_apply` and sealed Artifact mechanisms can support this with additive compatibility and unchanged caps.
- Assess archive format/metadata validation, native post-readback, backend portability, quota and independent storage consistency; refuse unsupported or ambiguous cases. No general backup orchestration, block/ISO/VM support, new data plane or raw native adoption.
- Present explicit product/API decision before adding modes or artifact kinds. If approved and feasible, implement and test exact original receipts, interrupted effects, sealed integrity, foreign ownership negatives, detached-source consistency, content and metadata roundtrip, cross-backend where supported, and cleanup. Otherwise deliver evidence and defer.

### P3 — Controller disaster recovery feasibility

- Inventory controller-owned state, SQLite/WAL, Root journal/guard, original installation preimage, protected config, native Incus state and separately stored volume data. Distinguish diagnostic snapshots, controller state protection, guest backup and full host recovery.
- Establish threat/recovery model for disk loss, corruption, partial backups, stale generation, lost Root evidence, changed host, revoked credentials, UNKNOWN effects and foreign resources. Define consistency point, custody and recovery authority. Do not assume a database copy is a safe restoration, or introduce an automatic rollback or ownership adoption route.
- Evaluate supported exact-host protection/recovery first in isolated labs; only implement a narrowly approved design after proving no stale network/authorization state can revive. Prefer read-only backup feasibility/checks and actionable operator guidance if recovery cannot yet be proven. Preserve all original receipts and refuse ambiguous effects.

### P4 — Long-lived state performance and bounded maintenance

- Measure realistic synthetic and representative lab workloads for operations/events, credential refresh history, database/WAL growth, list/replay/admission/Doctor latency, disk and memory. Capture distributions, file sizes and query plans, compare same fixture and environment. Reuse #216 large-history witnesses; do not repeat accepted work without a distinct hypothesis.
- Only implement demonstrated low-risk improvements, e.g. indexes or bounded observation, with compatibility/fault and original replay tests. Retention and archival require proof that original key/intent/Actor relationships and security evidence remain intact. No arbitrary SQL cleanup, online compaction architecture or new SQLite protocol by default. Coordinate with P1/P3 and remove overlapping work.

### P5 — Real client and first-use acceptance

- Use the current verified release and candidate in authorized disposable environments, exercise installation preview, fresh install/eligible upgrade, private Bearer and supported OAuth, actual client registration/refresh/revoke, first Box lifecycle, ordinary workflow and reconnection. Compare ChatGPT, Codex, Claude Code only where the actual clients are available and authorized; raw SDK tests do not establish UI/client acceptance. Check current vendor guidance and supported versions.
- Capture failure stage, actionable error and safe next action. Improve verified gaps in existing CLI/installer/connection docs or diagnostics rather than repeat #233/#234/#246. No new external tunnel manager, secret logging or client-side behavior promises. If external client access requires owner assistance, specify the exact smallest manual step and leave that acceptance pending.

### P6 — Integrated closeout

- Cross-phase review of original safety and compatibility contracts, candidate schema/catalog parity (regenerate only if necessary), documentation/upgrade/rollback refusal and security negatives. Revisit plan and earlier phases if results require it. Verify normal protected-v1 PR checks and applicable installed/native acceptance with original receipts; no new mandatory CI job or repeated release build solely for evidence.
- Summarize delivered scope, metrics (only measured), unresolved choices, exact tested source and limitations. Review release classification without changing VERSION or publishing. No merge or release until separately authorized.

## Initial phase status

P0: research complete. P1: implementation and focused acceptance complete (see outcome below); full affected package regression not yet accepted. P2–P6: NOT STARTED. This planning and research record is not a code fix, integrated test PASS or permission to modify production. 


## P0 outcome — 2026-12-06 Pacific

**Research complete for the next phase; feature implementations and installed Stable acceptance remain pending.** Exact protected v1 and checkout `160cc2b848eed35b50820f8113818123d6c41cea`; PR initial head `7641f72a422f6f48050c3d741035c6625abb0051`. The runtime used to provide the disposable development guest is L1 test3, BoxWeave 1.1.0-rc.1 (`9a1096b0737b0d6101258b83871ea629de4e5a44`), Incus 7.7, not a Stable runtime acceptance target. Its original owned Box inventory was empty and quota was unverified. No public endpoint stress, existing controller credential changes, production upgrades, or native policy modifications.

### Actual source and fixture evidence

- Dedicated guest `pr247-p0-lifecycle-1206`, UUID `65392b3c-165f-4db8-accc-4b74a342bc22`, original Create `bf567206c20a08d59e65cef4ff7fb335` SUCCEEDED. Environment probe `e90d7dd7415a5794553770224241b65c` exited 127 (missing Git); installed prerequisites only inside this new guest. Setup and baseline `0f535f1bd7dd45e1d60979193e0533d7`: exact v1 checkout, Go 1.26.10 amd64, `CGO_ENABLED=1 go test ./internal/state -run '^TestOAuth' -count=1` passed in 4.405s, guest exit zero.
- Temporary observational Go test in package state used the existing newStore fixture, local synthetic OAuth origin, one actual RegisterOAuthClient, and seeded 199 unused client records. Actual Store refused another registration at 200. Seeded 101 grants for that client, newest with expired access and refresh credentials; actual ListOAuthGrants returned 100, omitted the oldest, and marked the newest Active. First probe `e073fffa15f8334cf76ce9a7f6924f97` exited 1 due to a fixture int/int64 compile error (not a product failure). Corrected original `d64ad4b0417baf253e46a77d1fe27656` passed TestP0LifecycleObservedLimits in 2.03s, package 2.048s, guest exit zero; removed temporary test and verified clean checkout via git status. These are actual Store calls over synthetic fixture data, not a deployed HTTP/native incident. Existing tests retain PKCE, refresh race/rollback, replay detection, stable Actor and credential isolation witnesses.
- Source `internal/state/oauth.go:211–239` counts then inserts in separate statements. Store max-open-connections=1 does not make multiple statements one transaction. This is an independently actionable atomicity risk, not a reproduced concurrent overflow. P1 must add a deterministic concurrent-boundary regression, including independent local Store connections as appropriate. Source rateOAuth retains rejected attempt records; no production load testing performed.
- Independent Python SQLite fixture reproduced exact list SQL and expiry-state discrepancy; SQLite backup API produced consistent 101-row copy with integrity_check=ok under WAL. This proves only DB snapshot behavior, not controller recovery. Temporary local fixtures removed.
- Source refresh updates credentials by grant against all historical access rows. Synthetic SQLite WAL fixture, one grant and 100/1000/10000 access+refresh rows, seven rolled-back executions of the exact update SQL: matched rows 100/1000/10000, median SQL-only time 0.056/0.598/7.185 ms, database sizes 98304/614400/5718016 bytes. Not Go refresh end-to-end, hardware-independent speed, native performance or a production bottleneck. Preserve replay tombstones; prioritize preventing unnecessary writes rather than deleting history. Measure any change on the same fixture and retain stable Actor/original operation proofs.

### Protocol and architecture decisions

1. **Credential management is justified; keep schema 8 initially.** Store verifies exact schema and refuses undeclared migration; use current tables for atomic client admission, bounded secret-free local inventory, explicit expiry/epoch/revocation semantics, and reviewed removal of unused registrations only if reference/consent safety can be established. Keep legacy CLI JSON shape available. Never interpret historical Active as proof of a usable credential. Preserve grant IDs, referenced token IDs, original key/intent mappings and replay tombstones. Distinguish registration limit, temporary rate limit and operator recovery. Any schema change is a separate compatibility decision, not a hidden migration.
2. **CIMD is a real upstream direction but not required for the P1 bug fixes.** [2026-07-28 MCP client registration](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/authorization/client-registration.mdx) deprecates DCR with a compatibility window and recommends CIMD; [OpenAI auth docs](https://developers.openai.com/plugins/build/auth) document optional CIMD. [IETF current draft](https://datatracker.ietf.org/doc/draft-ietf-oauth-client-id-metadata-document/) includes metadata-fetch and identity security requirements. [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) requires refresh replay protection for rotating public clients. Pinned MCP Go SDK v1.8.0 has protocol support, but BoxWeave has its own authorization server (DCR only); SDK protocol support is not server CIMD support. No actual Claude Code/Codex/ChatGPT CIMD flow has been tested. Keep DCR compatible; investigate CIMD in a separate P1 decision, never advertise it until safely implemented and demonstrated with actual clients. Prefer existing SDK capabilities when verified; no generic remote URL fetch capability.
3. **Portable Volume backup is feasible at SDK level, not yet safe product behavior.** Inspected exact Incus v7.7.0 [interfaces](https://github.com/lxc/incus/blob/v7.7.0/client/interfaces.go), [volume backup types](https://github.com/lxc/incus/blob/v7.7.0/shared/api/storage_pool_volume_backup.go) and [client implementation](https://github.com/lxc/incus/blob/v7.7.0/client/incus_storage_volumes.go): CreateStorageVolumeBackup, GetStorageVolumeBackupFile, DeleteStorageVolumeBackup and CreateStoragePoolVolumeFromBackup; custom_volume_backup extension, VolumeOnly, portable nonoptimized mode. Import args specify a new name but do not expose arbitrary config override. Existing root-only validator does not validate volume format. Prior Incus import security advisories warrant checking supported patched versions before native experimentation; no exploit reproduction. [Incus documentation](https://linuxcontainers.org/incus/docs/main/howto/storage_backup_volume/) confirms portability concepts. P2 first prove detached owned volume backup, independent archive integrity/metadata normalization, generated destination identity/config and post-readback in disposable supported backend; no remote-source/target option, direct arbitrary archive import, attachment or overwrite. If safe normalization and native verification are not demonstrable, defer import and report what is achievable. Current limits stay unchanged. New public artifact kinds/actions require explicit owner decision and compatibility/catalog review.
4. **Controller disaster recovery is not a SQLite backup feature.** Existing Doctor captures bounded diagnostic copies (2s copy-lock budget and resource-aware bound), not a restoration mechanism. [SQLite online backup](https://sqlite.org/backup.html) establishes database consistency only. Root/Guard state, native ownership, journal generation, original installation records, live/UNKNOWN operations and credential revocation must be reconciled independently. P3 prioritize state inventory, backup feasibility and recovery refusal tests; defer actual restore unless a consistent, non-rollback design is justified and approved. No production restore.
5. **P4 reduce scope to measurable state growth/performance not covered by #216.** Refresh history and query cost are a lead now included in P1. Do not duplicate P1 or #216 diagnostic work. No retention schedule or general compaction without evidence and approval. P5 keep real client/first-use tests separate; documentation already provides setup flows, so verify usability before rewriting. Latest Stable is not installed on this lab controller; no Stable runtime test claimed.

### Revised execution order

- P1.1: actual concurrent-boundary regression and atomic registration; P1.2 secret-free complete local inventory (clients, OAuth grants, ordinary Bearer records), explicit current validity; P1.3 narrow lifecycle/recovery and distinguish capacity errors from transient rate limits; P1.4 measured refresh/history optimization if justified, retain replay and Actor evidence; P1.5 CIMD decision with safe-client evidence, defer if not ready; P1.6 focused regressions and pre-P2 reassessment. Prefer no schema change and no new MCP tools.
- P2: native portable volume feasibility first; approve only the proven product subset. P3: state-protection/recovery research first, no automatic restore. P4: remaining proven long-run costs after P1/P3 only. P5: first-use tests on actual matching clients, then targeted fixes. P6: integrated exact-candidate acceptance. Preserve #216 deferred decisions.

P0 status: **research complete; source-backed findings and actual Store reproduction recorded; concurrent overflow and public HTTP/client acceptance remain unproven.** No product code/schema changes or CI claim. The retained development guest is for P1 reuse; consult its exact original receipts before using or cleaning it. No release requested.

## P1 outcome — credential lifecycle

Product candidate `bdd824bfeea1884c96b8e3e0cb3d8636bd54db91`; same P0 isolated guest and exact v1 base. Schema 8 unchanged, no public MCP tool addition, no release or production installation.

| Phase | Result |
| --- | --- |
| P1.1 | Atomic INSERT SELECT under the existing 200-client cap; distinct capacity error, no new schema. Two Store handles, 12 concurrent contenders, one accepted and 11 refused, repeated 5 times PASS. |
| P1.2 | Host-local token-list, oauth-list-clients, paged oauth-list-grants (-limit/-after), bounded 100-item pages with explicit as-of time and access/refresh/revocation/expiry state. Legacy grant list shape and semantics retained for compatibility. |
| P1.3 | Exact approved unused-client removal, transactionally refuses any retained grant or live consent/code. Expired flow records for that client may be removed atomically. Demonstrated reclaiming one slot at capacity and registering again. Capacity refusal is distinct from a temporary rate window; no Retry-After on capacity. |
| P1.4 | Refused rate attempts no longer create retained rows or extend the rate window, and refresh updates only unrevoked access rows. All historical identity and refresh tombstones remain. |
| P1.5 | Reviewed CIMD; defer implementation, retain DCR. |
| P1.6 | Focused regression PASS; full affected-package regression not yet accepted. |

### Verified evidence

- P1.1 original `d6c459a422c4e14c6d446a9d148bc890`, source `4376911ee8aad8177b04dd22ae085db958d3e255`, five concurrent tests passed (6.777s). This is positive candidate evidence, not a claim the old race was reproduced.
- P1.2 compile/CLI contract original `a677077e57834b90bc84e11c75c32bfd`, source `185a3936690d3ab1f7c673ce08279a59857eb012`, exit zero.
- P1.2–P1.4 new inventory, capacity, rate and refresh tests and existing OAuth/CLI contract regressions: original `33c4f34fb436392f6ecd1746a9662410`, source `f1c88eb475656a5d7b2d9da0e7882e3a4d2c8a54` plus gofmt, exit zero (state 10.873s, control 5.216s, CLI 1.214s). Exact formatting changes committed as `bdd824bfeea1884c96b8e3e0cb3d8636bd54db91`. New tests demonstrate 102 grants traversed, Bearer-only inventory, actual validity, exact client removal and old refresh replay revoking the successor after optimization.
- Full candidate attempt `dc973346d77fa4a0ec3e47cc502bec3b` refused checkout due to the previously formatted local changes; no Go test ran. New original `443dc8d3de37ebc501617b24f610580f` uses an independent exact-candidate worktree and preserves earlier work. Observed terminal SUCCEEDED, guest exit 1. Output: HEAD is now at bdd824b style: format verified OAuth lifecycle implementation
bdd824bfeea1884c96b8e3e0cb3d8636bd54db91
--- FAIL: TestP1DiagnosticLargeLiveAndCold (1.20s)
    diagnostic_snapshot_test.go:445: capture SQLITE_WAL_LOCKED_COPY, source bytes=93144968: DIAGNOSTIC_DB_CAPTURE_LIMIT
FAIL
FAIL	github.com/vanishs/boxweave/internal/state	173.591s
ok  	github.com/vanishs/boxweave/internal/control	23.059s
ok  	github.com/vanishs/boxweave/cmd/boxweave	1.440s
FAIL

Preparing worktree (detached HEAD bdd824b)

- Local synthetic SQL-only comparison (SQLite 3.46.1, in-memory DB, schema-equivalent credentials/oauth_access and grant index): 100/1000/10000 access rows for one grant, all but newest revoked; 21 alternating old/new updates, rolling back each time. Matched rows 100/1000/10000 to 1/1/1; median ms old/new 0.0513/0.0379, 0.6090/0.4335, 8.8430/6.6100. This is not full OAuth latency or disk-write measurement; the historical scan remains. Trigger-based Go test rejects rewriting revoked records and proves successor/Actor/replay invariants. Rate test makes 20 local attempts at a limit of 5 and retains exactly 5, not 20. No public stress test.

### Compatibility and unresolved decisions

The new CLI commands and optional page mode are additive; old grant listing remains intentionally capped/newest-first. New pages are moving local observations, not atomic cross-page snapshots; no raw credentials or digests. Exact IDs and explicit local approval are required for removal. The 200-client cap remains, and registrations with any historical grant cannot be removed under schema 8. Full historical lifecycle reclamation requires a separate approved design preserving Actor/replay identity. No automatic cleanup of grants or token history. The rate window counts admitted attempts (including failed validation/consent), not repeated refusals. HTTP registration stays 429 for both conditions with distinct capacity explanation, without falsely suggesting timed recovery. No change to grant scope, PKCE, replay or revocation. No new MCP schema, and CLI-only changes are normally Patch-class; final release planner must review the OAuth response behavior as part of the full release delta.

CIMD decision: [MCP 2026-07-28 specification announcement](https://blog.modelcontextprotocol.io/posts/2026-07-28/), [OpenAI plugin authentication](https://developers.openai.com/plugins/build/auth) and [IETF CIMD draft-03](https://datatracker.ietf.org/doc/draft-ietf-oauth-client-id-metadata-document/03/) checked. DCR deprecated with a minimum twelve-month window, current ChatGPT supports DCR fallback when configured; CIMD needs validated metadata identity/changes, outbound retrieval controls and actual supported client evidence. Do not advertise it or implement a generic remote fetch path. Reassess after P5 actual clients and a separately approved security design if justified. No current client end-to-end acceptance claim.

### Reassessed subsequent work

- P2: first demonstrate native detached owned filesystem volume-only portable export and import in a disposable compatible environment, evaluate exact identity/config normalization and validation of data and metadata, then decide an approved narrow public interface. No generic arbitrary native archive import, remote source, larger limits, new data plane, or automatic mount. If the import proof fails, defer import rather than weaken existing ownership rules.
- P3: state inventory and consistency/recovery refusal evidence before any restore design; keep credential history invariants above intact. P4: measure remaining historical growth, inventory cost and diagnostics only when evidence warrants it; do not duplicate P1. No schema migration assumed. P5: actual client/CLI workflow evidence, including new inventory, reauthorization and DCR compatibility; no unsupported CIMD promise. P6: exact final source and applicable installed/native CI evidence. No BDH or #216 scope reopening.

P1 implementation and focused tests complete; full affected-package acceptance remains unverified; recover original 443dc8d3de37ebc501617b24f610580f before claiming it passed. No merge or publication.
