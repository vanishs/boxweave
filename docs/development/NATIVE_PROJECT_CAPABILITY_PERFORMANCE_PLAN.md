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

### P2 final acceptance — 2026-12-09

The final installed typed Create/Update regression passed on PR head `4f36c944273f3c4d51385e33dd39eb314b8dcdaa` and actual merge-result source `7e26c7607c74ecd017bd08b02653fd7eb67a95ce`. The [installed policy run 48297240935](https://github.com/vanishs/boxweave/actions/runs/48297240935), [quality run 48297240929](https://github.com/vanishs/boxweave/actions/runs/48297240929), and [S2 run 48297240901](https://github.com/vanishs/boxweave/actions/runs/48297240901) all succeeded. Fresh job [148279783156](https://github.com/vanishs/boxweave/actions/runs/48297240935/job/148279783156) recorded the actual terminal marker `PROJECT_INTERCEPTION_INSTALLED_CREATE_UPDATE=PASS` (not just the workflow's grep command), with original IDs for block Update refusal `28d07ef101cfb350539a57c2cf17aba6`, allow Create `4c9ebe8bb07ac40abab7a9b5ee4a7952`, allow Update `e586868837f96f4ea66217e5d97dee67`, running Update refusal `42560a2000be5e45cf22fa00fa73be51`, explicit disable `e78f32481240202dffe95eb7af259ad1`, and restored-block refusal `a1471949f066ef3f1dff5d37365cbd7e`. This extends the previous same-guest native workload and Intel physical GPU evidence to the installed BoxWeave typed lifecycle.

P2 decision: **retain the current default (native inheritance/unset or explicit block) and preserve host-reviewed explicit allow**. The measured workloads provide no incremental compatibility benefit justifying default permission expansion; explicit opt-in remains supported. No new MCP tool, no automatic syscall enablement, no changes to compression or cache defaults. Runtime 7.6 remains an explicit coverage limitation (matching tagged source confirmed, trusted package no longer available in the lab's index); AMD/NVIDIA and object-detection acceleration remain untested. P2 is complete within the available evidence scope; P3 is the next development phase.

Synchronization: the tested merge-result commit `7e26c7607c74ecd017bd08b02653fd7eb67a95ce` contains both the previous PR head and current v1 `717eadf04ee96b07d342848f7b00c469f306d7e4` (comparison against each showed zero behind). The one incoming v1 commit changed 13 files with no overlap with the PR's 16 changed files. Adopt that exact already-tested merged history on the topic branch, then record this documentation-only closeout. No force push, no merge of #267 into v1. The resulting new head still needs its normal CI verification; prior evidence belongs to the exact tested merge result.

### P3.1 — native compression benchmark and round-trip evidence (2026-12-09)

Exact starting PR head `6cbb73a3076ec918b40dff1b62041f93e2180985`: all three CI runs (48309358752, 48309358893, 48309359010) succeeded. No product code or default change in this benchmark.

Dedicated inner native Project user-1003 (bw-p3-test, incus group only) inside L0 Box `3e9500f9-9c67-472f-a237-a9300a92371e`; Incus 7.7, Ubuntu 24.04.5, dir pool, 4 CPU / 8 GiB outer Box, source instance stopped. Native gzip 1.12 and zstd 1.5.5, no pigz installed. Incus [v7.7.0 compressFile](https://github.com/lxc/incus/blob/v7.7.0/cmd/incusd/images.go) prefers pigz if available, so these results are specific to this actual gzip path, not a universal guarantee. Source image transferred offline with exact fingerprint `c3fc9450f19775c3119fac9b78880d93b1651db187c77d56c0026f19d1e8a6bd`. Synthetic dataset: deterministic 32 MiB pseudorandom bytes (seed 267) and 32768 repetitive log records (~37 MiB), plus real Ubuntu root filesystem. Expected hashes `3b2814861e350041ec7cd2b0a0fabb56d46d505fdfee3699f8a4af72b5f4c814` and `b84948479458f525cda600dec3b50a240970d5b2336c961169b4f2a9c361fdb2`. No real user data. No changes to the outer host, existing P1 retired Project or P2 permission policy.

Backup benchmark: stopped instance, native nonoptimized root-only instance-only export, explicit gzip or zstd, three repetitions in alternating order (gzip/zstd, zstd/gzip, gzip/zstd), native default compressor levels, no OS cache flushing. Time is monotonic wall time; CPU delta is aggregate outer Box cgroup usage including daemon and incidental guest activity, not isolated per-compressor CPU. CLI decode-to-null uses the corresponding installed executable; not a measurement of the BoxWeave Go parser.

| Metric | gzip | zstd | Interpretation |
| --- | ---: | ---: | --- |
| Export median wall seconds | 36.749 | 18.520 | 49.6% lower |
| Export median Box CPU seconds | 48.268 | 25.118 | 48.0% lower |
| Export median bytes | 220228639 | 207756172 | 5.7% smaller |
| Decode-to-null median wall seconds | 4.170 | 0.825 | 80.2% lower |
| Decode-to-null median Box CPU seconds | 4.169 | 0.933 | 77.6% lower |
| Native import wall seconds (one each) | 6.097 | 2.711 | 55.5% lower |
| Native import Box CPU seconds (one each) | 8.984 | 5.154 | 42.6% lower |

All export round wall seconds gzip 36.749 / 44.432 / 36.707; zstd 18.520 / 19.286 / 18.456. Both restored native instances had the two expected SHA-256 file values, checked by stopped-instance native file pull. The first restored gzip instance could not start because Incus retained a source NIC MAC that was already defined. This is an identity conflict, not compression corruption; no network check was disabled. Do not conflate raw native backup import with BoxWeave's portable root projection/new identity. Native backup restore data is verified, native backup boot is not.

Unified Image benchmark: one pair on the same stopped source, explicit unified publish, exact export bytes SHA-256 equal native fingerprint, delete only the test publication, reimport exact file, init a new native instance, start, verify both file digests inside the booted clone, stop/delete test clone. Both passed.

| Metric | gzip | zstd |
| --- | ---: | ---: |
| Publish seconds | 37.327 | 18.578 |
| Publish Box CPU seconds | 48.639 | 25.363 |
| Unified bytes | 220212089 | 207764751 |
| Export seconds | 0.864 | 0.803 |
| Reimport seconds | 0.908 | 0.921 |
| Clone init seconds | 5.824 | 2.652 |

Unified fingerprints: gzip `3b5546950f4bb4d5a5d1df645e83ee93e9e0e57e41753cd26fe362a223793a07`; zstd `9d99262037677e69cfa624cbf50d9b820a4ddaf9fd3a4462131dddc2063f21fb`. Actual magic 1f8b0800 vs 28b52ffd. Image timings are single samples, not repeated medians. No image transfer-speed claim (local import/export and same lab only).

Original operation evidence:
- `cb9187861f6b6c54bcec2812c4c3b139`, `af3168410300e82676fc96726cfc2dd5`: preflight and first synthetic source setup PASS.
- `df94afd6ec21db0a899553d92c71eafa`: initial backup refused because P2 Project lacks backups permission; exit 1. `3e97745fdbc00726e7c2b828a46ee22c`: separate P3 Project provisioned with explicit backups/snapshots capability, direct local cross-Project copy needs source network listener and refused; exit 1. `e26b358a1d5cd54344748c16689e4944`: exact split image exported, no network listener change.
- `b507d26695b7fc5ac5a61a27dfb3e048`: offline exact source import, initial gzip export/decode/native import exit 0 individually; guest script exit 1 on duplicate-MAC start refusal. `df9270388abb92ed28715bc9fa76cfbe`: stopped gzip restore hash verification PASS, exact test restore deleted.
- `aa37bb44dfef64058456471ef48abd7b`: remaining five backup exports and decodes, zstd native import and stopped file hashes, final medians, actual exit 0; P3_NATIVE_BACKUP_BENCHMARK=PASS.
- `71deafda93a92dd3e7192fa045324799`: gzip image publish/export/import/init all exit 0; script exit 1 from misplaced CLI --project after exec's argument separator (not failed clone start). `d0289e8b8b43a404f5aabf11984251bb`: existing gzip clone file check, zstd full image round-trip and clone hash checks PASS, actual exit 0; P3_NATIVE_IMAGE_BENCHMARK=PASS.

Retain `/root/pr267-p3` in the isolated lab: first-round gzip/zstd backups, actual unified image files, expected hashes and JSONL measurements; the two image publications and stopped source remain for product regression. Restore and clone test instances were removed after checks. Initial P2-Project P3 source was removed only after equivalent source verification in the dedicated Project.

### P3.2–P3.5 implementation gates

Measured results justify implementing zstd support, but not immediately switching Project defaults. The current backup writer explicitly chooses gzip; archive import/portable projection is gzip-only and unified image export labels bytes incus_unified_gzip. Existing dependency github.com/klauspost/compress v1.20.5 already provides a streaming decoder, header decoding, concurrency, memory and window limits. It accepts more than one frame by default; a bounded decoder alone does not preserve the existing exact single-stream/trailer policy.

- P3.2: shared bounded compression detection and reader for root backup/unified image; keep existing tar path/root validation and expanded/logical/entry limits. Require exact supported frame extent (reject trailing, concatenated, skippable, dictionary-dependent, truncated and unsupported content), cap window/memory and concurrency, honor cancellation. Use existing library for actual decompression/checksum; do not extract untrusted archives or trust filename. Test real retained Incus files and adversarial malformed/oversize fixtures. Keep gzip strict and backward compatible.
- P3.3: truthful independent unified zstd image format, exact compressed fingerprint and state/provenance validation; preserve existing gzip/split formats. Audit publication options, durable intent, export/import and portable projection paths. Prefer shared implementation, no silent transcode or format mislabel. Explicit supported choices remain compatible; generated MCP schema/docs and client acceptance updated as required.
- P3.4: actual installed product backup/image lifecycle (publish/clone/export/import/restore) for both formats and old gzip artifacts; compare product-level elapsed/CPU and bytes with native baseline. Check downgrade/older-client implications before emitting a new default format; no Volume scope expansion.
- P3.5: choose defaults only after P3.2–P3.4 pass. Separate backup vs image decisions if required; preserve explicit administrator settings and exact historical upgrade/uninstall preimages. Do not make optional performance preferences required security capability drift. No default change in P3.1.

### P3.2 — strict shared compression reader (source and native fixture verification)

Implement bounded single-frame zstd read support using the existing klauspost/compress dependency (same version, now direct). Validate the ordinary frame extent from seekable staged input before streaming decompression: header/window/content-size checks, dictionary/skippable rejection, bounded block headers, exact compressed end and checksum length, context cancellation. Library validates decoded blocks/checksum; retain existing expanded/logical size, entry count, tar/root, ownership and trailing zero-padding checks. Decoder concurrency one, maximum window/memory setting 64 MiB; this bounds decoder window, not total process RSS. Gzip retains its original single-member and tail checks; projected root image output still gzip BestSpeed. No default/format label change in P3.2.

Dedicated exact source checkout `85eca2ab763bf4ac5476a1613e0473db67ca609f`, Go 1.26.10. Original `9e96b78b1b16d5de67ec94ebd0902160` guest exit 0: focused strict malformed input, cancellation, gzip legacy projection, zstd root projection and all four real Incus backup/image archive scans passed. Actual single-pass native fixture scan wall times (one sample each): gzip backup 4.06s, image 3.88s; zstd backup 1.25s, image 0.88s. No production install claim. Tested Go/mod blobs: `go.mod` `63d3a46f7aec1343d9101963adc29f06733f26e8`; `internal/native/backup_image.go` `69886ff9fe94a6307c3fc86a3250b0a205a0206c`; `internal/native/archive_compression.go` `36f80b88002f8d51b4a39c063dc0677a9996d58c`; `internal/native/archive_compression_test.go` `e3a926ebe66f3dc0a48537259643b20bbf7f2599`. P3.3 must now label exact native compressed bytes truthfully and preserve durable provenance. P3.4 installed round trip remains pending.

### P3.3 — exact product format and opt-in compression

Image publication accepts explicit gzip or zstd using the existing option and native extension check. Persisted intent admission accepts the same closed choices. Exact unified image export selects its format from the validated scan, then re-verifies actual bytes and SHA-256 native fingerprint before sealing. State lineage supports incus_unified_zstd with the same exact digest rule as incus_unified_gzip; split remains unchanged. Projected private root images retain gzip BestSpeed output. No new tool or database migration.

Managed backup creation uses zstd only when the verified Project explicitly sets backups.compression_algorithm=zstd; otherwise it retains historical explicit gzip, including inherited or unsupported native preferences. Reuse the already-checked Project config. Never pass arbitrary compressor strings. No default change.

Original `c37dcbd2c3da6a92bb81842c13f42ccd` guest exit zero: real fixture scans/fingerprint verification, label/digest mismatch, compression selection, state admission and provenance tests passed; control package compiled. Generated catalog/schema checked (37 tools). Tested blobs collected in original `8c095caa405d42410fec8cdabad1e4ff`. Installed lifecycle and product timing comparison remain pending P3.4.

### P3.4 — installed compression acceptance candidate

Extend the existing disposable fresh-install hosted lane using its existing client and original-operation polling, not a new workflow or credential path. Use the same stopped source and synthetic HTTP marker for gzip (inherited backup setting and explicit gzip publication) and zstd (explicit Project backup preference and publication). Verify backup create/export/delete, sealed artifact import/new Box, boot/readback, exact unified format and fingerprint, image import/new identity, clone with native Project compression preference, retained intermediate image export, and exact cleanup. Read the first four artifact bytes via the normal bounded read tool, verify range SHA-256 and actual magic, compare exact image fingerprint and sealed digest, and verify the booted file's SHA-256. Record one paired sample of original-operation wall time, aggregate busy VM CPU time including Incus, and sealed bytes; polling and other VM activity are included, so these are not isolated compressor timings. Restore exact pre-test Project preferences before existing normal retirement. Stop on an unresolved original rather than replay or blind compensation.

New PASS markers must be observed in the actual hosted job. No default change or P3.4/P3.5 completion claim yet.

### P3.4 installed results and acceptance corrections

Hosted fresh job [148438364952](https://github.com/vanishs/boxweave/actions/runs/48341902392/job/148438364952), head `b26086b0c74b42b4dd380082eef873f6b80e4b60`, recorded both actual `PROJECT_COMPRESSION_GZIP_ROUNDTRIP=PASS` and `PROJECT_COMPRESSION_ZSTD_ROUNDTRIP=PASS`. Backup create/export/import/start/file SHA-256/cleanup, image publication/exact magic and fingerprint/export/import/start/file SHA-256/cleanup, and clone with native Project preference/retained image export/cleanup all completed for both formats. Examples: gzip backup import `a1b1d62e3313f841506a061c3571078a`, zstd backup import `3ff87dfd948843c7b75b6a3abc9f601c`, gzip image export `bdb5a06a8b1acf74df10f723fed21303`, zstd image export `22a430fe1eea17a2f2b78fa98e6e2711`, gzip clone `220fdc557d732020d5ad2b18a8db09b4`, zstd clone `3294315c9d8754be18f13158d322ccca`. The job failed AFTER those markers: Incus CLI project unset supplied an invalid empty compressor. No final lifecycle or retirement marker, and metric rows had not yet been emitted. Do not claim full P3.4 closeout.

Independent native fixture original `0aab278878748e876de01b5f0d92fa09` exit zero, actual `P3_NATIVE_EXACT_PROJECT_RESTORE=PASS`: full normal Project edit restores both previously absent compression keys and all other writable fields exactly. Use that same path in hosted acceptance, with exact expected live Project comparison before restoring the pre-test configuration. Emit measurement rows before each roundtrip marker.

Full exact-source Go regression original `d909c822318ab3edbc7947952dd755bb`: native, control, install and MCP catalog passed; state failed only the empty algorithm subtest on "table schema_version already exists". Empty Go subtest name becomes #00, which can collide with SQLite URI fragment semantics in test paths. Use explicit inherit name, no product ledger change. Original `abd6042302a53e656365f702393301c2` passed focused tests three times; corrected source blob `0beb81f02e94965fb34a90068dcbc03a051e9df9`. Python compile and diff check PASS in original `7b3bbf686200d236a498a6d076864f94`; corrected harness blob `340d8cf9435cf4a456782c801c492d5d50b008ef`.

P3.5 owner-approved decision: both Project compression defaults zstd when absent; preserve explicit preferences (including gzip), retain historical gzip read and exact export formats, never rewrite existing artifacts. Prepare an exact versioned migration/retirement witness and verify fresh install, reviewed historical preparation, upgrade, no-op and retirement before closure. Do not treat the two runtime PASS markers alone as completed P3.4 cleanup. No default materialization in this correction.

### P3.4 final installed acceptance — 2026-12-09

Corrected head `49a3cd8dc77424893ba4eecc7c3de42b72966cc8`, [installed run 48343751242](https://github.com/vanishs/boxweave/actions/runs/48343751242) succeeded in all three lanes. Fresh job [148445032009](https://github.com/vanishs/boxweave/actions/runs/48343751242/job/148445032009) emitted all genuine gzip/zstd round-trip, installed lifecycle, and exact native retirement preimage markers. Both archive formats completed backup restore and boot, image publish/export/import/boot, clone and retained-image export with verified bytes, exact fingerprints, and synthetic marker SHA-256. Final full native Project and Profile were restored exactly. P3.4 functional acceptance complete.

Single paired product sample (wall time includes operation polling; busy CPU is aggregate VM time, not isolated compressor CPU). Values in seconds unless bytes indicated:

| Stage | gzip wall | zstd wall | gzip busy CPU | zstd busy CPU |
| --- | ---: | ---: | ---: | ---: |
| Backup create | 8.053 | 2.521 | 17.75 | 4.33 |
| Backup export | 1.511 | 1.510 | 0.78 | 0.71 |
| Backup import | 17.090 | 13.571 | 27.81 | 23.50 |
| Image publish | 8.045 | 3.019 | 18.16 | 4.92 |
| Image export | 6.533 | 2.517 | 5.81 | 1.94 |
| Image import | 13.063 | 9.049 | 21.52 | 16.54 |
| Clone | 12.077 | 6.544 | 25.00 | 10.29 |

Backup bytes 186482741 vs 172769181 (7.35% smaller). Published image bytes 186472455 vs 172774464. Exact originals and full digests appear in PROJECT_COMPRESSION_METRIC log rows. This is a product-level comparison on one hosted fixture; native P3.1 medians are separate. No universal speed guarantee.

### P3.5 — owner-approved absent-only defaults, candidate implementation

Prepare both absent compression preferences as zstd through the existing reviewed Project preparation policy. Preserve every explicitly present value, including gzip and unsupported native choices; managed backup retains its historical gzip fallback for non-zstd settings. No implicit recompression, database migration, extra MCP tool, or permission expansion. Private root projection still produces gzip. Exact historical v1.2.0 witnesses remain based on the released capability map, not current preparation. Missing defaults are included in the reviewed preparation target (not a new security permission); partial historical transforms are refused. P4 must preserve this exact compression stage independently before adding another default.

Fresh reviewed package simulation/apply includes zstd (Incus 7.7 package Depends in the lab did not include the external zstd executable, original `e989233bca5a9c660a351bc53da31ab0` and `f6650614bb71b441238b83e6b904645a`); manual/existing daemon setup requires the administrator to ensure that executable is available. No automatic shared daemon or host package change on reuse.

Fresh hosted fixture now starts with both keys absent and tests both materialized zstd defaults through actual Backup, Image (omitted publication option) and Clone, then explicit gzip on the same fixture, restoring its exact installed Project before normal retirement. Add one independent disposable compression-upgrade lane to the existing workflow: pinned verified v1.2.0 install with explicit image gzip and absent backup, reviewed stopped-controller historical preparation for exactly the absent backup value, actual forward upgrade to the candidate, unchanged Incus/Guard, Doctor and exact-noop, and exact original Project/Profile retirement. Use existing supported reviewed paths; do not modify immutable records or relax scope checks. Actual historical and fresh-default acceptance markers remain required before P3 closes.

Dedicated worktree based on `49a3cd8dc77424893ba4eecc7c3de42b72966cc8`: complete install suite, gofmt, shell/Python syntax and diff check passed in original `68c463a876d701c11ac229325d7c30a2` (19.244s install suite, guest exit zero). Candidate exact tested blobs collected in `160393ba0167595b2a069c451397a019`. New installed lane has not run yet; final CI and installed acceptance are not claimed. No production deployment.

### P3.5 historical fixture candidate identity correction

Hosted [compression-upgrade job 148454633165](https://github.com/vanishs/boxweave/actions/runs/48346419727/job/148454633165) on merge source `8fd28caad5641c6b0f30a194573a55e2335396b7` successfully installed the pinned v1.2.0 source. Historical preparation returned UNVERIFIED / PROJECT_REPAIR_HISTORICAL_CANDIDATE_UNVERIFIED before any Project repair. The fixture passed the ordinary runner-owned build output to forwardCandidate, which requires a root-owned regular source file with safe mode and single link. Follow the existing pr203 forward-upgrade fixture's root-owned immutable candidate staging pattern, independently verify the exact digest and ownership/mode, and retain the normal review and approval checks. No product check is relaxed. This correction is test-only; actual historical completion and fresh-default acceptance must still be observed.

### P3.5 final functional acceptance and S2 follow-up

The exact head `176e2a17c0488e63eb3bb2cf6f918a438dd13ced`, merge source `f66ac2250e11d96c73a456290576bbeda555b6ac`, passed [Quality Gate 48347698966](https://github.com/vanishs/boxweave/actions/runs/48347698966) and all four [installed jobs 48347698791](https://github.com/vanishs/boxweave/actions/runs/48347698791). Fresh job 148459284011 emitted actual PROJECT_COMPRESSION_ZSTD_ROUNDTRIP, GZIP_ROUNDTRIP, INSTALLED_LIFECYCLE, MATERIALIZED_DEFAULTS and FORWARD_INSTALL_SCOPED_RETIREMENT_EXACT_NATIVE_PREIMAGE PASS markers. Historical job 148459284123 emitted PROJECT_COMPRESSION_HISTORICAL_UPGRADE and HISTORICAL_RETIREMENT PASS: pinned v1.2.0, absent-only reviewed migration, explicit gzip retained, forward upgrade, Doctor, exact no-op and original Project/Profile retirement. Both legacy incompatibility lanes succeeded.

[S2 run 48347699190](https://github.com/vanishs/boxweave/actions/runs/48347699190) passed 29 of 30 jobs, including nested S25, but scoped-s2-native job 148459793412 failed after successful backup export/readback (173093952 bytes, 1321 verified pages) because the independent older archive witness unconditionally invoked gzip.NewReader. Correct that test-only witness to recognize actual gzip/zstd bytes, preserving all existing digest, bounded tar, ownership and end-to-end checks. Exact updated Go probe compiled with diff check in dedicated lab original `1ea223e205349882027fb4d7132f4255`, guest exit zero, blob `03902f2005f764540d3c70d185f9d7119005880e`. This is not a new product behavior change. P3 functional implementation and its dedicated installed acceptance are complete; final S2/combined-head CI is still required. Do not claim the failed S2 lane passed.

### P3 final combined-head gate

Exact synchronized head `116fe4e1221a7b0ec9e3b5cfe97c2b15078e755d` passed [Quality Gate 48371165095](https://github.com/vanishs/boxweave/actions/runs/48371165095), [installed policy regression 48371164957](https://github.com/vanishs/boxweave/actions/runs/48371164957) and [S2 real native acceptance 48371165243](https://github.com/vanishs/boxweave/actions/runs/48371165243). The earlier failed S2 witness is superseded by the successful corrected combined-head run. P3 is closed.

## P4 — cache retention and refresh decision (2026-12-09)

### P4.1–P4.2 — real restricted remote and fingerprint Create

Reuse the dedicated L0-owned Box `3e9500f9-9c67-472f-a237-a9300a92371e`, independent Incus 7.7, restricted Projects user-1004 (30 days/true) and user-1005 (10 days/false). Prior detailed [checkpoint](https://github.com/vanishs/boxweave/pull/267#issuecomment-7561331442) records the tagged Incus source audit, exact cache identity, root-versus-restricted reuse caveat and earlier Ubuntu 24.04 measurements. Root-admin cross-Project reuse can inherit an existing AutoUpdate flag; the ordinary restricted actor's fresh record observed its own false preference. Do not infer retroactive flag rewrites or automatic cross-Project access.

| Actual stopped-instance Create | First remote alias | Repeat remote alias | Exact local fingerprint |
| --- | ---: | ---: | ---: |
| Ubuntu 24.04, 30d/true (root actor) | 19.068 s | 3.891 s | 3.897 s |
| Ubuntu 24.04, 10d/false (restricted actor) | 18.065 s | 3.983 s | 3.927 s |
| Debian 12, 30d/true (restricted actor) | 15.603 s | 3.028 s | 3.022 s |

New original `5834c798bf9a485a91e61aefc235db98` reached SUCCEEDED, guest exit 0, P4_RESTRICTED_30D_CACHE=PASS. Exact Debian fingerprint `c2c08f4bc9e54bfaf5dc1605e400c612369ba1147b0db5de2e92cb5babf85db2`; each sample retained cached=true/auto_update=true, source alias debian/12, same fingerprint and UploadedAt, advancing LastUsedAt. Instance deletion left both cached images retained. Actual distinct added image files totaled 111,571,624 bytes (106.4 MiB); first Create guest eth0 RX/TX deltas were 117,045,885/2,778,974 bytes; repeat and local fingerprint both recorded zero RX/TX deltas. These are guest-interface counters, not per-remote HTTP accounting. Earlier Ubuntu files totaled 142,672,540 bytes (136.1 MiB) once physically, shared by two logical cache records. The two distinct images total 254,244,164 bytes (242.5 MiB) of image files, excluding storage volumes, database and instance cost. Cache hits demonstrably avoid transfer in the Debian sample. The timing samples are not a controlled comparison of 10 versus 30 days, nor a long-term workload distribution.

### P4.3 — actual native expiry, shared references and changed remote alias

Adapt the pinned Incus [test_image_expiry and test_image_refresh](https://github.com/lxc/incus/blob/v7.7.0/test/suites/image.sh) to two temporary Incus 7.7 daemons with independent data, sockets, device-monitor directories and loopback-only source. Use synthetic non-running container images, independent dir pool and Projects p10/p30. No existing Lab daemon database, daemon-global configuration or clock changes. Only the disposable target database receives exact synthetic LastUseDate aging, following the upstream test methodology; the actual native prune worker performs deletion. Temporary global expiry changes only trigger native pruning within that isolated target; Project expiry overrides remain 10/30.

Original `d6419765cc332728a1fdea1ef906834a` SUCCEEDED, guest exit 0:

- P4_NATIVE_20D_PRUNE_AND_SHARED_RETENTION=PASS: age two cache records to 20 days; p10 record removed, p30 record and shared physical image file remain; independently imported non-cached image remains.
- P4_NATIVE_CHANGED_ALIAS_REFRESH=PASS: replace source alias with a distinct image; native manual refresh changes the destination fingerprint and alias, preserves LastUsedAt and auto-update flag, removes the superseded Project image.
- P4_NATIVE_31D_PRUNE_OWNED_RETAINED=PASS: age new p30 cached record to 31 days; native prune removes its record while the non-cached image remains.
- P4_NATIVE_FIXTURE=PASS. These are synthetic age boundaries executed against the real native worker, not 31 days of elapsed wall-clock operation. Test source is a native Incus public remote on loopback, not the public Simplestreams service.

Lab fixture directory `/root/pr267-p4/native-fixture.hVTWU0`; script `native_cache_fixture_v2.sh` SHA256 `481a3b36070fb3f55239b20c6ebcbaa7b4837fa531814df73d9b6c4a9c81dc9c`. Earlier fixture setup failures were missing packaged daemon path/library environment and missing jq; the successful test used the installed package environment and Python JSON assertions. Original main Lab Incus service remained active with PID 13503, confirmed in `074b0dfa2ed3b6fe531c523362546f54`; temporary processes were stopped. Device-monitor/KVM warnings do not invalidate stopped-container image tests; no VM or physical-device claim.

### P4.4 — actual automatic refresh and explicit false override

In the same temporary daemon pair, independently create cached images with distinct initial fingerprints and true/false Project preferences; move both upstream aliases to different new fingerprints. Original `4dceacd476306d471a015f732fdbea35` prepared the cache and changed source aliases, but exited nonzero because the default log level omitted the informational completion marker. Do not count that command as a pass. Follow-up original `e89920727fb535a7b30f9bf5461156cc` SUCCEEDED, guest exit 0, logged native Updating images/Done updating images and P4_NATIVE_STARTUP_AUTO_UPDATE_FLAGS=PASS after starting the temporary daemons with verbose logging. True entry moved to fingerprint `984cfcdbd1b700f7f6a9ca1197a735fea18fdb85de783cfd8017cec8b7166575`, retained cached/auto_update=true, and old Project record absent. False entry remained on `54bab3e75ef4f24c58416d24c27892ada3d8ffc8ef359c5d54074da5a4470cfc`, retained cached=true/auto_update=false, despite the changed remote alias (`649c8d42b91f59763ef65ad9afc66f0f52017acc8c7d5b8e33aafab97a6d4680`); new false-Project record absent. This proves native startup automatic-refresh selection and preservation of explicit flags, not a six-hour elapsed periodic run or a cross-Project refresh guarantee. The original source cache image reimport correction and log-observation correction affected only disposable test fixtures.

### P4.5 — selected cache policy

- **Remote cache expiry:** retain native inheritance (upstream default 10 days), with 30 days a validated operator choice for projects with known 10–30-day reuse. The 20-day test proves the retention difference; the real image tests quantify the avoided transfer and distinct disk cost. They do not establish the frequency of 10–30-day reuse on actual user workloads or available storage headroom. Materializing 30 for all absent Project settings could override an intentional inherited server preference and lengthen unused-image residency. No blanket default change is justified by this sample. Reconsider 30 as a default if representative idle reuse and disk pressure evidence supports it.
- **Automatic update:** retain native inheritance (upstream default true) and explicit Project/record choices. Native cache hits and actual changed-alias automatic refresh are sufficient; no custom refresh scheduler, flag rewrite, or refresh-interval change.
- No product or policy-code change, new MCP tool, archive format change, new historical stage, or daemon-global tuning. P3 compression-only policy and historical preimages remain exactly as tested. P4 is a completed evidence-based decision, not a claim that 30 is materialized by BoxWeave. P5 remains separate applicable cross-layer/product acceptance; P6 remains final review. Actual 30-day retention under the native prune algorithm is validated, not a long-term disk-growth benchmark.

## P5 — integrated acceptance and owner-selected interception default (2026-12-09)

The combined product source at `116fe4e1221a7b0ec9e3b5cfe97c2b15078e755d` passed all 30 S2 jobs in run 48371165243. Actual S25 job 148543485441 reported L0/L1 authenticated lifecycle, L2 Create/Exec/Update/Stop/Start/Delete, exact native UUID and ledger, IPv4/IPv6 gateway/egress, cross-layer identity refusal, foreign packet/socket denial, restart/recovery and no duplicate dispatch. The scoped-s2-native job 148543907613 passed the corrected backup/image witness. Fresh installed job 148543484436 recorded tuning, interception, both compression round trips, materialized compression defaults and exact retirement PASS. Historical job 148543484379 recorded actual upgrade and retirement PASS. Quality and both CGO architecture builds passed. The subsequent `1f261e6791f509d5c84877c3ceff5b386c17957f` commit changed only this plan; its own installed and quality runs 48390305959 and 48390305776 succeeded; S2 run 48390305748 was still running at observation.

Read-only persistent controller observations: L0 stable 1.2.0 / Incus 7.7 remains ready (receipt 51d51d70be2c80b4620a90e4a38cce14), with Intel GPU and unrelated GC review items. L1 test3 1.2.0-0.gpu.9 / Incus 7.7 remains ready (receipt 2dba64635082a0ac15a46b98155c74d1), with a retained UNKNOWN Start. L1 test1 status failed; do not infer live compatibility. Do not upgrade these existing controllers or modify their retained originals for this PR. The dedicated L0-owned lab `3e9500f9-9c67-472f-a237-a9300a92371e` is healthy with independent Incus 7.7 and retired controller (Exec 59eff77f83f3096e0d1e165e910fdb54, guest exit 0). Physical quota, AMD/NVIDIA and installed Incus 7.6 are not established by these observations.

During P5 the owner selected `restricted.containers.interception=allow` as the absent-only preparation default, superseding the earlier P2 default decision (the P2 workload observations remain unchanged). This is a deliberate Project-level permission expansion relative to block; it is not evidence that interception was necessary for those workloads. Retain explicit block/allow and other existing values, per-instance opt-in, native preflight and stopped-update requirements, and the existing typed interface. No implicit syscall setting, raw config passthrough, or privilege grant. Preserve the independently frozen compression-only P3 candidate stage and released v1.2.0 history; exact current and historical policy comparisons, review, ETag and retirement remain in force. Do not silently change running installed Projects.

Source candidate developed in a clean detached worktree of `1f261e6791f509d5c84877c3ceff5b386c17957f`, original d64e819b8a0f67835a5980a237f433b0 guest exit 0: complete internal/install suite (19.320s), gofmt, diff check, shell syntax and Python compile PASS. New regression covers absent, explicit block, allow, full and empty; historical P3 exact stage, no-op, reviewed transition and partial-history rejection. Extend the existing hosted install-policy workflow: fresh lane proves actual default allow, no implicit instance options, typed opt-in, stopped-update rules, block denial and exact restoration; existing compression-upgrade lane preserves explicit block, and new interception-upgrade lane verifies absent-only reviewed migration and exact original retirement. These changed installed paths require new actual PASS markers. Prior combined-head evidence is not final proof for the changed default.

P5 remains open until the updated candidate passes required quality/build/native checks and the added installed assertions. P6 remains separate. Cache decisions and both compression defaults remain unchanged.

## P5 final acceptance and P6 review (2026-12-09)

The exact topic head `9e4fc6589eac86a8e477f2cca8cd84bc82985c31` passed [Quality Gate and dual-architecture distribution](https://github.com/vanishs/boxweave/actions/runs/48392865747), [installed policy (5/5)](https://github.com/vanishs/boxweave/actions/runs/48392865351) and [S2 native (30/30)](https://github.com/vanishs/boxweave/actions/runs/48392865615). Installed jobs used merge-result `43a66449814fad898cf9ee43940c98549b4b72fd`, verified one commit ahead with zero changed files. The [P5 closeout comment](https://github.com/vanishs/boxweave/pull/267#issuecomment-7564628679) identifies actual fresh default/no implicit options, typed Create/Update, reviewed absent-default migration, explicit block preservation, both compression round trips, exact retirement and two-layer native lifecycle witnesses. P5 is complete.

P6 reviewed the complete 41-file product delta against v1 `7bbce3678ef398ec3318b68fd03314eecd911ecc` (22 commits ahead, zero behind at review). The dedicated Lab's indexed tree matched the tested head exactly; full PR whitespace/diff check passed in original `02ee8ae96c685f0ea6eacbab08286d0d` and targeted contract/diff review `66efccfb2511e23e0c476b2a2b305d2f`, both guest exit zero. No outstanding inline review threads were observed. Reviewed absent-only preparation and exact historical preimages, native versus observed tuning, single-frame bounded archive input, actual export format/digest and durable admission compatibility, and existing MCP contract/documentation. No additional product changes are selected.

### Final default decisions

| Setting | Prepared Project when absent | Explicit operator value |
| --- | --- | --- |
| `restricted.containers.interception` | allow | preserved; instance options remain opt-in |
| `backups.compression_algorithm` | zstd | preserved; managed backup uses zstd only for exact zstd, otherwise historical gzip |
| `images.compression_algorithm` | zstd | preserved; native publish inherits unless explicitly selected |
| `images.remote_cache_expiry` | inherit (upstream 10 days) | preserved |
| `images.auto_update_cached` | inherit (upstream true) | preserved |

The P5 owner decision supersedes the P2 default-block decision, not the earlier observed workload results. Existing hosts require the applicable reviewed preparation and forward-upgrade path; no silent live migration, schema version change, daemon-global configuration change or new MCP tool. Existing gzip artifacts remain readable and exact exports are not recompressed. Older consumers may not understand zstd artifacts; manually installed native hosts must have a working zstd compressor. Project tuning is observed configuration, not enforced performance proof.

The paired P3.4 hosted sample reduced backup creation from 8.053 s to 2.521 s, image publication from 8.045 s to 3.019 s, image export from 6.533 s to 2.517 s and clone from 12.077 s to 6.544 s. Backup bytes decreased 7.35%. These are fixture-specific measurements, not general guarantees. P4 confirmed cache hit transfer avoidance and actual 10/30-day retention boundaries, but not production reuse frequency or elapsed long-term storage growth. P2 demonstrated Intel physical GPU/Frigate and Docker/Podman on its earlier fixtures, not new hardware acceptance on the final candidate.

Remaining evidence limits: installed Incus 7.6, AMD/NVIDIA, arbitrary-depth GPU execution, physical quota, and real elapsed cache aging/refresh are not established. Current feature acceptance does not require reopening these unrelated or unavailable physical scopes. No persistent L0/L1 controller was upgraded for P6. P6 review is complete on the tested product tree; this documentation-only closeout still requires its normal exact-head CI and current v1 merge checks before merging. No publication or merge performed by this review.

## Revised work plan

- [x] P0 — Source audit, upstream v7.7.0 semantics, read-only installed baseline, design decisions and evidence gaps recorded. Actual effective config, 7.6 native behavior and performance are explicit follow-on gates, not assumed passes.
- [x] P1 — Shared policy design and implementation for reviewed interception support and non-mandatory tuning; preserve exact historical preimages and operator values. Obtain effective Project/server config on clean test fixtures; test fresh install, existing upgrade, reviewed repair, repeat/no-op and unsupported settings. No premature zstd default changes.
- [x] P2 — Validate unprivileged Docker/Podman compatibility and existing instance interception options with allow, alongside ownership and isolation regressions. Test Incus 7.6 and 7.7 where available. Validate existing shared GPU support and Frigate hardware decode where hardware is eligible; retain no implicit escalation and no unsupported fallback. Adopt default allow only with evidence.
- [x] P3 — Establish gzip baseline and compare native zstd CPU, elapsed time, archive bytes and restore correctness; determine whether bounded dual-format parsing and truthful image-format support are worth the cost. If justified, implement shared support with backward compatibility before changing either Project default; otherwise keep gzip. Cover image publish/clone/export/import, backup create/export/import and legacy artifacts. No new independent Volume product actions.
- [x] P4 — Verify actual cache behavior for remote alias and local fingerprint paths, expiry and refresh semantics, existing flags and operator overrides. Test 30-day retention on an isolated fixture; compare disk and download tradeoffs. Do not change auto-update if already adequate.
- [x] P5 — Applicable unit, integration and installed-native acceptance including L0/L1/L2 where supported; preserve scope, durable originals and historical upgrade/retirement proof. Record actual hardware availability and distinguish physical from nested/software evidence.
- [x] P6 — Review diff, compatibility, docs and CI; report selected defaults, measured benefits, remaining limitations and evidence before merge.

## Evidence boundary

P0 was a research/design closeout. P1 and P2 now have the installed lifecycle and workload evidence recorded above. P3.1 demonstrates native gzip/zstd performance and round-trip evidence for the tested fixture. P3.4 verified actual BoxWeave dual-format lifecycle and measured product-level performance. P3.5 installed default and historical lifecycle acceptance passed; corrected S2 and combined-head checks are green. P4 confirms actual native remote-cache hits, synthetic-age expiry, manual alias refresh and startup automatic refresh; both cache settings retain native inheritance and explicit choices. No elapsed 30-day or six-hour experiment, production workload reuse distribution, or blanket 30-day default is claimed. P5 integrated acceptance and P6 review are complete on the tested product tree. This documentation closeout requires normal exact-head CI before merge.
