# MCP Artifact Host Delivery — development plan

Status: implementation and focused source verification in the dedicated draft PR worktree. Owner-approved direction: enable Host delivery by default, keep the implementation small, and share the existing Go local export flow as far as its authority and concurrency contracts permit. Baseline: 6e8d10906e76426b165792e79b7400676060bcb2. This is a new bounded product-scope decision, not a claim that the current release exposes Host delivery through MCP.

## Outcome

| Entry | Recipient | Disposition |
| --- | --- | --- |
| `boxweave artifact-export-local` | Controller's own Host | Retain local operator contract; share export core |
| `artifact_apply(action=export_local)` | Controller's own Host | Add default-enabled bounded delivery |
| `scripts/artifact_handoff.py` | Independently authorized MCP client machine | Retain unchanged unless an actual compatibility defect is found |

Reuse [the existing local handoff](HOST_ARTIFACT_HANDOFF_PLAN.md) and [user guide](../getting-started/ARTIFACT_HANDOFF.md). The Python recipient, testkit, lab and acceptance runner remain independent clients and test tools. No general Go MCP client, new service, role, credential class or mandatory extra approval for ordinary authorized export. No general Host filesystem API, arbitrary absolute destination, source path, overwrite, executable installation, automatic consumer, cross-Layer route or inherited authority.

## Proposed minimal contract

Extend the existing artifact_apply tool, not its tool count. The proposed export_local mode selects an exact owned SEALED file-kind Artifact, reviewed size and SHA-256, optional relative subdirectory and filename within /var/lib/boxweave-delivery, and the ordinary idempotency key. Preserve the current ID.bin naming default and CLI behavior for existing callers. Choose exact field names and whether metadata is explicit or derived in P0; do not expose a caller-supplied ledger, source inode or delivery root. Keep the existing 128 MiB file-kind limit initially. Retain private 0600 regular-file output, exclusive publication, bounded copying and digest/readback. Default availability does not mean automatic delivery without an authenticated request.

The delivery root is dedicated to this Layer, outside private controller state, provisioned with safe ownership/mode through normal installation/forward-upgrade handling. Verify existing directories rather than silently adopting, replacing or widening permissions on conflicting paths. No separate enable switch or per-request local operator approval for MCP export. Keep CLI's existing local identity/approval gate. If prerequisites cannot be established, report a typed refusal, not a fallback to a different path.

Use the current service's authenticated principal and exact owned Artifact observation, existing durable Operation admission/idempotency and revocation/lifecycle rules. Separate these from local CLI authorization. No local identity impersonation or fake CLI approval. Extract a narrow shared Go copy/publication core from internal/state/artifact_local_export.go; reuse its sealed metadata, pinned source and destination descriptors, size/hash/readback, no-replace publication and uncertainty handling. Avoid a second independent exporter, opening a new writable ledger, or a long SQLite transaction across copying. Reuse the live Store and existing lifecycle claims where suitable; confirm actual composition before choosing the refactor.

Keep directory confinement and source ownership checks, safe relative paths, no symlink/mount aliases, no clobber and bounded shared capacity. Choose the smallest credible delivery budget and concurrency/accounting mechanism in P0, covering both entry points, existing files, staged copies and repeated export/delete cycles; no new general storage manager. Clarify operator-owned delivered-file lifecycle and cleanup/retirement behavior, including crash partials. Do not silently remove delivered files or alter existing Artifact retention. Do not assume a free-space observation or a per-file limit proves a shared quota.

## Rolling development sequence

- [x] P0 — audit current CLI, shared state helpers, artifact_apply admission/worker, installed service filesystem policy, upgrade/retirement, schemas and existing tests. Confirm a minimal design, directory provisioning, capacity, publication/UNKNOWN reconciliation and compatible request/receipt. Compare existing local and Python paths. Update this plan based on source and observed evidence; avoid premature abstractions.
- [x] P1 — factor the shared Go export core and prove unchanged CLI behavior, preserving existing protected read-only observation and audit guards. Implement narrowly bounded relative destinations and shared copy/publication behavior with focused negative tests.
- [x] P2 — integrate default-enabled delivery root into applicable installed and upgrade paths, preserving existing contents and rejecting incompatible directory identity. Add the one artifact_apply mode using existing authentication, authorization, idempotency, operation evidence, capacity and lifecycle protections. Bind publication to original identity; uncertain effects remain UNKNOWN without speculative replay.
- [x] P3 — align actual registered schema, generated MCP catalog, typed diagnostics, user guide and relevant product boundary/scope/security documents with the implemented limited exception. Keep CLI compatibility, 37 tool names and Python independent-client behavior. Do not rewrite unrelated developer/test scripts.
- [x] P4 — focused and installed acceptance on the new fresh-install baseline and subsequent Forward upgrades: ordinary and empty exact file, nested relative directory, CLI and MCP independent verified output, Python regression; deny foreign/missing/unsealed/wrong digest and unsafe destination; no overwrite, concurrent exports/capacity, credential revocation, interrupted and uncertain publication, source deletion and upgrade/retirement behavior. Verify bytes, ownership, modes and absence of unrelated effects independently. Compare data path and observed cost without requiring a speed target.
- [ ] P5 — final bounded review, applicable quality/Forward/native CI, exact-source evidence and owner merge decision. Reuse verified results only at their actual scope. Record unresolved cases and revise earlier implementation if new evidence changes the design.

Acceptance is the smallest coherent product change, not maximum interface parity. No release, merge, runtime effect or test PASS is claimed by this opening plan.


## P0/P1 implementation decisions

- Explicit reviewed size/hash; optional existing private relative subdirectory
  (no automatic directory creation) and safe filename, default ID.bin.
- Shared 1 GiB logical byte and 128-file budget including retained partials,
  32 directories, depth four; pinned-root cross-process flock plus bounded
  descriptor-relative tree scan and existing free-space margin. Operator
  cleanup is independent and coordinated with active deliveries.
- Preserve local protected read-only connector and audit guards; live Store
  uses short exact metadata transactions and the existing original Artifact
  claim. Prepublication refusal with verified stage cleanup is FAILED;
  ambiguous publication or residue remains UNKNOWN, no redispatch.
- Existing systemd ReadWritePaths is an actual self bind (observed on the
  installed PR257 lab). Recognize only the exact canonical directory mount
  with pinned mount IDs and corresponding mount root. All nested mount
  aliases remain refused; the CLI still refuses a root mount alias.
- Fresh activation provisions the root; compatible forward upgrade reviews
  an exact canonical unit transition, preserves other assignments/overlays
  and records its target digest. Preserve delivered content outside
  retirement. No public role, service or tool-count change.

P1 source tests: original CLI regression plus shared capacity, competing
CLI/MCP-style copy and nested destination cases passed. No installed
acceptance is inferred from these checks.

P2/P3 focused state and installer tests, canonical unit transition tests,
replay/revocation/settlement fault tests, generated MCP catalog (37 names),
and the 12 Python handoff tests passed. Installed acceptance remains P4.

## P4 installed evidence (2026-12-09 UTC)

The exact isolated PR261 lab was freshly installed from candidate
42df933aceaabec8ea5dd42cb4d6499e06a7136f using the reviewed installer.
Incus 7.7, service UID 1001, private delivery root mode 0700, active
service and effective systemd writable paths were independently checked.
The first installed CLI copy passed; actual MCP exposed a missing
strict action enum/oneOf branch despite the initial catalog check.
Fixed both registered schema locations, added actual HTTP MCP shape
regressions (including explicit zero, maximum, over-limit, omitted
metadata, forbidden fields and unrelated modes), regenerated catalog,
and verified all 37 tools. The corrected candidate was
0224bee3e47a33ed58c89b7a5823794d30075969, binary SHA-256
89a864bf796955594bcbe165f0ea17259b4089e0a73f87df95b56456ded64920.
Control and CLI package regressions passed after that fix; state and
installer full package regressions passed before it (unchanged packages).
Python handoff's 12 tests passed.

Reviewed forward upgrade from test1 to test2 completed with one owned
Box, zero pending originals, matching native structure/runtime/boot
witnesses, and unchanged existing delivery file. Independent authenticated
installed acceptance then passed:

- 524544-byte and zero-byte files copied by CLI and MCP; exact SHA-256,
  byte equality, mode 0600 and UID 1001 independently checked; MCP nested
  subdirectory and filename worked.
- Native original IDs a6fcdc137e579423892096af671b9761 and
  8a5fb4e87a980c8b6380f4cd27d6aadf SUCCEEDED; same-key replay returned
  the original and preserved its inode. Different-key collisions FAILED
  with ARTIFACT_DELIVERY_DESTINATION_EXISTS; original bytes/inode remained.
  Wrong digest, missing artifact and unsafe relative path were refused.
- Independently leased Python recipient copied the same 524544-byte
  artifact in five artifact_read data pages; CLI and native MCP each
  used zero data pages. Single observations: CLI 306 ms (test1),
  native MCP 536 ms (test2, includes polling), Python 577 ms (test2).
  These are not comparable throughput benchmarks.
- Source Box stop/delete and artifact delete completed; delivered files
  remained. Final owned Boxes and pending creates both zero. Both test2
  credentials revoked; initial test1 credential also revoked.
- Focused source tests cover capacity/competing exporters, path and
  mount confinement, revoked credentials, ambiguous settlement, and
  canonical legacy-to-new unit review. Do not conflate these with
  installed fault injection.

Durable outer observations: fresh install fbd9ca7a3365ff059ccd549944511041;
corrected schema/build ff61229c08cbc1e44478395b3c5351e2;
forward upgrade a950dde245b90d5661c15a38d6067ab2; installed acceptance
18531f2ac5cac35f67add6de9b96dfc2; post-fix control/CLI regression
140625f680f899ed8c9bead5852113e4. All completed with guest exit zero.
The acceptance harness and reports remain in the isolated lab.

Remaining P4 limits (not PASS): existing older lab refuses native
upgrade preflight with UPGRADE_NATIVE_QUARANTINE_UNVERIFIED because
its retained restricted.devices.gpu policy is block, not the current
allow baseline. No unrelated policy mutation performed. Exact legacy
unit migration is source-tested, not installed-executed. The new lab's
read-only scoped retirement plan (bbd3247928971593729eb3fe1280a810)
refused unrecognized owned state file: ledger.sqlite.artifact-stage.
The unchanged baseline scripts/uninstall_core.py inventory does not
recognize that pre-existing private artifact staging directory.
The sibling delivery root is outside the controller state inventory;
full installed retirement preservation is unproved. Preserve the lab
and originals; do not remove stage data or widen the retirement
allowlist ad hoc. P4 remains open for those two lifecycle cases.
No remote push, CI, release, merge or P5 was initiated.

### Retirement inventory correction

The earlier installed retirement preflight refusal is resolved. The
Scoped uninstaller now recognizes both fixed private staging roots
(ledger.sqlite.artifact-stage and ledger.sqlite.file-stage), with the
existing per-kind count and byte bounds, exact UID/mode/link checks,
mount rejection, descriptor-relative byte fingerprints and archived
copies. The stage proof is bound to the original plan and post-stop
cleanup receipt; original changes or unreviewed entries are refused.
Cleanup resumes only the reviewed subset after verified archival;
separate reviewed historical purge recognizes the exact archive entries.
The independent delivery root is never part of the controller inventory.

Final source checks: 81 uninstaller tests (including five new stage
fixtures), 6 maintenance preview, 14 scoped drain, 3 drain cancellation,
4 LXC empty retirement, and 8 offline retirement tests passed (116 total).
The final uninstaller core SHA-256 is
d547fb0bf1f6a07a5d7640fb19d7716eb37a9cc05b766db404243c6cf5f1d7bd.
The original failing installed PR261 lab returned ready=true,
blockers=[], and included its empty artifact-stage with exact inode
identity on the same read-only retirement plan. All four delivered
files retained their SHA-256; both BoxWeave and Incus remained active.
Durable outer observations: regression 2679b3b996f6c79c8bae9c571e637028,
final installed preflight 3d9b38676b5af24799fec36682760f76.
The preflight defect is closed; full live retirement and legacy
unit migration remain separate unexecuted lifecycle acceptance cases.
No retirement apply, purge, remote push or CI was initiated.


### Owner-approved installation baseline

The owner accepts fresh installation as the supported starting point
for this feature because there are no existing users to migrate.
Installed environments with the historical GPU Project policy and other
pre-baseline differences are outside the required migration matrix.
The observed UPGRADE_NATIVE_QUARANTINE_UNVERIFIED refusal remains valid
and is not a release blocker under this revised scope. No legacy policy
changes or forced upgrade are required.

Subsequent Forward upgrades from the new baseline remain required.
The actual test1-to-test2 Forward upgrade already provides positive
installed evidence with an owned Box and a retained delivery file.
Retain the source-tested canonical legacy unit transition implementation
without promising installed compatibility for old environments.
Do not introduce new legacy migration work solely to close P4.
Full live retirement on the new baseline is the remaining lifecycle
acceptance case; the retirement preflight defect is already fixed.
P5 remains separate; no remote push or CI in this scope adjustment.


### Final fresh-baseline retirement and source integration

The approved new-baseline lab completed actual scoped retirement using
the final uninstaller, with original review
3a9c75a11916ec296dc5f7c99bf30d3262d2bec26d7dbfa5ed58414a0fdcfdd0
and outcome COMPLETE. The controller binary and state directory were
absent afterwards; Incus remained active with the same MainPID. All
four delivered files retained their exact SHA-256. The retirement
archive and independent delivery directory remained mode 0700 under
their respective root and service owners. A subsequent read-only
resume review also returned COMPLETE. No purge was performed.
Durable observations: f1242fafe9712daa09f2752eb31d8b33 and
ae18603fcdfd7e1bb10b39c4719edbba, both with guest exit zero.

P4 is complete under the owner-approved fresh-install baseline;
installed legacy policy migration is outside that baseline. Nonempty
stage retirement, interrupted cleanup, capacity and publication faults
are source-tested, not claimed as installed fault injections.

Final source integration on 73b3c93bb31937cf8c16ad1133bec1a9a92e9785:
format (2195 tracked files), generated catalog (37 tools), go vet ./...,
go test -count=1 ./..., and Python unittest discovery (1153 tests)
all passed in operation d515f731c3e1afbfa832096f41b31046.
P5 is pending hosted checks and the owner merge decision.
