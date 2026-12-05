# v1 versioning and publication

Read [current status](../STATUS.md), [VERSION](../../VERSION) and [stable selector](../../V1_PUBLISHED_RELEASE). VERSION, merged code and built artifacts are not publication. RC publication is not stable v1 or deployment authorization.

## Owner-approved version convention (2026-12-02)

BoxWeave uses three numeric components, `1.X.Y`, with standard SemVer syntax and precedence. The meaning of Minor is deliberately MCP-contract-oriented rather than a generic feature counter; this is a BoxWeave-specific release policy, not a claim of strict SemVer compatibility for every public API change.

| Component | When to increment |
| --- | --- |
| Major (`1`) | Major product architecture changes or fundamental incompatibility; a transition to 2 requires a separate owner decision and matching compatibility/release tooling. Reset X and Y. |
| Minor (`X`) | Any externally observable MCP contract change: added/removed/renamed tools, descriptions, parameters, defaults, schemas, annotations, capabilities, Resources, result/error formats or promised semantics. Reset Y to zero. |
| Patch (`Y`) | Implementation fixes, new internal capabilities, CLI-only improvements, performance and stability work that preserve the MCP contract. Keep X unchanged. |

The source of truth is the public MCP contract, not whether one particular client happened to require a refresh. A bug fix that restores an already documented contract without changing its definition may be a Patch; a fix that deliberately changes accepted input, documented defaults, result behavior or the exposed catalog is a Minor. Routine dynamic result values (tracking IDs, versions, observed Box state, counts) and implementation details do not constitute a contract change. Removing a tool or changing a contract may break individual integrations even within v1: disclose that compatibility impact explicitly and consider a Major for fundamental incompatibility; never imply that all Minor releases are backward-compatible.

| Example | Version change | MCP client refresh |
| --- | --- | --- |
| Doctor internal repair with unchanged MCP contract | 1.3.0 to 1.3.1 | Normally unnecessary |
| SQLite performance optimization | 1.3.1 to 1.3.2 | Normally unnecessary |
| ResourceLink becomes opt-in, new parameter and default behavior | 1.3.2 to 1.4.0 | Recommended |
| New MCP tool | 1.4.0 to 1.5.0 | Refresh/discover to use it |

Classify the entire release delta, not the number of commits or PRs. If both Minor and Patch changes are present, increment Minor once and reset Patch. No per-commit version bump and no fourth numeric component. Documentation-only changes do not by themselves create a new binary release. If a release includes only unchanged-contract product changes, increment Patch once.

## Candidate and release identities

- `VERSION` contains the target numeric core only, e.g. `1.5.0`. The Git tag is `v1.5.0`; the binary version is `1.5.0`.
- For the same target, publish distinct immutable prereleases `v1.5.0-rc.1`, `v1.5.0-rc.2`, and so on. Their binary versions omit the leading v. A new target starts at rc.1; the final stable version has no rc suffix. RC numbers distinguish candidate iterations, not types of changes.
- Compare to the previous intended release baseline (the last published v1 release, stable or prerelease as appropriate to the release line), with an additional comparison to the previous candidate if iterating. Keep the same target core while iterating on its agreed scope; increment the RC sequence. If an originally Patch-only target gains a contract change, retarget to the next Minor and start its RC sequence at 1. Disclose changes between RCs, even when the core version has not changed.
- Exact source commit, binary SHA-256, schema and supported forward lineage remain separate from the version. Never assign the same published version to different binary bytes. Build metadata alone does not raise SemVer precedence. A local test build or CI artifact is not an immutable published release; use an ordered distinct test version when installed upgrade comparisons require it.
- Apply the convention prospectively. Existing `v1.0.0-rc.N` releases retain their original tags, versions and evidence. Do not renumber or republish them. Select the next numeric core at the next authorized release after comparing its actual contract delta; this document change does not change VERSION or authorize publication.

## Development and release classification

During development, use the actual registered server and [MCP contract reference](../design/MCP_TOOL_CONTRACTS.md) to recognize public changes. Explain the expected Minor/Patch impact in the relevant PR when useful. Resolve the final version at release preparation against the actual previous immutable release/source and the candidate, not a stale documentation count. Record the chosen version and why, affected tools or contract behavior, compatibility impact and refresh advice in the release notes. See the [development workflow](../development/AGENT_WORKFLOW.md).

**Deterministic planning:** the protected release workflow compares complete authenticated catalogs at exact verified release and candidate sources. A canonical observable contract delta normally establishes Minor; capability, protocol, shared compatibility or other potentially fundamental changes require review. An unchanged catalog alone does not establish behavioral equality. The planner binds its decision to the complete Git path/blob/mode delta and both catalog fingerprints. Only reviewed non-distributed input changes, existing standalone CLI entrypoint body changes and the fixed installer diagnostic wording case are automatically classified without behavioral review. Unknown runtime, dependency, installer logic and schema changes remain explicit review. An exact already-published RC source can retain its verified version target for Stable promotion; the Stable candidate still needs its own exact acceptance and publication authorization. No automated Major transition.

Use the automatic default for ordinary requests. An unresolved comparison retains its exact capture artifact and a human-readable summary. After reviewing the evidence, an authorized operator can select Patch, Minor, no release, or Major/unknown and reference the original capture run/attempt in a new protected dispatch. The planner binds the choice to the original verified artifact and current source, fingerprints and paths, re-evaluates live baseline/reservation inventory, and preserves the decision in the plan. Different decisions for different baselines may still use the legacy source-bound review map. This is version classification, not a native or publication gate. The automatic path and simplified explicit review require hosted acceptance before the migration is declared complete.

## MCP client refresh after upgrade

A Major or Minor change signals that clients should rediscover the installed server's catalog (refresh tools or reconnect using the client's supported mechanism when needed). A Patch normally needs no catalog refresh. A change between RCs can also require rediscovery even if X is unchanged. A client may cache descriptions or schemas after the server upgrade; refresh propagation may be delayed. Verify `host_status` for the actual running version and commit, confirm the updated tool definitions, then exercise a harmless applicable call. If definitions remain stale, check the selected endpoint and allow normal refresh propagation or refresh again. Do not infer upgrade failure from an old cached description alone, and do not assume refreshing the catalog requires replacing valid credentials. Client-specific approvals, protocol negotiation and authorization remain independent. See [client usage](../getting-started/USE_BOXWEAVE.md).

## Publication

See [release operations and migration](RELEASE_OPERATIONS.md) for the Unified workflow, authorized Agent entrypoint, pause controls and original-transaction recovery. See [current stable distribution](../../CURRENT_STABLE_RELEASE.md) and [publication and distribution closeout](RELEASE_CLOSEOUT.md) for release identity and selector reconciliation.

Merge to v1 only after applicable exact checks and native evidence. Use Unified for authorized RC and Stable publication; it selects the version and RC number, prepares the exact VERSION-only change when needed, reserves original architecture builds and checks mandatory native evidence before publication. Do not manually create release branches, tags or replacement assets. The old RC branch-push and Stable manual publishers are retired; their remaining CI/candidate workflows are read-only. Stable requires a reviewed exact candidate and the protected Environment approval button. Eligible RCs may be automatically authorized only under the independently established applicability policy. Unknown additional-gate changes still require review. A docs/controller-only change is not a product release request; preserve the last published tag and selector. The current release workflows target major 1; a future Major transition requires corresponding implementation/tooling review.

## Upgrade compatibility is separate

The numeric version determines ordering, not installation eligibility. Use the exact matching installation and [forward-only upgrade contract](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline); the installed lineage/schema, source and target digests, native preconditions and original-operation continuity remain authoritative. An X or Y increment is not a compatibility or migration promise. Historical Legacy installation/upgrade, obsolete prerelease schema/role migration and version downgrade are unsupported. Before a separate owner compatibility promise, do not add speculative migration layers. Notify users of exact incompatibilities; preserve original UNKNOWN, auth and native evidence; no silent reset/adoption/downgrade. Scoped fresh install, reviewed forward-only upgrade for eligible installations, full retirement and reviewed completed-data purge follow their own contracts. Issue fresh credentials and verify authenticated discovery after recreation; do not confuse recreation with an ordinary forward upgrade. See [maintenance](../getting-started/MANUAL_INSTALL.md), [acceptance](../verification/ACCEPTANCE.md), [quality](QUALITY_GATES.md), [history](../history/README.md).
