# v1 product lifecycle resilience — adaptive development plan

Status: **draft, research and implementation pending**. Base: `160cc2b848eed35b50820f8113818123d6c41cea` (protected v1, #246 merged). Owner requested this follow-up after the product review on 2026-12-06 Pacific. This PR is not a release request.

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

P0–P6: NOT STARTED. This document is the initial plan, not a code fix, test PASS or permission to modify production. 
