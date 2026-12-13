# Filesystem layout evolution and Host-to-Box shares — P0 investigation

Status: P0 research in progress; no product implementation or release acceptance.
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

P0 status: baseline census and source review completed; earlier native PoC
evidence consolidated; candidate layout and transition design recorded.
Open blockers: old reader/receipt handoff, exact path inventory completeness,
source filesystem/mount boundaries, Project-level authority, physical boot
and lifecycle/backup acceptance. No P0 signoff yet. No live L0 modification,
no production path migration, no new CLI/MCP/schema, no version bump. The
existing nested lab and source checkout are retained; newly created native
fixtures are not implied by this documentation commit.
