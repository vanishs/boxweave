# Agent development workflow

[AGENTS.md](../../AGENTS.md) defines the boundaries. This is optional practical guidance, not a required sequence. See [Develop BoxWeave](README.md) for environment choices and getting started.

## Fast development, strict acceptance

Start with the requested change and relevant source. Reproduce a failure when useful, implement, run the smallest informative check, fix and retest. Batch related changes in Git; use the existing hooks and normal CI for applicable integration and required acceptance. Reuse verified evidence within its actual scope, and keep source/native/physical/release proof distinct. Do not run full CI for every small iteration simply because the final integration requires it.

When CI is pending, do independent work on the next coherent change without invalidating the tested head. If a run fails, inspect its original job/attempt and actual error before rerunning. Retain the current evidence and material work in a handoff when useful. No mandatory learning cycle, phase transition or checkpoint.

## Continue without owner prompts

Carry the requested task or phase through its acceptance boundary within the granted scope. A passing substep, commit, build launch, CI launch or progress report is not completion. If your own status would say "No action is needed from you", "You do not need to operate the host yet", "I can continue through MCP", "Tests are running" or an equivalent, give an interim update when useful and keep executing available authorized work in the same turn.

Inspect pending original Operations and CI runs with supported bounded reads or waits; diagnose failures, repair and retest within scope, and advance independent ready work. Do not repeat effects, busy-poll indefinitely or redo valid checks merely to stay active.

Finish at the requested outcome or explicit stopping boundary. Otherwise stop only when a real decision, missing authority or capability, unresolved safety condition, external dependency or client limit leaves no further useful authorized action. Report the exact blocker and preserve original receipts and the next safe action; ask for owner input only when needed. This guidance grants no new authority, adds no mandatory checkpoint or scheduler, and cannot extend a client turn or guarantee a future turn.

## Separate restrictions from evidence gaps

Distinguish a repository convention, a current product contract, a native capability or permission, and a client/platform refusal. Historical test configurations and currently unsupported features are not blanket prohibitions on developing a new, owner-scoped product feature. Update an obsolete repository convention when the source and actual requirements justify it; keep the applicable product security, ownership, review and integration checks. A client/platform refusal is not evidence of a repository or native defect and cannot be removed by editing repository instructions. Respect the refusal, record whether an original receipt exists, and report the affected acceptance as unverified. Continue unrelated authorized work without reattempting the refused effect through a different route.

## Development environment and Box lifecycle

Use [development autonomy](../../AGENTS.md#development-autonomy) and [nesting](../design/NESTING.md). A lab Box can be the full host for an independent controller at any supported depth. Choose the environment based on actual test needs, not its layer number; use a fresh host only when the assertion requires it.

For ordinary installed-client testing, use the [Python acceptance and task-bounded credential guidance](../verification/MCP_PYTHON_ACCEPTANCE.md#task-bounded-credential-lifetime) when relevant. Bind the independent client to its authorized controller, keep its credential valid for the complete authorized test (including asynchronous terminal and readback evidence), and finalize only the task-owned credential. Report client configuration failures, actual platform refusals and controller/native failures separately. These principles also apply to supported external clients; platform-specific capabilities and refusal reasons require their own evidence. No mandatory local credential issuance, shared credentials, or alternate path for a refused effect.

## Version, publication and handoff

Use [quality gates](../process/QUALITY_GATES.md), [versioning](../process/VERSIONING.md) and [release operations](../process/RELEASE_OPERATIONS.md) for the corresponding work. Report actual changes, evidence, limitations and unresolved effects. A release is a separately authorized effect, not the default end of a development task.

For repeatable checks, prefer existing scripts, Make targets and optional [skills/tools](../../dev/INDEX.md).
