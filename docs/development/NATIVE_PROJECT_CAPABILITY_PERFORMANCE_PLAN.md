# Native Project capability and performance optimization

## Scope and current baseline

Follow the v1 ownership and scoped native Project contracts. This work covers exactly five Incus Project settings; no new MCP tools, generic native configuration passthrough, daemon-global policy changes, or unrelated GPU redesign. Reuse existing preparation, upgrade, Doctor, and reviewed repair machinery where appropriate. Preserve explicit operator choices and distinguish required capabilities from optional performance defaults.

Current v1 preparation in `internal/install/native_scope_common.go` already permits nesting and GPU; interception is not part of that prepared capability map. Existing typed instance interception options and image/backup paths are the starting point for P0, not a reason to duplicate APIs. PR #249 delivered shared GPU support.

| Setting | Candidate policy (subject to evidence) |
| --- | --- |
| `restricted.containers.interception` | Evaluate `allow` for supported nested container workloads; keep instance interception opt-in. No `full` default or expansion into filesystem mount interception. |
| `backups.compression_algorithm` | Benchmark zstd against current effective default; verify portable instance and volume backup/import contracts. |
| `images.compression_algorithm` | Benchmark zstd for native image creation and subsequent use; check caller overrides and archive format compatibility. |
| `images.remote_cache_expiry` | Evaluate 30 days versus effective default, balancing cache hits and disk pressure. |
| `images.auto_update_cached` | Verify existing effective setting and actual remote-image cache behavior; retain if already sufficient. |

## Work plan

- [ ] P0 — Audit pinned Incus version and native Project option semantics, effective server/Project defaults, scoped install/upgrade/recovery readers and writers, instance option checks, image source/caching paths, and backup/archive formats. Record relevant code paths and adjust the candidate policies based on evidence. Separate optional tuning from mandatory security invariants.
- [ ] P1 — Implement only justified changes using shared, bounded Project policy and existing lifecycle paths. Preserve unrelated settings and existing operator overrides; test fresh install, existing install, reviewed repair, repeated application, and unsupported-version behavior. Avoid unnecessary mutations.
- [ ] P2 — Validate supported Docker/Podman use in unprivileged nested Boxes with `allow`, without expanding host privileges or disabling isolation. Check existing typed interception support and default-off instance settings. Include negative isolation and ownership tests; document residual kernel/runtime limitations. Verify GPU functionality using the existing shared GPU contract, with Intel/AMD and NVIDIA cases where hardware is available. Use Frigate's GPU-accelerated video decoding as a representative acceptance case; distinguish successful application initialization from actual hardware decoding. Use synthetic media rather than private camera data.
- [ ] P3 — Compare current compression and zstd for representative small and large image/backup workloads (elapsed time, CPU, bytes, restore/import correctness). Verify instance and independent volume archives, existing gzip archives and applicable portability paths. Select defaults only after compatibility and performance evidence.
- [ ] P4 — Verify cache hit/miss, expiry and refresh behavior on actual BoxWeave remote image paths. Check whether images are native remote cache entries or explicit copies, fingerprint/alias semantics, storage growth and operator overrides. Do not claim automatic refresh for pinned or locally published images. Keep native defaults where changes add no benefit.
- [ ] P5 — Run applicable unit, integration and installed-native acceptance, including L0/L1/L2 where supported, preserving scoped isolation, ownership and existing durable operations. Distinguish physical GPU evidence from nested/software-only evidence; record unavailable hardware honestly.
- [ ] P6 — Review diff, compatibility, documentation and CI; remove temporary investigation scaffolding and report evidence and remaining limitations before merge.

## References

- [Incus Project configuration](https://linuxcontainers.org/incus/docs/main/reference/projects/)
- [Incus image handling](https://linuxcontainers.org/incus/docs/main/image-handling/)
- [Incus syscall interception](https://linuxcontainers.org/incus/docs/main/syscall-interception/)
- [Incus Docker FAQ](https://linuxcontainers.org/incus/docs/main/faq/)
- [Frigate installation](https://docs.frigate.video/frigate/installation/)
- [Frigate hardware video decoding](https://docs.frigate.video/configuration/hardware_acceleration_video/)

This is an implementation plan, not completed acceptance. Candidate defaults are deliberately provisional; physical hardware availability and nested driver support remain to be established.
