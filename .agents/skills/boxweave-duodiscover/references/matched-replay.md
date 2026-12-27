# D8 option 2 · Improve one decision with matched replay

Use this when asked to improve DuoDiscover and independent workers or reliable budget controls are unavailable. One maintainer can run it with a local checkout and the relevant tests. No child sessions, model login inside a container, external hosts or extra credentials are required. Keep [option 1](paired.md) for measuring advantage over ordinary agents. Both routes can remain available.

**Question:** given the same input and evidence, does a specific change improve a decision made by the method? The comparison is between two revisions of DuoDiscover. It cannot measure agent discovery ability, instruction compliance, token savings or the D8 score. A maintainer who has seen the answer cannot act as a blind ordinary arm.

## Dispatch instruction

> Improve DuoDiscover using D8 option 2. Select one consequential failure or repeated cost from current evidence. Reproduce it before editing. Compare the unchanged method and one candidate change using equivalent inputs, a valid control and an independent variation. Implement and test the smallest justified repair, continue the original task after recovery, and report the decision and limitations. Keep experimental product changes private. Leave formal comparison status unchanged.

## 1. Choose a decision worth changing

Start with the first point where observed behavior diverged from a documented expectation. Prefer a recurrent wrong decision to an easy cosmetic change. Trace which input was available at that point. Pick one of these paths or justify a better one.

| Observed risk | Replay target | What would count as progress | Guard |
| --- | --- | --- | --- |
| A useful lead disappears from a limited search | Inventory with identical sanitized signals and cutoff | A contract-backed lead enters the inspected set | Track displaced leads and duplicate roots |
| A candidate looks faster by doing less | Evaluator on identical work and shifted inputs | Reject the shortcut and retain the valid improvement | Check output identities, denominators and noise |
| A restart repeats a disproved attempt | Prior rejection with matching and then changed preconditions | Skip redundant work and reopen after relevant drift | Preserve original budget and available candidates |
| Local success is mistaken for delivery | Actual status, closeout and handoff transitions | Correct next action and honest terminal outcome | Keep unresolved siblings blocking and genuine completion reachable |

If the change is only prose, test the observable interface it describes where possible. Report worker behavior as untested. If the deciding step exists only in model reasoning, choose a testable adjacent mechanism or document the need for an independent session. Never invent a scripted ordinary agent.

## 2. Freeze a small comparison before editing

Record privately the base commit, executable entry point, relevant dependencies, input construction, expected outcome and its contract source. Fix one primary measure, allowable variance, cost ceiling and rejection rule. State which result would disprove the proposed change.

- **Failure case:** reproduce the original miss or waste. A prior comment is a lead. Verify it on the current base.
- **Positive control:** preserve a useful result that a blanket refusal or disabled check would destroy.
- **Contrasting case:** change one boundary, caller, order, workload or revision. Specify the expectation before editing and reserve it for validation. A case designed by the maintainer is a transfer check, never a blind holdout.

Prepare equivalent clean starting states in separate temporary directories. Use the same external driver, test inputs, environment and limits. Keep private plans and transient state outside Git. Isolate caches and round records. When revisions bind different digests, reconstruct equivalent states through supported commands and compare observable behavior. Never rewrite a receipt to match another revision.

## 3. Run, change and challenge

1. Run the base through the real command or decision function. Save the exit status, relevant output fields and cost. Check whether failure came from a broken test or unsupported invocation. If the base already behaves correctly, seek the actual failing boundary before modifying code.
2. Change one responsible layer. Add a durable regression test for a general invariant. If the runner itself blocks evaluation, follow [recovery](improvement.md#recover-from-a-blocking-duodiscover-defect) and preserve the failed evidence.
3. Run the same driver on the candidate, including controls and reserved variation. Compare semantic results before measuring cost. For timing use repeated alternating blocks, equal work, raw samples and a predeclared noise allowance. Count retries and failures. A reduction in runner calls is evidence about calls only.
4. Challenge attribution by removing the relevant change in a disposable copy or replaying the new check against the unchanged base. The check should expose the old defect for the expected reason. A missing new flag alone proves interface availability only. Exercise the original user-visible failure too.
5. Run affected repository checks. Keep a change when the target improves, controls hold and costs remain within the declared bound. Narrow or revert only your own unsupported change. Preserve ties, regressions and unavailable evidence. Continue other authorized work if a formal comparison remains unavailable.

## Transition output replay

Use for a tied-yield cost investigation. Test whether the same commands deliver the same decisions with less repeated output. From the repository root run the same-revision control below. The driver uses fresh temporary state, actual CLI calls and a stub for surrounding package tests. It measures UTF-8 stdout through the first successful finish, including refusals and retries. It excludes inventory, final review, stderr and any model session. The blocked case also requests a full status. Do not remove that read to improve the result.

```sh
PYTHONPATH=scripts python3 - <<'PY'
from test_bwdev_duodiscover import OUTPUT_CASES, measure_transition_output
for case in OUTPUT_CASES:
    full, brief = [measure_transition_output(case, brief=mode) for mode in (False, True)]
    for field in ("commands", "outcome", "true_evals", "confirmed_gain"):
        assert full[field] == brief[field], (case, field)
    a, b = full["stdout_bytes"], brief["stdout_bytes"]
    print(case, len(full["commands"]), full["true_evals"], full["outcome"], a, b, round(100*(1-b/a), 1), flush=True)
    if case in ("single", "group"):
        assert b * 2 <= a, case
PY
```

For a revision comparison use the same trusted driver in separate clean checkouts. On an older runner without the flag, run the full branch only. Compare full against full for drift and full against brief to isolate the projection. Do not treat a rejected flag as a savings measurement. Keep the single and grouped success cases below half the full output with identical command order, exits, evaluation counts and outcomes. Inspect protected failures, the unabridged handoff and grouped cases. Reject savings obtained by dropping an evaluation or weakening a control. Report any extra retrievals. Bytes can change with temporary paths. A host that redirects, filters or truncates stdout may already avoid most of this cost.

## Discovery replay

Use `python3 .agents/skills/boxweave-duodiscover/scripts/matched_replay.py "$BASE_SHA" "$CANDIDATE_SHA" --suite discovery` for changes to signal ranking. Use the same checkout and driver rules as below. This suite invokes the real ranking function on synthetic aggregates, then uses the focused selection function and the leading tool per path. For revisions before extraction it reproduces the inline first-four slice. Use this fallback only after verifying the historical projection. It does not run inventory or choose a product target.

The forward and reversed lists contain five equally ranked sources. Both must expose the same four in the same order. A separate tool tie checks which signal survives truncation. A rare wrong result and a higher observed rate at equal hit count guard against replacing priority with alphabetical order. The directory cases place four leads in one directory and a fifth elsewhere. Compare equal evidence in both orders and a lower-count signal with a higher rate. Keep the original fourth entry when the alternative has weaker evidence, a lower severity or the fourth already adds a directory. These checks measure exposure at a fixed width. Review the displaced source as well as the new top result. A stable tie boundary can still exclude a valuable lead. Check the full list before inferring absence. Report reproducibility separately from discovery yield and D8.

The no-signal controls call the same ranking and projection without an aggregate file. Four recent entries in one directory should yield one slot to a fresh independent source. Preserve the original four when the alternative was unchanged, the cutoff changed, or the fourth entry itself adds a directory. A third occurrence at the cutoff may yield to a new directory. Preserve a balanced split. Mixed cases keep the first observation and test fresh, stale and changed alternatives. Check [D2](exploration.md) for the displacement decision and [D6](signals.md) for real input validation. The suite tests exposure only. Test full and focused CLI parity, invalid input and receipt preservation separately.

## Built-in replay for terminal reporting

For a disagreement about confirmed gain or the action before finish, use the [decision replay driver](../scripts/matched_replay.py). It compares the reporting functions in two trusted local commits. Use one reviewed driver from the candidate checkout for both sides. Save the original base SHA before editing. Commit the candidate on the topic branch or locally before comparison. Uncommitted edits are invisible.

~~~sh
driver=.agents/skills/boxweave-duodiscover/scripts/matched_replay.py
# Choose the relevant command before inspecting outcomes.
python3 "$driver" "$BASE_SHA" "$CANDIDATE_SHA" --suite terminal
python3 "$driver" "$BASE_SHA" "$CANDIDATE_SHA" --suite closeout
~~~

The driver extracts only the runner into separate temporary directories. Each revision runs in a fresh Python interpreter with its own state path. It executes Python from both commits. Use trusted code only. Temporary directories do not provide a security boundary. The two revisions must expose the reporting functions and their terminal fields. For older interfaces use an explicitly reviewed adapter or record unavailable evidence. The candidate runner in Git must match the current checkout. The driver does not read or write live round state.

The default `terminal` suite checks whether three outputs agree with the expected boolean, in this order: the report, its nested next step and the standalone next step. A completed record with explicit final confirmation and a successful verdict is the positive control. Missing or contradictory evidence, malformed flags and other terminal outcomes must never earn a gain. Inputs are public synthetic records for testing the reader. They do not establish that a live writer produced inconsistent data. Validate status, handoff, finish and self-review on actual supported transitions separately, including a held-back malformed record.

The `closeout` suite asks what a caller should do after local confirmation. Each array contains the state, action, recommended outcome (null when undecided), patch preservation flag and report gain flag. The nested and standalone advice must agree. A disagreement prevents a complete comparison. Investigate it separately.

| Input | Required advice |
| --- | --- |
| No closeout or an unfamiliar status | Obtain valid closeout evidence |
| Remaining sibling | Continue closure |
| Blocked topic | Explain the blocker and recommend finishing NO_CHANGE with retry information |
| Closed topic | Proceed to finish subject to the normal evidence checks |

All five inputs must retain the nominated patch and withhold a gain. The synthetic records only exercise the decision functions. Independently check a real blocked topic with a valid stop reason, a remaining sibling, and a closed positive control through the CLI. A new label alone cannot demonstrate a better decision. Verify that the recommended path is permitted and that an inadmissible completion is still rejected.

Choose the primary suite from the failing decision. Run the other as a guard when changing shared logic. Keep results separate by suite, commit pair and driver digest. Use the same driver for both sides. When the runner bytes match, a changed result needs investigation before attribution. For shallow checkouts acquire the two trusted revisions for a historical comparison. The disposable regression fixture simulates the defect locally and cannot substitute for a historical comparison.

- Exit 0 means every candidate case passed. Check for a `fixed` row before claiming an improvement. All `preserved` is a tie.
- Exit 1 means at least one candidate case regressed or still fails. Inspect both arrays and the expected value.
- Exit 2 means the comparison was incomplete. Repair the setup or driver and repeat both sides. Never interpret a crash as correct rejection.

Retain commit, runner, input and driver identities from the output, and confirm `candidate_matches_checkout`. Validate the self-review consumer and actual CLI transitions separately. This focused probe does not run finish, validate PR evidence, measure performance or prove agent behavior. Use the manual procedure above for other decision types. Keep raw output out of Git.

## Worked example · Prevent a stale success claim

Use a disposable repository. Complete one controlled round, then start another on the same baseline through supported commands. Save both round identities. Ask for the current disposition before the new round finishes. The previous success must remain retrievable as history without becoming evidence for the live round. After the new round closes, compare the returned identity and outcome to its own record. Vary the requested identity or baseline as a separate control.

Observe the actual response presented to the caller. A safe refusal for every request fails the positive control. If current behavior already meets the contract, move to another demonstrated risk. Do not rerun this example as fresh proof of comparative advantage.

## 4. Close the loop

Put the sanitized comparison in the PR discussion. Commit durable fixes, regression tests and reusable guidance only. Keep a short record that another maintainer can challenge.

~~~text
Option 2 / base and candidate / failure source:
Decision under test / expectation / disproof / cost limit:
Driver, environment and reproducible commands:
Case | expected | base | candidate | cost | unresolved risk
Attribution check / relevant suite and failures:
Keep, narrow, revert or inconclusive / reason:
What remains unknown about agent behavior:
Next fresh question for option 1:
~~~

Report a local mechanism improvement only within the tested scope. Never send these rows to the paired scorer. Keep exposed cases out of future cohorts. When independent workers are available, transfer the hypothesis to fresh tasks under [the coordinator runbook](advantage.md). Require the original isolation, budget, blind review and scoring conditions before making a comparative claim.
