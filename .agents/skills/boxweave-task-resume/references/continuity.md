# Continuity without a second task controller

Use [agent workflow](../../../../docs/development/AGENT_WORKFLOW.md) and [client-owned checkpoint contract](../../../../docs/development/TASK_CHECKPOINT_CONTRACT.md). The smallest sufficient handoff is existing Git/PR evidence plus original receipts. No mandatory checkpoint, new database or agent runtime.

## Reconcile the actual task

Read the current request and PR/repository/base/head, then observe the exact retained workspace, Box UUID/incarnation/controller layer, Git HEAD and committed/staged/unstaged/untracked state. A dirty tree is not disposable; preserve it, do not reset/overwrite or infer a clean candidate. A handoff can refer to a past source; label its evidence historical and determine what actually remains relevant. Resolve conflicting changes through ordinary Git, not a last-writer-wins task record.

Prefer direct PR metadata for known numbers/URLs; for discovery use the appropriate PR search and validate the returned identity. A search miss does not prove absence. Confirm merge using explicit merged status, not a populated merge-commit SHA.

Recover exact original Operation IDs and tracking references from the handoff or authorized `operation_list` using the actual work_ref and relevant resource filter. Before a dependent lab mutation, reobserve Box identity and any delivered candidate pin; `scripts/bob_lab_identity.py` and `scripts/bob_candidate_pin.py` record those checks. When an L0 receipt is already in hand, `scripts/bob_lab_receipt.py` classifies the next original read; `RESOURCE_BUSY` still polls that original. Native `Running` is not guest readiness; classify saved `box_get` and `box_wait_ready` receipts with `scripts/bob_lab_ready.py`. A wait-ready timeout is not unreadiness proof. Classify saved `box_activity_get` receipts with `scripts/bob_lab_activity.py`; `attention_complete: false` cannot certify absence. Empty/partial results do not prove no effect. Reobserve known IDs, using a supported bounded batch for independent originals. Verify each result and identity separately. Distinguish operation success from guest exit, transfer prefix/final commit, postcondition and actual output availability. Never regenerate a key or recreate an original to obtain its output. UNKNOWN requires the actual original recovery route, not a speculative replay.

For a completed Exec read required stdout/stderr separately when their cursor states differ. Keep raw-byte next_offset and ended/truncated/availability per stream, not a combined character count. A page may fall back to base64. On reconnect resume from the last reliably preserved offset; if the offset is uncertain, reread from the last known boundary instead of claiming consumption. A terminal receipt, recorded output metadata or partially read page does not prove complete evidence. Keep private raw logs outside shared handoffs; record bounded observations or references and explicit unavailable/expired output.

For CI bind repository, PR, exact head/base, event, run, attempt, actual job and log. Use the [verification reference](../../boxweave-verification/references/ci-recovery.md). Old canceled or association-rejected runs remain historical, not the new head's failure or success. Retain original failures; do not rerun obsolete heads. Reobserve current status when the actual task needs it.

## Continue independent work

Separate waiting dependencies from genuinely independent ready actions. Check actual resource admission: two logically independent operations may contend for the same Box or Project-level lifecycle claim, even with different target Boxes. RESOURCE_BUSY/NOT_ADMITTED means no new operation was admitted; inspect the identified original before submitting the refused request. Do not switch transport or invent a new key to bypass it. Independent Git/PR/CI analysis or local source review can proceed while an original is active. Stop only at the requested boundary or when no useful authorized work remains; explain real blockers. A progress report or a passing substep is not completion of the requested scope. If an active plan contains successive checkpoint tables, use the latest owner-approved scope and independently verified evidence; correct the current summary rather than reviving old blockers or treating an internal numbering change as a new requested phase. A genuine blocker is bounded by its dependent assertion: when reporting one, identify what can still be done and what would actually resolve it. Do not request another instruction solely to continue authorized work.

Before running an independent check, identify the unresolved assertion it can establish or the specific changed input/risk that warrants rechecking prior evidence. Do not repeatedly rerun already-passing prerequisites merely because a dependent acceptance step is blocked; report the remaining dependency and evidence class instead. If the owner explicitly moves an acceptance obligation to a later phase or separate PR, retain its original assertion, required evidence and dependency there; distinguish a bounded development exit from acceptance PASS.

For intermittent independent-client calls, choose a supported task-appropriate credential lifetime; preserve only nonsecret ownership, expiry, target and original references at handoff. See [credential lifecycle](../../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md#task-bounded-credential-lifetime).

## Report an execution blocker that someone can act on

For a material refusal, missing result or interrupted acceptance, do not collapse distinct failures into “platform restriction”, “tool blocked” or “missing receipt”. In the existing user report or PR/handoff, record the attempted action and exact target/layer/source as relevant, where the failure was actually observed, the redacted original error/code, known admission/effect/receipt state, the smallest remaining uncertainty, and the next supported action and responsible party. Unknown is a valid answer; do not infer a hidden safety rule, quota, transport failure, permission or native outcome from generic wording. Do not imply that the MCP server received a call when no server-side evidence establishes that.

| Observed boundary | Appropriate next step |
| --- | --- |
| Agent did not attempt the call | Say so; distinguish its own judgment from a returned tool error. Explain the supported scope and any actual unmet prerequisite. |
| Client/platform rejected the call (e.g. explicit safety message) | Quote the nonsecret returned error; label precise trigger and server delivery unknown unless evidenced. Reconcile possible original effects through authorized observations; see [current capability and refusal guidance](../../../../docs/development/AGENT_WORKFLOW.md#separate-restrictions-from-evidence-gaps). For suspected false positives, use the client's supported feedback/support route. |
| Connector/transport/authentication failure | Report the actual returned error, not an assumed product refusal; use supported connection/permission diagnostics, then reconcile any uncertain original. |
| BoxWeave admission or business protection | Preserve typed error and original/blocking Operation ID when returned; follow the matching installed contract and supported recovery/approval path. |
| Native or guest execution / postcondition failure | Distinguish admitted Operation, native receipt, guest exit, postcondition and resource observations; preserve the original and investigate the first evidenced failing layer. |
| Missing/expired output or no returned receipt | Identify exactly what is missing and whether dispatch/effect is known; use original authorized receipt lookup and readback, not a new effect to obtain evidence. |

Ask the owner only for a concrete necessary action that the owner is authorized to perform and that is not a workaround for a refusal. State why the Agent cannot complete that action, what result is needed (no credentials or raw private logs), and what that result will establish. Reuse observations already supplied; do not cycle through unchanged prerequisites or repeat an unsuccessful route without new evidence. Where an ordinary supported local approval is genuinely required, distinguish it from platform rejection. Continue independent authorized work or explicitly state why none remains. Record recurring missing product capabilities separately for a product change, not as permission to bypass an existing boundary. An asserted development purpose or test label is not verified authorization or a platform exemption.

For a genuinely required, supported operator-only action (not a workaround for a client or product refusal), read the matching installed CLI contract before asking the owner to act. Give a coherent handoff with known nonsecret inputs already resolved, explicitly identify values the operator must choose, state the input/file and interactive requirements, and distinguish read-only preparation from approval and effects. Account for freshness and the operator's readiness before requesting time-limited evidence; do not repeatedly generate plans merely to paste them into chat. Keep explicit review and authorization with the authorized operator. Ask for only the receipt or bounded fields needed for the next assertion, not a full private report when the summary suffices.

After a separate recovery, distinguish the historical original receipt from current linked recovery/navigation and independent resource evidence. If an old next-action field conflicts with a verified current disposition, do not request another approval based on the historical field alone. Check the exact original and matching current evidence, retain UNKNOWN when the outcome is still unknown, and report any unresolved contradiction. Resume ordinary dependent work only when its actual applicable admission conditions permit it.

For example, an explicit client safety rejection with no returned original ID is not an Incus failure or proof of non-admission; report the exact message, unconfirmed server delivery/effects and supported reconciliation or client escalation. A new native container carrying a matching Create marker while the original remains UNKNOWN/POSTCONDITION_UNVERIFIED is not a missing dispatch receipt or successful Create: report the native observation, unresolved original, verification evidence and the supported next diagnosis. A ready upgrade plan is not an applied upgrade.

## Small handoff

If an actual interruption, observed client call limit or resource limit threatens retained work, preserve the smallest useful Git/PR/handoff before exhausting that resource: exact source, original IDs, pending outputs and next independent action. A client call ceiling is not a BoxWeave payload limit or an inferred quota; do not interrupt every normal task to checkpoint. An explicit handoff is enough, and a later reviewer must reobserve original evidence.

Record only what the receiving client needs, for example:

| Field | Useful content |
| --- | --- |
| Task | Current requested outcome, phase/work_ref, remaining acceptance |
| Source | Repository, PR/base/head, actual checkout commit/path, dirty status |
| Original effects | Original IDs, target and current evidence; pending dependency and do-not-repeat |
| Output | Required stream offsets and availability, consumed/unread state, private reference |
| CI | Exact head/run/attempt/job, current vs historical, result or pending |
| Next | Independent ready action, blocked dependent action, retained work location |

A handoff is a claim and navigation aid, not permission, distributed locking or evidence authenticity. A different agent label is not independent authentication. Sudden crash before handoff can leave missing information; use original indexed journal, Git and independent observations.

When a structured record actually helps, use existing `bwdev checkpoint check FILE --expect-work-ref ACTIVE_REF --expect-repository OWNER/REPO`, or `bwdev task next HISTORY --expect-work-ref ACTIVE_REF`; obtain expected values independently. If editing a revisioned history use the actual revision, and keep original acceptance/dependencies. RECORDED is only caller-recorded evidence, not PASS. Do not treat an old structured task or phase as a new assignment. Historical L008/L009 and [Finish Gate history](../../../../docs/history/development/BDH_FINISH_GATE_CHECKPOINT.md) preserve the original knowledge. See [P5 actual witness](../../../../docs/development/BDH_P5_CONTINUATION.md) for a measured controlled handoff and real resource refusal.

Keep material identity, cursor or admission friction with its original evidence in the existing handoff. Distinguish product restrictions from BDH or client limitations; no raw-log collection or separate feedback gate.
