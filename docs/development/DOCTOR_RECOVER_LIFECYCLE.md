# Doctor/Recover across the installation lifecycle

Status: open investigation and implementation PR; not a release. Base: v1 / RC20, b6d804a. Owner scope: expand practical Doctor/Recover coverage for installation, upgrade, uninstall and compatibility in both directions. Use owned development Boxes (including independent nested controllers), disposable native fixtures, and ordinary development dependencies as needed. No production-host changes are part of this PR. Prefer existing Go code and real installed tests; small scripts may accelerate discovery. The stages organize work, not additional approval gates.

## Why now: observed L0 incident

- RC18 on an installation originally prepared by an earlier release retained one pre-lifecycle UNKNOWN plain Create. Native object had already been abandoned; a newer binary could not perform installed-identity recovery before installation. RC19's settled-ledger requirement prevented activation.
- PR #212 / RC20 fixed exact-target reviewed forward activation retaining one proved-absent original and recognized the specific historical Project preparation transform. This did not settle the original or weaken identity checks.
- RC20 still refused with `UPGRADE_UNSETTLED_PERSISTENT_WORK: operations`. Read-only ledger inspection identified five `box_wait_ready` records in the legitimate terminal `TIMED_OUT` state. `ForwardUpgradeDigest` omitted that state even though readiness state transitions support it.
- Temporary RC20.1 (local source commit 39b69d4, built from RC20) changed only the witness predicate for `box_wait_ready/TIMED_OUT` and added a regression. The local state/install TestForward suites passed. On the actual L0, RC18 -> RC20.1 returned COMPLETE; before/after boot, structure and runtime digests matched; all 12 owned Boxes remained. No DB edits or manual bypass were used.
- Authenticated MCP `operation_recover` discard_create_plan matched the prior CLI review. discard_create_apply returned a separate durable attempt which became SUCCEEDED/DISCARDED; the original became FAILED/CREATE_DISCARDED_BY_LOCAL_REVIEW, pending Create slots 1 -> 0, 12 owned Boxes remained, address history stayed held. This is positive installed evidence for those specific paths, not blanket lifecycle certification.
- The first commit imports the exact two-file RC20.1 fix. Its test checks active OBSERVING still refuses, TIMED_OUT is accepted and hashed, and the original remains unchanged.

## P0 — source inventory and hypotheses (started)

| Surface | Evidence at RC20 | Investigation target |
| --- | --- | --- |
| CLI Doctor | cmd/boxweave/doctor.go; internal/install/maintenance_observe.go. Implicit scope needs service account; maintenance adapter may be UNSUPPORTED before complete identity. | Missing account, partial files/units/manifest, inactive Incus, stale candidate, interrupted upgrade/uninstall; distinguish absent, partial, inconsistent, inaccessible and unsupported without creating anything. |
| Install | install.sh; internal/install/local.go Stage; lifecycle.go Activate; native prerequisite/scoped install journals. | Map every durable checkpoint and what can be repaired/resumed after package, user, Project, storage, network, unit, ledger, service and OAuth failures. |
| Upgrade | forward_upgrade_plan/apply/receipt/gate/witness/units.go; exact target and current baseline; pre-activation cancel and resume already exist. | Report all independently observable blockers in one review; map fences, candidate, receipts, hashes, stopped services and activation failures. Separate source-version capabilities from target requirements. |
| Backward compatibility | forwardUpgradeTransition explicitly rejects downgrade; current baseline/schema 8; legacy/mixed architectures unsupported. | Distinguish cancellation before activation, resuming activation, safe binary downgrade after activation with demonstrable bidirectional compatibility, and restoring older schema. Investigate rather than presume support. |
| Uninstall/retirement | network_peer_scoped_retirement*, scoped offline archive, original native preimage, drain and retirement fences. | Failures before/after drain, archive, native restoration, unit/account/file removal; distinguish active native ownership from completed retirement and incomplete local cleanup. |
| Recovery | recover*.go; project_policy_repair.go; reviewed_project_repair.go; local_reviewed_recovery/resolution.go; existing MCP recover modes. | One navigation model across local and remote recovery; local coordinator when MCP unavailable. Fixed supported repair leaves rather than generic host commands. |
| Ledger | readiness.go; operation_query.go; forward_upgrade_witness.go; file_lifecycle.go. Grep found another identical three-state predicate in FileLifecycleStamp. | Audit action/state semantics and every active-work predicate across install, retirement, file lifecycle, claims, transfers, exec GC and automatic recovery. The second occurrence is a lead, not yet a demonstrated file bug. |
| Docs | internal/install/AGENTS.md still describes schema 7 and no upgrade execution; actual current forward implementation is schema 8. | Align outdated guidance after confirming current contracts. |

Next: inventory actual CLI dispatch, shell wrappers, Go entrypoints, state/journal transitions and existing failure-injection tests; produce a failure -> evidence -> safe action -> postcheck crosswalk. Identify exact source-version gaps rather than broad exception lists. Fast static/fixture checks first; use Go/real installed behavior for conclusions. Existing safety and release gates remain; no new generic process gates.

## Research and test stages

- **P1 — installation / partial installation:** fresh vs partial vs existing; apt/package prerequisite interruption; missing or changed service user/group, dedicated Project or manifest; unsupported storage/kernel/systemd; unit/drop-in drift; unavailable or incompatible native daemon; missing local image; listener/OAuth/tunnel issues. Compare read-only doctor output from installed and downloaded candidate binaries. Record independently repairable vs operator-dependent cases.
- **P2 — upgrade / interrupted upgrade:** source/target build, digest and schema compatibility, historical preimages and current native capabilities, terminal vs active/UNKNOWN states, running/stopped controller, stale/missing fence/candidate/receipt, interrupted phases and restart failure. Reproduce the RC18 incident including timed-out observations, retained UNKNOWN and separate settlement. Inspect existing resume/cancel guarantees at each phase. Capture multiple independent issues together instead of first-error-only cycles.
- **P3 — backward direction:** test older coordinator with newer installed state, newer coordinator with older state, reactivation before/after partial activation, same-baseline schema-compatible binary reversal, data written by newer versions (including journal/enum/metadata changes), incompatible schema or architecture. Define what can be proved and safely reversed, what requires a distinct reviewed restoration path, and what remains unsupported. Do not run an older writer against unproven newer state or silently resurrect deleted resources.
- **P4 — uninstall / retirement / reinstall:** normal and offline drain, partially retired host, incomplete archives, original preimage and native ownership, leftover local artifacts, lost account, foreign resources, lost response and interrupted cleanup. Verify exact restoration and safe reinstall after complete retirement; preserve independent Incus/foreign workloads. Never equate controller removal with permission to delete Box data.
- **P5 — Doctor/Recover interface:** classify blockers by lifecycle phase, stable code, affected scope, source coverage, original receipt, review availability, next safe command/tool and reason when not repairable. Distinguish repair, retry of pre-dispatch failure, resume exact receipt, reconcile without replay, and explicit abandonment. Assess candidate-local rescue when installed binary is missing or unable to run; no dependence on healthy HTTP for local diagnosis. Consolidate existing leaves instead of inventing a universal root shell. MCP focuses on installed scoped operations; installation/activation/retirement remains host-local.
- **P6 — cross-version fault matrix:** construct independent nested environments; record exact source/target and actual state. Fault-inject at journal/receipt boundaries and repeat read-only diagnosis; crash/restart/resume exact originals; verify continuity of existing Boxes, credentials, address history, native IDs, policies and ledgers. Keep known unsupported cases visible rather than faking recovery. Run targeted tests in research; full CI on coherent implementation revisions.

## Implementation direction (refine from P-stage results)

C1. Shared lifecycle/terminal classification, consistent actionable diagnostic contract and regression tests. Import RC20.1 now; audit other predicates before changing them.

C2. Independent read-only maintenance diagnosis for fresh/partial/broken installs, candidate vs installed identity, unit/manifest/journal evidence and all observable blockers. Improve existing doctor and maintenance output, including local rescue invocation.

C3. Reviewed install recovery and repair leaves based on actual durable preimages/checkpoints; restart/resume only the scoped components when verified and explicitly approved.

C4. Reviewed upgrade recovery: exact phase navigation, resume/cancel and safe restoration of matching local artifacts; fix backward-compatibility gaps and implement only proven reversible transitions. Preserve full logical ledger and native state, and protect new-format state against old writers. Existing forward-only contract remains until any supported backward transition is independently verified.

C5. Reviewed retirement recovery: resume exact drain/retirement/archive/cleanup, diagnose incomplete preimages and report explicit owner decisions where evidence cannot be reconstructed. Separate reinstall from destructive retirement.

C6. Integrate local CLI and MCP navigation; verify root-local offline recovery and authenticated reviewed MCP where applicable. Keep authorization scoped, durable idempotency keys, no blind replay, no SQL editing, no arbitrary host execution. Prefer practical repair workflows and a complete issue report over extra manual approval loops.

C7. Update operator docs and examples for the real supported matrix; run installed cross-version and interruption acceptance. Record what actually passed, limitations and residual blockers. No release until owner requests it and applicable gates pass.

## Success criteria

An operator should be able to discover why a lifecycle operation is blocked, see the other independently diagnosable issues in the same report, distinguish safe repairs from impossible/unsupported cases, and follow a concrete reviewed recovery path without repeated release/install cycles. Preserve exact ownership and native/ledger continuity. Both a healthy and a broken controller must have a useful diagnostic path; not every fault is safely automatically repairable.

## Current progress

P0 is partial: source survey and RC20.1 evidence above. P1–P6 and C2–C7 are open; C1 includes the tested temporary fix only. No broad downgrade, install-repair or retirement-repair capability is claimed yet.
