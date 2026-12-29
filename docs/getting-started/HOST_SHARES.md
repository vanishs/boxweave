# Host Shares (Filesystem Layout v2)

Host Shares is a default feature of published Layout v2 installations,
including v1.8.0, v1.9.0 and v1.10.2, not an additional MCP tool or enable switch.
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
    V --> B["Box /mnt/shares<br/>Read-only"]:::workspace
    classDef controller fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef workspace fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef client fill:#eaf1ff,stroke:#91a8ce,color:#243953
    classDef endpoint fill:#fff1df,stroke:#d4a36c,color:#744717
```

For example, an operator can publish a reviewed reference dataset into the input for an analysis Box. The agent reads it in the guest and writes generated reports to a separate guest path or independent Volume. This does not authorize arbitrary Host filesystem access, and Host input is not included automatically in a root backup. See [dataset recipe](PROJECT_RECIPES.md#3-work-on-a-dataset-without-granting-host-filesystem-access).

## Publish selected data

The local Host operator owns publication. The three fixed paths for an
exact Box generation are:

| Path | Purpose |
| --- | --- |
| `/var/lib/boxweave/shares/input/UUID` | Root-controlled writable input, private parent |
| `/var/lib/boxweave/shares/views/UUID` | BW-managed readonly publication; never write or mount here |
| `/mnt/shares` | Read-only view inside that Box |

Obtain the exact current UUID from the owned Box inventory, not the name.
Use the input only for that generation. Ordinary files and directories
placed there are visible without copying a separate view. A trusted Host
operator can also bind a selected directory or regular file onto a
matching entry **below** the input root. Existing filesystem permissions
still apply. Do not change owner/mode of the generation root, mount over
the root, use symlinks as mount targets, stack mounts, or mount directly
into the view. Only publish data that the intended Box is allowed to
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

The view is not a writable Volume, a backup destination or an IPC sandbox.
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
