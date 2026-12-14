# PR #293 execution retrospective — blocker scope and owner-guided recovery

Historical development evidence, recorded before P4.8. Starting head:
[`dd041b1`](https://github.com/vanishs/boxweave/commit/dd041b173e30102bad3b7cdf2293fda2dd6821d7).
The owner requested this review after P4.1–P4.7 acceptance. This is not
a new development phase, acceptance oracle, capability grant, or
instruction to repeat past experiments. Current scope/status belongs to
the [active plan](../../development/FILESYSTEM_LAYOUT_V2_HOST_SHARES_PLAN.md#current-delivery-status).

## Negative and positive observations

| Negative observation / cause | Owner correction and observed positive outcome |
| --- | --- |
| An earlier live-activation submission combined native policy, service, credential and lifecycle effects. No original receipt returned; precise interception trigger and server delivery are unknown. Offline checks passed, but installed proof was missing. Agent treated the gap too broadly and repeatedly stopped. | The owner clarified the product target: default Shares for newly created Boxes, no separate enable switch, preserve existing Boxes and data. Independently authorized fresh-install work established the new default contract; the intercepted live action was not retried. [Fresh installation](https://github.com/vanishs/boxweave/pull/293#issuecomment-7685417861). |
| The Agent suggested moving remaining Shares work to another PR even though Shares was the owner's central deliverable. Compile-only checkpoints were mistaken for a useful stopping boundary beyond their explicitly requested scope. | The owner kept the feature in #293 and requested completion in sequence. Source, native, installed and release evidence remained distinct; no acceptance was waived. |
| L1 could read the synthetic file, but L2 saw an empty directory. The first projection was nonrecursive/private. This was an actual product-design issue, not a credential or general platform limitation. | The owner specified the concrete file visibility assertion and requested recursive behavior. Independent Linux and installed tests separated mount-tree behavior from other variables. The implemented readonly publication contract, including live child handling and its limits, is recorded in [native and installed evidence](https://github.com/vanishs/boxweave/pull/293#issuecomment-7685917453). |
| Old-candidate upgrade preview rejected active views with SHARES_ACTIVE_VIEWS_REQUIRE_WITHDRAWAL; fresh feature acceptance and historical upgrade were conflated. | Retained the old fixture and its refusal. Established the independent fresh-install assertion first; later developed the actual reviewed active-view Forward path and preserved its continuity witness. [Original refusal](https://github.com/vanishs/boxweave/pull/293#issuecomment-7685649784), [active Forward and boot](https://github.com/vanishs/boxweave/pull/293#issuecomment-7687142415). |
| P4.5 source was delivered while no retained lab matched the exact released historical source state; the Agent stopped at P4.5b and subdivided it repeatedly. | The owner requested full P4.5 without additional stops. The Agent provisioned two authorized exact historical fixtures, corrected the Go/Python review consumer mismatch, completed normal Forward and representative interruption/resume, then verified new Box Shares and old data/identity. [P4.5 accepted](https://github.com/vanishs/boxweave/pull/293#issuecomment-7687713021). |
| P4.7 test-only defects (15-byte key, unsupported Python zstd reader, buffered descriptor offset) interrupted a test run. | The Agent verified non-admission for the invalid key and exact settled originals for later checks, corrected the probe, and continued rather than replaying operations. Existing P4.6 lab and retained P4.5 resources were used. Final archive/Volume checks and independent SQLite/inventory check passed. [P4.6/P4.7 accepted](https://github.com/vanishs/boxweave/pull/293#issuecomment-7688402780). |

## Document audit and disposition

The original [AGENTS.md](https://github.com/vanishs/boxweave/blob/dd041b173e30102bad3b7cdf2293fda2dd6821d7/AGENTS.md)
already permits routine authorized lab administration, requires continuation
until a genuine blocker, and preserves all product and platform boundaries.
The original workflow and resume skill already distinguish failure layers
and forbid retrying a refused effect through a different transport.
No causal trace establishes that those instructions caused a particular
interception. The repeated premature handoffs are primarily a failure to
follow the existing scope-level instruction. Do not relax safety or
authorization because subsequent independent tests succeeded.

Concrete documentation defect: the plan's opening status and old P4.1–P4.9
table still called themselves active after the later owner-approved
sequence and accepted P4.1–P4.7 evidence. This can mislead a resumed Agent.
Consolidate the current status at the beginning; retain historical
checkpoints with their original context.

Useful bounded improvements:
- [Agent workflow](../../development/AGENT_WORKFLOW.md): stable requested outcome, independent assertion/fixture selection, small observable product witnesses, one current status. Progress reports are not phase exits.
- [Development environment](../../../.agents/skills/boxweave-dev-environment/references/environment.md) and [build/install](../../../.agents/skills/boxweave-dev-environment/references/build-install.md): select by actual assertion and exact source/native prerequisites; preserve known-good fixtures, choose an independent lab for a genuinely different assertion, use ordinary reviewed maintenance, distinguish wrapper consumer defects, keep persistent reboot evidence.
- [Task resume](../../../.agents/skills/boxweave-task-resume/references/continuity.md): bound blocker to its dependent assertion, reconcile old checkpoints and original effects before proceeding.
- [Verification evidence](../../../.agents/skills/boxweave-verification/references/evidence.md): schema byte limits, decoder capability/offset, admission/settlement distinction and safe checkpoint continuation.

Keep the canonical skill entrypoints, AGENTS, product/security rules,
installer approvals, CI gates and existing historical originals unchanged.
No new scheduler, workflow registry, mandatory learning/checkpoint,
transport workaround, or product source change is justified. The original
interception must remain accurately described; independent tests do not
resolve its unknown effect or establish a way to evade a refusal.

## Evidence limits

This is a retrospective of actual recorded checkpoints and owner
corrections, not a complete transcript or matched productivity
experiment. No reliable counts of all calls, wall time saved, or hidden
client causes. The positive P4.5–P4.7 runs predate these documentation
edits; they demonstrate the behavior the guidance describes, not proven
causal benefit of the edits. The next ordinary authorized work can
provide further observation without a new mandatory gate. P4.8 has not
started. Full CI and release signoff remain separate.
