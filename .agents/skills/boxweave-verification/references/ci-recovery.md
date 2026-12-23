# CI and asynchronous check recovery

Use [CI developer tools](../../../../docs/development/CI_DEVELOPER_TOOLS.md) and [operations](../../../../docs/design/OPERATIONS.md) as current authority.

## Diagnose the original before rerunning

For saved GitHub Checks, use `python3 scripts/bob_ci_schedule.py --check-runs /absolute/page.json --base "$BASE" --head "$PR_HEAD" --required-check quality-gate`. Repeat `--check-runs` for each page and supply the actual required names. The report binds rows to one head and surfaces pending or failed IDs. Do not infer a Checks verdict from an empty legacy commit-status list. This is navigation, not branch-policy or per-job proof.

1. Read the actual PR head/base once. Bind the original event, run and attempt, then actual Job ID and first failed step. If looking at a prior revision, label it historical. A superseded cancellation is not a current failure. An aggregate success, pending run, conditional skip or an absent job is not a per-lane acceptance verdict. If the saved census has zero check runs and the PR base is not a required workflow base, classify it with `scripts/bob_ci_schedule.py` as `NOT_SCHEDULED` instead of waiting on pending CI. Cancelled or superseded checks classify as `CANCELLED`, not a current failure and not PASS.
2. For one known job use the authorized connector to read the actual original job and log; for exact-run or cross-attempt analysis prefer the existing read-only reporter. Its complete counted inventories, alias validation and final association observation matter. A first-page-only connector response is insufficient for a complete census. Use the same authority, never switch credentials to bypass a refusal or rate limit.
3. Inspect the actual failed-step log privately before selecting a small reproducer. A changed PR association is an exact-evidence rejection, not proof that native tests on the new revision failed. A historical green check is not permission to accept or rerun a newer revision.

Before declaring a required positive assertion untested, locate its existing fixture or success marker in the exact source, trace its conditional caller to the actual workflow/matrix lane, and inspect that original job's result and marker. Specialized job names are not a complete coverage inventory: in #255 the generic Guided TTY positive apply was in the broad scoped lifecycle lane, not the specialized recovery lanes ([final evidence correction](https://github.com/vanishs/boxweave/pull/255#issuecomment-7539664664)). Reuse recovered evidence only at its proven source and scope; if a required assertion remains unverified, run the smallest applicable missing check or report its blocker.

When many matrix jobs fail, compare the original failed-step names and dependency/setup paths before treating each as a separate defect. Read one representative original log per distinct suspected failure group, including different lane families where applicable. Confirm the same concrete error and common source caller before grouping; retain differing or uninspected jobs as separate or unverified, not as proved identical. A failing shared setup prevents downstream assertions from running. Fix the shared cause and exercise its smallest relevant fixture; then let the applicable normal gates establish downstream results. Do not bulk rerun unchanged failing inputs merely to count failures. In #247, 32 failed N2 jobs and a failed S2 aggregate prompted two representative logs (mapped and independent); both stopped at the same H3A setup, while S2.5 passed. See the [original observation](https://github.com/vanishs/boxweave/pull/247#issuecomment-7481504490). The sampled diagnosis was not a full per-job cause census.

If the installed lane itself succeeds but a final evidence gate fails, compare the exact producer's emitted marker and identity with both the lane gate and aggregate witness map. Fix stale consumers together; verify rejection when the required witness is absent. Replay of extracted original evidence is a local check, not a new hosted result.

The direct reporter can use an existing scoped token, or an explicitly selected public diagnostic for public data, never automatic fallback. Supply real values and a new private path:

```sh
python3 scripts/ci_run_report.py --source SOURCE_SHA --event pull_request --pr PR_NUMBER --base BASE_SHA --run-id RUN_ID --live --save-snapshot /tmp/original-ci.json --summary /tmp/original-ci.md
```

With no fresh reads needed, inspect the same private snapshot:

```sh
python3 scripts/ci_run_report.py --source SOURCE_SHA --event pull_request --pr PR_NUMBER --base BASE_SHA --snapshot /tmp/original-ci.json --summary /tmp/offline-ci.md
```

Use compact summary or targeted job fields; avoid reading the whole JSON into agent context for a single failure. The older bwdev ci interface remains a compact run-level observation, not a substitute for the exact job reporter. Use observe-log and ci_read_metrics.py with actual original run/job/attempt, private logs and sanitized counters. Unavailable metrics stay unknown. Partial log counters are not all-run traffic, execution minutes are not billing or queue time, and modeled readiness is not an observed scheduler event.

## Box and CI continuation

Preserve exact admitted Operation/tracking identity. A read wait expiry is not cancellation or a guest timeout. Advance independent useful work; then choose a bounded server-side wait or supported batch read for already-known originals. Read terminal output with verified stream offsets; unavailable bytes remain explicit. Separate durable state, guest exit, output availability and native postcondition. A wrapper exit zero does not prove its subprocesses passed.

Resolve ambiguity by [exact-original recovery](../../../../docs/process/UNKNOWN_MANUAL_RECOVERY.md), never speculative replay. Do not cancel/rerun/merge/publish merely because a diagnostic suggests it. Preserve current required CI and release authority. Historical L007/L012 and [P4 CI witness](../../../../docs/development/BDH_P4_VERIFICATION.md) provide practical failure examples, not a universal polling interval or quota claim.

When an original failure or read overhead exposes a reusable improvement, retain the existing run/job/attempt and source association, not a new raw-log archive. If useful, link the actual sanitized observation in the existing PR. The [selected evidence projection](../../boxweave-bdh-optimization/references/evidence-and-candidates.md#selected-evidence-projection) can summarize an already saved exact-source CI report without rereading GitHub. No routine feedback record or automatic retry.
