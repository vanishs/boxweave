# Match guidance to the actual installation

Use this reference when a target/build changes, a needed capability is unfamiliar, or observed tool behavior conflicts with guidance. Reuse already-known applicable evidence on routine tasks.

1. Bind the intended endpoint and installed build/commit (from `host_status` when available), the affected tool's actual exposed schema, and any original Operation. A client connector name, tool count or database schema version is not a public contract fingerprint.
2. Distinguish an older installation, optional or unavailable result, stale client tool cache, wrong target, outdated skill copy, changed behavior and actual refusal. A missing field is not zero or automatically unsupported. A schema alone is not proof of semantics, authorization, readiness or execution.
3. Consult the matching official source/release for the affected behavior if needed. If the client can rediscover tools, use its supported refresh/reconnect route for an evidenced cache mismatch; verify the resulting definitions. Do not assume refresh is instantaneous or requires new credentials. If exact source/discovery is unavailable, use only supported evidence and leave uncertain behavior unresolved.
4. Use a supported equivalent operation only when it preserves the user's intent and applicable constraints. Do not synthesize missing fields, bypass refusals, automatically upgrade/reinstall, or retry an uncertain mutation. Recover original effects before dependent actions. Report precise limitations and continue independent work.
5. When already leaving a useful note, optionally include affected asset, known guidance source, installed build, tool/field, original evidence and result. No per-use record or automatic BDH invocation.

## Find authoritative documentation

In a checkout use the matching source's documentation. Without one, use the official repository at [BoxWeave](https://github.com/vanishs/boxweave) and select the exact installed commit or verified release, not the latest branch merely because it is newer. For example, the official URL shape is `https://github.com/vanishs/boxweave/blob/COMMIT/docs/design/MCP_TOOL_CONTRACTS.md` (replace COMMIT with the observed, verified source identity). The relevant paths are:

| Need | Path at the matching source |
| --- | --- |
| Capabilities, examples and setup | `docs/product/PRODUCT.md`, `docs/getting-started/USE_BOXWEAVE.md`, `docs/getting-started/CONNECT_MCP.md` |
| Tool inventory and precise behavior | `docs/design/MCP_TOOLS.md`, `docs/design/MCP_SCHEMA.json` if present, `docs/design/MCP_TOOL_CONTRACTS.md` |
| Instance-local user metadata | `docs/design/MCP_TOOL_CONTRACTS.md#instance-local-user-metadata`; use the matching schema, not tool count or database version, to establish support. |
| Original effects, permissions and network | `docs/design/OPERATIONS.md`, `docs/design/SECURITY.md`, `docs/design/NETWORK.md` |
| Device passthrough and hardware grants | `docs/getting-started/DEVICES.md`, `docs/design/MCP_TOOL_CONTRACTS.md#box-devices` |
| Independent Volume backup, portability and direct files | `docs/design/MCP_TOOL_CONTRACTS.md#independent-volume-portability` |
| Sealed Artifact delivery to Host or independent recipient | `docs/getting-started/ARTIFACT_HANDOFF.md` |
| Controller maintenance and client refresh | `docs/process/DOCTOR_RECOVER.md`, `docs/getting-started/MANUAL_INSTALL.md`, `docs/process/VERSIONING.md` |

Older sources may not have a generated schema file; use actual available discovery and older applicable contracts. An absent documentation file does not establish absence of the capability. If offline, the skill and its local references support familiar tasks with the available actual tool definitions; for unsupported or unverified semantics, report the limitation rather than guessing.

A distributed copy should be associated with its immutable source commit or archive identity, independently of the server version. Replacing it is an explicit client-supported update, not an automatic action taken by this skill.

For the clean compatibility baseline (see `docs/getting-started/RELEASE_COMPATIBILITY.md` at the matching source), distinguish fresh installation from reviewed maintenance. Do not recommend an in-place upgrade or downgrade across the Schema 10 boundary. After publication, use only explicitly supported released pairs and matching wrappers; verify discovery again after a real maintenance transition. The current source catalog replaces historical port-forward names with endpoint-forward names; do not guess that a cached client or an older installed server exposes the new contract.
