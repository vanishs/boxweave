# Release operations and migration

**Historical baseline:** [PR #220](https://github.com/vanishs/boxweave/pull/220) has passed the live isolated stable publication and metadata recovery experiment. See the [final merge-readiness audit](../development/ONE_CLICK_RELEASE_AUTOMATION_PLAN.md#final-merge-readiness-audit--2026-12-04-utc). That historical lab acceptance did not itself authorize production. See [PR #225](https://github.com/vanishs/boxweave/pull/225) for the recovery-controller migration, separate hosted acceptance and original Stable recovery. Do not interpret local regression as hosted signoff.

## Operator entrypoint

After the protected merge, production setup and explicit migration decision below, use [v1 release orchestration](https://github.com/vanishs/boxweave/actions/workflows/v1-release-orchestration.yml), Run workflow, branch v1, and channel stable (default) or rc. Do not choose a routine version number or build/upload assets yourself. The workflow compares the prior stable and relevant RC catalog and reviewed semantic delta, proposes the numeric core/RC sequence, prepares an exact VERSION-only PR when required, and reserves original native-architecture candidates. Major transitions and unresolved behavior require review. See [versioning](VERSIONING.md).

Leave the version review inputs at their automatic defaults for routine planning. The capture job reports the classification, exact stable/RC source, catalog changes and unresolved paths. If it reports an unresolved behavioral review, inspect the capture artifact and summary, then start a **new** protected v1 dispatch with the same channel and source, select `review_decision` (patch, minor, no-release, or major-or-unknown), enter `review_run_id` and `review_attempt` from that original automatic capture, and supply a concise `review_reason`. No hash copying or hand-built JSON is needed for this choice. Do not combine it with resume/retire/diagnose or the legacy review JSON. The controller verifies the original run, successful capture job and artifact bytes, exact source and current comparison; stale, expired or conflicting review stops. Reservation and VERSION conflicts require reconciliation, not a behavioral override. The legacy per-baseline `review_json` remains available for genuinely different reviewed semantics across baselines and compatibility during migration. Version review does not authorize publication.

The equivalent CLI invocation by an authorized repository operator, only after acceptance and migration, is:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable
```

For RC use channel=rc. An Agent may use a supported authenticated workflow-dispatch capability with the same inputs and explicit owner authorization; if unavailable, the owner can use the Actions UI or authenticated CLI. Do not ask for tokens in chat or store credentials in a Box. A dispatch receipt is not release success. Inspect the exact original Actions run, its job conclusions, and artifacts. After the initial full three-archive seal is durably bound, each native lane retrieves only the original complete package and reconstructs the same seal using independently read architecture producer metadata. A changed, missing or expired producer still blocks. The final acceptance and publication re-acquire all original architecture archives.

### Publication review

The existing exact report/preapproval JSON remains supported in legacy mode (the default) for active transactions. The original review artifacts deliberately do not authorize publication. Do not change or remove an existing approval while an original transaction needs it.

The native Environment route is opt-in after isolated hosted acceptance. Configure `boxweave-release-publication` with required **individual user reviewers**, deployment restricted to protected branches, and administrative bypass disabled. For an explicitly single-owner repository, GitHub permits self-review when Prevent self-review is off; leave it on when independent review is required. The controller checks the observed reviewer rule, user identity and self-review policy. Confirm bypass policy in Settings during hosted acceptance; the runtime API does not establish every administrative setting. Once reviewed and tested, set repository variable `BOXWEAVE_RELEASE_APPROVAL_MODE=native`. No additional workflow input or App write permission is needed. Legacy mode is selected by an unset/legacy variable; an unknown value blocks. A native failure never falls back to a saved JSON approval.

In native mode, the read-only publication review job follows successful core acceptance (or original publication resume), verifies the exact original crosswalk artifact, and retains an immutable packet containing source, controller, intent, plan, claim, seal, acceptance, run/attempt, coverage, compatibility and required additional-gate scope. Open the packet and review the actual evidence and limitations. In GitHub's Review deployments dialog select the publication environment, then enter a comment beginning:

> Reviewed applicable additional gates and limitations:

Follow that prefix with actual reviewed repository evidence URLs separated by spaces (run, PR, issue, exact commit or exact-source file). This is an explicit human attestation, not a machine-generated gate PASS. Reject if evidence is insufficient. No digest copying or JSON settings edit is needed. Click Approve and deploy only after the evidence and additional applicable gates are reviewed. The publisher checks the original successful packet job and artifact, run/attempt, current protected source, reviewer and unchanged environment policy, then independently rechecks exact original candidate and core evidence. The attestation and packet/archive identities are retained in the immutable publication capsule. The human remains responsible for the additional-gate review; URL syntax is checked, not a machine certification of each linked claim.

The native route requires a fresh workflow dispatch at attempt 1 because GitHub's approval-history API is run-scoped, not attempt-scoped. After a lost response, start a **new** resume_publication dispatch for the original intent, review the new packet, and approve again; the original capsule remains immutable and the new native authorization is appended to the original journal. A pre-existing legacy PUBLISHING capsule must continue under its original legacy approval. For older SOURCE_READY claims with native evidence produced in a different run/attempt than the build claim, use the exact legacy approval; do not guess another acceptance. Public reconciliation never authorizes new tag or release effects. Keep native mode disabled until the real protected reviewer positive/negative and isolated migration tests pass.

GitHub reference: [deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments), [reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments), [approval history API](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run), [environment read API](https://docs.github.com/en/rest/deployments/environments#get-an-environment).

## Results and recovery

Use the run summary and exact original intent ID rather than treating every red job as a failed release. These statuses are operator guidance, not new journal states or authorization.

| Status | Operator action |
| --- | --- |
| CAPTURE_ONLY / VERSION_REVIEW_REQUIRED | Read the plan and capture; select an explicit version decision only for a justified unresolved comparison. |
| NO_RELEASE | Stop; no new candidate or tag is required. |
| PREPARATION_PENDING / ORIGINAL_RUN_ACTIVE | Inspect the original run, PR and check. Do not start competing work. |
| ORIGINAL_INTENT_PENDING | Use the listed original intent and its recorded channel; diagnose before choosing a resume route. |
| SOURCE_PREPARED / ORIGINAL_CANDIDATE_RESERVED | Preserve original build claim; inspect its original run and seal. |
| ORIGINAL_ACCEPTANCE_RETAINED | Original successful crosswalk and unexpired report metadata observed; independently reverify bytes, acceptance and authorization before publishing. |
| AWAITING_ENVIRONMENT_REVIEW | Inspect exact review evidence in the pending Environment dialog; do not create another run while it is waiting. |
| AUTHORIZATION_REJECTED | Correct the exact original authorization, never substitute a different intent or fall back from failed native review. |
| RATE_LIMITED / READ_UNAVAILABLE | Inspect numeric limit headers and original evidence. Bounded reads may be retried; a generic 403 does not prove a rate limit. |
| VALIDATION_FAILED / CONFLICT | Inspect original state and evidence. Never waive a failed gate or adopt foreign tag/draft/asset. |
| EFFECT_UNCERTAIN | Read back original journal and remote effects before any further mutation; do not blindly replay a write. |
| ORIGINAL_ATTEMPT_DRIFT / ORIGINAL_ARTIFACT_NOT_OBSERVED / ORIGINAL_EVIDENCE_EXPIRED | Retain exact original claim. Review pre-publication retirement only if original evidence is authoritatively unavailable or source is incompatible. Never rebuild under the old claim; never retire after publication started. |
| PUBLICATION_RECONCILIATION_REQUIRED | Recover original PUBLISHING tag/draft/assets/visibility. Reconcile public bytes if already visible. |
| PUBLISHED_EXACT_READBACK / PUBLISHED_METADATA_PENDING | Public result verified or recorded; follow normal metadata closeout, not a new release. |
| PUBLIC_IDENTITY_CONFLICT / PUBLIC_TAG_UNVERIFIED / PUBLIC_READBACK_DISCREPANCY / PUBLIC_READBACK_UNAVAILABLE | Investigate exact public identity or read failure. Do not overwrite or republish. |
| PUBLISHED_METADATA_COMPLETE | Recorded delivery complete, not fresh host qualification. |
| RETIRED | Original pre-publication intent terminal; evidence retained. |

### Choose the original recovery route

In the [release workflow](https://github.com/vanishs/boxweave/actions/workflows/v1-release-orchestration.yml), select v1 and the original channel. Use only one action input.

- `diagnose_intent`: read-only one-shot status and original run/artifact/public metadata, even while publication is paused. No App token, no approval, no tag/release/journal write. The job summary and JSON report distinguish recorded state from observation. A public lookup 404 does not establish draft/tag absence. Archive bytes, acceptance, additional-gate approval and later resume runs are not inferred.
- `resume`: original preparation/PR or not-yet-accepted candidate recovery. Inspect original claim before resuming; never use this to rebuild unavailable original bytes.
- `resume_publication`: accepted SOURCE_READY, PUBLISHING or PUBLISHED intent. Use a new dispatch for native approval. Recover the same original candidate and report, reconcile existing effects, then metadata-only closeout. Do not rerun build jobs.
- `retire_intent`: separate reviewed pre-publication retirement, subject to the rules below.

For an accepted original Stable transaction, the equivalent invocation after the compatible controller is protected and authorized is:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable -f resume_publication="$INTENT_ID"
```

Keep v1 unchanged during normal candidate acceptance and publication. If the original source is no longer v1, only a verified compatible protected recovery controller may resume with the original immutable candidate data; product changes, incompatible modes or unrelated ancestry block. A failed metadata merge does not roll back public visibility. See [closeout](RELEASE_CLOSEOUT.md).


Retained output includes preparation plan/intent, original architecture and package artifact identities, candidate seal, native crosswalk and acceptance digest, publication receipt, and prepared-release-delivery JSON with tag, source, public URL, original artifact ID, acceptance run/attempt and digest, asset digests, recorded selector and metadata PR/merge state. The latter is a recorded delivery summary, not a fresh public check. Missing output is not PASS; consult original journal and actual remote readback. For publication recovery the original successful crosswalk report archive is verified by its exact metadata, job, run, attempt and digest. All 30 original native producer identities, expiry and current required quality-gate are re-read. Its embedded lane receipts can then be reused without downloading the same 30 ZIPs again. Both architecture archives and the package are still reverified. No cross-source, cross-candidate or expired proof reuse.

## Retire a stale pre-publication intent

Use the read-only diagnostics first. Only after draining competing work, confirming all original runs have settled, and normal closure or exact merge of the original version PR, configure the protected preparation environment variable BOXWEAVE_RELEASE_RETIREMENT_JSON with exactly intent_id, revision, reason, reviewed_by, evidence. The reason is STALE_SOURCE, ORIGINAL_CANDIDATE_UNAVAILABLE, or REVIEWED_ABANDONMENT. Evidence records the reviewed rationale (not secrets). The first two reasons require observed stale head or authoritative unavailable original candidate evidence. Use retire_intent=<original intent ID> with resume, resume_publication and diagnose_intent empty. This requires the unified preparation route and the normal protected environment.

The job only writes the terminal retirement journal event; it does not cancel jobs, close PRs, delete refs/assets or reset VERSION. Existing public or draft release, tag or legacy release branch, open original PR, ambiguous read or any PUBLISHING/PUBLISHED intent blocks retirement. If a release has started, reconcile its original publication instead. After a verified retirement, a fresh plan may reserve the same tag if the normal live inventory proves it unoccupied; the new plan binds all retired predecessors, producing a distinct intent, branch, claim and artifacts. All old records remain. Retired intents cannot be resumed as preparation/publication. An uncertain retirement reply is read back using the original review.

## Isolated version PR permission experiment

The owner designates a disposable repository distinct in both name and numeric ID from production, with an appropriate protected v1 branch, a fresh dedicated journal, equivalent required quality-gate and no bypass. The exact reviewed configuration file isolated-repository.json contains format=1, repository, repository_id, reviewed_by and purpose=ISOLATED_RELEASE_ACCEPTANCE. No credentials in the file. Run release_isolated_preflight.py --config isolated-repository.json using a scoped installation token in the approved fixture to inspect the repository and journal without writes. This does not prove the effective required checks or permission to merge.

Copy the maintained scripts and the [isolated workflow template](../../scripts/release_fixtures/isolated-release-preparation.yml.example) into only the designated fixture at .github/workflows/isolated-release-preparation.yml. Configure its isolated-release-preparation protected environment, BOXWEAVE_FIXTURE_APP_ID and BOXWEAVE_FIXTURE_APP_PRIVATE_KEY there, using a fixture-only installation. The experiment uses the same preparation controller, scoped REST adapter and journal to perform a normal VERSION-only PR with an isolated plan. Resume with the original intent ID. Inspect original App-attributed PR events, exact required check, normal merge and interrupted-run recovery; neither the template nor a recorded SOURCE_READY alone establishes those external proofs. The fixture adapter rejects a production name/ID, mismatched transport and cross-repository journal. This template covers isolated version preparation only. The separate owner-authorized lab harness later completed exact original candidate/native acceptance, actual isolated stable publication and metadata recovery in [CD 47274040145](https://github.com/vanishs/boxweave-release-lab/actions/runs/47274040145); it is not a production entrypoint or an installation source. Production release publication intentionally refuses isolated plans.

## One-time migration checklist

These are owner-operated prerequisites, not instructions to activate an unverified workflow now.

1. Obtain a designated isolated repository and explicitly authorized repository-scoped GitHub App. Use the explicit isolated preparation adapter and experiment below; production entrypoints remain fixed to production repository identity. Prove ordinary PR/check event attribution, required exact quality-gate, strict freshness, and normal merge with no protection bypass. The lab completed scoped P0.2 and P2/P3/P4/P5/P6 live acceptance; preserve original evidence, do not replay it. Verify final exact combined PR HEAD CI before merging #220.
2. Provision the dedicated release-intent-journal branch with only journal.json, initial content {"format":1,"intents":{}} if no journal exists. Do not replace an existing journal. Restrict updates to the designated serialized writer, prevent deletion and force updates; retain Git history, monitor the bounded journal size, and review archival before the limit. Verify actual access and branch rules in the isolated environment. Never copy private tokens into the journal.
3. Configure protected environments boxweave-release-preparation, boxweave-release-publication and boxweave-release-closeout with only protected v1 access. App ID variable BOXWEAVE_RELEASE_APP_ID and private key secret BOXWEAVE_RELEASE_APP_PRIVATE_KEY; scope the installation to the repository. Preparation/closeout request Contents write, Pull requests write and Checks read; seal binding/publication request Contents write. Read-only producer jobs use Actions/Contents read, and Checks read where required. Verify App event behavior and permissions rather than granting admin, checks-write, protection bypass or a broad personal token. An installation token may report permissions.push=false even when Contents write is granted. The protected writer checks the exact repository name and numeric ID, a single-repository installation inventory, and a successful content-addressed initial-journal blob POST with exact SHA before allowing journal/ref writes. This proof is scoped to the same in-memory token; it does not change refs or prove PR merge permission. The isolated read-only preflight checks installation scope without the blob POST. Preserve exact approval evidence via BOXWEAVE_RELEASE_APPROVAL_JSON in the protected publication environment. Configure reviewer controls as appropriate; separate environment approval prompts can still be necessary.
4. Completed historical reconciliation: #218 and #219 merged normally, production v1 selector read back as v1.0.0. The initial stable record and current guide links are reconciled in #220. Keep historical v1.0.0 unchanged; do not republish or fabricate an automation receipt. Recheck actual selector and stable identity before production cutover.
5. Drain all queued/running legacy release workflows (including old release-branch pushes and old revisions), reconcile their actual tags/drafts/releases and any active journal intent, and stop legacy dispatches and release-branch pushes. Only then select the new route and enable the verified stages. The normal PR CI must remain enabled. Do not use a real next version as the migration test.

## Production App credential preflight

After the protected environments and journal are configured, dispatch [v1 production App preflight](../../.github/workflows/v1-production-app-preflight.yml) on protected v1 with all three writer switches explicitly false and route legacy or paused (or unset). It has no release inputs. Each environment mints the same repository-scoped permissions requested by its real stage. It verifies the exact production repository ID, protected head and journal structure, and the existing empty-journal blob by content address. The only Git data POST is the existing-blob Contents-write proof; no refs, journal records, PRs, tags, releases or assets are created or changed. Preparation/closeout also read the PR and check APIs. The three stage results must independently pass; a skipped job is not proof. Token issuance establishes the requested permission grant, not actual production PR creation/merge or release publication. Preserve the original run and distinguish this preflight from the isolated full acceptance and separate production release authorization.

## Exclusive release routes and rollback

| BOXWEAVE_RELEASE_ROUTE | Legacy publication | Unified write stages |
| --- | --- | --- |
| unset or legacy | Existing explicit legacy behavior | Disabled |
| unified | Disabled by new workflow guards | Only separately enabled and authorized stages |
| any other value (for example paused) | Disabled | Disabled |

The unified preparation, seal writer, publication and closeout require the unified route independently in their job/entrypoint guards. Stage variables BOXWEAVE_RELEASE_PREPARATION_ENABLED, BOXWEAVE_RELEASE_PUBLICATION_ENABLED and BOXWEAVE_RELEASE_CLOSEOUT_ENABLED must each explicitly equal true for their respective stage. Old Stable workflow and old RC publication job share the unified concurrency group, without serializing normal PR checks or the RC native producers. GitHub concurrency is not a FIFO queue; it can replace a pending run. Never assume a queued dispatch will execute, never start competing releases. Old workflow revisions and external/manual API writers are not retroactively controlled by new YAML guards.

Before switching modes, drain and reconcile original operations. To pause after migration use the paused route and disabled stage variables for future runs; already running jobs must be independently inspected and settled, since changing variables is not cancellation. Keep the original journal, reservations, artifacts, evidence and public releases. Restore unified mode only after reviewed recovery. Legacy mode is a compatibility route, not a recovery mechanism for an active unified intent; return to it only after all original effects are reconciled and owner-reviewed. Never downgrade a selector, force a ref, disable required checks, replace a published asset or replay a release to recover metadata. Do not delete old workflow files or historic evidence until live cutover is signed off.

## Current acceptance limits

Local end-to-end fixture tests, two offline rehearsals using actual historical Stable/RC binaries, and the actual isolated stable first-release pipeline passed. The lab completed protected App preparation, original hosted build and native crosswalk (30 lanes / 72 markers), actual publication of the original six assets, public byte verification, protected selector/docs closeout and injected post-effect response-loss recovery. This does not establish live production App/journal/environment configuration, live RC publication, production baseline-delta release, independent arm64 installed lifecycle or external/physical target qualification. Additional applicable gate review is per-candidate and not fully automated. The legacy paths remain compatibility wrappers until the owner-approved production cutover; route guards do not control already-running older workflow revisions. The first next production release requires separate explicit authorization.
