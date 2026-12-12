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

## Pending source work (not release evidence)

[#283](https://github.com/vanishs/boxweave/pull/283) introduces native
instance-local user metadata, a reusable reviewed schema migration
framework (that source used Schema 8), independent Project evolution,
standalone installer packaging from thin checkout launchers and narrowly
scoped retained-local-UNKNOWN maintenance and Delete handling. See the
[development and acceptance plan](development/BOX_LABELS_PLAN.md) for
exact candidate evidence and remaining checks. Check the published Stable
record and actual installed discovery separately.

[#287](https://github.com/vanishs/boxweave/pull/287) advances the source
to Schema 9 with durable UNKNOWN provenance, reviewed local closure,
lossless eligible Schema 8 migration and a separately reviewed reverse
route to published v1.4.0. Independent maintenance and retirement
preserve original history. The synthetic injection tools are restricted
to a separately tagged disposable build. See the
[UNKNOWN recovery plan and evidence](development/UNKNOWN_RECOVERY_CONSOLIDATION_PLAN.md).
This source work is not a new published release or a general downgrade
compatibility promise.

## Readiness and limitations

The first-stable #170 R2/R3/R4 evidence is historical; retain its exact scope and limitations. Do not restart first-stable preparation. The v1.0.2 [RC run](https://github.com/vanishs/boxweave/actions/runs/47443789818) and [Stable run](https://github.com/vanishs/boxweave/actions/runs/47447777449) are later native release evidence; consult the actual original jobs and artifacts for acceptance. Physical quota, physical/external network, arm64 installed target and target-specific host qualification remain separate. [Acceptance map](verification/ACCEPTANCE.md).

Prior status observations are preserved in [the pre-refresh revision](https://github.com/vanishs/boxweave/blob/f45a0c30728ca175afd87c029a356112efd0b462/docs/STATUS.md). For ordinary development start with [contributing](../CONTRIBUTING.md); for use see [quick start](getting-started/QUICK_START.md), [installation](getting-started/MANUAL_INSTALL.md) and [usage](getting-started/USE_BOXWEAVE.md).
