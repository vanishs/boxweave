# Doctor/Recover: current Project repair and abandoned Create cleanup

Status: implementation in progress; native acceptance pending. Project policy and root-reviewed pre-lifecycle discard are implemented, with immutable intent/absence journals, atomic FAILED original + separate DISCARDED recovery receipt, historical address/identity retention and explicit resume. Exact development Box Go package tests passed at 70ed10a (before subsequent hardening). Existing nested upgrade attempts refused NoNewPrivileges or existing UNKNOWN; new L2 native bootstrap partially initialized its own Incus storage and refused initialization, preserved for diagnosis. No production L0 changes. Hosted installed regression added; final acceptance still pending.

## Owner decision and scope

Add two practical local diagnostic/repair capabilities to existing Doctor/Recover:
1. Diagnose and repair discrepancies between the installed current version's required Incus Project configuration and actual configuration.
2. Let the local operator explicitly discard an abandoned UNKNOWN Create instead of requiring successful original completion, including the case where its native instance is already absent.

No legacy compatibility layer, historical schema migration, rollback support or upgrade-preflight project in this PR. Keep the current MCP catalog; use the existing local Doctor / reviewed Recover plan/apply/guided architecture. Exact CLI names and data structures are implementation decisions. Do not treat this plan as extra universal process constraints. The owner has authorized development in suitable owned nested test Boxes; use real BoxWeave Go code and native Incus where useful. The production L0 and its remaining Boxes are not test fixtures; do not change them as part of this development handoff.

## Incident evidence (RC18, commit f7f00bba1ed32b2729dc4bd5a48a80a850552c11)

On an RC17-to-RC18 installation, restricted.snapshots and restricted.backups were unset, while RC18 nativePrepareProject requires both allow. Root service refused a Create after native stopped instance creation with "scoped restricted project changed"; original became UNKNOWN / POSTCONDITION_UNVERIFIED. Fresh L1 test Projects with both settings allowed successfully created Boxes on equivalent lifecycle code. The operator manually set those two keys to allow. Doctor had not surfaced the mismatch as a specific repairable issue. Original lacked a completed Root lifecycle journal; MCP inspect returned SCOPED_LIFECYCLE_ROOT_PROOF_REQUIRED and local recover plan returned SCOPED_LIFECYCLE_RECOVERY_UNSUPPORTED / BLOCKED_UNPROVEN. The operator explicitly chose to abandon the disposable instance and manually deleted it; native/owned counts then matched (12/12), unowned_native=0, but one UNKNOWN, five claims and one pending Create remained. The manual intervention is incident evidence, not a proposed supported procedure. Successful new Create on L0 has not yet been demonstrated.

Relevant code: internal/install/native_scope_common.go (nativePrepareProject), internal/install/network_peer_fresh_quarantine.go, internal/control/scoped_create.go, internal/install/network_peer_scoped_create.go, internal/recovery/scoped_lifecycle.go, internal/diagnostic/recover_plan.go and existing Doctor/Recover docs.

## P0 — investigate and reproduce

Trace actual current-version Project requirements and preparation/verification sources; find how Doctor observes restricted and local Root state, and how reviewed repairs are authorized and persisted. Trace Create admission, native receipt, quarantine/static reservation, Root journal stages, operation claims, network binding, identity retirement and original recovery. Reproduce the above discrepancy and both abandoned-Create cases (native instance present and already absent) in isolated owned test installations using current Go code. Determine which cases have sufficient independent evidence for a safe discard; distinguish native absence alone from proof of no remaining effect. Choose a small coherent implementation; research-only iterations need not run full CI.

## P1 — current-version Project diagnostics and repair

Use the same authoritative current Project policy as lifecycle verification, not a duplicated list that can drift. Diagnose all required settings, including exact project identity/scope, restricted/network requirements and configured capabilities; report actual and expected values, typed issue and repairability. An ordinary read remains non-mutating. For repairable configuration drift, present the minimal exact-key change with current preimage and local administrator review. Apply only to the verified dedicated Project, preserve unrelated settings and ownership, re-read after approval and verify poststate. A drift that cannot safely be fixed (e.g. foreign Project or incompatible topology) remains an explicit issue rather than blindly resetting configuration. Do not use this mechanism to bypass any ownership/network/guard checks. Verify missing Snapshot/Backup and other representative required settings, already-correct configuration, changed preimage, denied approval, and actual Create after correction.

## P2 — reviewed discard of UNKNOWN Create

Add an explicit destructive operator choice, separate from ordinary reconcile. The goal is to abandon the requested Box, not falsify success or silently erase history. Support a precisely identified current-schema original with independent proof of original intent, protected claims, project, native receipt and applicable instance identity/incarnation, including a safely proven absent native instance. Investigate missing Root journal as an expected incident case; define independent evidence sufficient for abandonment without inventing a completed lifecycle receipt. Where evidence cannot establish ownership or absence, refuse with a precise reason.

Use a durable reviewed repair intent/receipt and the existing root-authorized workflow. If present and verified to be the original abandoned instance, clean it through an appropriate narrowly scoped native lifecycle path with safe network handling. If already absent and independently verified, avoid a redundant native delete. Verify no remaining relevant native instance, ACL/lease/binding/forward effects or other dependent resources; handle scoped reservation and address/identity retirement according to the current policy. Atomically settle the original into a truthful abandoned/discarded outcome (or an appropriate existing terminal outcome with explicit reason), retain original receipts and audit, release only the original's claims and account for capacity. Do not blindly retry the Create, fabricate evidence, edit SQL manually, or relax the normal lifecycle verifier. Handle interrupted discard and lost responses using durable idempotent recovery; preserve protections on uncertainty. Scope is UNKNOWN Create, not universal cleanup of arbitrary UNKNOWN operations.

## P3 — native acceptance and delivery

Use real isolated BoxWeave-on-BoxWeave test environments and current Go code. Demonstrate:
- Doctor identifies configuration drift and guided review repairs it; healthy baseline unaffected.
- Create fails on the reproduced mismatch; repair followed by reviewed discard of the stopped residual instance clears relevant blockers; a new independent Create succeeds and can be stopped/deleted normally.
- Already-absent native case: prove absence independently, settle original without native replay, verify capacity/claims/retired identity and native/ledger inventory.
- Negative tests: foreign/mismatched/reused identity, stale review or concurrent change, ambiguous evidence, declined approval, interrupted repair/discard, repeat key and original operation audit. Existing normal recover and Create/Delete behavior remain intact.
- Update operator help/docs, focused Go tests, and applicable broader CI before requesting review; record actual receipts, native results, failures and remaining gaps. No requirement to ship a new RC or merge as part of this initial handoff.

Proceed P0 through P3, combining work where sensible. Continue independent work if one test is blocked; use the smallest useful test environment and avoid adding process gates. Implementation agent should update this handoff with concrete progress and acceptance evidence.
