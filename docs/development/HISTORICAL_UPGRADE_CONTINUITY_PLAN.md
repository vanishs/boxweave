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

## Iteration evidence

- Initial head `7daff2dcef15686f8cd0d47bdd8c9e02db793408`: [Quality Gate 48458385751](https://github.com/vanishs/boxweave/actions/runs/48458385751) and [ordinary installed/native regression 48458385575](https://github.com/vanishs/boxweave/actions/runs/48458385575) passed, including Go race/build, both architectures and installed lifecycle lanes. These runs predate the wrapper change and do not exercise the exact historical-policy migration with retained history.
- Online guidance now requires the exact historical absent-only Project state, original profile and bridge, native inventory, guard and full native observation. It returns a distinct blocker; the actual Forward witness remains strict. The interactive wrapper uses the existing cold review and exact approval/apply, then restarts the source and obtains a fresh Forward review. The read-only plan and noninteractive apply cannot pause the controller. On interruption/refusal after the pause, preserve evidence and inspect the exact historical review before resuming; do not infer completion or auto-restart.
- The existing exact v1.2.0 compression/interception installed lane now exercises the normal wrapper rather than invoking manual preparation/apply. Its plan/no-effect and interactive assertions, new source tests, and explicit workflow marker checks are pending CI. A real nonempty fixture with genuinely reviewed released Update history, additional interruption and negative acceptance remain open.

- Wrapper head `e99a90d1f1fe7008234a68cf00f00114384327c3` [interception-upgrade job 148863665066](https://github.com/vanishs/boxweave/actions/runs/48461782234/job/148863665066) passed actual exact v1.2.0 installation, read-only wrapper plan, cold review, separately approved interactive migration and Forward upgrade, exact no-op, preserved explicit image compression, unchanged Guard/Incus identity and exact retirement. This was an empty inventory; other jobs were still running when read.
- Extended the existing interception-upgrade lane to cover all three missing defaults and two genuine owned Boxes (one running, one stopped) on exact published v1.2.0; require exact published v1.3.0 refusal, stale cold review no-effect, explicitly declined cold preparation with intact source restart, then normal interactive upgrade, unchanged guest PID/UUID/original receipts/data and reuse of the original authenticated client. The other compression lane continues to preserve explicitly configured gzip and interception block. These additional assertions are not yet measured. A combined native fixture with an actual reviewed-released UNKNOWN Update (and no unrelated blocker) and process-cut-after-apply acceptance remain open. No synthetic history or production changes.
