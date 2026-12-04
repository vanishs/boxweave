# Current source and release status

Verified on 2026-12-03 UTC. Publication, source integration, installed version and native acceptance are separate observations.

| Identity | Verified observation |
| --- | --- |
| Stable v1 | [v1.0.0](https://github.com/vanishs/boxweave/releases/tag/v1.0.0), published 2026-12-03 09:26 UTC; [stable selector](../V1_PUBLISHED_RELEASE) maintained separately. |
| Published prerelease | [v1.0.0-rc.21](https://github.com/vanishs/boxweave/releases/tag/v1.0.0-rc.21), published 2026-12-03 at 00:59 UTC. |
| RC21 product baseline | [32bb92b5](https://github.com/vanishs/boxweave/commit/32bb92b5460313d53e1288cf03b59c53355af745), schema 8 and 37 public MCP tools. |
| Published stable source | [4b27f019](https://github.com/vanishs/boxweave/commit/4b27f01994064d664286e88d16a94deba7b0f838), scoped R0–R2 PASS, publication and exact public byte readback PASS; no product runtime delta from RC21. |
| Release assets | Linux amd64/arm64 binaries, install.sh, uninstall.sh, release.json and SHA256SUMS; GitHub metadata lists six assets and their digests. Original stable candidate run 47064970733 / artifact 15698463562 independently downloaded and all six file digests rechecked. [Release evidence](development/V1_0_0_RELEASE_NOTES_DRAFT.md) lists exact hashes; [all six public downloads verified against original bytes](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373681243). Selector promotion is separately reviewed. |
| Installed host | Query the actual build with host_status or local build-info; no host installation or native acceptance is inferred from publication. |

## What changed since the old RC14 status

- [PR #203](https://github.com/vanishs/boxweave/pull/203): compatible existing Incus environments and reviewed forward-only upgrade baseline; no version rollback or historical-schema migration.
- [PR #204](https://github.com/vanishs/boxweave/pull/204): owned images, clones, snapshots, backups/import, independent volumes and log/metrics capabilities.
- [PR #208](https://github.com/vanishs/boxweave/pull/208): capability composition across the 37-tool surface, with expanded lifecycle, observations, transfers and continuity. See [delivery evidence](development/MCP_CAPABILITY_COMPOSITION_C11.md).
- [PR #211](https://github.com/vanishs/boxweave/pull/211): reviewed Project repair, eligible UNKNOWN Create abandonment, automatic reconciliation, offline takeover and controller service protection. See [recovery acceptance](development/DOCTOR_PROJECT_REPAIR_UNKNOWN_DISCARD.md).

## Readiness and limitations

RC21 release N2 29/29 and release workflow 8/8 passed; #215 adds portable/specialist evidence. [R2 scoped signoff](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372809799) includes exact stable amd64 forward upgrade, authenticated smoke and actual nested L1 public IPv4 TLS on/off/on. Historical evidence is reused only at its original scope; physical quota, physical/external network, arm64 installed target and HOST_GO/postflight claims remain separate. See [R3.0 marker disposition](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373015983) and the [active release plan](development/V1_STABLE_PUBLICATION_PLAN_2026-11-21.md). Stable publication is verified; this is not universal host qualification.

The previous status snapshot, including the RC14-era failures, branch-protection observations and older release evidence, is preserved at [the pre-refresh revision](https://github.com/vanishs/boxweave/blob/45183c28059a03d56deb575d609e0411cc79826e/docs/STATUS.md). It describes its original observations, not current readiness. At the 2026-12-03 inspection, ruleset 26842628 was active with strict quality-gate, PR and no bypass. The current stable workflow no longer implements the historical dual-signature ceremony; see the active plan.

Start with [quick start](getting-started/QUICK_START.md), [installation](getting-started/MANUAL_INSTALL.md), [usage](getting-started/USE_BOXWEAVE.md) or [release evidence](verification/ACCEPTANCE.md).
