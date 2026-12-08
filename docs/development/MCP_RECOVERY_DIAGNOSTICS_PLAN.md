# MCP failure diagnostics and scoped recovery — proposed product work

Status: P0 implementation in progress; source changes are not installed acceptance. Starting v1 source: `4e3643355c26eabb3360a6ae14c73ad9ff10e969`. Origin: [#249 A6 installed incident](https://github.com/vanishs/boxweave/pull/249#issuecomment-7503993395), [follow-up diagnosis](https://github.com/vanishs/boxweave/pull/249#issuecomment-7504401560), [owner-directed checkpoint](https://github.com/vanishs/boxweave/pull/249#issuecomment-7504669939) and owner's correction about repeated unclear blockers. BDH reporting behavior belongs to #254, not this product PR.

## Boundary and evidence

- #249 owns GPU-specific implementation, the history-specific Create Root verification regression, and its required installed A6/P7 acceptance. Its later source fix and ordinary upgrade CI must not be confused with installed history-specific success.
- In the nested lab, the old Update original was reviewed/released while preserving UNKNOWN; a new Create was admitted but ended UNKNOWN/POSTCONDITION_UNVERIFIED. Native container present with exact create marker, quarantined NIC, native ACK expired, no verified owned identity. Root log said original unresolved resource claim still locked; later #249 source fixed the historical busy-count mismatch. The .8 read-only upgrade plan identified UPGRADE_RETAINED_CREATE_NATIVE_PRESENT. Do not treat the source fix or a ready plan as recovery of that existing Create.
- General safe handling of present-quarantined UNKNOWN Create and upgrade continuity is a product-wide backlog identified by #249. No automatic adoption, discard, deletion, claim release, or upgrade exception is assumed safe. If no supported design can prove preservation, report the remaining operator-only limitation.
- Explicit client safety rejection was observed on some Agent dispatch attempts: no returned original ID; platform did not provide a precise trigger. This is not proven BoxWeave denial or no-dispatch evidence. The product cannot report events that never reach it. Client feedback/support and BDH reporting are separate; no client-policy bypass is in scope.
- Actual local approval is a different boundary from a platform refusal. Do not make users repeat steps without new evidence or request credentials. No general host shell, privileged log API, force unlock or blanket Root delegation.

## P0 — product diagnostic gaps

Start with existing contracts: [Operations](../design/OPERATIONS.md#current-unknown-outcomes-independence-and-recovery-pr-211), [Tracking/context](../design/TRACKING_CONTEXT.md), [MCP catalog](../design/MCP_TOOLS.md), [Doctor/Recover](../process/DOCTOR_RECOVER.md). Existing operation_get diagnostic sections, box_activity_get issues/evidence, operation_recover inspect, host_status, request/tracking IDs and local Doctor already cover substantial ground. Inventory actual wire fields and current source before proposing more tools. Compare with #249 current head and rebase/reconcile its relevant changes before modifying shared implementation.

- [x] Trace admission, native ACK/status, Root verifier, final postcondition, recovery and output availability; identify where existing safe diagnostic evidence is lost or misleading. In particular inspect the #249 observation that nativeDone can collapse terminal native non-success into generic ErrUnverified, and Root verification failures may surface as generic POSTCONDITION_UNVERIFIED. Reconfirm both on current source; do not assume absence/expiry proves native failure.
- [ ] Preserve bounded redacted stage/reason/evidence source, exact original correlation, admission/effect uncertainty and responsible supported next action through existing interfaces where possible. Distinguish product error from externally reported transport/client error. Do not invent upstream status, expose raw host logs or add general diagnostic lookup unless a proven gap justifies a separately reviewed contract.
- [ ] Test pre-admission refusal, known terminal failure vs unavailable native evidence, partial native effect, failed postcondition, expired output, successful guest exit vs nonzero exit, stale/wrong build and unauthorized cross-scope reads. Verify sanitized response and absence of secrets. Client rejection before ingress is a client-side evidence boundary, not a server error.

## P1 — scoped recovery and maintenance continuity

- [ ] Inventory existing operation_recover modes (inspect/reconcile, reviewed fixed Project repair, eligible abandoned Create discard, stream-specific GC release) plus local-only leaves, installed approval requirements and exact evidence contracts. Do not duplicate tools or move host-local authority into ordinary owned-workload tokens by default.
- [ ] Investigate the general present-quarantined Create / maintenance continuity gap using a fresh disposable isolated fixture and the #249 evidence. Compare safe alternatives: a narrowly reviewed preservation/recovery path, a genuinely supported terminal disposition, or explicit refusal with actionable diagnostics. Choose a design only after ownership, original intent, native identity, quarantine, claim/ledger and concurrent work proofs are established. Preserve historical original and idempotency regardless of recovery result. No invented outcome, blanket historical UNKNOWN exception, arbitrary adoption, native replay or direct ledger edit.
- [ ] Where justified, improve the existing scoped MCP plan/inspect and verification paths and separate any operator-only approval; verify actual authorization and fail-closed prerequisites. Return distinct durable receipts for admitted recovery effects; plan is not apply.
- [ ] Test positive and negative evidence, foreign/ambiguous resource, missing/changed native witness, stale review, unauthorized approval, duplicate requests, interrupted apply and independent postcondition. Run installed acceptance on a fresh isolated fixture with exact candidate/receipt evidence. Avoid the retained #249 lab unless its owner explicitly coordinates access; never mutate production during this task.

## Delivery and independence

Implement after current-source inventory and design review; update matching contract/generated catalog only when behavior changes. P0 evidence and P1 recovery are coupled because recovery eligibility depends on truthful diagnostics. The separate metadata/context work should audit discovery and labels, not duplicate recovery authority or redefine these errors. Coordinate any overlapping source/schema changes with #249 and the metadata PR, use separate workspaces, and rerun exact merged-source checks where needed. #249 P7 remains responsible for its actual installed acceptance; this PR is not a waiver or prerequisite to unrelated GPU work. Do not claim all platform refusals can be solved by BoxWeave.

Acceptance: an authorized client can understand a representative admitted-but-unverified failure and determine the actual supported next action without guessing from generic error prose; any new recovery is proven on the exact installed candidate with independent readback and original history preserved. If evidence or authority is missing, refusal must remain explicit and actionable.

## P0 implementation sequence (2026-12-08)

Reconciled base: `ba6861c0377e626b64ba51221f2a0003a247fb8f` (#249 and #257 merged; #256 planning-only at review). The [P0 investigation](https://github.com/vanishs/boxweave/pull/255#issuecomment-7520148186) supplies historical installed controls. Preserve the original compatibility error class; record a fixed verification observation in the existing UNKNOWN event atomically. Use existing diagnostic cause_domain and activity evidence rather than changing schema v8 or generated MCP schema. Initial coverage: native terminal observation, exact ID, power/update verification, lifecycle pin, forward readback and Delete terminal; the existing typed Create/Exec/Delete reasons remain intact. Add focused state and control regression cases. Next: complete source checks and client handoff classification, then exact installed verification in an independent fixture; do not mark P0 accepted on source evidence alone.

### P0 client/local diagnostic changes

Classify the existing Python loopback client's missing configuration,
HTTP response (including 401 and 403 separately), transport, protocol,
non-enumerating scope refusal, evidence mismatch and local publication
outcomes. The local Go export reports a fixed diagnostic phase while
preserving its existing checks and local-only authority. Keep the
receipt's exit status separate from verified file delivery. Synthetic
client and local-state regression cases cover refusal redaction and
existing destination preservation. No credential lifecycle, alternative
authority, or platform policy change is part of this work.

### P0 repeat-and-correct checkpoint

Fresh source fixture on test1: `pr255-p0-source-check` (Create `7931fcc5908c04ba81b9fc2041908bb2`, ready `362d882316d05eb4e0b6e4b0bb0d1f45`). Controller is the previous installed build, not the PR candidate; tested exact Python source from `35d57b881d01843583c4c3a100a6e0932676a19c` with synthetic loopback fixtures as nonroot. First test invocation `219c661d3d42e29a9eab6cb4b771f0f4`: 31/32 passed, one missing fixture module. After transferring the required existing helper modules, `737f3d2acb87a7c96747ad2498448583` recorded guest exit 0, 32/32 tests passed, including real mock HTTP 401, success, scope and redaction. No live bearer authorization or actual controller handoff claimed. CI job 147588166891 on the previous commit failed on a gofmt mismatch in the new test map; this checkpoint corrects it. Further source review found scoped Create conflated Root call, Root receipt, child Start, final readback and final SQLite receipt. Classify those fixed observations independently while preserving the established original error class and existing recovery checks. Source and candidate installed acceptance remain separate.

### P0.5/P0.6 cross-surface acceptance checkpoint

Exact prior head `11ccea15e63dd2f606974326c0665f9b15791845`: hosted [quality job 147593026586](https://github.com/vanishs/boxweave/actions/runs/48099053037/job/147593026586) succeeded, including 1,138 offline Python tests, full Go race, schema generation check and vet. Native build succeeded; the S25 job 147593025042 failed during Ubuntu index preparation (180-second timeout, exit 124) before native assertions. Two Forward install-policy jobs passed; remaining native evidence was pending at the checkpoint. The next candidate aligns local Doctor's bounded ledger cause with operation_get from the same allowlisted durable event. Add source regression and read-only cross-surface assertions to the existing disposable PR211 Root refusal fixture: exact original, compatibility class, event reason, single and batch MCP, Doctor, retained claims and unchanged receipt. No new test authority, recovery mode, mutation or workflow is introduced. Exact new-head acceptance and synchronization recheck remain required.
