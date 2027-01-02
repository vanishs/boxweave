# Install BoxWeave

For a new deployment, start with the [quick start](QUICK_START.md). This page is the detailed operator reference: host preparation, verified installation, forward upgrade, OAuth, and maintenance. The [current stable record](../../CURRENT_STABLE_RELEASE.md) identifies the verified stable release and exact assets. Use the documentation, wrapper and binary from the exact matching release. See [current status](../STATUS.md) and [release compatibility](RELEASE_COMPATIBILITY.md). This guide combines shared operator procedures with current source-specific contracts. Use the exact matching release for installation; historical examples are not authorization to cross a new compatibility boundary.

**Already running BoxWeave?** First check the [published compatibility boundary](RELEASE_COMPATIBILITY.md#published-schema-10--layout-v2-lineage). The Schema 10 / Layout v2 clean baseline refuses pre-baseline upgrades and downgrades. Use [reviewed maintenance](#forward-only-controller-upgrade-new-baseline) only for an eligible matching pair. Do not run fresh installation over an existing controller or discard data to satisfy a check. Historical release scripts retain their own scope.

## 1. Prepare the Host

The host is the environment where this installation runs. It may be a physical machine or a [nested Box](NESTED_BOXWEAVE.md) that will run its own Incus. Local operator review/apply procedures run there, not on the physical parent. Preserve unrelated consumers; actual installer checks remain the same. Nested Incus still needs a usable storage pool and managed bridge on that host. `security.nesting` alone does not prove those capabilities or independent per-depth AppArmor isolation. See [functional nesting and per-depth security](../design/NESTING.md#functional-nesting-and-per-depth-security).

Use a dedicated or explicitly approved Linux amd64/arm64 host with systemd. BoxWeave needs a compatible Incus server with required native extensions (documented 7.5+ baseline; RC21 observed 7.6 and 7.7; verify actual target prerequisites). Ubuntu 24.04, Ubuntu 26.04, Debian 12 and Debian 13 are the first-wave installer targets: after you approve the host-preparation plan, the installer can install missing Python 3, add the signed Zabbly stable Incus source, install the current candidate from that source, initialize a new daemon, and create the restricted service account. Compatible existing Incus is reused. Other Linux hosts may still install BoxWeave when Incus, the service account and native readers are already prepared. Nested lab install and uninstall proof exists for Ubuntu 24.04, Ubuntu 26.04, Debian 12 and Debian 13. That nested proof is not physical-host certification. Ubuntu LTS remains the initial tested baseline.

### Starting with a new Linux host

On a first-wave host, download and verify the matching installer, then review the host-preparation plan:

```sh
sudo sh install.sh --plan
sudo sh install.sh --interactive
```

The preparation plan names missing packages, the Incus action, the selected storage location and `host_prep_sha256`. Guided mode asks you to type `PREPARE HOST`. Noninteractive apply uses `--apply --confirm-host-prep-sha256` with that digest and then continues into the controller installation review in the same process. A later `--plan` remains valid. If Python 3 is missing, `--plan` installs it on a first-wave host, or you can confirm the installation or pass `--install-python`. The host-preparation digest ignores free-space changes. A compatible existing Incus host still receives a host-preparation plan when first-wave helper packages are missing, because controller `--plan` requires those native readers. The `gnupg` helper is satisfied when the `gpg` package is already installed, even if the `gnupg` metapackage is absent. Interrupted host preparation leaves `/var/lib/boxweave/maintenance/boxweave-host-prep-v1.json`; re-run `--plan`, review the remaining digest, and continue. Do not delete that journal to force a clean start.

When Incus must be installed or upgraded, the installer uses the [Zabbly stable repository](https://github.com/zabbly/incus) after verifying fingerprint `4EFC590696CB15B87C73A3AD82CC8797C838DCFD`, then installs the current signed candidate. The candidate must still be 7.5 or newer. Distribution packages on the first-wave systems are currently older than that baseline. If any containers or foreign Projects already exist and Incus is missing or too old, the installer refuses to upgrade the shared daemon. Compatible Incus is reused and is not upgraded merely to the newest package. When a first-wave host still needs host preparation and Incus is already compatible, apply adds the signed Zabbly stable source if it is missing, without upgrading Incus. The installer does not reboot the host; if the package manager requires a reboot, reboot and run the installer again.

On Debian 12 and Debian 13, AppArmor stays enabled. Those releases pin `apparmor_parser` to a distro feature file that omits `af_unix` mediation. Nested Incus then cannot create the unix sockets that `dnsmasq` needs, and the managed bridge fails with a permission error. Host preparation comments out that pin so policy is compiled against the running kernel features, matching the Ubuntu parser default. The installer does not disable AppArmor, set an unconfined profile, or use a privileged guest.

On a new uninitialized daemon, the installer selects storage from mounted filesystems: Btrfs first, then another quota-capable mount such as ZFS or ext4/XFS with project quota, otherwise directory storage. It skips system mounts such as `/boot` and `/home`, Incus storage-pool mounts, and BoxWeave share or state mounts. It does not format disks or remount filesystems to enable quotas. If the Incus package already created an empty default directory pool on that fresh daemon, the installer replaces only that empty pool with the planned driver. A Btrfs pool source is created by Incus; an empty leftover directory from the deleted pool is removed first. Interrupted host preparation finishes any remaining planned storage and bridge setup. After a fresh daemon is initialized and the service account is created, the installer enlarges that account's dedicated IPv4 bridge toward `/21` when a disjoint prefix can be proved; otherwise it keeps the original prefix. Nested hosts may need a different storage driver and network range from their outer host. Do not reinitialize an existing live daemon, storage pool or bridge. You can still prepare Incus yourself with the [official Incus installation instructions](https://linuxcontainers.org/incus/docs/main/installing/) and [initialization guide](https://linuxcontainers.org/incus/docs/main/howto/initialize/). Initialization alone is not evidence that every native capability or quota is supported.

### Prepare the confined service account

On a first-wave host the installer creates the Layout v2 directories and `boxweave` account when they are absent. For a host you prepare yourself, or an already initialized compatible Incus, start here. The Incus multi-user daemon must support the confined per-user Project/socket. See [Incus confined projects](https://linuxcontainers.org/incus/docs/main/howto/projects_confine/).

Inspect the host locally:

```sh
uname -m
incus version
sudo incus storage list
sudo incus network list
sudo incus list --all-projects
sudo test -S /var/lib/incus/unix.socket.user
```

The BoxWeave service identity must be nonroot and confined to its own Incus per-user Project. On a new Layout v2 host, prepare the trusted root and dedicated account below. If the old root or account already exists, do not change its ownership or HOME by hand; use the matching reviewed version transition. The common root is root-owned 0755; maintenance/upgrade directories are root-owned 0711, with private receipts. The service-owned state, HOME and delivery subdirectories are private. The installer creates state and delivery as part of the reviewed fresh setup:

```sh
getent group incus
# For a truly new Layout v2 host only; do not run against a v1 install.
(
  set -eu
  sudo test ! -e /var/lib/boxweave
  sudo test ! -L /var/lib/boxweave
  ! getent passwd boxweave
  sudo mkdir -m 0755 /var/lib/boxweave
  sudo mkdir -m 0711 /var/lib/boxweave/maintenance /var/lib/boxweave/upgrade
  sudo useradd --create-home --home-dir /var/lib/boxweave/home --gid incus --shell /usr/sbin/nologin boxweave
  sudo chmod 0700 /var/lib/boxweave/home
)
id boxweave
PROJECT="user-$(id -u boxweave)"
sudo runuser -u boxweave -- incus project list
sudo incus project show "$PROJECT"
sudo incus profile show default --project "$PROJECT"
sudo incus network show "incusbr-$(id -u boxweave)"
```

Do not add this user to incus-admin or sudo, or use the privileged Incus socket. The first confined Incus command normally provisions the dedicated per-user Project and bridge. Verify the actual native setup. If the Project, root pool/profile or exclusive per-user bridge is missing, resolve the native multi-user prerequisites using the matching Incus package documentation and actual fresh-plan output. The current installer derives its exact scope; do not use a foreign bridge or widen the service account privileges to make the plan pass. Never adopt unrelated resources or reuse an unknown BoxWeave ledger.

### GPU permission in a GPU-capable build

The matching GPU-capable installer prepares the dedicated restricted Project with `restricted.devices.gpu=allow` while keeping the default profile and new Boxes GPU-free. No GPU hardware, host driver installation or per-card allowlist is required for CPU-only use. This is a Project-wide native GPU permission, not a per-card confinement boundary; review the increased authority before approving the matching installation or forward plan. The controller remains nonroot and confined to the per-user socket; unrelated permissions remain unchanged.

For an older GPU-block installation, use only the matching supported historical preparation/forward review path reported by the installer; exact recognized predecessor states may be migrated. Do not hand-edit the Project, force an unsupported lineage, reinstall over existing state, or widen native device permissions. Inspect the reviewed plan, exact candidate and digest, post-upgrade Doctor and authenticated `host_status.native.project_permissions` and GPU inventory. Configured GPU continuity is distinct from guest workload or reboot evidence. See [security](../design/SECURITY.md) and [GPU usage](USE_BOXWEAVE.md#use-a-shared-gpu-matching-gpu-capable-build).

### Project interception default

Starting with v1.3.0, reviewed restricted Project preparation fills an absent
`restricted.containers.interception` with `allow`. Explicit operator values,
including `block`, are preserved. Individual supported syscall interception
options remain opt-in, with existing native preflight, stopped-update and
BPF dependency checks. Project permission alone enables no instance option.
For an existing installation use the supported reviewed historical preparation
and forward-upgrade path; the immutable original native Project is retained
for exact retirement.

### Compression defaults in a zstd-capable build

In v1.3.0, the reviewed restricted Project preparation sets absent
`backups.compression_algorithm` and `images.compression_algorithm` to `zstd`.
Existing explicit choices, including gzip, are preserved. A supported Ubuntu
fresh native bootstrap includes the zstd executable; when preparing an
existing or manually installed Incus host, verify that the native daemon can
use zstd (install the distribution's `zstd` package under the administrator's
normal authorization if needed). No shared daemon upgrade is implied.
The target's forward Plan now reports `UPGRADE_PROJECT_ZSTD_MISSING` or
`UPGRADE_PROJECT_ZSTD_UNVERIFIED` before creating a maintenance fence when
a reviewed Project evolution requires the distribution zstd executable
(`/usr/bin/zstd`). Install or verify that prerequisite using the normal
host package manager, then obtain a fresh Plan. If an earlier exact upgrade
already has a durable MIGRATING receipt, install the missing dependency
and resume that same original; do not alter the receipt or Project
manually. The native daemon's final validation remains authoritative.


For an exact earlier preparation missing only these released defaults, the
matching installer's read-only upgrade plan reports
`UPGRADE_HISTORICAL_PROJECT_PREPARATION_REQUIRED`. Use the normal
`--upgrade --interactive` with the exact target release: separately approve
the controller pause, review and approve the cold Project changes, then review
and approve the fresh Forward upgrade. Incus, the Guard and guest workloads
are not stopped by the preparation. The online advisory is not an approval;
noninteractive apply cannot consume it. Other historical capability changes,
or an interrupted cold review, require the exact
[reviewed historical preparation](../process/DOCTOR_RECOVER.md). Do not overwrite the recorded original
Project or hand-edit it to satisfy an upgrade witness. Existing archives are
not recompressed. Older clients and older controllers must not be assumed
to support newly emitted `incus_unified_zstd` artifacts; forward-only upgrade
still applies. Exact private root projection continues to produce gzip.

## 2. Download verified installer

Use the [current network contract](../design/NETWORK.md) and the [upgrade
compatibility contract](#forward-only-controller-upgrade-new-baseline). The
current database schema identity comes from [state/store.go](../../internal/state/store.go).
Use an
exact matching verified published Release when available, or an independently
verified local candidate in an authorized test environment. Historical
releases require their own matching wrapper and documentation.

Follow the [download and verification commands](QUICK_START.md#1-download-and-verify) for the exact tag.

## 3. Reviewed fresh installation

On the approved fresh host, use a trusted local terminal. Set RELEASE to the
verified matching tag, or CANDIDATE to the absolute verified local binary and
SHA256 to its reviewed digest.

For a published release, follow the [preview and installation commands](QUICK_START.md#2-preview-and-install).

For a fresh installation of published v1.8.0 or later, review one non-bridge interface and its
routes. Set UPLINK to that interface. Set PROTECTED to a comma-separated list
of canonical IPv4 and IPv6 prefixes for **all** protected destinations behind
that exit. Use an empty value only on a verified ordinary LAN with no such
destinations. If you cannot distinguish protected traffic, stop before approval.
Do not install over a historical network baseline.

If `--lan-uplink` is omitted and the main IPv4 and IPv6 default routes select
a single reviewed exit, the installer uses `@default`. You can still pass
`--lan-uplink @default` explicitly, and only when that unique exit is the
reviewed choice. A family with no default route is allowed.
Multiple exits, unresolved nexthops and unavailable route evidence block this
selection. A single default route that also reports an `nhid` is still one
exit; newer `iproute2` uses that field for ordinary IPv6 defaults. The
installer resolves it again before applying and binds the
concrete link to the approved digest. This selection does not classify VPN,
policy routing, or remote workloads. Review those paths separately.

An explicitly selected test link can carry simulated traffic while public
traffic still routes through another interface. Only the approved exit is
eligible for Box internet traffic. A successful Host request does not prove
a guest can use that route. Check the forwarded route for a real guest
address and a resolved destination on the controller before diagnosing a
timeout. Keep the protected ranges intact.

```sh
ip -4 route get "$DESTINATION_IP" from "$GUEST_IP" iif "$BRIDGE"
```

Use the same reviewed exit and protected ranges for plan and apply.

```sh
sudo sh install.sh --plan --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" --local-binary "$CANDIDATE" --sha256 "$SHA256"
sudo sh install.sh --interactive --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" --local-binary "$CANDIDATE" --sha256 "$SHA256"
```

For an authorized automation session without a usable interactive terminal, use the documented explicit apply route instead. Run the same --plan with the same exact release or local candidate, inspect its output, and retain the actual Project and both digests. For example, for a reviewed local candidate:

```sh
PROJECT="user-$(id -u boxweave)"
HOST_REVIEW=REPLACE_WITH_REVIEWED_HOST_MACHINE_ID_SHA256
NATIVE_REVIEW=REPLACE_WITH_REVIEWED_SCOPED_FRESH_REVIEW_SHA256
sudo sh install.sh --apply --project "$PROJECT" --lan-uplink "$UPLINK" --lan-protected "$PROTECTED" \
  --local-binary "$CANDIDATE" --sha256 "$SHA256" \
  --confirm-host-sha256 "$HOST_REVIEW" \
  --scoped-fresh-review-sha256 "$NATIVE_REVIEW"
```

For a published release, replace the local binary/digest arguments with --version "$RELEASE". This uses the product's explicit approval path, not an automatic response to an interactive approval prompt. OAuth can be configured afterward.

The native scope is derived from the dedicated restricted identity and
compatible existing Incus; arbitrary pool/network/ACL selection is refused.
The retained scoped flag is an explicit compatibility spelling, not a
second mode. Review the actual candidate, host, Project, native scope and
capacity before approval. The root-local plan is read-only, never approval.
Explicit apply also requires exact reviewed host and Scoped native digests
and Project. Missing prerequisites, stale/declined or existing/mixed
installation evidence must refuse.

On a first-wave host the approved preparation step can install missing root
readers (ip, bridge, nft and conntrack) together with the other host packages.
On other hosts those readers still require local operator review.

**Existing Incus environments:** a fresh controller requires an empty exact dedicated
BoxWeave Project, its exclusive managed bridge and unused eligible profile, not an
empty host. Other Projects and unrelated native instances/ACLs may remain.
Root-local preflight checks the all-Project inventory for actual scope, UUID,
address, route, lease, bridge-consumer or reserved `bw-` ACL conflicts. Never
delete unrelated resources to satisfy installation. The stricter all-empty
inventory remains limited to optional IPv4 enlargement during new-daemon
bootstrap; an existing bridge is never resized by controller installation.

The plan identifies the selected existing root storage pool and driver and
checks the actual Incus version and required API extensions. A Created pool
does not prove quota enforcement. The initial certified host baseline remains
Ubuntu LTS/systemd amd64 (arm64 candidate build verified, native arm64 not
certified); other configurations require evidence. Existing
compatible Incus does not need a package upgrade for BoxWeave installation.
The matching release guide governs older builds.

**Shared-host boot availability:** the scoped network Guard remains a required
Incus boot dependency. When a cold boot cannot verify later Peer history but
can independently verify the original scoped no-grant policy, the candidate
may allow Incus startup only after that restrictive policy is installed and
read back exactly. BoxWeave mutation admission remains fenced; previously
granted peer traffic may be unavailable. Failure of the controller coordination
inode alone does not prevent a verified network Guard from starting Incus.
If original scope, exclusive table absence, or kernel verification is
unavailable, Incus startup is still blocked to preserve isolation. Do not
remove the Guard, degraded marker or original journals to force availability.
The candidate's degraded boot path requires native acceptance; this is not
a guarantee against all shared-host boot failures.

Both install paths verify the installed Scoped manifest, candidate digest,
identity, active service and restricted Doctor readiness. Interactive
installation additionally offers optional OAuth continuation and preserves
an existing password. OAuth deferral or a configuration error (exit 2)
is separate from the already completed installation. Continue with the
printed OAuth commands, not a reinstall. On INSTALL_PHASE_UNVERIFIED preserve the original
files and journals; inspect install-status and Doctor, do not reinstall
blindly. Configuration readiness is not packet, quota, remote authorization
or release acceptance.

Normal full retirement uses the matching verified uninstaller and original
native preimage. Reviewed exceptional offline Scoped retirement has bounded candidate CI evidence; final exact-head and target-specific acceptance remain separate. Never substitute Legacy execution.

## 4. Verify installation

```sh
PROJECT="user-$(id -u boxweave)"
sudo systemctl is-active boxweave
sudo /usr/local/bin/boxweave install-status -project "$PROJECT"
sudo runuser -u boxweave -- /usr/local/bin/boxweave doctor -project "$PROJECT"
curl -sS -o /dev/null -w 'HTTP %{http_code}
' -X POST http://127.0.0.1:18650/mcp
```

An active service and anonymous HTTP 401 establish listener/denial, not authenticated client or workload readiness. Verify installed version and commit; a doctor configuration result does not prove packet reachability, physical storage quota or every native Root path. In current v1 source, the expanded read-only Doctor and reviewed Recover are documented in the [operator guide](../process/DOCTOR_RECOVER.md).

## Connect a remote OAuth client

See the shared [MCP connection guide](CONNECT_MCP.md) to select local Bearer, SSH forwarding, private VPN, account-free Cloudflare Quick Tunnel, dashboard-managed or CLI-managed named Tunnel, or an HTTPS reverse proxy. It applies equally to physical and nested installations. For OAuth, [check or set the password and configure the actual HTTPS origin](CONNECT_MCP.md#configure-oauth), then [register and verify the client](CONNECT_MCP.md#register-the-client). OAuth is optional and can be configured after installation without reinstalling. The transport runs separately from BoxWeave; a working controller does not prove that a cloud client can reach it.

## Existing installations

The unified installer reviews forward upgrades only on eligible existing
controllers; use `--fresh` to assert a clean host. An incomplete installation,
retirement or upgrade is never a fresh-install fallback. Preserve original manifests, receipts and journals. Historical
Legacy installations require the exact matching historical artifact and
[upgrade contract](../history/development/V1_GUIDED_UPGRADE_2026-11-21.md)
or [retirement contract](../history/development/V1_UNINSTALL_SH_OPERATOR_CONTRACT_2026-11-19.md);
neither is a current Scoped upgrade or repair path.
The current uninstaller refuses non-Scoped plan/apply/full/resume actions
before Host observation. An older interrupted retirement must keep its
original evidence and use its exact matching historical artifact. Completed
historical archive validation and separately reviewed purge remain supported;
this is not permission to execute an older installation's retirement.

If installation or maintenance fails, retain the original manifest, journal and evidence. Do not blindly reinstall, erase the ledger, weaken confinement or reset unrelated native resources.

The [historical detailed RC3–RC13 guide](https://github.com/vanishs/boxweave/blob/3165f8eedfad514ee4e5c733e7807d19ddbec2ee/docs/getting-started/MANUAL_INSTALL.md) is retained as historical reference, not a current recipe. [Developer documentation](../INDEX.md).

### Scoped retirement (requires #182)

Use the matching verified release/candidate wrapper and installed binary. Stop/delete all owned Boxes and revoke Peer/Forward claims through normal MCP operations first; settle outstanding originals using the supported recovery workflow. Current matching builds can review a complete exact owned drain (normal Peer/Forward, stop and Delete originals) before retirement; it refuses an unreleased UNKNOWN, incomplete or foreign native inventory and missing original Project/Profile preimage. An unlocked UNKNOWN stays historical evidence and is not itself a live drain lock. Review all destructive effects and preserve required backups first.

```sh
sudo sh uninstall.sh --scoped --plan
sudo sh uninstall.sh --scoped --full
```

For matching newer builds, the separately reviewed exceptional offline
retirement route can include eligible stopped, pinned Box-local UNKNOWNs
when the original impact, complete owned native inventory, quiescence and
archive continuity are proved. Normal settled drain is not a license to
discard UNKNOWN claims. Offline retirement remains destructive to the
reviewed owned resources and archives the original evidence; it is not
non-destructive controller-only removal. Follow its separate plan and
approval, not a force-unlock or an ordinary fresh installation.

With default Host Shares enabled, an exceptional offline archive additionally
requires the scoped Root lifecycle service to be stopped before the final
read-only review. This preserves exact original SQLite file fingerprints
while archiving. Stop only the Controller and its lifecycle service through
their normal service lifecycle; leave Incus and its guard running. Review
the exact stopped scope again before approval. The ordinary settled offline
drain plan does not require stopping the lifecycle service merely to freeze
SQLite's transient SHM index. Under exceptional archive approval, the
owned view is withdrawn only after exact native absence is proved; an
interrupted withdrawal resumes verification without replaying native Delete.
Operator-owned input directories are retained.


Interactive retirement reviews default to a compact summary; use the same read-only plan with `--details` for the full exact JSON, or `--summary` for compact redirected output. Redirected output retains full JSON by default. Review the exact plan and enter the displayed confirmation only if you intend to retire this controller. The controller and its scoped Root lifecycle service stop, original evidence is archived privately, the original native Project/Profile is restored, the owned quarantine ACL and exact guard are removed, and the owned controller files are retired. Incus, its bridge and unrelated native resources are retained. Never delete the original journal or bypass the guard manually.

On v1.2.0 and matching later builds containing #255, full and resume plans (including offline variants) expose an additive `snapshot_sha256` and `snapshot_action` binding the exact current local review, host and Project. A machine can compare a previously observed digest with the same read-only plan using `--expect-snapshot-sha256` and explicit `--project`; a mismatch refuses and prints the current review. The matching terminal action accepts the same optional freshness check before asking for independent local approval. The snapshot check alone is not approval or an access token. The original immutable review digest and durable receipt are unchanged. Resume requires the current snapshot, not the original plan's digest. Missing terminal is reported as OPERATOR_TERMINAL_REQUIRED, not a failed native retirement. Historical wrappers may not advertise these fields/flag.

For authorized local automation, the matching wrapper also accepts explicit
noninteractive approval for full retirement and resume. Obtain the full
read-only plan for the exact action and explicit Project. Review the effects,
require `ready: true`, and use all three exact digests from that plan:

```sh
sudo sh uninstall.sh --scoped --full --project "$PROJECT" --approve-local \
  --confirm-host-sha256 "$HOST_REVIEW" --confirm-review-sha256 "$REVIEW" \
  --expect-snapshot-sha256 "$SNAPSHOT"
```

Here HOST_REVIEW is host_machine_id_sha256, REVIEW is review_sha256 and
SNAPSHOT is snapshot_sha256 from the reviewed plan. For resume use
`--scoped --resume-plan` and `--scoped --resume` with the current resume
digests and the same explicit approval options. The offline variants
`--offline-plan/--offline-full` and `--offline-resume-plan/--offline-resume`
use their own matching reviews, without --scoped. The original terminal route
remains available. The same local Root requirement, exact scope, drift checks,
fences, durable receipts, archive and native postconditions apply to both.
Purge and drain cancellation also accept the same explicit `--approve-local`
digest route. The original terminal confirmation remains available. No
approval is implied by a successful plan.

Stopped-retirement ledger verification on builds containing #255 uses an exclusive, private disk-backed snapshot, not a direct SQLite read of the archived original. The capture budget is at most 1 GiB and one quarter of currently available /var/tmp filesystem space; actual identity, locking, schema, integrity and copy deadlines still apply. A busy source refuses rather than treating an active reader as permission to discard or change sidecars. Close legitimate local readers through their normal lifecycle and inspect the original again. Temporary copies contain private controller data, are created in a private directory and removed on normal completion; retain protected evidence and inspect interrupted local maintenance before any manual cleanup. The ordinary Doctor memory-aware capture is separate.

If interrupted, inspect the exact original audit and use `--scoped --resume-plan` then `--scoped --resume` instead of starting a new retirement. An unverifiable phase refuses and preserves the original evidence. No old scoped preimage reconstruction or migration is provided. Installed acceptance passed in [PR #182](https://github.com/vanishs/boxweave/pull/182).

### Completely erase retired controller data before a fresh install

A successful full retirement removes active controller state and owned Boxes, but deliberately leaves private retirement archives (including SQLite, historical command output and credential material). On a trusted local terminal, using the matching verified newer uninstaller containing this feature, separately review irreversible erasure:

```sh
sudo sh uninstall.sh --purge-plan --project "$PROJECT"
sudo sh uninstall.sh --purge --project "$PROJECT"
```

For authorized automation, apply the exact purge digests from that plan:

```sh
sudo sh uninstall.sh --purge --project "$PROJECT" --approve-local \
  --confirm-host-sha256 "$HOST_REVIEW" --confirm-review-sha256 "$REVIEW" \
  --expect-snapshot-sha256 "$SNAPSHOT"
```

On the same builds containing #255, the separate purge snapshot binds the exact original receipt and remaining path set, including whether a durable purge fence exists. A prior retirement/resume snapshot cannot approve or match purge, and a changed purge prefix requires a fresh review. The optional snapshot check does not replace the distinct erasure confirmation.

The erasure plan (full inventory with `--details`) lists only recognized, reviewed completed retirement archives, closed native preparation journals and the completed audit. It refuses active or unverified native/controller artifacts, nonempty owned Project inventory, unknown archive entries, symlinks and incomplete retirements. If interrupted, repeat the read-only purge plan and approve the same original purge; installation is blocked while the durable purge receipt survives. Do not treat a purge as a way to release outstanding operations or to bypass an installation safety check. It is ordinary file removal, not a guarantee of forensic erasure of disks, snapshots or independent backups.

For RC13, obtain the matching verified RC13 uninstaller for the original legacy retirement. Do not use the RC14 purge wrapper for that initial retirement. Clean up owned Boxes, Peer and Forward via MCP and let native retirement operations settle. A separately staged legacy Peer Root unit or its journals, if present, needs exact local original review; the current generic purge intentionally refuses these residuals rather than deleting an unverified root capability. Retain evidence if the original retirement refuses. Do not substitute the new reader on an old installed binary. Run the new purge only after verified full retirement. No automatic migration, arbitrary native cleanup, removal of Incus itself, dedicated OS account, images or external tunnel is performed. The next Scoped install requires its own fresh native preview and explicit approval; the existing bridge address range is preserved and actual foreign-resource scope conflicts or customized topology may block admission. The original RC13 Host may still use a /24 bridge rather than the /21 provisioned by a new Incus bootstrap.

### Current #191 candidate: maintenance preview and exceptional offline retirement

This maintenance capability is included in v1.3.0. The historical heading is retained for existing links. The unified observation-side preview is separate from executable approval.
For the matching verified wrapper and local installed scope:

```sh
sudo boxweave doctor --maintenance --summary
sudo sh uninstall.sh --maintenance-plan --project "$PROJECT" --retention retain
```

Select erase only to review that retention intent; the preview never
authorizes erasure. Use the exact maintenance-recheck digest interface
shown by the matching wrapper to check freshness. It is not a full-retirement
approval. Normal Scoped retirement uses its own full plan and confirmation.

The historical stopped Legacy route is not the current Scoped contract.
Scoped builds containing the #191 implementation have separate offline plan/full and original resume
plan/resume actions for a stopped Scoped installation. Exact reviewed
scope, original evidence, retained claims and native preimage are required;
active, foreign, incomplete or unverified installations refuse. Normal
full retirement and completed-data purge remain separate contracts.
P2 verified empty, settled and exact-original offline lanes, including
interrupted continuation; R1's exact N2 retained all 29 lanes. Do not
substitute a historical procedure or treat these fixture results as
authority for a particular Host. See [consolidation acceptance](../history/development/CONSOLIDATION_ACCEPTANCE.md)
and [historical H5](../history/development/PR188_H5_DELIVERY.md).

### Nested lifecycle compatibility

The following released compatibility contract is limited to the exact verified native policy; the historical heading preserves existing links.

For the exact reviewed unprivileged LXC generated service.d policy, Scoped
full retirement supports empty and running owned Box sets. Nested first-wave
guests inherit different Incus generator bytes: Ubuntu 24.04 keeps the
historical systemd-255 file, Debian 12 omits `PrivateNetwork=no`, and Debian
13 plus Ubuntu 26.04 add `ImportCredential=`. Only those exact hashes are
recognized. Fresh activation treats an empty `LoadCredential=` or
`ImportCredential=` list reset as a no-op only when the reviewed unit never
loads or imports credentials and D-Bus proves those lists are empty; Debian
12 systemd has no `ImportCredential` property. Doctor reports
LXC_SCOPED_RETIREMENT_REVIEW_REQUIRED; the local
uninstaller verifies the actual unit body, manager state, policy identity,
exact scope and original claims, and rechecks them during approved
retirement. Unknown or additional overrides remain blocked. No inherited
policy is removed or masked. The profile is a retirement compatibility
contract, NOT a runtime-hardening attestation or Legacy activation
exception. The existing LXC policy overrides NoNewPrivileges; that
remains a separate security observation.

Before installation, KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED means
only that the single recognized global policy's bytes were observed.
It is not proof of an effective unit, mapped container identity, runtime
hardening, or retirement readiness. Unknown/additional global overrides
receive the conservative warning. Local candidates must use the absolute
path to the actual regular binary and its exact digest (not a symlink).

Use the normal reviewed Scoped full plan and terminal approval; purge
remains separate. See [nested roundtrip evidence](../history/development/PR188_NESTED_ROUNDTRIP.md)
and [live retirement follow-up](../history/development/PR188_LXC_LIVE_RETIREMENT.md).

### Controller service protection in containers

BoxWeave requires effective NoNewPrivileges protection for its controller,
including the running process (NoNewPrivs=1). An inherited distribution
compatibility drop-in can override the service fragment. Fresh activation
restores the required setting only for the BoxWeave controller when the
observed ordered configuration supports that restoration. It verifies the
actual final value before starting the controller and verifies the process
after startup. The distribution generator and its global file are not
modified. If the effective configuration already meets the contract, no
extra file is needed. An unknown or conflicting setting is reported rather
than silently overwritten.

For an existing installation diagnosed with controller protection drift, use
the reviewed new candidate CLI (including before replacing the old binary).
Run its local root command `install-protection-plan -project PROJECT`.
It reports the effective configuration and runtime state separately. A
repairable configuration produces an exact review digest. During a local
maintenance window, stop the controller normally after ensuring its work is
settled, keep Incus and the Guard running, and repeat the plan. With the
same approved digest, use the candidate's `install-protection-apply`
command with `-project PROJECT -protection-review-sha256 DIGEST -approve-local`.
The operation writes only its fixed service-specific file, reloads systemd
and verifies the approved final configuration; it leaves the controller
stopped. Start the controller normally, then repeat the plan to verify
both configuration and actual running process. Use the normal installed
`upgrade-plan` and reviewed upgrade only after the protection is restored.
Do not remove inherited policy, change permissions to bypass a refusal, or
substitute a running service's healthy MCP response for actual protection.

The fixed managed drop-in is archived and removed with the exact reviewed
Scoped retirement; independently owned local files are retained. Use the
updated retirement implementation for installations containing this artifact.

### Forward-only controller upgrade (new baseline)

**LAN maintenance on the published baseline.** Use the matching wrapper in both directions. Layout v2 and `scoped-evolution-v1`
are required. Both builds normally declare `scoped-lan-v1`. The sole exception
is v1.7.1 from commit `05448a92d4e7e9566dc49215b4142c944ef205e5` with schema 10
paired with a newer schema 10 LAN build. Verify the release binary separately.

For this exception, settle pending operations, disable autostart and stop
every Box before planning. Keep them stopped throughout maintenance. On
published v1.7.1, ordinary `box_stop` and autostart-off `box_update` refuse
with `DEPENDENCY_REVIEW_REQUIRED` while a confirmed Peer grant or a live
Forward exists. Settle those dependencies with the installed v1.7.1 tools
before the ordinary stop. Revoking and creating a replacement changes
the original identity. A retained confirmed Peer on an already stopped
Box can also block ordinary start after downgrade to v1.7.1. Plan for
that limitation before choosing to downgrade. Do not substitute an out-of-band Incus stop for
that refusal. After the published LAN baseline is installed, a confirmed Peer grant
no longer blocks stop or autostart-off. On a pinned Box, ordinary stop and
start can retain confirmed TCP/UDP Forwards between Host loopback and
guest loopback. All live Forwards must qualify. Set autostart off before
creating them. A live Forward still blocks changing that setting or
requesting a restart. External, wildcard and Unix endpoints require
dependency review. Do not expect a listener while the Box is stopped.
A different Host process can occupy the port. Verify the application
response after start. Keep a retained Box stopped on the historical leg
and return to the newer candidate before starting it. Record which settings to
restore after verification. Review existing internet-enabled
Boxes for new access to the selected LAN. Include `--lan-uplink "$UPLINK"`
and any `--lan-protected "$PROTECTED"` in both `--upgrade --plan` and
the matching approval. Use `--downgrade --version v1.7.1` without LAN flags
for the reverse operation. Downgrade restores the historical ACLs and removes
the LAN guard and its configuration. A later upgrade requires fresh exit approval.
Never use the older wrapper to coordinate the transition. For interruptions use
the original status and resume procedure. Resume uses the original recorded
review; do not pass LAN flags on `--upgrade-resume`. An interrupted LAN
record publication leaves either no final `lan-boundary.json` or the
complete approved record; resume republishes only from that original.
Do not remove receipts or rules by hand.

The plan prints `lan_review_sha256` for the original network configuration.
Use the separate `upgrade_review_sha256` for approval. Changing the exit,
protected prefixes or network contract is outside this operation. Preserve
the original receipt if verification fails on resume. Schema 8/9 and pre-baseline filesystem
upgrades and downgrades are not supported across this boundary. Preserve existing state and native resources; do not
manually convert SQLite or delete an installation to force compatibility.
Host Shares remains available by default for new Boxes in the new layout.
See [Host Shares](HOST_SHARES.md) and the
[historical Layout v2 record](../development/FILESYSTEM_LAYOUT_V2_HOST_SHARES_PLAN.md)
for the earlier contract. After the baseline is published, subsequent
releases must declare and test their supported upgrade and downgrade
pairs. The private same-contract and adjacent-schema rehearsals do not
qualify any older published release.

A recovery-capable target can review a narrowly scoped forward upgrade with
one retained pre-lifecycle UNKNOWN Create, if the original native instance,
root volume, leases, references and lifecycle/discard journals are independently
verified absent and the original claims remain protected. No original is
settled, replayed or deleted during upgrade. Invoke the verified **target
binary itself** for both plan and apply, with the usual project, source-binary,
candidate checksum and approved review digest. The plan identifies the exact
retained original and binds its proof; the same evidence must remain unchanged
through fenced activation and postflight. After successful upgrade, inspect the
original and explicitly review discard separately if it is no longer wanted.
Matching newer same-schema targets can additionally review a bounded set of
distinct pinned stopped Boxes with independently verified quiescent Box-local
UNKNOWN power or limited configuration/metadata effects and missing original
native receipts. The exact complete set, identities, native configurations,
claims and original history remain protected and bound to review. A configured
GPU is not itself a blocker when the stopped configuration is independently
verified. Active work, shared or unproved effects, unsupported lineage and
other unresolved originals still block. This is not claim release or
permission to delete an affected Box.

For compatible installations prepared before RC18 introduced explicit snapshot
and backup capabilities, the forward witness recognizes the exact older
Project preparation record without rewriting it. The live Project must
still match the full current capability policy and all original scope,
profile, bridge, ACL and inventory checks. Unrelated drift is not accepted.
This observation-only compatibility does not change retirement approval.


The published Schema 10 / Layout 2 lineage is `scoped-evolution-v1`.
v1.8.0 was the first published release of that fresh-install boundary;
the [current stable record](../../CURRENT_STABLE_RELEASE.md) identifies the published release. v1.7.0 and earlier are excluded. Only
explicitly recognized post-baseline source/target pairs are eligible for
reviewed maintenance. A published version number alone does not qualify a pair.
The migration framework and historical schema definitions remain available
for future engineering, not as permission to migrate pre-baseline ledgers.
Unproved or shared effects and incomplete originals remain blockers.
Use the exact verified target wrapper and binary; no automatic startup
migration, Incus reinitialization, guest restart or credential replacement
is authorized.

The repository's matching newer `install.sh` is a thin checkout launcher
requiring `scripts/install_core.py`; the published Release asset is
self-contained and independently verified. Do not download a raw checkout
launcher by itself for standalone host installation. Use the matching
Release asset, or generate a standalone wrapper from an exact candidate
checkout as described in the [developer guide](../development/README.md#installer-and-uninstaller-source).

#### Normal upgrade with install.sh

Download and verify the target release's `install.sh` as shown in the [quick start](QUICK_START.md#1-download-and-verify). The version argument explicitly selects the target, including a published RC. A matching unified wrapper without a version argument follows the stable selector.

```sh
sudo sh install.sh --upgrade --plan --version "$RELEASE"
sudo sh install.sh --upgrade --interactive --version "$RELEASE"
```

The plan is read-only with temporary verified candidate acquisition. The wrapper prints the source/target, review digest, blockers and Project. Review them before entering the displayed terminal confirmation; no approval is inferred. An eligible exact same build is a verified no-op. A downgrade without explicit `--downgrade`, equal-version different build, unknown lineage, incomplete original or conflicting flags refuses. A matching coordinator admits reviewed same-schema downgrades with an exact target and explicit intent; the newer installed coordinator remains in charge until completion. Changed-schema, project and delivery-unit downgrade routes require separate compatibility proof. Check the installed pair; publication of v1.8.0 and v1.9.0 does not by itself qualify every transition.

For automation without a trusted interactive terminal, preserve the exact host and upgrade review digests printed by the plan:

```sh
PROJECT="user-$(id -u boxweave)"
HOST_REVIEW=REPLACE_WITH_REVIEWED_HOST_MACHINE_ID_SHA256
UPGRADE_REVIEW=REPLACE_WITH_REVIEWED_UPGRADE_REVIEW_SHA256
sudo sh install.sh --upgrade --apply --version "$RELEASE" --project "$PROJECT" \
  --confirm-host-sha256 "$HOST_REVIEW" --upgrade-review-sha256 "$UPGRADE_REVIEW"
```

Use the same verified release or the same approved local candidate (`--local-binary /absolute/path --sha256 SHA256` instead of `--version`). Fresh approval digests and OAuth options cannot authorize upgrade. After `UPGRADE_COMPLETE` (or `UPGRADE_EXACT_NOOP`), check the actual authenticated client and rediscover its tools when needed. Local Doctor is not proof of remote authorization.

If interrupted, the same wrapper has a no-download original-transaction route:

```sh
sudo sh install.sh --upgrade-status
sudo sh install.sh --upgrade-resume --project "$PROJECT" \
  --confirm-host-sha256 "$HOST_REVIEW" --upgrade-review-sha256 "$UPGRADE_REVIEW"
```

Resume requires the exact original review and protected staged candidate (or the exact installed target in finalization). Do not pass a new version/local binary or LAN exit flags on resume; the original recorded review remains authoritative. For missing stage bytes, unavailable original executable or unresolved original evidence, use the [exact original CLI recovery procedure](../process/DOCTOR_RECOVER.md#upgrade-interruption-before-candidate-publication). Never retry a new install or erase the original. The wrapper does not automate pre-activation cancellation. A host reboot
during a committed but not yet activated schema change is not qualified for
every phase: the strict Guard may refuse native startup. Preserve the
original and seek local diagnosis; do not bypass the Guard, edit SQLite,
or activate a different candidate to make progress.

#### Explicit reviewed downgrade

Use the newer wrapper for a candidate pair that shares the LAN baseline.
For example, with a verified older candidate and its published digest,

```sh
sudo sh install.sh --downgrade --plan --project "$PROJECT" \
  --local-binary "$OLDER_BINARY" --sha256 "$OLDER_SHA256"
sudo sh install.sh --downgrade --interactive --project "$PROJECT" \
  --local-binary "$OLDER_BINARY" --sha256 "$OLDER_SHA256"
```

For automation, replace `--interactive` with `--apply` and supply
`--confirm-host-sha256` and `--upgrade-review-sha256` from that plan.
If interrupted, inspect `--upgrade-status` before using `--upgrade-resume`
with the original approvals. Do not select another target during resume.

The newer executable coordinates both directions. A
downgrade is an explicit reviewed conversion, not an automatic rollback.
For a supported release pair use the matching newer wrapper with
`--downgrade --plan` and `--downgrade --apply`, selecting the exact older
target. The private candidates exercise same-contract and test-only changed-schema
reversal; there is no supported released pair yet. Every future supported
pair must independently prove its exact forward/reverse route, preservation
and refusal. A changed filesystem, Project or unit contract requires its
own reviewed transformation and qualification.

#### Advanced local CLI

For an eligible existing controller, download the exact matching architecture binary and SHA256SUMS, verify both against the release record, and stage the binary as a reviewed root-owned regular file. Set CANDIDATE to that absolute path, SHA256 to its independently verified digest, PROJECT to the actual confined Project and REVIEW to the exact review SHA printed by the plan. The corresponding operator commands are:

```sh
sudo "$CANDIDATE" upgrade-plan -project "$PROJECT" -source-binary "$CANDIDATE" -expect-sha256 "$SHA256"
# For the v1.7.1 LAN transition, also pass the reviewed -lan-uplink and optional -lan-protected on plan and apply.
# Inspect the plan and all blockers; set REVIEW only from this exact reviewed plan.
sudo "$CANDIDATE" upgrade-apply -project "$PROJECT" -source-binary "$CANDIDATE" -expect-sha256 "$SHA256" -upgrade-review-sha256 "$REVIEW" -approve-local
# Resume uses the original recorded review. Do not pass -lan-uplink or -lan-protected.
sudo "$CANDIDATE" upgrade-status -project "$PROJECT"
/usr/local/bin/boxweave build-info
sha256sum /usr/local/bin/boxweave
```

The local `boxweave upgrade-plan` command is read-only; pass the exact project, candidate path (`-source-binary`) and digest (`-expect-sha256`). Review all blockers and the printed review SHA. The matching `upgrade-apply` also requires `-upgrade-review-sha256` and `-approve-local`. The coordinator fences MCP and local writers, stops only the controller and its Root lifecycle helper, retains the active Guard and Incus, and activates the exact newer binary. Ordinary upgrades have control-plane downtime, not an intended guest restart. After successful activation, verify the running build and the authenticated MCP client. A new X in `1.X.Y` indicates MCP contract changes; rediscover tools as needed, whereas a Y-only change normally preserves the catalog. Candidate iterations can change the contract even with the same numeric core. Follow [versioning and client refresh](../process/VERSIONING.md#mcp-client-refresh-after-upgrade); the version number alone does not establish forward eligibility. Review `upgrade-status -project ...` using the exact original newer coordinator after interruption (the installed binary may be the older endpoint); `upgrade-resume` requires the same project, original review SHA and explicit local approval. It resumes the same forward target from the protected staged candidate. Never remove the original receipt or substitute a candidate to make progress. A blocked pre-activation original can be explicitly cancelled with `upgrade-cancel-before-activation` and the same reviewed identity only if no artifact activation has begun. No cancellation returns a replaced version to an older build.

A forward review reports active native operations even if no BoxWeave original is pending. For `UPGRADE_NATIVE_OPERATIONS_ACTIVE`, inspect `sudo incus operation list --project <reviewed-project>` and the exact operation with `incus operation show`. A disconnected interactive shell may still be running. Finish the session or, only after verifying its purpose and obtaining local authority, cancel that exact native operation. Do not automatically cancel sessions or expose operation metadata, environment or WebSocket credentials. If no upgrade receipt exists, obtain a fresh plan; if an original remains in DRAINING or a later phase, preserve it and use its reviewed `upgrade-resume` only after resolving the blocker. A successful plan is an observation, not a reservation; fenced checks still refuse new activity or unverified continuity.

RC21-to-1.0.0 forward upgrade has passed on the exact accepted isolated amd64 L1 candidate ([original evidence](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372673331)); do not infer universal host qualification. Unsettled originals, unstable or oversized diagnostic captures, unverified effective service overrides or changed native state can block. The current Guard dependency and ordinary upgrade availability are separate contracts. The candidate now distinguishes verified boot epochs from durable native structure. A different boot epoch can permit exact-original continuation only after independent identity, guard, ACL, Forward, ledger, external-state and expected boot-power verification. Same-boot runtime drift remains a refusal. COMPLETE reports both original and final native witnesses, so a reboot is not described as uninterrupted runtime. Consult the exact-source acceptance record for the scope of interruption verification. Preserve the original receipt and seek exact local diagnosis, not a downgrade. See the [integrated candidate evidence](../history/development/UNIVERSAL_DEPLOYMENT_LIFECYCLE_P3.md).


### Private Artifact delivery directory

Normal fresh activation and supported forward upgrade provision
/var/lib/boxweave/delivery, mode 0700 and owned by the dedicated service
identity. Existing compatible directories and their contents are
preserved; conflicting ownership, modes or aliases are refused.
Use the verified target candidate as the forward coordinator (the normal installer wrapper does this). An older installed coordinator may not recognize the target's new migration requirements. A forward review from the exact legacy canonical controller unit includes
delivery_unit_sha256 for the narrowly defined ReadWritePaths addition.
The original upgrade fence, manifest, source unit and overlays remain
verified; activation records the exact new unit digest before startup.
Other unit changes are not authorized. Delivered data is intentionally
outside controller retirement and purge inventory. See
[Artifact handoff](ARTIFACT_HANDOFF.md).

### Optional hardware grants

Starting with v1.11.0, follow [device opt-in and upgrade preparation](DEVICES.md) after install. Discover the actual restricted Project and record its settings before granting exact sources. No additional MCP listener or guest privilege switch is required.
For a layout 2 forward upgrade with default Shares and no schema, Project or LAN
migration, the new planner accepts complete, valid device grants. Keep
the devices attached. Check the target installer with `--upgrade --plan`
first. Both Project settings and instance devices must stay unchanged
through apply. The plan binds `device_project_sha256` and
`device_structure_sha256` when carrying grants forward. Re-plan on drift.
No hardware is opened or reauthorized by this check.
For an incomplete grant, compare the named restriction and allowlist.
For an assignment error, compare local and expanded device settings with
the allowlist. Never broaden permissions just to pass preflight.
A retained local original alone does not require unlock. Check blockers
separately and never replay an uncertain effect.
For older planners, repair or retirement, detach devices and restore
the exact recorded Project policy, including originally absent keys.
