# Unified install and forward-upgrade entrypoint

Status: implementation complete; targeted real amd64 L1 acceptance passed; exact-head hosted quality/native acceptance remains required.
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


## Implementation and evidence (2026-12-05)

P0: the existing Go forward coordinator is the authority; its review digest binds installed/candidate identities and native evidence, not the temporary candidate pathname. Exact no-op is supported; unverified lineage, original receipts, protection drift and unsettled operations remain refusals. The candidate CLI is used for new review/apply; the protected original staged candidate is used for resume. The stable selector remains independent of the wrapper's downloaded tag; pin the release explicitly.

P1–P3: implemented shared verified acquisition, clean/existing/ambiguous dispatch, explicit fresh/upgrade assertions, separate host and review approvals, original status/resume without candidate downloads, and postflight validation. No Go/MCP contract changes, automatic rollback, OAuth mutation or new trust boundary.

P4: targeted evidence (all operation IDs refer to the outer L0 receipts; inspect guest exit as well as receipt state):

| Scenario | Script source | Receipt/result |
| --- | --- | --- |
| Empty existing L1; release-selected upgrade | b7f1eaa | bbdd0a9b79a8d1e75a38f1af4a38fd14, exit 0 |
| Populated L1; local verified candidate; running and stopped Boxes retained | b7f1eaa | 4a417e95b358813992fa14695c0746a7, exit 0 |
| Interactive decline and exact same-version no-op | 24a93aa | 7a656965ac3f434a7cfd4f4a804a607b, exit 0 |
| Actual interrupted DRAINING transaction; new plan and wrong review refuse; exact original resumes | 24a93aa | 8912cafd084683a6d7f321a893e3b1b1, exit 0 |
| Fresh Incus 7.7 bootstrap, reviewed fresh install and stale approval refusal | 24a93aa | 2810a67506c629d7e0b017f2f8915a20 and c963e2e640be58c18d85f8f1dbae5a41, exit 0 |
| Authenticated MCP after fresh install and smoke credential revocation | 24a93aa | d54b395f99ab3b1faa433d277c413000, exit 0 |

Both positive upgrades retained the exact native boot/runtime/structure evidence and Incus PID, and the same authenticated MCP credential worked before and after. Populated lab retained the two exact Box identities and running/stopped states; boot-power comparison was already false before upgrade and unchanged after. A separate historical lab correctly blocked plan due to protection/runtime drift and unsettled work (245826793803b3581530ee39e99bf747); no repair or apply was attempted. A disposable fresh lab is retained for inspection. Active L0 and test1/test2/test3 controllers were not modified. All native targets used the published RC.1 binary, SHA256 b4eb5d7fd567772c0522c965ec4746c7c6f5f4c491e546e4fd48e6f6e42c5a61; wrapper code on the final branch is byte-identical to 24a93aa.

The 21 wrapper and 24 distribution-manifest tests passed on 24a93aa. Full offline regression initially exposed two historical tests treating --upgrade as obsolete; updated their contract assertions and preserved the other legacy refusal checks. The historical N2 wrapper negative fixture also assumed all upgrades were refused; it now proves legacy and explicit fresh-only refusal, while the forward-upgrade fixture exercises wrapper review, stale rejection, original recovery and exact no-op. Required exact-head hosted quality and N2/S2 results are not yet signed off. Direct labs did not independently exercise populated volumes/images, WAN, physical quotas, arm64 native, stable-selector download, interactive positive forward transition or every postactivation fault; existing and extended hosted fixtures remain necessary. Do not equate target-binary build success with these results.

P5: README, quick start, manual installation, usage, Doctor/Recover and development skill updated; packaging regression verifies exact source wrapper inclusion and checksum. No VERSION change, release publication, or protected-branch merge. Expected Patch subject to actual version review; installer behavior is a distributed change. Merge only after final exact-head gates pass.

### Hosted acceptance follow-up (2026-12-06 UTC)

Exact head `03c7bc4`: all 35 jobs in [native gate 47611020936](https://github.com/vanishs/boxweave/actions/runs/47611020936) passed, including the original recovery and exact no-op witnesses, pre/postactivation interruption, 19 traffic continuity samples and state continuity in scoped-retirement. Both architecture builds passed. [Quality gate 47611020915](https://github.com/vanishs/boxweave/actions/runs/47611020915) failed in offline regression (1,000 tests; four failures, two skips): one stale historical diagnostic assertion and three obsolete native selector checks masked by the non-root error. The fix retains the legacy/fresh-only refusal witnesses, adds checks for the positive upgrade witnesses, and moves obsolete selector validation before privilege/candidate observation. Regression covers both root and non-root and local/remote candidate selectors; valid native reviews remain root-only. Synced nonoverlapping v1 release fixes from #239. Final-head checks are still required; the prior native run is not final-head release evidence.

### Integration follow-up (2026-12-06)

Head `59ad814` passed the full hosted quality gate (47621776828) and all 35 native jobs (47621776826, attempt 2). Attempt 1 had one actual P2 box_stop UNKNOWN / POSTCONDITION_UNVERIFIED and a dependent aggregate failure; unchanged-source rerun passed the original P2 stop and full environment workflow. The cause of the first failure was not established; no timeout, runtime verification or retry policy was changed. Integrated v1 at `59f94ca` (PRs #240 and #241), retaining the new license bundle manifest tests, verified Stable metadata, and the unified installer packaging test. Revalidate exact integrated head before merging; do not treat historical green results as new-head acceptance.
