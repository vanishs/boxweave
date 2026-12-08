# Permanent v1 product boundary

BoxWeave is a deliberately small agentless MCP control plane for owned Linux containers. The [public MCP catalog](../design/MCP_TOOLS.md) and local operator maintenance are the current surface; read [status](../STATUS.md).

- One Go controller per layer, official MCP/Incus SDKs, restricted nonroot runtime, SQLite ownership/operations. No foreign adoption, general Host shell/files or administrator passthrough.
- One explicitly authorized management capability per independently revocable Actor. No admin/viewer roles, application permission scopes, generic RBAC or per-Box delegation. Local HTTP, operator-owned HTTPS/Tunnel.
- The allowed guest, file, resource and recovery surfaces are described in [scope](../product/SCOPE.md) and [MCP contracts](../design/MCP_TOOL_CONTRACTS.md). Git/build/test and Task Checkpoint are client/guest work.
- Network authority is limited to the owned directional peer and native forward contracts in [network](../design/NETWORK.md). No arbitrary network editor, custom proxy, Caddy, DNS or website routing.
- Installation and maintenance through the target controller's host-local operator interface (including its containing Box in a nested lab), plus evidence-bound Doctor/Recover. The existing MCP operation_recover supports reviewed Project repair and eligible UNKNOWN Create abandonment; unsupported uncertain repair remains refused or locally reviewed. Conversation consent is not backend-verifiable trusted approval. No generic unlock or replay.
- The fixed nonroot host-local Artifact export command copies an exact reviewed sealed file into the independently provisioned private delivery directory of that local service identity. It adds no MCP Host-file authority, automatic cross-Layer routing, credential grant, general Host path selection or installation action.
- [BoxWeave-on-BoxWeave](../design/NESTING.md) is a normal development route with independent controllers at any supported depth, not recursive orchestration or guaranteed hostile isolation.
- Host lifecycle and matching installed lineage follow the [installation and maintenance contract](../getting-started/MANUAL_INSTALL.md#existing-installations). Stable release requires separate [release authorization and evidence](../process/RELEASE_OPERATIONS.md).

Owned images, Clone, root snapshots, portable Backup/Import, independent volumes, sealed Artifacts and bounded log/metrics reads are implemented within the public catalog. Root-only backup/snapshot semantics do not imply independent volume protection or arbitrary native resource adoption. See [scope](../product/SCOPE.md), [defaults](DEFAULTS.md) and [historical decisions](../history/README.md).
