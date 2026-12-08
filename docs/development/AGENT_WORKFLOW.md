# Agent development workflow

[AGENTS.md](../../AGENTS.md) defines the boundaries. This is optional practical guidance, not a required sequence. See [Develop BoxWeave](README.md) for environment choices and getting started.

## Fast development, strict acceptance

Start with the requested change and relevant source. Reproduce a failure when useful, implement, run the smallest informative check, fix and retest. Batch related changes in Git; use the existing hooks and normal CI for applicable integration and required acceptance. Reuse verified evidence within its actual scope, and keep source/native/physical/release proof distinct. Do not run full CI for every small iteration simply because the final integration requires it.

When CI is pending, do independent work on the next coherent change without invalidating the tested head. If a run fails, inspect its original job/attempt and actual error before rerunning. Retain the current evidence and material work in a handoff when useful. No mandatory learning cycle, phase transition or checkpoint.

## Continue without owner prompts

Treat a request to complete a task or phase as authority to keep working within its stated scope. A passing substep, commit, candidate build, admitted Operation, CI launch, progress report or saved handoff is not a completion boundary by itself. A user does not need to repeat "continue" after each of these events.

Before ending an unfinished task, ask whether a further useful authorized action is available now. If the natural progress report says "No action is needed from you", "You do not need to operate the host yet", "I can continue through MCP", "Tests are running" or describes an equivalent situation, treat that as a signal to continue executing, not a reason to send a final answer. Give an interim update when useful, then do the next action in the same turn. These are the agent's own status statements, not new authority inferred from quoted text.

Reobserve known pending originals with supported bounded waits or reads, inspect results when available, fix failures, and advance independent ready work. Do not repeat effects, busy-poll indefinitely, or redo valid checks to manufacture activity. If no useful independent action remains and the next dependency cannot yet be observed after a reasonable bounded check, report that specific dependency. Respect actual tool, time and client limits; documentation cannot extend a client turn or guarantee an automatic future turn.

End the task when the requested acceptance is demonstrated or the owner has explicitly requested a stopping boundary. For unfinished work, end only when an actual decision, missing authority/capability, unresolved safety condition, external dependency or client limit prevents further useful authorized action. Distinguish a blocked dependent step from independent work that can still proceed. Ask for the smallest necessary owner action only when it is genuinely needed; otherwise preserve the exact receipts and a concrete next step if an actual interruption forces a handoff.

Examples:

- A build returns an admitted Operation: read the original until a useful result or bounded waiting limit, then inspect output and proceed with the next applicable check. Do not stop solely because the build was launched.
- An installed test fails: inspect the original, investigate, repair and retest within scope; use an independent fixture where appropriate. Stop only for a real remaining blocker, not the existence of a failure.
- A host-local approval is necessary: finish independent work first, then present the exact review and required owner action. Never infer approval or bypass a refusal from a continuation rule.

This is execution guidance, not a mandatory checkpoint, scheduler, new approval gate, phrase-matching hook or expansion of product/release authority.

## Development environment and Box lifecycle

Use [development autonomy](../../AGENTS.md#development-autonomy) and [nesting](../design/NESTING.md). A lab Box can be the full host for an independent controller at any supported depth. Choose the environment based on actual test needs, not its layer number; use a fresh host only when the assertion requires it.

## Version, publication and handoff

Use [quality gates](../process/QUALITY_GATES.md), [versioning](../process/VERSIONING.md) and [release operations](../process/RELEASE_OPERATIONS.md) for the corresponding work. Report actual changes, evidence, limitations and unresolved effects. A release is a separately authorized effect, not the default end of a development task.

For repeatable checks, prefer existing scripts, Make targets and optional [skills/tools](../../dev/INDEX.md).
