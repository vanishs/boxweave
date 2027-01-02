# Release operations and migration

**Historical baseline:** [PR #220](https://github.com/vanishs/boxweave/pull/220) has passed the live isolated stable publication and metadata recovery experiment. See the [final merge-readiness audit](../history/development/ONE_CLICK_RELEASE_AUTOMATION_PLAN.md#final-merge-readiness-audit--2026-12-04-utc). That historical lab acceptance did not itself authorize production. See [PR #225](https://github.com/vanishs/boxweave/pull/225) for the recovery-controller migration, separate hosted acceptance and original Stable recovery. Do not interpret local regression as hosted signoff.

## Distribution licensing

BoxWeave uses [Apache-2.0](../../LICENSE) for its own source. Third-party components retain their original terms. When distributing binaries, accompany the exact build with the project license and applicable dependency licenses, copyright notices and attribution; satisfy any applicable source-availability obligations. Identify actual compiled dependencies for the target architectures and build configuration, rather than assuming every module in go.mod is linked or has a single license. Preserve immutable previous release assets and their evidence.

Starting with v1.2.0, the published distribution includes a seventh asset, `LICENSES.txt`, with the project license, applicable upstream license/notice files, Go toolchain notices, and exact dependency source locations (including the MPL-covered dependency). The reviewed source bundle and per-architecture linked module inventory live in `release-licenses/`. Regenerate with `python3 scripts/release_licenses.py --regenerate` only after reviewing a dependency/license change; review the resulting diff, including source-availability terms. Native candidate builds compare the actual binary module identities and regenerate the notices against the pinned Go dependency graphs before admission. Packaging copies the exact reviewed source bytes; the manifest, checksums, immutable seal, upload inventory and independent public readback bind the new asset. Existing format-1 manifests and historical six-asset seals remain valid against their original source, but cannot be substituted for a new candidate. The original pre-license Stable v1.1.0 candidate must be retired through normal reviewed retirement, not modified or resumed as a licensed candidate.

## Operator entrypoint

Use the [v1 release orchestration](https://github.com/vanishs/boxweave/actions/workflows/v1-release-orchestration.yml), Run workflow, **branch v1**, and channel stable (default) or rc. The protected v1 checkout is always the controller; never dispatch a publication workflow from a topic ref. The version planner allocates the numeric core and RC sequence. Stable prepares an exact VERSION-only PR when required; new RC intents do not modify VERSION or open a version PR. Major transitions require a separate owner decision.

For a new RC, optionally set `rc_source` to a same-repository nonnumeric
branch name or a PR number (`283` or `#283`, an open PR targeting v1).
Empty selects v1. Leave `rc_expected_source` empty for ordinary use; the
controller automatically selects and pins the exact source. Optionally set
the exact 40-hex commit for an explicitly reviewed source. A branch or PR change before
admission fails the original evidence comparison; after admission the original
SHA stays pinned even if the branch moves. Stable and all recovery dispatches
must leave both RC source fields empty. Forks and non-v1 histories are not
supported.

Example authorized branch RC dispatch:

```sh
gh workflow run v1-release-orchestration.yml --ref v1 -f channel=rc -f 'rc_source=#271'
```

The issue bridge retains its existing v1-only command forms; select topic
sources through the workflow form or direct authorized dispatch.

New lightweight RC sequence: capture and reserve the exact source/version →
reuse compatible original amd64/arm64 CI binaries or build them → SQLite and
license smoke → package and bind the original immutable seal → distribution
review → publish and independently verify public bytes. There is no RC
VERSION PR, repeated full Go regression, N2/S2.5 Native acceptance, acceptance
crosswalk, or Stable metadata closeout. Ordinary PR checks remain unchanged.
The release controller never executes topic scripts with publication
credentials. A compatible ordinary architecture Artifact needs the same source,
embedded version, producer recipe, run/attempt and architecture; if unavailable
or mismatched, the reserved build compiles the allocated version instead.
A resumed release reuses its original bound package and never rebuilds the
reserved claim. If the allocated version is different from the tracked
VERSION-rc.1, ordinary binaries cannot match. The RC build may restore the
existing exact setup-go cache (Linux runner image, architecture, Go version
and candidate go.sum hash) with actions/cache/restore only. There are no
partial-key restores or RC cache saves. Missing or unavailable cache falls
back to normal compilation; the exact version/source, CGO, SQLite and license
checks still run. Potential exact Artifact hits skip this extra transfer.
Capture retains its existing cache isolation.

Leave both version decisions at `automatic` for routine planning. Observable MCP changes select Minor, other product/packaging inputs select Patch, and non-distributed changes alone select no release. The capture job reports exact Stable and active RC sources, catalog differences, product input paths and regular executable-bit changes. The version decision does not attest to behavioral compatibility or additional product gates. If a comparison needs review or you deliberately wish to override a resolved classification, inspect the original capture artifact and summary (use capture-only first for a resolved comparison), then start a **new** protected v1 dispatch with the same channel and source:

| Input | Meaning |
| --- | --- |
| `stable_review_decision` | Classification relative to the published Stable baseline: automatic, patch, minor, no-release, major-or-unknown. |
| `rc_review_decision` | Classification relative to the active previous RC; leave automatic when no separate comparison exists. |
| `stable_review_reason`, `rc_review_reason` | Concise reviewed rationale (evidence links allowed, no secrets) for each nonautomatic choice; leave the other reason empty. |
| `review_run_id`, `review_attempt` | Exact original automatic capture run and attempt, not a later reviewed run. |
| `review_capture_only` | Normally false. Set true with both decisions automatic and all other review/recovery inputs empty to obtain evidence without preparation or publication. Use this deliberate preflight before overriding an already resolved automatic comparison. |

For example, a release may be Minor compared with the last Stable and Patch compared with its previous RC. Select those two decisions independently; the controller generates the source-keyed review records. No hand-built JSON or copied hashes are required. An unresolved comparison left automatic remains unresolved if applicable. An absent or exact-source RC comparison cannot be explicitly reviewed. Major/unknown stops the proposal for owner escalation. VERSION, tag and reservation conflicts require reconciliation, not a behavioral override. The controller verifies the original run, successful capture job, artifact digest and bytes, exact source/channel and comparison identities; a capture-only override additionally requires the original writer job to have been skipped. The authenticated preparation independently recomputes the plan against current inventory, reservations and complete tree delta. Drift, expiry, contradictory choices or invalid provenance stop. Do not combine explicit review or capture-only with resume/retire/diagnose. Version review does not authorize publication. Historical review records remain readable; the manual workflow `review_json` entrypoint is removed.

The equivalent CLI invocation by an authorized repository operator is:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable
```

For RC use channel=rc. An Agent with an explicitly authorized release request may use a supported authenticated workflow dispatch capability, or the dedicated [release request issue #231](https://github.com/vanishs/boxweave/issues/231) when its connector can post as the repository owner but cannot dispatch directly. The bridge uses GitHub's short-lived repository Actions token (Actions write, Contents/Issues read), not the publication App key or a PAT. Only a fresh, unedited owner comment in that exact open issue, with the complete current protected v1 SHA, is eligible. Ordinary discussion, PR comments, other actors, edited comments and rerun attempts cannot dispatch. The bridge reads the authoritative comment and source, checks for duplicate original request runs and active Unified runs, then makes one fixed workflow dispatch. Unified validates the same requested source before any work. No new publication authority or bypass is supplied. Ordinary comments may create skipped Actions records, but do not allocate a runner for the bridge.

Exact command forms (replace SOURCE with the current 40-hex v1 SHA and INTENT with the original 64-hex intent ID; do not type the angle brackets):

- /boxweave-release rc SOURCE
- /boxweave-release stable SOURCE
- /boxweave-release diagnose SOURCE INTENT
- /boxweave-release resume SOURCE rc INTENT (or stable)
- /boxweave-release resume-publication SOURCE stable INTENT (or rc)

Use one request at a time. The bridge receipt identifies the original comment and downstream run when the API supplies it. If a reply is missing or uncertain, inspect that original bridge run and Unified run title (Unified release request #COMMENT_ID); never rerun a dispatch or post another command just because the response was lost. GitHub's queue and API observations do not provide an atomic reservation; the existing Unified serialization and durable intent journal remain authoritative. Version-review overrides and retirement still use their explicit reviewed manual inputs. A bridge diagnosis also observes both publication Environment policies and, where available, matches the historical native approval with the current button validator. This is read-only control evidence, not a new approval or full candidate acceptance. A dispatch receipt is not release success. The bridge's authenticated metadata GETs use the existing bounded read retry policy and emit sanitized invocation-local read metrics. Ordinary permission failures, missing or partial evidence and redirects stop; the fixed dispatch POST is never retried, including a truncated reply. Inspect the exact original Actions run, its job conclusions and artifacts. Do not ask for tokens in chat or store credentials in a Box. After the initial full three-archive seal is durably bound, each native lane retrieves only the original complete package and reconstructs the same seal using independently read architecture producer metadata. A changed, missing or expired producer still blocks. The final Stable acceptance, authorized publisher and original partial-publication recovery also reconstruct that exact already-bound seal from fresh original producer metadata and verified package bytes; no repeated architecture ZIP transfers. The initial seal must still verify both original architecture archives. The publisher independently re-observes all native producer receipts, the required exact Quality result, and approval/effect preconditions. Missing, changed or expired provenance blocks; no unbound artifact, native-test result or public-byte readback is substituted.

### Publication review

The production route uses the immutable publication review packet for every delivery. The old environment approval JSON and mode switch are retired. Existing historical receipts remain readable; they are not new publication authorization. An already-public historical release can be reconciled without creating new tag/release effects. Do not replace a partial legacy capsule.

For unattended full native publication set repository variable
`BOXWEAVE_RELEASE_AUTO_CORE=true` and remove Required reviewers from
`boxweave-release-publication` during an idle window after deployment.
Keep protected branches only and administrative bypass disabled.
The Environment must have an empty protection rule list. Existing reviewer
rules still require approval. Missing rules without explicit opt-in fail
closed. Keep the existing lightweight RC switch for distribution-only RCs.
Complete pending publications under their original policy first.

The workflow still requires release dispatch, a sealed candidate, exact
core acceptance and packet verification. Format 5 records the automatic
policy without a reviewer and marks additional gates unverified. Use
manual review when those checks are required. Restore the reviewer rule
and unset the variable to return to manual review.

For manual approval configure the existing `boxweave-release-publication` Environment with required individual user reviewers, protected branches only, and administrative bypass disabled. The single-owner repository may explicitly permit self-review. Stable and RC changes requiring additional product review use this Environment. Review the packet, actual applicable gate evidence, exact behavioral delta and limitations. Click **Approve and deploy** only if satisfied; Comment is optional (including empty). The actual GitHub approval record, reviewer ID, immutable packet/archive digest, acceptance identity and current Environment policy are bound automatically. No fixed text, URL copying or JSON is required. The approval records human responsibility for review, not a manufactured machine PASS for an unrun gate. Optional comment text is not copied into the new journal receipt; its original API record digest is retained.

For a new tag-only RC, the default publication route is the existing protected publication Environment with an explicit distribution-only review packet. After hosted acceptance, an owner may explicitly configure the repository variable `BOXWEAVE_RELEASE_LIGHTWEIGHT_RC_AUTOMATIC=true` to select the existing protected preparation Environment without a publication reviewer, provided its actual protection policy satisfies the independently checked automatic route. The exact seal, origin, current Environment configuration, and dispatch identity are still required; the automatic receipt records RC distribution only and does not attest Native lifecycle, full regression, additional product gates, or Stable qualification. A partial transaction retains its original authorization route. No new publication permission or Environment is created.

For historical RC intents using the original full-native contract, the narrow reviewed stable-to-candidate automatic applicability policy and all original required native/quality evidence remain in force. Stable always uses the reviewed full-native route; it cannot use either distribution-only policy.

Use a fresh protected dispatch at attempt 1 for publication and recovery because approval history is run-scoped. A resume of a recorded PUBLISHED result uses the read-only recorded receipt route and existing closeout authorization instead of another publication review. Start a new resume_publication dispatch after a lost response; preserve original candidate, seal, acceptance, capsule and route. Human-reviewed partial transactions need fresh human approval; an automatic RC needs the same independently recomputed eligibility. Historical native format-1 receipts remain valid, and are not rewritten. No new writes under an old legacy capsule. Do not guess another acceptance run if original evidence is unavailable. Public reconciliation never authorizes new tag or release effects.

GitHub reference: [deployment environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments), [reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments), [approval history API](https://docs.github.com/en/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run), [environment read API](https://docs.github.com/en/rest/deployments/environments#get-an-environment).

## Authenticated preconditions and public verification

Use the existing scoped publication App token for authoritative pre-effect metadata reads, including stable Latest checks when reserving the original publication, advancing the tag/draft/upload stages, and verifying the immediate visibility preconditions. The authenticated Latest must be a non-draft, non-prerelease release with a positive ID; changed or unavailable authenticated state blocks effects. Do not fall back to anonymous reads on credential failure. No PAT or new App permission is required.

After visibility, the first successful independent proof uses public Release metadata, all public asset bytes, the exact public Tag, and public Latest, with authenticated identity checks. Check authenticated Latest before downloading; independently verify public Tag and Latest once at the end. Exact authenticated digest and matching public asset ID avoid downloading the same bytes again through the authenticated endpoint; a missing digest requires an authenticated byte read. An authenticated observation alone is not a fresh public-visibility proof. Only the complete first public proof records PUBLISHED. A rate limit before that receipt is committed leaves the original PUBLISHING record for resume; no re-upload or replacement release. Before minting the publication App token, a same-runner anonymous core-quota preflight checks for capacity for the two final public REST metadata observations. The dedicated GitHub rate-limit endpoint does not consume primary quota (it can still encounter secondary limits). At most one explicit rate-limit wait of 600 seconds and one re-observation are allowed; the count is a hint, not a reserved quota or acceptance proof. A longer reported reset or Retry-After stops before minting the publication App token and records the required wait in the log, rather than occupying the serialized workflow for up to an hour. After the original invocation settles and capacity recovers, use the original intent's resume route. The preflight step is limited to 15 minutes; the protected writer step remains limited to 45 minutes. A confirmed later anonymous REST throttle has one aggregate invocation-local 600-second rate-limit sleep budget across all public metadata calls (including short waits); generic 403s and mutations are not retried. The existing recorded PUBLISHED resume route independently verifies the original receipt and current authenticated release identity during publication review, emits an empty publication environment and skips the entire publisher (including the quota preflight). It proceeds only to applicable metadata closeout, or finishes when complete. An unrecorded PUBLISHING result still requires independent first public proof; it cannot use this bypass. Shared quota can still change or remain unavailable, in which case use the original intent's documented resume route. All independent public metadata, bytes, tag and Latest assertions are retained. The exact public tag is read once via the fixed public Git remote with no inherited Git config or credentials, no redirects and bounded execution; an annotated, malformed, foreign or unavailable ref cannot prove the original direct commit. The authenticated direct tag observation and public Release, Latest and all asset bytes remain mandatory. In the seven-asset fixture, the first public proof uses two anonymous REST metadata reads, one public Git ref observation and all seven public asset downloads (no retry). This is the normal ref-observation route, not a fallback on throttling; the public REST limit still applies to Release and Latest. Once the receipt is recorded, metadata closeout uses authenticated direct Release ID, Tag, asset identities/digests and Latest, with authenticated download fallback for a missing digest. No further anonymous REST requests or repeat public asset downloads are necessary for that recorded-state operation. Explicit public diagnostics and public audits retain their independent public observation scope. These fixture counts are not hosted timing guarantees.

Authenticated byte checks reuse an invocation-local result only while the
fresh asset ID, name, state, size, SHA-256 digest and timestamps remain
unchanged. Missing digests and changed metadata require a fresh download.
Public verification always independently downloads and hashes every asset;
a new recovery invocation starts with no authenticated byte cache.

## Results and recovery

Preparation, publication and metadata closeout share a bounded post-effect
readback policy (1, 2, 4 and 8 second delays, only if a known observation is
pending). Normal visibility adds no delay. After an acknowledged branch/PR
creation, merge or journal ref update, retry only reads of the original
effect; an absent expected identity or exact known prior state may be pending.
A different identity, unexpected file contents, protected-head conflict or
authorization/read error is not retried by this policy. A timed-out
observation retains the original durable stage and reports the specific
readback reason. Inspect the original journal and use the appropriate fresh
resume route; do not repeat a remote mutation just because readback failed.


Use the run summary and exact original intent ID rather than treating every red job as a failed release. These statuses are operator guidance, not new journal states or authorization.

| Status | Operator action |
| --- | --- |
| CAPTURE_ONLY / VERSION_REVIEW_REQUIRED | Read the plan and original capture; select the applicable independent version decisions and reasons, or reconcile a nonbehavioral conflict. Capture-only preflight permits justified review of resolved comparisons without starting publication. |
| NO_RELEASE | Stop; no new candidate or tag is required. |
| PREPARATION_PENDING / ORIGINAL_RUN_ACTIVE | Inspect the original run, PR and check. A bounded preparation wait may finish the control job successfully without building or publishing; its state remains PR_READY or MERGE_PENDING. After the run settles, dispatch the same channel with the original intent in resume. Do not start competing work or infer publication from a green run. |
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

In the [release workflow](https://github.com/vanishs/boxweave/actions/workflows/v1-release-orchestration.yml), select v1 and the original channel. Use only one action input; the optional `supersede_acceptance` digest qualifies `resume`, not a separate route.

- `diagnose_intent`: read-only one-shot status and original run/artifact/public metadata, even while publication is paused. No App token, no approval, no tag/release/journal write. The job summary and JSON report distinguish recorded state from observation. A public lookup 404 does not establish draft/tag absence. Archive bytes, acceptance, additional-gate approval and later resume runs are not inferred.
- `resume`: original preparation/PR or not-yet-accepted candidate recovery. Inspect original claim before resuming; never use this to rebuild unavailable original bytes. Preparation polls for up to 30 minutes with a 30-second unchanged-state interval and a 45-minute job budget. The original intent and last observed required check/PR merge conditions are in the summary. Pending is not a failed check; BLOCKED, version review and actual read/write errors still require intervention. Use a fresh protected dispatch after the original run settles; no automatic redispatch or new intent. For a reserved format-1 candidate without a durable acceptance reference, the read-only native-plan job waits up to 15 minutes for the exact merge-commit quality-gate to finish, then verifies each eligible original receipt, schedules only missing or invalid lanes, and retains the full 30-lane/72-marker crosswalk. A still-running required check is pending, not a failed gate. A missing or invalid original census may require all lanes. Transport or authorization failures do not establish missing evidence. The protected acceptance-bind job records the exact report and producer before review. If that reference already exists, use resume_publication. Stable publication environment configuration is checked read-only before the native matrix when publication is enabled; this is not approval and final review still revalidates the actual configuration.
- `resume_publication`: use a fresh protected dispatch for the original intent. SOURCE_READY or PUBLISHING still requires the applicable exact review and original proof; recover original artifacts or reconstruct the exact failed/skipped crosswalk when supported, never rebuild. If PUBLISHING is already visible, finish independent public readback without repeating effects. If PUBLISHED, validate the recorded receipt against current authenticated identity and go directly to the existing protected metadata closeout environment if pending; no new publication review, build, Native acceptance, or publication effects. A completed recorded closeout is a no-op. Current authenticated identity disagreement is a conflict, not authority to repair the release.
- `supersede_acceptance`: only with `resume` and the exact SHA-256 of the currently bound acceptance report. Use only when its evidence is invalid before publication starts. The controller independently checks that the previous report is no longer valid, replays all 30 native lanes against the same candidate, appends a new reference and requires renewed review. Valid prior evidence, a stale digest, ambiguous transport, or an already-started publication cannot authorize supersession. Never rebuild the reserved candidate.
- New tag-only RC: use `resume` before the original seal is bound, or `resume_publication` for a sealed source, partial publication or public readback. Select channel rc and leave `rc_source` and `rc_expected_source` empty. The exact original distribution seal replaces the legacy Native crosswalk only for this explicit mode. If already visible, reconcile the original public bytes without downloading build Artifacts or repeating mutations. Missing original build bytes never authorize rebuilding the reserved claim. PUBLISHED atomically records RC_NO_STABLE_MUTATION; no Stable selector/metadata PR follows.
- `retire_intent`: separate reviewed pre-publication retirement, subject to the rules below.

For an original Stable candidate whose native acceptance has not yet been bound, the equivalent invocation after the compatible controller is protected and authorized is:

\`\`\`sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable -f resume="$INTENT_ID"
\`\`\`

For a bound original Stable acceptance, use:

```sh
gh workflow run v1-release-orchestration.yml --repo vanishs/boxweave --ref v1 -f channel=stable -f resume_publication="$INTENT_ID"
```

After preparation, the original build claim, checkout and seal pin the candidate; subsequent development must not substitute current v1 bytes. Build/package and native acceptance are read-only with respect to release effects and use the exact checkout and original CI provenance, not live-head equality. Before any publication effect, the current protected branch must contain the executing controller/candidate as an ancestor. Regular Go file additions/modifications under internal/ or cmd/boxweave/ and the explicitly reviewed Copilot triage files may advance independently. Changes to release controller inputs require a fresh protected resume with the existing reviewed compatibility delta and exact controller quality evidence. Unknown paths, VERSION or packaging changes, incompatible modes, deletes and unrelated ancestry still fail closed. Original approval, journal, Latest policy, tag and asset digests remain mandatory. A failed metadata merge does not roll back public visibility. See [closeout](RELEASE_CLOSEOUT.md).


Retained output includes preparation plan/intent, original architecture and package artifact identities, candidate seal, native crosswalk and acceptance digest, publication receipt, and prepared-release-delivery JSON with tag, source, public URL, original artifact ID, acceptance run/attempt and digest, asset digests, recorded selector and metadata PR/merge state. The latter is a recorded delivery summary, not a fresh public check. Missing output is not PASS; consult original journal and actual remote readback. For publication recovery the original successful crosswalk report archive is verified by its exact metadata, job, run, attempt and digest. All 30 original native producer identities, expiry and current required quality-gate are re-read. Format-1 retained reports reuse their embedded receipts after authenticating exact producer metadata; format-2 mixed-invocation reports retain each producer and independently reacquire the selected receipt bytes. The original bound seal and package remain independently verified; the bound index path avoids redundant architecture archive transfers only after their original seal verification. No cross-source, cross-candidate or expired proof reuse.

## Candidate compatibility across source revisions

The protected candidate build helper reads the pinned candidate commit's Go
declarations (state schema number, forward lineage, and active filesystem
layout) as Git data, not executable topic scripts. Capture and protected new
preparation reject unsupported declarations before reserving a release.
The native architecture build still checks exact version/commit, declared
build-info, actual fresh SQLite schema, core tables, empty operations,
CGO and licenses. An unsupported declaration shape or deliberate change to
the core database invariants requires review of the protected oracle;
neither mismatch nor missing evidence is a successful candidate.
A branch RC can therefore cross a schema or baseline increment without
first merging that increment into the release controller.

## Retire a stale pre-publication intent

A new proposed RC or Stable request can automatically retire one prior failed tag-only RC only when its original exact build run and attempt are completed with failure, the complete artifact inventory contains **none** of the reserved architecture/package artifacts, and there is no seal or publication. The protected preparation controller independently checks the settled original run, branch/PR, authenticated release/tag/ref absence, and current journal revision using the same retirement transaction; it then replans against the updated journal. The new protected dispatch authorizes this narrow automatic recovery. Partial or expired original artifacts, a sealed candidate, cancellations, changed attempts, ambiguous evidence, other active transactions or any publication effects are not automatically retired. Resume or explicitly retire them as appropriate; never rebuild an old claim.

For manual retirement, use the read-only diagnostics first. Drain competing work and settle the original version PR if any. Run Unified on v1 with the original channel, `retire_intent=<original intent ID>` and `retire_reason` (default `ORIGINAL_CANDIDATE_UNAVAILABLE`; alternatives `STALE_SOURCE` or explicitly reviewed `REVIEWED_ABANDONMENT`). Leave resume, resume_publication and diagnose_intent empty. No Environment variable JSON or hand-copied revision is needed. The fresh protected workflow binds the actual dispatch actor and current revision to a retained review, and the original retirement transaction independently verifies eligibility. The first two reasons require observed stale head or authoritative unavailable original candidate evidence; tag-only RC is deliberately pinned and cannot be retired for stale head alone. Do not select reviewed abandonment unless intentionally discarding an unpublished candidate. The existing protected Environment and App authorization remain mandatory.

The job only writes the terminal retirement journal event; it does not cancel jobs, close PRs, delete refs/assets or reset VERSION. Existing public or draft release, tag or legacy release branch, open original PR, ambiguous read or any PUBLISHING/PUBLISHED intent blocks retirement. If a release has started, reconcile its original publication instead. After a verified retirement, a fresh plan may reserve the same tag if the normal live inventory proves it unoccupied; the new plan binds all retired predecessors, producing a distinct intent, branch, claim and artifacts. All old records remain. Retired intents cannot be resumed as preparation/publication. An uncertain retirement reply is read back using the original review.

## Isolated version PR permission experiment

The owner designates a disposable repository distinct in both name and numeric ID from production, with an appropriate protected v1 branch, a fresh dedicated journal, equivalent required quality-gate and no bypass. The exact reviewed configuration file isolated-repository.json contains format=1, repository, repository_id, reviewed_by and purpose=ISOLATED_RELEASE_ACCEPTANCE. No credentials in the file. Run release_isolated_preflight.py --config isolated-repository.json using a scoped installation token in the approved fixture to inspect the repository and journal without writes. This does not prove the effective required checks or permission to merge.

Copy the maintained scripts and the [isolated workflow template](../../scripts/release_fixtures/isolated-release-preparation.yml.example) into only the designated fixture at .github/workflows/isolated-release-preparation.yml. Configure its isolated-release-preparation protected environment, BOXWEAVE_FIXTURE_APP_ID and BOXWEAVE_FIXTURE_APP_PRIVATE_KEY there, using a fixture-only installation. The experiment uses the same preparation controller, scoped REST adapter and journal to perform a normal VERSION-only PR with an isolated plan. Resume with the original intent ID. Inspect original App-attributed PR events, exact required check, normal merge and interrupted-run recovery; neither the template nor a recorded SOURCE_READY alone establishes those external proofs. The fixture adapter rejects a production name/ID, mismatched transport and cross-repository journal. This template covers isolated version preparation only. The separate owner-authorized lab harness later completed exact original candidate/native acceptance, actual isolated stable publication and metadata recovery in [CD 47274040145](https://github.com/vanishs/boxweave-release-lab/actions/runs/47274040145); it is not a production entrypoint or an installation source. Production release publication intentionally refuses isolated plans.

## One-time migration checklist

These are owner-operated prerequisites, not instructions to activate an unverified workflow now.

1. Obtain a designated isolated repository and explicitly authorized repository-scoped GitHub App. Use the explicit isolated preparation adapter and experiment below; production entrypoints remain fixed to production repository identity. Prove ordinary PR/check event attribution, required exact quality-gate, strict freshness, and normal merge with no protection bypass. The lab completed scoped P0.2 and P2/P3/P4/P5/P6 live acceptance; preserve original evidence, do not replay it. Verify final exact combined PR HEAD CI before merging #220.
2. Provision the dedicated release-intent-journal branch with only journal.json, initial content {"format":1,"intents":{}} if no journal exists. Do not replace an existing journal. Restrict updates to the designated serialized writer, prevent deletion and force updates; retain Git history, monitor the bounded journal size, and review archival before the limit. Verify actual access and branch rules in the isolated environment. Never copy private tokens into the journal.
3. Configure protected environments boxweave-release-preparation, boxweave-release-publication and boxweave-release-closeout with only protected v1 access. App ID variable BOXWEAVE_RELEASE_APP_ID and private key secret BOXWEAVE_RELEASE_APP_PRIVATE_KEY; scope the installation to the repository. Preparation/closeout request Contents write, Pull requests write and Checks read; seal binding/publication request Contents write. Read-only producer jobs use Actions/Contents read, and Checks read where required. Verify App event behavior and permissions rather than granting admin, checks-write, protection bypass or a broad personal token. An installation token may report permissions.push=false even when Contents write is granted. The protected writer checks the exact repository name and numeric ID, a single-repository installation inventory, and a successful content-addressed initial-journal blob POST with exact SHA before allowing journal/ref writes. This proof is scoped to the same in-memory token; it does not change refs or prove PR merge permission. The isolated read-only preflight checks installation scope without the blob POST. Use the immutable review packet and Environment policy described above; no approval JSON or mode variable. Keep Stable required reviewers configured unless using the explicit unattended policy, and preparation restricted to protected branches.
4. Completed historical reconciliation: #218 and #219 merged normally, production v1 selector read back as v1.0.0. The initial stable record and current guide links are reconciled in #220. Keep historical v1.0.0 unchanged; do not republish or fabricate an automation receipt. Recheck actual selector and stable identity before production cutover.
5. Drain all queued/running legacy release workflows (including old release-branch pushes and old revisions), reconcile their actual tags/drafts/releases and any active journal intent, and stop legacy dispatches and release-branch pushes. Only then select the new route and enable the verified stages. The normal PR CI must remain enabled. Do not use a real next version as the migration test.

## App credential lifecycle and request budget

The release App is an authorization identity, not a separate release service.
The protected workflow mints a new repository-scoped installation token inside
each writer job after Environment admission and checkout. Installation tokens
expire after one hour; all five writer steps are bounded to at most 45 minutes
(the publication job also has its separate pre-mint quota preflight),
and the longest Native jobs do not receive an App token. Keep default token
revocation at job exit, do not carry a token across jobs, and use a fresh
authorized original-intent resume if a credential becomes unavailable.

Use the App for journal writes, ordinary protected release-owned PR
creation/merge, and release effects plus their authoritative reads.
Use the read-only Actions token for capture, original job/artifact evidence
and review observation. Do not replace App-created PR events with
`GITHUB_TOKEN` writes merely to suppress CI; their ordinary required checks
and merge behavior are part of the acceptance contract. No new App permissions
or GraphQL client are needed. Multiple installation tokens do not establish
independent rate-limit buckets: budget installation reads as shared.
See [installation authentication](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation),
[REST limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
and [Actions token behavior](https://docs.github.com/en/actions/concepts/security/github_token).

For each journal observation, read the current ref live. If it names the last
fully fetched and replay-validated immutable commit, reuse that snapshot
within this adapter invocation. A new commit always needs independent
commit/tree/blob readback; ref failure does not authorize cached state.
Never seed the snapshot from proposed bytes or a write response. The
ten-observation fixture requires 13 GETs rather than 40 for unchanged
journal state, excluding all other publication/preparation reads. Maintain
per-job repository-scope and Contents-write preflight; those three requests
establish the authority of that particular credential and are not the main
read-cost bottleneck. Preserve normal expected-head merge and non-force CAS.

App management settings (installation selection, permissions, webhook
configuration and key rotation) remain owner-controlled. No additional webhook
or persistent App service is required by this workflow.

## Production App credential preflight

After the protected environments and journal are configured, dispatch [v1 production App preflight](../../.github/workflows/v1-production-app-preflight.yml) on protected v1 with all three writer switches explicitly false and route paused (or unset). It has no release inputs. Each environment mints the same repository-scoped permissions requested by its real stage. It verifies the exact production repository ID, protected head and journal structure, and the existing empty-journal blob by content address. The only Git data POST is the existing-blob Contents-write proof; no refs, journal records, PRs, tags, releases or assets are created or changed. Preparation/closeout also read the PR and check APIs. The three stage results must independently pass; a skipped job is not proof. Token issuance establishes the requested permission grant, not actual production PR creation/merge or release publication. Preserve the original run and distinguish this preflight from the isolated full acceptance and separate production release authorization.

## Unified-only publication and pause

| BOXWEAVE_RELEASE_ROUTE | Publication and metadata writes |
| --- | --- |
| unified | Only separately enabled and authorized Unified stages |
| paused, unset, legacy or any other value | Disabled; no fallback publisher |

The old RC branch-push and Stable manual publication jobs are retired. Their current workflow files retain read-only candidate/CI evidence production, not a release writer. Do not create release/v1.*-rc.* branches to publish. Old release artifacts, tags, records and historical source remain immutable. The former Stable workflow is explicitly a read-only candidate workflow; use Unified for both release channels.

Preparation, seal binding, publication and closeout independently require the unified route in job and entrypoint guards. Stage variables BOXWEAVE_RELEASE_PREPARATION_ENABLED, BOXWEAVE_RELEASE_PUBLICATION_ENABLED and BOXWEAVE_RELEASE_CLOSEOUT_ENABLED must each explicitly equal true for their stage. Keep BOXWEAVE_RELEASE_ROUTE=unified for normal operation. To pause future publication use paused and disable the writer stages; normal PR CI and read-only diagnosis remain available. Changing variables is not cancellation of already running jobs. GitHub concurrency is not a FIFO queue; it can replace a pending run. Inspect and reconcile original runs before submitting another release request. Older workflow revisions and external/manual API writers are not retroactively changed by current YAML. Preserve original journal, reservations, artifacts, evidence and public releases. Restore unified only after resolving original effects; there is no Legacy recovery route.

## Current acceptance limits

Local end-to-end fixture tests, two offline rehearsals using actual historical Stable/RC binaries, and the actual isolated stable first-release pipeline passed. The lab completed protected App preparation, original hosted build and native crosswalk (30 lanes / 72 markers), actual publication of the original six assets, public byte verification, protected selector/docs closeout and injected post-effect response-loss recovery. The later production v1.0.2 RC and Stable deliveries established the native App/journal/Environment path and exact public closeout; the newer optional-comment/automatic-RC policy still requires its own hosted acceptance. Neither establishes independent arm64 installed lifecycle or external/physical target qualification. Additional applicable gate review is per-candidate and not fully automated. Legacy publishing jobs are retired; the owner-comment bridge and updated control observation need hosted verification on the merged source. Actual empty-comment Stable delivery and automatic RC publication still require a genuine authorized candidate; do not bump a product version merely to test control plumbing. Older workflow revisions are not retroactively changed.

## Bounded release read efficiency

Required quality observations select the exact `quality-gate` name
with all attempts and the complete before/after suite census.
The check source, GitHub Actions App, newest result, pagination and
capped-suite fallback remain mandatory. This does not select an older
green check or bypass an unclean merge.

Before release identity is bound, tag creation still requires complete
authoritative matching-ref absence. Once the original release ID is
bound, use the live authenticated exact direct Tag ref; a missing or
invalid result is a conflict, not authorization to recreate a tag.
Each draft guard retains fresh Latest, exact release and Tag identity.
Final visibility still revalidates its inventory after byte checks.
Independent first public proof and original PUBLISHING/PUBLISHED
recovery are unchanged. See the [integrated review](../development/CI_CD_INTEGRATED_REVIEW_PLAN.md)
for the measured request fixture and current hosted limits.
