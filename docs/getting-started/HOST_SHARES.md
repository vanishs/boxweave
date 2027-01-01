# Host Shares (Filesystem Layout v2)

Host Shares is a default feature of published Layout v2 installations,
starting with v1.8.0. It does not require an additional MCP tool or enable switch. Since v1.11.0, the operator can explicitly publish writable children under the same guest root.
Check the installed version before using this guide. New Boxes created by
a compatible fresh installation receive an initially empty
generation-specific share. Existing Boxes keep their original devices.
Clone, image and backup import receive their own new share, not the source
Box's authorization. Historical v1.6.0 Forward notes remain in the
[Layout v2 record](../development/FILESYSTEM_LAYOUT_V2_HOST_SHARES_PLAN.md).

```mermaid
---
config:
  flowchart:
    nodeSpacing: 24
    rankSpacing: 27
    curve: linear
    diagramPadding: 8
---
flowchart LR
    I["Host input<br/>Selected data"]:::data --> V["Managed view<br/>Read-only"]:::controller
    V --> B["Box /mnt/shares<br/>Read-only root"]:::workspace
    W["Host rw input<br/>Explicit writable entries"]:::data -->|Selected writable children| V
    classDef controller fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef workspace fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef client fill:#eaf1ff,stroke:#91a8ce,color:#243953
    classDef endpoint fill:#fff1df,stroke:#d4a36c,color:#744717
```

For example, an operator can publish a reviewed reference dataset into the input for an analysis Box. The agent reads it in the guest and writes generated reports to a separate guest path or independent Volume. This does not authorize arbitrary Host filesystem access, and Host input is not included automatically in a root backup. See [dataset recipe](PROJECT_RECIPES.md#3-work-on-a-dataset-without-granting-host-filesystem-access).

## Publish selected data

The local Host operator owns publication. The fixed paths for an
exact Box generation are:

| Path | Purpose |
| --- | --- |
| `/var/lib/boxweave/shares/input/UUID` | Root-controlled writable input, private parent |
| `/var/lib/boxweave/shares/rw/UUID` | Private operator input for writable children |
| `/var/lib/boxweave/shares/views/UUID` | BW-managed publication, read-only root; never write or mount here |
| `/mnt/shares` | Read-only root with optional writable children |

Obtain the exact current UUID from the owned Box inventory, not the name.
Use the input only for that generation. Ordinary files and directories
placed there are visible without copying a separate view. A trusted Host
operator can also bind a selected directory or regular file onto a
matching entry **below** the input root. Existing filesystem permissions
still apply. Do not change owner/mode of the generation root, mount over
the root, use symlinks as mount targets, stack mounts, or mount directly
into the view. Only publish input data that the intended Box is allowed to
read. A nested Host is relative to its controller, not an inherited
grant from the outer Host.

The existing Root lifecycle service observes mount topology changes,
clones supported directory/regular-file child mounts readonly/nosuid/nodev,
and publishes them parent-first; removals are child-first. This is
eventual synchronization, not an instantaneous promise. Ordinary file
edits are visible through the underlying shared object. Stop/start does
not revoke the Host input. Removing the input bind withdraws the
corresponding published child after synchronization; any underlying
placeholder is visible again. Previously opened handles or copied data
cannot be recalled by unmounting.

The view is not a managed Volume, a backup destination or an IPC sandbox.
Do not expose sensitive Host paths, privileged sockets or credentials.
Pathname Unix sockets can carry live IPC despite readonly mounting. The
native Project prefix grant is not per-Box isolation against a native
Project administrator. See [security](../design/SECURITY.md).

## Observe and troubleshoot

From the actual controller Host, run the read-only local commands:

```sh
sudo boxweave shares-status -project user-1001
sudo boxweave doctor --summary
```

Replace the example Project with the exact installed Project. Status
reports policy, `default_for_new_boxes`, managed-only Box count, shared
generation UUIDs, legacy mount conflicts and unsettled originals. A
successful status verifies the recorded policy, exact native/ledger/Root
lineage, fixed namespace and current published mount convergence. It is
not a grant, write probe or universal health guarantee. Doctor reports
`shares_observation` and, when observed, `shares`. Nonroot Doctor cannot
inspect root-private inputs and records that coverage limit.

A changing input mount tree or a concurrent lifecycle operation can
temporarily defer observation. Inspect the existing Root lifecycle service
journal for SHARES_CHILD_SYNC_DEFERRED / SHARES_WATCH_DEFERRED and the exact
status error. SHARES_CHILD_SYNC_PENDING means a safe current publication
has not yet caught up with input topology. Never repair an uncertain
identity by editing native devices, replacing the publication or removing
original receipts. For child mount publication the kernel must support
the detached readonly mount and non-reusable mount identity primitives;
unsupported states are refused rather than made writable. Ordinary files
can be used without child mount publication. Reboot restoration relies on
the original verified generation and the operator's actual source mounts;
external mounts must be established again by their operator if not
persistent. Shares does not persist arbitrary mount commands.

## Lifecycle and data retention

Deletion withdraws the exact generation publication, but retains the
operator input and its source mounts/data. A new Box, even with the same
name, uses a different UUID and empty input. Root Snapshot/Backup/Image
and portable import concern root disk data, not mounted Host input or
external Volume contents; files explicitly copied into the guest root
are root data. Snapshot restore leaves the existing input independent.
Managed Volumes remain available at disjoint guest paths.

Reviewed normal full uninstall retires owned Boxes, withdraws verified
views and restores the original native configuration while retaining Host
inputs and sources, Incus and the private retirement archive. The separate
purge review excludes Shares and external sources. The separately reviewed
exceptional offline archive of an eligible stopped owned original requires
the Controller and Root lifecycle service stopped, exact archive continuity
and native absence before withdrawing a view. Unsupported or unverified
states still refuse. Fresh reinstall requires no published views; trusted
retained UUID input directories remain opaque operator data, not new Box
identities or automatically republished shares. New Create refuses old
generation paths or journals. Preserve retained data and use the matching
[reviewed maintenance procedure](MANUAL_INSTALL.md) rather than recursively
deleting the Shares tree to satisfy a check.

[Development evidence](../development/FILESYSTEM_LAYOUT_V2_HOST_SHARES_PLAN.md#current-delivery-status)
records the actual installed nested acceptance and its scope.

## Writable entries under the same guest root

Requires a matching writable-Shares build (published v1.11.0 or later). The older read-only path remains valid.

The local administrator selects the access mode by placing each top-level
entry in exactly one private input. The existing input is always read-only
in the Box. A regular file, directory or top-level bind in rw/UUID appears
at /mnt/shares under its original name with write access subject to native
permissions. No separate guest path, grant file or MCP tool is needed.

Example in a root shell with a verified current generation and a dedicated
ordinary source directory. Stop the Box before making access changes.

```bash
set -eu
uuid=REPLACE_WITH_VERIFIED_UUID
base=/var/lib/boxweave/shares
test -d "$base/input/$uuid"
# For existing Shares generations only, create missing private roots once.
if [ ! -e "$base/rw" ]; then mkdir -m 0700 "$base/rw"; fi
if [ ! -e "$base/rw/$uuid" ]; then mkdir -m 0755 "$base/rw/$uuid"; fi
mkdir -m 0755 "$base/input/$uuid/reference"
mkdir -m 0755 "$base/rw/$uuid/media"
mount --bind /srv/media "$base/rw/$uuid/media"
```

Wait for shares-status convergence. Check the exact published child with
`findmnt --mountpoint "$base/views/$uuid/media" -o TARGET,VFS-OPTIONS`.
Verify rw,nosuid,nodev and the intended source before starting the Box.
Check /mnt/shares/reference rejects writes. Verify edits as the actual
application account. Map its UID/GID using the instance init process's
uid_map and gid_map. Grant only the necessary ACLs on the source and
default ACLs for new files. BW never changes source ownership or mode.
Any actor able to execute inside the Box may be able to alter or delete
shared data. Back it up separately. Do not share privileged sockets,
credentials or aliases of read-only data.

Keep both generation roots root-owned and mode 0755 beneath private 0700
parents. Never mount over them. New generations have both inputs.
Each writable name reserves a matching tagged empty mount target in input.
Leave these targets and BW user xattrs untouched. The Shares filesystem
must support user xattrs for RW. Do not use duplicate names, symlinks,
special files or nested mounts in rw. Invalid inventory blocks publication
and can withdraw other writable entries for that generation. The Root
lifecycle service stays running, including across restart, and retries
after the operator repairs the input. Use a directory for applications
that replace files by rename, since the guest root is RO.

To revoke, stop the Box, unmount any external bind from rw, then move the
ordinary entry outside rw or remove the empty mountpoint with rmdir.
An underlying entry left behind is itself a writable input. Wait for
shares-status and verify withdrawal before reusing a name. Open handles
are not recalled by unmount. Changes are asynchronous. Ordinary entries
persist on disk. Restore external binds through Host configuration before
Box startup. Verify the actual source after reboot. Deletion retains both
inputs and a new generation does not inherit them. Withdraw RW entries
before moving to a build that requires all children to be read-only.
