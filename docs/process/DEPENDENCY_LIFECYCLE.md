# Incus-aware dependency installation and upgrades — required

**Owner decision:** BoxWeave must support installation **on a host where Incus already runs** and explicit version-aware management of compatible pre-existing Incus, not merely install a private replacement daemon. This remains a host-local maintenance workflow, never a remote MCP package manager.

## Required and observed manifest

Pin source VERSION, exact Go toolchain/MCP SDK/Incus SDK revisions and verified hashes. Record the actual host OS/kernel, Incus daemon version, required API extensions, installation source, native features, running daemon users/projects (where safely observable), SQLite schema, installed BoxWeave binary digest and current expected upgrade target. Store safe before/after observations and a Tracking ID in a local installer journal.

**Caddy and its TLS/HTTP packages are not BoxWeave dependencies.** No independent proxy service is installed or upgraded. Exact compatible version bounds are established by engineering tests, not guessed in the design.

## Prefer upstream-native runtime confinement

Build requirements come from [go.mod](../../go.mod). Installed binary users should not need a local compiler.

Incus natively confines a non-root service user in `incus` (not `incus-admin`) to its per-user Project. The local admin installer should first configure a `restricted=true` Project with only reviewed exceptions. `restricted.devices.proxy` and `restricted.containers.nesting` default to `block`, so negative tests and explicit operator authorization are essential. Use the current [confined runtime contract](../design/INCUS_INTEGRATION.md) and [Scoped network contract](../design/NETWORK.md); do not revive historical privileged or TLS arrangements as current install routes.

## Pre-first-Box Project initialization gate

On both fresh and already-running Incus hosts, provision/verify the exact native service-user **confined Project before the first Box**. A new isolated Project's `default` Profile can lack its root disk; `features.*` options can become immutable after an instance is created. Preflight those decisions together with restricted proxy/nesting settings, selected pool, image access, managed network/NIC/ACL and actual kernel capabilities. Do not solve a missing root disk by mutating the shared host `default` Profile or widening credentials. Existing foreign Project data remains untouched.

Stage the installation as **observe native state → choose and configure owned Project/Profiles/networks → prove rights and effective devices → create only owned instances**. Distinguish the installed Incus daemon version from the pinned SDK and verify actual capabilities. A usable inner storage pool is not proof of quota enforcement; see [nesting](../design/NESTING.md).

## Host-local controlled reconciliation

1. A local administrator uses the matching reviewed installer wrapper for fresh Scoped installation. The published Schema 10 clean-install baseline supports reviewed forward-only BoxWeave binary upgrade for eligible pairs; version rollback/downgrade and arbitrary historical-schema migration are unsupported. Matching newer targets independently review native Project evolution and can use a registered forward schema route when one exists. Schema 8/9 edges are historical engineering references, not the current published lineage. The separately reviewed Incus dependency lifecycle retains its own exact native commands. Observe the existing daemon and its consumers before change; do not take over unrelated Incus instances just because they exist.
2. If Incus is absent, install a reviewed compatible version. If present and compatible, reuse it and provision only BoxWeave-controlled restricted Project/resources. If incompatible/outdated, plan a compatible upgrade and record version before and proposed after.
3. For a daemon with foreign projects/consumers, upgrading/restarting it may disrupt unrelated workloads. Require applicable exact target/version-specific authorization for those shared effects and the product's preflight/rollback checks. An authorized independent lab daemon with no out-of-scope consumers is not a shared physical daemon merely because it hosts child Boxes.
4. Verify signatures/checksums and repository provenance; do not use floating/untrusted installer URLs. Upgrade only approved managed prerequisites, preserve original storage/ownership, avoid unrelated package upgrades and avoid unreviewed downgrade/migration.
5. Apply and journal each phase; a crash/timeout with uncertain native effects stays UNKNOWN until independently verified. Do not blindly rerun destructive host operations. Never auto-reboot entire host; return `reboot_required=true` with specific component and truthful PARTIAL/BLOCKED until the operator reboots and postflight proves actual state.
6. Run `boxweave status/doctor` to report observed Incus version/extensions, own project and binary/schema compatibility. No claim of success from a package manager exit alone.
7. Host-local operations apply to the selected controller's own host, including an independent lab Box. See [nesting](../design/NESTING.md). Product lifecycle checks remain applicable; development authority is defined in [AGENTS.md](../../AGENTS.md#development-autonomy).

## Incident-derived host checks

- **Usable daemon, not only reachable daemon:** Preflight the actual selected Incus storage pool, root disk/profile mapping, network and required API extensions. A fresh daemon that answers `incus info` may still lack a storage pool; a pool on another device is not the host root filesystem's available space. Never initialize/replace foreign storage/network implicitly to make a test green.
- **Persistence actually survives:** Check SQLite intent/operation/ownership/journal location, filesystem/mount durability and service permissions under the target installation, host restart and independently nested restart. A directory merely existing is not proof that the intended durable volume is mounted.
- **Rollback and reporting:** Keep exact original and candidate binary identity, observed schema/dependency version and pre/post service health. If recovery of a previous binary or service restart fails, report **rollback failed** rather than success; an interrupted install remains BLOCKED/UNKNOWN where the actual state is not established.

These are checks inside the reviewed install/status/doctor and Incus dependency lifecycle, distinct from the new forward-only BoxWeave upgrade path and not a new host backup/recovery product. See [upstream incident study](../history/research/CONTAINARIUM_MAIN_HISTORY_2026-11-07.md).

## Minimal test matrix

Clean Ubuntu 24.04 installer-target host; Ubuntu 26.04, Debian 12 and Debian 13 are first-wave installer targets with nested lab install proof, not physical-host certification; already-installed compatible Incus with unrelated projects; stale empty first-wave daemon eligible for signed Zabbly upgrade; stale daemon with containers or foreign Projects requiring separately authorized shared upgrade; unchanged foreign resources; native daemon capability mismatch; failed package/checksum; interrupted host preparation and controller upgrade recovery; nested independent installation; retained versions and no automatic host reboot.

The first-wave installer may install or upgrade Incus on Ubuntu 24.04/26.04 and Debian 12/13 when the daemon is absent or empty. Compatible existing Incus is reused. Other Linux hosts still require an already prepared compatible daemon. Never import already-running containers or assume ownership of unrelated instances/projects. See [product boundary](../decisions/PRODUCT_BOUNDARY.md) and [installation](../getting-started/MANUAL_INSTALL.md).

The [previous detailed dependency lifecycle record](https://github.com/vanishs/boxweave/blob/97ac0df0ddd6fce6f9236c92085a17a5074d90e1/docs/process/DEPENDENCY_LIFECYCLE.md), [#116 migration evidence](../history/verification/S1_ISSUE116_NATIVE_MIGRATION_2026-11-09.md) and [S2.5 fixture audit](../history/research/S25_PREDEPLOY_REALITY_AUDIT_2026-11-11.md) retain their original evidence, not universal prerequisites.

Related [Incus integration](../design/INCUS_INTEGRATION.md), [requirements](../product/REQUIREMENTS.md), [acceptance](../verification/ACCEPTANCE.md).
