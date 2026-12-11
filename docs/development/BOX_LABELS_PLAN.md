# Box labels — development and acceptance plan

Starting source: `3d97cc7a3000e6fb495d1d2187720c3c7a7be1a0` (v1, VERSION 1.3.2).
Owner request: independent PR, research, implementation, MCP descriptions, installed
upgrade and actual MCP acceptance on L1 test3, then CI. No publication or merge
is implied.

## P0 — historical decisions and constraints (superseded by P1.4)

- One multi-value set of string pairs; no surrogate record ID. The table
  `box_labels` is keyed by (box_uuid, key, value); exact duplicate pairs
  cannot exist. Store in the controller's SQLite ledger, not Incus, a
  guest, a second database or a permission mechanism. Labels are shared
  descriptive metadata within the authorized Project, not actor ownership,
  an access rule or an authoritative workflow state.
- Exact case-sensitive UTF-8 comparison. Proposed bounds: at most 32 pairs
  per Box, 64 UTF-8 bytes per key and 256 per value, nonempty keys/values,
  no NUL/control characters. Bound filter count and result pages. Use
  deterministic key/value order. Do not place credentials in labels.
- Create can set initial labels. Clone/import default to no inheritance,
  may accept explicit labels. Rebuild, snapshot restore, Start, Stop retain
  them; verified deletion removes the current label rows. A failed or UNKNOWN
  native operation cannot silently remove or assign metadata to an unverified
  Box. Initial labels bind to the original intent and verified UUID; replay
  returns the original receipt, not a second mutation.
- Update uses explicit additive/removal sets, applied atomically, exact-pair
  deletion, no wholesale implicit replacement. Metadata-only update must not
  require stop/restart or perform native configuration writes; preserve
  authorization, original idempotency and lifecycle identity. If mixing label
  and native updates cannot establish one unambiguous settlement contract,
  initially require separate calls. Add/remove of the same pair is invalid.
- List supports key-only and exact key/value predicates, conjunctive matching
  across conditions. Match before UUID keyset pagination (native status
  may still yield empty pages with cursor). Bind filters to any applicable
  cursor contract and preserve exact-name/status/explicit-ID behavior.
  Get and List return deterministic bounded label sets, including empty sets.
  No raw SQL or arbitrary query language.

### Current constraints observed

Source survey (L0 source Box operation `6fe5552761929873c0403e03484bcd93`,
guest exit 0) confirms Schema 8, strict exact table/index fingerprint checks,
one version row, foreign trigger/view refusal, and no generic migration.
Forward upgrade seals the complete logical ledger before/after activation
and requires the installed forward baseline/schema. A new table requires
a deliberate supported forward-only schema transition, not a hidden
startup DDL, a replacement database, weaker validation, or an unreviewed
migration. Investigate a narrowly reviewed v8-to-v9 migration with
old-schema exact validation, new-schema exact validation, fenced and
restart-safe transition, preservation of all existing logical rows,
and explicit handling of interrupted upgrades; prove fresh, old,
new, invalid and refusal cases. Do not widen unrelated compatibility.

L1 test3 observed at `1.2.0-0.gpu.9`, source
`ab17504f04064269f8befaa4ce14a91963082100`, binary SHA256
`bd36a67b0ea597e15ddde72c2afb7656442bfa858c63b9fdfda938c9d587e7c4`,
Schema 8, Project user-1001, ready. It reports existing UNKNOWN original
`ff803682f851521acb63f3dad9dea7e0` concerning Box
`7d23f459-4539-4d5c-acff-04fcab4ba265`.
This is not a disposable new incident. Identify the exact outer host and
matching installed source, inspect the original and actual upgrade-plan
blockers, preserve existing state. No claim release, fault injection,
reset, downgrade or forced upgrade merely to obtain test evidence.
If the supported reviewed path refuses, record the original and blocker;
use a separately identified disposable fixture for valid additional proof,
not as a substitute for the requested target.

## E3a — historical first-transition plan (framework retained)

Owner decision (2026-12-10): the pre-publication no-migration policy is over.
The first Labels schema change is the first application of the reusable
[E3a schema evolution plan](SCHEMA_EVOLUTION_PLAN.md), not a feature-private
migration path. E3a.1–.4 precede the remaining P1.3 lifecycle integration;
E3a.5–.6 run on the actual integrated candidate before final P3/P4 sign-off.
Keep P1.1/P1.2 prototype evidence; freeze the exact v8 definitions before
changing the current schema. No production migration or test3 upgrade yet.

## P1.4 — native single-value KV research and superseding decision

Owner direction: use Incus native single-value KV; retain production Schema 8
and the E3a/E3c framework. P0–P1.3 remain historical evidence, not the active
storage design. Research source: `9fa0a180b1b1a2c5605093d2d8c4ed4ac18dfad5`.
No production code or L1 test3 state was modified during this research.

### P1.4.1–P1.4.3 — native contract and lifecycle

- Incus 7.7 client/server in an isolated project `pr283-p14-native` in disposable
  L0 Box `pr247-p5-stable-upgrade-lab` (UUID
  `6c3f3944-a564-47d7-b5e4-9ea202f671c9`); Debian 13 fixture instances only.
  [Instance options](https://linuxcontainers.org/incus/docs/main/reference/instance_options/),
  [REST filters](https://linuxcontainers.org/incus/docs/main/rest-api/),
  [guest API](https://linuxcontainers.org/incus/docs/main/dev-incus/),
  [SDK 7.7.0](https://github.com/lxc/incus/blob/v7.7.0/client/incus_instances.go).
- Create, set, overwrite, unset, Unicode/space value and live update worked.
  Empty value removes the key; reject it for set and use explicit removal.
  Instance-local config excludes profile-only keys; expanded config includes
  them. The guest could read the label through /dev/incus/sock. No secrets.
- Native filter eq ci.v1 matched ciXv1 as well (regex semantics); quoted
  single-token values returned unterminated-quote errors in this probe.
  A quoted space-containing value worked; anchored ^ci[.]v1$ matched the
  intended two instances. Conjunction and config vs expanded_config were
  observed. Do not promise exact equality through raw native filter input.
- Native PATCH stale ETag returned HTTP 412; fresh ETag succeeded, preserved
  unrelated config, and returned a synchronous response. Existing Go
  UpdateInstance uses PUT and an Operation; PATCH evidence is not proof of
  its asynchronous settlement. Reuse existing SDK PUT + ETag path first.
- Clone and native export/import inherited instance labels. Snapshot restore
  restored old labels. Start/Stop preserved them; deletion removed the instance
  and its metadata. Rebuild preserved labels on a snapshot-free instance;
  rebuild with snapshots refused. These are Incus results, not yet BoxWeave
  lifecycle acceptance. Native copy of a snapshot-bearing instance also had
  snapshots. No new policy for snapshot removal is implied.

**Active product proposal:** one string per key, map semantics, owned
instance-local `user.boxweave.label.<key>` only. No generic user.* writes, no
profile expansion, no shadow store/cache/index, no secret or authority semantics.
Retain bounds and strict UTF-8 validation where useful; choose explicit set and
remove keys with no overlap, deterministic exact case-sensitive comparison.
Use the existing project + UUID identity, durable original intent, verification
and recovery paths; labels alone confer no access. For list, first reuse bounded
owned UUID keyset scanning and exact local comparisons, like native status:
allow empty pages with continuation and bind cursor/filter semantics. Native
filter may be an optional measured optimization only if no false negatives,
ownership checks and deterministic pagination are proven. Do not expose regex
or arbitrary filter expressions. Preserve explicit-ID and existing status/name
contracts. Adopt native copy/import inheritance and snapshot restoration as
documented default candidates; explicit override/clear behavior, imported
namespace validation and verified receipts must be decided/tested before P2.
No unreviewed extra mutations just to simulate historical SQL semantics.

### P1.4.4 — source coupling inventory

Exact-tree source survey original `3116180fc651e7fc086a46792c63b73e`;
SDK and adapter survey `2cac0ffc14323ad3f1ddbd980ef4174d`;
observation/example survey `cb3ce1b7603e7093fb57f4787573710d`; guest exit 0.
The first source lab lacked git; the second disposable source Box succeeded.

| Area | Action in P1.5/P1.6 |
| --- | --- |
| state/store.go, schema_v8.go, schema_v9.go, schema_migration_registry.go | Restore production exact v8 and empty active migration route; retain frozen v8, move demo v9/edge into test-only registration. |
| state/box_labels*.go, lifecycle.go, network_scoped_create.go, network_create_recovery_settlement.go | Remove production label-specific SQL/intent branches; retain reusable validation/test cases where relevant. Preserve historical original receipt formats and actual lifecycle guarantees. |
| state/schema_migration_apply.go, schema_migration_witness.go, forward_schema_migration.go, forward_schema_writer.go, forward_upgrade_witness.go | Keep generic route, exact checks, typed witness and fenced transaction; replace direct box-label dispatch with private compiled edge definition/lookup, no external SQL or runtime arbitrary registration. |
| install/forward_schema_protocol.go, forward_upgrade_plan.go, forward_upgrade_receipt.go and related worker/recovery/identity paths | Separate schema version from forward-protocol lineage. Audit same-schema acceptance of published legacy manifests and E3c native evolution. Keep interruption/Resume and fail-closed behavior; don't infer compatibility from schema equality alone. |
| scripts/install_core.py, install.sh, ci_candidate_build.py, schema_evolution_installed.*, scoped schema refusal, uninstaller tests, installed workflow | Audit every hardcoded 9 and lineage assumption; normal release assertions must expect 8, explicit demo assertions expect 9. Keep historical fixtures and original evidence. |
| native/box.go, control/box_observation.go, native/box_observation_session.go | Reuse scoped GetInstance, UUID/ETag and UpdateInstance; attach label state to verified observation; owned-list scan first. Review rebuild/copy/import/snapshot verification paths. |

Registry already exposes private planSchemaRoute(lookup, edges) and
applySchemaRouteTx(lookup, apply) seams. Writer and diagnostic witness still
directly call box-label code. Forward protocol and candidate-build script
hardcode 8->9 / target 9. Thus no mechanical rename-only solution.
The grep inventory is a starting list, not an exhaustive dependency proof:
P1.5 must repeat a full-tree search, compile/test and audit packaging.

### P1.4.5 — executable migration example architecture

Keep the existing tested 8->9 DDL, index, preservation witness, negative
fixtures, rollback and replay tests as a historical-but-executable example.
Use _test.go for unit/SQLite fixtures and private dependency injection.
For installed proof, prefer an explicitly isolated CI-only candidate build
from an ephemeral source overlay or test-only build configuration, reusing
the exact production coordinator, worker and installer. Decide the smallest
maintainable option with a build probe before committing to it; _test.go
alone cannot produce the ordinary installed CLI. Do not expose a test
migration through a normal binary, installer, configuration or release
artifact. Prove normal builds report 8 and refuse unsupported 9; prove the
isolated demo reports 9, executes actual migration and resumes interrupted
upgrades. Preserve prior exact 66018ce hosted evidence separately; it is
not acceptance of the revised build. Document how to adapt the example for
the next real edge, including DDL fingerprint, row witness, route, installed
identity and regression gates. No published schema bump merely to test E3a.

### P1.4.6 — actual experiments and residual limitations

Originals (L0, guest exit 0):
- `1ac072078d596ca70d6d6f61859fa25a`: isolated fixture creation, exact KV.
- `43454b4822227b254cd1e8a9cba8de4c`: KV, expanded/local, quote
  failures, snapshot, clone, live/stop, HTTP ETag, export/import. Initial
  guest read and snapshot-bearing rebuild failed; follow-up below.
- `10611ee75a869c22d115225246dab7b0`: regex false positive, anchored
  match, compound filter, guest read, delete; snapshot-bearing rebuild
  still refused.
- `0cb1654c4434e1c6aa4bb82a6a5312e0`: successful rebuild of snapshot-free
  b, same ciXv1 value before/after.

Initial lab discovery and command corrections included a missing incus
binary, missing git, and invalid --project placement with incus query.
The successful runs above supersede those probe errors. Retain isolated
project for reproducibility; no existing user instance or L1 test3 changes.
Native behavior and source investigation are complete for architecture
selection; SDK PUT end-to-end BoxWeave verification, exact API limits,
pagination performance, test-only build isolation, and integrated upgrade
are implementation acceptance gates, not claimed PASS here.

### Revised implementation order and dynamic gates

| Phase | Required exit / adaptation |
| --- | --- |
| P1.5 | Production v8 exact DDL, published v8->v8 reviewed upgrade, no label table or production demo edge; generic migration/E3c still intact. If lineage changes are necessary, test separately from schema. |
| P1.6 | Executable demo 8->9 tests + isolated installed candidate, real interruption/Resume and release exclusion. If overlay/build tag is fragile, choose simpler private fixture build; don't enable demo in production. |
| P1.7 | Native KV create/update/get/list primitives, validation, ETag and exact observation. No SQL labels. If native filtering is lossy, use bounded owned scan. |
| P1.8 | Integrate original intents, recovery, identity, copy/import/snapshot/rebuild and delete. Verify exact native results; UNKNOWN remains fail-closed. |
| P1.9 | Combined regressions, actual v8->v8 upgrade and independent demo 8->9 installed proof; revisit E3a.6/E3c evidence on revised candidate. |
| P2 | MCP contract and generated descriptions after native semantics are proven. |
| P3 | Exact installed candidate and authorized actual MCP acceptance on L1 test3 if admissible; preserve existing UNKNOWN blocker. |
| P4 | CI, documentation, final evidence and limitations. |

P1.4.1–P1.4.6 research gate is complete; P1.5 is next. P1.1–P1.3
remain historical source acceptance of the superseded implementation.
No release/merge or new schema migration has occurred.

## Historical ordered phases (P0–P1.3 evidence; superseded going forward)

| Phase | Exit criteria |
| --- | --- |
| P0 | Source/ownership/operation/schema and target inspection; exact design and migration strategy |
| P1 | P1.1/P1.2 source prototype passed; P1.3 implements E3a foundation, durable metadata receipts, verified lifecycle integration and focused regression |
| P2 | Existing MCP tools and typed contracts, deterministic bounded queries, compatibility, generated catalog/schema and user guidance |
| P3 | Build exact clean candidate, verify hashes, actual reviewed upgrade of L1 test3 and independent authenticated MCP acceptance; preserve original data and claims |
| P4 | Focused and applicable complete integration/CI checks, final evidence and outstanding limitations |

No new Tool names or extra scheduler. Source fixtures do not prove installed
acceptance. The installed build and client-discovered contract must be
observed independently after any upgrade.


## P1.5.1–P1.5.5 — paired migration foundation (source checkpoint)

Implementation commit `2f46b28b22a30c4bf08115f4eb74dbc317226fed`, exact tested tree
`2b5c162c12fdeb234fb8df5936a0ad1373fae8a1`.

| Step | Source result |
| --- | --- |
| P1.5.1 | Production Schema 8 restored; fresh binary creates exactly 25 tables, no box_labels; legacy forward lineage retained. |
| P1.5.2 | Private compiled adjacent migration-pair registry with Up/Down, checks and witnesses; production registry empty. |
| P1.5.3 | Monotonic forward and reverse route planning; reject unsupported endpoints, missing directions and invalid chains. |
| P1.5.4 | Single SQLite transaction across all selected edges; exact schema, version, integrity and typed preservation checks; native-only E3c independent of database route. |
| P1.5.5 | Real SQLite 8↔9 plus synthetic 10 fixtures exercise forward/reverse multi-edge routes, populated-table Down refusal, complete rollback, historical row witness failure, credentials and original replay preservation. |

Source acceptance: disposable L0 source Box pr208-p0-go-survey, Go
1.26.10. Intermediate full State/Control/CLI and 1,357 Python tests
passed; two stale E3c Install expectations were corrected and full
Install passed (18.888s), along with focused Python regressions
(121 tests plus guided upgrade). Final focused State tests, Go build
and fresh SQLite smoke passed, original
`2b4289b5a7cc437828bc53fb51a740bd`, guest exit zero. Full exact-final-tree
CI and actual published v8→v8 installed upgrade remain unverified.

The unpublished Schema 9 DDL is test-only. Historical feature-specific
SQL and old installed tests are preserved in commit
`9fa0a180b1b1a2c5605093d2d8c4ed4ac18dfad5`; adapting the historical
installed migration/writer and published binary fixtures to an isolated
executable demo remains P1.6, not an already-passed test. The installed
coordinator is still single-edge forward-only; the generic SQLite
engine is bidirectional and multi-edge. Product downgrade is not
enabled. Normal hosted upgrade lanes now target Schema 8, and native
Project policy evolution remains independently checked.

Next: P1.6 isolated demo candidate and installed interruption/Resume,
release exclusion and published-source same-schema acceptance; preserve
the historical E3a/E3c results separately. P1.7–P1.9 native Labels
implementation/integration remains open. No L1 test3 changes, merge,
release or real installed downgrade.


## P1.6.1–P1.6.5 — reusable migration demo and installed gate

Exact source implementation commit `ae9d8e0012958e122553dbe85d7cddc076dd83f2`, tested tree
`6078b9ed138c6e7916aa599577e50c9480ad620d`.

| Gate | Result |
| --- | --- |
| P1.6.1 | Named test-only 8/9 pair and frozen v9 definition; private existing-file writer performs 8→9→8→9, including repeated application recognition. PASS. |
| P1.6.2 | Named synthetic 9/10 pair; no production registration or installed v10 demo. PASS. |
| P1.6.3 | Source multi-edge migration, refusal, complete rollback and full historical data preservation checks. PASS. |
| P1.6.4 | Private compiled v9 coordinator and wrapper, real SQLite/published-binary tests PASS; dedicated hosted VM real coordinator interruption/Resume and authenticated native continuity remain an installed gate. |
| P1.6.5 | [Developer example guide](../../tests/schema_evolution/README.md), guarded demo job, syntax/anchor-drift and release-exclusion regression. Source PASS; installed CI result pending. |

The demo builder archives a clean exact checkout, promotes only the two
test-only example files in a temporary tree, selects the demonstration
schema and distinct lineage, and regenerates its private wrapper. The
regular product source, registry, build and release path remain Schema 8.
The isolated RC.91/RC.92 binaries are not publication artifacts. No
runtime demo mode or product downgrade entry point is added.

Local proof on L0 source Box `pr208-p0-go-survey` with Go 1.26.10:
original `84b50269f81f690bb74d0c6978338cab`, guest exit 0, includes both
normal and demo builds, normal SQLite migration regressions, registered
writer round trip, read-only endpoints, unsafe/missing-file and stale
witness refusal, actual pinned v1.0.0/v1.3.2 binaries creating v8 ledgers,
actor/replay and inode preservation, old/normal binary refusal of v9,
and three Python isolation tests. The ordinary installed test script's
P1.5 indentation error (job 149724445282) was fixed; syntax is now checked
before hosted provisioning. Cold-file smoke initially misclassified empty
WAL/SHM generated by the independent SQLite reader as persistent changes;
the main database was unchanged. The corrected cold immutable inspection
requires no preexisting sidecars and proves unchanged ledger files.
Original `b30fab4c596f2a6243d398a30033b921`, guest exit 0, verifies YAML,
whole-PR whitespace and exact tree identity. No full final CI/native
acceptance asserted.

The new independent demo lane starts from genuine published 1.3.2 on a
guarded hosted VM, exercises the exact registered 8→9 route, interrupts
the real coordinator at MIGRATING and resumes the same original, then
checks same-schema 9→9 activation. Ordinary 8→8 lanes remain separate.
The existing nested lab runs an unpublished development source and
cannot substitute for the supported published-source installed proof.
P1.6.4 closes only with observed installed results. No L1 test3 changes,
release, merge or installed downgrade.


## P1.6 installed closure and P1.7–P1.9 integration checkpoint

P1.6 installed proof is complete at exact head `f980b2289f3dce3936be234e5e2451fbc20e6c4b`:
[hosted run 48709917444](https://github.com/vanishs/boxweave/actions/runs/48709917444)
6/6 jobs PASS. The independent demo job 149730344109 includes the real
MIGRATING interruption and Resume, actual published 1.3.2 → demo v9
and demo v9 → v9, while ordinary builds remain v8. Normal installed
1.2.0, 1.1.0, 1.0.0, 1.3.2 and fresh v8 lanes passed. Required quality
gate 48709917455 passed. These results predate the Labels implementation
and are not acceptance of the integrated candidate.

P1.7–P1.8 source implementation `a637dabbd8ccaddbf2cfec1b2f6baa4f328a492f`, exact tested tree
`d7791f452e1a32e12096781e90bbdbb5de30458c`.

- Native instance-local `user.boxweave.label.*` is the sole current
  label state. No new SQL table/index/cache, schema bump, generic native
  configuration API, or Tool name. Existing Operations may persist
  original requested label intent for idempotency and recovery.
- At most 32 labels, ASCII keys 1–64 bytes starting with an alphanumeric
  and then alphanumeric/dot/underscore/hyphen, nonempty valid UTF-8
  values ≤256 bytes with no Unicode control characters. No secrets in
  labels. Explicit patch set/remove, disjoint keys, deterministic
  sorted removals, final capacity checked before modifying config.
  Existing exact UUID/ETag checks and unrelated config preservation.
- Get distinguishes verified empty map from unavailable observation;
  out-of-contract native labels are UNVERIFIED, never silently truncated.
  List scans a bounded owned UUID page with up to 16 conjunctive exact
  predicates (empty filter value means key exists). Native regex is not
  exposed. Limit bounds scanned rows, not matched rows; an empty match
  page can have a next cursor. Filter continuation is bound to actor,
  layer, name, status and filter via the existing cursor secret. It is
  not a snapshot or an authorization grant. Legacy unfiltered cursors
  remain unchanged.
- Create, Clone and Import accept explicit initial labels. Product Clone
  and Import create from projected root files, not a native instance
  configuration copy; they do not inherit labels. DiskOnly snapshot
  restore preserves current labels. Rebuild and Start/Stop preserve
  configuration; verified Delete removes the instance and its labels.
  This intentionally follows the existing product lifecycle semantics
  rather than reproducing raw Incus Copy/restore behavior.
- Root create verification and scoped original recovery check requested
  initial labels. Update uses existing durable receipts, exact ownership
  and native observation; no automatic re-dispatch on UNKNOWN. Historical
  intents omitting labels retain their encoding and compatibility.
- Typed MCP input/output integration and regenerated catalog are included
  because the source and regression fixtures depend on them. P2 final
  contract/usability review is still separate.

Source evidence: L0 pr208-p0-go-survey, Go 1.26.10. Restricted p7probe
C3 observation/list/filter/cursor fixture passed (original
`8655c3325f0bbe4982334dd4990f9436`). Combined Go regression
`b2a82a3d65f42d5fdcbfb305065294e0` passed State (205.421s),
Native, Recovery, Install, CLI and BoxLabels, with a Control failure
on a nil labels map being serialized as null. Python full suite 1360/1360
passed before the final wire/fixture correction. Fixed output presence
(verified empty map vs omitted/unverified) and repeated affected package
suites, catalog generation/check, demo Python tests and whitespace:
`bc75705542ef1c353a1f3e33d59e5c14` guest exit zero. Exact staged tree
matched the GitHub tree object. No final combined CI PASS inferred.

P1.9 hosted gate: normal installed 1.3.2→v8 target lane now verifies
real SDK writes, ETag-bound original replay/conflict, exact native KV,
live PID preservation, bounded filtering, snapshot restore, Clone,
backup/export/Import, Rebuild, Delete and restart. Existing separate
demo-v9 interruption/Resume and released-source E3c sequence retained.
Normal baseline lanes can run independently of the ordered 1.2.0→1.1.0→1.0.0
chain; no change to the chain's acceptance order. P1.9 remains open until
the new exact-head hosted run passes. L1 test3 not mutated, no merge,
release or installed downgrade.


## P2 — owner-directed native user metadata contract

At `7709b3dc0114025e948860de47ffa00d27ee3a1f` the unpublished Labels interface is replaced, not aliased.
`user_metadata` for Create/Clone/Import/Get/Update and
`user_metadata_filter` for List now map directly to instance-local
Incus `user.*`. The active package is internal/usermetadata; the original
Schema 9 labels migration remains the historical executable example.
Reserve case-insensitively `boxweave`, `boxweave.*` and the legacy
cloud-init suffixes `network-config`, `user-data`, `vendor-data`,
`meta-data` in reads, writes and filters. They are not discovery metadata.
See the [Incus instance options](https://linuxcontainers.org/incus/docs/main/reference/instance_options/)
and the [MCP contract](../design/MCP_TOOL_CONTRACTS.md#instance-local-user-metadata).
The prior P1.7 namespace was not released; no compatibility alias,
automatic native key rewrite, schema migration or SQL storage is added.
An already-installed experimental build containing the superseded
contract would need separate original-state review. Existing published
v8 originals with no metadata field retain their serialization.

Exact source tree `71377cf1b5773fe0fa888d2dc485eeb567e6d8fd`:
focused six-package Go tests, reserved-key and native interoperability
fixtures, regenerated 37-tool MCP schema/catalog check, shell/Python
syntax/isolation and whitespace checks PASS (source-lab original
`8a73aeaa152c94fbaf4401876b8b7d13`, guest exit zero).
The full new-head CI and real installed metadata proof remain required.
Contract delta implies a Minor release relative to stable 1.3.2; local
RC test builds are not immutable public RC publication.

L1 test3 reinspection: 1.2.0-0.gpu.9, schema 8, commit
`ab17504f04064269f8befaa4ce14a91963082100`, existing original
`ff803682f851521acb63f3dad9dea7e0` still UNKNOWN, claim RETAINED,
ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE, LOCAL_REVIEW_REQUIRED, native
retried=false. Historical development lineage compatibility and reviewed
original recovery are distinct from the new candidate's schema. Preserve
the affected Box and original; do not force upgrade or settle without the
supported original review. The accessible MCP endpoint does not provide
controller-host installation authority. No target mutation is authorized
by a read-only observation.

## P2b — maintenance lifecycle and installer packaging

Owner direction: a proven Box-local UNKNOWN must not be treated as a global
controller maintenance failure. Do not settle an expired original merely to
make an upgrade pass. Preserve its state, claim and historical identity.

- P2b.1 source complete: thin 10-line install.sh, matching uninstall.sh;
  canonical Python core and generated standalone distribution. Release
  controller, exact-source verification, BOB and candidate/demo fixture paths
  adjusted. Older standalone installer assets remain byte-identical. Commit
  8755e9e32de5f75a545901ca4b0327307823aa50. Full 1361-test Python suite passed
  at that source, including the six corrected installed-metadata call sites.
- P2b.2 source complete: shared typed Box-local impact and exact original
  ledger/claim witness. Same-schema Forward supports a bounded, sorted set
  of distinct stopped, pinned, quiescent Box-local originals with expired
  native receipts. Power and limited metadata/configuration updates covered;
  shared networking/storage/device changes and unproven impacts remain
  blockers. Configured GPU is not by itself a blocker when the exact stopped
  device configuration is independently verified. Whole-ledger continuity
  and all other native/maintenance gates remain. Existing reviewed legacy
  leaves stay compatible. No new recovery permission or claim release.
- P2b.3 source complete for the scoped offline archive reader and wrapper:
  reuse the common impact proof for newly eligible originals, preserving
  legacy exact Stop witness compatibility. All-target ownership, stopped
  native state, quiescence, archive and approval remain independently
  required. Do not equate this with non-destructive controller-only removal;
  legacy offline retirement behavior remains unchanged.
- P2b.2/3 commit cc54d69a731123f04c80452b3f949700d0626c1b, exact source tree
  66d171702765f28aa64b8dbaae2b84e53ba8bafc. Focused Go state/native/install
  and 44 Python tests passed, lab operation
  7a599c177bcd4d4799ea535dd201acef (guest exit 0). Source tests are not an
  installed acceptance result.
- P2b.4 OPEN: full exact-head CI, current standalone release packaging
  integration, isolated installed scoped upgrade/retirement regression,
  then review and RC upgrade of the actual L1 test3 original. No L1 test3
  mutation or destructive retirement was performed. An external Zabbly SSL
  timeout in the preceding demo lane is distinct from a product failure.
  Cross-schema retention, unresolved shared effects and unproven native
  lineage remain outside this new same-schema retention path.


### P2b.4 checkpoint — multi-original and historical lineage

- P2b.4a PASS: real SQLite test with two independent pinned Box-local UNKNOWN
  originals; complete set required, seal order independent, replay stable,
  third unreviewed destructive original refused, original claims and digest
  unchanged. Commit `9a1dc53f8eb54da6e1d1befb87ced74a5e4b113f`, original
  `0b38d66e77ff60066de5025ef2c57d64` guest exit zero.
- Added explicit historical development-version transition regressions and
  wrapper review validation for local originals with/without independent
  Project evolution (including wrong count, boolean count, reordered or
  duplicate IDs, malformed hashes, conflicting legacy routes, schema route).
  Commit `775219d3d7d59950735a75aa39c3a817e9ea82f6`; source test original
  `e8005138f714011d15dfc3fd5d6364ba`, Go focused PASS, 30 Python tests PASS.
- Local candidate `1.4.0-rc.3` at exact source `9a1dc53f`, original
  `64e97d95b2fa611013aa3ad69dabb5c2` guest exit zero. Source lab
  `/tmp/pr283-p2b4-rc3.Ckua2T/`, binary SHA256
  `97bfe3d75df785a126045720872eab6c5b30db235fa837bb11d1d3c63ec3a5c3`,
  generated standalone installer SHA256
  `12bbc89be14b061746e9b4178cdddfddda9bbf2685a40b02a85ff8ce67cf53e6`.
  The later commits change tests/docs only; RC identity is not the latest head.
- P2b.4d partial installed evidence: L0 disposable prior upgrade lab
  `pr247-p5-stable-upgrade-lab` (UUID
  `6c3f3944-a564-47d7-b5e4-9ea202f671c9`) has an intact installed
  `1.1.1-dev.p5`, Schema 8 and zero owned live Boxes/UNKNOWNs.
  Native copy `08c1426e6cb9c2b0b1abdd1de0875cce`; exact digest verified.
  RC.3 real read-only `upgrade-plan` original
  `22043fefedfeaf293f3fd8d48a39dc07` guest exit zero, ready=true, no blockers,
  same schema, reviewed four Project defaults (backup/image compression,
  interception and GPU). Installed binary remains unchanged.
  This lab retains separate native Project fixtures from P1.4, so it was
  not used for destructive retirement or represented as UNKNOWN acceptance.
- Actual test3 still reports `1.2.0-0.gpu.9` / Schema 8, same supported
  baseline in its exact source, and the same retained UNKNOWN
  `ff803682f851521acb63f3dad9dea7e0`. Source SemVer/lineage admissible,
  actual installed manifest and local-original review not yet proved.
  Outer L0 Host access refused again with
  RESOURCE_SCOPE_UNVERIFIED_OR_LOCKED; activity identifies a new stdout GC
  REVIEW_REQUIRED original `0fd7a75a257312a4dc55d79f2397dc33`. No additional
  release or mutation attempted. Do not confuse outer GC with inner UNKNOWN.
- P2b.4b/c OPEN: a dedicated installed fixture with a genuine or explicitly
  labeled test-only acknowledged power original and native inactivity,
  upgrade and offline archive interruption/Resume. No actual upgrade or
  uninstall executed this checkpoint. Exact-head CI and test3 actual review
  and acceptance remain open.


### P2b.4b/c — installed retained-local upgrade and retirement

Dedicated reused disposable host `pr276-fresh-uninstall-lab` UUID
`ea60e955-0327-4abe-92f4-cbd4804b2685`; preflight 1.3.1 / Schema 8,
no owned or foreign workloads, no unresolved original, actual independent
Incus. Reused RC.3 (`9a1dc53f`) and matching generated wrapper, verified
all transferred file hashes. This was not L1 test3.

- Actual MCP creation of two running test-only Boxes, original
  `32e0ce44e7a78d1ec66eb17fe423ca0a` exit zero.
  Test-only `TestMaintenanceLocalInstalledFixture` (compiled separately,
  guarded host and stopped controller) executed real native Stop and
  recorded actual ACK, then explicitly simulated missing business
  settlement via the state API. No fabricated native receipt or SQL edit
  of an existing original. `71253c8293faea45b074e2f8c1849776` exit zero.
  Two exact UNKNOWN originals:
  `72f1e122aec75f4111d9c1606e2b8371` and
  `b83605b42f378afa5f1237f7bedebc20`. Both stopped; original native
  operations expired and active native inventory empty.
- Wrapper Plan `480c0b77e67b1d1aaa81d3dbc7396771` exit zero,
  ready=true, two retained_local entries, no blockers.
  First Apply `16bbcf0248ddb270e7e2b27239a787c3` guest exit 1,
  durable DRAINING, UPGRADE_COLD_LEDGER_REQUIRED. The initial test oracle
  did not explicitly close its SQLite read connection before launching
  maintenance; after process exit the same original resumed successfully.
  This is a plausible lock source, not a separately reproduced diagnosis.
- Wrapper status attempted the older installed observer and refused
  UPGRADE_ORIGINAL_UNVERIFIED. Exact staged candidate status
  `868a5bbd4fab0cea382e7bd5937737ec` proved the original DRAINING receipt.
  Supported direct original upgrade-resume
  `5ad1f9d09ba230d2184bd0ad08e91479` exit zero, COMPLETE,
  RC.3 installed and controller/Guard/lifecycle active. No re-review,
  replacement receipt, native replay or claim release.
  Independent postcheck `263bd79d47d2146954e432a4e2c827dc` exit zero:
  same database inode, Schema 8, exact two original operation/claim/event
  rows digest and exact native instance config/device/identity/status
  digest; fence and staged candidate absent. P2b.4b actual upgrade and
  Resume continuity PASS, original wrapper recovery defect fixed in
  `ab74b406d5097cbf9d13015c5a1b97b84fa6d9ca`. New receipt-observer
  selection retains exact target digest checks, rejects stale/malformed
  review, and verifies status equals original; focused 35 Python tests
  passed (`cee4f818f9a9de711238be23afd16a9f` guest exit zero).
  Fixed wrapper not yet exercised on a second real interrupted upgrade.
- P2b.4c actual offline plan `33a081fd667f21287e8289af4f68b16d`
  ready=true, exact two retained local originals and two stopped Boxes.
  Initial command `330fc5ec325bf2b1c557d0728dc251fc` rejected unsupported
  explicit UUID options (guest exit 2, no effect); re-read full plan and
  used the documented dedicated offline contract. Actual
  `7d6d883c576df53cf795eaf24907297c` exit zero, COMPLETE, exact test
  Boxes retired, controller removed, Incus still active. Archive
  `/var/lib/boxweave-retired/retired-5t6_7r8x` retained, no purge.
  Independent immutable read of archived state-ledger.sqlite:
  `3d3619575099ef4863aa27787ca5e2c1` exit zero, exact original rows,
  claims and events unchanged (SHA256
  `02aa7fe5d95425301b326d3c145938ba16cec2cfa41e467cb2dea4b1e08f4ecf`),
  Schema 8. Actual retirement PASS; interruption/resume during retirement
  itself remains open. The two fixtures had no valuable workload data;
  this is full retirement with controller audit archival, not a claim
  that guest root files are backed up.
- P2b.4d/e actual test3 review/upgrade remains open. No test3 mutation,
  public RC publication, merge, or latest-head CI acceptance inferred.


### P2b.4b/c/d — RC.4 real interruption recheck and test3 review

Candidate `1.4.0-rc.4`, exact implementation/documentation source
`a33535a81f80559304574a92151a570e6753619a`, normal Schema 8 and legacy
forward baseline. Local build original `a7e9c22d73592b9ba730689236dd64d9`
guest exit zero; license and SQLite smoke PASS. Source lab
`/tmp/pr283-p2b4-rc4.QYwVWB/`, binary SHA256
`b945034f8ae0c851f1bbc1442481fa5ddd171f2223942416c3d2040a9048cfba`,
standalone installer SHA256
`99ff40b91247300dbafb5d1b503c2516ad8f5423e06378de1bfda477da513980`.
The later source commit `a0942c8d779c556b8ea9c338099c54d932a602c3` changes only test fixtures.

- P2b.4b real same-schema interruption / fixed wrapper Resume PASS.
  Independently inventoried disposable `pr276-bob-repeat-lab` UUID
  `6459bd3f-41c5-4ab6-9c63-6491a4d93f0d`, genuine installed 1.3.1,
  no owned/foreign instances, custom volumes or unsettled originals;
  Project already at target defaults. Native Incus 7.7. Two actual MCP
  Create originals and separately compiled test-only acknowledged Stop
  fixture, original `06a3dfd2ee04ed4c66b32b7a2046534a` exit zero:
  `ae2d7e9ec6c11178bd289c0dc33d1fc4` and
  `3807e140952701ba7ef77788fc007cc5`; both stopped, actual native
  receipts expired. Same exact RC.4 Plan, coordinator process externally
  cut in durable DRAINING with verified staged candidate while old
  binary still installed. Fixed standalone install.sh status and
  resume verified the exact original, completed activation, removed
  fence/stage; all three units active. Original
  `0902b84b59b1ae5ea2349f7f3c3ee2bb` exit zero.
  DB inode 91231, Schema 8, original operation/claim/event digest
  `04907bef7628ed2adadddda279ae2d23191cbd34549823f4ceb6c1dcf3504f55`
  and native config/device/identity/status digest
  `21043d410e978594101e499b0870d3b47600535ef6499f06f00473531d0dde8b`
  identical before and after. SQLite observer explicitly closed before
  maintenance.
- P2b.4c actual offline retirement interruption / Resume PASS on that
  same disposable lab. Exact approved two-Box allowlist and both
  UNKNOWNs; externally cut the actual uninstaller at ARCHIVED with one
  independently verified effect receipt. Original resume plan reported
  completed=1, total=4, next=DISPATCH. Exact offline-resume completed,
  removed only the current controller and two fixture Boxes, retained
  existing retirement archives and new archive
  `/var/lib/boxweave-retired/retired-se169835`; Incus remained active.
  Independent immutable SQLite archive read matched the pre-upgrade
  original-row digest and Schema 8. Original
  `7b10e494399c7076fc3c360a76c31952` exit zero. No purge or business
  original replay; this is not guest-file backup proof.
- P2b.4d actual L1 test3 review PASS, combined E3c activation risk OPEN.
  L0 outer stdout GC review of succeeded original
  `0fd7a75a257312a4dc55d79f2397dc33` returned NATIVE_MISSING;
  supported reviewed release `5e46d316e85a725bfd3c0b0c1fed2cfb`
  SUCCEEDED, no native retry. Transferred exact candidate to the actual
  test3 Host `pr208-l1-c2-public`; verified candidate hash, then real
  read-only plan `cd3ca7f970376f09379e224d1a1ebd4b` guest exit zero.
  Installed `1.2.0-0.gpu.9` / `ab17504f`, matching schema and baseline,
  ready=true, transition FORWARD, no blockers, one retained_local exact
  original `ff803682f851521acb63f3dad9dea7e0`. Three independent Project
  defaults (backup/image compression, interception) still need apply.
  No inner upgrade, config modification, claim release or settlement.
- Important separate observed failure: first attempted repeat host
  `pr238-unified-fresh-lab`, installed `1.3.0-dev.pr268.1`, Incus 7.7,
  had two fresh test-only acknowledged UNKNOWNs and three planned Project
  changes. Actual real DRAINING cut and repaired wrapper status succeeded;
  Resume refused in MIGRATING with UPGRADE_PROJECT_EFFECT_UNCERTAIN
  (original `9604c2efe6ce09a1d191cf508087e441`, guest exit 1).
  Exact native source Project config still unchanged, native operations
  empty, old binary installed, Guard active, controller/lifecycle stopped
  (`ecd4e64415a0242ffe85cb1e346d720f` exit zero). Three pre-existing
  custom volumes also observed, not established as the failure cause.
  One supported same-original Resume recheck
  `a92e584c48d60f98af7199d02776d46b` again reported actual Resume exit
  1 and MIGRATING. Preserve the original receipt, staged RC.4 and all
  native data; no manual config change, replacement or retirement of
  this host. The coordinator currently hides the concrete Incus
  UpdateProject error. Investigate this before actual test3 activation:
  its Plan also includes Project evolution. The same-schema/no-Project
  evolution PASS above does not establish this combined path.
- CI at `a33535a`: required quality gate 48723762050 PASS; installed
  matrix 48723762048 5/6 PASS, baseline 1.3.2 job 149776203960 stopped on
  Python helper argument collision (step name vs Box name), not an
  observed metadata product failure. Fix and disposable fixture allowlist
  extension committed at `a0942c8d779c556b8ea9c338099c54d932a602c3`; 46 focused Python tests,
  Go test compilation, syntax and whitespace passed (original
  `7e6d2a93f02c55b7eddfe7345d7ede82` guest exit zero).
  Latest exact-head CI and integrated metadata acceptance remain open.
  P2b.4b/c close for the demonstrated same-schema path; P2b.4d preflight
  complete, combined native Project effect diagnosis and P3 actual test3
  upgrade remain open. No publication or merge.


### P2b.4d closure / P3.1 — native compressor prerequisite and actual test3 upgrade

- Root cause of the earlier combined E3c failure established from the
  original RC.4 coordinator's actual Incus HTTP response (private
  diagnostic observation, no replacement candidate or arbitrary PUT).
  Original `249ab7cfec9fd3f03c9a216eead74e12`: native HTTP 400.
  Original `d4ed31b4dadd80a1fd4c7f66b1b3b599`: Incus rejected
  `images.compression_algorithm=zstd` because the executable was absent.
  This was not evidence of a GPU, UNKNOWN, Volume or Project restriction
  conflict. Incus 7.7 validates the complete target Project and requires
  the compressor executable.
- After refreshing signed Ubuntu indexes, reviewed package simulation
  allowed only zstd and its direct dependency libzstd1. The first stale
  index download failed (404); the next simulation correctly refused an
  unreviewed dependency upgrade. The subsequent exact scoped dependency
  repair and fixed standalone install.sh Resume of the **same** original
  MIGRATING receipt succeeded (`9eff290c9c0c454b925b56a64a1f5404`, guest
  exit zero). Three reviewed Project settings reached target. Database
  inode 26287 / Schema 8, exact two UNKNOWN originals and claims/events
  digest `a5cb29e9eb3a21b9e671564fcf45ae4157f093bd0741046be178dac7b6a57a9b`,
  native instance/config digest
  `aeebc9961a94fb5b252826c01fe161ad76b331b1cb266742bc54fe81a42d12e7`
  unchanged; three existing custom Volumes remain. RC.4 installed,
  controller, Guard and lifecycle units active. No Incus package
  upgrade, no receipt/ledger edit, no original release or replay.
- Preventive fix `d55d63bf1da749cf52b03f914d546414df7013b9`: check the standard distribution
  /usr/bin/zstd executable for a reviewed E3c target using zstd, before
  upgrade Plan readiness and again before native PUT. No package
  installation by Plan, no silent fallback compressor, no change to
  explicit other preferences. Report bounded native HTTP status on
  uncertain effects, rather than arbitrary error payload. Native
  validation remains authoritative; nonstandard daemon PATH or other
  native failures are not claimed to be covered. Focused Go regression
  `72e6935228eebc37852211b5496956d1` exit zero. Exact RC.5 build
  `506be7aaf4d389aac3f76df78184a28d` exit zero, normal Schema 8,
  binary SHA256 `a3a0823242c85463b05e2a833b09b25f90cf14f9396e20e3b6a1e8816180ff53`;
  standalone wrapper SHA256
  `99ff40b91247300dbafb5d1b503c2516ad8f5423e06378de1bfda477da513980`.
- Actual L1 test3 `pr208-l1-c2-public`: the separate outer GC original
  `5df63f67badeb25580cbbadc76b8318a` was released through supported exact
  reviewed GC recovery `18f7345145fcfbc0517a67a6d0175171`, no native retry.
  RC.5 native Plan `269ac3a31a63b76c91d3b2802d7a4915` observed
  UPGRADE_PROJECT_ZSTD_MISSING, ready=false, exactly one retained local
  original, no new fence or staged original. Signed, narrowly reviewed
  zstd/libzstd1 install and fresh wrapper Plan
  `5b43e251c06009b77b9cbf651b92a8d0` exit zero, ready=true,
  same one UNKNOWN and three expected Project settings. This proves
  the actual new negative-to-positive prerequisite preflight.
- **P3.1 PASS** actual test3 upgrade `1.2.0-0.gpu.9` / `ab17504f`
  to `1.4.0-rc.5` / `d55d63bf1da749cf52b03f914d546414df7013b9`, original
  `14cefc0ae18d4b4490c88d02b823214e` guest exit zero. Exact reviewed
  standalone Apply completed, fence and staged candidate absent.
  Independently matched pre/post DB inode 188598, Schema 8,
  existing GPU Box `7d23f459-4539-4d5c-acff-04fcab4ba265` stopped
  with one unchanged GPU device, original operation
  `ff803682f851521acb63f3dad9dea7e0` still UNKNOWN with its exact
  original claim/events. Original-row digest
  `2c6f31efe859541f568f304e7a680e62c1f2ca981afd63b9dbc4dfe54c2df3f3`;
  native config/device/identity/status digest
  `1f0651113beb624b221f4e2df81242e92bad85fd80b57469c05b285c6011d7d5`;
  Volume inventory digest
  `cdcf60eafbe6d1e0b633eae4a5b64d7d3f3eb32fe9d74bfd16678c01bd7d3ba6`;
  Image inventory digest
  `7bf25b9c267cc7e23b542fa2694974f4335174f01a71ce0bbd8a22dfa1d24e59`.
  Full Project config changed only in the three reviewed keys.
  Authenticated L1 MCP host_status ready=true, mcp_ready=true,
  native ready=true, exact RC.5 binary and schema; Intel HD Graphics 530
  inventory observed and GPU permission allow. box_get returned the same
  stopped GPU Box, CONFIGURED and user_metadata={}; operation_get
  retained original box_start UNKNOWN / POSTCONDITION_UNVERIFIED.
  These are config/inventory and business-history continuity proofs,
  not an actual running GPU workload test or complete metadata lifecycle
  acceptance. No L1 Box creation, original settlement, or GPU start in
  this checkpoint.
- P2b.4d closed for the observed combined E3c path; P3.1 complete.
  P3.2 full metadata MCP lifecycle and remaining P3.3 isolation/use
  assertions, P4 final review and exact-head CI remain open.
  At implementation head `d55d63bf1da749cf52b03f914d546414df7013b9`, Quality Gate 48728138716 and
  installed matrix 48728138409 were running; S2 48728138408 pending.
  No public RC release or merge. This documentation commit is after
  the installed candidate's implementation source.


### P3.2 — actual test3 metadata lifecycle and independent installed gate

Actual authenticated L1 test3 MCP, installed RC.5 / `d55d63bf`, original
GPU Box and original UNKNOWN retained. Four dedicated disposable
non-GPU test Boxes, no existing workload mutation.

- Create running `pr283-p3-meta-a` / `8d160b8e-1d43-4261-b680-09ae6dd72e70`
  original `359f596e4fcf4d80267db4fdd02b97dd`, and stopped
  `pr283-p3-meta-b` / `6a1966ba-2206-426e-9464-21b19aed82b2`
  original `548fab421c6099c6d319cb346c0185a2`, both SUCCEEDED.
  Exact owned detail returned the matching native local user.* config,
  not a SQL mirror.
- Live set/remove patch `1f40051ce1134ffa80c769df851d72fd` SUCCEEDED,
  PID remained 8002, native create marker and UUID unchanged, note
  round-tripped as the nonsecret Unicode test value "空 格". Identical
  replay returned the same receipt; changed intent with the same key
  returned IDEMPOTENCY_CONFLICT. Invalid key, reserved internal
  key, reserved cloud-init key and overlapping set/remove all refused.
  Conjunctive literal filter topic=ci.v1 and project existence:
  three pages scanned one Box each, first two pages empty with next
  cursor, final page matched A only, not B (ciXv1) or the original GPU
  Box. Reusing cursor under different filter refused.
- Snapshot create `756a87cdc13e009f591afe2abf6133ad`, later metadata
  update `b64de12baa73984265162e14cbb4e945`, restore
  `a835b14f904c2d9a4d96642d8aae22d6`, snapshot delete
  `a7f65c7c86b2c7352e029feaee8c3f1c` all SUCCEEDED.
  Disk-only restore retained current topic=after and UUID, not the
  snapshot's old metadata. Clone `5e20e3ca3ade5532fd78bef2cb106f1a`
  produced `77f661d4-fdf9-439f-a8d0-01b466ef17a0` with exactly
  origin=explicit; source metadata not inherited. Backup
  `9778d14356d0987d403f78ce871b07a6`, export
  `b730e22c215b0a8c4f510860d9404521`, import
  `21952e27d6cc7b180c75dc29a5cb5b87` all SUCCEEDED;
  imported `23d8acc6-cba4-4ad7-907d-f0690eb54896` had exactly
  origin=import, native local config confirmed. Rebuild B from
  the exact available owned Clone image (catalog had no aliases),
  `26667907d48f798a594399fd47b767c2` SUCCEEDED, preserved its
  original UUID and topic=ciXv1. A start
  `284855766270c28a357a32ccdcc0f03d` SUCCEEDED and metadata
  unchanged; final stop `208a9a72a18826d333e50831c857b271` SUCCEEDED.
- Cleanup of exact test-only backup, two intermediate owned images
  and sealed artifact SUCCEEDED:
  `4e28c6937b502156cd955ed38ef29215`,
  `971afc97230b0afa64cd0d8f32402f2b`,
  `5dbb74c800c7cea2bfe8f17c705c96cd`,
  `a1c6b659d06586368877cf80d070c4ea`.
- **Observed remaining isolation limitation:** exact Box Delete of the
  new stopped Clone refused UNKNOWN_BLOCKER, NOT_ADMITTED, identified
  the unrelated retained original `ff803682f851521acb63f3dad9dea7e0`.
  This is not a metadata value defect. Current `internal/state/store.go`
  admission applies a project-wide barrier to `cascade` (including
  ordinary pinned bindings); `validateDeleteAdmission` regards pinned
  address fences as cleanup dependencies. The dependent Delete and root
  Peer/ACL cleanup path has independent global proofs. Do not bypass
  those proofs or release the original to clean fixtures. P3.3 must
  distinguish genuine shared effects from safely isolated local effects,
  including the root executor, before considering any change. No
  change to admission or actual protection in this checkpoint.
  All four test Boxes intentionally left stopped, owned and individually
  identifiable; all other test-only archive artifacts cleaned.
  Final L1 list showed original GPU Box still Stopped/CONFIGURED,
  user_metadata={}, same original UNKNOWN receipt and RETAINED claim.
- Exact-head CI at `faede15008fb638bff0629852d0be717a4cb377a`: Quality Gate 48729099195 SUCCESS,
  installed Schema Evolution 48729099176 SUCCESS, all six lanes
  (demo, fresh-v8, released 1.3.2 baseline, 1.2.0, 1.1.0, 1.0.0).
  Job 149793778457 logs explicitly contain
  `P19_INSTALLED_NATIVE_METADATA=PASS faede15008fb638bff0629852d0be717a4cb377a`,
  including successful independent Box Delete assertions in the ordinary
  installed environment. S2 48729099179 pending at observation.
  Thus P1.9 ordinary installed metadata gate PASS and P3.2 metadata
  behavior verified; test3 Delete/cleanup across unrelated UNKNOWN is
  still open under P3.3, not represented as full test3 lifecycle PASS.
  Physical GPU runtime verification and P4 final review still open.
  No release, merge or code changes in this evidence checkpoint.


### P3.3 — observed delete scope and nested GPU startup limitation

- Delete scope: validateDeleteAdmission counts pinned NIC/address fences
  as cascade dependencies; Store.Admit and NextDeleteChild require
  Project-wide exclusion. readScopedDeleteOriginalTxPhase requires
  the delete-project claim and exact pinned original. Root
  nativeScopedDeleteReview independently verifies all instance/NIC/ACL
  identities, Guard, native absence and detached ACL before and after
  its effect. Actual Peer revoke can affect all siblings. A refinement
  must distinguish pinned-only Delete from shared cleanup, independently
  prove retained sibling effects cannot change that proof, retain
  transactional exclusion and claims, and test same-target/shared/
  unproved effects and stale native evidence. No protection changed.
- RC.5 test B 6a1966ba-2206-426e-9464-21b19aed82b2: exact GPU attach
  cda13b74fa8153c2fd2ca31e3b82b937 SUCCEEDED. Start
  1db07c3bdd590abe62d52055c6c98952 (native
  bee5fe37-80c1-4030-ba27-745fd14fabad) UNKNOWN, retained claim;
  Stopped/CONFIGURED, receipt unavailable. Read-only event observation
  f4e93ceb1e9938b58555bf494c91617b exit zero confirmed
  VERIFY_NATIVE_TERMINAL_FAILURE, not observation timeout.
- Outer GC blocker 29c4af7781a8411622b1ed2f260ec7bb released through
  exact reviewed GC recovery 958b625a3f0993b93cb72f83f2ba8893;
  native missing, no retry. Host observation
  949595bc59e2300ec06dae38a8a464a4 exit zero: Incus 7.7,
  card1/renderD128 present, no surviving LXC error.
- Distinct instrumented diagnostic on the existing disposable Clone
  77f661d4-fdf9-439f-a8d0-01b466ef17a0: exact GPU attach and
  boot.autostart=false 3d92dadc0918bb6ae47e8523b84b7a24 SUCCEEDED.
  Bounded native operation monitor 3fc0ede4e08546d1274999099d59d89d
  exit zero captured Start c75d686d3a8166f4c922a4601291663a
  (native cfa13ca4-e4c1-4ba7-9aa6-aaf0a1d8490e) terminal Failure
  400: Failed to start device "bw-gpu0": The "minor" property may not
  be set when adding a device to a nested container.
  Original UNKNOWN, NATIVE_TERMINAL_FAILURE. No redispatch.
- Exact pinned Incus v7.7.0 source observation
  fad816c8313fb83f3218dddd1939ae6b exit zero confirmed
  GPUSelection.device emits only type=gpu, gputype=physical, pci;
  Incus gpuPhysical.Start invokes unixDeviceSetupCharNum, which adds
  major/minor internally; UnixDeviceCreate rejects these fields when
  RunningInUserNS. Retrieved upstream main blobs
  d604a40b0692fb8cff1659adac7a098ac57b5a50 (device_utils_unix.go)
  and 872e673a9269d324d1a85df240e7d8b2f52d65e3 (gpu_physical.go)
  retain these same relevant paths. This is a native nested GPU
  incompatibility, not a BoxWeave-supplied minor or evidence that
  direct physical GPU support is broken. No privilege broadening
  or unmanaged device substitution. Follow-up requires supported
  native correction/capability observation, distinguishing render
  node discovery from usable nested GPU startup.
- P3.3 remains OPEN: Delete scope design and installed proof,
  nested GPU correction and workload proof. Original historical GPU
  Box untouched; two additional retained Start UNKNOWNs belong to
  disposable B and Clone. No render workload probe executed, no
  business original released. Other two metadata fixtures remain
  stopped. No production code changes, candidate, publication or
  merge. Prior ordinary installed metadata/maintenance PASS remains
  valid for its demonstrated scope.


### P3.3a/c — owner-scoped acceptance completed

Owner decision: nested GPU compatibility (P3.3b) is a separate
capability project, not a required feature or acceptance gate of this
PR. Keep the native incompatibility evidence above; do not change
GPU contracts, daemon privileges or original fault records here.

- P3.3a implementation `1e9415ceb52cc5699c9916902fc2f4f843149462`, exact source tree
  `ee79683829075d8e4d336742e785fd38a88008f6`. Keep the existing
  whole-Project Delete claim, exact target pin/identity, dependent
  child protocol, root Guard/ACL checks, and atomic tombstone. Add a
  deliberately narrow pinned-only Delete domain: modern scoped
  pinned target, no active Peer/Forward dependencies or cascade
  children, bounded complete set of independently typed acknowledged
  sibling UNKNOWNs on distinct pinned Boxes. Retain every sibling
  claim/history; never settle or replay an original. Active work,
  shared/unproved effects, same-target claims, malformed lineage,
  conflicting dependencies and GC blockers still refuse. Controller
  proves missing original native receipts, idle operation inventory,
  exact stopped identity and matching native config/ETag, including
  independently read stopped runtime state; Root repeats this
  observation before ACL cleanup and rechecks the same sibling
  ledger/native witness after cleanup. Existing generic recovery
  authority remains unchanged; this does not add a recovery release
  path for the affected Box itself.
- Source evidence: old state tests `0933cb6ddd0f5cae1e5624309ed469f9`,
  native/control/install regressions `17d8bfdf8044beff37448106f7c36f80`
  guest exit zero. Broader selected regressions
  `abe8b008b549a1a9c3af3e94e0e32488` passed existing cases but the new
  fixture keys were shorter than the required idempotency minimum.
  Corrected fixture keys and invalid fence-state test value
  (QUARANTINED, not UNKNOWN); final P33 state/native regressions
  `a5ab5aba0c90f1c57eb9aca534749601` exit zero.
  Positive two-original admission/Root proof/tombstone, same-target,
  active, shared Update, extra claim, damaged pin, target Forward,
  missing native ACK, linked child and new work negatives; native
  configured-GPU stopped witness and missing receipt, active task,
  state-read failure, PID, running, ETag/config drift negatives.
  Test SQLite tombstone is simulated Root receipt evidence, not
  installed-native acceptance.
- Exact local candidate 1.4.0-rc.6 built from implementation commit,
  original `312121d210b8688a8d60d38967cb5635` exit zero,
  license/SQLite smoke PASS, normal Schema 8. Binary SHA256
  `f899b5bee0ae7ee09f8ed1fde3e1450c3a791e4f1611de9a95e18ce6ad511d2d`;
  generated standalone wrapper SHA256
  `99ff40b91247300dbafb5d1b503c2516ad8f5423e06378de1bfda477da513980`.
  Source lab /tmp/pr283-rc6.ENhaes. Exact outer stdout GC original
  b268d38106ad146b0769d3e8a86749f5 reviewed native-missing, recovery
  18e22de6d4d6c151513498c3cf1c79cc SUCCEEDED, no native retry. Candidate
  and wrapper transfer receipts 25e56b9e14b8bb7fe56a0dee17cef63e
  and 66d33f4fc23d3f9a52fdf537a0bdf894 SUCCEEDED.
- **Actual P3.3c PASS for the scoped ordinary Delete path.** Upgraded
  real test3 from RC.5 to RC.6 through exact wrapper Plan/Apply with
  three retained originals and no schema or Project evolution,
  original d7077fae619ae83be84c07a4a8f71a8f guest exit zero.
  Schema 8 / DB inode 188598, all five native config/identity/status
  fingerprints and original operation/claim/event digest unchanged.
  Authenticated MCP ready=true. Exact stopped Metadata A
  (8d160b8e-1d43-4261-b680-09ae6dd72e70) Delete
  981b83344493fb9f4593112aa5b021f3, native
  76f7185e-186b-46c1-9ce9-b190616f3e97 SUCCEEDED; stopped imported
  fixture (23d8acc6-cba4-4ad7-907d-f0690eb54896) Delete
  ff93a2c25843d4d56d0ea9f75f6b88b0, native
  03fbfb01-d77f-4e75-ab23-3b18962295ec SUCCEEDED. These were actual
  independent controller + Root + native effects, not a direct Incus
  removal or synthetic settlement.
- Independent final read-only postcheck
  23b4cc3e95ebb23c3ee40aa4dfc592fd guest exit zero
  P33C_EXACT_DELETE_AND_SIBLING_CONTINUITY=PASS: both owned Box
  tombstones identify the exact successful Delete, both atomic scoped
  ACL-absence events present, two actual native ACLs absent, two
  bindings/four address fences RELEASED for only the two deleted
  fixtures, zero dependent children. Three sibling native config
  fingerprints unchanged. Schema/inode unchanged and exact original
  rows/claim/events SHA256
  45114f10fda3886eb39cfa13fe4367067ff76afda844b96d6738eb26c5492168
  unchanged. All three units active. Original GPU Box and both
  diagnostic GPU fixtures remain stopped/CONFIGURED, with their
  respective original UNKNOWN and RETAINED claim:
  ff803682f851521acb63f3dad9dea7e0,
  1db07c3bdd590abe62d52055c6c98952,
  c75d686d3a8166f4c922a4601291663a.
  The latter two disposable fixtures cannot be cleaned through the
  ordinary Delete route while their own original is unresolved; retain
  them as explicit out-of-scope GPU incident fixtures rather than
  force retirement, remove original records or claim full cleanup.
- P3.3a and the narrowed P3.3c acceptance complete. P3.3b excluded
  by owner, remaining GPU incident cleanup deferred. P4 exact-head
  quality/native checks, final review and merge readiness remain.
  No public RC release or merge.


### P4 — final integration checkpoint

- P4.1 CI failure investigation: exact prior head `bd02a0c5cf8a0acdf41e09feee6731f564c8b960`, Quality Gate [48735037808](https://github.com/vanishs/boxweave/actions/runs/48735037808) and installed schema proof [48735037634](https://github.com/vanishs/boxweave/actions/runs/48735037634) succeeded. S2 [48735037626](https://github.com/vanishs/boxweave/actions/runs/48735037626) failed at the native producer [149814318393](https://github.com/vanishs/boxweave/actions/runs/48735037626/job/149814318393) final evidence gate, not the underlying lane (lane-specific rc=0). The exact producer emitted P1B_SCOPED_INSTALLED_SCHEMA8_EXACT=PASS; the stale gate required Schema 9. The downstream consumer failed its producer dependency assertion. Fix `b77f0e643f00300336ff41042df78cefcdaf9fd9` requires the actual production Schema 8 marker, retaining the remaining assertions. New exact-head CI remains required.
- P4.2 documentation: synchronized bilingual README, product/usage/workflow guidance, version and installer contracts, developer packaging instructions, durable-operation/recovery and acceptance navigation. The published selector and release assets are not changed; newer source features are explicitly conditional on installed discovery.
- P4.3 final evidence/merge readiness remains OPEN until exact-head checks and documentation validation are observed. RC.6 actual installed P3.3c evidence remains bound to its original source. Nested GPU compatibility and its two diagnostic fixtures remain separate owner-excluded scope; no release or merge implied.
