# Historical upgrade continuity — maintenance reliability

## Evidence and scope

A real v1.2.0 to v1.3.0 upgrade on an existing dedicated host with 29 owned
Boxes failed before activation. The target added absent-only Project defaults
for image/backup compression and interception. The unified wrapper returned
UPGRADE_NATIVE_QUARANTINE_UNVERIFIED. The exact newer binary's historical
preparation then returned PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED.
The maintenance observation showed one historical UNKNOWN box_update with
the exact reviewed-contained-Update classification, REVIEWED_RELEASED,
one recorded claim and native receipt. Forward planning counted zero
blocking originals. Foreign rows, orphan bindings/fences and active native
operations were zero at observation. Existing native resources matched.
Host identities, raw ledger and credentials are intentionally not included.

At v1.3.0 and the initial v1 base, forwardBlockingOriginals and the
state-layer reviewedContainedUpdateReleasedSQL recognize this history.
Historical preparation rejects any nonempty Originals slice, then its
shared projectRepairPending observer repeats an incompatible pending-Create
test. This is a real upgrade-path inconsistency, not proof that all UNKNOWN
originals are harmless. Preserve original history, reviewed release proofs,
immutable native preimage, ETags, maintenance locks, guard and full witnesses.

## Sequence and acceptance

- P0: establish exact release reproduction; identify both inconsistent
  ledger checks, candidate/wrapper staging and any further native blockers.
  Initial static evidence above; actual isolated reproduction pending.
- P1: share the existing forward blocker projection only in the historical
  offline path; keep all ledger rows in the review digest and re-read the
  same predicate. Classify ledger read, foreign, orphan, legacy and unsettled
  failures without leaking raw database errors. Preserve ordinary CLI/MCP
  repair behavior. Initial source change and focused tests in this PR;
  compilation, CI and installed verification remain pending.
- P2: design the unified installer/coordinator's supported historical
  preparation route. Prefer shared Go orchestration over a second shell
  implementation. Normal plan remains read-only; explicitly review exact
  predecessor, absent-only changes, downtime and approval before application.
  Bind target, source, host, Project, original state and native evidence;
  handle interruption before/after preparation and activation without replay
  or downgrade. Do not silently stop services on a plan or widen scope.
  Verify native zstd capability and preserve explicit preferences.
- P3: improve actionable local upgrade diagnostics. Distinguish known exact
  predecessor defaults from bridge, ACL, profile, ledger, guard and identity
  failures; provide next supported action without raw secrets. Keep existing
  MCP contract unless separately approved.
- P4: exact installed v1.2.0 -> newer candidate tests with real nonempty
  owned inventory, running/stopped Boxes, data, ordinary historical receipts,
  and an actually reviewed released Update. Preserve original UNKNOWN and
  claim audit, all 29-style inventory (representative smaller fixture plus
  nonempty scale case), configuration, credential continuity and services.
  Negative controls: unreleased/ambiguous Update, retained Create, active
  operations, foreign/orphan/legacy work, stale approval, changed topology,
  explicit compression/interception preferences and interrupted preparation.
  Use existing native policy/lifecycle lanes where appropriate; test standard
  wrapper path, not only hand-invoked candidate. Verify exact original and
  no guest restart, guard and Incus continuity, authenticated MCP after upgrade.
- P5: final code/documentation review, applicable required CI and installed
  evidence. Patch-only release is expected if the MCP contract stays unchanged;
  release version and publication remain separate owner authorization.

## Boundaries

No production host mutation, ledger edit, synthetic release proof, blanket
UNKNOWN exemption, or fresh-install fallback. Retain failure evidence.
Do not block this maintenance fix on unrelated Worker/SQLite architectural
work; track that work separately. No claim of installed PASS until measured.
