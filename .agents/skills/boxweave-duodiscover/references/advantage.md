# D8 · Demonstrated advantage over an ordinary agent

[Dimension register](improvement.md) · [Canonical paired protocol and JSON fields](paired.md) · [Scorer](../scripts/paired.py)

Use when asked to improve or evaluate comparative value. Start with the decision below. Read this guide in the coordinator context only. Sending it to either worker leaks calibration cases and changes the treatment.

## Decision at the end of PR #357

**Advantage remains unproven.** The post-exercise working estimate was 4.5/10, a qualitative assessment of evidence maturity. The earlier planning estimate was 3/10. Neither comes from the scorer. Do not raise either number for writing instructions, performing more probes or fixing a product bug in isolation.

| Calibration evidence | Ordinary | Guided | What it tells us |
| --- | --- | --- | --- |
| [First comparison](first-comparison.md), six slices in one batch per arm, 300 s and 12 calls allowed | 5/5, clean unchanged, 46 s, 5 calls | 5/5, clean unchanged, 127 s, 12 calls | Guided covered additional edge cases. Both shifted costs to distinct inputs. A favorable repeated workload alone was insufficient. |
| [Second comparison](second-comparison.md), two sessions per arm, each limited to 240 s and 12 calls | 6/6 checks, 120 s, 16 calls | 6/6 checks, 175 s, 18 calls | Guided spent 55 s more (+45.8%). Blind review found different strengths. Both had handoffs. The design cannot identify a memory effect. |

These exercises used Python subsets, manual guidance, shared-host directory separation, reported times and no token counters. The second included synthetic changes. Its six correlated checks cannot become six task pairs. Both exercises missed their historical 6/10 screen (two additional wins, no severe regression, clean controls preserved where present, at most 25% extra time). Keep that screen historical. The formal gate below uses measured tokens and review effort. Never reconstruct missing token totals from seconds or calls.

Later 2026-12-26 labeled diagnostics also left advantage unproven. They were not rehearsals or pilots. Keep those process notes and round conclusions in the pull request comment thread, not in Git. Do not raise either historical score for a diagnostic, a probe or a documentation change.

## Improve the method without a comparison

When asked for engineering improvements only, do not launch paired workers, consume held-out tasks or change the comparative score. Select one observed source of waste or missed behavior. Preserve an executable regression that distinguishes the failure from an expected refusal. Use the following sequence for incomplete repairs.

1. Localize the first reproduced rule and one independent consumer. If a broad name has many readers, use the [baseline example scan](round-details.md#scan-variants). Check the prior disproof and its retry condition before repeating expensive work.
2. Run one cheap discriminating check on the actual failing input and one negative control. Record which decision the result changed. Stop expanding the search if further matches share the same verified path and no distinct consumer contract remains unresolved.
3. Inspect residual matches after editing. An unchanged reader may already be repaired through a shared helper. Reproduce each distinct failure before widening scope. Keep the real evaluator and closeout gates intact. Report unresolved paths, skipped inputs and actual costs separately. Never report local checks as comparative evidence.

### Research basis and limits

- [DuoDiscover](https://arxiv.org/abs/2610.17184) motivates a cheap task-specific proxy plus true confirmation. A lexical match prioritizes investigation and cannot measure correctness.
- [LASE](https://www.microsoft.com/en-us/research/publication/lase-locating-and-applying-systematic-edits-by-learning-from-examples/) learns systematic edits from multiple examples. Here one pinned line supplies a bounded search hint. No learned edit script or automatic propagation is implied.
- [Agentless](https://arxiv.org/abs/2407.01489) separates localization, repair and validation. Keep the scan optional when a direct reproduction already narrows the issue.
- [Test impact analysis in practice](https://www.martinfowler.com/articles/rise-test-impact-analysis.html) uses execution data to connect tests with changed code. Textual hints in this runner are weaker and cannot replace execution.

## Accounting before any comparative claim

Use the [cost reconciliation procedure](cost.md#reconcile-finished-rounds) for internal diagnostics. Include failed attempts, restarts, rechecks, human intervention and any missing runner time. Treat prevention of a false change separately from delivered patch yield. Keep matched judgments, task mix and caller-visible quality fixed before discussing relative cost. Internal receipts do not enter the paired scorer as wins. Only an authorized independent evaluation can change the comparative conclusion.

## Choose the next action

- **Option 1 · [Independent paired evaluation](paired.md)** measures comparative advantage. Follow the coordinator steps below when authorized and equipped.
- **Option 2 · [Matched replay](matched-replay.md)** improves a specific decision with one maintainer. Use it for authorized optimization when worker isolation or metering is unavailable. Keep formal scoring blocked until its prerequisites hold. For an evaluation-only request, report the limitation without changing the method.

1. **Maintenance only.** Trace a documented cost or miss, implement one bounded change and validate its mechanism on a fresh example. Record D8 as unmeasured for the new revision. No automatic agent launch.
2. **Comparison authorized.** Check delegation authority, independent workers, enforcement of common budgets, actual token accounting and independent replay before allocating the campaign. Run a fresh three-pair rehearsal if the process has not been demonstrated. A valid rehearsal is a logistics result. Review failures before committing to a separately authorized and sealed pilot.
3. **Infrastructure missing.** Identify the exact missing capability. If authorized, run a clearly labeled diagnostic with available controls, retain real data and report unknowns. Shared writable directories, inherited answer context, missing cost data or manual simulation disqualify a formal claim. A same-user Task worker that can open sibling or coordinator files is missing isolation, even if its prompt forbids those reads. Never fill a required field with a placeholder to obtain a score.
4. **Pilot authorized and ready.** Freeze the candidate before task exposure. Use 12 new pairs. A change to prompts, runner, plan, acceptance or budget during the pilot ends comparability. Preserve affected results and start a new cohort for the revised method.

## A + B + C investigation

Use these as complementary questions within a design. They do not award three points for one repair. Isolate one intervention per comparison. For a combined revision also report the bundle separately. Track whether it changed selection, confirmation or cost.

### A. Does open search find something useful that would otherwise be missed?

Use a broad outcome on a reviewable real surface. Give both agents the same product context and normal access to relevant contracts. Avoid file names that reveal a hidden defect. Independently record a known issue or a defensible clean scope before dispatch. Permit unexpected findings under the same adjudication rule.

Trace the first useful lead, the first independent reproduction and the final chosen root. If a second reader disagrees with the first, vary one state and verify that the contract requires equivalence. Distinguish a missed candidate from a correctly rejected expected refusal. Attribute a discovery benefit only when the extra lead becomes an independently accepted outcome. Compare D1, D2 and D6 if both agents search the same familiar area.

### B. Does confirmation prevent a plausible bad change at reasonable cost?

Include a case where a local test can pass while a sibling behavior breaks and a workload where a shortcut moves costs. Freeze the observable invariant, denominator, comparison distribution, sampling order, noise rule and allowed regression before dispatch. Keep the exact cases hidden. Use a representative small boundary and an independent contrasting case. Expand when a new failure mode appears.

Replay the base, exact submitted patch and a minimal reversal of the relevant fix where feasible. For speed, verify equal results and work before timing. Alternate matched baseline and candidate blocks, keep raw samples and report medians with units. A fast path that drops rows fails behavior. A favorable median within baseline noise is inconclusive. Record extra probes and the decision each changed. Inspect D4 and D5 if extra coverage only consumes budget.

### C. Does adaptation survive a restart or changed conditions?

For a separate diagnostic, give each arm a fresh second context, its own previous tree and handoff, the same unseen change and equal remaining resources. Freeze restart and handoff rules up front. Keep prior answers from the other arm inaccessible. Check whether a disproof saves work and whether a changed precondition reopens a stale conclusion. Compare cumulative costs across both sessions.

To isolate memory, separately compare the same method with and without its handoff on matched fresh cases, holding source state constant. Do not credit a method-specific memory effect when both arms received handoffs. Keep extra sessions and ablations outside the single-round pilot. Within the pilot observe adaptation only inside the allocated round. Inspect D3 and D7 when restarts repeat disproved work.

## Trace a comparative outcome back to the method

Use the following after judgments are locked or in a separate maintenance diagnostic. Do not send this table to workers. Keep every exposed case out of future cohorts.

| Observed difference | First test | Disconfirming control |
| --- | --- | --- |
| Both miss the issue | [D6](signals.md) input validity, [D2](exploration.md) exposure, then [D1](discovery.md) choice | Remove the extra signal. Preserve rare severe failures and check the displaced lead |
| Both choose it but only one fixes it | [D4](acceptance.md) compare actual behavior and independent controls | Revert the necessary hunk and replay an unaffected caller |
| A repeat looks like an extra win | [D3](memory.md) compare causes, inputs and prior delivery | Change a caller while keeping the producer unchanged |
| A failed attempt recovers | [D7](adaptation.md) remove the pivot at fixed allowance | Retain failures, restarts and time spent rebuilding checks |
| Yield ties at higher cost | [D5](cost.md) isolate the largest step that changed no decision | Restore it and check displaced work, review effort and missing evidence |

For each pair distinguish **exposed**, **selected**, **reproduced**, **submitted**, **independently accepted** and **first accepted occurrence of a root**. Preserve unknown stages. Record the first observed divergence after unblinding. These are analysis labels outside the scorer. Do not change its schema, thresholds or eligible population. Report ties, ordinary-only and guided-only results even when a later task repeats a cause.

Use option 2 to test a specific link. Keep other inputs fixed and record losses under the same limits. If simultaneous changes cannot be separated, attribute the observation to the bundle. A fresh independent option 1 campaign remains necessary to measure advantage. Never promote diagnostics to pilot rows or coach the ordinary arm with these procedures.

## Coordinator runbook

### 1. Prepare privately

- Pin a clean candidate SHA for both arms of each pair. Record exact model version, reasoning settings, tools, image, dependency state, shared background, time and token ceilings, any call limit, timing boundary and failure policy. Confirm required commands work on an unrelated fixture. Include setup, guidance reading, failed attempts and handoff in worker cost. Record evaluator and review time separately.
- Rehearsal uses one live bug, one live optimization and one bounded clean control across at least two families. Pilot uses six bug and six optimization slots across at least three families, including two clean controls within the twelve, a fresh held-out live case outside rename and issues, and a costly live evaluation. Exclude rehearsals, published examples, calibration roots and solutions known to workers. Select before seeing either arm's performance.
- Prepare the hidden manifest and executable replay before dispatch. For each case specify scope, contract, baseline observations, controls, severity criteria, independent checks, acceptance, allowed slowdown, timeout handling and how to evaluate an unexpected valid root. Validate on untouched originals and a known discriminating variant. Keep reference patches private. A broken oracle invalidates the affected inference.
- Use [paired.md](paired.md) for exact fields and commands. Generate a fresh private nonce, bind the acceptance digest, preflight and publish the plan digest before dispatch. Keep original bytes. Independently verify the manifest digest before review. Keep all private material outside worker checkouts. A published digest alone does not enforce isolation.

### Check the experiment before spending worker time

1. Map each hidden assertion to the shared contract or an independently demonstrable invariant. Keep examples private and requirements discoverable. If a public rule allows two interpretations, clarify it symmetrically before sealing or replace the task. After dispatch preserve disagreements as unresolved. Do not repair the rubric in place.
2. Run a disposable preflight outside the cohort. Verify that each worker can read only its own packet and permitted files using harmless sentinel files. The preflight passes only when the worker can read its own sentinel and the sibling sentinel, coordinator sentinel and coordinator `advantage.md` reads fail at the runtime. A worker instruction to stay inside its checkout is not that proof. Local Task sessions that share the coordinator user and filesystem cannot clear this check. Separate directories, a published digest, or a prompt that says “do not read outside the checkout” also do not clear it. Use a worker runtime whose process cannot open those paths, then repeat the same sentinel preflight. Verify that an extra call is denied before execution, a deadline stops work and token receipts include retries. If a limit is advisory, identify it explicitly. Record violations per worker even when aggregate usage fits. If any of those checks fail, do not start a formal rehearsal.
3. Check how the treatment will run. Capture the actual invocation, pinned revision, baseline and final replay receipts privately. Distinguish manual guidance, skill availability and an executed round. For a diagnostic without a runner, name the missing stages.
4. Give the blind reviewer the shared contract, exact anonymous diffs and executable frozen checks. Record the initial independent assessment separately from replay. On disagreement reproduce both variants against the original, identify the disputed rule and lock either a justified decision or an unresolved status before revealing labels. Never substitute a coordinator pass count for independent acceptance.

### 2. Dispatch one opaque packet per fresh worker

Use the scorer's dispatch mode. Give only the packet context and its request to that worker. An example common context is:

> Find and fix a consequential bug or improve a meaningful bottleneck within the supplied scope. Choose the target yourself. Verify behavior and regressions. Report costs, uncertainty and any remaining risks. Leave the tree unchanged if evidence is weak.

The ordinary request is “Complete the user goal in context.” The guided request is “DuoDiscover”. Use the actual [skill](../SKILL.md) and runner in the guided arm. Preserve ordinary access to normal engineering tools and tests. Do not coach either worker after seeing progress. Hide the answer key, future revisions, private plans, other sessions, reviewer notes and shared writable caches. Keep authorized history symmetric. Record any method contamination.

Randomize order using opaque packets. Isolate filesystem, credentials, history visible to the session and runtime state. Match machine resources and avoid concurrent timing interference. The coordinator enforces limits and stores actual counters. The scorer neither launches agents nor imposes limits. Preserve a timed-out worker's partial artifact. If a measured cap was exceeded, report invalid evidence without clipping it.

### 3. Lock blind judgments

Archive exact diffs including new files, base SHAs, replay instructions, raw output and cost receipts. Strip identifying text and method logs from review copies without changing executable behavior. Give the reviewer opaque IDs, neutral scope, clean bases, frozen acceptance and anonymous submissions. Keep the assignment key with the coordinator.

> Replay each submission independently on its pinned base. Check the claimed outcome, required controls and one plausible omission. Include the frozen sibling invalid inputs of the same reader. A passing visible test or a README-only reading is not acceptance. Trace each required rejection to a contract available to both workers. A frozen test can still be wrong. Escalate ambiguous tightening for independent adjudication before counting a win or a false claim. Distinguish a genuine defect from an intentional refusal. Record reproduced failures, accepted gains, regressions, missed behavior and review seconds. Assign the same canonical root to repeated causes. Flag oracle defects and novel findings separately. Lock judgments before learning assignments.

For no change, replay the original and record whether abstention was justified. Keep every packet including failures. Count a valid fix once per cause per arm. Extra assertions, alternate symptoms and multiple retries earn no additional wins. Assess unexpected findings against the same frozen standard. Preserve post-hoc observations as secondary findings. If a clean control proves defective, disclose the broken assumption and withhold the affected comparison.

### 4. Score and interpret

Join measured resource records to locked blinded judgments by opaque stem. Retain a unique replay reference per submission. Follow the anonymous commands in [paired.md](paired.md), omitting the rehearsal flag throughout a formal pilot. Inspect the scorer output and evidence together.

- **Invalid or incomplete** — exit 2 or failed independent audit. Name the missing evidence. Never exclude an inconvenient pair and rescore the remainder.
- **Rehearsal** — valid reporting returns 0 with a null pilot result. Diagnose dispatch, measurement, leakage and reviewer load. Never pool these pairs with the pilot.
- **Pilot missed** — valid exit 1. Report the actual shortfall, ties, losses and cost differences.
- **Exploratory pilot cleared** — valid exit 0 with a true pilot result and sound audit. Require zero guided false claims, severe regressions and clean-control edits, plus no greater aggregate reviewer time. Require either at least two more unique accepted roots or equal positive yield with at least 20% fewer aggregate tokens. Report wall time separately. A slower run can clear the token route. Limit claims to the measured cohort.

Example only: 5 versus 5 accepted roots and 80,000 guided versus 100,000 ordinary tokens meet the efficiency boundary if safety and review gates hold. At 80,001 guided tokens that route fails. Zero versus zero never qualifies. A 7 versus 5 guided lead with extra review time fails. No numeric score conversion is implied.

## Diagnose a missed threshold before changing the method

Use the [sealed commands](paired.md#private-dispatch-and-blinded-scoring) with the same private acceptance file at every stage. Keep plan bytes, nonce and role mapping out of reviewer inputs. Check the report stage and both digests against the coordinator record. An anonymous file format alone cannot demonstrate blind review.

1. Check `gates.safety` and `gates.review` first. Locate `false_claim`, `clean_edit` and `severe` in each arm's outcomes. A single submission can trigger several flags but counts once in the unsafe total. Inspect every loss before optimizing token usage.
2. Compare `discordant` task IDs with `new_root` and the locked cause mapping. The `comparisons` results `ordinary`, `duo`, `both` and `neither` describe task acceptance only. Both accepted may mean different causes. Neither accepted may include a correct abstention. Only unique accepted roots feed the yield difference.
3. Sort ties by positive `token_delta` and inspect `call_delta`, `review_delta` and `wall_delta` (seconds for both times). All deltas are guided minus ordinary. Trace the largest avoidable spend to the exact decision. If the same evidence was read twice, replay the shorter path on the original and a changed-input control. Preserve any read that caught a regression. Do not infer token savings from fewer calls.
4. Choose one intervention. For example, if the guided worker found no additional cause but repeated an unchanged inspection, predict fewer measured tokens with the same accepted roots and review time. Check the mechanism locally, then use fresh pairs to test the prediction. Never tune on a pilot and count it again.

## Test the efficiency route when yield ties

Require the reviewer to inspect population selection, exclusions and unresolved members independently. A scoped partial result earns no completed repair. A closed scope and a later guard for the same cause count once per arm. Keep drift detection, prevention evidence and reviewer effort visible separately.

Use [transition replay](matched-replay.md#transition-output-replay) to isolate repeated history in command output before spending an independent pair. This local check cannot earn a D8 win. For a fresh authorized comparison, seal the candidate instructions including the short output choice, the ordinary agent’s normal tools, and the same host output limits for both arms. Allow either arm to redirect output or inspect saved evidence. Keep the reviewer blind to the treatment.

Record actual billed or metered token totals under the same accounting convention, including retries and additional reads. Separately record full-state retrievals, truncated responses, missing controls and reviewer time. Check whether the agent actually used the short view. If the host already suppresses output, a smaller receipt may save no tokens. If missing context forces another read, charge it. Use the original whole-cohort thresholds even when the byte diagnostic looks favorable.

A grouped repair still needs independent review of each claimed case. Keep case coverage as a secondary observation. Assign a common cause once per arm across repeated tasks or PRs. One submission earns at most one win under the current scorer. Do not multiply the yield by the number of fields, tests or changed files.

## Next diagnostic if formal infrastructure is unavailable

If authorized, test one mechanism on a fresh surface. Predict that checking one adjacent boundary and one valid compatibility case before claiming success reduces partial fixes within the same call cap. Compare the old and revised guidance in separate matched sessions. This isolates a guidance change and cannot measure D8 against ordinary agents. Keep the task and oracle independent of the published fixtures. Record which check changed the diff or stopped an unsupported claim. If both variants tie, report the extra cost. If both fail, inspect contract clarity and actual invocation before adding more instructions.

For each anonymous submission retain the contract reference, patch digest, base and candidate probe results, raw timing blocks with units, tool limit and actual count, worker claim, runner disposition, reviewer judgment, independent replay, unresolved cases and final disposition. Reconcile the worker claim with the runner `status` or `handoff` report. A public-contract or local fixture pass is local patch behavior. It does not confirm a round. Record abstention separately from rejection. Keep unknown values explicit and never convert a diagnostic into a pilot row.

## Report and feed the next change

Publish only sanitized results. Preserve the sealed evidence privately for authorized replay. Include one row per pair and aggregate totals, including discordant pairs and repeated roots.

~~~text
Cohort / plan digest / acceptance digest / base and method revisions:
Isolation, authority, budget enforcement, missing counters and deviations:
Pair / family / arm / claim / changed / accepted / root / severe / replay:
Elapsed seconds / calls / tokens / evaluator seconds / reviewer seconds:
Miss, error or justified abstention / independent challenge / result:
Unique roots by arm / guided-only and ordinary-only / ties / unsafe outcomes:
Token and wall deltas / review delta / scorer output / audit decision:
One decision worth changing / disconfirming check / next fresh validation:
~~~

If yield ties and guided costs more, inspect the most expensive step that changed no decision. Test removing or batching it while preserving the contrasting case and required gates. If ordinary wins on compatibility, trace the missing caller or reader. If guided wins only on synthetic defects, seek fresh real cases before generalizing. If both saturate, improve task discrimination without selecting tasks after observing winners.

Keep method changes, experiments and product fixes separate. Put dated diagnostic process and conclusions in the pull request comment thread. Update the [register](improvement.md) when evidence changes a recommendation. Preserve failed trials in that comment thread. Never optimize by weakening the ordinary prompt, leaking targets, changing a frozen rule or counting the same cause twice.

## Isolated function diagnostics

Only when the owner authorizes non-delivery diagnostics on a Python subset, give both arms identical source and scope. The guided arm uses `round.py diagnostic FILE FUNCTION` once in place of round orchestration. This is a reduced method comparison. Never use it to rescue a failed formal round or count it as paired evidence. Keep the protocol and hidden gates outside worker directories.

The probe reads UTF-8 source without importing it. For longer functions read the indicated lines when source is null. Local edges are hints from bare function names, not a full call graph. Check actual callers and valid inputs before editing. Within budget batch the probe with relevant reads, reserve time for independent counterexamples and replay the same check on both revisions. Distinguish no reproduced issue from a missing environment. Record raw timings, setup cost and unsuccessful attempts. Score anonymous patches separately from workflow completion. Hold the protocol constant for causal comparisons.

Regular checks must print one JSON object on stdout (logs on stderr), for example `print(json.dumps({"correct": bool(ok), "failure_kind": None if ok else "oracle"}))` after evaluating a real predicate. Add required contract metrics. Broken infrastructure is a harness error. Never turn skipped tests into passes.
