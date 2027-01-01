# Current source and release status

Use the actual current source revision and published selector for a new task. Publication, source, installed version and native acceptance are distinct. This page is a navigation and evidence map, not a dynamically updated release inventory.

| Identity | Observation |
| --- | --- |
| Stable distribution | [Verified public release and assets](../CURRENT_STABLE_RELEASE.md) |
| Default installation selector | [V1_PUBLISHED_RELEASE](../V1_PUBLISHED_RELEASE) |
| Product | [Public MCP catalog](design/MCP_TOOLS.md), [source schema version](../internal/state/store.go); query actual installed discovery and build for a target |
| Release writer | [Current release operations](process/RELEASE_OPERATIONS.md) |
| Protection | [Required checks and live ruleset readback](process/QUALITY_GATES.md#server-side-v1-merge-rule) |

The stable record contains the verified asset names, digests and original candidate identity for the current published release. Consult that record directly instead of relying on a duplicated version or asset count here. It is recorded release evidence, not a new independent download or host installation. [Release operations](process/RELEASE_OPERATIONS.md) and [closeout](process/RELEASE_CLOSEOUT.md) describe the current route.

## Selected historical delivered changes

- [#203](https://github.com/vanishs/boxweave/pull/203): compatible existing Incus environments, reviewed forward-only upgrades; no version rollback or historical-schema migration.
- [#204](https://github.com/vanishs/boxweave/pull/204) and [#208](https://github.com/vanishs/boxweave/pull/208): owned images/clones/snapshots/backups, volumes, observations and capability composition.
- [#211](https://github.com/vanishs/boxweave/pull/211): reviewed Project repair, eligible UNKNOWN Create abandonment, automatic reconciliation, offline takeover and service protection.
- [#215](https://github.com/vanishs/boxweave/pull/215): portable and specialist MCP coverage evidence.
- [#225](https://github.com/vanishs/boxweave/pull/225), [#230](https://github.com/vanishs/boxweave/pull/230) and [#232](https://github.com/vanishs/boxweave/pull/232): original release recovery and current Unified controller routes.

## Current published identity

Published stable is identified in the [verified release record](../CURRENT_STABLE_RELEASE.md). The v1.11.0 release includes operator-granted device passthrough and writable Host Shares children. v1.8.0 was the first published Schema 10 / Layout v2 release of lineage `scoped-evolution-v1`. Earlier PRs such as [#283](https://github.com/vanishs/boxweave/pull/283) and [#287](https://github.com/vanishs/boxweave/pull/287) are historical source work, not pending current-release evidence.

## Readiness and limitations

A published build is not universal host qualification. [Device passthrough results](verification/DEVICE_PASSTHROUGH_RESULTS.md) record L0 v1.11.0 testing and outstanding USB evidence. Nested BoxWeave depth and isolation limits are recorded in [nested test results](verification/NESTED_BOXWEAVE_RESULTS.md). Physical quota, physical/external network, arm64 installed target and target-specific host qualification remain separate. [Acceptance map](verification/ACCEPTANCE.md).

The first-stable #170 R2/R3/R4 evidence is historical; retain its exact scope and limitations. Do not restart first-stable preparation. The v1.0.2 [RC run](https://github.com/vanishs/boxweave/actions/runs/47443789818) and [Stable run](https://github.com/vanishs/boxweave/actions/runs/47447777449) are later historical native release evidence; consult the actual original jobs and artifacts for acceptance.

Prior status observations are preserved in [the pre-refresh revision](https://github.com/vanishs/boxweave/blob/f45a0c30728ca175afd87c029a356112efd0b462/docs/STATUS.md). For ordinary development start with [contributing](../CONTRIBUTING.md); for use see [quick start](getting-started/QUICK_START.md), [installation](getting-started/MANUAL_INSTALL.md) and [usage](getting-started/USE_BOXWEAVE.md).
