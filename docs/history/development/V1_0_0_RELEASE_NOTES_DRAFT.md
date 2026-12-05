# BoxWeave v1.0.0 — release notes and verified provenance

**Published 2026-12-03 09:26 UTC.** [Official v1.0.0 release](https://github.com/vanishs/boxweave/releases/tag/v1.0.0), owner-authorized publication and [independent exact public byte verification](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373681243). The first stable release passed owner-approved scoped R2 verification; default-selector promotion is separately reviewed.

## Give your AI agent its own Linux workspace

BoxWeave is a self-hosted MCP server for owned Incus containers. Connect a compatible AI client to create persistent development environments, run commands, work with files, test software and resume original operations after a disconnect. No guest agent or SSH setup is needed.

### What is included

- 37 public MCP tools, schema 8 and Scoped Peer v2. Owned lifecycle, native guest readiness, bounded logs/metrics and durable, idempotent operations with separate guest exit and original native receipt.
- File list/search/read, exclusive create, staged transfers and sealed private artifacts, with opt-in ResourceLink for compatible clients. Unsafe conditional file replace/delete remains explicitly unsupported.
- Private images, clone, root filesystem snapshots/restore, backup export/import, independent volumes and volume snapshots; see the matching contract for archive/import scope.
- Default-deny directional Peer access, independent internet policy and native TCP/UDP forwarding with explicit external exposure controls.
- Local Doctor/Recover, reviewed Project repair, eligible UNKNOWN Create abandonment and GC release through the supported CLI/MCP paths. No blind replay of uncertain effects.
- Reviewed forward-only controller upgrades, retirement/reinstall and optional Agent/Python acceptance tools. These optional tools are not an extra mandatory release gate.

The first stable version retains RC21 product behavior; subsequent changes are documentation and testing/evidence tooling, with no new MCP contract. This is not a compatibility promise for earlier v0.x or all prereleases. Later releases follow the documented MCP-oriented 1.X.Y version policy.

### Install or upgrade

Linux amd64 and arm64 builds use Go 1.26.10, Incus Go SDK v7.7.0, MCP Go SDK v1.8.0 and SQLite CGO v1.14.53. A compatible initialized native Incus daemon, systemd and Python 3 are required. Ubuntu LTS is the initial tested baseline; observed RC21 Incus versions include 7.6 and 7.7. Eligibility depends on actual prerequisites, not a narrow tested-version whitelist. Read the [quick start](../../getting-started/QUICK_START.md) and [operator guide](../../getting-started/MANUAL_INSTALL.md). Download the matching wrapper and assets from the [published tag](https://github.com/vanishs/boxweave/releases/tag/v1.0.0), and verify SHA256SUMS. The default installer follows the [stable selector](../../../V1_PUBLISHED_RELEASE).

Existing installations must use the matching local reviewed forward upgrade for lineage scoped-v2-schema8-forward-v2 with an exact verified root-owned binary and review digest. Version alone does not establish eligibility. Preserve original receipts and existing credentials; do not use the fresh installer over an existing controller. No legacy/shared-ACL or historical-schema migration, downgrade, version rollback or silent reset. Use reviewed retirement/reinstall only where appropriate and preserve required backups. Rediscover MCP if needed; the tested existing L1 OAuth connection remained usable without refresh. Verify actual installed version, commit, readiness and authenticated discovery; HTTP 401 alone is not authorization success.

### Evidence and known limits

- Exact stable amd64 installed RC21-to-stable upgrade and authenticated smoke: current version/source, running executable digest, Doctor, 37-tool discovery, read-only Project review, native create/readiness/Exec/stop/delete, and independently confirmed absence. Optional local Python smoke acquired and revoked its temporary credential. [R2.1/R2.2](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372673331).
- Exact stable nested L1 real IPv4 HTTPS on/off/on: HTTP 200, blocked connection (curl exit 28), HTTP 200, with successful TLS verification on both positive attempts; independent cleanup. RC21 native packet/Peer/forward and historical tests reused at their original scopes. [R2.3–R2.6](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372809799).
- RC21 native release 8/8 jobs, N2 29/29, independent S25 and exact S2 marker crosswalk; #215 N2 32/32 and historical installed Full 19 cases, 273 steps, 579 assertions, 117/117 registered primary outcomes across distinct evidence scopes. The scoped final R2 reuses unchanged product evidence; not a new exact-stable full run, every CLI leaf/parameter, or universal coverage claim. Dual-architecture candidate build/smoke is not a new installed arm64 host certification.
- Trusted independent nesting is conditional on native capabilities; hostile arbitrary-depth multi-tenant isolation is not established. Actual physical LAN, public IPv6, external UDP and physical reboot are not newly certified; hosted RC21 public IPv4 positive was unverified, distinct from the stable L1 positive. No new raw packet capture. Physical L0 Btrfs/L1 dir quota enforcement remains unverified; actual ext4 kernel EDQUOT and truthful warning evidence retained. No universal quota guarantee.
- Scoped address/identity and directional/Root history have finite budgets; no automatic safe reclamation or compaction. Resource size/output/diagnostic limits remain bounded. #216/#217 capacity and performance research is separate; no 2 TiB Artifact promise. #121/#123 are separate legacy originals, not reclassified as current defects.
- Historical HOST_GO/S5/pilot milestones are not independent new publication switches. Historical negative evidence, independent verification, specific owner scope decisions and external checkpoint ownership remain preserved. [R3.0 reconciliation](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373015983).

### Published asset provenance

Source: `4b27f01994064d664286e88d16a94deba7b0f838`. Published tag v1.0.0 (direct commit ref). [Original stable build run 47064970733, attempt 1](https://github.com/vanishs/boxweave/actions/runs/47064970733); [candidate artifact 15698463562](https://github.com/vanishs/boxweave/actions/runs/47064970733/artifacts/15698463562). ZIP SHA256 `f71b9ed857ebb4f0c0d6c7f10a0291408ac4b87934ac336e0094f0aa98e41e8e`.

| File | SHA256 |
| --- | --- |
| boxweave-v1.0.0-linux-amd64 | `4ec495db0c1ca450b6eb633b470cd0b4b14c74102b5e9cb95cc84d5a9c1ed9f5` |
| boxweave-v1.0.0-linux-arm64 | `72121e16d308f7838389ef56c6f5d1f971f86902eb8662b155b5768fc1fd46e1` |
| install.sh | `9a2eb16bbc6e987fb28de3d10137a25bda4568017a30d18b075113a6c6c95d22` |
| uninstall.sh | `5c48e3155e15225cda7486855e42ca6680065b3eb8f03f3ef5b2a468896a5fd1` |
| release.json | `25b858de41f2a111ca5434cc459f7613abddc01cfdd6ebb1fb297a3c4ffe4366` |
| SHA256SUMS | `a4fe8b29ed40d2bdb4f5eba36584c9d36f075af25aee328f6c4716e124022355` |

R4.5 PASS: all six public downloads matched the original accepted files and exact-source asset verification. Release ID 467496674; original outer Operation a41a45622f65c94f031605ece56bdc51, native 6b0b5625-bc5f-4ea6-bdfc-99158a61467b, guest exit 0. [Public readback](https://github.com/vanishs/boxweave/pull/170#issuecomment-7373681243). No rebuild or new physical-host certification.
