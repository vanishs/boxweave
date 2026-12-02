# Current source and release status

Verified on 2026-12-02 UTC. Publication, source integration, installed version and native acceptance are separate observations.

| Identity | Verified observation |
| --- | --- |
| Stable v1 | Not published; [stable selector](../V1_PUBLISHED_RELEASE) is UNPUBLISHED. |
| Published prerelease | [v1.0.0-rc.19](https://github.com/vanishs/boxweave/releases/tag/v1.0.0-rc.19), published 2026-12-02 at 10:01 UTC. |
| RC19 tag and reviewed v1 baseline | [45183c2](https://github.com/vanishs/boxweave/commit/45183c28059a03d56deb575d609e0411cc79826e), Schema 8 and 37 public MCP Tools. |
| Release assets | Linux amd64/arm64 binaries, install.sh, uninstall.sh, release.json and SHA256SUMS; GitHub metadata lists six assets and their digests. Asset bytes were not independently downloaded or verified for this documentation update. |
| Installed host | Query the actual build with host_status or local build-info; no host installation or native acceptance is inferred from publication. |

## What changed since the old RC14 status

- [PR #203](https://github.com/vanishs/boxweave/pull/203): compatible existing Incus environments and reviewed forward-only upgrade baseline; no version rollback or historical-schema migration.
- [PR #204](https://github.com/vanishs/boxweave/pull/204): owned images, clones, snapshots, backups/import, independent volumes and log/metrics capabilities.
- [PR #208](https://github.com/vanishs/boxweave/pull/208): capability composition across the 37-tool surface, with expanded lifecycle, observations, transfers and continuity. See [delivery evidence](development/MCP_CAPABILITY_COMPOSITION_C11.md).
- [PR #211](https://github.com/vanishs/boxweave/pull/211): reviewed Project repair, eligible UNKNOWN Create abandonment, automatic reconciliation, offline takeover and controller service protection. See [recovery acceptance](development/DOCTOR_PROJECT_REPAIR_UNKNOWN_DISCARD.md).

## Readiness and limitations

RC19 is explicitly a development candidate, not a stable S5 or HOST_GO qualification. Native host compatibility, physical quota enforcement, remote client authorization and nesting must be verified in the actual environment. The PR #211 description reports passing baseline native and source gates, real L1 repair/upgrade and nested fresh install; separate installed LXC managed-file retirement evidence was not established there. Consult exact-source evidence rather than inferring every environment is certified.

The previous status snapshot, including the RC14-era failures, branch-protection observations and older release evidence, is preserved at [the pre-refresh revision](https://github.com/vanishs/boxweave/blob/45183c28059a03d56deb575d609e0411cc79826e/docs/STATUS.md). It describes its original observations, not current readiness. No current branch-protection or stable-signing verification was performed for this documentation change.

Start with [quick start](getting-started/QUICK_START.md), [installation](getting-started/MANUAL_INSTALL.md), [usage](getting-started/USE_BOXWEAVE.md) or [release evidence](verification/ACCEPTANCE.md).
