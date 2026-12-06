# Continuity without a second task controller

Read [agent workflow](../../../../docs/development/AGENT_WORKFLOW.md) and [client-owned checkpoint contract](../../../../docs/development/TASK_CHECKPOINT_CONTRACT.md) when interrupted or coordinating dependencies.

Recover the requested scope, PR/head, checkout/dirty state, original Operation and CI IDs, and consumed/unread outputs. A prior checkpoint or task history can belong to the wrong phase: compare work_ref against actual current scope. Correlation labels are not permission. BoxWeave does not parse Git commands into checkpoint records or automatically resume an Agent.

A small handoff should preserve the requested outcome, exact source/environment, verified results and original receipts, unresolved blockers or ready work, retained work location and next useful action. Prefer Git/PR when enough. Use the existing checkpoint/task DAG only to resolve an actual continuity problem; if used, observe exact work_ref/revision and preserve immutable revisions. RECORDED is a client claim, not acceptance or distributed locking.

Continue authorized independent work while a dependency is pending. A progress report or passing substep is not completion of the requested scope. Stop at the requested boundary or when no authorized useful action remains; report genuine blockers. No mandatory checkpoint or stop hook, no replay of UNKNOWN.

L008/L009, the early checkpoint, phase-wide continuation and [Finish Gate history](../../../../docs/history/development/BDH_FINISH_GATE_CHECKPOINT.md) support this approach. Historical task state is not a current assignment.
