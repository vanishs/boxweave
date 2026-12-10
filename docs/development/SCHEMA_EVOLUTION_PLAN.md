# E3a — persistent schema evolution

Status: **owner-directed compatibility policy adopted; research and design
baseline recorded; implementation and acceptance OPEN**. PR [#283](https://github.com/vanishs/boxweave/pull/283).
Starting v1: `3d97cc7a3000e6fb495d1d2187720c3c7a7be1a0`.
Research checkpoint: `14ccee6f426079fd1bb2c957a6abf5539f9ab8be`.

## 1. Decision and scope (2026-12-10)

The owner confirms that the pre-publication freedom to redesign disposable
database schemas without migration is over. A supported Stable installation
now creates persistent user data. Preserve that data across supported newer
BoxWeave versions through tested, explicitly versioned forward migrations.
Treat a schema change as a compatibility obligation of the release, not a
reason to demand that users recreate Boxes or credentials.

[D-061 and D-063](https://github.com/vanishs/boxweave/blob/06d27434b11997e9254822c122483c9dacba12a3/docs/decisions/DECISIONS.md)
already distinguish the disposable pre-release period from the first supported
release. See the [historical owner clarification](../history/development/EXECUTION_LOG_PRE_RC14.md)
and [original E3a row](https://github.com/vanishs/boxweave/blob/4c12739ddc8ecf7e5fcab2839d247f8a3f6d9866/docs/development/ENGINEERING_RELIABILITY_PLAN.md).
E3a was deferred from script-only #276; it is now active in #283 before the
remaining Labels implementation. The canonical prospective policy is
[versioning](../process/VERSIONING.md#upgrade-compatibility-is-separate).
Do not rewrite historical evidence or enroll unsupported development schemas.

Deliver a small reusable schema-evolution mechanism and its first real
transition (8 to 9, Box labels). This is not a general database engine,
background migration service, ORM replacement, parallel ledger, disaster
restore, arbitrary schema repair, downgrade (E3b), or Incus compatibility
redesign (E3c). Keep ordinary controller admission/ownership, existing
MCP and native approval boundaries. No new MCP or general-purpose CLI
migration endpoint is needed. The existing reviewed forward upgrade is the
operator-facing entrypoint; its matching installer and Resume continue the
same original. No production publication or unrelated host mutation implied.

## 2. Evidence: what actually needs compatibility

### Published sources

On 2026-12-10, the GitHub release inventory returned eight published
non-prerelease v1 versions. Exact release-tag source comparison of
`internal/state/store.go` (schemaDDL and schemaIndexes), the entire
`internal/state/file_transfer_schema.go` appended schema source, and
`internal/install/forward_upgrade_plan.go` found the same complete declared
DDL/index definitions, schema number 8 and forward baseline
`scoped-v2-schema8-forward-v2` in all eight.

| Stable | Exact released source |
| --- | --- |
| 1.0.0 | `4b27f01994064d664286e88d16a94deba7b0f838` |
| 1.0.1 | `1f85fc3dccb7eac9272be52b0529d0d7625045c1` |
| 1.0.2 | `6f55f8838b5704f52590bce0bd6a21c98a68843d` |
| 1.1.0 | `d49f77ab64daf456a687d48465626c3daaebe9c3` |
| 1.2.0 | `b03327fe8e699ea3ef221b6d797b4ae695ff1ac2` |
| 1.3.0 | `6f7aca508c64002947a259de48ef2ef6b38db920` |
| 1.3.1 | `2798b5579ae834b2910418356516d012d218a4fb` |
| 1.3.2 | `3d3ed29bc293202a3a01800d247aea7f8b900c48` |

The [published stable record](../../CURRENT_STABLE_RELEASE.md) at entry is
1.3.2. One v8-to-v9 storage edge therefore covers their common declared
schema, not eight copies of migration code. This is source comparison,
**not** eight successful installed upgrades or proof that every release
uses identical logical intent formats, native preparation policies,
service units, Guard journals or current state. Verify release fixtures,
representative logical records, actual source/target eligibility and
native conditions separately. Keep same-version/different-build,
downgrade, unknown lineage, foreign and unsupported historical schema
refusal. Do not promise unconditional upgrade for a blocked original.

### Current implementation map

| Domain | Current source / constraint | E3a responsibility |
| --- | --- | --- |
| Ledger | [Store](../../internal/state/store.go), [appended schema](../../internal/state/file_transfer_schema.go): one version row; exact table/index fingerprints; foreign trigger/view refusal; single writer, WAL, FULL sync, foreign keys | Freeze exact historical definitions; select a closed versioned transition; fresh and normal open validate current schema only |
| Read paths | [diagnostic snapshots](../../internal/state/diagnostic_snapshot.go), [protected Root read-only audit](../../internal/state/network_audit_read_only.go), Doctor and local export | No writable initialization. Only explicit upgrade observation can read an eligible exact old schema; normal service/Root/CLI entrypoints stay strict |
| Logical formats | [operations](../../internal/state/store.go), [create intent](../../internal/state/network_scoped_create.go), [replay](../../internal/state/replay.go), [operation resources](../../internal/state/operation_resources.go) | Preserve original canonical bytes, hashes, IDs, Actor, key digest, events and history; new optional fields do not recanonicalize old intents |
| Ownership and dependencies | owned_boxes, volumes/images/artifacts, claims, Peer/Forward, network/address state and tombstones | Preserve exact ownership, incarnation, relationships and allocation; label migration starts empty; never infer native ownership from a copied DB |
| Authentication | credentials, OAuth grants/access/refresh/clients/config and cursor secrets | Preserve grants, revocations, expiry, original attribution, replay and existing cursor semantics; do not issue new credentials as a migration side effect |
| Upgrade | [review](../../internal/install/forward_upgrade_plan.go), [gate](../../internal/install/forward_upgrade_gate.go), [apply](../../internal/install/forward_upgrade_apply.go), [receipt](../../internal/install/forward_upgrade_receipt.go) | Separate version ordering, baseline/protocol and schema; bind the exact route to the existing original/fence; extend only the relevant transitions |
| Continuity | [logical witness](../../internal/state/forward_upgrade_witness.go), [native/external witness](../../internal/install/forward_upgrade_witness.go) | Full old/new validation, deterministic explicit transformation witness, preserve original external and native invariants |
| Non-DB state | [state family inventory](V1_CONTROLLER_DISASTER_RECOVERY_P3_DECISION.md), manifest, service unit/overlays, root journals, external stages/archives, Incus and Guard | No unrelated changes; keep coherent native/external postflight. SQLite alone is not a host backup |
| Distribution/maintenance | [installer core](../../scripts/install_core.py), [uninstaller core](../../scripts/uninstall_core.py), [BOB](../../scripts/bob_lifecycle.py), [CI candidate](../../scripts/ci_candidate_build.py), [N2 native harness](../../scripts/n2_installed_lifecycle.sh) | Inventory fixed schema/baseline assumptions, generated wrappers, Python SQL and release witnesses. Version-aware current vs historical readers; do not reinterpret immutable old artifacts |

A literal inventory from original source lab operation
`f46bbff51fd55809f5182e81e841ddb1` (guest exit zero) identified fixed schema 8
checks in install_core, uninstall_core drain-cancel proof, ci_candidate_build,
N2 installed Python/shell, example MCP smoke and their tests; BOB and installer
review bind the old baseline literal. Go consumers include build-info,
Doctor, historical project preparation, fresh stage/receipt recovery,
local artifact identity and forward review/receipt. Complete the actual
caller inventory (including docs audit, protected release inputs and all
native workflows) before modifying constants. Preserve old fixture contracts
where they are deliberately pinned. Change current candidate assertions to
the current expected schema, never accept any schema number.

The P1.1/P1.2 prototype is useful evidence, not the new framework:
`54d9bf70` and `14ccee6f` implement label set primitives and an in-transaction
exact additive DDL/witness proof. Six focused tests and then eight top-level
tests plus subtests passed (operations `9c9c2fd2a078469a1e61602f08ce2e17`
and `3413a2b1680be822fedbbaf63325c3a6`, both exit zero).
Ordinary production SchemaVersion is still 8. The prototype refers to the
current DDL arrays as its source; freeze that source independently BEFORE
bumping the current schema. Its v9 projection only accepts an empty label
table and normalizes one version row. It intentionally rejects unsettled
work. It is not installed migration, a general proof for future data
transforms, or authorization for a live migration.

## 3. Architecture decision

| Option | Assessment |
| --- | --- |
| Continue fresh-schema-only | Unacceptable for supported released data; would turn ordinary feature upgrades into destructive recreation |
| Automatic migration on Store.Open/serve | Poor fit: multiple controller/Root/CLI/maintenance openers and a strict reviewed upgrade fence; startup cannot infer authorization, quiescence or native compatibility |
| Separate generic migration CLI/framework/ORM | Duplicates authority, lifecycle and recovery; extra dependency and broad execution surface without demonstrated need |
| Existing reviewed upgrade + small typed Go migration registry | Selected direction: one writer, existing maintenance original, explicit immutable edges and exact data-preservation contracts |

### 3.1 Version dimensions and registry

Keep these distinct: published binary SemVer (ordering/MCP change),
installation lineage and helper/receipt compatibility, SQLite schema
integer, and persisted per-domain intent/receipt versions. Do not increment
SQLite schema for every binary release. A table/index/constraint/trigger
or persisted-format change needs a classified compatibility review.
Same-schema behavioral or logical-format changes may still require
explicit versioned readers and replay regression; a DDL match is not
sufficient evidence.

Use a small compiled registry of explicitly implemented consecutive
schema steps with immutable source/target fingerprints and stable step
identities. Each step defines allowed SQL changes, preconditions,
transactional apply, exact postconditions and a migration-specific logical
continuity verifier. No dynamic user SQL, plugins, best-effort skipping,
schema guessing, inferred changes from SQLite names, or generic ignore list.
Keep one current initial schema and immutable old definitions; derive the
next fingerprint from reviewed differences without mutating old slices.
Validate registry for gaps, duplicate edges and incorrect fingerprints.
A future target supports a complete chain from an explicitly eligible
published schema, not installation of every intermediate binary.
A missing step refuses before changes. Do not invent a 9-to-10 step until
needed; test chain planning with isolated synthetic transitions.

The old baseline string embeds schema8. Prefer a stable lineage identifier
independent of the schema integer for the new lineage; select its exact name
during implementation after auditing all Go/Python/release/manifest/receipt
consumers. Explicitly recognize only the supported old baseline+8 to new
baseline+9 pair and the verified current-lineage same-schema case. Future
pairs require declared compatibility. Do not silently reinterpret old
baselines, loosen the old exact validator or accept arbitrary old
candidates. Bind the source and target baseline/schema in the manifest,
candidate build-info and upgrade review/receipt. Keep the original
same-schema path/witness for unchanged cases, including future v9-to-v9.
An existing interrupted receipt belongs to its original coordinator;
preserve old reader/receipt behavior or refuse actionably with exact
original Resume guidance. Do not translate or overwrite unfinished
maintenance receipts to fit the new version.

No new migration-history table is necessary merely to remember a successful
first atomic edge: version, exact fingerprint and existing original upgrade
receipt already identify the transition. Evaluate a compact migration
history only if future replay or multi-step proof truly requires it.
Do not change the existing one-row schema_version into an ambiguous
append-only list. Keep the first edge small enough to be reviewed.

### 3.2 First step (8 to 9)

- Add `box_labels` with (box_uuid,key,value) primary key and exact foreign
  key, plus the reviewed lookup index. No synthetic data and no inheritance
  into old Boxes; the new table starts empty. Existing rows and columns
  remain bit-for-bit equivalent in the canonical logical witness, except
  the single version value. SQL DDL, version update and independent
  verification belong to one SQLite transaction; any error rolls back.
- Fresh v9 creates the exact declared target schema. Normal v9 open and
  read-only ordinary entrypoints refuse unmigrated v8, future, corrupt or
  foreign schemas without writes. A v8 reader must refuse v9. No fallback
  create/reset. Explicit upgrade read-only observation can use only the
  verified source or exact target allowed by that review and phase.
- Seal the complete logical v8 ledger using the existing bounded,
  deterministic witness. Validate all old DDL/indexes, one version row,
  integrity, foreign keys and blockers. Compute the v9 projection only
  after validating full new fingerprint, foreign keys and exact empty
  labels; normalize only the version and exclude only the verified empty
  new table. Compare every old row and column including original receipts,
  secrets (hash in memory, never print), timestamps, tombstones and sequence
  state. Detect any changed old row, unexpected label or unrelated DDL.
  Future non-additive steps need their own explicit preservation and
  transformation verifier; never reuse a projection to hide arbitrary data.
- Keep the normal full same-schema logical digest, which includes real
  label rows after upgrade. During v8-to-v9, record the sealed source
  witness, route/step and exact target witness/proof as needed in the
  original upgrade receipt; Resume must compare against that sealed
  evidence, not a newly chosen baseline. Bound rows/bytes and preflight
  disk/capture/transaction requirements; if existing bounds fail, diagnose
  rather than remove them. Use actual SQLite driver and durability settings.
- First schema-changing upgrade initially requires all relevant work to be
  settled under existing policy. Re-evaluate whether exact existing
  independently proven retained-Create/Update exceptions can be preserved
  without transformation; until specifically implemented/tested, report
  the narrower migration condition before Apply. A protected arbitrary
  UNKNOWN remains a blocker. Migration never performs recovery, clears
  claims or replays native effects.

### 3.3 Execution and crash consistency

Reuse the trusted target coordinator and root-owned original receipt;
do not make Python or an ordinary DB open a second writer. Proposed phases
are refinements of existing DRAINING / SEALED / ACTIVATING / STARTING /
COMPLETE, not a second maintenance protocol:

1. Plan: verify installed and candidate exact versions/digests, source
   manifest/lineage and schema, registry route, native/Guard conditions,
   persistent blockers, candidate availability and estimated space. Read-only;
   bind the exact ordered route and immutable step IDs to the reviewed
   original. Do not create tables, mutate service, or reserve state.
2. Apply: recheck original review, acquire existing maintenance/request and
   lifetime fencing; drain authorized work, stop only the controller and
   lifecycle helper as today. Guard and Incus remain active. Recheck native
   preimage, cold ledger and external state with the existing strict
   checks. Persist the sealed witness before any migration.
3. Migrate the existing canonical ledger using a narrowly scoped writer
   under the existing exclusive fence and the appropriate installed service
   identity/permissions. Validate exact source again in the transaction,
   apply the registered step, verify target, commit once. Preserve DB inode
   and ownership; never replace with a diagnostic copy, use a permissive
   opener or run unfenced as an ordinary CLI. Audit WAL/SHM ownership,
   journal mode, synchronization, foreign keys and crash consistency;
   no generic root writer, no permission widening. Implement the smallest
   trusted service-identity handoff if needed, tied to the exact reviewed
   receipt and existing exclusive gate; test it before adoption.
4. On interruption, the database is either the exact sealed old schema or
   the verified committed target for the original. The original receipt
   phase must distinguish before/after/ambiguous acknowledgement. Resume
   validates schema, witness, candidate and original route; finish the
   uncommitted step or recognize the committed step without reapplying.
   Unknown/mixed state, missing candidate or mismatch stops with the fence
   retained. Cancellation is available only before irreversible activation
   under existing cancellation semantics; after schema commit, complete the
   same forward original, never restart the old binary. Define and test
   cuts before DDL, before commit, after WAL commit/before receipt ACK,
   before binary/manifest activation, before service start, and before
   final release. A reboot uses the existing boot-epoch/native continuity
   policy, not a new approval.
5. Activate matching binary/manifest/unit using existing mechanisms;
   start the target only after target schema is proven. Check both native
   and ledger continuity under the fence and independently verify running
   build, service/Root readiness, external files and authenticated MCP.
   Release only the original fence after all checks. No guest restart
   intended for a controller-only upgrade. Same-schema upgrades use their
   unchanged full-witness path.
6. Report typed source/target schema, route, phase and bounded failure
   reason, not credential values, raw SQL or database contents. Resume
   retains original identity. The installer remains the normal operator
   interface; no manual DB editing.

SQLite transaction rollback before commit is not a product downgrade.
After committed schema change or new writes, forward-only recovery remains
the contract. E3b remains deferred. For v8-to-v9 use transactional DDL and
existing protected snapshot/witness facilities; evaluate capacity and a
private preimage archive only if needed for concrete failure diagnosis or
future irreversible transformations. Never call the existing Doctor copy
a restore backup; never restore an older ledger automatically (it can lose
new originals or resurrect revoked credentials). A future coherent
backup/disaster-restore feature is separate per [P3 decision](V1_CONTROLLER_DISASTER_RECOVERY_P3_DECISION.md).
Any retained migration evidence must have explicit owner-private access,
bounded space/lifetime, no secret output and an identified cleanup contract.

## 4. Ordered implementation and acceptance

| Step | Deliverable and exit criteria |
| --- | --- |
| E3a.0 | Historical decision, immutable stable source inventory, actual reader/writer/fence map and approved policy; this document is the research checkpoint. |
| E3a.1 | Exact immutable v8 and v9 definitions, small typed edge/route planner, strict source/target validation, fresh v9 fixture; refuse unknown/newer/foreign schemas and missing/gapped routes. Pin oldest Stable and current Stable source fixtures; do not enable startup migration. |
| E3a.2 | Integrate migration transaction and explicit preservation witness; prove all old logical rows, foreign-key integrity, unchanged original intent bytes, no-op repeat/rollback, old reader refusal and no new table rows. Tests for corruption, capacity, injected failure and changed sealed state. |
| E3a.3 | Integrate with existing forward review/apply/resume/receipt, service-identity writer and fences; audit version/baseline, source/target reader boundaries, binary/manifest/unit order, interruption and refusal. Verify old same-schema path. No real retained-host write before plan ready. |
| E3a.4 | Reconcile all schema/baseline consumers, installer/uninstaller generation, Doctor/Recover, BOB, candidate/build-info and existing release/native tests. Current vs pinned historical inputs explicit. Update supported migration/compatibility documentation after proving behavior. |
| E3a.5 | Exact-source integration and independently verified installed migration from genuine published v8 to new candidate, fresh v9 and v9-to-v9 forward upgrade; actual interruption/resume and auth/native/ledger continuity. Retain all existing quality/native/release gates. |
| E3a.6 | Final architecture and implementation review, installed evidence/remaining blockers; record supported source families, actual demonstrated versions, and user-facing upgrade/Resume guidance. Only then sign off E3a and complete remaining Labels lifecycle/MCP acceptance. |

E3a.1–.4 are the schema foundation of Labels P1.3. E3a.5 may use the
first integrated Labels candidate once P1.3/P2 are available, to avoid
duplicated install work and prove the actual feature. E3a.6 signs off
migration before final P3/P4 acceptance; no artificial circular gate.
Stage each independently useful code change with focused tests and retain
material evidence. Keep #283 as one reviewable feature plus foundation
unless the implementation scope warrants a separate dependency PR;
avoid unrelated E1/E3b/E3c rewrites.

### Acceptance matrix and CI strategy

| Family | Required proof |
| --- | --- |
| Exact schema | Genuine old-release fixture and fresh target, full fingerprint/one version/quick_check/foreign_key_check; old ordinary reader refusal, unsupported older/newer, mismatched DDL/index, extra view/trigger, foreign database, missing file |
| Atomicity and recovery | SQLite transactional failure and process-cut tests around commit/receipt boundaries, exact-original Resume, repeat acknowledgement, no rollback to old binary after commit, refusal for stale approval/candidate or foreign changes |
| Preserved data | Nonempty ledger (owned/deleted Boxes, original operations/events/claims, explicit history, credentials/OAuth including revoked/expired, volume/image/artifact/file/network/peer/forward records where applicable, cursor secret and sequence values). Compare complete sealed witness, plus actual representative auth and idempotent replay before/after. No secret values in evidence. |
| Authorization/fencing | Normal CLI/serve/Root reader reject old schema without writes; no admission while sealed, no competing writer, retained UNKNOWN and unrelated active native effect still refuse; exact scope and no global native reset |
| Installed | Use verified published 1.0.0 and 1.3.2 sources/artifacts for earliest/latest Stable family fixtures; select other genuine versions when distinct logical/native policy or unit transitions require proof. Rehearse nonempty upgrade on suitable owned disposable L1 with existing independent installed lanes; preserve guest/Incus/Guard, original native identity, file/Artifact bytes and credentials. Distinguish source fixture from actual install. Record unsupported conditions rather than hiding them. |
| Consumer and release | Fresh target, same-schema target upgrade, installer/uninstaller/Doctor/BOB paths, authenticated MCP refresh and backward-accepted inputs, exact catalog, full applicable Go/Python/race/format/distribution checks and existing native matrix. Add focused migration coverage to existing upgrade CI path where practical; no redundant full matrix per tag, no skipped assertion or source test substituted for real migration. Both architectures follow current candidate packaging and applicable installed acceptance policy. |

A future release that changes schema must include exact source and target
fingerprints, supported ordered routes, representative real upgrade
evidence, interruption/refusal tests and operator guidance before Stable
publication. Do not tie compatibility to an arbitrary short numeric
version window: retain the supported released-schema chain while it is
valid for v1, and explicitly document/test any future support change
before publication. Reuse the same chain on all verified published source
families, not arbitrary database copies or development variants. This is
the prospective development obligation, not a claim that current v1.3.2
already migrates. No per-commit version bump. Labels changes public MCP
descriptions and parameters, so expected release classification is Minor
per [versioning](../process/VERSIONING.md), resolved by actual release
comparison at publication preparation.

### L1 test3 is a separate installed acceptance target

Prior #283 read-only observation: `1.2.0-0.gpu.9`, schema 8,
source `ab17504f04064269f8befaa4ce14a91963082100`, ready. Exact retained
UNKNOWN Start `ff803682f851521acb63f3dad9dea7e0` had
ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE, APPROVAL_REQUIRED and
LOCAL_REVIEW_REQUIRED. Preserve it and the affected Box. That is an
unpublished development build and an existing maintenance blocker,
not an automatic Stable compatibility target or a reason to weaken the
schema design. Before P3 verify actual installed identity, source
eligibility and read-only upgrade plan. If blocked, record the exact
reason; independently prove supported published-source upgrade in an
authorized disposable fixture without misreporting test3 as passed.
No mutation of test3 during E3a planning; no release, merge or
downgrade authorized here.
