# Current source and release status

Status review: 2026-12-04 Pacific, protected source [f45a0c307](https://github.com/vanishs/boxweave/commit/f45a0c30728ca175afd87c029a356112efd0b462) (#232 merge). Recheck the actual current head and selector for a new task. Publication, source, installed version and native acceptance are distinct.

| Identity | Observation |
| --- | --- |
| Stable distribution | [v1.0.2](https://github.com/vanishs/boxweave/releases/tag/v1.0.2), release ID 469855699, exact release source 6f55f8838b5704f52590bce0bd6a21c98a68843d, recorded in [current stable record](../CURRENT_STABLE_RELEASE.md) |
| Default installation selector | [V1_PUBLISHED_RELEASE](../V1_PUBLISHED_RELEASE), v1.0.2 at the reviewed source |
| Product | Schema 8, current 37-tool public MCP surface; query the actual installed host/schema and tools for a target |
| Release writer | Unified protected orchestration and owner request bridge #231; #225 recovery and #232 route reconciliation supersede the legacy approval route |
| Protection | Ruleset #26842628 active at review: strict quality-gate, PR and resolved threads, no bypass |

The current stable record contains the verified six asset digests and original candidate identity. The latest review uses that recorded release evidence, not a new independent download or host installation. [Release operations](process/RELEASE_OPERATIONS.md) and [closeout](process/RELEASE_CLOSEOUT.md) describe the current route.

## Relevant delivered changes

- [#203](https://github.com/vanishs/boxweave/pull/203): compatible existing Incus environments, reviewed forward-only upgrades; no version rollback or historical-schema migration.
- [#204](https://github.com/vanishs/boxweave/pull/204) and [#208](https://github.com/vanishs/boxweave/pull/208): owned images/clones/snapshots/backups, volumes, observations and capability composition.
- [#211](https://github.com/vanishs/boxweave/pull/211): reviewed Project repair, eligible UNKNOWN Create abandonment, automatic reconciliation, offline takeover and service protection.
- [#215](https://github.com/vanishs/boxweave/pull/215): portable and specialist MCP coverage evidence.
- [#225](https://github.com/vanishs/boxweave/pull/225), [#230](https://github.com/vanishs/boxweave/pull/230) and [#232](https://github.com/vanishs/boxweave/pull/232): original release recovery and current Unified controller routes.

## Readiness and limitations

The first-stable #170 R2/R3/R4 evidence is historical; retain its exact scope and limitations. Do not restart first-stable preparation. The v1.0.2 [RC run](https://github.com/vanishs/boxweave/actions/runs/47443789818) and [Stable run](https://github.com/vanishs/boxweave/actions/runs/47447777449) are later native release evidence; consult the actual original jobs and artifacts for acceptance. Physical quota, physical/external network, arm64 installed target and target-specific host qualification remain separate. [Acceptance map](verification/ACCEPTANCE.md).

Prior status observations are preserved in [the pre-refresh revision](https://github.com/vanishs/boxweave/blob/f45a0c30728ca175afd87c029a356112efd0b462/docs/STATUS.md). For ordinary development start with [contributing](../CONTRIBUTING.md); for use see [quick start](getting-started/QUICK_START.md), [installation](getting-started/MANUAL_INSTALL.md) and [usage](getting-started/USE_BOXWEAVE.md).
