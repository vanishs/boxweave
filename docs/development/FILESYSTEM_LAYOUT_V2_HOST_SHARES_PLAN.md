# Filesystem layout v2 and Host-to-Box shares — revised P0 plan

## Current delivery status

P1 and P2 are accepted, P3 is cancelled by the owner, and P4.1–P4.9
are accepted at their recorded scopes. P4 and P5 are complete. P6
whole-PR delivery remains open. Earlier checkpoints below are historical
and do not reopen passed work. See the [execution retrospective](../history/development/PR293_EXECUTION_RETROSPECTIVE.md)
for the owner-guided recovery and workflow changes.

| Stage | Current disposition |
| --- | --- |
| P4.1 | **Accepted:** multiple directories, nested directory mounts, dynamic withdrawal/rebind and regular-file bind mounts; native and installed evidence below. |
| P4.2 | **Accepted:** incremental bounded synchronization, per-generation fault isolation and lifecycle coordination; native and installed evidence below. |
| P4.3 | **Accepted at defined scope:** recursive readonly, one-way local peer isolation, path/device checks and installed generation separation. |
| P4.4 | **Accepted at nested scope:** durable child identity, interrupted intent, service restart, atomic root publication and nested Host cold boot. |
| P4.5 | **Accepted:** active same-layout Forward, exact published v1.6.0 historical default Shares Forward, representative real policy interruption/resume, and new Box default sharing. |
| P4.6 | **Accepted:** installed Create/Start/Stop/Restart/Delete, stopped-input synchronization, same-name generation isolation, retained operator data and representative concurrent admission. |
| P4.7 | **Accepted:** installed root-only Snapshot/Backup/Restore/Clone/Image/Artifact and independent Volume compatibility; no inherited Shares authorization. |
| P4.8 | **Accepted:** reviewed normal full retirement with active Shares, safe withdrawal, exact Host input/source retention and read-only purge exclusion. Unsupported exceptional offline live-share states were refused at P4; P5.2 adds the bounded exact archive path. |
| P4.9 | **Accepted:** policy/namespace and boot review, convergence diagnostics, removal of obsolete opt-in projection, user/security documentation, exact source/native regression and installed same-layout Forward/postflight. |
| P5.1 | **Accepted:** authenticated installed MCP matrix, 19 cases / 607 calls and temporary credential revocation. |
| P5.2 | **Accepted:** integrated cold boot, offline planning, normal and exceptional retirement, retained-input reinstall, reviewed UNKNOWN continuation and deterministic installed boot-lock comparison at 9ed7b67. |
| P5.3 | **Accepted:** independent empty-host fresh install at 9ed7b67, default Shares, generation isolation, ordinary lifecycle and retained data; full exact-head CI passed. |
| P6 | Whole PR review and exact-head CI/merge preparation. |

The earlier live activation interception remains a historical
unresolved original, not a current fresh-install or historical Forward
acceptance failure. It was not retried. The default feature, exact
released v1.6.0 Forward, and representative installed lifecycle/data
checks have their own verified originals below. Do not treat these
as proof that the intercepted action was admitted or completed.

## Historical checkpoints — original context retained

The following early status and delivery table describe the earlier
checkpoint, not the active plan. The owner's default-feature,
source-retention and no-retrofit decisions still apply.

Status: P1/P2 accepted at code head `449256c7`; P3 cancelled by the
owner. Owner selected P4 policy A. Product lifecycle integration is
implemented in this development candidate; positive installed opt-in
acceptance is BLOCKED, not PASS. P5 ordinary upgrade and default-policy
lifecycle passed at the recorded candidate; Shares-specific P5 remains
open. P6 remains open.

## Owner revision: Shares is a default product feature

The owner requires Shares in this PR, automatically available to newly
created Boxes, with initially empty, generation-specific Host-controlled
inputs. A separate administrator enable/disable product switch is no
longer a required deliverable. Preserve existing Box identity, running
state, managed Volumes and source data across install/upgrade/retirement.
Do not retroactively rewrite existing Create receipts, infer ownership
from paths, or silently replace overlapping guest mounts.

The fresh-install source now records the fixed default Shares contract in
its reviewed original, prepares and verifies an empty fixed namespace, and
requires the exact native postimage. Historical preparation stages remain
unchanged; this is not a live conversion of an installed managed Project.
The automatic Forward transition from v1.6.0 and active-Shares maintenance
remain NOT_IMPLEMENTED. No installed acceptance is claimed.
The previous intercepted live activation is not retried by another route.
The earlier opt-in descriptions below are historical implementation
evidence, not the owner's new target. Same-layout maintenance with active
Shares and positive integrated acceptance remain open. Retrofitting
existing Boxes requires a separate identity-bound compatibility design;
do not interrupt them or claim they acquired views automatically.

The inventory prerequisite is strengthened independently of activation:
every owned generation with a completed Shares Create must match an
actual registered view, not merely the reverse. An observed empty
namespace no longer skips lineage validation. An absent namespace still
permits first-install guard boot; the active Shares service's verifier
requires a namespace. Historical managed Create receipts remain valid.
This does not enable Shares or establish native boot acceptance.

## Historical P4.1–P4.9 sequential default-feature delivery

At this earlier checkpoint this was the active order; source progress does not certify later
installed acceptance. P4.1 is a genuine dependency, not an approval
prompt for the owner. Keep prior evidence, existing product safeguards,
and the accepted v1.6.0 migration. Do not use installer, CI, other
transport or an operator relay to retry the intercepted policy change.

| Stage | Required deliverable | Current status |
| --- | --- | --- |
| P4.1 | Review the default capability boundary; preserve the trusted Host publication contract, fixed generation scope, no caller Host path, and the distinction between Project and per-Box isolation. | Fresh source contract bound to original review; historical live transition and installed acceptance remain open. |
| P4.2 | Fresh install initializes only the reviewed default Shares namespace and verifies exact resulting native policy before serving. | Source implemented; compile-only delivery, installed acceptance NOT_RUN. |
| P4.3 | Integrate the accepted v1.6.0 forward route, exact source/target review, restart-safe transition and continuity. | Depends on P4.1–P4.2; no automatic transition implemented. |
| P4.4 | Preserve existing Boxes, power, UUID, Volume data and original receipts; handle collisions without masking existing paths. | Partial: read-only native mount-conflict observation added; no retrofit or transition. |
| P4.5 | Complete lifecycle, boot and interrupted-original reconciliation, retaining source files. | Partial: prior lifecycle code and bidirectional receipt inventory; full interruption design remains open. |
| P4.6 | Review active Shares during same-layout maintenance and uninstall; retain inputs and never recurse into mounted data. | Open; current Forward/retirement still refuses active publication. |
| P4.7 | Verify archive/restore/clone/import metadata and new generation behavior, never import Host authorization. | Partial existing integration; exact candidate acceptance open. |
| P4.8 | Remove superseded opt-in planning and align user documentation with implemented default contract. | Open until implementation; historical evidence preserved. |
| P4.9 | Review the complete code and regression evidence, then P5 real installed acceptance. | Open. |

### Fresh-install source delivery (compile-only scope)

The default is confined to a new reviewed, empty dedicated installation.
The versioned fresh review and protected preimage distinguish the default
from older records. Recovery must match the original contract; it must not
reconstruct a new policy from current source defaults. Initial publication
requires root-owned empty input and view directories. Existing Boxes are
not retrofitted, existing operator data is not adopted or deleted, and
active-Shares maintenance still refuses unsupported states. The owner
requested code development and compilation only, not installed tests.

The native mount collision check is now shared by existing Shares shape
verification and the read-only status of historical managed-only Boxes.
`legacy_mount_conflicts` lists exact owned UUIDs whose local or expanded
native disks would overlap the reserved guest share path, or whose disk
path is not canonical. It is a compatibility warning, not permission to
attach, detach, rename, or overwrite any disk. It does not inspect files
inside a guest, so an empty conflict list is not a retrofit-ready verdict.
Legacy instances remain unchanged.

## P4 native disk overlap review

Normal managed Volume admission already rejects overlapping guest disk paths.
The independent Shares shape verifier now rejects extra local or expanded
disks that mask the fixed share, cover its descendants, or use a noncanonical
mount path when a share exists. The ordinary root disk and disjoint managed
Volumes remain supported; the managed-only policy is unchanged. This is
source-level drift prevention, not an installed opt-in witness.

## Administrator entry gap

The root-local read-only `shares-status` command independently verifies the
installed Project, owned instance inventory and actual published views. It
reports managed versus shared generations without implying retrofitting.
The command does not change native policy, create a mount, or provide an
apply transaction. A supported and separately reviewed administrator
enable/withdraw transaction and positive installed acceptance remain open.

## Active scope — owner decision (updated 2026-12-13 PT)

The goal is a practical, one-time filesystem forward migration rehearsal,
not a general compatibility framework. The owner has no user deployments
requiring reverse migration and cancels cross-layout downgrade and
permanent historical filesystem migration/refusal CI matrices. Current installations have low data-loss
pressure. Preserve SQLite and the resources/authority it describes; do not
spend development effort on full fidelity for optional non-database files
when that would materially complicate this first route.

- Support exactly the published **v1.6.0 (Layout v1) -> this PR's first
  Layout v2 release** as a one-way filesystem migration. The target release
  number is not assigned here. No direct layout-migration route for v1.0.0,
  v1.1.0, v1.4.0 or other historical binaries, no route graph, and no promise
  of arbitrary multi-hop or future layout compatibility. Existing SQLite
  schema/native compatibility code is not to be removed simply because this
  new filesystem route is narrow. Layout v2 -> v1 is unsupported; preserve
  the existing fail-closed review. Do not implement reverse layout code.
- SQLite is the essential persistent payload. Preserve its committed state,
  ownership and operation semantics. Keep the exact owned Incus resources,
  UUIDs, volumes, images, native project and security boundary; do not reset
  or adopt unrelated resources as a shortcut.
- For other known BW-owned files, use a straightforward move if cheap;
  recreate or omit optional data if preserving it adds material complexity.
  No per-item migration questions, no extra data-loss warning UI, no
  dedicated optional-file migration framework. Existing operator review
  for the overall version transition and existing failure/security checks
  remain; this is not permission to erase arbitrary Host or share data.
- Preserve minimum operational dependencies on SQLite: if an Artifact stage
  or root recovery record is referenced by the retained database, a missing
  file must not make that record falsely successful or invalidate native
  ownership. Move such dependencies as part of their directory if simple;
  otherwise use an already supported, verified cleanup/terminalization route
  or refuse that unsupported state. Do not invent receipts, rewrite identity
  evidence, or globally clear UNKNOWN. Root guard state needed to run safely
  is not optional user history.
- Keep the unified persistent root under /var/lib/boxweave. Standard OS
  executable, systemd integration, runtime sockets/locks and Incus-owned
  storage remain in their standard locations. Transitional legacy fence
  paths are temporary compatibility exceptions, not permanent new layout.
- Keep P2's accepted code and lightweight unit/receipt/path tests. Archive
  exact installed proof and its manual probe; no recurring full cross-layout
  migration or historical-layout refusal matrix. Ordinary current-layout,
  schema code, required quality and native regression checks remain.
- Host Shares remains in this PR. The owner reopened P4 to implement
  and exercise the native core before choosing the security policy. The
  earlier deferral is superseded for development, not production enablement.

## Revised P0a — fixed directory mapping and data classification

Use the earlier complete path census and native evidence retained below.
Freeze the following small logical path set for P1; no configurable Host
path API and no new generic layout registry service. Central Go constants
and a small matching Python definition/parity check are sufficient.
Release wrappers must remain self-contained; use the existing generation
pipeline, not a new packaging subsystem.

| Data / path group | Layout v2 relative to /var/lib/boxweave | Transition policy |
| --- | --- | --- |
| ledger.sqlite and SQLite companions | state/ | Mandatory cold DB consistency; move original DB on same filesystem, verify integrity and ownership |
| DB-adjacent stages/archives | state/ | Rename with original state root when possible, preserving inode identity; optional expired history need not be separately migrated |
| install-manifest.json and service configuration | state/ and standard systemd locations | Rebuild target-format manifest/units through existing installer machinery; validate real target |
| /home/boxweave | home/ | Move if simple; recreate known service-specific config only if proven equivalent, retain same UID/GID/project |
| /var/lib/boxweave-delivery | delivery/ | Simple rename preferred; optional delivered copies need no new compatibility logic |
| /var/lib/boxweave-scoped-peer-v2 | scoped/ | Move as one directory; preserve required active guard/operation evidence, no arbitrary journal conversion |
| /var/lib/boxweave-installer-backup, forward candidate/source and receipts | installer-backup/, upgrade/ | Recreate or retire known obsolete transient artifacts where safe; keep active original fence/candidate/receipt until transition completes |
| historical native migration, prereq/scriptlet, peer/retirement/drain/purge/audit records | maintenance/ or retired/ | No general historical archive migration; preserve active fences, move known needed records if simple, refuse unresolved incompatible state |
| operator shares and separate mount views | shares/ (separate root-controlled view namespace) | New feature; never recurse into mounted external data; removal/retirement must safely withdraw devices and retain operator source data |

Top-level root owned by root, not writable by service. State, home and
delivery are separately private service-owned children. Scoped, maintenance,
upgrade and retired are root-managed. Reserve shares without granting
native disk authority during P1-P3. Retain /run sockets and lock identities
and /usr/local/bin/boxweave and /etc/systemd/system integration. The exact
historical path list remains below as implementation audit input, not a
requirement to migrate every historical item.

## Revised P0b — one direct route, reuse existing transaction

A maintenance fence is a file the binary checks to know whether a version
transition is still in progress. v1.6.0 checks
/var/lib/boxweave-forward-upgrade-v1.json. A fence existing only in the
new upgrade/ directory is invisible to it. The actual old binary returned
IDLE in that synthetic case. The solution for this one pair is to keep the
existing fixed fence and locks for the duration of the transition, and
activate the target only when its own expected layout is ready. Do not
introduce two active fence authorities.

Use the existing reviewed Forward transaction and
candidate/receipt/lock handling, adding a narrowly typed direction and
fixed set of steps. Do not implement a general filesystem migration engine,
registry of arbitrary converters, general cross-device copy, independent
user-facing maintenance tool or new SQLite schema solely for this move.
An explicit Layout v1/v2 identity in the installed build/manifest or small
root-owned marker, validated against actual paths, is sufficient; select
the smallest existing-contract-compatible representation in P1.

Accepted forward sequence (P2):
1. Verify exact v1.6.0/target pair, supported native state, original
   maintenance review, source layout, required data and no target path
   conflicts. Stop/drain writers and seal the existing cold SQLite/native
   witness using the existing locks. No live database copying.
2. Keep the legacy active fence and staged recovery executable discoverable.
   With durable intent, move the old state root to a fixed trusted temporary
   sibling, create root-owned new parent, and rename it into state/. Rename
   other necessary recognized roots as whole directories when possible.
   No reverse filesystem sequence is required. A temporary transition
   anchor outside the root is allowed if needed for recovery of the root
   rename, but remove it after verified completion.
3. Use no-replace same-filesystem rename, parent fsync, observed identity
   and a small phase/step record. On interruption, inspect before/after
   identities and resume the same original. No arbitrary path adoption,
   symlink compatibility aliases, recursive chown/delete, or generalized
   rollback framework. If a mount boundary or different filesystem makes
   the necessary move unsupported, refuse before touching the payload.
4. Regenerate target manifest, units and service HOME configuration as
   appropriate; verify target SQLite, exact native identity and expected
   file authority. Integrate any actual schema route with the existing
   coordinator (the filesystem route itself needs no schema bump).
5. Complete forward activation under the original fence. Keep the exact
   original coordinator and reviewed target protected through startup and
   postflight. A Layout v2 source cannot select a Layout v1 downgrade
   target. No reverse layout handoff is implemented or required.

Important existing detail: forwardFiles hashes absolute root paths, not
only contents. A rename changes that witness even when inode and bytes
are identical. Prefer the smallest explicit old/new root mapping in the
new coordinator, keeping the existing witness for unchanged-layout routes
and the exact old-format fence where needed. Do not simply skip the check
or re-seal changed source data as if it were the approved original.
Preserve the current format where possible; add only the necessary
versioned evidence for this route.

P0 already demonstrated 20 process-cut recovery cases with synthetic
SQLite, stage and root-journal inode continuity. Reuse that evidence;
do not build a broader generic recovery system just to repeat it.
P2 installed proof uses an actual published v1.6.0 binary and actual
candidate, forward upgrade only, with a populated SQLite fixture,
owned native resources, successful service/Doctor, and representative
interruption and conflict rejection. No need to prove migration of
every historical backup/log/archive or all releases. A real active
operation or identity-bound dependency is still an operational constraint,
not a compatibility feature to silently bypass.

## Revised P0c/P0d — Shares research remains independent

Retain all original native evidence below (not newly rerun). Key findings:
dynamic RO views work, regular bind submounts can be writable, the
confined per-user service can assign another same-Project published view,
RO bind mounts can carry live Unix socket IPC, native snapshots retain
device metadata, root-only backup and image-based clone excluded the
synthetic share file, and native Start succeeded with an empty underlying
view after unmount. None is a proof that arbitrary Host directory shares
are safe by default.

Do not expand Project disk permission as part of migration. P4 must choose
a narrow enforceable publication contract and lifecycle behavior; if an
acceptable native approach is not available, keep Shares disabled rather
than weakening existing isolation. Keep the already tested two-path view
and existing UUID as candidate; no watcher or public share API. For
withdrawal or uninstall, preserve operator files without traversing external
mounts, or refuse an unsupported live-share state. No cross-layout downgrade
compatibility is required, and no operation may delete Host source data. Physical Host reboot, nested behavior and actual BW lifecycle tests
remain P4/P5 acceptance, not prerequisites to P1.

## Revised P0e — active development plan and acceptance scope

| Phase | Required outcome |
| --- | --- |
| P0a | Complete: fixed path map, small constants/parity approach, classify mandatory SQLite/operational dependencies vs optional history |
| P0b | Complete for planning: direct v1.6.0 pair, reuse Forward, legacy fence and minimal resumable rename; previous synthetic proof retained |
| P0c | Research recorded; unresolved Shares security gate retained for P4 |
| P0d | Native prototype evidence retained; remaining Shares installed/boot acceptance assigned to P4/P5 |
| P0e | Complete: narrow implementation scope frozen; no need to repeat prior research or historical release matrices |
| P1 | Centralize paths, new root ownership, fresh Layout v2 install/uninstall/Doctor and target manifest; no Shares permission change |
| P2 | Implement direct v1.6.0 -> Layout v2 with SQLite/native continuity, minimal recovery, representative installed test |
| P3 | CANCELLED: no cross-layout reverse migration, handoff, positive downgrade tests, or CI. Existing refusal verified once. |
| P4 | Core native view and lifecycle pilot implemented; production attachment/boot hooks and security policy selection remain open. |
| P5 | Layout-only integrated acceptance complete at `03e10531`; product Shares acceptance pending P4 integration and policy selection. No downgrade roundtrip or permanent migration matrix. |
| P6 | Whole PR review, English/Chinese docs as applicable, current required CI and applicable acceptance; confirm unsupported cross-layout downgrade stays fail-closed |

Out of scope for this PR's filesystem route: arbitrary historic versions,
all historical file formats, generic migration plugin/route graph,
cross-device transfer engine, per-file retention UI, automated broad
rollback engine and new schema solely for directory evolution. Future
layout changes can add another concrete route when actually needed.
Do not claim full fidelity for optional files or a supported route until
the corresponding installed proof is complete.

P0 replan is complete; P1 may proceed. No production files, service,
native policy, SQLite data or version number were changed in this replan.
The underlying synthetic research and native security/lifecycle findings
are retained below as historical evidence. If earlier planning text
requires generalized migration or broader historical compatibility, this
active scope takes precedence.

## P1 acceptance checkpoint (2026-12-13)

- Exact prior head `0a32b172236cfba5eecca2702fdbcbea23e46cd0`:
  hosted schema evolution (49097245872), Forward policy (49097245997),
  and all S2/N2/S2.5 installed-native jobs (49097245845) passed.
  The required quality gate (49097245913) passed Python and both native
  architectures, but its independent S1 smoke expected the old journal
  error before the new missing-layout check.
- The S1 correction asserts a clean uninstalled root, exit 1, and
  `LAYOUT_DIRECTORY_MISSING`. It passed with a real Go build and nonroot
  CLI in a private mount namespace in the owned lab (outer operation
  `ac8768e636f880af742a2e32caf5af19`, guest exit 0). No existing controller
  paths were changed. Hosted rerun at the corrected head is still required.
- Local full Python regression: 1451 tests, OK (operation
  `a9fc44a27c278e40af998f12212b9b31`). Independent same-layout upgrade
  preserved the SQLite inode and integrity, active service, and healthy
  Doctor (operation `0262284037cb3960f7e9e1ebfcf020da`).
- Historical pre-v1.6.0 layout lanes prove refusal without mutation; they
  do not claim the earlier cross-version migration succeeded. P1 has not
  enabled the v1.6.0 migration route or Shares.

### P2 implementation entry (after P1 acceptance)

1. Review the exact published v1.6.0 source installation using explicit
   fixed v1 paths and build identity; keep v2-to-v2 behavior unchanged.
2. Bind the original review and cold witness to the legacy-compatible
   Forward fence and lock. Use a fixed source/target path mapping for
   the existing file witness, preserving identity rather than dropping
   the path-sensitive verification.
3. Perform the minimal durable no-replace moves and target activation,
   including service HOME, manifest and units; verify the original
   database and native resources before releasing the fence.
4. Exercise the exact published source and candidate in the owned
   installed lab, including representative interruption and conflict
   refusal. Record evidence before proceeding to the next active phase.

### P2 implementation checkpoint (partial)

- The released v1.6.0 identity is now pinned to its exact build, lineage,
  and published amd64/arm64 SHA-256; a missing layout field alone is not
  sufficient to infer Layout v1.
- The existing external-file witness can retain the original root labels
  when observing a renamed state/scoped tree. Contents and inode
  replacement still fail the original comparison. Same-layout hashing
  retains its previous labels and ordering.
- The cold directory-move primitive captures the original device, inode,
  ownership and mode, requires same-mount trusted parents and no mounted
  descendants, and uses no-replace rename and parent fsync. Reconciliation
  accepts exactly one endpoint containing the original inode. Unit tests
  cover interruption after rename, endpoint conflict, replacement,
  symlink, wrong parent authority, and a real synthetic SQLite database
  with integrity/row/inode continuity on both directions of the move.
- The Forward native observer can explicitly select either fixed state
  and scoped journal path. Ordinary maintenance and lifecycle entry
  points continue to require Layout v2; no caller-selectable Host path or
  public migration API was introduced.
- Source regression in the disposable PR293 fresh lab:
  operation `7c0ffd8b04eef61376841be54fc6ede1`, verified guest exit 0,
  `go test ./internal/install ./internal/hostlayout -count=1` passed.
  This is unit/source proof, not installed migration proof. The new move
  primitive and legacy observer are not yet connected to an admitted
  cross-layout transaction.

Remaining P2 at this historical checkpoint (superseded below): bind the exact source review and fixed move identities
to the existing Forward receipt and legacy fence, implement resumable
fixed sequence and old/new account/unit/manifest activation, adapt the
installer wrapper and recovery entry, and verify a populated actual
published v1.6.0 installation. Keep the unsupported route refusal until
the complete coordinator is ready. This dated checkpoint predates P2
acceptance and subsequent cancellation of P3; no reverse route was implemented.

### P2 Forward integration checkpoint (2026-12-13)

- The fixed forward sequence now records four source directory identities
  and seven effects. It supports the v1.6.0 useradd HOME modes 0700, 0750
  and 0755 and changes only the original HOME inode to mode 0700 as a
  separate recoverable step. Preflight rejects a different mount or
  occupied staging endpoint. All seven post-effect/pre-receipt cuts and
  replacement rejection pass in the root-owned synthetic fixture.
- The candidate invokes the pinned published v1.6.0 executable for the
  existing read-only legacy review, verifies its original approval digest,
  and adds the exact v2 unit digest. Review schema 3 and Forward receipt
  schema 4 bind the narrow route, original manifest, cold ledger/native/
  external-file witnesses and fixed move identities. Same-layout review
  and receipt schemas are unchanged. Pending work remains a blocker.
- The actual Forward entry point now selects the fixed legacy original,
  holds the existing maintenance/request/lifetime locks, persists the
  legacy fence and target candidate, seals cold state, resumes the fixed
  moves and switches the existing account HOME, canonical service unit,
  binary and manifest. Target startup is permitted only for the exact
  target executable under the same original fence; ordinary requests
  remain fenced until verified COMPLETE. The installer wrapper selects
  the pinned source and protected legacy original without adopting a
  historical layout or a second receipt. This is an implementation
  checkpoint, not installed acceptance or an approved release.
- Source evidence: seven-step sequence and HOME normalization
  (L0 original `1e3b0ba11cdf1ef02c361113bc3abf0a`, exit 0);
  complete Go installer/hostlayout/CLI regression
  (`847e1c98e6956d99f39cb16dc2901805`, exit 0);
  focused layout/receipt validation and path parity
  (`14bbaa8b89fdcc0ecd91f0af6bc1bc33`, exit 0);
  installer-related Python regression, 99 tests
  (`62cb828fb3b4470bccb745ee41c1165c`, exit 0).
  Earlier shell formatting invocation `8e4ae0543574e8015b97b0e0bc3da8ec`
  failed on POSIX shell brace expansion and was corrected by the full Go
  regression. The four hosted workflows at the previous head
  `c0f4d276` passed, not evidence for these new bytes.
- Independent v1.6.0 acceptance Box `pr293-layout-v1-migration-lab`
  (UUID `77cf1f2c-7e33-40d5-8640-faea3cddf242`) created and ready;
  Incus 7.7, dir pool, restricted identity user-1001, original HOME
  mode 0750 (original `9fac7d7e8c62772d0a6b513bcb6d0264`, exit 0).
  Actual source installation, populated fixture, candidate upgrade and
  representative negative/interruption cases remain required. Do not
  claim reboot recovery, P2 acceptance, P3 downgrade or Shares support
  from this checkpoint. No production Host modification.

### P2 installed acceptance — complete (2026-12-13)

Accepted code head `449256c7a2589d77838ca7eb380a15d218f29360`;
candidate version `1.6.1-dev.pr293` (not a release assignment), amd64
SHA-256 `1c0d2a6655b9490c31d771fe6f16c22c9c112e0f9db63fecdf9a326cb9d4fb49`.
Both independent installed fixtures used the exact published v1.6.0
binary and matching installer, Incus 7.7/dir, and restricted user-1001.
All L0 Exec originals below have recorded guest exit 0.

- Uninterrupted populated upgrade: lab `pr293-layout-v1-migration-lab`
  (`77cf1f2c-7e33-40d5-8640-faea3cddf242`). Published-source install
  `6879b4c4fa03e6b77dedc403b0870ec7`, authenticated fixture
  `6b5971f9c687365dfc8d13d1e39ea39a`, read-only review
  `beeffa1d87337a9d92a3e3aea3c3ead6`, actual apply
  `dfff89b79729b1412adb3ce23a82084a` (COMPLETE, step 7), independent
  inode/native postflight `1a0f04036a1c29ce5c0e4b69167777cd`, and
  authenticated MCP postflight `ad2f254dbad89c3b9afa52ff1af6ffe7`.
  SQLite integrity and the original ledger/directory identities, Project
  and Box configuration, running PID 6208, existing token, original
  create/exec receipts and guest file all survived. Doctor verified;
  old paths absent and upgrade status IDLE.
- Real negative case `9e8424d4e87812f005da9946c54572d7`: occupied
  fixed staging directory refused before mutation with
  `LAYOUT_MOVE_STAGE_CONFLICT`; v1.6.0 remained active and the original
  SQLite inode and binary were unchanged.
- Representative installed process cut: separate lab
  `pr293-layout-interrupt-lab` (`7df4f5cf-83db-4b69-9168-b031afdeacd0`),
  exact-source setup `0652e9811a03f89433dc540e10c52332`.
  Actual test `acd8bbcd09199e4392878521e4834d12` completed with guest
  exit 0 and `P2_INSTALLED_INTERRUPTION_RESUME_PASS`. It created a real
  owned running Box `63ee4a27-5edb-4b8c-a4b7-c9772280705c`, seeded a
  guest file and captured source DB/directory identities and native
  configuration. The test observed durable MIGRATING step 1 (original
  state directory staged), stopped and SIGKILLed only the exact
  coordinator process, verified the original fence/receipt and protected
  candidate remained unchanged, and read the same receipt through the
  installer's `--upgrade-status`. A wrong review was refused with the
  receipt/candidate unchanged. The wrapper's `--upgrade-resume` using
  the exact original host/review binding reached COMPLETE step 7 with
  the same review. No receipt or database was edited for the cut.
  Independent checks verified the original five device/inode/UID/GID
  identities (four directories and SQLite), SQLite integrity `ok`,
  unchanged Project/instance configuration, same running PID 5623,
  authenticated MCP readiness, original create/exec Operation records
  and the original guest file. Both fence and staged candidate were
  absent after completion. The retained lab probe is
  `/tmp/pr293-v160/installed-interrupt.py`, SHA-256
  `ab5187b172c654a0f5c2ecb0c8fae71f30f706560356f278c24ad1cbdc90039b`;
  the cut receipt and status/resume logs remain in that lab.
- Exact-code-head hosted CI: required quality gate `49127618782`,
  schema evolution installed proof `49127618691`, installed Forward
  default policy regression `49127618715`, and S2 disposable real
  native acceptance `49127618701` all concluded success.

P2 acceptance is complete for the agreed narrow forward route. P1's
corrected gate is also covered by the successful hosted checks. No
additional production code change was required for this final installed
interruption test. The seven synthetic post-effect/pre-receipt cuts
remain the per-step evidence; the real cut covers one representative
interruption, not an exhaustive physical Host reboot matrix. No
production Host, version/release, downgrade, or Shares change. Subsequent
owner decision below cancels P3 and the roundtrip requirement.

### P3 cancellation and CI disposition (2026-12-13 PT)

Owner decision: no filesystem downgrade in this release; do not spend
permanent CI resources repeating the one-time forward migration. P2 is
accepted and retained. Proceed directly to P4, without renumbering phases.
Earlier dated plans and reverse prototypes are historical evidence.

- Existing production refusal verified on the populated upgraded lab
  `77cf1f2c-7e33-40d5-8640-faea3cddf242` using the exact accepted candidate
  and published v1.6.0. Exec original `d0255dede0c721c4d11dbf6d2f4e96a2`
  returned guest exit 0 and
  `P3_SKIPPED_CROSS_LAYOUT_DOWNGRADE_REFUSED_NO_EFFECT=PASS`.
  The reviewed downgrade plan failed with
  `UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED`. Installed binary, manifest,
  systemd unit, running controller PID, SQLite inode/ownership, native
  Project/Box config and guest PID were unchanged. No new fence or
  downgrade coordinator appeared; SQLite integrity was `ok`.
- Retire four recurring schema historical-layout refusal jobs
  (1.0.0, 1.1.0, 1.2.0, 1.3.2) and two historical Project refusal jobs
  (compression-upgrade, interception-upgrade). P1 had already converted
  these from positive migration checks to layout rejection. Keep the
  actual fresh-v9 same-layout installed regression, Forward fresh,
  and legacy-unset/legacy-exact incompatible-schema and override protection.
  These two legacy modes test the older coordinator's distinct contract,
  not the P2 migration. Required quality, S1, S2/N2/S2.5 and source
  schema migration/downgrade tests remain unchanged.
- Two specialty workflows: ten installed jobs -> four, six fewer per
  applicable full PR run. Scope jobs unchanged. No new workflow, scheduled
  dispatch, automatic downgrade, or permanent v1.6.0 migration lane.
  Historical probe scripts and original run evidence remain available.
  The diagnostic reporter recognizes the reduced committed inventory and
  retains its historical route model.
- Archived exact manual interruption probe:
  [PR293_P2_INSTALLED_INTERRUPTION.py](../history/development/PR293_P2_INSTALLED_INTERRUPTION.py).
  This byte-identical P2 witness (SHA-256 in the checkpoint above) is not
  a reusable CI entry point or general migration API. It is bound to
  the original reviewed candidate, exact v1.6.0 source, dedicated
  disposable installation and original test directory. Reproduce only
  in an independent lab with the exact source/candidate/wrapper and
  matching mcp_testkit.py in that directory; never on a production Host.
  Future layout work may select a focused manual test for an actual need.

Local CI scope/report regression: 27 + 26 tests, guest exit 0
(original `f3fe058fa4022f31d01ff5e5f0984ed5`).

### P4 — Host Shares security/feasibility disposition (2026-12-13 PT)

The intended feature is a live Host directory view in an owned Box, not
a copy of ordinary Volume data. Do not silently substitute a different
feature. The active P0 contract explicitly permits leaving Shares disabled
when a suitable bounded native implementation has not been established.

Reviewed the current fixed path catalog, Project preparation policy,
native Volume attachment and retirement paths at `03e10531`, the
retained P0 native receipts, and the upstream
[Incus Project policy](https://linuxcontainers.org/incus/docs/main/reference/projects/),
[Incus disk options](https://linuxcontainers.org/incus/docs/main/reference/devices_disk/)
and [mount semantics](https://manpages.ubuntu.com/manpages/noble/man8/mount.8.html).
The current runtime still requires `restricted.devices.disk=managed`;
the Shares path is reserved only and is not created by installation.

| Approach | Disposition |
| --- | --- |
| Native host-path bind with restricted Project prefix | Requires changing managed to allow; Project-level prefix is not Box-level delegation. P0 proved child mount and live socket concerns. Not accepted. |
| Read-only recursive host view | A parent read-only flag is not a proof of future child mount safety, and read-only VFS access does not prevent live Unix-domain IPC. Missing-view restart and boot ordering remain unproved. |
| Managed Volume with dynamic bind submount | Earlier real restart failed; do not broaden permissions or depend on an unsupported storage arrangement. |
| Immutable copied data or a filtered filesystem | Not the requested live directory semantics; a filtering service or different publication protocol is outside this PR's no-watcher/no-daemon scope. |
| Existing managed Volume with read-only attachment | Suitable existing alternative for explicit data transfer and consumption; not automatic Host Shares. |

Decision under the existing P0 gate: keep Host Shares disabled and defer
implementation, rather than broaden the Project's disk permission, add
a new privileged publication service, or describe an unsafe live view
as inert file sharing. This is an engineering disposition, not a new
owner request to cancel Shares permanently. No claim that all possible
future native designs are impossible. No physical boot/mount/withdrawal,
snapshot/import/clone or nested Shares feature signoff. Reopen only with
an enforceable content/authority and lifecycle contract; retain P0
evidence. Do not create or adopt `shares/` entries on fresh install,
power transitions or retirement, or introduce a new API/table/CI lane.

### P5 — applicable integrated acceptance (2026-12-13 PT)

The accepted P2 production inputs are unchanged: diff of
`449256c7a2589d77838ca7eb380a15d218f29360` to
`03e10531f6ecb390c06a961481f4e37c3aaab6a7` changes only CI workflows,
diagnostic tooling/tests and documentation, not cmd/internal/installer
or uninstaller inputs. Reuse the exact P2 published-source upgrade,
interruption and conflict witnesses, and the recorded cross-layout
downgrade refusal; no duplicate historical-layout matrix.

- Actual upgraded independent lab `pr293-layout-interrupt-lab`:
  preflight `d6eb4a0159f41265a1c11d5a10774284`, guest exit 0,
  verified original P2 candidate digest/build, active services, managed
  native disks, running original Box, no Shares directory or maintenance
  fence and SQLite integrity `ok`.
- Actual installed negative/ordinary read-only Volume regression:
  `d1b9babb1f46349b6bc19fbefe55e937`, guest exit 0,
  `P4_P5_MANAGED_VOLUME_RO_AND_NO_HOST_SHARE_PASS`. Created a separate
  owned stopped Box and an owned Volume; the restricted service's
  synthetic Host-path attachment was refused by native managed-disk
  policy without altering the instance or source marker. A normal MCP
  managed Volume populated while detached was attached read-only;
  guest read succeeded and a write returned EROFS both before and after
  a Box stop/start. Original operations
  `67b52a680112750412f85c2d4b6c11c2` and
  `a2279a552b4562063caec95164cb9c86` had recorded guest exit 0.
  Detach confirmed the original data digest; test Box/Volume deleted,
  temporary Actor revoked, native inventory/Project config and original
  running Box configuration/PID unchanged, SQLite inode/ownership
  unchanged and integrity ok. Authenticated readiness and 37 tools
  verified. The lab probe remains at
  `/tmp/pr293-v160/p4-p5-managed-proof.py`. Initial probe
  `95c2ba2ae0532c1ba59c22b080bfd594` failed before creating a test Box
  with a too-short test idempotency key; inventory verified unchanged
  by `718834af20abe5be4060372325a10d17`, corrected probe passed.
- Exact prior head `03e10531` hosted CI: schema run `49149709840`
  (2/2 jobs, actual fresh-v9 same-layout proof), Forward
  `49149709856` (4/4 jobs), quality `49149709813` (9 successful,
  8 route-conditional skipped; S1 and both architecture builds and
  exact manifest successful), S2 `49149709826` (30/30 jobs successful,
  includes S2.5 and installed-native lanes; connector returns first
  page only). All four workflow conclusions success. The reduced
  historical-layout CI disposition is working as intended.
- Shares-specific positive feature, physical reboot, mount propagation,
  restore/import and nested Shares acceptance are NOT_RUN, not PASS;
  no feature is enabled. Existing ordinary lifecycle/backup/native
  regression remains applicable. No additional production code or
  permanent CI added, no physical Host changed, no release or merge.

P5 is accepted for the forward layout migration and unchanged native
security boundary only. P4's live Shares implementation is deferred;
P6 may review this disposition and the exact final source/CI, not
claim Shares release eligibility.

### P4 reopened — working native core before policy selection (2026-12-13 PT)

Owner directs normal feature development first, then a choice of UDS/
security solutions. Retain the previous refusal evidence; do not confuse
a working isolated prototype with enabled production service authority.

Implemented `internal/hostshares`:
- Fixed root-owned UUID input and published-view directories under the
  Layout v2 Shares root; guest path /mnt/shares. No recycled Box name
  authority, caller-supplied Host path or symlink adoption.
- Detached nonrecursive mount clone, read-only/nosuid/nodev flags before
  publication, private propagation verification, same source inode and
  actual mount ID observation; no recursive inheritance of source
  submounts. Ordinary file changes remain live.
- Exact native disk definition only after actual view verification.
  Verify/withdraw/retire primitives refuse conflicting mounts or nonempty
  placeholders; no lazy unmount or deletion of operator input data.
- Unit tests exercise UUID/path rejection, symlink and mode conflicts,
  missing view refusal and retained input. Manual native pilot is not
  a recurring CI matrix. No installer, MCP, public CLI, production
  Project policy, schema or ordinary lifecycle hook is changed yet.

Actual native pilot on independent P0 lab
`9fd4d0c0-0da4-4cb8-9d1d-55d3f091239c` (Linux 7.0.0-43-generic,
Incus 7.7), separate temporary restricted Project:
- Initial test binary creation/unit proof
  `cb8a6ece7e17f4e8731680f5aeef050a` guest exit 0.
- Originals `1053529a9016ed8b693c1d92b1c67401` and
  `06871308939ede5de56654916fc8a160` failed before instance creation:
  network-based image copy required a listener; the local image was split
  metadata/root archive. Corrected using local export/import and verified
  image fingerprint, without opening a network listener.
- Original `2e5d265b205b2120dead0a6bf2ae18f5` failed before native
  disk attachment: the shared destination parent assigned a new peer
  group even to the detached private mount; an open descriptor made
  rollback busy. Reobserved exact read-only mounted inode in
  `64815a9d46a50bec1f9e69e02f60d6b2`. Corrected post-attachment private
  propagation before native publication and descriptor closure before
  normal unmount. No writable published view was observed.
- Final unit/build original `6b5807776918e11b9d4face0b5971613`
  guest exit 0. Pilot binary SHA-256
  b208833e97d5e7019444d69374e233cdd0a6b49b3ca4579a52bebf61123782ff.
  Transfer `020a762d216089138f34756719e19f2a` succeeded; verified
  exact digest on destination. Native original
  `1e5333595a1dae98b726c94849dc47a5`, guest exit 0, 33.24 seconds:
  `P4_LIVE_UPDATE_RO_RESTART_SUBMOUNT_ISOLATION=PASS`,
  `P4_WITHDRAW_GENERATION_RETENTION=PASS`,
  `P4_NATIVE_PILOT_COMPLETE`. Two independent native instances read
  separate markers; live Host edits/new files visible, writes refused,
  existing and later mounted synthetic child files not exposed, native
  stop/start worked, live disk withdrawal worked, same-name replacement
  did not inherit old UUID data. Exact synthetic project retired, view
  entries removed, operator input retained at
  /var/lib/bw-share-p4-pilot-3711115506.
- Failed fixture cleanup original
  `73e4a2d70b61e990fa2aff795501be5f` guest exit 0: only three exact
  temporary projects and their synthetic mounts/instances removed,
  input retained; no remaining P4 mount, original P0 projects unchanged.
- Prior documentation head `92dffd8` all four hosted workflows passed:
  schema 49152069282, Forward 49152069288, quality 49152069324,
  S2 49152069263. New source requires its own applicable checks.

#### Remaining policy choice

| Candidate | Benefit | Residual cost / boundary |
| --- | --- | --- |
| A. Operator-authorized live directory | Native performance; no daemon/watcher; existing core | Pathname sockets can carry IPC; trusted explicit publication must authorize that consequence. Exact view-prefix Project authority is not per-Box delegation. No automatic recursive external mount propagation. |
| B. Native bind + mandatory LSM mediation | Retain native live file performance if kernel policy can enforce socket denial | Must prove pathname/alias, nested and restart coverage on supported AppArmor/SELinux hosts; policy maintenance and platform dependencies. Not validated by this pilot. |
| C. Regular-file-only filtered filesystem | Deliberate runtime exclusion of sockets, devices and unsupported source objects | New FUSE/other mediator, service/boot/recovery and resource overhead; violates previous no-daemon constraint unless explicitly revised. |
| D. Existing copied managed Volume | No Host-path disk authority expansion; known read-only attachment lifecycle | Not a live Host directory; explicit copy/publication semantics, no automatic Host edits. |

A read-only bind is not a socket filter. A one-time scan is insufficient
because a socket can appear later. No production use of the core until
the selected trust/authority boundary and lifecycle hooks are reviewed.
Boot reconstruction (including an actual Host reboot), native ownership
serialization, root-only snapshots/backup/import/clone, nested product
Shares, retirement and actual product integration are still open. Missing
view verification is implemented, not yet wired into all power paths.
The tested native disk uses nonrecursive private propagation; explicit
future external mount publication needs a separate reviewed design.
No change to the default restricted managed-disk policy in the real
controller Project. The earlier P5 layout-only acceptance remains scoped;
do not mark the complete product Shares phase accepted.


### P4 policy A integration and P5 checkpoint (2026-12-13 PT)

Owner selected A: explicit trusted Host-operator publication, including
the IPC consequences of pathname Unix sockets. No arbitrary caller Host
path, new public MCP/CLI command, table, watcher, or daemon. The default
managed-only native disk policy is unchanged. The opt-in is explicit
and limited to the exact root-controlled view prefix. It is not a
per-Box native Project delegation boundary. New Boxes created under an
opted-in Project receive their own generation view; preexisting Boxes
are not automatically retrofitted. The operator input parent is root-only.
The source is never recursively deleted. The existing Root lifecycle
create/delete receipts carry the optional Shares evidence, with historical
false/absent fields retaining their old representation. Power and archive
checks require an exact device and published mount; startup reconstruction
is wired to the existing guard and lifecycle service. Active publication
must be withdrawn before maintenance; no automatic authority expansion or
silent source deletion. Stopped-instance file API rules are unchanged.

Evidence and acceptance boundaries:
- Prototype native pilot: original `1e5333595a1dae98b726c94849dc47a5`
  exit 0, at prior head `2b3b9486`. All four hosted runs at that head
  succeeded (49154214651, 49154214679, 49154214655, 49154214638).
- Integrated lab candidate source tree
  `db50184899dfe6aab5837363a2667074fb06f6b0`, local commit
  `08b7bf1c621e8c1db56b6b05713dae4e286cafe8`, binary SHA-256
  `be37aba5c8502b508da5af575b48b7a344d9319c6ea2a491dca2a0a0c9dacaf4`.
  Focused hostshares/install/state tests and build exit 0, original
  `84e4a8dd4dbf120bb7e7497e5eb27c34`.
- P5 installed same-layout forward upgrade of populated P2 lab to this
  candidate: `54704d917cfd275b3d7a61d3c544cda2`, exit 0.
  Original running Box UUID, PID, config, Project, SQLite inode,
  ownership and integrity retained; installed Doctor passed.
- P5 installed ordinary MCP default-policy lifecycle and read-only
  managed Volume regression: `64bac23db8934d81c6aa29c4704b861d`,
  exit 0, `P5_DEFAULT_POLICY_LIFECYCLE_PASS`. Create, attach,
  read/write refusal, stop/start, detach and deletion passed; original
  resources unchanged.
- Positive installed opt-in test was intercepted by the execution
  tool's safety check before any original Operation receipt was issued.
  No retry or alternative execution route attempted. Independent
  read-only reobservation `da0d6812ec1b560a4439d4a1c215280d`
  exit 0: managed-only policy unchanged, Shares root absent, three
  services active, original Box running, SQLite integrity ok.
- Final review further tightened pre-dispatch refusal classification,
  foreign root-disk rejection and guard-before-view boot ordering.
  These changes are source-tested separately from the installed binary.
  No final installed acceptance claim follows from those source tests.
- NOT_RUN/BLOCKED: actual integrated opt-in creation/withdrawal and
  service mount propagation, UDS behavior under the new product policy,
  reboot, root-only snapshot/backup/clone/import and nested Shares.
  Direct v1.6.0 to the final integrated candidate has not been rerun.
  The earlier accepted P2 direct migration and P5 ordinary evidence
  remain useful but do not certify Shares. No release, merge, P6 review
  or permanent historical migration matrix.

### Reusable Shares observer

Use the checked-in `scripts/host_shares_check.py` for an independently
prepared lab or a current installed scope. It is observation only: it
does not provision fixtures, change permissions, start services, mount
directories, read shared content or create credentials. Its PASS is
not a positive Shares lifecycle acceptance. The exact expected native
generation set is explicit, including the empty set.

- Offline CI/development: `python3 scripts/test_host_shares_check.py`.
- Default installed policy, run as the existing authorized local
  observer: `python3 scripts/host_shares_check.py --project user-1001 --expect-policy managed`.
- For an independently authorized Shares fixture, the observer can
  verify the already-existing policy and exact expected UUID inventory
  using the documented arguments in `--help`. No configuration
  or publication commands are part of this observer.

Evidence: offline 6 tests passed, original
`e2d6e1f1cc993cbb474ff0acc2dedd9c`. Exact script SHA-256
`3bc3e453faf18b853ec3ee9f3061bfca1f158d2dbb458be3c9fb6e2da32672f0`,
file transfer `f8aa79d258f71d8d5c1de7dac0f8579e` succeeded.
Independent installed default observation
`271c458e914b26f321170c806da90197` exited zero:
READ_ONLY_INSTALLED_SHAPE, managed policy, one instance, zero shared
generations, lifecycle acceptance NOT_RUN. The earlier intercepted
activation call has not been retried or re-encoded.

Final source test original `fea4a8433c117359926c57ddcafdb96b`
also completed successfully: format check and all six affected Go
packages passed at tree `f0aa8e59c6e4fd202fb8dfcadac75318d86fc025`
(candidate commit `ce50d2a0bf6ffe728bd2b74a47bbe82c1a7cc393`).
The installed candidate is still the earlier recorded binary. No
positive opt-in or reboot acceptance is implied. Keep the PR draft,
with P4/P5 positive acceptance and P6 review open.

### P4 restore-lineage hardening and script-first BOB checkpoint

The owner requests continuous P4 execution and a repository-wide
script-first BoxWeave-on-BoxWeave testing workflow. AGENTS.md, the
developer workflow/setup guide and canonical development skill now
require reusable multi-step test scripts to be delivered and verified
before separate invocation. Ordinary single commands remain lightweight.
This convention does not change actual authorization or platform refusals.

P4 review found that a root-owned registered view directory alone was
insufficient ownership evidence, particularly after an uncertain Create.
Before any cold restore, the complete bounded registered generation
inventory is now validated against the current read-only owned SQLite
lineage and the exact completed protected Root Create receipt (including
Shares, UUID, original operation, Project, installation, and binding).
Unexpected or unverified entries are refused before any mount effect.
A live lifecycle-service restart verifies existing registered mounts;
it no longer republishes a missing mount after Incus has started.
No-view installations avoid the extra ledger observation. Invalid view
lineage retains a fail-closed boot/startup error; per-Box isolation of
such recovery errors is not yet demonstrated.

Reusable source runner: scripts/host_shares_source_check.sh.
The reviewed file was delivered via native file create
`147a68802777dcc67711e350178f188c`, independently compared byte-for-byte
(291 bytes), and invoked separately in the owned development Box.
Original `e8655697715e33f662a59c8b5aba9282` recorded guest exit zero:
all hostshares, install, native and cmd/boxweave tests and six Python
observer tests passed. New negative tests cover missing lineage,
unowned UUID, incomplete/missing or mismatched Create receipt and
unproved original. These tests are source evidence; no new native
policy change or positive Shares lifecycle dispatch was made.

The previous intercepted opt-in action has not been retried. Positive
installed Shares creation/withdrawal, boot and actual service mount
visibility, archive/import/clone, nested behavior, and maintenance with
active Shares still require independent authorized native acceptance.
The fail-closed maintenance restriction remains; a supported
non-destructive withdrawal/maintenance workflow for active shares
is not yet certified. P4/P5 are not accepted in full, and P6 remains open.

### P4 offline configuration-contract check

The earlier intercepted activation submission combined a native Project
disk-policy change, service restart, credential creation and actual
mount/lifecycle acceptance. No original receipt was returned, so the
particular triggering operation or platform rule is unknown. This is
not an Incus or BoxWeave runtime failure. Do not infer that merely
changing the submission format would resolve it.

The independent offline runner scripts/host_shares_offline_check.sh
tests the actual product configuration-validation function against
in-memory instance/intent fixtures. The refactor extracts the pure
configuration check; the production shape check still requires a
separate verified real mount after it succeeds. No native client,
permission changes, mounting, credential creation, service operations
or installed ledger mutations are used by this runner. Its positive
configuration result is not proof of actual mount availability.

The script and fixtures were created through native file upload
`19fcbd401101a6084d35655365dcde0e`, then read back and reviewed.
The 539-byte script matched the authored bytes. Separate invocation
`95592bf9ad76aa1e42d9a6597694ff0e` exited zero. All thirteen new
configuration scenarios passed, including three valid cases and ten
negative cases; existing exact-policy, path/device, restore-lineage and
six Python observer tests passed. The final marker is
P4_OFFLINE_CONTRACT_PASS; INSTALLED_OPT_IN_NOT_RUN.
The prior head 9e518d3da17cd7943b3e1ea342ad27be7bc85548 passed all four
hosted workflows (49158188761, 49158188694, 49158188773, 49158188787).

Actual integrated Shares activation, mount visibility, cold boot,
archive/clone/import and nested acceptance remain unverified.
The intercepted activation effect was not retried.

---

## Historical P0 research (retained, not active task requirements)

The following original investigation and subsequent evidence are retained
for traceability. Their former candidate requirements and status statements
are superseded by the active plan above. In particular, do not execute the
old broad migration scope or infer unconditional Shares acceptance.

### Original P0 investigation

Status: P0 follow-up research recorded; layout design baseline frozen for P1, Shares security/lifecycle gates remain. No product implementation or release acceptance.
Scope: v1 only. Owner requested unified persistent data under /var/lib/boxweave,
bidirectional layout migration (not a destructive reset), and operator-controlled
read-only Host directory shares without new public MCP tools, BW CLI commands or
a share database table.

## P0.1 — exact baseline and source inventory

- Released v1.6.0: 7c9efce62d0a153e3ed16b9da7690a15cb56316c (schema 9).
- Investigated v1 checkout: 6c8c1ce1c1c2ae45d31b88dc9e052ee2dde848fb.
  See [current stable release record](../../CURRENT_STABLE_RELEASE.md).
- Read [repository guidance](../../AGENTS.md), [product boundary](../decisions/PRODUCT_BOUNDARY.md),
  [security](../design/SECURITY.md), [nesting](../design/NESTING.md),
  [developer tools](../../dev/INDEX.md), [installation](../getting-started/MANUAL_INSTALL.md)
  and the installed migration and artifact delivery implementation.
- Fresh checkout and literal path census performed inside the existing independent
  BW-owned lab pr287-p4b-native-fresh9 (Incus 7.7), not on the physical Host.
  Outer Exec e0aaac9c0acb2e290dcca72761662b1d, recorded exit 0.
  Follow-up source inspection 7bb005c717053613a3813e84e1feca1b, exit 0.
- The census of tracked Go/Python/shell sources (including tests) found 100
  occurrences of the literal ledger path, 53 of the bare state directory,
  99 of the service HOME and 94 of its .config path. These are occurrence counts,
  not a count of production consumers; computed paths, manifests, generated units,
  release scripts and docs also require audit.

### Proposed layout v2 inventory (not yet a frozen contract)

All paths in the destination column are relative to /var/lib/boxweave.
The current root is the service-owned state directory (0700), not a trusted
common parent. It must not simply acquire root-owned children in place.

| Layout v1 source | Candidate layout v2 location | Authority / policy |
| --- | --- | --- |
| /var/lib/boxweave/ledger.sqlite, -wal, -shm, optional -journal, .serve.lock, install-manifest.json | state/ (same basenames) | service-private 0700/0600; cold database consistency and identity checks |
| ledger.sqlite.exec-archive, .artifact-stage, .file-stage | state/ (same basenames initially) | preserve staged/sealed file identity, receipts, quotas and GC |
| /home/boxweave (including .config/incus and .cache/incus) | home/ | nonroot service identity, passwd HOME, XDG and native config checks |
| /var/lib/boxweave-delivery | delivery/ | service-private; preserve delivered user files, receipt semantics, mount-alias rules and quotas |
| /var/lib/boxweave-scoped-peer-v2 | scoped/ | root-private, retain original transaction/journal evidence and exact guard authority |
| /var/lib/boxweave-installer-backup | installer-backup/ | root-private conditional |
| /var/lib/boxweave-forward-candidate-v1 | upgrade/forward-candidate-v1 | root-controlled conditional |
| /var/lib/boxweave-forward-downgrade-source-v1 | upgrade/forward-downgrade-source-v1 | root-controlled conditional; historical handoff protocol |
| /var/lib/boxweave-forward-upgrade-v1.json, /var/lib/boxweave-forward-downgrade-handoff-v1.json | upgrade/ (same basenames) | durable fence and handoff; retain legacy bridge until safe cutover |
| /var/lib/boxweave-native-migration | maintenance/native-migration/ | conditional historical recovery |
| /var/lib/boxweave-native-prereq-v1.json, /var/lib/boxweave-native-scriptlet-v1.json, /var/lib/boxweave-native-scriptlet-v1.lock | maintenance/ (same basenames) | historical prerequisite/Scriptlet compatibility; do not assume absent or active |
| /var/lib/boxweave-native-peer-guard-v1, /var/lib/boxweave-native-peer-conntrack-v1, /var/lib/boxweave-native-peer-conntrack-v1.json, /var/lib/boxweave-native-peer-conntrack-v1.lock | maintenance/ (same basenames) | historical root evidence; exact recognized predecessor only |
| /var/lib/boxweave-scoped-drain-v1.json, /var/lib/boxweave-drain-cancellations-v1, /var/lib/boxweave-scoped-retirement-v1.json, /var/lib/boxweave-offline-retirement-v1.json, /var/lib/boxweave-purge-v1.json, /var/lib/boxweave-uninstall-v1-audit.json | maintenance/ (same basenames) | preserve denial fences and audit; never clear as a migration shortcut |
| /var/lib/boxweave-retired | retired/ | root-owned retained evidence, not live state |
| new operator shares | shares/ | host-operator authorization; no service write to trusted mount-view parents |

Observed installed lab paths were the live state directory, delivery directory,
root scoped journal directory and a downgrade handoff JSON; the service HOME
was separately observed. Conditional entries above are source-backed, not a claim
all are present on every host. Test-only paths such as /var/lib/boxweave-n3-p8
and injected WAL fixtures are not additional product directories.

Keep Linux integration outside the persistent product root where appropriate:
installed executable /usr/local/bin/boxweave, systemd units/drop-ins under
/etc/systemd/system (including the Incus guard drop-in), runtime sockets and
markers under /run and maintenance locks under /run/lock, and native Incus
storage/configuration under its own paths. Do not move Incus storage or guest data.
A temporary root-owned transition anchor outside the common root may be necessary
during the parent-directory rename; remove only after verified completion. This
exception is a candidate to validate, not a new permanent data location.

### Source coupling and safety constraints

- [install_core.py](../../scripts/install_core.py) and [uninstall_core.py](../../scripts/uninstall_core.py)
  encode both active and historical paths; their release wrappers must agree.
- [ledger_open.go](../../cmd/boxweave/ledger_open.go) derives adjacent locks,
  SQLite companions and stage/archive paths; ownership, exact inode identity and
  no-follow checks matter. Avoid copying staged files and silently invalidating
  identity evidence.
- [local.go](../../internal/install/local.go),
  [maintenance_observe.go](../../internal/install/maintenance_observe.go),
  [stage_prefix.go](../../internal/install/stage_prefix.go) and
  [stage_intent.go](../../internal/install/stage_intent.go) validate exact plan,
  directory ownership, manifest, DB and stage identity.
- [native_existing.go](../../internal/install/native_existing.go) checks passwd
  HOME; lifecycle, Doctor, Recover, schema worker and Python wrappers set HOME
  or XDG explicitly.
- [artifact_local_export.go](../../internal/state/artifact_local_export.go)
  validates parent UID, no symlink/magic-link path components, no unexpected
  cross-mount resolution, fixed delivery directory, and refuses delivery below
  stateDir. State and delivery must be siblings, not a relaxed shared sandbox.
- [forward_upgrade_gate.go](../../internal/install/forward_upgrade_gate.go),
  [forward_upgrade_apply.go](../../internal/install/forward_upgrade_apply.go),
  [forward_upgrade_witness.go](../../internal/install/forward_upgrade_witness.go),
  [forward_downgrade.go](../../internal/install/forward_downgrade.go) and
  [forward_schema_worker.go](../../internal/install/forward_schema_worker.go)
  form a reviewed, fenced, original-bound activation protocol. forwardFiles
  observes both service state and root journal; the old binary recognizes fixed
  paths and receipt formats. A successful schema migration is not a successful
  filesystem migration. Do not switch both readers to new paths before bridging.
- Root must own the new common root with no untrusted directory-entry mutation;
  evaluate 0711 versus 0755 traversal without broadening child directory access.
  Preserve root-private 0700 journals and independent service-owned 0700 state,
  home and delivery. Systemd ReadWritePaths must be narrowly scoped; do not
  make the common root writable to the service.

## P0.2 — evolution protocol candidate

Define independent database schema, native-resource compatibility and filesystem
layout identities. Layout v1 is the published layout; layout v2 is the proposed
consolidation. These are not release version numbers or a SQLite schema bump.
Introduce a centrally defined typed path catalog and a versioned reviewed
filesystem route, consumed by Go and the shipped Python wrappers (shared
generated definitions or verified parity; select after prototyping). The
layout identity must be validated against the observed tree, not merely trusted
from a marker file. No generic user-supplied Host path overrides.

Candidate transaction (direction-specific ordering to be proven):

1. Read-only Plan: bind source/target exact release and binary, host, project,
   service UID/GID, source/target layout, recognized path inventory and file
   identities, mount topology, free space, conflicts, active operations and
   existing upgrade/retirement fences. Unknown entries are preserved/refused,
   never interpreted as disposable. Disclose required downtime and feature
   differences. Bind operator approval to the review.
2. Apply: reuse existing maintenance serialization, durable original-bound
   fence, controller drain, cold SQLite witness and native resource witness.
   Preserve allowed retained operations per existing contract; do not globally
   erase UNKNOWN. Quiesce every actual writer including root helpers.
3. Publish durable intent before moving anything. The old root may need a
   same-filesystem no-replace rename to a temporary trusted sibling, then
   creation of the new root and reattachment of the original state directory
   as state/. Preserve ownership/mode, ACL/xattrs and identity evidence.
   Use directory FDs, no-follow/no-replace operations, fsync file/parent and
   exact post-read. No blind recursive copy, symlink compatibility alias,
   chown -R, deletion or path traversal. Detect mount boundaries; cross-device
   copy requires a separate proven route that accounts for inode-bound stages,
   otherwise refuse before side effects.
4. Coordinate native policy, schema migration, systemd unit generation,
   service HOME/account updates, manifest and layout activation through the
   existing reviewed transaction. Determine exact order with a fault matrix;
   preserve both source-side and target-side recovery paths while mixed.
5. Verify new/old layout, hashes and identity, permissions, absence of unwanted
   aliases, authenticated controller health, unchanged resource identities,
   root guard consistency, artifact reads and postflight Doctor. Only release
   fences after proven activation; keep an independently usable recovery route.
6. Resume an interrupted original by inspecting the journal and live state
   (not replaying blind moves). A failure after DB/schema change may require
   reviewed forward completion or a supported inverse route; do not promise
   automatic rollback. Mixed layouts are fenced, not fresh installations.

Downgrade is a first-class direction. An already released v1.6.0 binary cannot
learn layout v2; the newer source coordinator must reconstruct its exact old
paths, ownership, unit/HOME/manifest and compatible receipt protocol before
the old binary becomes authoritative. Keep the compatibility fence/locks and
candidate availability across the switch. Test the actual published old binary
and wrapper; do not patch an old binary or simulate success by using only a new
reader. In particular, validate stable anchor/old fence visibility, fsync and
crash recovery across root replacement. On downgrade with Shares, preserve
operator data; initially refuse if configured/live/nonempty shares cannot be
safely withdrawn and retained in a reviewed old-compatible location. Never
silently discard, export or move an external directory. A legacy service-owned
root cannot protect retained root-owned share data merely by child permissions.

Initial route target: real v1.6.0 <-> first layout-v2 candidate on supported
same-filesystem installations. Investigate v1.0.0/v1.1.0 and other supported
published predecessors through the existing schema/native route; do not assert
new direct compatibility until exact installed evidence. Fresh install,
upgrade, downgrade, retry, restart, Doctor/Recover and uninstall must use the
same path catalog and original-bound layout policy.

## P0.3 — Shares: native research and proposed boundary

Goal: Host operator creates/copies a directory at shares/<Box entry>/data;
a running Box sees /mnt/shares/data with no daemon, guest agent, network, MCP
mutation, public CLI or share table. BW supplies the fixed entry and its
lifecycle. Use the existing owned UUID internally, not a recycled name; any
human-friendly name alias must be root-managed, exact-generation bound and
removed before reuse. Do not auto-share delivery, state, home or sibling data.

Evidence from the earlier native investigations in the same independent BW
lab (outer BW 1.6.0, inner Incus 7.7, Linux 7.0.0-43-generic). These are
existing original Exec receipts, not newly rerun by this PR:

| Original outer operation | Observed evidence |
| --- | --- |
| 56605fd138be6ac7b5e95883ad0dd42e | Native static RO disk, live host edit, guest write rejected |
| 03b550518190b27ed4ea6342b9ed84f5 | Dynamic bind mount and revoke visible; child mount rw; recursive+readonly rejected |
| a8018654ba8899f8b1d9922a677b2586 | Synthetic child write changed source; detached RO mount publication blocked write and host edit remained visible; subsequent nonrecursive restart failed (exit 1) |
| e36142f2cc3de9a6a71146247de70c90 | Host root/view RO, recursive Incus disk and rslave; start succeeded with existing RO child |
| b924996742441297a63f194dfecf7d02 | Guest remount/write refused, revoke/republish and restart succeeded |
| 9275dba3eb42d33864482e7b30728edc | managed policy refused while unmanaged disk configured |
| 8fda9ea697c38554414dc3e953a9d31b | Default A/B separate; project admin could assign A to B; out-of-prefix disk rejected |
| ca74684a3c90aa987756940c08188a1e | Managed custom volume recursive=true rejected (exit 1) |
| 8cca792900b56856de0532f2c33d63a6 | Managed custom volume dynamic RO child visible, restart failed with child mounted |
| fc140aedadcaaf935a68c76441e848ec | Separate writable operator entry and RO view; direct mkdir/file visible, child RO, restart and revoke passed; synthetic Box C removed |

Upstream references: [Incus disk](https://linuxcontainers.org/incus/docs/main/reference/devices_disk/),
[Incus Project](https://linuxcontainers.org/incus/docs/main/reference/projects/),
[Linux shared subtrees](https://www.kernel.org/doc/Documentation/filesystems/sharedsubtree.txt),
[open_tree](https://man7.org/linux/man-pages/man2/open_tree.2.html),
[mount_setattr](https://man7.org/linux/man-pages/man2/mount_setattr.2.html),
[move_mount](https://man7.org/linux/man-pages/man2/move_mount.2.html).
These explain the mechanism; they are not proof of a specific physical host.

### Candidate design, not security acceptance

- Root-controlled operator input entry and distinct read-only published view.
  Restrict Incus source prefixes to the view namespace only, never to the
  whole /var/lib/boxweave root or service HOME. No broad allow policy, arbitrary
  device API, inherited daemon socket, privilege escalation or raw config.
- For the tested bind approach, Incus uses recursive=true, propagation=rslave
  and a Host-read-only source (native readonly flag false because the recursive
  + readonly pair is refused). A parent RO view alone does not enforce future
  child RO. An ordinary directory creation is naturally visible; external bind
  publication must be RO before exposure, not bind then remount after publication.
  Detached mount APIs provide a candidate atomic publication primitive; choose
  nonrecursive source clone as the safe default until recursive source topology
  and future propagation are proved. Reject special files/devices/sockets and
  unintended submounts where necessary; RO does not imply inert content.
- Mount propagation is kernel behavior, not a file watcher. Earlier nested
  tests saw shared,slave; do not infer the physical Host's propagation or
  reverse isolation. Explicitly prove one-way behavior and guest remount
  restrictions for unprivileged and supported nesting configurations. No
  privileged-container fallback.
- Current Project disk=managed blocks host-path disks. Switching to allow
  expands native Project authority; even a view-only prefix is Project-wide.
  The tested cross-Box reassignment proves the distinction between default
  layout isolation and native permission isolation. Root policy, confined
  service credentials and exact native device ownership must be reviewed; no
  claim that a path prefix is per-Box authorization. Prefer preserving managed
  if a supported alternative is found; the tested Volume approach is not
  accepted because restart fails. If the expanded authority cannot be bounded
  adequately, refuse/disable Shares rather than weaken isolation silently.
- Service state, delivery, HOME, root journals and other controllers must
  never be mounted. Host data publication is explicitly operator-authorized;
  do not create a generic Host file API. A source symlink alone is not a mount
  or blanket permission; evaluate pinned no-race source resolution and whether
  simple operator bind publication suffices. Do not mandate a new helper until
  the mechanism and safe user workflow are decided.
- Revoke stops new path access, not access to bytes already copied or possibly
  open file descriptors. Host root can deliberately change mounts; the contract
  must state this trusted-operator boundary, and ordinary operators must not
  accidentally publish a writable child. Do not promise an arbitrary bind is RO.
- Mounts are not persistent across host reboot unless recreated. Need an exact
  startup ordering and fail-closed missing-view policy; reconstruct only
  authorized mounts (or explicitly document ephemeral external publications).
  No automatic scan that adopts arbitrary paths. Protect deletion from
  traversing bound external storage. A downgrade that does not understand
  Shares must not inherit its raw native device.

## P0.4 — remaining investigation and implementation gates

| Phase | Work / exit evidence |
| --- | --- |
| P0a | Finish path registry including dynamically derived paths, generated release wrappers, units, manifest/receipt versions, retained historical fences, docs and tests. Inventory current and exact published source. |
| P0b | Design layout identity, source/target route, migration anchor and compatibility handoff with exact old reader; demonstrate reversible isolated synthetic migration with crash injection, including mixed layouts and stage inode identity. |
| P0c | Shares security PoC: confined service versus project admin, view-only path policy, symlink/name races, source mount topology, read-only child and no reverse propagation, ordinary and nested UID/GID behavior, socket/device/special-file handling. |
| P0d | Native lifecycle PoC: actual host reboot or equivalent explicitly scoped test, restart, delete and name reuse, root-only snapshot/backup/clone/import/export and no share inclusion, nested BW and cleanup. Decide whether Shares is sufficiently isolated and what is optional. |
| P0e | Freeze path mapping, layout contract, supported direction matrix, recovery design and actual test scope; record acceptance gaps. |
| P1 | Central path catalog, layout identity and fresh-install layout v2 (without Shares); update security and product docs and install/uninstall/Doctor paths. |
| P2 | Reviewed v1 -> v2 filesystem migration integrated with existing schema/native transaction, negative and crash/resume tests. |
| P3 | Reviewed v2 -> v1 downgrade handoff; exact released binary roundtrip; retained data and unsupported features checks. |
| P4 | Host Shares infrastructure, root-owned mount lifecycle and minimum native permissions, with no new public share API/table. Only after P0 security decision. |
| P5 | Integrated upgrade/downgrade, migration failure, lifecycle, backup/clone/restore, nested and installed-native acceptance; preserve unaffected resources. |
| P6 | Whole-PR audit, docs (English/Chinese as appropriate), CI impact and exact-head acceptance; no release/merge without separate authorization. |

Initial P0 status (superseded by the follow-up below): baseline census and source review completed; earlier native PoC
evidence consolidated; candidate layout and transition design recorded.
Open blockers: old reader/receipt handoff, exact path inventory completeness,
source filesystem/mount boundaries, Project-level authority, physical boot
and lifecycle/backup acceptance. No P0 signoff yet. No live L0 modification,
no production path migration, no new CLI/MCP/schema, no version bump. The
existing nested lab and source checkout are retained; newly created native
fixtures are not implied by this documentation commit.


## P0 follow-up investigation and design decision (2026-12-12 PT)

This section supersedes the initial candidate status above. Scope remains
research and a bounded native prototype, not production implementation.
PR #293 research base 6c8c1ce1c1c2ae45d31b88dc9e052ee2dde848fb.
The initial documentation head 37a8965b01986951531e746bb265b1a962ca2fe6
had four successful original workflow runs: 49073106085, 49073106112,
49073106071 and 49073106079. Those results belong to that head only.

### P0a — source inventory and layout contract inputs

Reused pr287-p4b-native-fresh9 (outer Box UUID
9fd4d0c0-0da4-4cb8-9d1d-55d3f091239c). The inner installed controller is
actually v1.4.0, schema 8 (47f383dc0ad5bd5759fca607fd9d19a06ab4d146);
the outer controller was v1.6.0 and the inner Incus client/server are 7.7.
Do not conflate the installed inner build with the source checkout or the
published v1.6.0 binary downloaded for the legacy reader test.

- Original 4f64b8f73c2a05bc0281a963fc05f935, exit 0: inventory of
  path literals, systemd settings and existing native test fixtures.
- Original 364612a3e8177730344bdd876cdc8cac, exit 0: 420 tracked
  production Go/Python/shell inputs scanned (Go tests excluded), exact
  released source fetched and compared to research base. No differences
  in internal, cmd, scripts, install.sh or uninstall.sh between those
  two commits. The initial broader occurrence count included tests.
- Original 5cd3236d8e80f88aa1c0cb2d68c83702, exit 0: verified old
  reader source, private mount namespace capability, and generated
  standalone installer behavior.

Audit categories: cmd CLI defaults and fixed maintenance identities;
install plan/manifest/ownership and account HOME; root journal,
Guard and lifecycle sockets; forward receipts and recovery gate;
native historical migration and retirement; DB-derived stage/lock/archive;
Artifact delivery ownership and mount-identity verifier; source Python
wrappers and generated release artifacts; systemd service/drop-in
ExecStart, ReadWritePaths, ProtectHome and boot ordering. Maintain the
literal-to-logical registry as a checked implementation artifact in P1,
including tests/fixtures and generated packages. Do not replace historical
paths in a way that makes the old reader unable to recognize old state.

The existing install generator embeds the complete authoritative Python
core into the shipped standalone shell wrapper. Therefore the path
catalog must be available without a source checkout, network access or
extra installed runtime file. Decision for P1: one checked-in versioned
catalog, generate checked-in Go and Python definitions from it, and embed
or inline the Python definitions into each standalone release wrapper.
Check deterministic parity and wrapper generation in CI. No runtime
path override or new operator flag for arbitrary paths.

The destination mapping in P0.1 is the implementation baseline. Keep
runtime sockets and locks in /run, binary and systemd in their standard
locations, Incus state and storage untouched. Legacy conditional and
historical roots remain in the migration catalog, not necessarily
created by fresh layout-v2 install. The top-level directory is root-owned
and non-writable by the service (candidate 0711); state, home and delivery
are separate service-owned private subtrees; scoped, upgrade and
maintenance are root-owned private subtrees. Shares are not enabled in P1.
Final mode and SELinux/AppArmor/systemd behavior require installed tests.

### P0b — reversible migration prototype and exact legacy-reader proof

Original 4849569fa5db0e2ffec39732836ecd66, exit 0:
verified the published v1.6.0 amd64 binary SHA-256
b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8;
build-info confirmed schema 9 and exact commit. Source inspection showed
forwardFiles includes the *absolute root path* in its witness along with
device/inode/UID/GID/mode and contents. It also excludes certain mutable
SQLite companions and manifest. Merely renaming a directory changes
that old witness even when its data/inode remain identical. Keep exact
legacy digest for v1 readers, and add a versioned route witness over
logical roots plus explicit old/new path and identity mapping. Never
silently regenerate the approved cold witness from a changed source.

Original c4e49450ce06d93376db0aaabc561e5e, guest exit 0:
temporary synthetic migration fixture used no-replace rename,
parent fsync, durable per-step intent, observed original device/inode
and restart reconciliation. Tested 5 steps in each direction, process
exit after intent and after effect but before completion record (20
cuts). All resumed, with original state/delivery/root-journal identities,
sealed stage inode and SQLite integrity and row preserved. Occupied
destination and ambiguous source/destination refused. This is a
same-filesystem process-cut model, not power-loss, concurrent hostile
filesystem, real installed migration or cross-device proof.
Retained script: /tmp/pr293-layout-probe.YWINSu/probe.py in that lab.

The same original ran the *actual verified v1.6.0* upgrade-status inside
a private mount namespace with only synthetic /var/lib paths. An invalid
fence at the proposed v2 path alone produced IDLE; when the invalid
fence was present at the old fixed path the old binary refused with
UPGRADE_ORIGINAL_UNVERIFIED. This is a negative legacy discovery test,
not a valid released-binary downgrade activation. The current real
controller files and services were not altered.

Decision: source coordinator retains the old fixed fence, candidate
and handoff protocol for the compatibility window. Reuse the existing
stable /run maintenance and forward locks, with a root-owned durable
transition anchor outside the replaced common root, readable on reboot
by the candidate coordinator. That anchor and legacy fences are
temporary exceptions to the unified persistent-root rule; do not make
symlinks or leave two independently authoritative journals. Publish
intent before effect, identify the original inode after interruption,
and explicitly account for each legacy path. Design the old/new
forwardFiles witness conversion and legacy-compatible COMPLETE handoff
before writing product migration code. A legacy binary may start only
after its expected tree, account HOME, manifest, unit and schema are
reconstructed and independently verified. Exact v1.6.0 -> v2 -> v1.6.0
installed roundtrip is mandatory in P2/P3; older direct routes require
separate source/release evidence. Cross-device or unknown tree/mount
routes are refused until explicitly supported; no blind copy of
inode-bound stages or silent reset.

### P0c — actual confined-native authority and remaining security gates

Original eb6ced79fbfbb7fe3b5181360c323fdd, exit 0: confirmed
the existing service identity sees only its own per-user Project,
and the previous native fixture is still isolated.

Original 3d228ad34bf0a234f4e67c68a2328f37, exit 0:
created a new synthetic nonroot user bwsharep0, UID 1002, member of
incus only, and its own native user-1002 Project in the independent
inner Incus. Restricted policy was configured by the lab administrator
only for the synthetic view prefix. Two test Boxes and synthetic A/B
files were used. Default per-Box views were isolated. The confined
account could not change Project policy (Certificate is restricted),
mount an outside-prefix path, mount a symlink resolving outside the
prefix, or inspect the other Project. It *could* attach another view
within its own Project and read its synthetic marker.

Conclusion: allow + exact view-only prefix confines this account at
the Project level, not the Box level. A compromised controller
would have native access to all published views in that prefix. This
is not an isolation boundary against the already authorized same-Project
management actor. It is not acceptable to permit the whole common root,
the writable input subtree, HOME, state, delivery or foreign Projects.
Never imply per-Box authorization from the Project path allowlist.
Root-only lifecycle must bind the view to existing owned UUID, remove
stale native sources before reuse and verify the device and mount witness.
Ordinary guest default isolation and same-Project management authority
are distinct promises.

The candidate remains opt-in, not a default permission widening.
An operator-facing name entry may be a root-managed alias of the
UUID input; name alone is never authority. Prefer stable UUID entries,
with a separately controlled view prefix; on deletion remove the
binding and retain operator data without traversing external mounts.
Shares are ordinary operator-published data, not Artifact storage,
and cannot be assumed to contain only inert regular files. Mount RO,
nodev and nosuid are not a general prohibition of live Unix socket IPC.
Require explicit source topology and special-file threat analysis,
no reverse mount propagation, actual nested UID/GID behavior and
validated read-only publication (not a live bind-then-remount).
No broad raw-device/host-file API or privilege fallback is permitted.
P4 is gated until these residual security questions have concrete
answers; if native bind cannot meet the product boundary, constrain
the feature or leave it disabled. P1-P3 do not need this policy change.

### P0d — native resource lifecycle and remaining acceptance

Original 25c3bdc57604f99db47189f1b6620620, guest exit 1: the
synthetic Box read an ordinary shared file as root and nobody, denied
the mode-0600 file to nobody, and denied root write to the shared path.
The snapshot attempt was refused because the research Project had not
enabled snapshots. Exact synthetic instance UUID
6bcc2a44-88c9-4f65-865b-19f24ec315f2 was retained; only that test
Project was given snapshot/backup permissions for the continuation.
The continuation a3d5a8b0891b3d5f5a93df9c86c327d0 completed with guest exit 0 and the full
P0D_PROBE_COMPLETE marker. Observed output (synthetic fixture only):

```text
p0-share-life,STOPPED
SNAPSHOT_CONFIG_SHARE_PRESENT True
backup/container/rootfs/root/p0-root-only.txt
BACKUP_SHARE_DATA_ABSENT
Instance published with fingerprint: e633b2d0d6338cce072593b26bceacdaa131be24beff6b790b480f12df14c51d
Creating p0-share-life-clone
{}
ROOT_ONLY_P0_SENTINEL
IMAGE_CLONE_NO_SHARE
NATIVE_START_WITH_EMPTY_VIEW
SHARE_ONLY_P0_SENTINEL
Creating p0-share-life
SAME_NAME_NEW_UUID_NO_SHARE
HOST_DATA_RETAINED
P0D_PROBE_COMPLETE


The instance you are starting doesn't have any network attached to it.
  To create a new network, use: incus network create
  To attach a network to an instance, use: incus network attach


The instance you are starting doesn't have any network attached to it.
  To create a new network, use: incus network create
  To attach a network to an instance, use: incus network attach
```

Native lifecycle proof is scoped to this nested Incus fixture. It is not
physical Host reboot or installed BW feature acceptance.

The native snapshot/backup configuration may retain device metadata even
when root data does not include the share. BW must independently verify
disk-only restore, root projection, backup/import, rebuild and clone
do not inherit an unauthorized share or publish its bytes. No raw native
copy/import of old configuration. Check actual native power/autostart
ordering and mount witness, not just directory existence. A host reboot
must not silently turn the view into a writable underlying directory.
Physical reboot, nested L2, supported storage driver and full installed
BW lifecycle acceptance remain explicitly gated; no physical host was
rebooted or modified in P0. Test fixtures in the inner lab remain
available for original-bound follow-up (including user-1002 and its two
synthetic Boxes); do not modify the existing production Project.

### P0e — freeze design baseline and implementation authorization boundary

| Area | Decision |
| --- | --- |
| Layout identity | Explicit independent Layout v1/v2, separate from DB schema and native evolution; marker plus observed tree, not marker alone. |
| Common root | Root-owned /var/lib/boxweave; sibling private state/home/delivery and protected scoped/upgrade/maintenance/retired; shares reserved. |
| Migration | Reviewed, durable, same-filesystem first; preserve IDs, stages, journals, retained data and original fences, reject conflicting or unverified state. |
| Downgrade | New coordinator reconstructs exact old layout before legacy handoff. Initially refuse if active/nonempty Shares cannot be safely retained; never drop operator data. |
| Shares | No MCP tool, public BW CLI, watcher, guest agent or new share table. Optional native infrastructure only after the security gate; use existing UUID ownership. |
| Boot/recovery | Verify exact mount and policy before permitting power/attachment; unresolved effects fail closed and remain recoverable. No global clearing of UNKNOWN. |
| Release acceptance | Actual published v1.6.0 roundtrip, installed-native fault matrix, all affected lifecycle and docs/CI gates before merge or release. |

Sequencing: P1 layout catalog and fresh-install changes may proceed
without changing native disk authority. P2/P3 integrate the reviewed
bidirectional migration and legacy handoff; P4 gated Shares research
and implementation; P5 installed-native/physical/nested acceptance;
P6 whole-PR review. Do not collapse research, synthetic proof and
product acceptance into a single PASS.

Status: P0a source inventory and P0b synthetic/legacy-reader research
complete at their defined research scope; P0c authority findings
recorded, but special-file, race and nested enforcement gates open;
P0d native lifecycle prototype completed at its observed scope;
P0e layout design baseline frozen for P1, Shares decision conditional.
Overall P0 research delivered in stages; not an unconditional
P0c/P0d security signoff. No product code, SQLite schema, public API,
version bump or physical Host mutation in this change.


#### P0c follow-up — positive socket transport evidence

Original 32921897fd26506491c7a7e0982bfc01, guest exit 0, was
admitted only after the lifecycle original settled. An independently
created harmless Unix-domain echo fixture was reachable from the
guest through its read-only view; guest sent the synthetic marker
successfully. The socket was closed and removed by the probe. No real
host service or credential was involved.

This turns the special-file concern into a demonstrated boundary:
read-only bind mounts are not regular-file-only export and do not
block Unix-domain IPC. Do not claim otherwise or rely on mount flags
or a one-time scan to exclude future live sockets. P4 must explicitly
select an enforceable supported content/authority contract (or a
different transport). A trusted operator granting a directory is
not, by itself, proof that general Host IPC is blocked. Keep native
disk permissions unchanged until that decision and native acceptance.
This does not block P1-P3 layout-only work.

P0d's completed original additionally proved native start with an
empty underlying directory after the view was unmounted; a directory
existence check is insufficient. Snapshot device metadata was retained,
while the tested root-only backup data and image-based clone excluded
the share marker. These are distinct from an installed BW restore or
import proof.


### Recursive Shares follow-up — live child mounts

The retained fresh L1 at `663f3af4` has an actual ordinary bind mount under its exact generation input `test`. L1 reads `helloworld`; L2 sees an empty `/mnt/shares/test` (original outer operation `a1912fec3ee9517e5e4f88bf62b25612`). This is a consequence of the current nonrecursive private projection, not an image, install or UID failure.

The owner now requires recursive and dynamic child publication. Linux recursive cloning includes existing child mounts, not future mount events. Incus 7.7 rejects the native recursive+readonly pair, and a readonly parent does not constrain a new writable child. Do not simply propagate the writable input or expose a writable intermediate. The detached recursive readonly clone primitive and isolated native probe are the first code step. The deployed nonrecursive contract is unchanged pending a complete recursive publication/lifecycle design. A safe live solution requires controlled one-way publication (including removal, nested child checks and crash/boot handling), either an explicit Host publication workflow or a separately designed mount-event reconciler. The prior no-watcher preference is a constraint to revisit if arbitrary ordinary bind mounts must become visible automatically. The existing active-Shares Forward gate also needs an exact continuity/migration route; do not skip it or replace the running binary manually. No L1 upgrade or L2 file-content PASS is claimed by this source step.


### Fresh dynamic Shares candidate

The next fresh-install experiment uses an independent shared Host publication root and Incus recursive/rslave attachment. The native readonly flag is false because Incus rejects recursive+readonly; each root and child mount is cloned detached and made readonly/nosuid/nodev before attachment. The writable input is never in the published peer group. The existing Root lifecycle service observes mountinfo changes, independently checks registered generation lineage and mirrors fixed directory child mounts parent-first. Withdrawal is deepest-first and never lazy; only the exact observed source match or the current service's recorded mount identity authorizes removing a child. No public path API, extra daemon, or active-view upgrade bypass is added. This is a fresh-only development candidate: service-restart handling of stale children, durable reconciliation receipts, file mounts, complex concurrent topology, and physical boot acceptance remain open. The observer uses a one-second bounded polling interval; this revises the earlier no-watcher preference for the requested ordinary live bind-mount workflow. The old active-view Forward refusal is intentionally preserved. Actual installed acceptance must prove dynamic content and recursive write refusal; source alone is not acceptance.


### Revised remaining delivery order (after installed dynamic Shares PASS)

Baseline `556cf3e`, retained `pr293-recursive-fresh-lab` / `pr293-recursive-child`, Incus 7.7. Fresh installation, default Shares, live ordinary directory bind, L2 read of helloworld and root/child EROFS passed (PR evidence comment 7685917453). Use this implementation and environment, not a new mechanism. The earlier P4.1–P4.9 table is historical; the revised order supersedes it. P1/P2 accepted and P3 cancelled remain unchanged.

The current stage disposition is maintained once at [Current delivery status](#current-delivery-status); the evidence below records how it was reached.

P4.1 source adds regular-file mount entries using pinned O_PATH descriptors and no-symlink/beneath resolution, rejecting type mismatches and special-file mountpoints. Directory and file trees retain the same detached readonly publication and exact generation contract. Native reconciler test uses only disposable temporary mounts; installed file-mount acceptance is distinct. Do not manually replace the running controller to skip the existing active-view Forward check.


### P4.1 acceptance — completed

- Existing successful L1 `pr293-recursive-fresh-lab` / `de771cf7-0569-4948-80f0-32c619059a30`, L2 `pr293-recursive-child` / `c5e82109-7c25-4e28-8fbb-0630221bad0c`, installed `556cf3e`: installed directory check `486e569f934ac611a77439644063f283` exit 0, multiple directories, nested bind, live edit, readonly, withdraw/rebind PASS; original marker unchanged. Single-file check explicitly NOT_RUN on that build.
- Source `e7de283`, formatted candidate `3987386`: native mount reconciliation and entry-kind tests `580d82c3cd77ff41a630ad16e6e257ed` exit 0. Exact candidate build and focused regression `6dcccf6dbbd50fb7c6419f3167deb765` exit 0; Go hostshares native fixtures and selected install tests passed; native/cmd packages compiled with no matching selected tests; 10 Python observer/marker tests passed. Binary SHA-256 `90361d5154c58cadcfa45efc29dc18e02d41eca97f8a08a8cc769af901a8ec8b`.
- To preserve the retained successful labs and the active-view Forward refusal, fresh independent L1 `pr293-p41-file-fresh-lab` / `96ac55c8-e0fc-4e2a-9935-22e4fba90f00` used Incus 7.7 and dir storage. Reviewed fresh install plan `e54b2df1e0dc324ac1efdc15caf0f409`, apply `6bae780fba4f127157229ef93cec4dc3` exit 0. Installed binary `3987386`, version `1.6.4-dev.pr293shares`. Authenticated BW Create `ce1938aa780c94b92360066917f48e8c`, readiness `5cba0210d0abd99e0cbeb9abf12910be`, outer original `52f69d9e7a7f552b41bf721cae501320` exit 0, temporary credential revoked. Retained L2 `pr293-p41-file-child` / `7c2b80b2-b572-49e2-8114-20c07896c632`.
- Installed regular-file acceptance `1114f318fb1fa6e6dd91da0cd95c59a4` exit 0: single-file bind, live edit, readonly, withdrawal, rebind, source retained all PASS. No direct native-device change or L2 restart. Reusable installed checks are `scripts/host_shares_directory_check.py` and `scripts/host_shares_file_check.py`; synthetic files removed on success. No existing lab upgraded or deleted.

P4.1 accepted at this defined scope. Stacked mounts remain unsupported, special-file mountpoints rejected; concurrency, per-generation fault isolation, durable mount identity and recovery, full lifecycle and active-view upgrade remain P4.2–P4.9. No full CI or release signoff is claimed. P4.2 is next.


### P4.2 — incremental synchronization and lifecycle coordination

Keep the P4.1 publication mechanism and fixtures. The original watcher treated any mountinfo change as global work and stopped at the first generation failure; its namespace flock could also contend with the Root lifecycle handler. Replace that scheduling with per-generation fixed input/view fingerprints, dirty-only reconciliation, bounded rotating batches (8 generations or a 150 ms between-generation budget), and a 30 s full lineage inventory audit. No new daemon. Full registered ownership/receipt comparison remains mandatory before each dispatch batch; global authority failure is not ignored. Per-generation mount failures retain their in-memory identity and retry independently. The existing Root service serializes its lifecycle handlers against watcher batches, with nonblocking watcher admission and the existing Forward request and retirement/drain fences. The cross-process Shares root flock remains intact. A single kernel syscall is not subject to the between-generation budget. Persistent identity, stale children after restart and active-view upgrades are still later work. Post-attach verification pins the newly attached entry, then checks complete source and published inventories at batch end; ancestor removal selection no longer compares every pair of mounts.

P4.2 also caches unchanged raw mountinfo, applies bounded per-generation exponential retry (1–16 s) for unchanged failed topology, and immediately reschedules new topology. No retry changes an original durable operation or its approval. The service gate defers busy work without inventory reads or mount dispatch, and fences refuse it. Tests exercise both cases and recovery.


### P4.2 acceptance — completed

- Source delivery `5b104a5`, `98c5803`, `0fa2f8a`, formatted candidate `8ae3f72`: dirty generation fingerprints, cached raw mountinfo, bounded rotating batches, independent retry/backoff, complete inventory authorization, and lifecycle/maintenance coordination. Exact candidate build and regression original `05ac2df3f65eea2f92fd818b30800cd8` exit 0, SHA-256 `07ac01ac7d1da0b0b74859b65cf99587f7307951d577bbf10e997e93c7a4fb33`. All applicable hostshares native fixtures, selected install tests and 10 Python observer/marker tests passed. Native two-generation fault isolation and scheduling evidence `d98f7122e15e23ec531f867229d405f0` and `51e9e3a488c03ad338341f22c83b8230` exit 0; unrelated mount change caused no inventory or reconciliation work, 25-generation bounded fairness passed, persistent failure backs off, topology changes reset retry, busy/fenced admission dispatches nothing. P4.1 native regression passed. The historical manual native pilot is not rerun.
- Retained independent L1 `pr293-p42-multibox-fresh-lab` / `26b2f035-d58e-41b9-b699-9dc712b22505`, Incus 7.7 dir storage, installed BW `1.6.5-dev.pr293shares` exact `8ae3f72`. Outer create `237b991deba7b9831bbe4f6f4c5f3dfc`, reviewed fresh plan `d9dcbd59429f4efd9dca6204baffc9f7`, apply `f04a70d2444484183dcd190df255ba5a` exit 0. Both children created through authenticated BW, not native device edits: `pr293-p42-a` / `135c0cdd-bd88-4322-847f-22a96de98f56` Create `153c6f4b9dedec6bd2b8b5d934b0ed95`, Ready `b011195ebef28b1b21f3b074970b16e4`; `pr293-p42-b` / `d23e277f-2386-410d-a682-a27ab4217d67` Create `22f338540d245bedce2fb6db4aa11e2f`, Ready `04ae351aa6fb790a4b868ebb124087bc`. Outer create acceptance `a6a12d24bda4d67112249a87de2c1f62` exit 0; temporary credential revoked.
- Installed multibox probe `c83938df17ce1392584470d323c14153` exit 0: A's intentionally unsupported stacked input was deferred, B published independently, A recovered when the stack was removed, distinct content/readonly protection/live edit/withdraw/rebind/source retention PASS. Both guests remained running, no direct device or policy changes, synthetic test files cleaned. Reusable scripts `scripts/host_shares_multibox_create.py` and `scripts/host_shares_multibox_check.py` delivered at `a0b5e30`, script hashes `2ea73fe8b266e8d7f4849635539a55b6c037e1d88d50c3645328aa773ba8bf8a` and `b58dfe093b7f8982f9a9adec0726d91ad5f0648cbd4a9aa1760844bf551e79aa`. All earlier labs retained.

P4.2 accepted at defined scheduler/native/installed two-generation scope. Lifecycle admission coordination was tested at source, not a full concurrent Create/Delete installed stress matrix; full lifecycle belongs to P4.5. No throughput or CPU benchmark is claimed. The between-generation budget is not a syscall timeout. Durable identity and restart recovery remain P4.4; maintenance/upgrade remains P4.6–P4.7. Next P4.3. No full CI or release signoff claimed.


### P4.3–P4.5 ordered delivery — security, durable child recovery, active Forward

The owner moved upgrade ahead of remaining lifecycle/data/retirement work. P4.1/P4.2 remain accepted. Current candidate `f86790b` (1.6.6-dev.pr293shares) preserves the successful readonly publication mechanism. No new daemon, public tool, arbitrary path or policy broadening. Source changes were staged on a temporary branch because the GitHub batch tree endpoint returned HTTP 422 for the independently verified base tree; normal contents commits retained the work.

**P4.3:** `bf726a5` and peer-group tests verify nonzero distinct shared group IDs, absence of an upstream master, and exactly one peer in the local Host mount namespace for each published root/child. Expected slave mounts remain supported. Negative tests cover writable descendants, duplicate groups, external and sibling peers, incoming propagation and invalid group. Existing fixed-generation, no-symlink and device/path conflict checks retained. Baseline `dfc61034f2491c626360c97e8942cae3` observed both root groups distinct, guest ro/nosuid/nodev shared/slave, lifecycle in Host mount namespace. P4.3 native original `ffb36b29cc1331a85bd5f48c60dcf3ca` passed; exact new binary native tests and installed Forward postcheck also passed. The same-Project management actor has access to authorized published views; trusted Host publication is not an IPC filter. No claim to defend against a hostile Host root.

**P4.4:** root-owned private `shares/records/<generation>.json` stores boot-scoped, nonreusable statx mount identities for child intents. Atomic file sync/rename/directory sync occurs before attaching a detached readonly child. Exact absence resolves old intent; mismatched identities refuse withdrawal; matching legacy source/view can be adopted. Normal Root service startup reconciles registered mounted roots, never reconstructs a missing root beneath active Incus. Forward startup remains observation-only while fenced. Degraded network boot refuses active views it cannot verify, rather than allowing an empty writable mountpoint. Old kernels without STATX_MNT_ID_UNIQUE retain ordinary root-file sharing but cannot create new durable child mounts. Test original `9e1ee65593883a91d885790ecbabe029` exposed EINVAL for O_PATH+O_NONBLOCK; corrected in `a54e557`. Actual native regression `ca48dc00d15cb32db542577c585acbe6` exit 0: lost volatile identity, exact stale removal, wrong identity refusal, intent without effect, P4.1/P4.2 regression. Root attachment/group transition interrupted between native steps and cold Host boot remain open. Ordinary operator bind mounts are not automatically persisted across Host reboot; only configured Host mounts can be restored by BW from the observed input topology.

**P4.5 active same-layout Forward:** exact registered source/root/child topology is independently observed twice, checked against source and published IDs/readonly groups, incorporated into native persistent/runtime witnesses; pending topology refuses upgrade. No guest file contents included. Existing active downgrade refusal kept. Native tests `b81224aba872aec3ddb038f98af5563f` exit 0. Exact candidate build and focused regression `16bfbe25cae7425368d0c046f497e095` exit 0, SHA-256 `bcc65ecb74092f9e9724482b7fdf853b0809d38357cc6323829114f30cb25c27`. New active-view witness prep script `scripts/host_shares_upgrade_check.py` at `05575c4`, verified script hash `8fff675f50ae96e14e74b0e3687afafcc0ed41bacca9ec446636433c3de8fbb8`.

- Reused successful P4.2 L1 `pr293-p42-multibox-fresh-lab` (26b2f035-d58e-41b9-b699-9dc712b22505); both original L2s remained running. Active marker prep `1b96c74353c8ef6bf150aec32fd6f9c4` exit 0; L2 PIDs 5470 and 5868, root mounts 18521 and 18530, child mount 19328. Exact plan `0c1a7d75d39a2669170789619e800dbf` exit 0, two owned Boxes, zero pending originals, no blockers. Reviewed install.sh upgrade apply `e1085db2efc8db0a14e20f2cf2af9d34` exit 0, COMPLETE, exact ledger/files and identical native before/after. Independent installed check `23ae02bb84c39ce40af11ba00bec0344` exit 0: same guest PID, same mount ID, independent content, readonly all PASS. No manual replacement of running binary, no new L1, no device or policy edits.
- Installed P4.4 lifecycle restart probe `4c5cfc9aa1d35c6786ed66ee17efc758` exit 0: durable child record, stop lifecycle, source unmount while stale view visible, restart/reconcile stale withdrawal, ordinary rebind, original two guest PIDs and source data retained PASS. Synthetic fixtures retained for further acceptance. Earlier labs untouched.

P4.3 accepted at this scope. P4.4 service/child recovery and P4.5 active Forward are installed PASS; do not claim complete P4.4 cold boot or P4.5 historical default capability migration. The v1.6.0 layout migration already accepted in P2 does not yet enable default Shares: schema-1 original preparation remains immutable, and the reviewed migration needs a separate authorized durable exact policy transition plus endpoint/witness handling. Do not simply edit the original preimage or set the live Project manually. No full CI/release signoff.


### P4.4 final nested boot and atomic root acceptance

- Original L1 cold boot preflight `5b06659f7bc2231943ea20d0b3ec3d61` exit 0 confirmed both original L2s boot.autostart=true, root and active child readonly. L1 restart `a8e612655f6ce2a5428f40c7a8fee430` and ready `e39051e80898ccc7120e1dbd16d3c4a8` succeeded. Initial postcheck `183b96ba1a44e61b91cf71545a8ac661` exit 2 because /tmp source checkout was cleaned on boot; four services were active and boot ID changed. Independent read-only postcheck `ae309feae77ffb2a893369ed9afc51ad` exit 0: both L2 UUIDs and ordinary persistent input markers retained, both guest mounts ro/nosuid/nodev shared/slave. The test /tmp source and nonpersistent bind mount did not survive the OS temporary-directory cleanup. This is not evidence of BW deleting persistent operator data or automatic restoration of arbitrary Host mounts.
- Native probe `55f0713edc7b8e5d2ac7a2feabb70614` exit 0 proved the shared group can be finalized while the readonly tree is detached and verified immediately after one MoveMount, including lost-acknowledgement observation. Product `722472d` now performs this single visible effect rather than attaching then converting propagation. Exact candidate `6258da1` (1.6.7-dev.pr293shares), build + all applicable hostshares native/selected install tests `76b7e072a36a55b8e5cd85d4264349fe` exit 0, SHA-256 `7bbbec097a2afa9ab0c66182ea204786459a334afb42ebd80b07d1277c774af5`.
- Same retained multibox L1, second reviewed Forward plan `b49e4fc11fd7552b8c32d5bd3ae30344`, apply `cf9ab50002e8d549d1c336be47cf36f6` exit 0 COMPLETE with identical native before/after and preserved ledger/files. Exact final candidate L1 restart `210ebce265745d4c3fab8ba64f652f84`, ready `9a3d144e0e879a6dbde016f9765710c9`, postflight `9a649930fd18ca2d10e7667aa697b976` exit 0 FINAL_COLD_BOOT_PASS: boot epoch changed, all four services active, both exact L2 generations auto-started, persistent markers read, readonly shared/slave guest mount flags and full registered view shape PASS. Source checkout retained under /root/pr293-p44-final-source, rather than /tmp. No physical outer Host restart, no claim about independently configured persistent external mounts or hostile root. Full Box lifecycle and installed interruption stress are later phases.

P4.3 and P4.4 accepted at defined native/installed nested scope. P4.5 same-layout active Shares Forward accepted (two successful normal upgrades, no replacement of running binary). **Remaining P4.5 historical route:** design and implement an original-bound schema-1 managed-to-fixed-view default policy transition inside exact v1.6.0 Layout Forward, including immutable preimage preservation, source/target witnesses and interruption handling; exercise real v1.6.0 upgrade preserving old Boxes and create a new default-share Box after upgrade. P2 layout-only evidence does not satisfy that requirement. No new downgrade support, no manual Project changes, no separate PR. All code and this evidence remain on PR #293. P4.6 not started.


### P4.5b historical default Shares — source delivery

Implement the exact published v1.6.0 Layout 1 Forward route, not a standalone enable workflow and not a rewrite of the immutable schema-1 retirement preimage. The review now includes the original preparation digest, complete source and target Project digests, and the fixed readonly-generation contract. Only restricted disk policy and its fixed published-view prefix change; all unrelated policy preferences stay exactly unchanged. Existing instances and their original Create receipts are not changed. In the original MIGRATING phase after the fixed layout move, the coordinator verifies a trusted empty (or interrupted empty) namespace, verifies both directions of owned lineage, and uses the existing exact ETag-bound native transaction. Source/either/target endpoint observations are phase-bound; the complete native witness projects only the reviewed policy/ETag to its exact target. No old Box is retroactively enrolled. A separate root-owned supplemental review at `shares/default-policy-v1.json` records the verified historical transition before ACTIVATING; the original preimage's serialized bytes are unchanged. Future startup/Create/repair/Forward require the recorded policy and observe the effective endpoint. Old layout receipts with no extension remain readable and retain their original managed-only scope. The exact target supplement is not a general opt-in marker or permission to adopt unrelated Project drift.

- Pure policy/phase/immutable original tests `c556a92e3c73a648804e695e55494d4b` exit 0. Integrated focused layout/Project/receipt/sequence tests and native hostshares regression `933fc30bcee511a2ca0bda8edf6409e8` exit 0, including all seven original move-prefix interruption tests. Exact candidate `eb67524` (1.6.8-dev.pr293shares) build and focused install/hostshares regression `25ad266653fa730825d9bd561e1ebe33` exit 0; SHA-256 `78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d`.
- Read-only inventory of retained historical candidates: `pr293-layout-v1-migration-lab` original `f813876aa94e43baafda3b7a9dea0e09` is already Layout 2; `pr293-layout-interrupt-lab` original `580149a0326bbefab4362eeaf9812bd3` is already Layout 2; `pr293-layout-v1-upgrade-lab` original `228a26a49b49ed0d778c76075a374fe0` has no installed BW, and follow-up `18a2565e5d7086fb0d531c9b4b8e6a00` identifies Incus 6.0.0. None qualifies as an exact running released v1.6.0 source fixture. No existing installation was modified, no standalone live opt-in retried, and no actual historical Project policy update or installation acceptance is claimed in this delivery.

Remaining P4.5b installed acceptance: an independent exact released v1.6.0/Incus 7.7 lab, existing owned generation and persistent data witness, reviewed normal layout Forward, compare original SQLite/Box UUID and power, then create a new Box through BW and check ordinary plus readonly bind-mount sharing. Also exercise actual interruption/resume around supplemental policy migration, not just the original layout moves. P4.5b source implementation is delivered; full P4.5 remains unaccepted until applicable installed evidence. P4.6 not started.


### P4.5 final acceptance — completed

Both new dedicated fixtures used Incus 7.7/dir and the exact published amd64 v1.6.0 build `7c9efce6` (SHA-256 `b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8`), and exact target `eb67524` (1.6.8-dev.pr293shares, SHA-256 `78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d`). Existing successful labs remained untouched. All acceptance originals cited as PASS have actual guest exit 0. The historical source-delivery checkpoint above is superseded by these installed results.

- Normal historical Forward: L1 `pr293-p45-historical-fresh-lab` / `42045294-bed4-4d1b-9b40-fea6ac4081bb`, exact released install `ce1c8805dc66910c5a2acc5ea39030fc`, populated fixture `2148609bd41ef5f8dadce2442c9e4017` with running old Box `80b03bfd-84c1-4e86-958f-2323b4818ecd` PID 5480. Original Create/Ready/Exec `08b7e1e6b09edca9ddc4aa4eab629c98`, `6dddf99a1d4a16b6551816912e39a8af`, `d3387a47e17a98119bed88c011829b03`. Initial read-only wrapper plan `a6059b1f995474ad262d2bcfb7dd19c2` exit 1 revealed missing Python schema support for shares_default; fixed in `44189239`, preserving strict exact field and digest validation and old receipt support. New normal plan `a2afd7359f901ebbb954dd16dc7f16c3` exit 0. Reviewed apply `961589fae32611d4915673448839d5b2` COMPLETE step 7, identical normalized native before/after, verified installed identity and Doctor, original ledger/file witness. Independent installed postflight `85b33bcb5af49d06f3d6c3c77628073c` exit 0: old native UUID/PID/devices and persistent marker unchanged, original scoped file bytes/inodes and SQLite inode unchanged, new Box `229879a8-3e5f-4476-baa3-d080f8d6d9f3` created via BW (`05123dbe61cdb7d54b8fa0e369202a29`, Ready `30e24b1ccd12a43e8337063bd79c2d95`), automatic ordinary file and live readonly bind-mount sharing PASS. Both task-local leases revoked. No retroactive old Box device addition.
- Actual policy-migration interruption/resume: second independent L1 `pr293-p45-interrupt-fresh-lab` / `b5f97b76-b0a9-4d13-bfce-8ef127ee8342`, exact released install `6fbabffdf1ec4b68fa3b927ac788176d`, fixture `dcc7058c71d83f1cd0599cac26ef01af` with old running Box `4e7969f1-fd79-423e-90c9-820ff97a54b3` PID 5473. Actual coordinator interruption `db504ba1f15d09633007bd7b44432109` exit 0 reported REAL_POLICY_MIGRATION_CUT MIGRATING 7 and P45_POLICY_INTERRUPTION_RESUME_PASS. The exact original coordinator was stopped and killed after target policy and supplemental review were observed, before ACTIVATING. No native Project or receipt edits by probe. Wrong review refused without changing original, staged candidate or supplemental proof; exact original wrapper resume completed, old PID/device identity retained, supplement digest unchanged, original fence/candidate finalized. Independent installed postflight `2c808acc58f45f87266ec4c986bb6d7e` exit 0: original inode/content and old guest data/identity retained, new Box `12894e6d-4981-4fd5-8835-9be04b090372` created through BW (`41fcea8bc00246f21f99ef05d2ade16f`, Ready `420d7a070b1a06f7d99b4cf62e5a09ef`); ordinary files, readonly bind sharing and historical continuity PASS, both task-local leases revoked. This is representative installed interruption after durable supplement, not an exhaustive cut at every syscall.
- Reusable tracked probes `scripts/host_shares_historical_check.py` (SHA-256 `c5ba902b44111bd6489cd3f33847c97c470908c0789d1a3e72923b0e41f4ebb5`) and `scripts/host_shares_historical_interrupt.py` (SHA-256 `712a4a8b4cb177dfc62ddb082ce0695f992127bf854ad955cb0a84c2fe9634da`). Wrapper generation regression `f560565fe21a00d524e7b4f57ef619e7` four tests pass, exact extension positive/negative regression in `dcc7058c71d83f1cd0599cac26ef01af` one test pass. Existing P2 move-prefix recovery and P4.5 active same-layout acceptance retained; target code unchanged since exact tested binary. Both labs and fixtures retained for P4.6/P4.7. No changes to outer Host policy, no standalone opt-in or cross-layout downgrade. No full CI/release signoff claimed.

**P4.5 accepted.** No outstanding upgrade development or acceptance in the defined scope. Next P4.6 as previously agreed; no additional subdivision of P4.5.


### P4.6 final installed lifecycle acceptance

Reused the P4.5 historical-upgraded L1 `pr293-p45-historical-fresh-lab` / `42045294-bed4-4d1b-9b40-fea6ac4081bb`, Incus 7.7 dir, exact installed BW `eb67524` (1.6.8-dev.pr293shares). Both P4.5 old/new generations retained. Source inspection confirmed the fixed-generation Create preflight, power-time published mount verification and Root Delete after independent native absence proof. No new product mechanism was needed for the exercised lifecycle paths.

- Tracked probe `scripts/host_shares_lifecycle_check.py` at `2214df19`, SHA-256 `dcfae40f414f9c91bd9a29608f17d4fb5b7eb9d6f2d1de1dddb7eab9c05255c2`. Exact checkout/installed identity `3a4428f304ed79e46799288c34214529` exit 0. Full installed lifecycle `0ce585dad4f623e9ba9c0afed86b9039` exit 0: two BW-created running Boxes, directory bind and ordinary marker, stop A and change B, new input child while A stopped, start and verify both, restart A during B source withdrawal, republish B, preserve readonly, stop/delete A with live Host bind inputs, exact view absent while both original input mounts and source bytes retained, same-name Create gives empty new UUID and isolated new share. Retired A `defd5708-619a-4ce5-8874-93c18f822596`; current A `65ead0a8-f08b-4bae-a7b1-ef5b85c47274`, B `89382540-7d31-48e7-98fe-f2b998505f35`. Delete original `e4da6fc40c276f237f6a9303ad176222`, recreate `04142c8ab03139b3476c8e4c4c506003`, independent sibling sync PASS. Task-local lease revoked.
- Representative overlapping Create/Delete on another exact disposable Box via tracked `scripts/host_shares_lifecycle_concurrent.py` at `a0f37df6` (SHA-256 `cd801503bd32de8424cd3795ea471fdbd98e55dad30947fa1f47e6ac072f9fcc`). Original `3bcff39d1b123fa87fdb6276602d4de2` exit 0: delete `cd68291d19f5d7ebd4a626bef1e87c79`, parallel Create returned typed RESOURCE_BUSY/NOT_ADMITTED linked to exact pending Delete; after original settled, normal Create `a82b46903287dd2a0eaa8169707b56c9` succeeded, new UUID `250d2eb2-0261-4e39-8905-a03d8df982cc`, retired `1e306888-1c4f-40a1-a113-88ea44952cc0`. Original input and source retained, retired view absent, new input empty, existing A/B and P4.5 resources intact. SERIALIZED_BUSY is correct admission, not a requirement to force parallel mutation. Lease revoked. No manual native instance/device writes, no repeated uncertain operation. Native P4.2 scheduler and P4.4 interrupted service/root boot proof retained. All test originals and fixture records in `/root/pr293-p467-evidence`; synthetic operator source mounts retained under the old input generation, not removed by Box Delete.

P4.6 accepted at representative installed lifecycle/concurrency scope, not an exhaustive high-load schedule or every possible process cut. P4.7 follows on this same lab. No full CI/release signoff.


### P4.7 final installed data compatibility acceptance

Same retained P4.6 L1, exact installed `eb67524`, Incus 7.7 dir. Existing root-only snapshot/backup checks accept the exact verified Shares device; ordinary Volume path overlap remains refused, portable import projects rootfs without native device metadata, and the standard Create attaches only the new generation view. No product source change was necessary for the tested routes. Tracked probe `scripts/host_shares_archive_check.py` at `9a3021a`, verified final SHA-256 `a9b9ef72cd00b2a51bbb099f82ee65ba0bf0e7cc0f7dc330ee4b7e3e87a895bf`.

- Volume coexistence and portability: first original `da15838bce03a290e730583a9d2f5355` recorded VOLUME_COEXISTENCE_PORTABILITY_PASS before later test-client failure. Exact Volume `c964dab20b41a187a5cfc0dbdd6aad21`, overlapping /mnt/shares child attempt `6c594a30d2da687d824024bcf04be0bb` FAILED with unchanged native device projection, ordinary attach `327e2c1d3529dfca616d63a52320f2be`, detach `67622f0261cf0250049ed287f39c5f6f`, export Artifact `ed4b45f148bca96120b5a74118f271b1`, independent import `910b1271a1ae4ad683d25742fd5a9204`, readonly attach to B `c24f2f82c3900622f08ebd8d30d2daa2`, detach `df29b7859d78562857ec7611e8c81f6f`, original readonly reattach `132a0168a7cf3cddc6e2c6db9521dac4` and final detach `b4eda6c124f9af65bf118761e1a01902` all verified. Volume data and independent readonly Shares marker preserved. Snapshot `d4d1574179ec6ddf2e10ba15986cd7ee` also succeeded on stopped A with published child.
- First run stopped at a 15-byte test idempotency key (minimum 16), not a product Clone failure. Exact read-only observation `37006d856dc046d95cff57856481ed6a` exit 0 found no target native instance or original admission and confirmed original snapshot. Corrected test prefix and continued from independently verified settled receipts at `e64af165`. Clone original `5c011487e180e7b697e589db792fe77e`, new UUID `082aca2c-d6ed-4678-8d36-e818e762a393`, Ready/Stop verified; SNAPSHOT_CLONE_ISOLATION_PASS. Backup `d02ec7df9ac151c3ccdbf3d047ba7332` and export `5e3c66c92e649775b2079123d988c9d8` succeeded. Continuation original `ddc619bf46fafaaeba3200e3ca1462d6` then exited 1 because Python 3.12 tarfile lacks zstd support. Read-only observation `8607d380b802e6e09450e824d2d30de7` confirmed actual zstd header and configured compressor. First zstd streaming probe `5aeb18702f7f656641866ffa9c241eb8` exposed Python buffered descriptor offset; independent diagnosis `2298036bd6e5a0bdeefc9047793057d5` exit 0 proved unbuffered offset zero and zstd integrity. Fixed test-only reader, no repeated settled native effects, all task-local leases revoked.
- Final continuation `df932216a78044ec9938bc25a29b0c09` actual guest exit 0. Authenticated Artifact details matched exact stage size and SHA-256, streamed archive entries inspected without extraction: backup Artifact `5e3c66c92e649775b2079123d988c9d8` (174543627 bytes, SHA-256 `0641e8ba7c78e6a9d5c9c2c9de625d6a2ea165f37c3c49262eaa10912abfbb92`), root marker present, tested external Host/Volume marker paths absent. Actual backup-to-Box Create `9b837a1f9939654f6ee7ae64b90ea89e`, new UUID `b3feaa61-a408-4518-9bf9-5e2a9e20c622`; root marker restored, fresh empty own Shares, readonly PASS. Image publish `e6cc4bfac287aff0508591c081227245`, export `5a3142a0ddb1bf85d317c3a76e15f670` (186882627 bytes, SHA-256 `4965d69a33c18863a0ef4accb35ff8f22216a91cee811a5ed222e9d297416daf`), same root-marker/external-marker exclusion verified. Image import `56c03b1870eb9ea691a66c0e6d869bea`, image-to-Box Create `ef5983484e26fa33a057787cb33515f8`, new UUID `6c5ec9b5-e7f7-4f7d-87fc-df2472d1200d`; root marker, fresh empty Shares and readonly PASS. All derived targets stopped after observed readiness/content; original source and sibling retained. Native disk-only restore `ff4649ed9bd6cfadd5bbfa6056609bfa` after changing root and Host markers, start `d71f440561906f8edec6c5f89972846c`, Ready `fba36064b62eb05fed901298b91b163b`: original root bytes restored, UUID/device and published root mount ID unchanged, later ordinary and bound Host data retained, readonly and sibling content PASS. Final lease revoked. All new resources and original receipts retained.
- Independent final observation `2fe0ecf99b300edd53cfacd24cc94120` exit 0: exact build, all three BW services active, eight instances with seven exact registered Shares generations, both sealed archive witnesses PASS, SQLite integrity ok, zero unsettled originals, previous P4.5 data markers and P4.6 retired input source files intact. Evidence in `/root/pr293-p467-evidence`; no manual native policy/device changes. Product code unchanged since tested candidate, only test and documentation changes. Representative installed archive/volume matrix on amd64 Incus 7.7 dir, not every compressor, backend, or arbitrary archive. Raw native backup metadata can contain device definitions; the portable root import does not reapply those definitions. The marker test proves exclusion of these synthetic external files, not a general guarantee about explicit copying of shared files into the guest root. No new public capability or release/whole-PR CI signoff.

**P4.6 and P4.7 accepted.** No outstanding tasks within their agreed scope. P4.8 uninstall with active Shares and retained operator source data is next; P4.9 final review remains.


### P4.8 final installed retirement acceptance

Reused the independent P4.5 historical-interruption L1 `pr293-p45-interrupt-fresh-lab` / `b5f97b76-b0a9-4d13-bfce-8ef127ee8342`; the main P4.6/P4.7 lab and its resources were not changed. Exact installed `eb67524` (1.6.8-dev.pr293shares, SHA-256 `78a48d1147ab9fb992ea2795f83413854635398400d723af5ca0fd93bd58709d`), Incus 7.7 dir. Source audit found the existing reviewed normal drain uses ordinary durable Stop/Delete originals and the existing Root generation retirement, then requires empty published views before final native retirement. No product source modification or manual native/mount cleanup was needed.

- Initial independent identity/inventory `48ad4e1946b8c42dd934e68877a390e1` exit 0: two running exact L2 generations, old `4e7969f1-fd79-423e-90c9-820ff97a54b3`, new `12894e6d-4981-4fd5-8835-9be04b090372`, new root and child published readonly/shared (mount IDs 20479, 21305), all four services active. Read-only normal plan `bb194a7d1dea4294fb181b8fdd8bbdde` and final plan `da31e489e7910ac2c6f5ba667ebb6de8` both exit 0, identical review and snapshot, ready=true, two owned Boxes, four steps, zero blockers. Tracked probe `scripts/host_shares_retirement_check.py` prepared at `9237d7c0`; checkout `b5610d1d0c05c50f72b3dd10e4cba633` verified exact source delta and script hash `edc97bf1dd91c616bc73bf8ae9ab80d80ba9813f02f22669f88b52a1547d778b`. Independent preparation `ea588f37d1761f1256cae2699f1c851a` exit 0 recorded ordinary input, bound file and external source device/inode/digest, source mount ID/flags, supplemental migration receipt, original preparation and Incus PID in `/root/pr293-p48-retirement-evidence/before.json`.
- Reviewed supported local normal full uninstall original `34c68dbfe74e157a07863f7db7986cf9` actual guest exit 0, outcome COMPLETE, private archive `/var/lib/boxweave/retired/retired-03xlg50p`. Used exact Host/review/snapshot approval; no alternative effect route, no forced withdrawal, no deletion outside the reviewed two owned test Boxes. Both instances were retired as required by the existing full-uninstall contract, not kept running. Host source files and bind inputs are independent of Box lifetime.
- Corrected test-only verifier to read the actual durable uninstall audit at `84b2f86e`; exact delivered verifier SHA-256 `5fa99e6ec6be90ccb35ca6df6b403e323d835a617b30c622c31b496f1f1ba3db`, checkout `616d2f499bc179a0fde3eda5ba9d50b7` exit 0. Independent postflight `58eff31f18bc46f6f4c79345bea54bb8` exit 0 PASS: view directory empty, input mount identity and all operator file device/inode/digests unchanged, supplemental receipt unchanged, exact original Project/Profile restored, Incus PID unchanged, owned services inactive and binary/state/scoped directory absent, archived original preimage digest matches, SQLite and drain receipt present.
- Independent read-only purge preview and repeated postflight `2664422b76104acf4952417d7f2a313e` exit 0: 61 reviewed file/directory paths, none within Shares or the external source, no purge fence created, all input and retirement witnesses unchanged. No purge executed; evidence remains available. The existing purge path validation independently restricts removal to reviewed retirement artifacts, not arbitrary Host directories.

P4.8 accepted at the agreed normal maintenance/uninstall scope. Existing exceptional offline archive admission still requires empty published views; unsupported live-share state is intentionally refused rather than bypassing original ownership/UNKNOWN or mount identity checks. This is not a claim of exceptional offline active-share acceptance, exhaustive retirement interruption coverage, purge execution, or reinstall over retained nonempty input. The existing fresh namespace admission requires a clean input namespace; retained operator data must not be erased to satisfy it. Actual reinstall/other recovery integration remains subject to the applicable P5 contract. No outer Host change or full CI/release signoff. P4.9 next.


### P4.9 whole-feature review and closure

Reviewed the current Shares implementation, lifecycle/Forward/retirement
integration, diagnosis and active user guidance from head `72e3f30`.
Retained prior P4 evidence instead of replaying its completed operations.

- The old opt-in policy projection is removed; the original fresh
  preparation and verified historical Forward supplement select the
  expected maintenance endpoint. An unrecorded live grant is drift,
  not permission. Missing required namespace is unverified. Startup
  refuses a missing required namespace; degraded boot with default
  Shares requires independently verified empty enrollment rather
  than assuming directory absence proves it. Legacy managed-only
  controllers do not run the Shares watcher.
- The safety-only power-time view check is distinct from complete
  child-topology convergence. Registered-view observation rejects
  incomplete publication (`SHARES_CHILD_SYNC_PENDING`). Root-local
  shares-status reports `default_for_new_boxes`, historical
  managed-only count and exact generations, without obsolete activation
  fields (unreleased diagnostic interface). Doctor adds optional
  Shares observation, reports uncertainty rather than automatic
  repair, and preserves restricted service compatibility preflight.
  The read-only Python shape checker handles mountinfo escaping, peer
  aliases/collisions and overlapping managed disks. It is not a
  replacement for the Root lineage or lifecycle proof.
- Updated both READMEs, security, installation, user/product guides,
  Doctor/Recover and documentation navigation; consolidated the current
  usage contract in [Host Shares](../getting-started/HOST_SHARES.md).
  No separate enable endpoint, arbitrary caller path, new daemon or
  unsupported native authority.

Source changes and tests at `e1b97bf`, `cede3b5`, `6af5dde`,
`77fbced`, `4467990`. Earlier source/native pass
`125331dec14debd5e4248965f4bbe406`; exact clean first candidate
`4324eb647e67f9f4608eab141f38f911` exit 0. An intervening checkout
`49699daa3ad4cb4b7c9edfee5e916a9e` refused to overwrite local gofmt
changes; a separate clean worktree retained that work and verified the
committed formatting. Final exact candidate source/build
`defd536728f15aff01c6dfcac0f925a8` exit 0, clean checkout, gofmt and
delta check, five Go packages (hostshares/install/native/diagnostic/cmd),
including opt-in synthetic native mount fixtures explicitly enabled
(`BW_TEST_RECURSIVE_MOUNTS=1`), 12 Python tests and nine audited
documentation files with zero findings. Exact candidate
`4467990840e93d568d91f9dd0d4242e56ebedebf`, version
`1.6.9-dev.pr293shares`, SHA-256
`bee5cb358ad29cbbe95a08b668357634db1b1bf41d71eb38e2db215e8c5c5b31`.

Installed read-only observation of the first candidate against the
retained P4.7 L1 `42045294-bed4-4d1b-9b40-fea6ac4081bb`
(`cff586146a9a058d95929afba72f6d10`, exit 0) verified seven share
generations; overall Doctor correctly reported current-installation
identity unverified because the observed binary was not yet installed.
Final candidate delivery `c8604526915d8f0e306412457dd95fb0` and
read-only exact status, Python shape check and upgrade review
`264fdea289e768a017882a2baf4bc40e` exit 0: eight owned Boxes,
seven exact shared generations, one original managed-only, zero
unsettled originals, ready Forward with no blockers. Reviewed normal
same-layout Forward from `eb67524` to `4467990`
`29d71509806d222780cad86761c5e809` exit 0 COMPLETE; the exact
native before/after runtime/structure/boot digests match. No forced
restart, manual device change or replay of prior lifecycle effects.
The independent installed postflight
`f4bb9da8d44e2924821a26e6bff6ee30` exit 0 reported
P49_INSTALLED_POSTFLIGHT_PASS: exact installed build, four services
active, both Shares observers agree, Doctor Shares OBSERVED,
operator HEALTHY_OBSERVED with no current issues, SQLite integrity
ok and zero unsettled originals; old guest root marker, current
live bind markers and retained retired-generation input intact.
The main lab is retained at the new exact candidate for P5.

**P4.9 accepted; P4 complete.** Evidence remains bounded to the
tested native fixtures and this installed nested environment.
The new boot checks have source/native regression coverage; their
exact-candidate cold-boot integration, fresh install, complete
authenticated MCP acceptance and whole-PR CI remain P5/P6. Prior
exceptional offline live-share refusal and fresh namespace restrictions
remain unchanged. No release or physical-host certification is claimed.

### P5.2 — cold restart and offline advisory SQLite witness

- Exact candidate 90172cc (binary SHA-256 558828fc6f2b3962e0cb11886f1d2842386fb28e12492b27ad285d4b670a7e09). Integrated P5.1 authenticated MCP matrix: 19 cases, 607 calls, temporary lease revoked, operation 4aa1dbe1121d6e740ab0047ab7ce33e4, guest exit 0. Main historical lab cold stop/start 7293351da1b4be4c82a3ef782d2eebbd / 850ad6423c387f4fcca2e2f75cd2fc2a; postflight a2e149415e956fb7c47b0abc7989c955 exit 0: 12 exact Box identities, 11 Shares generations, 18 data/mount checks. External synthetic binds restored only after original cold-boot observation.
- Original installed S2 settled lane 151449867882 failed the all-file fingerprint assertion, not a demonstrated durable ledger mutation. Independent clean L1 pr293-p52-clean-offline-lab (70d40341-d9ef-4331-a79a-fbbf28eb1be4), Incus 7.7/dir, exact candidate install 244b3255111f160532a7bb9256edb4b8 exit 0. First read-only plan passed, second changed only SHM (f2cc46ad0725b1aebf960a6258ad9e84). Idle stopped Controller observation f1b518f7ba68268270ba7a4224272c7d recorded SHM change at 11 seconds; 180-second repeat 26efeafb4b555d6f85a7f28f0830c9c3 found no further change. No plan invocation needed to cause the refresh.
- strace f3a8c7ca0e882521fc540aa1488094e2 exit 0 correlated Root lifecycle PID 5651 (thread 5663) at 16 seconds: successful read/write SHM open, truncate to 3 bytes, shared writable mmap of 32768 bytes, SQLite lock sequence; next fingerprint changed only SHM. The Shares watcher periodically reauthorizes its inventory with a query-only SQLite connection. The index is not durable transaction data; Root remains available during offline drain review.
- Acceptance correction is deliberately scoped to read-only settled offline drain observations: compare exact main DB/WAL/rollback-journal identities and bytes, check any present SHM is a safe private regular file, obtain the same exclusive database lock for private DB+WAL capture, rebuild the index on that copy and retain integrity, ownership, native identity, no-fence and exact step checks. Do not stop the Root service solely for a test or treat a changed SHM hash as a committed ledger write. Actual archive/retirement and existing exceptional/legacy routes retain the strict default file witness; no unknown original or foreign resource becomes eligible. Existing strict capture tests remain, plus a test distinguishing mutable index bytes, unsafe SHM and durable WAL drift. Focused Python regression 31722dcfc5791bf89f9c524d3553ebfb passed 9 tests.
- Other P5.2 work remains open: exact exceptional offline original handling and retained-input reinstall. This evidence is not a full S2 or P5.2 signoff.
- Revised installed advisory probe 209d689cae9a20a7ab0f6d69f672c807 exit 0: eight exact offline plans ready, no blockers, exact durable fingerprints and Root PID preserved; SHM refresh independently observed. No archive or drain mutation performed. Candidate binary unchanged; only reviewed Python wrapper source changed.

- First correction committed at 3fb4212: exact-head S2 settled offline job 151476226903 and empty offline job 151476226646 passed. Independent reviewed normal offline full retirement on the clean lab 854b8667bff22876dc4ee4caac69f915 exited 0, with retained operator source unchanged. Initial script attempt c5d0cd7 refused without effects because the script recomputed the emitted snapshot hash; subsequent approved execution used the exact emitted digests.
- Exceptional archive correction: require both Controller and Root lifecycle inactive for default Shares exceptional archive, retain strict SQLite and original native/ledger/claim evidence, derive exact view ownership from Create receipts, withdraw only after independently proved native instance absence and before durable step verification. Resume verifies the pending withdrawal without repeating native Delete; foreign or unverified views refuse. Add original fixture marker and pending-view refusal coverage.
- Fresh reinstall correction: allow only trusted retained UUID input directories with empty published views; do not traverse operator data or adopt prior generations/journals. Schema-2 fresh preimage is authoritative independently of a retained historical layout supplement. Historical layout Forward keeps its original strict namespace proof. Existing input and child journals prevent UUID reuse.
- Source checks 288bc63fbf0cab95c6bda9c6c83a6396: 9 Python tests, hostshares and install packages passed; combined invocation timed out before state/cmd results. Exact candidate installed exceptional and reinstall tests still required.


### P5.2 — integrated retirement and boot-lock contention

Exact head 706354a7ec0f08586cbd1a3a3110e076dc991a8b, hosted run
49239653099: offline-settled 151483208038, offline-original 151483208053,
ordinary retirement 151483208348, Stop missing-ACK 151483209713 and
mapped scoped 151483209151 all completed successfully. The original
exceptional archive preserved UNKNOWN, refused foreign inventory, resumed
the original prefix, withdrew the publication only after native absence,
and preserved operator input through purge and reinstall. Stop-ACK
verified reviewed local closure without replay and fresh authorized work.
Schema evolution, installed Forward and quality gate also passed
(49239653318, 49239653081, 49239653118). This is not a final P6 gate claim.

Independent nested reinstall on clean-offline lab 70d40341:
exact candidate SHA-256 2e99c56d51d34b6a511bacbf0cac003e766e94494bf1729a9b028cc70898cfa8;
purge 2da78ef1e0edb4136c367147aa4ae3eb, fresh review
aee9bb70d2746e9d1cf434cb29b523aa, apply
fd504dceb0be71b35b3fc49279c0de94, authenticated new generation isolation
4ae9aa63eeb2582de6c2c767eda05822 all guest exit 0. The old source inode
and content were retained, old generation not republished, new generation
9f4ef959-63b3-4389-a382-675bb303ce22 started with empty Shares;
temporary MCP lease revoked. All four services active.

Prior mapped scoped job 151476227962 failed at live Guard boot recheck
with SHARES_BOOT_VIEW_UNVERIFIED: resource temporarily unavailable.
The new exact-head lane passed, but the nonblocking root flock was a
real race with the background observer. Deterministic installed baseline
probe 472438f43e495584ba1c949dfe984b20 on 706354a reproduced one
EAGAIN on the root flock and exit 1 while preserving running Box UUID,
PID, devices and view mount identity. Fix: only boot may wait at
pre-effect lock acquisition, bounded by context and three seconds per
contended acquisition; reauthorize the complete inventory under the
lock after waiting. Ordinary operations remain nonblocking. Never
retry a dispatched publication or weaken a mount/lineage refusal.
Source regression 742010ec6c83716089a9807eea86c334 guest exit 0:
10 repeated real flock contention tests and complete hostshares/install
packages passed, including cancellation and reauthorization refusal.
Exact new installed contention comparison and head CI remain separate.


### P5.2 final evidence and P5.3 clean installation signoff

Exact candidate 9ed7b675f7181123fd212da6b9fbb401d82a1600, SHA-256
bee48ddcd9665e8e8a6b363d122428e97632bdb680f2c4ced5ce16ad7d4261c0:
all four workflows completed successfully (installed Forward 49241839690,
schema 49241839788, required quality 49241839737, S2 native
49241839775 with all 30 returned jobs successful). This includes the
previous failing retirement, settled/exceptional offline and mapped
scoped lanes. Exact installed boot-lock comparison in
be78ecf2bee63b06d88de0d108224cfa, guest exit 0: 46 EAGAIN followed by
successful flock, boot exit 0, unchanged running native identity/PID,
device configuration and Shares mount identity. Original probe wrapper
had a strace whitespace assertion error after successful upgrade and boot;
the corrected probe verified the actual outcome. P5.2 accepted, as
recorded in PR #293 comment 7692005567.

P5.3 independent lab pr293-p53-clean-fresh-lab,
44c4e063-8ff5-464b-a190-91c4030652db, created by original
3d170535b45ca7d1dfd91178405a91ed. Ubuntu 24.04, Incus 7.7, dir
storage, dedicated user-1001, no previous controller binary, SQLite
ledger, Shares namespace or instances. Signed package bootstrap
ee0e5d1c00ba126e50bb5fa22bac2e3d exit 0. Exact candidate transfer
5a7f41f83598b84d851de49b4a1d666e succeeded; fresh plan
1fd5a779dd58fd635f368ae8773c746b and reviewed apply
1efae0f9189fa16d6207af4814b6f20e both guest exit 0. Layout 2, Schema 9,
default fixed-generation-readonly-v1, all four services active. No
manual Shares enablement, inherited state, upgrade or reinstall.

Independent authenticated acceptance 17fc1b5bdb677880a4091aa5afca7335,
guest exit 0, script /root/pr293-p53-fresh-check.py SHA-256
1e717b0208b5ef2705f84d919db1205389360d279f1b08633a03e954cb0498fd,
evidence /root/pr293-p53-evidence/result.json and original MCP receipts.
18 successful durable MCP operations: two creates, ready checks, Guest
exec and verified output, stop/start/restart, data persistence, delete,
same-name creation and final cleanup. Original UUIDs
1e52b8f0-1871-488e-b323-48947f86cdf0 and
90312eac-608c-404f-b257-5d3bd5a9e472; replacement
73e779fc-d9f0-454c-a6b7-69f00fdd208d. The independent read-only
host_shares_check observer passed empty, two-generation, intermediate
and final inventories. Guest read-only denial, cross-generation
isolation, ordinary root filesystem persistence and old source
inode/content retention passed. Final native and published inventory
empty, retained operator inputs intact, temporary MCP lease revoked.
The initially refused concurrent binary transfer was NOT_ADMITTED
while bootstrap was active; successful transfer occurred only after
the original settled. No product-code workaround was needed.

P5.3 accepted. This nested dir-backed lab does not certify physical
quota enforcement or external OAuth/tunnel readiness. Existing exact-head
CI covers ordinary installed and native regressions at its declared scopes.
P6 remains the separate whole-PR audit, documentation consistency and
merge preparation; no merge or release performed.
