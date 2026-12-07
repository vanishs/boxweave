# Continuity without a second task controller

Use [agent workflow](../../../../docs/development/AGENT_WORKFLOW.md) and [client-owned checkpoint contract](../../../../docs/development/TASK_CHECKPOINT_CONTRACT.md). The smallest sufficient handoff is existing Git/PR evidence plus original receipts. No mandatory checkpoint, new database or agent runtime.

## Reconcile the actual task

Read the current request and PR/repository/base/head, then observe the exact retained workspace, Box UUID/incarnation/controller layer, Git HEAD and committed/staged/unstaged/untracked state. A dirty tree is not disposable; preserve it, do not reset/overwrite or infer a clean candidate. A handoff can refer to a past source; label its evidence historical and determine what actually remains relevant. Resolve conflicting changes through ordinary Git, not a last-writer-wins task record.

When a PR number or URL is known, prefer the direct PR metadata read over search. For discovery, prefer the client's PR-specific search when available; issue search with a PR qualifier has returned issues instead of PRs in a real connector. Validate result type, repository and number, then bind the exact head/base and state from direct metadata. A search miss is not proof of absence, and a populated merge-commit SHA on an open PR is not proof of merge.

Recover exact original Operation IDs and tracking references from the handoff or authorized `operation_list` using the actual work_ref and relevant resource filter. Empty/partial results do not prove no effect. Reobserve known IDs, using a supported bounded batch for independent originals. Verify each result and identity separately. Distinguish operation success from guest exit, transfer prefix/final commit, postcondition and actual output availability. Never regenerate a key or recreate an original to obtain its output. UNKNOWN requires the actual original recovery route, not a speculative replay.

For a completed Exec read required stdout/stderr separately when their cursor states differ. Keep raw-byte next_offset and ended/truncated/availability per stream, not a combined character count. A page may fall back to base64. On reconnect resume from the last reliably preserved offset; if the offset is uncertain, reread from the last known boundary instead of claiming consumption. A terminal receipt, recorded output metadata or partially read page does not prove complete evidence. Keep private raw logs outside shared handoffs; record bounded observations or references and explicit unavailable/expired output.

For CI bind repository, PR, exact head/base, event, run, attempt, actual job and log. Use the [verification reference](../../verification/references/ci-recovery.md). Old canceled or association-rejected runs remain historical, not the new head's failure or success. Retain original failures; do not rerun obsolete heads. Reobserve current status when the actual task needs it.

## Continue independent work

Separate waiting dependencies from genuinely independent ready actions. Check actual resource admission: two logically independent operations may contend for the same Box. RESOURCE_BUSY/NOT_ADMITTED means no new operation was admitted; inspect the identified original before submitting the refused request. Do not switch transport or invent a new key to bypass it. Independent Git/PR/CI analysis or local source review can proceed while an original is active. Stop only at the requested boundary or when no useful authorized work remains; explain real blockers. A progress report or a passing substep is not completion of the requested scope.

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

When a handoff exposes a recurring identity, cursor or resource-admission gap, retain the actual original/refusal and useful corrective result in the existing PR/handoff. Distinguish a product restriction from a BDH defect or client limit; do not collect raw logs or rewrite past evidence. Optional [selected evidence projection](../../bdh-optimize/references/evidence-and-candidates.md#selected-evidence-projection) is for later review, not an additional continuation gate.
