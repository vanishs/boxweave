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

### Tag-only RC distribution

New Unified RC intents pin the selected v1-lineage commit and the protected v1
controller separately. The default candidate is v1; an explicit same-repository
development branch or open PR targeting v1 may be selected instead. The numeric
release core and globally occupied RC sequence are allocated independently of
the candidate's tracked `VERSION`. Neither the branch nor v1 receives a
VERSION-only PR for this route. The binary embeds the exact allocated version
and original source SHA. An explicit experimental branch request may distribute
a source with only non-product changes using the next Patch core.

All RC sources share one occupied tag namespace per numeric core. A journaled,
publicly reconciled experimental RC occupies its tag permanently but is excluded
from the protected release-line and Stable version baselines. An unreconciled
visible branch release blocks planning rather than silently becoming a baseline.
Historical receipts and already-reserved legacy intents retain their original
contracts.

Branch RC is a test distribution, not Stable qualification or a rollback path.
Its version may outrank the current Stable; use a disposable test deployment
where necessary. The Stable selector and tracked Stable VERSION do not change.

## Development and release classification

During development, use the actual registered server and [MCP contract reference](../design/MCP_TOOL_CONTRACTS.md) to recognize public changes. Explain the expected Minor/Patch impact in the relevant PR when useful. Resolve the final version at release preparation against the actual previous immutable release/source and the candidate, not a stale documentation count. Record the chosen version and why, affected tools or contract behavior, compatibility impact and refresh advice in the release notes. See the [development workflow](../development/AGENT_WORKFLOW.md).

**Deterministic planning:** the protected release workflow compares complete authenticated catalogs at exact verified release and candidate sources. A canonical observable contract delta selects Minor; other product or packaging inputs select Patch by default; only non-distributed inputs or version metadata with unchanged discovery select no release, subject to VERSION and inventory reconciliation. Regular executable-bit changes are recorded in the comparison instead of independently blocking classification. Nonregular or unsupported tree deltas, inconsistent source/capture evidence, unverified selectors and version/reservation conflicts still require reconciliation. An exact already-published RC source can retain its verified version target for Stable promotion. Automatic classification is not a claim of behavioral equality or upgrade eligibility. Review the actual behavioral, installation and additional-gate impact in the publication packet; an explicit source-bound Minor review remains available for a semantic change not visible in discovery. Major transitions require the owner's separate decision and implementation/tooling review. The Stable candidate still needs its own exact acceptance and protected publication approval; automatic RC publication eligibility remains governed by its independent narrow applicability policy.

Use the automatic defaults for ordinary requests. To deliberately override a resolved comparison, use capture-only first. An unresolved comparison retains its exact capture artifact and a human-readable summary. After reviewing the evidence, an authorized operator can select Patch, Minor, no release, or Major/unknown independently for the Stable and active RC comparisons, supply the corresponding reasons, and reference the original capture run/attempt in a new protected dispatch. Leave an absent, exact-source or already resolved comparison automatic. For a deliberate review of an already resolved classification, first use the read-only capture-only mode; its original protected preparation must be skipped. The planner generates the internal source-keyed records, binds them to the original verified artifact and current source, fingerprints and tree delta, re-evaluates live baseline/reservation inventory, and preserves the decision and provenance in the plan. The workflow no longer accepts a manual review JSON map. Historical receipts are unchanged. This is version classification, not a native or publication gate; unknown/major and reconciliation conflicts still refuse release. See [release operations](RELEASE_OPERATIONS.md) for the exact inputs.

## MCP client refresh after upgrade

A Major or Minor change signals that clients should rediscover the installed server's catalog (refresh tools or reconnect using the client's supported mechanism when needed). A Patch normally needs no catalog refresh. A change between RCs can also require rediscovery even if X is unchanged. A client may cache descriptions or schemas after the server upgrade; refresh propagation may be delayed. Verify `host_status` for the actual running version and commit, confirm the updated tool definitions, then exercise a harmless applicable call. If definitions remain stale, check the selected endpoint and allow normal refresh propagation or refresh again. Do not infer upgrade failure from an old cached description alone, and do not assume refreshing the catalog requires replacing valid credentials. Client-specific approvals, protocol negotiation and authorization remain independent. See [client usage](../getting-started/USE_BOXWEAVE.md).

## Publication

See [release operations and migration](RELEASE_OPERATIONS.md) for the Unified workflow, authorized Agent entrypoint, pause controls and original-transaction recovery. See [current stable distribution](../../CURRENT_STABLE_RELEASE.md) and [publication and distribution closeout](RELEASE_CLOSEOUT.md) for release identity and selector reconciliation.

Merge to v1 only after applicable exact checks and native evidence. Use Unified for authorized RC and Stable publication. Stable prepares an exact VERSION-only change when required and retains the full original native acceptance and protected Environment approval. New tag-only RC intents use two-architecture distribution evidence, reuse exact original ordinary CI artifacts when compatible, and explicitly record full regression, Native lifecycle and additional product gates as NOT_RUN. Stable never accepts this distribution-only evidence. See [release operations](RELEASE_OPERATIONS.md) for the protected manual or explicitly enabled automatic RC route and original-intent recovery. Do not manually create release branches, tags or replacement assets; historical RC/Stable publishers are read-only.

## Upgrade compatibility is separate

The numeric version determines ordering, not installation eligibility. Use the exact matching installation and [forward-only upgrade contract](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline); the installed lineage/schema, source and target digests, native preconditions and original-operation continuity remain authoritative. An X or Y increment is not a compatibility or migration promise. Historical Legacy installation/upgrade, obsolete prerelease schema/role migration and version downgrade are unsupported. **Owner decision, 2026-12-10:** the pre-publication permission to redesign disposable schemas without migration has ended for supported Stable data. From the published v1 baseline onward, schema-changing releases must provide a tested, explicitly versioned forward migration path for supported released databases, preserving user data, original operation/authentication history and native ownership. Define exact eligibility, source/target fingerprints, supported routes, fencing, interruption recovery and acceptance evidence; never silently migrate at ordinary startup or reset an installed database. Keep compatibility policy distinct from an unconditional ability to upgrade a host with unresolved work or incompatible native state. The first planned implementation is Schema 8 to 9 in [E3a](../development/SCHEMA_EVOLUTION_PLAN.md); this policy decision is not a claim that the currently released binary supports cross-schema upgrades. Downgrade and disaster restore remain separate decisions. Notify users of exact incompatibilities; preserve original UNKNOWN, auth and native evidence; no silent reset/adoption/downgrade. Scoped fresh install, reviewed forward-only upgrade for eligible installations, full retirement and reviewed completed-data purge follow their own contracts. Issue fresh credentials and verify authenticated discovery after recreation; do not confuse recreation with an ordinary forward upgrade. See [maintenance](../getting-started/MANUAL_INSTALL.md), [acceptance](../verification/ACCEPTANCE.md), [quality](QUALITY_GATES.md), [history](../history/README.md).
