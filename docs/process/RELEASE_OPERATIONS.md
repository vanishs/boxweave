# Release operations and migration

**Delivery status:** implementation under acceptance in [PR #220](https://github.com/vanishs/boxweave/pull/220). Production unified release is disabled. Offline fixture tests and real historical binary smoke are not live GitHub write authorization or full native acceptance.

## Operator entrypoint

After the migration acceptance below, use [v1 release orchestration](https://github.com/vanishs/boxweave/actions/workflows/v1-release-orchestration.yml), Run workflow, branch v1, and channel stable (default) or rc. Do not choose a routine version number or build/upload assets yourself. The workflow compares the prior stable and relevant RC catalog and reviewed semantic delta, proposes the numeric core/RC sequence, prepares an exact VERSION-only PR when required, and reserves original native-architecture candidates. Major transitions and unresolved behavior require review. See [versioning](VERSIONING.md).

The equivalent CLI invocation by an authorized repository operator, only after acceptance and migration, is:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable
```

For RC use channel=rc. An Agent may use a supported authenticated workflow-dispatch capability with the same inputs and explicit owner authorization; if unavailable, the owner can use the Actions UI or authenticated CLI. Do not ask for tokens in chat or store credentials in a Box. A dispatch receipt is not release success. Inspect the exact original Actions run, its job conclusions, and artifacts. After the initial full three-archive seal is durably bound, each native lane retrieves only the original complete package and reconstructs the same seal using independently read architecture producer metadata. A changed, missing or expired producer still blocks. The final acceptance and publication re-acquire all original architecture archives.

In the current implementation the additional-gate approval is bound to the exact acceptance digest and original run/attempt. This remains a separate trusted human review/configuration step, not fully unattended one-click release. Do not populate it from synthetic evidence or dispatch inputs. The current read-only capture can be used while the unified writer stages remain disabled; it is advisory, not a release request.

## Results and recovery

| State or observation | Operator action |
| --- | --- |
| CAPTURE_ONLY | Advisory audit only; no preparation or release authority. |
| NO_RELEASE | No distributable change established. Stop, no candidate or tag. |
| REVIEW / BLOCKED | Inspect the exact reason and original intent, source, inventory and behavioral review. Do not skip a reserved version or waive a failed gate. An explicit original preparation resume can recover the same blocked version PR after its latest exact quality-gate passes; original source, head and PR identity must still match. A blocked intent with possible external effects blocks competing admissions until reviewed reconciliation. Stale source or an unavailable original artifact still requires an explicit reviewed retirement/recovery mechanism; no automatic replacement is supported. |
| Version PR pending | Inspect original PR and exact required quality-gate. Resume the same preparation intent, never manually create a duplicate. |
| SOURCE_READY / original candidate unavailable | Reconcile original build claim. Missing, canceled or expired original artifacts block; do not rebuild under the old claim. |
| Accepted / awaiting approval | Review applicable additional gates and bind the original acceptance digest and exact run/attempt. |
| PUBLISHING | Reconcile original tag/draft/asset/visibility state before any further effect; never overwrite public assets. |
| PUBLISHED / metadata pending | Release is public; resume original publication reconciliation and metadata-only closeout, not a fresh build or publication. |
| PUBLISHED_METADATA_COMPLETE | Read recorded delivery artifact and exact public release/selector evidence. No physical installation or host certification implied. |

For a known original preparation intent, use the same channel and input resume=<intent ID>. For an accepted, publishing or published intent, use resume_publication=<intent ID>, leaving resume empty. For example, after migration:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable -f resume_publication="$INTENT_ID"
```

Inspect the original journal before selecting a resume route. Keep v1 unchanged while a new prepared candidate is being accepted and published. A successful public result can be read back after v1 advances; a failed metadata merge must not roll back publication. See [closeout](RELEASE_CLOSEOUT.md).

Retained output includes preparation plan/intent, original architecture and package artifact identities, candidate seal, native crosswalk and acceptance digest, publication receipt, and prepared-release-delivery JSON with tag, source, public URL, original artifact ID, acceptance run/attempt and digest, asset digests, recorded selector and metadata PR/merge state. The latter is a recorded delivery summary, not a fresh public check. Missing output is not PASS; consult original journal and actual remote readback.

## One-time migration checklist

These are owner-operated prerequisites, not instructions to activate an unverified workflow now.

1. Obtain a designated isolated repository and explicitly authorized repository-scoped GitHub App. Current transport guards bind the production repository identity; a reviewed isolated test configuration/adapter is required rather than spoofing production identity. Prove ordinary PR/check event attribution, required exact quality-gate, strict freshness, and normal merge with no protection bypass. Complete P0.2 and P2/P3/P4/P5/P6 live acceptance. Preserve the original evidence. Verify final exact PR HEAD CI before merging #220.
2. Provision the dedicated release-intent-journal branch with only journal.json, initial content {"format":1,"intents":{}} if no journal exists. Do not replace an existing journal. Restrict updates to the designated serialized writer, prevent deletion and force updates; retain Git history, monitor the bounded journal size, and review archival before the limit. Verify actual access and branch rules in the isolated environment. Never copy private tokens into the journal.
3. Configure protected environments boxweave-release-preparation, boxweave-release-publication and boxweave-release-closeout with only protected v1 access. App ID variable BOXWEAVE_RELEASE_APP_ID and private key secret BOXWEAVE_RELEASE_APP_PRIVATE_KEY; scope the installation to the repository. Preparation/closeout request Contents write, Pull requests write and Checks read; seal binding/publication request Contents write. Read-only producer jobs use Actions/Contents read, and Checks read where required. Verify App event behavior and permissions rather than granting admin, checks-write, protection bypass or a broad personal token. Preserve exact approval evidence via BOXWEAVE_RELEASE_APPROVAL_JSON in the protected publication environment. Configure reviewer controls as appropriate; separate environment approval prompts can still be necessary.
4. Reconcile existing #218/#219 via their normal protected PR review. Check the current public selector and actual stable asset identity. Keep historical v1.0.0 unchanged; do not republish or fabricate an automation receipt. Migrate their version-pinned entrypoint examples to the central [current stable record](../../CURRENT_STABLE_RELEASE.md) and verified selector, after those PRs merge. This migration remains pending until their actual merge and readback.
5. Drain all queued/running legacy release workflows (including old release-branch pushes and old revisions), reconcile their actual tags/drafts/releases and any active journal intent, and stop legacy dispatches and release-branch pushes. Only then select the new route and enable the verified stages. The normal PR CI must remain enabled. Do not use a real next version as the migration test.

## Exclusive release routes and rollback

| BOXWEAVE_RELEASE_ROUTE | Legacy publication | Unified write stages |
| --- | --- | --- |
| unset or legacy | Existing explicit legacy behavior | Disabled |
| unified | Disabled by new workflow guards | Only separately enabled and authorized stages |
| any other value (for example paused) | Disabled | Disabled |

The unified preparation, seal writer, publication and closeout require the unified route independently in their job/entrypoint guards. Stage variables BOXWEAVE_RELEASE_PREPARATION_ENABLED, BOXWEAVE_RELEASE_PUBLICATION_ENABLED and BOXWEAVE_RELEASE_CLOSEOUT_ENABLED must each explicitly equal true for their respective stage. Old Stable workflow and old RC publication job share the unified concurrency group, without serializing normal PR checks or the RC native producers. GitHub concurrency is not a FIFO queue; it can replace a pending run. Never assume a queued dispatch will execute, never start competing releases. Old workflow revisions and external/manual API writers are not retroactively controlled by new YAML guards.

Before switching modes, drain and reconcile original operations. To pause after migration use the paused route and disabled stage variables for future runs; already running jobs must be independently inspected and settled, since changing variables is not cancellation. Keep the original journal, reservations, artifacts, evidence and public releases. Restore unified mode only after reviewed recovery. Legacy mode is a compatibility route, not a recovery mechanism for an active unified intent; return to it only after all original effects are reconciled and owner-reviewed. Never downgrade a selector, force a ref, disable required checks, replace a published asset or replay a release to recover metadata. Do not delete old workflow files or historic evidence until live cutover is signed off.

## Current acceptance limits

Local end-to-end fixture tests and two offline rehearsals using actual historical Stable/RC binaries passed. No live App/journal provisioning, actual prepared hosted build/native crosswalk, isolated write fault injection or first production unified publication has been signed off. Additional gate review is not fully automated. The legacy paths remain necessary compatibility wrappers until those gates pass; the new route selector does not establish actual live GitHub exclusivity for older workflow revisions. The first next public release is a separate explicit authorization after the migration acceptance, not part of this PR.
