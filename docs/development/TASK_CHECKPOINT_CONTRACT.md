# Lightweight Agent Task Checkpoint — client-owned handoff contract

**Purpose:** help any Agent/workflow client resume long-running work that used BoxWeave; this is **not** a BoxWeave database record, MCP Tool, authentication role, private model thought log or new product boundary. [Design owner](../design/AGENT_OPERATION_CONTINUITY.md). Agents in projects other than BoxWeave may implement the same checkpoint format in their own storage.

## Actual support boundary and MCP call path

**Task Checkpoint is a client/workflow-owned format, not an implemented BoxWeave subsystem.** MCP `tools/list` exposes generic `box_exec`, `operation_get`, `operation_list` and `operation_output_get` (subject to the installed version); it exposes **no** Git-specific Tool, `checkpoint_save/get` Tool or automatic task-resumption service. MCP does not announce that a particular guest directory is a Git repository or teach an Agent a Checkpoint workflow. The task instructions, Agent policy or external workflow must supply that convention.

1. **Agent/client chooses the command:** if Git is installed inside an owned guest and the given `cwd` is a repository, the client can call `box_exec` with typed `argv` such as `["git", "rev-parse", "HEAD"]` and `["git", "status", "--porcelain"]`. These are ordinary guest commands, not special MCP Git APIs. Git run by a separate local terminal is outside this BoxWeave call path.
2. **BoxWeave executes without interpreting Git:** it records the usual durable `box_exec` Operation/Incus evidence, guest exit status and bounded output. The client reads the original receipt with `operation_get` and, when authorized, `operation_output_get`. BoxWeave does **not** detect `git` commands to create special records, parse commits/branches/dirty status into schema fields, poll Git, or automatically write a Checkpoint.
3. **Client/workflow interprets and saves:** the Agent or test harness reads the command results, decides what the observed Git state means and explicitly writes its own versioned Checkpoint to a trusted file/Git/workflow store. `source.commit` and `source.worktree` below are **optional client-supplied example fields**, not values that BoxWeave produces or guarantees.
4. **Another Agent resumes explicitly:** it needs a handoff instruction/location for that external Checkpoint, then independently re-runs relevant Git checks and reads original authorized Operations/native poststate. Simply connecting to the BoxWeave MCP server does **not** discover or load the prior Agent's work context.

Original S2/S3 and later continuity evidence is retained in the [historical acceptance matrix](../history/verification/CONTINUITY_ACCEPTANCE.md). A separate checkpoint is optional.

## Example format (illustrative, safe placeholder IDs only)

For BoxWeave development, the same client-owned checkpoint works in a Box or a conventional Git workspace. For a long-running task where a checkpoint is useful, record the relevant environment and persist it through Git or appropriate durable storage. An ordinary local commit, PR note or direct report may be sufficient.

```yaml
format_version: 1
work_ref: project-x/test-cycle
attempt_ref: agent-run-007
updated_at_utc: "2026-11-10T00:00:00Z"
objective: "Validate project X in a disposable Box"
stage: "verify"
workspace:
  kind: "box"  # box | local | vm | ci
  box_name: "example-dev-box"  # omit for non-Box workspaces
  box_uuid: "example-owned-uuid"
  layer: "L1"
  path: "/example/worktree"
  deletion_approval: "not_approved"  # not_approved | approved; approval is externally verified
source:
  repository: "project-x"
  commit: "example-commit-sha"
  worktree: "dirty"   # clean | dirty | unknown
verified_completed:
  - "Prepared disposable environment; native Box readback recorded"
current_uncertainty:
  - "Asynchronous test result not yet independently observed"
original_operations:
  - operation_id: "example-op-1"
    tracking_id: "example-track-1"
    verified_state: "UNKNOWN"
    output_review: "PENDING"  # optional caller report; omitted is unreviewed
    evidence_ref: "private-evidence-record"
do_not_repeat:
  - "Do not create a replacement Box before exact original postread"
next_safe_action: "With authorized client, operation_get(example-op-1), then inspect exact native UUID"
links:
  - "repo-relative-evidence-or-issue"
```

## Minimal rules

- **No content duplication:** stable `work_ref` is shared across the workflow/client, not a secret or a permissions grant; `attempt_ref` can change on handoff. Use separate authenticated BoxWeave credentials if the user wants trustworthy per-Agent attribution. Preserve original BoxWeave `operation_id` and native ID, never rewrite them to make a checkpoint look complete.
- **Workspace continuity:** preserve the same worktree and original Operations across handoff. When handing off material work, record code/evidence locations and the workspace identity as useful. Clean up authorized ephemeral fixtures; seek additional authority only if deleting a retained workspace is outside scope. A checkpoint value is not proof of actual deletion approval. On interruption or a blocked gate, retain the Box and working state. For conventional development, record the local/VM/worktree identity instead and preserve its work. Follow the [development Box lifecycle](AGENT_WORKFLOW.md#development-environment-and-box-lifecycle).
- **Persist useful state:** preserve original mutation receipts immediately; for material work, save progress at useful handoff/interruption boundaries. A separate checkpoint is optional. **Sudden crashes can occur before a checkpoint is written**; missing information must be rediscovered from original indexed journal, Git and native postread. Do not claim zero data loss.
- **Checkpoint state isn't native truth:** a declared `completed` step must carry evidence ref/source SHA; `UNKNOWN` remains UNKNOWN even if a summary says “probably finished”. Reconnect with `operation_list(work_ref)`, then `operation_get(original_id)`, native readback and Git/CI checks before further mutations.
- **Concurrency and privacy:** the Agent/workflow's Git/revisioned store owns checkpoint merge/optimistic concurrency; preserve conflicts rather than last-writer-wins lost information. No tokens/keys/host secrets/guest stdout/raw prompt chains/private env in project-shared checkpoint; use scoped evidence references and sanitized summaries. For private artifacts, follow local organization controls.
- **Compatibility:** plain file/Git is an acceptable first implementation; optional external workflow systems may maintain their own checkpoints. BoxWeave never needs to parse this format or implement `checkpoint_save`/`checkpoint_get`; a later MCP Tasks adapter is unrelated to this broader work checkpoint.

## Continuation prompt contract (for clients/operators)

> Resume the original task from the most recent authorized checkpoint. Verify the repository HEAD and dirty tree and query original BoxWeave operations using the authorized `work_ref` and exact IDs. Never auto-repeat a possible native effect or assume a stale checkpoint proves completion. If an original operation is UNKNOWN or permission is missing, preserve it and continue independent safe work; record any required decision and the next exact read-only probe.

For applicable product evidence, use [current acceptance](../verification/ACCEPTANCE.md).
