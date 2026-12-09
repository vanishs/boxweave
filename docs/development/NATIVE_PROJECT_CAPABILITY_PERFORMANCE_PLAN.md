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
- P1.3 (source candidate): centralize preparation and reviewed repair target calculation in a code-owned policy with required capabilities and absent-only defaults. Exact historical stages are reconstructed from the original, with an additional stage only when the selected current policy changes the result. Legacy maintenance observation validates a recorded historical stage, not a newly synthesized current configuration. Forward/retirement/offline paths still require the exact current prepared target; no change to review/ETag, ownership, or scope checks. Current defaults remain empty: interception, compression and cache candidates require P2–P4 evidence before adoption. Explicit preferences (including explicit block or false) survive preparation. Out-of-band changes to an installed Project still require existing lifecycle review; this is not authorization to ignore arbitrary drift. A future release must freeze any adopted stage before changing its policy. New tests exercise exact staged transition, unchanged operator settings, no-op, and scope drift. Both P1.3 policy tests passed in an isolated Go 1.23.2 harness using the same policy logic and minimal stand-in Incus API types; this is not a repository build or SDK/native acceptance. The full checkout remains unavailable from the local container (GitHub DNS resolution failed). Repository compile and native validation are P1.4 gates.
- P1.4 (partial): the two isolated standard-library observation tests passed locally with Go 1.23.2 using exact candidate blobs (4cd5c804dae4c603b6c5ea03e6742bfbb441acef and 0eddd0a7122a6461f6c2112274532c96dd1a4992 before formatting only). Repository Go 1.26.10 build, historical regression and installed acceptance remain pending; local environment cannot resolve GitHub to obtain the full checkout/dependencies. Compile and run repository regressions; obtain effective values and verify fresh, existing and no-op paths on an authorized clean fixture. P2–P4 remain the actual workload/default adoption gates.

### P1.4 — verification follow-up (pending hosted evidence)

- Candidate `1c03cd189aaf2b5936498f621392113607a2af8b`: re-fetched both tuning source files and reproduced their Git blob hashes (`4cd5c804dae4c603b6c5ea03e6742bfbb441acef`, `23845d892f7cf0d652318e9e41453013850f907f`) in an isolated local Go 1.23.2 directory. gofmt -d had no output; both observation tests passed with GO111MODULE=off go test -v -count=1. This is exact-file unit evidence, not a full Go 1.26.10 project build. A local git ls-remote to GitHub failed DNS resolution.
- Extend the existing GitHub-hosted disposable fresh-install lane, rather than adding a workflow: set three harmless explicit tuning preferences and an explicit interception block before installation, leave backup compression inherited, and compare MCP and root prerequisite observations to actual Incus configuration. The existing exact preimage retirement and repeat-stage checks now also cover those explicit preferences. Require a distinct success marker from the installed observation. This does not enable new defaults or alter any persistent development host.
- Initial candidate runs [quality](https://github.com/vanishs/boxweave/actions/runs/48267383425), [installed policy](https://github.com/vanishs/boxweave/actions/runs/48267383346) and [native acceptance](https://github.com/vanishs/boxweave/actions/runs/48267383372) were not terminal at the time of inspection; do not reuse them as proof for the later test changes. Full repository regression, actual installed observations, and compatible upgrade/reviewed-repair evidence remain required before P1 closeout.

### P1.4 — completed dedicated installed lifecycle evidence (2026-12-09)

Exact tested source `f96e4aaf76d199080cfca5b1f17850d5e7e43c45`, local candidate version `1.2.1-dev.pr267` (development-only forward version), SHA256 `43e62ac3258b091bee9077d2c0d1c10d87bf178dc3a80ca5a84c2ae6d33762cf`. Stable source `b03327fe8e699ea3ef221b6d797b4ae695ff1ac2`, verified release binary SHA256 `7721f6ae5a7e9e5e2160beaad1c351b923a8018b63af207839ab7c34eb453cb4`. Dedicated L0-owned Box `bw-pr267-p14-lab`, UUID `3e9500f9-9c67-472f-a237-a9300a92371e`; Ubuntu 24.04.5, Go 1.26.10, independent signed Incus 7.7, dir pool, empty confined user-1001 Project. No outer host permission changes, no inner instance or hardware/quota acceptance claim. All cited Exec originals reached SUCCEEDED with actual guest exit 0.

| Step | Original Exec | Actual observation |
| --- | --- | --- |
| Source | `07c1d9106f15fffb28f7ba53edead049` | Exact checkout, both internal/native and internal/install package suites pass, candidate build and digest verified. |
| A1 preparation | `706c74b069e6d47ff61c15b58be440a8` | Signed Incus 7.7 installed and initialized, confined service account provisioned. |
| A1 review | `3c61793f890c5473464cadefc4374ae1` | Five explicit preferences captured in original Project before Stable installation. |
| A1/A2 | `58c242bbe82dc6370d2b88f3596f854d` | Stable installation active; exact build verified; all five preferences preserved. |
| A3 review | `af723fc470d91c6e01c605e5184a6bab` | FORWARD ready, zero blockers, no pending originals. |
| A3 apply | `b3ef46585dc78619fbfd1672ad246f5b` | COMPLETE; native before/after witness equal, Project/Profile bytes identical; Doctor HEALTHY_OBSERVED, all four tuning observations match. |
| A4 review | `5ee2b25c459aaa4e1287385a84d206a9` | Deliberate snapshots block in empty fixture; DRIFT reports exactly one repairable setting. |
| A4 apply | `0eda4ddb22284579b1ca2f3b18726e71` | Actual reviewed repair returns MATCH; entire Project equals pre-drift candidate; repeated review MATCH/no repairable keys. |
| A5 | `0785f8c613a4e8472ba6595060595ffa`, `82d11462f45d732444afc26c0636ee40` | Repeated upgrade review/apply EXACT_NOOP; PID, manifest, binary and Project unchanged. |
| A6 | `1ca8c3d339942b60ca1a158abebe3287` | Existing disposable lifecycle terminal test helper, exact reviewed normal retirement COMPLETE; binary absent, Incus active, original Project/Profile restored byte-for-byte. |

Explicit baseline: interception block, both compression algorithms gzip, cache expiry 17, automatic update false. Original and restored SHA256: Project `358a36a69b895fd5adf71ddfa9e63b6b056daa023e38ba0f80c77ab31637550e`; Profile `142162dec40246b092da8eb7b61a29999cca9c8e7bd0cb981ef31c3ed6fc6871`. This proves real current-policy installation, forward upgrade, existing reviewed capability repair, no-op and retirement preservation, not a future default adoption or live nonempty workload migration. The lab is retained with controller retired and the original audit archive preserved.

Independent hosted [installed policy run 48268162256](https://github.com/vanishs/boxweave/actions/runs/48268162256) passed all three jobs on exact merge result `a07c54f5d05d816e1a4168d635ff5a0b2cf1f15b`, including the new tuning marker and exact retirement. [Quality run 48268162259](https://github.com/vanishs/boxweave/actions/runs/48268162259) built both architectures but failed generated MCP schema drift. In the dedicated lab, `make mcp-catalog`, `git diff --check` and `make mcp-catalog-check` passed (original `871ada814e2829baaa0d6ec9b234d4f1`); only generated MCP_SCHEMA.json changes, 22 added lines, blob `5cc2ad18b9f0744d2abdd7d934bc708d724dcb21` confirmed by original `c050d154a327aef4b70b4d215d856f25`. Synchronize that exact generated blob. A1–A6 functional acceptance is complete; P1 quality closeout remains pending the corrected head's CI. No changes to default policy, no new MCP tool, no physical GPU or performance claims.

### P2 — installed workload and typed-option evidence (2026-12-09)

P1 closed on exact head `87c2f11964cb03f86d6ccc90331fde488e4f318f`: [quality 48272178836](https://github.com/vanishs/boxweave/actions/runs/48272178836), [installed policy 48272178888](https://github.com/vanishs/boxweave/actions/runs/48272178888), and [S2 48272179109](https://github.com/vanishs/boxweave/actions/runs/48272179109) all succeeded.

P2.1: tagged upstream [Incus 7.6](https://github.com/lxc/incus/blob/v7.6.0/internal/server/project/permissions.go) and [7.7](https://github.com/lxc/incus/blob/v7.7.0/internal/server/project/permissions.go) both require exact allow for enabled allowlisted interception options. Retain the existing typed per-instance opt-in and stop requirement; full is not a compatible superset. No production policy mutation.

P2.2/P2.3: independent native Incus 7.7 in the retired P1 lab, UUID `3e9500f9-9c67-472f-a237-a9300a92371e`, separate restricted user-1002, account bw-p2-test (incus group only), unprivileged Ubuntu 24.04.5 nested container p2-docker. Docker 29.1.3, overlayfs, systemd, cgroup v2; Podman 4.9.3, overlay, systemd. All PASS rows have actual exit zero.

| Original Exec | Condition and result |
| --- | --- |
| `c02d44044dfbe5c9d9310502afc68dd8` | Block refuses mknod opt-in; allow accepts mknod/setxattr, BPF and privilege not enabled; guest starts with AppArmor enforce. |
| `40a18c5686a518956ca18e1890bb3adf` | Allow: Docker pulls and runs hello-world and Alpine. |
| `b5f26ff7f7e4159a6a95c39e16898a70` | Allow cached run passes; block comparison started too early after restart, system bus unavailable, exit 1. |
| `174f3665c1eada205d262680df5db41d` | Block after readiness: cached run passes with identical storage and cgroup drivers. |
| `b641e47b5d66cc4bb9e869d2ee4ced51` | Block: no-cache legacy Docker build with cross-layer file removal, resulting image execution and content assertions PASS. |
| `cd52a7a0910c41fab06b147d23ee97ec` | Block: fresh BusyBox 1.37 pull and run PASS, AppArmor enforce. |
| `80828579818c1a50c950827c4b72f096` | Block: Podman fresh Alpine pull/run PASS. |
| `b77f7ba66471175d2fe70e2cb953e47e` | Allow: same no-cache Docker layer build and content assertions, cached Podman run PASS; mknod/setxattr readback, AppArmor enforce. |
| `737e8d42a9c5ab2cf4a74a5146ac7e03` | Initial negative test incorrectly expected list of empty foreign Project to error; exit 1. |
| `8221a2fba63aead8ec7e42b19b70633d` | Follow-up: foreign list empty, only own Project visible, foreign Project config get denied, own instance visible, no parent sockets in guest, P1 retired Project exact unchanged. |

This is same-guest A/B runtime evidence (not a fresh-install A/B or a full isolation proof). The native test Project retains its original native restricted-user profile; it is not the exact installed BoxWeave managed disk/ACL profile. No BPF interception was required or enabled in these workloads.

P2.4/P2.5: existing L0 stable 1.2.0, Project interception unset, exact GPU Box `d436db3c-9287-4115-89d1-bcb4b201b180`, Intel Skylake HD Graphics 530 PCI 0000:00:02.0. Create, GPU Update and Start succeeded as recorded in the earlier PR comment. Fresh readiness `681d277da2449162e0603163c15d2385` succeeded. No change to L0 Project policy.

- `09c7e7a434ebe218f908c877aa281b45` exit 0: renderD128 present, Intel iHD 24.1.0 VAAPI H.264 VLD reported, actual 45 synthetic frames decoded to VAAPI hardware frames, ordinary Docker 29.1.3 hello-world passed.
- `e00f4a40f48faa0b28a0498d276f5157` exit 0: Frigate 0.16.4 image exact digest sha256:1f8dbaaa4c7c2855c2aef711842d13b0c20bfdc3f28ad88faf66aa1bc219b108; bundled FFmpeg n7.0.2 processed 45 synthetic H.264 frames with actual VAAPI output; mapped only renderD128, no privileged mode, network none.
- `f85134ca893328712812aa7cab62d7f0` exit 0: full Frigate service, synthetic looping local MP4, preset-vaapi; API stats camera_fps 5.88 and process_fps 5.89, live FFmpeg process command verified VAAPI/renderD128. Privileged=false, network=none, no published ports, no real camera, object detection disabled. Test container cleaned up on exit. Bundled decoder test plus live process/stats evidence establishes this Intel workload's feasibility without enabling interception. No claim of AMD/NVIDIA, object detection acceleration, performance gain or arbitrary recursive GPU sharing.

P2.6: add regression tests for exact permission, all four typed options, explicit disable, no implicit enablement, stopped update requirement and separation from other grants. Actual Go test `5818673e7fe3425fe7d38a63edbd1cce` exit 0; gofmt and focused tests pass; exact tested blob `9b03eaed29b806282966f594d5f32c4137edfddd`. Based on current evidence retain existing unset/block default and explicit host-reviewed allow; no demonstrated incremental benefit from globally materializing allow for tested workloads. Further adopted-default decision/installed product typed create/update regression and runtime 7.6 evidence remain open. No hardware for AMD/NVIDIA observed. Preserve both isolated labs for continuation and P2 review; do not treat source 7.6 verification as installed 7.6 acceptance.

### P2 closeout decision and remaining installed regression

The measured ordinary Docker/Podman and Intel Frigate workloads did not need interception. Retain unset/block as the default, keep explicit host-reviewed allow available, and preserve explicit operator values. No permission expansion or new tool is justified by the tested workloads. The existing Go regression tests and all three CI lanes passed on head `9cf3d1169202ed8418f890420bd42fca970827d8` (runs 48288381787, 48288381917, 48288381747). Incus 7.6 is no longer present in the lab's configured trusted APT index (read-only Exec `a2f06681e5373f325ffc90b885f5c7c2`: two 7.7 builds and Ubuntu 6.0 only); test1 status was unavailable. Do not downgrade existing fixtures or use an unverified package. Runtime 7.6 is untested, with matching tagged source checks already recorded. Add the remaining exact typed MCP Create/Update, block denial, running-update refusal and explicit disable verification to the existing disposable hosted fresh install lane. Its new PASS marker must be observed before closing P2. No new workflow or production default changes.

## Revised work plan

- [x] P0 — Source audit, upstream v7.7.0 semantics, read-only installed baseline, design decisions and evidence gaps recorded. Actual effective config, 7.6 native behavior and performance are explicit follow-on gates, not assumed passes.
- [x] P1 — Shared policy design and implementation for reviewed interception support and non-mandatory tuning; preserve exact historical preimages and operator values. Obtain effective Project/server config on clean test fixtures; test fresh install, existing upgrade, reviewed repair, repeat/no-op and unsupported settings. No premature zstd default changes.
- [ ] P2 — Validate unprivileged Docker/Podman compatibility and existing instance interception options with allow, alongside ownership and isolation regressions. Test Incus 7.6 and 7.7 where available. Validate existing shared GPU support and Frigate hardware decode where hardware is eligible; retain no implicit escalation and no unsupported fallback. Adopt default allow only with evidence.
- [ ] P3 — Establish gzip baseline and compare native zstd CPU, elapsed time, archive bytes and restore correctness; determine whether bounded dual-format parsing and truthful image-format support are worth the cost. If justified, implement shared support with backward compatibility before changing either Project default; otherwise keep gzip. Cover image publish/clone/export/import, backup create/export/import and legacy artifacts. No new independent Volume product actions.
- [ ] P4 — Verify actual cache behavior for remote alias and local fingerprint paths, expiry and refresh semantics, existing flags and operator overrides. Test 30-day retention on an isolated fixture; compare disk and download tradeoffs. Do not change auto-update if already adequate.
- [ ] P5 — Applicable unit, integration and installed-native acceptance including L0/L1/L2 where supported; preserve scope, durable originals and historical upgrade/retirement proof. Record actual hardware availability and distinguish physical from nested/software evidence.
- [ ] P6 — Review diff, compatibility, docs and CI; report selected defaults, measured benefits, remaining limitations and evidence before merge.

## Evidence boundary

P0 is a research/design closeout, not implementation or installed acceptance. No performance gain, Docker compatibility, native zstd product support or Frigate deployment has been demonstrated by this PR yet. Candidate defaults remain gated by P1–P4.
