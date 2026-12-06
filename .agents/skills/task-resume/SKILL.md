---
name: task-resume
description: Continue or resume interrupted BoxWeave development, recover a handoff, determine unfinished dependencies, or reconcile original operations and CI results.
---

# Task resume

Recover the actual requested phase, PR/head, dirty or retained work, and original CI/Operation identities from existing evidence. Use the [operation contract](../../../docs/design/OPERATIONS.md) and [development workflow](../../../docs/development/AGENT_WORKFLOW.md) when relevant.

- Reconcile an uncertain original before dependent mutations; never replay it from a guessed result. Continue independent ready work.
- Distinguish what is verified, pending, blocked or not started. Follow the current requested plan rather than historical queues.
- Save material work with Git, a PR or a concise handoff including exact evidence and the next useful action.
- Use existing checkpoints or the task DAG only if they resolve a real coordination problem. No additional record is required solely to use this skill.

Keep product acceptance independent of local task state. Original task/checkpoint protocols remain explicitly available; their presence is not a requirement to run them.

Read only when relevant: [continuity without a second controller](references/continuity.md).
