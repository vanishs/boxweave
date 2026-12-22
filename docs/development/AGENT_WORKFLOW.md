# Agent development workflow

[AGENTS.md](../../AGENTS.md) defines the boundaries. This is optional practical guidance, not a required sequence. See [Develop BoxWeave](README.md) for environment choices and getting started.

## Fast development, strict acceptance

Start with the requested change and relevant source. Reproduce a failure when useful, implement, run the smallest informative check, fix and retest. Batch related changes in Git; use the existing hooks and normal CI for applicable integration and required acceptance. Reuse verified evidence within its actual scope, and keep source/native/physical/release proof distinct. Do not run full CI for every small iteration simply because the final integration requires it.

When CI is pending, do independent work on the next coherent change without invalidating the tested head. If a run fails, inspect its original job/attempt and actual error before rerunning. Retain the current evidence and material work in a handoff when useful. No mandatory learning cycle, phase transition or checkpoint.

## Continue without owner prompts

Carry the requested task or phase through its acceptance boundary within the granted scope. A passing substep, commit, build launch, CI launch or progress report is not completion. If your own status would say "No action is needed from you", "You do not need to operate the host yet", "I can continue through MCP", "Tests are running" or an equivalent, give an interim update when useful and keep executing available authorized work in the same turn.

Inspect pending original Operations and CI runs with supported bounded reads or waits; diagnose failures, repair and retest within scope, and advance independent ready work. Do not repeat effects, busy-poll indefinitely or redo valid checks merely to stay active.

Keep the owner's requested outcome and acceptance boundary stable. Internal substeps, newly discovered defects, and recovery work are working notes, not new owner approval points. If a necessary fix appears, handle it within the authorized scope; do not promote each diagnostic into a new phase or propose dropping a required feature merely to close the PR. When the owner changes the plan, update the single current status/remaining-work entry and mark superseded checkpoints historical. Before ending, compare the remaining work against the current request, not the last successful substep.

Finish at the requested outcome or explicit stopping boundary. Otherwise stop only when a real decision, missing authority or capability, unresolved safety condition, external dependency or client limit leaves no further useful authorized action. Report the exact blocker and preserve original receipts and the next safe action; ask for owner input only when needed. This guidance grants no new authority, adds no mandatory checkpoint or scheduler, and cannot extend a client turn or guarantee a future turn.

## Separate restrictions from evidence gaps

Distinguish a repository convention, a current product contract, a native capability or permission, and a client/platform refusal. Historical test configurations and currently unsupported features are not blanket prohibitions on developing a new, owner-scoped product feature. Update an obsolete repository convention when the source and actual requirements justify it; keep the applicable product security, ownership, review and integration checks. A client/platform refusal is not evidence of a repository or native defect. Record its observed scope, original receipt status and unverified acceptance. Treat historical refusals as dated evidence, not permanent capability rules; reassess when documented capabilities or applicable authorization change. Follow [repository boundaries](../../AGENTS.md) and use supported escalation for active refusals; continue independent authorized work.

## Development environment and Box lifecycle

Use [development autonomy](../../AGENTS.md#development-autonomy) and [nesting](../design/NESTING.md). A lab Box can be the full host for an independent controller at any supported depth. Choose the environment based on actual test needs, not its layer number. Separate source correctness, fresh installation, existing-install upgrade, and lifecycle/retirement assertions. A populated or incompatible fixture is not proof that an independent fresh-install assertion is impossible. Reuse a known-good fixture for matching checks; create a separate authorized disposable fixture when clean initial state or an exact historical version is necessary. Preserve retained originals and data. A new fixture establishes only its own assertion, never the outcome or permission of an earlier refused action. Do not change environments or split/repackage a request to retry a refused effect.

For an unclear native behavior, first establish a small observable end-to-end assertion using synthetic data, the real product entrypoint when applicable, and an independent postcondition. Expand to additional cases only as required by the agreed feature contract. A minimal successful witness is a basis for the next check, not a substitute for remaining compatibility, security or lifecycle acceptance.

For independent-client testing, choose suitable tools and environments and follow the [credential lifecycle and acceptance guidance](../verification/MCP_PYTHON_ACCEPTANCE.md#task-bounded-credential-lifetime).

### Script-first BOB testing

For all BoxWeave-on-BoxWeave development, put nontrivial test, setup and
acceptance logic in a reusable reviewed tool script before execution.
Prefer an existing tracked tool; otherwise author a small new script
with explicit fixture scope, inputs, expected outcomes and refusal handling.
Keep durable reusable tools in the repository and link them from the
appropriate development reference when useful.

Deliver the reviewed file to the exact owned development or test Box
using an exact Git checkout or the supported native file transfer. Verify
the intended revision or complete file digest and required mode, then invoke
the script in a separate bounded Exec. `scripts/bob_lab_delivery.py` selects
the exclusive apply, transfer or copy route; `scripts/bob_lab_identity.py`
records that digest and mode check; nested host, candidate, HEAD-delta,
receipt, readiness, activity, preflight, harness-matrix and evidence
helpers, including transfer resume, original wait, install reseal and
inner MCP, are listed in
[lab tools](LAB_TOOLS.md).
Retain the transfer and execution originals and actual exit evidence.
Do not embed an entire multi-step test
program in the Exec argument or require a human to relay routine commands.
A normal single read, source edit, build, or existing test invocation does
not require a new wrapper. CI can invoke the same tracked scripts.

Script delivery is a maintainability and reproducibility convention, not
a way to avoid inspection, authorization or platform controls. A refused
effect remains refused regardless of file transport or execution form.
Keep unrelated authorized checks independent; do not convert an incomplete
acceptance into PASS.

## Version, publication and handoff

Use [quality gates](../process/QUALITY_GATES.md), [versioning](../process/VERSIONING.md) and [release operations](../process/RELEASE_OPERATIONS.md) for the corresponding work. Report actual changes, evidence, limitations and unresolved effects. A release is a separately authorized effect, not the default end of a development task.

For repeatable checks, prefer existing scripts, Make targets and optional [skills/tools](../../dev/INDEX.md).
