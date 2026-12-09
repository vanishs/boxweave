# Reviewed historical UNKNOWN and controller retirement

Status: proposed development and acceptance plan, not an implemented recovery capability.

## P0 — Observed problem and scope

On the installed v1.2.0 GPU candidate, a configuration Update original from PR #249 remained UNKNOWN (POSTCONDITION_UNVERIFIED). Its native receipt was unavailable during the previous reviewed containment recovery. The separate recovery succeeded with UPDATE_CLAIM_RELEASED and EXPIRED_CONTAINED_UPDATE_CLAIM_RELEASE_NO_OUTCOME. The original remained UNKNOWN with REVIEWED_RELEASED protection. Maintenance reported retirement_scope=UNPROVEN; normal retirement refused DRAIN_OPERATION_UNKNOWN, DRAIN_UNSETTLED_ORIGINALS and ORIGINAL_UNKNOWN.

A verified forward upgrade from 1.2.0-0.gpu.10 to released v1.2.0 (b03327fe8e699ea3ef221b6d797b4ae695ff1ac2) subsequently completed with 27 owned Boxes, zero pending originals and identical before/after native structure/runtime/boot digests. Authenticated MCP operation_get reported CLAIM_RELEASED_OUTCOME_UNKNOWN and READ_EVIDENCE. operation_recover inspect returned NOT_REQUIRED / ORIGINAL_ALREADY_REVIEWED_RELEASED / NOT_CHECKED. A separate Exec stdout GC hold was successfully released using the existing reviewed MCP flow; it is not the same problem.

The released uninstall source still distinguishes normal drain from the narrow offline EXACT_OWNED_POWER_ORIGINAL lane. The released recovery guide explicitly says destructive retirement and purge are unchanged by the contained Update release. Related historical work: #249, #188, #191, #211, #213, #255. This follow-up addresses retirement compatibility, not GPU behavior or a general UNKNOWN unlock.

## Desired semantics

Separate historical outcome truth, current claim protection, and independently verified retirement eligibility. Preserve UNKNOWN, original idempotency receipt, native ID and prior recovery evidence. Only sufficient evidence of original outcome permits changing UNKNOWN to SUCCEEDED or FAILED under existing rules. A reviewed retirement decision must not claim that the original Update succeeded or failed.

Investigate whether the exact existing reviewed containment receipt and fresh retirement evidence suffice, or a distinct auditable retirement disposition is needed. No blanket ignore-UNKNOWN switch, force-unlock, database editing, native replay, adoption, implicit erase, or permission expansion. If exact containment, ownership, dependencies or native inactivity cannot be proved, retain existing refusal. Prefer the existing reviewed retirement workflow and shared evidence evaluators over new tools or redundant approvals.

## Ordered development

- [ ] P0: trace current v1 Go recovery/ledger/maintenance/drain logic and Python uninstall capture, plan, apply/resume and purge. Map all consumers of UNKNOWN vs reviewed release, review #249 and #255 evidence, identify supported exact operation class and durable compatibility requirements.
- [ ] P1: define and test a narrow retirement eligibility contract for already-reviewed contained configuration Updates; verify original identity, recovery linkage and integrity, released claims, current owned resource identity, native inactivity and relevant dependency/poststate evidence. Review subsequent legitimate Box activity, identity reuse, deleted targets, interrupted retirement and stale reviews. If proof is unavailable, report the precise blocker; do not relax it. Keep historical outcome and existing authorization unchanged.
- [ ] P2: implement shared typed evidence and diagnostics, then integrate with existing normal retirement and only applicable offline/resume paths. Preserve exact review binding, fences, native business operations, audit, private archives and independent purge checks. Evaluate MCP operation_get/operation_recover navigation and CLI Doctor output; reuse existing interfaces and expose clear historical-versus-current status. No new MCP mode unless investigation demonstrates necessity and scope is reviewed.
- [ ] P3: add focused Go and Python regressions for verified released Update, still-protected/unsupported UNKNOWN, absent or forged recovery linkage, foreign or reused identity, active native operation, stale evidence and interrupted continuation. Confirm no replay, no historical falsification, no regression to Create/GC/power-original recovery, forward upgrade or purge. Check released-schema compatibility and generated contracts if applicable.
- [ ] P4: build a candidate and reproduce in an isolated authorized lab using actual installed Scoped lifecycle; demonstrate prior refusal, exact reviewed recovery, normal subsequent use, reviewed retirement and archived original evidence. Verify resume, independent purge eligibility where applicable, and negative paths. Do not retire the owner's live controller or use its existing 27 Boxes as destructive acceptance fixtures.
- [ ] P5: final review, relevant CI and installed acceptance evidence; update operations/maintenance guidance and report residual cases. Release is separate.

## Acceptance boundary

A successfully reviewed, independently proven retirement-eligible historical Update must not indefinitely prevent a legitimate complete retirement solely because its outcome is UNKNOWN. An unresolved or unproved original remains protected. Any successful retirement keeps the original outcome and its linked review in the retained archive, and purge remains separately reviewed. A planning document alone does not establish implementation or installed acceptance.

References: [Operations](../design/OPERATIONS.md), [Doctor/Recover](../process/DOCTOR_RECOVER.md), [UNKNOWN recovery](../process/UNKNOWN_MANUAL_RECOVERY.md), [Manual installation](../getting-started/MANUAL_INSTALL.md).
