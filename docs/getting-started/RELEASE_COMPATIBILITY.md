# Release compatibility and choosing documentation

[Quick start](QUICK_START.md) · [Installation](MANUAL_INSTALL.md) · [Connection](CONNECT_MCP.md) · [Usage](USE_BOXWEAVE.md)

This guide retains the published v1.3.0 comparison as historical feature evidence and records the current source compatibility boundary. When installing, upgrading or asking an agent to use a feature, keep these version identities separate:

| Identity | Where to check | Meaning |
| --- | --- | --- |
| Published release | [GitHub Releases](https://github.com/vanishs/boxweave/releases), exact tag and asset checksums | What is available for explicit version-pinned installation |
| Recorded stable distribution and default installer selection | [CURRENT_STABLE_RELEASE.md](../../CURRENT_STABLE_RELEASE.md), [V1_PUBLISHED_RELEASE](../../V1_PUBLISHED_RELEASE) | Verified release closeout record and what an unpinned installer selects |
| Source checkout | Exact branch or tag, [VERSION](../../VERSION), [MCP schema](../design/MCP_SCHEMA.json) | What that checkout implements, not necessarily what is installed |
| Installed controller | Authenticated host_status and tools/list; local build-info and installation manifest | The build the client actually operates; native eligibility still depends on the host |

During publication, public assets may become visible before metadata closeout updates the installer selector. To install an intended exact published release, pin its verified tag rather than relying on an omitted --version. Do not manually edit the repository's release metadata.

## Feature compatibility

The comparison below is based on exact published sources, not a moving Latest label. Native feature support, storage, permissions and compatibility still require target-specific verification.

| Capability | [v1.2.0](https://github.com/vanishs/boxweave/tree/v1.2.0) | [v1.3.0](https://github.com/vanishs/boxweave/tree/v1.3.0) |
| --- | --- | --- |
| Public MCP tools | 37 | 37; additional actions, fields and behavior |
| Box lifecycle, Exec, file tools, images, root snapshots and backups | Supported within matching contracts | Supported |
| Independent Volume create/copy/resize/attach/detach and snapshots | Supported | Supported |
| Independent Volume backup, archive export/import, detached file access | Not in the released Volume schema | Supported on eligible native installations |
| Local credential inventory and revocation | Paged inventory supported | Supported |
| Native Artifact delivery to controller Host | File-kind Artifact | File-kind and eligible exported volume_backup, existing 128 MiB delivery limit |
| GPU configuration | Conditional native capability | Conditional native capability |
| Prepared Project compression defaults | Earlier preparation policy | Fill absent backup/image compression preferences with zstd; preserve explicit settings |
| Project syscall interception | Earlier preparation policy | Fill absent Project permission with allow; individual options still opt-in, preserve explicit Project settings |

See exact [v1.2.0 MCP schema](https://github.com/vanishs/boxweave/blob/v1.2.0/docs/design/MCP_SCHEMA.json) and [v1.3.0 MCP schema](https://github.com/vanishs/boxweave/blob/v1.3.0/docs/design/MCP_SCHEMA.json). Tool count alone does not identify feature support. Inspect action enums, nested parameters and relevant native requirements. Refer to [installation defaults](MANUAL_INSTALL.md#project-interception-default), [Volume workflows](USE_BOXWEAVE.md#choose-the-right-storage-primitive), [Artifact delivery](ARTIFACT_HANDOFF.md) and [GPU usage](USE_BOXWEAVE.md#use-a-shared-gpu-matching-gpu-capable-build).

## Newer source contract (not a published release claim)

PR [#283](https://github.com/vanishs/boxweave/pull/283) adds instance-local
`user_metadata` and exact `user_metadata_filter` without adding tool names or
a production SQL label table. At that historical revision the production schema was 8. It also
introduces a reusable reviewed migration framework (the Schema 9 example is
test-only), target-driven Project evolution, thin checkout installer launchers
and narrowly reviewed maintenance with retained Box-local UNKNOWNs. These
capabilities require matching installed binaries and wrappers; do not infer
availability from a source branch or the unchanged tool count. See the
[metadata guide](USE_BOXWEAVE.md#organize-workspaces-with-user-metadata-matching-newer-build)
and [maintenance contract](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline).
The published Stable record remains the distribution authority.

PR #296 establishes the Schema 10 / Layout v2 filesystem and database
formats. PR #301 defines the subsequent fresh compatibility lineage
`scoped-evolution-v1`, explicitly excluding v1.7.0 and earlier even if
their schema/layout numbers match. The first formal release in that
lineage requires fresh installation. Existing installations must not be
silently converted, adopted or deleted.

The private current-source candidates have completed installed
same-contract and Schema 10 → 11 → 10 round trips, retaining live owned
resources and original records. Schema 11 is test-only, not a published
format. File-layout, Project and Host-unit transformations require
specific evidence for any future release pair that changes those
contracts; source probes are not installed release qualification. An
unexpected host reboot mid-transition is not qualified for every phase.
Historical routes are reference evidence, not the current acceptance
matrix. The [exact published Stable record](../../CURRENT_STABLE_RELEASE.md)
remains authoritative; publication of this new baseline is separate.

The new source replaces the three legacy flat port-forward tools with
`endpoint_forward_create`, `endpoint_forward_list` and
`endpoint_forward_delete`, using independent listen/connect endpoints.
It does not expose compatibility aliases. The unchanged total tool
count is not an API compatibility promise. For a user workflow, see
[Endpoint Forward examples](MCP_WORKFLOWS.md#preview-a-guest-service-with-endpoint-forward-matching-new-baseline)
and [network policy](../design/NETWORK.md#native-forwarding). Refresh
client discovery after installing a supported version.

## Before upgrading

1. Read the matching [forward upgrade contract](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) and verify the installed identity and actual target release.
2. Review the original plan for the exact Project, native prerequisites, unresolved operations and historical preparation requirements. A compatible schema version alone does not imply an eligible upgrade.
3. Protect important data according to its own lifecycle. Root backups, independent Volume archives and controller disaster recovery are distinct.
4. Use the matching verified installer and explicit release tag. After completion, check local Doctor, authenticated host_status, tool discovery and an appropriate workload. See [client refresh](../process/VERSIONING.md#mcp-client-refresh-after-upgrade).

No automatic rollback, unreviewed downgrade, adoption of foreign resources, or universal archive-format compatibility is implied. In particular, older consumers must not be assumed to accept zstd root archives emitted by newer controllers. Existing explicit compression settings remain authoritative; existing archives are not recompressed.

For a feature absent from installed discovery, first verify controller identity and version, then decide whether the matching forward upgrade is appropriate. A client-side cached schema can also be stale. Do not send guessed arguments to an older build.
