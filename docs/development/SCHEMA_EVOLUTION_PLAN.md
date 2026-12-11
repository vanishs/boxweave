# E3a — persistent schema evolution

Status: **owner-directed compatibility policy adopted; research and design
baseline recorded; implementation and acceptance OPEN**. PR [#283](https://github.com/vanishs/boxweave/pull/283).
Starting v1: `3d97cc7a3000e6fb495d1d2187720c3c7a7be1a0`.
Research checkpoint: `14ccee6f426079fd1bb2c957a6abf5539f9ab8be`.

## P1.4 scope update (2026-12-10)

The active implementation direction is now [native KV and revised P1 gates](BOX_LABELS_PLAN.md#p14--native-single-value-kv-research-and-superseding-decision). Retain E3a migration infrastructure and E3c native Project evolution, but production remains exact Schema 8. The unpublished 8-to-9 labels transition becomes an executable test-only example, including isolated installed-candidate migration and interruption/Resume proof. No production v9 registration, no normal-release demo entrypoint, and no unnecessary schema bump. Historical E3a.0–.5 evidence below describes the original candidate; do not treat it as acceptance of the revised candidate. E3a.6 remains open and is split into normal v8-to-v8 and isolated example proof.

## 1. Historical decision and scope (2026-12-10)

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

## 2a. E3a.0 architecture re-review (2026-12-10)

Owner request: complete E3a.0.1–.6 in sequence, revising the design when
evidence contradicts an earlier idea. Reviewed exact #283 head
`1478bae89fea9eab311300b53660b77639581024`. This is a design checkpoint,
not implementation or installed acceptance. Retain the released-source
inventory above. The goal is inexpensive, verifiable evolution, not
avoiding future schema numbers.

### E3a.0.1 — Comparative research

- Incus 7.0.1: [actual cluster DDL](https://sources.debian.org/src/incus/7.0.1-5/internal/server/db/cluster/schema.go/)
  separates instances, projects, storage volumes, devices and their
  configuration tables; FK relationships and per-parent unique keys
  constrain the latter. The [ordered updates](https://sources.debian.org/src/incus/7.0.1-5/internal/server/db/cluster/update.go/)
  include real table rebuilds and row-count checks, not just additive DDL.
  The [schema implementation](https://sources.debian.org/src/incus/7.0.1-5/internal/server/db/schema/schema.go/)
  runs updates transactionally and can flatten the current schema for
  fresh initialization. [Database documentation](https://github.com/lxc/incus/blob/main/doc/database.md)
  describes its distributed state and pre-update backup. Adopt typed
  resource-specific tables, explicit migration steps and fresh/migrated
  equivalence. Do not copy cluster coordination, arbitrary configuration
  or SQL patches, startup migrations, or automatic rollback/restore.
- [Kubernetes Labels](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/),
  [Annotations](https://kubernetes.io/docs/concepts/overview/working-with-objects/annotations/)
  and [API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/)
  distinguish selection, descriptive information, desired/observed
  state, and optimistic concurrency. Adopt the separation of concerns,
  not a Kubernetes API server, reconciliation scheduler, resourceVersion
  on every object, single-value label cardinality or etcd storage.
- [containerd v2 metadata](https://pkg.go.dev/github.com/containerd/containerd/v2/core/metadata)
  scopes metadata by namespace and resource kind, with explicit versions
  and migrations. Its [transactional migration implementation](https://cos.googlesource.com/third_party/containerd/+/1abba0c96162254eb85b3350aec4dbe2684a94ef/core/metadata/db.go)
  runs the remaining ordered updates and commits the version with data.
  Adopt a transactionally coherent ordered route; not bbolt, a parallel
  ledger, or containerd's startup authority model.
- SQLite [type affinity](https://www.sqlite.org/datatype3.html),
  [ALTER TABLE](https://www.sqlite.org/lang_altertable.html) and
  [PRAGMAs](https://www.sqlite.org/pragma.html) matter more than abstract
  portability. A declared TEXT column is not proof of a TEXT storage
  class; future table rebuilds may need explicitly managed FK enforcement
  on an exclusive connection and post-copy checks. No arbitrary SQL,
  permissive schema opening or blanket foreign-key disabling.

Decision adjustment: Incus is authoritative for its native resources;
BoxWeave is authoritative for its own ownership, admission, receipts,
claims and Agent metadata. Do not build a miniature Incus database.

### E3a.0.2 — Complete Schema 8 table-domain inventory

The source DDL in [store.go](../../internal/state/store.go) and
[file_transfer_schema.go](../../internal/state/file_transfer_schema.go)
declares 25 application tables and 25 explicit indexes (excluding
SQLite-managed autoindexes and sqlite_sequence). Every declared table
is covered below.

| Domain | Tables | Review / future direction |
| --- | --- | --- |
| Schema | schema_version | One current row; version is independent of SemVer and installation lineage. Freeze historical definitions. |
| Identity | owned_boxes | UUID, Project, incarnation and tombstone; name is not identity. Existing partial unique active-name index; no generalized resource catalog. |
| Operations | operations, operation_events, recovery_audit, operation_resource_claims | Immutable original intent and scoped key; historical rows and claims deliberately outlive resource deletion. Action-specific typed payload readers, not generic JSON mutation. |
| Authentication and paging | credentials, cursor_secrets, oauth_config, oauth_clients, oauth_pending, oauth_codes, oauth_grants, oauth_access, oauth_refresh, oauth_attempts | Revocation, epoch, expiry and attribution are authority. Keep isolated typed tables and existing cursor semantics. Never use labels for access control. |
| Native relationships and fences | network_bindings, network_address_fences, peer_grants, forward_claims | Scoped UUID/incarnation and typed allocation constraints; deliberate retired/uncertain history. Audit relationship semantics before introducing any new FK or cascade. |
| Execution and output | exec_outputs, exec_output_gc, exec_output_gc_audit | Exact original-operation reference and retained cleanup/audit state. External bytes have separate identity. |
| Transfer | file_transfers, file_transfer_ranges | Typed constraints, original-operation FK, pending/verified state and external stage identity. |

Schema 8 does not declare independent owned-volume, owned-image or
artifact tables. Their native and external state is not automatically
owned because a controller DB contains a matching name or operation.
Use the existing [state-family inventory](V1_CONTROLLER_DISASTER_RECOVERY_P3_DECISION.md)
for the external persistence boundary; investigate each resource's
ownership authority before adding any metadata parent table.

Concrete gaps and dispositions:

- Historical schema definitions currently depend on mutable current DDL
  arrays in the Labels migration prototype. Fix before activating v9.
- The prototype's label length checks admit SQLite BLOB keys/values.
  Harden new DDL before freezing v9; keep Go UTF-8/control-character and
  cardinality validation as well.
- `owned_boxes` is tombstoned by UPDATE in lifecycle.go. A physical-delete
  FK cascade does not clear metadata on logical deletion. Explicitly
  remove labels in every verified retirement/tombstone transaction and
  prove that UNKNOWN or failed deletion does not clear them.
- The existing full logical witness uses JSON-marshaled scanned values;
  BLOB and TEXT can serialize identically (e.g. byte a and text YQ==),
  as can some numeric values. This is a witness-encoding limitation, not
  evidence of damaged production data. Preserve the historical witness
  reader/receipt contract; the new migration proof must independently
  commit to SQLite storage class and exact bytes, including NULL,
  integer/real distinctions, invalid UTF-8 handling, column/table
  boundaries and sqlite_sequence.
- Existing exact-schema validation, single connection, durable events,
  explicit claims, partial unique indexes and external native witnesses
  are strengths, not reasons for wholesale normalization. Existing
  references that deliberately retain tombstones or pre-native intents
  are not generic FK defects. No unproven schema rewrite or index tuning.

### E3a.0.3 — Long-term architecture and extension rules

One SQLite ledger and one controller-owned transaction boundary remain.
Organize by logical domain in the existing state package; do not create
eight new database layers, packages or tables just for symmetry.

| Data class | Rule |
| --- | --- |
| Identity/ownership | Native stable ID plus the existing scoped authority and incarnation where applicable. Never key durable metadata by display name. Establish a parent with a real FK when the domain has an authoritative local identity. |
| Searchable metadata | Bounded, case-sensitive multi-value string sets with exact pairs, typed parent and real FK. Reuse canonicalization and query conventions when a second resource genuinely needs them. |
| Descriptive metadata | If justified, separate bounded annotations or typed description from selectors. No arbitrary large JSON, secrets, authorization, scheduling or workflow engine in labels. |
| Configuration | Use typed columns for durable constrained facts, typed bounded versioned payload for appropriate operation-specific intent, and native SDK configuration for native settings. Single-value KV only for a proven extensible property family with validated keys. |
| Relationships | Explicit typed edges and cardinality, scoped identities and native verification; distinguish live dependent metadata from retained audit/claims. No universal polymorphic resource FK or graph. |
| Observations | Incus remains source of native state; persist only evidence or explicitly needed observations with source/time and freshness semantics. Never confuse native observed state, desired intent and verified settlement. |
| Operations/auth | Immutable admitted intent/receipt compatibility, independent typed readers and version-aware replay. Do not normalize old bytes in place or regenerate authentication. |
| Evolution | Exact schema manifests, consecutive immutable edges and separate versioned data/receipt formats. DDL compatibility alone is insufficient. |

Index from actual scoped queries and cardinality, not speculative
dimensions. Keep writes in the same existing Store transaction as
admission/settlement where relevant. For cross-resource discovery, first
compose typed queries; introduce a derived index only with a concrete
need, a rebuild contract and no authority semantics. A change to a
persisted field, enum, canonical encoding, collation or bound requires
compatibility classification even without DDL changes. Do not create
unused columns, global metadata registry, generic configuration store,
annotations, revision counters, triggers or resource relation tables in v9.

### E3a.0.4 — Future scenario review and SQL experiments

| Scenario | Extension route / constraint |
| --- | --- |
| Agent multi-topic discovery | Existing composite pair key and bounded conjunctive predicates; no DDL for more keys/values within limits. |
| OR, NOT or prefix selectors | Typed query evolution, cursor binding and measured plans; no DDL unless a demonstrated index need. |
| Descriptions/annotations | Separate typed column/table if use is established; do not overload label cardinality or turn arbitrary JSON into query schema. |
| Volume/Image/Artifact labels | First prove authoritative stable identity and verified retirement; then per-kind FK table or shared helper. A name, digest or historical receipt alone may not identify a current owned object. |
| Concurrent agents | Current serialized atomic pair patch and original idempotent receipt prevent lost independent pair edits. Conflicting same-pair edits follow committed order. Add explicit conditional revision only for a real compare-and-set contract; no blanket version column. |
| Native GPU/network capabilities | Typed native SDK and existing claims/intent; do not shadow Incus config. |
| New operation/payload format | Keep immutable legacy bytes and hashes, explicit dispatch/decoder selection with old format fixtures; logical version separate from DDL. |
| Multi-release direct upgrade or table rebuild | Plan all registered edges, validate each intermediate, prove declared transformations; do not install intermediate binaries or infer a route. |
| Retired data / UUID and name reuse | Keep tombstone and historical originals; remove only current verified dependent metadata. No reattachment based on names. |

Independent local Python SQLite 3.46.1 in-memory experiment on the
exact owned_boxes and prototype label DDL subset (not BoxWeave's Go
driver, full ledger, production, CI or installed acceptance):
1. Transactional DDL + version change rolled back to v8; commit reached
   v9. FK rejected missing parent; composite key rejected duplicate.
2. Same-key two values and a Project-scoped conjunctive filter worked;
   a different Project was excluded. EXPLAIN used the active-name
   Project index and label primary key, with temporary sorting. This is
   a tiny fixture, not scale evidence; require E3a.1/P1.3 query tests
   and a representative cardinality plan before adding any extra index.
3. BLOB keys/values were accepted by the prototype but rejected after
   adding typeof(...)=text checks. Tombstone UPDATE left label rows;
   physical DELETE cascaded. Both findings change the proposed contract.
4. A synthetic two-edge route with failure after the second edge rolled
   all changes back; successful route preserved the original identity.
   These are synthetic examples, not implemented v9-to-v10 migrations.
5. The JSON representation of base64 bytes and equal TEXT was identical
   in a small encoding demonstration; add real Go-driver storage-class
   regressions to migration proof.

These experiments are design falsification, not tests of the candidate.
Use real Go/SQLite fixtures, full historical DDL and durable original
upgrade tests in E3a.1–.5.

### E3a.0.5 — Versioning, transaction and recovery decisions

Retain immutable exact snapshots for each supported schema plus explicit
ordered migration edges, stable IDs, source/target fingerprints, typed
pre/postconditions, transformation witness and capacity estimates.
Fresh schema is a reviewed flattened snapshot; CI proves equality of
fresh and migrated DDL/index fingerprints and expected initial data.
Do not use mutable slices as historical contracts.

Default to one SQLite transaction for the entire planned bounded route:
validate exact source, each edge's pre/postconditions and intermediate
fingerprint, update the single version row within that transaction, then
commit only the verified final target. Roll back all steps on failure.
On restart the reviewed original recognizes only the sealed source or
verified final target; a surprising intermediate version fails closed.
Persist route identity and source/expected-target witnesses in the
existing durable receipt, with acknowledgement recovery after commit.
Design interfaces for per-edge verification without requiring a per-edge
durable checkpoint. A future oversized/nontransactional edge needs its
own explicitly reviewed checkpoint protocol and tests, not automatic
fallback to partial commits. No migration-history table in v9: current
version, immutable route and existing original receipt suffice for this
atomic contract. Revisit only with a demonstrated durable requirement.

Separate four compatibility dimensions: binary SemVer, installation
lineage/maintenance protocol, SQLite DDL version, and persisted payload
format. For legacy payloads without explicit versions, declare a stable
legacy decoder contract; do not backfill or rewrite bytes solely to tag
them. Version new incompatible encodings at their domain boundary.
Keep the old same-schema witness/receipts readable; add a distinct
typed migration witness format with unambiguous length framing and
storage-class/byte representation, verified against old and target
schema and bounded in rows/bytes. Test adversarial type changes, not
only changed counts. Do not imply the legacy witness is cryptographically
broken for its historical valid domain; the new proof is stronger.

Before considering a future table rebuild, preflight space, lock,
dependency order, foreign-key consistency and preservation evidence.
If an edge genuinely requires a different FK mode, explicitly design and
test connection-level handling before BEGIN; v8-to-v9 must retain
foreign_keys=ON. Never weaken ordinary validation or authorization.
Plan, fence, quiesce, migrate, activate, verify and Resume under the
existing reviewed upgrade original. No startup migration, old-binary
restart after commit, automatic old snapshot restoration, or unrelated
native change.

### E3a.0.6 — Schema 9 scope freeze and implementation handoff

Target is 26 application tables and 26 explicit indexes: all 25 v8
tables/indexes unchanged, one new `box_labels` and one lookup index.
No history table, generic resource registry, annotations, speculative
configuration tables, triggers, or foreign changes. Preserve prototype
semantics (32 pairs, 64/256 UTF-8 bytes, 16 filters, no surrogate ID).
Refine the *unpublished* prototype DDL before locking the fingerprint:

```sql
CREATE TABLE box_labels (
    box_uuid TEXT NOT NULL CHECK(typeof(box_uuid)='text')
        REFERENCES owned_boxes(uuid) ON DELETE CASCADE,
    key TEXT NOT NULL COLLATE BINARY
        CHECK(typeof(key)='text' AND length(CAST(key AS BLOB)) BETWEEN 1 AND 64),
    value TEXT NOT NULL COLLATE BINARY
        CHECK(typeof(value)='text' AND length(CAST(value AS BLOB)) BETWEEN 1 AND 256),
    PRIMARY KEY(box_uuid,key,value)
) WITHOUT ROWID;
CREATE INDEX box_labels_lookup ON box_labels(key,value,box_uuid);
```

The SQL above is the selected semantic DDL; E3a.1 freezes its exact
canonical fingerprint and adapts the prototype/tests. Service validation
still rejects invalid UTF-8/control characters, excess pairs and malformed
input; parent ownership/incarnation checks and terminal receipts remain
in the authorized transaction. Physical FK cascade is a last relational
integrity safeguard, not business deletion logic. No application or
installer is activated by this planning checkpoint.

E3a.1 exit additionally requires exact v8/v9 definitions independent of
current constants, registry route validation, fresh/migrated equivalence,
BLOB rejection, FK/uniqueness and synthetic multi-edge rollback tests.
E3a.2 exit additionally requires typed migration witness, preserved
legacy receipt handling, mutation/rollback and sealed-source proof.
E3a.3–.6 retain the existing reviewed coordinator, all-consumer,
installed-source and final acceptance gates below. P1.3 requires every
verified tombstone path to clear only current labels transactionally;
UNKNOWN/failed/no-effect and old originals remain unchanged. P2 retains
the agreed MCP surface, not a new generic metadata API.

E3a.0.1–.6 design review complete, with actual implementation and native
acceptance still open. No code change, service/database change or
L1 test3 operation was made. The local SQL probes do not establish
driver, scale, installed or full-ledger acceptance.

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
A missing step refuses before changes. Default to one bounded transaction for the complete route, with per-edge verification and no intermediate durable commit (see E3a.0.5). Do not invent a 9-to-10 step until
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
  key, plus the reviewed lookup index and explicit TEXT storage-class checks (E3a.0.6). No synthetic data and no inheritance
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
  Use the independently versioned typed migration witness specified in E3a.0.5, not just the historical JSON digest. Future non-additive steps need their own explicit preservation and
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
   apply the registered route with per-edge verification, verify target, commit once. Preserve DB inode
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
| E3a.0 | Historical decision, immutable stable source inventory, actual reader/writer/fence map and approved policy; E3a.0.1–.6 comparative architecture review, scenario probes, scoped DDL and implementation gates in section 2a. Design complete; implementation and installed evidence open. |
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

### Source implementation checkpoint (E3a.1–.2)

- E3a.1 commit `aca5423013b2104de7e1efa1540121b76555001b`:
  frozen historical Schema 8/9 definitions, exact pinned fingerprints
  (`733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e`
  and `bdac465dc92d453378ca590fcce1a7275f39d1b78dd4faa2cc7befcd910db735`),
  independent slices, closed ordered route planner, stricter new-label
  TEXT DDL. Actual first/latest released source declarations compared in
  isolated checkout. Go 1.26.10 focused tests (10 top-level tests plus
  subtests) passed in 1.162s at original
  `576927c230e849f11ff7231ea809180d` and 1.100s at exact committed tree
  `0bdf51324b1e08d7e92595ce5319de2214d3ebba` (original
  `e5af8cc7cac18743bcf87b4a7babfaa7`, exit 0).
- E3a.2 commit `e777a1b3a490f77d58958be6655c813a0d5eabb6`:
  typed, length-framed migration projection, actual SQLite storage classes,
  exact text/blob bytes and numeric bits, row-order-independent
  multiplicity-preserving digest, row/byte limits, source/target integrity
  and FK checks, single-transaction route apply. Historical witness format
  is unchanged. Tests reproduce the prior JSON BLOB/TEXT collision and
  prove refusal; exercise null/empty/invalid UTF-8/numeric distinctions,
  budget, rollback, synthetic two-edge failure, changed sealed rows and
  already-committed target recognition. 13 top-level focused tests plus
  subtests passed in 1.549s, original
  `667f518223c5dde27a040511d6f9fbca`, exit 0.
- Full state suite was interrupted by the guest command timeout (exit
  124, original `afda14c892f34eaa0965c6f571d183d5`). A verbose follow-up
  original `b207b2748ec1519e50f491e4dee2b600` verified the exact committed
  tree `8e6ddc21459fec3ea2bfb6dcd78cf67d8a891b7d` and passed the focused
  suite again (1.463s), then hit the deliberately bounded 65s Go test
  timeout (exit 1) in `TestNetworkHistoryBeyond256AndExactCorruption`,
  executing `scopedRetiredClaims`. `TestBoxListPage100` had progressed
  successfully; no deadlock or migration-specific failure was established.
  Full-suite completion and comparison of the slow history test against
  the pre-change baseline remain open; no full-suite pass is asserted. Complete representative full-ledger/credential/
  replay preservation fixtures and applicable full regression before
  final acceptance; do not confuse focused source acceptance with
  installed acceptance.

Ordinary startup remains Schema 8. The upgrade plan, receipt and coordinator
are still unchanged: E3a.3 must explicitly bind source and target schema
and baseline, preserve legacy receipts, read only the reviewed old schema
when inspecting an old ledger, acquire the existing exclusive lifetime and
request fence, seal the typed witness, run an authorized service-identity
transaction, distinguish precommit from postcommit Resume, then activate
the matching target. No normal startup DDL, new generic migration endpoint,
test3 write, installed upgrade, publication or merge was performed. E3a.3–.6
are open.

### E3a.2 closure and E3a.3 source checkpoint

- Complete state regression at `da1258923063914342bc557e2543ba27e2eae90a`
  passed in 198.843s with Go 1.26.10 (original
  `ce56df1d0e8f39ede583f542e2ab1852`, guest exit zero). The shorter
  previous deadlines did not establish a code failure. The new synthetic
  nonempty fixture covers all 25 historical tables and sqlite_sequence,
  independently compares every preserved table, verifies actual active/
  revoked/expired token behavior and exact original replay, conflict and
  no-op resume. Passed in 0.435s (original
  `20bc182a9bc79400fabdc01c245eb402`); committed as
  `f6d07d58a7a8f4478502a9a5fa173bb92f18d175` and repeated in the following
  targeted tests. E3a.2 source acceptance complete. Full integrated
  candidate regression and installed verification still required later.
- `9ce758e76c7b7aa8a0f70808e4703cf381647519`: exact-version private
  diagnostic capture and inode-pinned query-only audit adapters, ordered
  serializable route and typed edge digest. Current-only ordinary
  readers remain strict. Focused tests passed (2.382s, original
  `601f3cfd4fbad46abcb49370aa7ebe6a`).
- `495045304a1c57e4ec6e2b6921a2bdb46de1bdd1`: fixed existing-file
  migration writer primitive; nonroot production entry, mode=rw,
  WAL/FULL/FK checks, inode/owner and sidecar checks, sealed digest,
  atomic commit and repeat recognition. Private synthetic fixture
  proves missing DB is not created, unsafe sidecar and wrong witness
  refuse, and main inode is retained. Focused tests passed (2.341s,
  original `ae1cb868b9eae764543ce18942b6c6f3`).
  The installed root coordinator has not yet authorized/invoked this
  service-identity writer. The primitive is not a CLI/MCP command.
- `cf1fd9e590221a38628b5643d58f572a42c5c5c5`: explicit proposed new
  lineage `scoped-v2-forward-v3`, exact old lineage + Schema 8 to new
  lineage + Schema 9 route, stable v1 source eligibility for the schema
  edge, versioned review/receipt and phase-specific endpoint rules.
  Old same-schema review and receipt tests remain valid. Target manifest
  binds new schema; optional absent field preserves historical v8
  serialization. Route/phase, mismatch and development-source refusal
  tests passed (original `3c698ec7f1fca3b222f7373fdc4b6e27`); broader
  Forward/ArtifactLocalIdentity/Stage focused install tests passed
  (0.122s, original `49ee24790eb9f272bb6f766ebffbe2e2`).

E3a.3 remains OPEN. A temporary source-development guard refuses
schema-changing plan and receipt IO until the actual coordinator handoff
is wired. SchemaVersion/ForwardStateSchema remain 8; the live migration
is not enabled. Next work: use existing request/lifetime fencing and
exact reviewed target to invoke the service-identity writer; bind the
sealed original to MIGRATING before commit, independently verify the
target and external/native continuity before ACTIVATING, refuse
cancellation after the irreversible boundary, and exercise interruption
and resume. Remove the temporary guard only with those integration
checks; reconcile all schema/baseline consumers before enabling Schema 9.
The E3a.4 consumer inventory already includes install_core, bob_lifecycle,
ci_candidate_build, uninstall and N2 scripts, Go stage/manifest,
build-info, artifact identity, and protected native readers. No L1 test3,
installed ledger, service, publication or merge changed during this
checkpoint. E3a.4–.6 are not accepted.

### E3a.3–.4 source acceptance and E3a.5 preflight (2026-12-10)

This checkpoint supersedes the implementation status in the earlier
checkpoints above. E3a.3 and E3a.4 have passed source acceptance;
E3a.5 and E3a.6 remain open.

- `7aa834aa7b7134787f3a2b30af33dd11aedae5a1`: the reviewed coordinator
  durably records MIGRATING before dispatch, invokes the fixed writer
  under the service identity with inherited exclusive gate and root-peer
  verification, and distinguishes uncommitted source from committed
  target. Cancellation after MIGRATING is refused; resume is bound to
  the original receipt, candidate and witness. Five synthetic phase-cut
  recovery tests and real Linux child-process lock inheritance tests
  passed (original `ccd18bbaf10a50e8adb6cb050487cb9f`, exit 0).
  Full install/CLI suites passed (17.302s/1.500s, original
  `1ffe765bba0b6ad1423e3f990a6ef72d`). These are source tests,
  not an installed service interruption trial.
- `abaf0a08a25f772558782a515d1692655d362b60`: installer core,
  generated installer and BOB accept the exact reviewed migration route
  and select the staged target for migration receipt status/resume.
  47 focused Python tests passed (original
  `156ee4a86973716e7f02cf6a95a2d331`).
- `5b4acc523692da91fc14bf08e93334e17d3ca98a`: development
  candidate activates Schema 9 and the reviewed migration coordinator,
  baseline scoped-v2-forward-v3. Fresh databases use exact v9 DDL;
  ordinary openers remain current-only, legacy reads are explicitly
  source-bound, and same-schema witnesses use the observed schema.
  Manifest/stage/artifact identity, historical preparation, uninstall,
  CI/native acceptance readers and historical fixture tests are
  reconciled. Full Go regression (`go test -count=1 -timeout=8m ./...`)
  passed, including State 201.835s, Control 23.091s, Install 17.552s
  and CLI 1.601s; 89 additional Python tests passed (original
  `92bb4fbdcc8cc4b6ee7ade33b874a2e1`, guest exit 0).
  An independent clean checkout at the exact GitHub commit built a
  real local test candidate (version 1.4.0-rc.1, not a release decision),
  SHA256
  `ef9bdd43a176c5f9a786cb42e518295ad6f52259860a19245be8671341c3af5e`.
  129 Python tests and a real fresh SQLite smoke passed, including
  exact schema 9 and empty labels (original
  `100ad55bd787c6780daa2e89903736fb`, guest exit 0).
  This is not proof of a running installed controller.

**E3a.5 installed preflight:** created independent disposable L0-owned
Box pr283-e3a5-stable132
(`bb2b4235-e2f0-4c20-8c3a-182da7e27cdd`, original
`a6171fd917e6c63e46562635232d1fb1`).
Official published v1.3.2 release assets were downloaded and independently
checked against SHA256SUMS and the GitHub release asset digest. Actual
binary build-info reports 1.3.2, source
`3d3ed29bc293202a3a01800d247aea7f8b900c48`, Schema 8,
baseline scoped-v2-schema8-forward-v2; amd64 SHA256
`87893aea49038124a6b053b5cdcd3cdaa9d148cf98a862c1df65e310a5d2b396`.
Release artifacts are retained in the lab; download/preflight original
`fee202e2ea59a03f2b9fa6e20067299c` exited zero. Ubuntu 24.04,
nesting requested, no existing inner Incus/BoxWeave or ledger.
Guest /proc/1/attr/current and /proc/self/attr/apparmor/current report
unconfined despite AppArmor enabled in the kernel. The required nested
isolation has not been independently established. No inner install,
security override, outer-host change or migration was attempted.
A suitable independently verified confined disposable host or clean VM
is required for installed acceptance; a source test or successful release
download cannot substitute for it.

**Remaining gates:** finish Labels P1.3 lifecycle and P2 contracts on
the integrated candidate; independently verify genuine oldest/latest
published v8-to-v9 installations with nonempty data and actual
interruption/resume, fresh installed v9, v9-to-v9 forward upgrade,
authenticated MCP and native/external continuity. Complete final
applicable hosted CI and review before E3a.6 signoff. Candidate operator
guidance is forward only: review the exact target and source lineage,
apply the reviewed original, resume that same receipt with its exact
candidate after interruption; do not cancel once MIGRATING has begun,
restart the old binary on committed v9, or edit the database manually.
Published compatibility guidance remains pending demonstrated installed
behavior. No publication, merge or L1 test3 mutation.

### E3a.5 published-binary proof and hosted installed gate (2026-12-10)

This supersedes the earlier E3a.5 preflight-only checkpoint. The independent
nested lab and three previously used nested labs all report unconfined
AppArmor in the guest; this alone does not establish the outer confinement
or a migration defect. No isolation override, outer-host change, existing
lab mutation or L1 test3 migration was performed.

- Exact released amd64 binaries v1.0.0 and v1.3.2 were downloaded and
  matched the GitHub release asset digests and build-info. The opt-in
  `TestPublishedSchema8Migration` creates its private source DB with
  each actual historical binary, then seeds synthetic nonempty test
  rows via the existing Store APIs. Both real-release-produced layouts
  passed exact v8 validation, actual existing-file v8-to-v9 transaction,
  identical sealed digest and already-committed repeat, inode preservation,
  active fixture credential and original cancelled Operation replay.
  The v9 ordinary opener refuses v8; the actual old binary refuses v9,
  both without changing the database bytes. This is real released-schema
  evidence, not an installed native lifecycle or a real user's credential.
  Original download `71f90ebc8604fc99e06fe5fc0c50b094`; test
  `80035c7cca1ed24425abfca47098e2d4` exit 0 (0.700s).
  Commit `17eb75ec00ad30ecbdbf2f99b383bb42cbe60136`.
- Prior exact-head [quality run](https://github.com/vanishs/boxweave/actions/runs/48685691903)
  passed both architecture builds but failed the complete offline Python
  suite (1357 tests, one actual failure): the release gate's static
  assertion still expected Schema 8. Corrected the assertion to the
  exact Schema 9 candidate; all 17 focused stable-gate tests passed
  (original `35c00a44a23532e8040d572b20107175`; its later fixture
  admission error was corrected and rerun separately above).
- Found and reproduced a real service-identity execution defect: the
  root-private 0500 wrapper candidate cannot be re-executed as a
  nonroot service actor via /proc/self/exe. A disposable Linux
  cross-UID probe failed with permission denied on that path and
  succeeded on the same bytes in a root-owned 0555 staged file
  (original `64efe2c3a03371905d0ca3dacdba15ff`). The worker now
  selects only the exact existing, independently verified protected
  staged candidate; the child still verifies its own hash, parent,
  receipt and inherited locks. No broader executable permission or
  authorization mechanism. Real cross-UID and inherited-lock tests
  passed (0.167s, original `5b9e7389e9d4fcdbb231d5beb066d65b`).
  Commit `b4c43483a06a827cd6ce0106017da588edcfc6ff`.
- That commit adds a focused independent hosted-VM proof using the
  existing signed APT bootstrap and reviewed install paths, not a
  replacement for the native/release matrix. The three lanes exercise
  actual published v1.0.0, v1.3.2 and fresh v9; candidate versions
  1.4.0-rc.1 and 1.4.0-rc.2 are test build identities only, not release
  decisions. Require an actual running guest, original actor and
  replay continuity, retained guest file/output and PID, original
  inode, a bounded real coordinator interruption at MIGRATING for
  v1.3.2 with exact-original wrapper Resume, and v9-to-v9 reviewed
  upgrade. A missed phase cut is not a pass. Format, YAML, shell and
  Python syntax checks passed (original `86fc0cfcccb4e660bb8e8b29adecc6a7`).
  [Exact-source hosted run](https://github.com/vanishs/boxweave/actions/runs/48688693535)
  has started; at this checkpoint no lane has a verified completed
  result. [Quality](https://github.com/vanishs/boxweave/actions/runs/48688693474)
  and [native](https://github.com/vanishs/boxweave/actions/runs/48688693630)
  remain separate gates. No installed PASS is asserted.

### E3a.6 candidate compatibility guidance (not release signoff)

The intended supported transition is a verified published v1 stable
Schema 8 / scoped-v2-schema8-forward-v2 installation to the exact
reviewed newer Schema 9 / scoped-v2-forward-v3 candidate. Source
declarations match across the eight published releases; actual released
DB creation/transaction evidence now covers 1.0.0 and 1.3.2. Neither
this nor a compatible version string proves native installation
eligibility. Preserve unresolved originals and verify the reviewed
native policy, unit, host, artifact and persistent-work gates. No
unpublished older build is enrolled just because it has Schema 8.

Use the matching verified target installer and normal explicit
upgrade review/apply route, not fresh install over the existing
controller. A schema migration never occurs on ordinary startup.
On interruption, use the same target wrapper's upgrade-status and
upgrade-resume with the original project, host digest and review
digest. The protected staged target is the coordinator for the
migration receipt; the historical binary cannot interpret it.
DRAINING/SEALED are the only potentially cancellable phases with
verified unchanged source. MIGRATING is already irreversible for
cancellation even if SQLite has not yet committed. An exact committed
target is recognized on Resume without repeating the transaction.
Do not replace the candidate, edit the database or root receipt,
restart the old binary on Schema 9, or attempt downgrade. Missing
stage bytes, unexpected schema, changed witness or unresolved effects
require exact local diagnosis using the existing original.

E3a.5 still needs actual installed results, and E3a.6 final signoff
needs that evidence plus final exact candidate review and applicable
CI. P1.3 Labels lifecycle and P2 public MCP integration remain open.
The final integrated Labels candidate must still pass its own
acceptance. Published user-facing compatibility claims remain gated.
No merge or release was authorized.

### E3c first slice — target-driven Project evolution (owner direction)

The prior hosted rerun (48689669515, exact head 117c7e9) completed
the real v1.3.2 interrupted migration and fresh-v9 lanes; the oldest
1.0.0 lane still refused the native quarantine policy before any
transition. This is a native environment gap, not a database route gap.

Owner direction: implement the smallest target-driven Incus transition,
then independently rehearse genuine released 1.2.0, 1.1.0 and 1.0.0 in
that order. Normal installed upgrade with data and native continuity is
the gate; only start the next source after the preceding one passes.
Keep the existing 1.3.2 crash/resume and fresh-v9/same-schema baseline
regression lanes separately. Do not add per-release migration switches
or a generic Incus migration framework. Downgrade, structural network
migration, arbitrary externally drifted Projects, and broader native
resource conversion remain outside this slice.

The upgrade Review binds the exact live Project writable preimage,
the target computed by the existing required-capability SET and
absent-only DEFAULT policy, and the explicit changed managed fields.
Unmanaged keys and present defaults are retained. Existing immutable
prepared-source records, scope, topology, Guard, ownership, active
operation, persistent work, credential and other native/file
continuity checks remain mandatory. The target is an independent
native evolution, including same-schema eligible transitions; no
database migration is invented for native-only evolution.

During the existing fenced MIGRATING phase, the coordinator updates
only the reviewed Project with the exact Incus ETag after quiescence.
The original source and target endpoint digests are retained in the
durable receipt. Source is required before the irreversible phase,
either exact endpoint is recognizable while MIGRATING, and target is
required before activation or target service startup. A lost native
acknowledgement does not clear the original or authorize arbitrary
replay. The independently double-read native witness projects only
the approved Project value and its ETag to the reviewed target;
all other resources and runtime identity remain bound. The original
fresh-install preimage is not rewritten. Fresh install, uninstall and
old reader semantics are not changed by this first slice.

Acceptance remains open until actual hosted/native evidence passes.
No L1 test3 or production Host mutation, publication or merge.

### E3a.5 installed proof and retirement regression checkpoint (2026-12-10)

Exact implementation head `66018ce0aef7404a38aa4f6febb5d16065aba858`:
[installed proof 48695477190](https://github.com/vanishs/boxweave/actions/runs/48695477190)
passed all five jobs, including the owner-ordered v1.2.0, v1.1.0 and
v1.0.0 normal upgrades, v1.3.2 interruption/Resume and fresh Schema 9
plus same-schema upgrade. The three older sources completed the actual
reviewed Project evolution with unchanged Box/PID, credentials, original
replay, guest data and ledger inode. The quality gate and two-architecture
build also passed ([48695477098](https://github.com/vanishs/boxweave/actions/runs/48695477098)).

[Native run 48695477089](https://github.com/vanishs/boxweave/actions/runs/48695477089)
failed two installed retirement lanes. Normal drain still required SQLite
version 8 in scoped_drain_sql_blockers, despite the existing exact
installed observer and Scoped read-only inspector supporting 8 and 9.
The stopped settled lane therefore misclassified ordinary drain as
exceptional offline retirement; its unrelated archive-proof refusal was
not a database migration failure. Correct the stale version check to the
same finite supported set (8, 9); keep unknown schema, unresolved original,
ownership and archive gates. Focused source tests exercise live and stopped
capture, supported/unknown versions and original history on both versions:
16 drain tests, 86 uninstaller tests and format passed, original
`da789fb4e0885a0a7700563a84925368` guest exit 0. Installed retirement
regression needs a new CI result. Do not close this remaining gate on
source proof alone.

E3a.5 installed schema foundation accepted at 66018ce; E3a.6 still
requires integrated Labels candidate and final regression. Resume the
remaining P1.3 durable metadata-only receipt and verified lifecycle
settlement, then P2 MCP, P3 exact installed acceptance and P4 final CI.
No extra E3c scope, downgrade or L1 test3 mutation in this checkpoint.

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


## P1.6 source checkpoint (2026-12-10)

The [paired migration example and isolated installed demo guide](../../tests/schema_evolution/README.md)
is the active reusable example. Source proof and remaining installed gate
are recorded in [the current P1.6 checkpoint](BOX_LABELS_PLAN.md#p161p165--reusable-migration-demo-and-installed-gate).
The private SQLite writer has been exercised in both directions; the
installed coordinator remains forward-only and single-edge. The normal
production build still refuses Schema 9 and registers no demo migrations.
Older 8→9 installed results below remain historical evidence, not proof of
this new isolated candidate.
