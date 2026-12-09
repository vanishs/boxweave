# Native Project capability and performance optimization

## Scope and baseline

Five Incus Project settings only. No new MCP tools, generic configuration passthrough, daemon-global changes, unrelated GPU redesign, or independent Volume portability expansion. Preserve ownership, isolation, durable originals, archive compatibility, and operator choices. Reuse bounded native preparation, upgrade, Doctor and reviewed repair where appropriate.

P0 source audit: BoxWeave base `b33af2fa29f579fe93d0b88433be7b9a0614a69e`, initial PR head `eb372b1ebe28ecd1638428ca4fc349058ebf00a7`; Go SDK Incus v7.7.0 (go.mod). Upstream tagged source inspected at v7.7.0. Runtime observations below are separate, on existing older installed builds. No native mutation or performance test was performed in P0.

## P0 — findings and implementation decisions

| Setting | Upstream default (unless overridden) | Actual BoxWeave effect | Candidate decision |
| --- | --- | --- | --- |
| `restricted.containers.interception` | block | Existing instance options are gated on exact allow; Project preparation lacks the key. | Support allow through reviewed Project policy; individual instance options remain opt-in. Do not add full or low-level configuration. |
| `backups.compression_algorithm` | gzip | Box backup creation explicitly requests gzip; portable import is gzip-only. | Keep gzip initially; zstd is a conditional P3 candidate requiring end-to-end format support and measured benefit, not a setting-only change. |
| `images.compression_algorithm` | gzip | Native publish with omitted algorithm inherits Project/server value, but current unified export/import only accepts gzip. | Keep gzip initially; evaluate zstd together with backup format work, including image publication, clone, export and import. |
| `images.remote_cache_expiry` | 10 days | Trusted remote alias Create uses native cache; local alias/fingerprint and owned-image paths are different. | Test 30 days as optional default for absent setting; preserve explicit expiry, measure disk/refresh costs. |
| `images.auto_update_cached` | true | Remote alias Create already uses native cache refresh selection at download time. | Preserve existing true behavior and explicit false overrides. No redundant setting or new refresh machinery if native behavior is adequate. |

The four performance settings are Project overrides of server defaults, not mandatory security invariants. Unset does not prove the daemon's effective value: local operator overrides may differ. Do not silently overwrite them or mark their absence as a security failure. Read actual config/effective value on an authorized test fixture before changing it. Upstream also defaults refresh interval to six hours, which can be overridden or disabled; interval changes are outside this PR.

### P0.1 — Incus semantics and interception

Tagged [Project validators](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/api_project.go#L1650) accept all five keys; the four tuning values inherit server settings where absent. Tagged [server defaults](https://github.com/lxc/incus/blob/v7.7.0/internal/server/cluster/config/config.go) specify gzip, gzip, 10, true. Tagged [restriction check](https://github.com/lxc/incus/blob/v7.7.0/internal/server/project/permissions.go#L855) requires the exact value allow for enabled allowlisted interception options, although Project validation accepts full. Therefore full is not a reliable superset in this version. The native allowlist is broader than BoxWeave's typed options; do not equate Project allow with automatic enablement of any instance option or with proven workload compatibility.

[Instance options](../../internal/native/instance_options.go) already expose typed mknod, setxattr and BPF-related options, check exact allow and require stopped state for relevant changes. Keep that surface unchanged, default off. Assess actual isolation and nested workload compatibility, including the security implications of native syscall mediation, before final default adoption. No arbitrary mount, privileged container or raw configuration fallback. [ProjectPermissions](../../internal/native/project_capabilities.go) already reports interception; absent is shown as unset, not a kernel capability witness.

Frigate is a representative integration workload rather than a guarantee of universal hardware support. Validate ordinary Docker first, then existing shared GPU functionality, then hardware-accelerated video decoding using synthetic media. Intel/AMD and NVIDIA results must be distinguished. Frigate's [installation documentation](https://docs.frigate.video/frigate/installation/#proxmox) explicitly notes LXC is not officially supported. Do not interpret a successful process start, GPU enumeration or CPU fallback as hardware decoding success.

### P0.2 — shared Project policy and lifecycle compatibility

- [Preparation](../../internal/install/native_scope_common.go): scopedProjectCapabilities is currently a fixed capability map (nesting, proxy, backups, snapshots, managed disks, GPU); nativePrepareProject copies original config then overwrites these keys. It is not a general preference mechanism.
- [Reviewed repair](../../internal/install/project_policy_repair.go): projectPolicySettings consumes the same map and labels differences repairable. Directly inserting all five candidates would incorrectly treat operator preferences as drift and could overwrite them.
- [Historical preimage](../../internal/install/network_peer_scoped_retirement_preimage.go): recordedProjectPolicyStages reconstructs exact released stages from the original; a new policy must preserve exact historical RC/stable stages rather than accidentally add new defaults to old preimages. Preserve reviewed identity, ETag, digest, original intent and poststate checks.
- Exact preparation comparisons also occur in maintenance observation, forward upgrade witness, offline scoped paths, quarantine and stage prefix handling. Audit each affected reader/writer before changes. Keep optional preferences separate from mandatory scope checks; do not relax exact scope proof to accommodate tuning.
- Candidate P1 policy: distinguish an absent/defaulted value from an explicit operator block or preference. Offer capability changes through existing reviewed preparation/upgrade/repair authority; no silent override of existing explicit choices. Fresh allow is provisional until P2 validates the accepted security boundary. Optional cache/algorithm recommendations should not fence normal operation or broaden repair authority. Document observed versus effective values without claiming access to hidden server settings.

### P0.3 — archive and image compression

Incus [backup](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/backup.go#L135) and [image publish](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/images.go#L380) choose explicit request algorithm first, then Project override, then server default.

- [Archive children](../../internal/native/archive_children.go): CreateInstanceBackup sets CompressionAlgorithm to gzip (instance-only, root-only, non-optimized). Project zstd alone cannot improve this path.
- [Portable root parser](../../internal/native/backup_image.go): scanPortableRootPass requires a single gzip stream; bounded tar validation, trailer consumption, trailing-data refusal, root-only projection and context cancellation are part of the safety contract. Existing projection uses gzip.BestSpeed; do not confuse this controller-side improvement with daemon compression.
- [Owned publish](../../internal/native/environment_images.go): ImagePublicationOptions accepts omit or gzip. Omitted algorithm is passed to native CreateImage; zstd can therefore change published bytes even without an MCP schema change. Explicit gzip remains supported. [State validation](../../internal/state/environment_images.go) and [tool schema](../../internal/control/environment_tools.go) also enumerate the existing option. Recovery observes exact publication identity; do not reinterpret old originals.
- [Image export](../../internal/native/image_export.go), [image format](../../internal/native/image_split.go) and [artifact provenance](../../internal/state/artifact_export.go): unified export validates gzip bytes and labels them incus_unified_gzip, while native split images use a separate bounded envelope. Do not relabel zstd as gzip, silently transcode a fingerprint-bound export or lose backward compatibility. Test malformed, oversized and truncated input and preserve existing resource limits, archive graph checks and byte identity. If zstd requires disproportionate format/contract work, keep gzip and record the measured tradeoff. Do not change Project compression defaults before downstream support is ready.
- [PR #247 volume decision](V1_VOLUME_PORTABILITY_P2_DECISION.md): independent Volume backup/import is native feasibility only; product integration was deferred. Do not expand the feature in this PR. Native volume-only archive behavior may be checked separately to understand side effects of Project settings, without claiming a product Volume portability feature.

### P0.4 — cache semantics

[Image source resolver](../../internal/native/image_source.go) uses trusted simplestreams remote alias for explicit images: or missing default local aliases; otherwise it resolves local alias to an exact fingerprint. [Image publication](../../internal/native/environment_images.go) requires owned images to be private and non-auto-updating. Cache entries are not owned images or authorization to mutate them.

Tagged [remote Create](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/instances_post.go#L52) reads Project auto-update override or server fallback. Tagged [expiry worker](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/images.go#L2891) reads per-Project retention or server fallback. [Native image handling](https://linuxcontainers.org/incus/docs/main/image-handling/) explains last-used retention, intrinsic expiry, alias refresh and download-time auto-update selection. Thirty days is not a guarantee of cache residency or improved speed for a frequently used image already within ten days. Cached aliases can be older than upstream until periodic refresh. Existing cache flags need independent observation; setting true does not retroactively prove every existing entry will refresh. Preserve exact fingerprints, user aliases and owned-image policy.

### P0.5 — read-only installed baseline (2026-12-09)

| Fixture | BoxWeave / Incus | Interception | Default local image alias | GPU inventory | Limitations |
| --- | --- | --- | --- | --- | --- |
| L1 test1 | 1.1.1-dev.p76.1 / 7.6 | unset | absent | no eligible card; missing render device | retained UNKNOWN original, unverified quota |
| L1 test3 | 1.2.0-0.gpu.9 / 7.7 | unset | absent | one eligible Intel GPU | retained UNKNOWN original, unverified quota |

Authenticated host_status read receipts: test1 `6e4ac36775e49496243d3b779df01405`; test3 `3abd7d2b0705ec5d7bfb9166c9620cb6`. Both report nesting/GPU/backup/snapshot allow and image_compression_algorithm extension. Neither response reports the four tuning settings or effective daemon overrides; those values remain unobserved on actual hosts. No mutations, recovery, upgrades or GPU workloads were attempted on these existing fixtures. Use a clean authorized fixture for experiments; do not disturb retained originals.

## P1 progress — policy foundation (source candidate)

- P1.1: expose four bounded performance observations separately from permissions through the existing native status/Doctor and root prerequisite paths. Explicit Project override takes precedence; the root prerequisite may report an explicitly observed server override; absent server values are not guessed. Unknown values are not echoed. No configuration mutation or readiness change.
- P1.2: freeze the v1.2.0 historical capability map; share the copy-and-apply helper with current preparation without deriving old stages from future defaults. Regression fixtures cover exact original records, explicit operator preferences, no-op reapplication and refusal of unrecorded changes. This is not a relaxation of full lifecycle comparisons.
- P1.3 (pending): decide and implement a reviewed, versioned transition for justified new defaults, including current/live policy and retirement handling. No automatic interception permission widening, zstd switch or cache retention change in this foundation commit. Existing explicit preferences are preserved during preparation/repair; post-install out-of-band changes still need the existing lifecycle review. Do not treat them as automatically authorized drift.
- P1.4 (partial): the two isolated standard-library observation tests passed locally with Go 1.23.2 using exact candidate blobs (4cd5c804dae4c603b6c5ea03e6742bfbb441acef and 0eddd0a7122a6461f6c2112274532c96dd1a4992 before formatting only). Repository Go 1.26.10 build, historical regression and installed acceptance remain pending; local environment cannot resolve GitHub to obtain the full checkout/dependencies. Compile and run repository regressions; obtain effective values and verify fresh, existing and no-op paths on an authorized clean fixture. P2–P4 remain the actual workload/default adoption gates.

## Revised work plan

- [x] P0 — Source audit, upstream v7.7.0 semantics, read-only installed baseline, design decisions and evidence gaps recorded. Actual effective config, 7.6 native behavior and performance are explicit follow-on gates, not assumed passes.
- [ ] P1 — Shared policy design and implementation for reviewed interception support and non-mandatory tuning; preserve exact historical preimages and operator values. Obtain effective Project/server config on clean test fixtures; test fresh install, existing upgrade, reviewed repair, repeat/no-op and unsupported settings. No premature zstd default changes.
- [ ] P2 — Validate unprivileged Docker/Podman compatibility and existing instance interception options with allow, alongside ownership and isolation regressions. Test Incus 7.6 and 7.7 where available. Validate existing shared GPU support and Frigate hardware decode where hardware is eligible; retain no implicit escalation and no unsupported fallback. Adopt default allow only with evidence.
- [ ] P3 — Establish gzip baseline and compare native zstd CPU, elapsed time, archive bytes and restore correctness; determine whether bounded dual-format parsing and truthful image-format support are worth the cost. If justified, implement shared support with backward compatibility before changing either Project default; otherwise keep gzip. Cover image publish/clone/export/import, backup create/export/import and legacy artifacts. No new independent Volume product actions.
- [ ] P4 — Verify actual cache behavior for remote alias and local fingerprint paths, expiry and refresh semantics, existing flags and operator overrides. Test 30-day retention on an isolated fixture; compare disk and download tradeoffs. Do not change auto-update if already adequate.
- [ ] P5 — Applicable unit, integration and installed-native acceptance including L0/L1/L2 where supported; preserve scope, durable originals and historical upgrade/retirement proof. Record actual hardware availability and distinguish physical from nested/software evidence.
- [ ] P6 — Review diff, compatibility, docs and CI; report selected defaults, measured benefits, remaining limitations and evidence before merge.

## Evidence boundary

P0 is a research/design closeout, not implementation or installed acceptance. No performance gain, Docker compatibility, native zstd product support or Frigate deployment has been demonstrated by this PR yet. Candidate defaults remain gated by P1–P4.
