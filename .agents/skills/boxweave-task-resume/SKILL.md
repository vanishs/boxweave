---
name: boxweave-task-resume
description: Continue or resume interrupted BoxWeave development, recover a handoff, determine unfinished dependencies, or reconcile original operations and CI results.
---

# Task resume

Recover the requested outcome and phase from the current owner request. Reuse the actual Git/PR and original native/CI receipts before creating new records. A historical task, stale plan or caller label is not authority.

- Recheck exact repository, PR/head/base, workspace and retained dirty work. Inspect original Operation and CI run/job/attempt; use the [continuity reference](references/continuity.md) for reconnect, pending outputs, changed heads and concise handoff.
- Resolve uncertain originals before dependent effects. Continue useful independent work when its resources are available; a refused admission is not a queued operation.
- For a material refusal or missing execution evidence, use the [actionable blocker report](references/continuity.md#report-an-execution-blocker-that-someone-can-act-on): distinguish the observed failure layer, exact error, known admission/effect, remaining uncertainty and responsible next action. Do not guess hidden causes or ask the owner to work around a refusal.
- Save material work in Git, PR or a small handoff with verified results, unresolved originals and the next safe action. Pending, unreviewed or unavailable evidence is not PASS. Optional existing-note tag: `skill.task-resume` + material evidence.
- For an existing optional checkpoint or task history, use the independently expected work_ref and repository, check actual revision and reobserve evidence. No new history, scheduler or learning record is required for ordinary continuation.

Keep local task claims separate from product acceptance. See [operation contract](../../../docs/design/OPERATIONS.md) and [continuation guidance](../../../docs/development/AGENT_WORKFLOW.md#continue-without-owner-prompts) as needed.
