# Unified install and forward-upgrade entrypoint

Status: proposed implementation and acceptance plan; no runtime changes yet.
Base: `9a1096b0737b0d6101258b83871ea629de4e5a44` (v1.1.0-rc.1).
Owner request: make the release's install.sh the normal entrypoint for both installation and supported upgrade.

## Problem and objective

The published install.sh rejects existing Scoped evidence before selecting a release, hides and rejects --upgrade, and later rejects surviving manifests. An operator must manually download and verify the binary, determine the exact Project, invoke the installed CLI's upgrade-plan/apply and recover original receipts if interrupted. All three L1 labs successfully upgraded from RC21/1.0.0 to RC.1 with the existing CLI, but that is evidence of the core mechanism, not wrapper acceptance.

Expose one understandable entrypoint for fresh install and eligible forward upgrade, using the existing Go lifecycle coordinator as the sole authority. No change to MCP scope, downgrade policy, state migration, native permissions or approval guarantees. Keep uninstall.sh and low-level CLI usable.

## Proposed UX (P0 to verify exact flags and semantics)

- On an eligible existing host, `sudo sh install.sh --version v1.X.Y --plan` displays a forward-upgrade review; on a clean host it displays the existing fresh review. A default invocation follows current terminal/nonterminal behavior; interactive upgrade reviews and confirms the exact target, Project and digest. An explicit --upgrade asserts upgrade intent and refuses fresh or incomplete installations. Consider a complementary --fresh assertion to retain an explicit fresh-only workflow.
- Preserve existing fresh automation flags and semantics. Explicit noninteractive upgrade apply requires --apply, exact --project, --confirm-host-sha256 and a distinct --upgrade-review-sha256; no implicit approval and no digest substitution. Reject mixed fresh/upgrade flags and unsupported OAuth options. No network download or persistent change before applicable local evidence checks; plan may stage a verified temporary public release candidate but never change installed state.
- Reuse existing immutable release/architecture/SHA256 verification and stable selector; explicit --version selects RC. A release-specific wrapper must not accidentally install a different version; assess current wrapper/selector behavior and document exact version pinning. No automatic selection of a prerelease, downgrade or replacement of a published build.
- Show readable source/target build, review digest, eligibility, blockers, retained resource implications and exact next action. Same-version exact bytes should be a verified no-op or clear non-mutating refusal (P0 resolves CLI contract). Same version/different bytes, unsupported lineage/schema and unknown evidence refuse.
- Interrupted upgrade: expose safe status and reviewed resume guidance; evaluate wrapper --upgrade-status/--upgrade-resume if consistent with existing contract. Never re-download a different target to resume, start a new transaction over an original, delete a journal or automate cancellation. Use protected staged candidate and original digest. If wrapper cannot safely resume, direct the operator to the exact supported CLI path. Separate fresh/retirement/protection-drift recovery from upgrade.
- After COMPLETE, verify installed digest, build, manifest, active controller, restricted Doctor and readiness. Do not reconfigure existing OAuth, regenerate credentials, restart Incus/guests, erase data or claim authenticated remote MCP readiness without a real client check. Provide refresh guidance for contract changes.

## Implementation sequence

### P0 — Source and contract investigation
- Inspect install.sh, uninstall.sh, install-status/upgrade-plan/apply/status/resume/cancel CLI, underlying Go coordinator, original receipts, source-vs-target entrypoint compatibility and existing installer/native acceptance fixtures. Identify exact permitted installed lineage and authoritative classification inputs, including existing Legacy/mixed evidence, fresh-stage originals, offline/normal retirement, purge and protection drift. Check existing receipt precedence and supported flags for older sources; do not assume version ordering is eligibility.
- Map release asset verification, root-owned regular temporary candidate requirements, candidate path/digest binding between plan/apply, root-local identity and TOCTOU checks. Prove a fresh plan and apply using separate invocations can preserve the exact review digest despite a different temporary path; if not, use supported protected staging design, not weakened digests.
- Reuse existing CI lanes and real lab evidence; identify targeted test additions and acceptance gaps. Record decisions and exact source references before implementation.

### P1 — Safe dispatch and shared verified candidate acquisition
- Distinguish clean, eligible existing, incomplete/ambiguous and existing upgrade transaction using trusted local evidence and authoritative Go checks. Preserve every refusal; no fresh fallback for an unknown host. Reject legacy and unsupported installations. Keep root and architecture checks, exact dedicated restricted identity/socket, verified release metadata/asset and local-binary behavior. Ensure fresh-only flags cannot authorize upgrade.
- Share candidate acquisition and verification without changing release trust policy; keep temporary file ownership/mode and no symlink or path substitution. No credentials in output.

### P2 — Upgrade review, apply and postflight
- Delegate to verified compatible CLI entrypoint (installed binary or exact target per documented contract), passing exact project, candidate path, expected SHA and approved review digest. No wrapper implementation of ledger/native mutation.
- Plan read-only; interactive confirmation on trusted terminal; noninteractive explicit apply only. Recheck source/target/host/review identity, rely on native coordinator fences and preserve failures. Return accurate exit codes and distinguish plan, refused, pending/unverified and COMPLETE. No automatic fresh install or rollback.
- Preserve existing fresh plan/interactive/apply and optional OAuth behavior. Verify postflight and report precise limits.

### P3 — Original transaction and recovery UX
- Route active/blocked/interrupted originals to status and exact resume mechanism, preserving receipt and original staged digest. Test interruption before/after activation, drift and changed review; no cancellation or replay without existing explicit authorization. Provide actionable messages for unsupported lineage, native operations active, controller protection drift, incomplete fresh/retirement and malformed state.

### P4 — Tests and native acceptance
- Add focused wrapper unit/contract tests: fresh vs existing vs ambiguous dispatch; root identity; wrong architecture/tag/checksum; missing/stale/wrong digest; refusal of mixed flags, wrong Project/host, approval declined/no TTY; legacy/same version/downgrade/schema mismatch; symlink and metadata tampering; interrupted receipts; no OAuth mutation in upgrade; exit propagation and postflight failures.
- Reuse applicable Go coordinator tests; run targeted installed-native tests using exact release-style wrapper and verified candidate. Cover clean fresh install, empty existing host, populated existing host retaining running/stopped Boxes, volumes/images, ledger, scoped network claims, credentials and original journals; verify same boot/runtime fingerprints, services and actual authenticated MCP after success. Include stable and RC selection, explicit plan/apply and interactive paths, refusal and exact-original resume. Use disposable or expressly authorized L1 labs; do not disturb active L0 or current Stable publication.
- Test amd64 real native and arm64 wrapper/build where available; report separately what is not verified (physical quotas, WAN, arm64 native). Avoid blanket reruns during development; required final exact-head checks remain mandatory.

### P5 — User documentation, release and closeout
- Update README/QUICK_START/MANUAL_INSTALL, maintenance/recovery guidance, relevant agent usage/skills, examples and release notes so install.sh is the normal supported entrypoint while CLI remains advanced/operator recovery path. Clearly explain explicit tag pinning, approval and how to resume an interrupted transaction. Remove stale statements only once implementation passes.
- Check generated distribution assets include the updated wrapper and verify checksums in release CI. Preserve immutable RC.1 and any ongoing Stable transaction. Classify release impact under VERSIONING.md: expected Patch if installer/CLI-only contract unchanged; actual review required for installer logic and any observable MCP change. Do not bump VERSION or publish in this PR merely to develop the feature.
- Record commands, results, native evidence, remaining limitations and merge recommendation.

## Acceptance criteria

- One official verified install.sh handles clean installation and compatible forward upgrades without manual binary download/CLI assembly for the normal workflow.
- Existing approvals, exact review digests, source and target validation, root confinement, durable coordinator and native continuity remain authoritative; no weaker fallback, no new trust boundary.
- Existing state, guest runtime, credentials, network/volume claims and unresolved evidence survive as applicable; failed and interrupted operations are recoverable via the original transaction.
- Existing fresh installation and automation remain compatible; explicit refusal for unknown/legacy/mixed states and unsupported target.
- Focused tests and applicable native acceptance pass; docs and release assets match shipped behavior.
