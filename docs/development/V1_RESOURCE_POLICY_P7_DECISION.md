# P7 — Resource policy consistency

PR #216, base 1647f32941fcbe52fd08f1bb37bff8b8f01fb6c7. P6 quality 47588077662, Forward 47588077646 and installed native 47588077657 (30/30) passed, including SDK compatibility.

## Current policy and scope

| Dimension | Range | Create default |
| --- | --- | --- |
| CPU count | 1–64 | 1 |
| Memory MiB | 128–262144 | 1024 |
| Root disk GiB | 2–2048 | 10 |
| Independent Volume GiB | 1–2048 | 1 |

Source scan 729db4532392c961bd08d0dc5414737d and 46dae466501a030f19be192c4732e81f: duplicated literal checks in Control create/update, Native create/update/resize and State scoped Create proof/volume admission. CLI and root helper consume these paths or exact typed proof; the root helper compares actual configured values, not an independent configurable maximum. Other matching literals are unrelated byte/history budgets. Move these dimensions/defaults to internal/resourcepolicy, reuse in those consumers and MCP input descriptions. Preserve historical zero/default normalization, exact intent JSON, original replay ordering, Native and State checks, and integer units. No public JSON schema minimum/maximum restriction that could reject a previously admitted historical original before handler replay. State volume size refusal remains errors.Is(ErrInvalid), with safe size_gib diagnostic for the fresh validation branch. Create/update report exact field and expected bounds; do not label all generic failures NOT_ADMITTED. Growth only: share checked positive GiB-to-byte conversion, reject overflow, no equal/shrink/unknown-size acceptance; actual native postread remains required. ROOT_DISK_GROWTH_REQUIRED and VOLUME_GROWTH_REQUIRED identify pre-dispatch native refusal, not an ambiguous effect or proof of physical capacity. No new tools, migration, quota setting, permission or resource ceiling.

Incus official [Project limits](https://linuxcontainers.org/incus/docs/main/reference/projects/#project-limits) and [instance options](https://linuxcontainers.org/incus/docs/main/reference/instance_options/#resource-limits) distinguish aggregate configured instance CPU/memory, entity limits and aggregate disk consumption from actual use. Pinned SDK incus_projects.go GetProjectState and shared/api/project.go ProjectStateResource expose limit/usage with -1 for absent limit (project_usage extension). Do not conflate that observation with controller count reservations or backend physical quota, and do not assume scope or units for additional keys without version-matched native evidence. No new project usage field or resource policy config today: operator can already apply native Project controls through authorized administration; actual support and quotas remain backend dependent. A future configurable controller ceiling must be versioned with durable intents and immutable effective admission policy, not reinterpret old Create/resize/recovery proof after reduction. Keep existing scoped network and physical quota witness limits; no 2 TiB physical allocation attempted.

## Evidence

P6 installed job 145887957809: S2_NATIVE_CPU_MEMORY_UPDATE_PRESERVES_DISK=PASS, S2_NATIVE_DISK_GROWTH_PRESERVES_CPU=PASS, S2_NATIVE_DISK_SHRINK_DENIED=PASS, PR204_P3_NATIVE_RESIZE_SYNC=PASS (configured size, not quota enforcement), PR204_P3_MCP_RESIZE=PASS, PR208_C6_MCP_LIFECYCLE_VOLUME=PASS. Reuse as baseline; candidate exact-head installed regression remains necessary. Existing S2 probe checks new root refusal class and adds detached volume shrink refusal, unchanged native configured size and same-key receipt replay, while retaining positive grow, lifecycle and data witnesses. No new workflow.

Source original 9a2dd3ca523747bd65f627eecafe021e exit zero, Native/Control/State focused packages passed. Subsequent attempt 7a2d9ee17050b0722b211e7d921bd06f stopped before tests because POSIX sh did not expand bash brace arguments; corrected exact original a3ca47312b388dbd51f09ba434f506a0 exit zero, resourcepolicy arithmetic/default boundaries, MCP SDK field-level errors and existing Exec/Volume ledger tests PASS. Tests include overflow arithmetic without massive allocation. No changed physical host resources. Additive error/description semantics Minor-class; VERSION deferred to authorized release. Native Project limit pressure and maximum physical resource values not newly exercised; no performance or quota guarantee.
