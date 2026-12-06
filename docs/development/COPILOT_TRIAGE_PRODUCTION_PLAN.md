# Copilot Triage production stewardship integration

Status: P0–P4.5 exact-head development gates passed; P5 candidate implementation under validation. Production activation is pending owner review and live evidence.
Source baseline: `84fa632b91f1fda6ae35f03de5ed816d3f4bce21` (v1 after #238).
Review baseline: `42f118673a5e4b4a43ef5c6adb5939f7477919c8` (four P0 implementation changes).
Runtime: pinned [Copilot Triage v0.20.1](https://github.com/crmne/copilot-triage/tree/da40025ec5ef48aecd6080893734b526a24e8850), native Auto CLI 1.0.115; retain the two accepted prompt fixes.
This revision supersedes the previous execution order, not the accepted
historical evidence below. Keep the PR draft until acceptance.

## Goal and boundaries

Deliver production Issue/PR maintenance, safe responses and closures, GitHub
Projects, stable-release settlement, deterministic daily maintenance and backlog,
CI anomaly visibility, operational reports and pinned runtime update checks.
Reuse CT rather than implement a new agent engine. Exclude vanishs-authored
reports (including comments by others) and disallowed automated actors before
inference or report/board mutations; repository-level CI monitoring is separate
from report authorship. Preserve the native Auto free allowance and no paid
fallback/review token. No arbitrary daily credit cap or automatic merge,
version change, code repair or release publication. Do not weaken GitHub
security defaults, protection rules, or release approvals. Do not alter
billing, Discussions settings or create a project/token without owner action.

## Reassessment — avoid cross-phase rework

The following findings are from the exact pinned CT source and the reviewed
BoxWeave workflow, not assumptions about future upstream versions.

| Finding | Consequence and design decision |
| --- | --- |
| Five original PR target runs ended in startup_failure, before jobs. GitHub's [PR target policy](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target#default-policy-for-pull_request_target) is a likely cause, not proven for this repository. v1 is confirmed default branch; repo is public; Discussions disabled. | Retain API-based trusted scheduled discovery and manual preview. Do not spend time obtaining an unavailable annotation if the safe replacement can be accepted independently. No privileged fork checkout or contributor artifact consumption. |
| [assessment.rb](https://github.com/crmne/copilot-triage/blob/da40025ec5ef48aecd6080893734b526a24e8850/lib/assessment.rb) already handles evidence validation, report re-read, labels, replies, duplicate/resolved/fixed closure, conversation observation, metrics and board follow-through. It creates missing labels before assessment and saves conversation state only after publication; its publisher makes several separate mutations. | Reuse those policy and validation paths; implement a single publication/recovery boundary rather than separate Issue and PR publishers. No blind flip from dry-run to write. Bootstrap labels independently and test interruption between writes. |
| Current BoxWeave receipt hashes the entire prepared item, including bot comments, labels and volatile fields, and does not distinguish preview, publication or release context. Upstream's report fingerprint ignores bot replies but is not sufficient for all PR/release inputs. | Define one versioned semantic revision and operation identity before enabling writes. Include PR head/review facts and release ID where relevant. A preview must not block production, a bot's own write must not cause a new assessment, and a new stable release must be able to revisit an unchanged report. Explicit reassessment has its own guarded identity. |
| Current reservation witness blocks failures as well as successes; a successful step is not evidence of publication. Artifact retention, deletion and visibility are finite. Upstream conversation cache is recoverable but not an authoritative transaction ledger. | Separate attempt, decision and side-effect witnesses. Restore minimal validated conversation state once; reconcile live GitHub effects. No permanent exactly-once claim. Never put tokens, raw reports or sensitive decision data into public artifacts. |
| Upstream [board_sweep.rb](https://github.com/crmne/copilot-triage/blob/da40025ec5ef48aecd6080893734b526a24e8850/lib/board_sweep.rb) already has placement, archive, human review requests, PR review dispatch and a default-branch failure draft-card lifecycle. Its open query has authors but closed-card sweep does not; its dispatch expects a different input contract. | Reuse board rules and CI watcher in P3/P4, with shared filtering on every open/closed path, no paid reviews or direct untrusted dispatch, and correct unknown/pending handling. Do not build a separate CI issue generator. |
| Upstream [released_fixes.rb](https://github.com/crmne/copilot-triage/blob/da40025ec5ef48aecd6080893734b526a24e8850/lib/released_fixes.rb) already discovers candidates from merged PRs/notes. It truncates to ten candidates and treats a footer-like comment as settlement without checking the author in settled?. | Reuse discovery but filter before any batch truncation, verify genuine bot provenance, progress past skipped/silent candidates, bind to the verified release identity and common work receipt. The upstream batch bound is not an account-credit budget. |
| Actual v1 release orchestration mints a scoped release App token and emits a verified publication receipt; it is not simply a GITHUB_TOKEN release. GITHUB_TOKEN-generated release events may not start downstream runs ([official token behavior](https://docs.github.com/en/actions/concepts/security/github_token)). | Use verified stable publication identity plus scheduled reconciliation, rather than inserting an AI-dependent step into the protected release transaction or assuming every release event arrives. Keep CT failure independent of release success. |
| [Actions concurrency](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency) can replace pending jobs by default; [cache policy](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idcache-mode) warns against opting low-trust events into write access. | Serialize each canonical target across all sources; use a tested queue mode where useful plus reconciliation of missed/coalesced events. Do not depend on delivery order, shared mutable low-trust caches, or an untrusted dispatch payload. |

## Revised execution order and checkpoints

The order is P0 shared foundation -> P1 common production assessment and
publication -> P2 PR-specific adaptation -> P3 board and CI watcher ->
P4 shared maintenance and release reconciliation -> P5 final acceptance.
P3 credential preparation and P4 read-only source investigation can proceed
independently; avoid implementing against a moving P0 contract. Build each
coherent checkpoint in a batch, with credential-free targeted tests first,
then applicable hosted checks. This does not require a full new native
acceptance suite for every CT-only change.

### P0 — Finish the shared foundation (one coherent change batch)

Already accepted evidence: first three exact-head CT and quality gates passed;
fourth CT gate [47631402440](https://github.com/vanishs/boxweave/actions/runs/47631402440)
passed 31 Python tests, Ruby syntax/retry regression and the hosted synthetic
receipt upload/visibility/provenance rejection. At reassessment the fourth
[quality gate 47631402439](https://github.com/vanishs/boxweave/actions/runs/47631402439)
was still in progress. Reuse these results for unchanged paths. The real
transport probe is not a trusted positive external report.

1. **P0.1 — Freeze shared contracts.** Define a validated target, ingress
   context, mode (preview/apply), semantic revision, work identity and
   operation-specific effect identity. Avoid hashing bot replies, generated
   labels, transient mergeability or CI churn into the ordinary inference key.
   Include meaningful human report/comment changes, PR head/review changes,
   reopen generation and verified release context as appropriate. Define a
   no-model path for routine CI/board facts. Decide the migration/version
   boundary for current receipt names; avoid suppressing a new production
   attempt because of a prior preview. Keep the existing read-only path until
   its replacement passes. Document what constitutes a genuinely new task.
2. **P0.2 — Complete attempt recovery and error handling.** Reuse the verified
   Artifact reservation mechanism where appropriate, with bounded retention
   explicitly acknowledged. Define original-run lookup, reserved/started/
   completed/skipped/unknown outcome classification, and a maintainer-reviewed
   recovery path for a missing result; never delete or retry an ambiguous
   effect blindly. Confirm stable target concurrency across modes and event
   sources. Do not store raw report data in public artifacts. Separate shared
   state persistence from live publication reconciliation (implemented P1).
   Include metrics contract here, so P5 does not require changing every caller.
3. **P0.3 — Test quota/failure behavior without spending the allowance.**
   Preserve one native Auto invocation per eligible attempt, existing session
   bound, no fallback, and pause. Use deterministic fake CLI/process failures
   for explicit quota denial, temporary rate limit, auth/provider failure,
   no-decision, timeout and canceled run. Stop the scheduled batch on failure;
   distinguish unknown failure from confirmed account-wide quota exhaustion.
   Use provider-defined allowance, no daily cap or speculative billing API.
   Verify billing settings through the owner only; do not intentionally exhaust
   real credits. Defer optional account-wide quota automation unless a supported
   signal proves valuable. Record that manual/other event runs are independent.
4. **P0.4 — Foundation checkpoint.** Run focused contract tests and necessary
   hosted transport checks. Validate pause, excluded actors, stale target,
   replay/expiry, malformed receipt and recovery paths in fixtures. Capture
   exact-head results, known limits and migration notes. Close P0 development
   only when these deterministic checks pass. No production-readiness claim:
   external/fork event, live quota denial and trusted production persistence
   remain explicit rollout evidence gaps rather than indefinite blockers on
   P1 implementation.

### P1 — Shared production assessment/publication, then Issue behavior

1. **P1.1 — Common runtime adapter.** Use the pinned Ruby engine's preparation,
   validation, evidence verification, structured decision and publisher
   contracts; inspect the minimum hooks needed for publication and recovery.
   Keep read-only preview and reviewed opt-in apply modes, minimal GitHub
   permissions, pre-effect target/policy revalidation and a single shared
   author guard. Preserve prompt fixes. Reuse upstream test fixtures.
2. **P1.2 — Durable conversation and effect reconciliation.** Reuse upstream
   ConversationState/history recovery, with a documented trusted persistence
   approach (minimal metadata, bounded history, no low-trust cache write
   override). Apply labels as desired state, record/verify genuine bot reply
   identity and closure state; distinguish an ambiguous comment creation
   from absent effect. Re-read evidence before closure, preserve prior
   human decisions and recover partial writes without re-inference or
   duplicate public replies where evidence supports recovery. If safe
   replay cannot be established, stop for review. Ensure silent decisions
   and mute/unmute persist. Use the same implementation for PRs and release.
3. **P1.3 — Enable Issue policy together.** Labels, evidence-backed reply,
   essential diagnostic question, duplicate/confirmed fixed/reporter-resolved
   closure, selective follow-up and explicit command semantics. Pre-create
   configured labels deterministically, not as a side effect of an invalid
   model decision. Leave uncertain, reopened, maintainer-involved or
   unsupported out-of-scope decisions for sign-off. Do not relax exclusions.
4. **P1.4 — Combined lab acceptance.** Use the existing release-lab repository
   and accepted 37 offline / 9 live fixture evidence for unchanged engine
   paths. Add one integrated publisher/replay suite (fake GitHub mutation
   failures, stale evidence, duplicate delivery, bot comment loop,
   partial label/reply/close, injection, mute and restart); where appropriate
   a small isolated real GitHub write probe. Test external identities in
   fixtures, not by bypassing real production author exclusion. Run the
   shared read-only and apply paths on the exact candidate, with a small
   live Auto smoke only for changed model integration.
5. **P1.5 — Discussion readiness.** Share the Issue adapter and tests for
   eligible Discussion responses. Current repository disables Discussions.
   Do not enable the setting or move-to-Issue automatically. Assess the
   upstream recursive moved-issue assessment and duplicate create risks;
   defer actual move until common effect/author gating is proven and owner
   enables the feature. Document the conditional activation.

### P2 — PR-specific behavior (no second publication engine)

1. Reuse P0 discovery, target gate and P1 assessment/publisher. Verify actual
   open/ready external PRs, changed head/review, close/reopen and retarget
   cases. Do not infer on every push or routine check transition unnecessarily.
   Define when a new head or substantive review warrants assessment.
2. Use CT's existing diff evidence, contribution policy, scope, dependencies,
   overlap, conflicts, CI/mergeability and review findings. No paid Copilot
   Code Review or code execution from a contributor. CT triage is not a full
   independent code-review substitute. Keep PR closure in suggest mode
   except a separately accepted narrow policy; human merge stays mandatory.
3. Extend the shared fixture/lab suite with PR differences (including fork
   event/metadata isolation and changed revision) and use the same receipts.
   Preserve actual external positive-path acceptance for rollout if unavailable.

### P3 — Projects and CI watcher together

1. In parallel with P0/P1, prepare board URL/credential setup instructions
   from upstream README (classic project-scoped token for user-owned board
   per the pinned version). Owner creates/selects the project and securely
   configures TRIAGE_PROJECT_TOKEN; do not request the token in chat.
   Missing project configuration skips this independent lane.
2. Reuse ProjectBoard, BoardRules and BoardSweep for six columns, priority,
   next step, deterministic transitions, human review requests where
   explicitly supported, and archive. Filter both open and closed reports
   before mutation. Keep manual placements and excluded reports intact.
   Adapt any judgement dispatch to the common target path or disable it;
   disable paid review refresh. Test dry-run does not make writes.
3. Reuse default-branch watcher to create/refresh a single CI maintenance
   draft card, not a new public issue per failure. Confirm current v1 SHA
   and actual relevant check state; pending/unknown is not recovered and
   an unrelated optional failure is not necessarily a broken required gate.
   Archive only after confirmed recovery. CI repository health is independent
   of report authorship. Test board creation/update/archival/replay and
   credential absence without redundant inference.

### P4 — One maintenance coordinator: release, daily sweep and backlog

1. Define common deterministic inventory/candidate adapters for initial and
   follow-up reports, backlog, PR reconciliation, stable release settlement,
   and P3 board sweep. Reuse P0 target/revision/receipt contract and P1
   publisher. One scheduled coordinator; manual scan stays read-only,
   controlled backfill is separately selected. Skip no-op or excluded work
   before model setup; handle pagination, queue replacement, progress and
   repeated failures without starvation or arbitrary daily credit caps.
2. Reuse upstream ReleasedFixes with author exclusion and trustworthy bot
   reply evidence, numeric release identity and deterministic candidate
   progress. Consume only verified published stable releases; no RC, draft,
   unverified build, guessed release or stale metadata. Use publication
   receipt/readback and a nonblocking reconciliation path from the actual
   App-token release architecture. Do not grant CT publication credentials
   or add CT to protected release prerequisites. Test duplicate/missed
   release event, no candidates, excluded candidates, prior silent decision,
   and stable-ID replay with existing receipts.
3. Integrate P3 deterministic board/CI upkeep into the daily coordinator;
   no duplicate scheduler or separate model-powered CI monitor. When the
   board is unavailable, ordinary eligible assessment remains independent.
   Test no-AI empty scan, interrupted backlog/release, progress, bounded
   scheduling and deterministic recovery. Do not emit maintenance spam.

### P5 — Consolidated acceptance, operations and merge readiness

1. Reuse the P0 metrics/outcome contract and actual run evidence for a compact
   summary: discovered/excluded/deduplicated/attempted/published/failed,
   reasons, provider usage where actually returned, and unavailable values.
   Tokens and model turns are not billed credits. Avoid a separate dashboard,
   state service or duplicate daily job unless later justified.
2. Add pinned CT/CLI upgrade check and regression procedure; review upstream
   source/schema changes and prompt compatibility before a proposed update.
   Do not automatically roll production to latest or re-run live tests daily.
3. Consolidate shared offline and hosted/lab regression results by exact
   commit, rather than run each phase's full suite again. Validate security
   policy, no paid fallback, write boundaries, pause/rollback, missing
   credentials, concurrency and all event/operation adapters. Run applicable
   final quality gates. Reuse evidence only when changed paths/contracts
   cannot invalidate it; do not waive required checks.
4. Update actual operating docs and policy examples, including staged
   activation, configuration/credentials, manual recovery and limitations.
   Keep PR draft until required evidence is reviewed. Distinguish development
   acceptance from production activation; live external/fork event and
   persistent production receipt, board credential, enabled Discussion
   feature if desired, and real provider quota denial remain explicit
   conditions/observations. Do not manufacture external contributors or
   burn credits to prove exhaustion. No automatic merge/publication.

## Efficiency and acceptance strategy

- One shared adapter, work identity, state model, publisher, telemetry format
  and regression fixture suite. Do not implement isolated mechanisms for
  Issue, PR, board, release and backfill. Deterministic paths remain
  independent of AI and the board credential wherever possible.
- Inspect pinned upstream source/tests first; adapt narrowly and retain
  upstream safety validation. Avoid repeated model calls merely to test
  transport or classification. Test transport with synthetic receipts and
  mutations with controlled fixtures, then use a small meaningful live
  witness for the changed integration. Do not claim a real event or billing
  result from fixtures.
- Batch related source, tests and docs on the topic branch; run focused
  offline tests as available before pushing. Reuse previous full CI for
  unchanged contracts, inspect new exact-head jobs, and avoid unnecessary
  standalone documentation commits during implementation. Required
  repository checks remain authoritative. During CI waits, prepare the
  independent board configuration, release read-only adapters and fixture
  coverage; do not sign off pending work or build on an unresolved effect.
- Keep a clear distinction between proof of infrastructure, proof of a
  valid decision and proof of an actual external effect. Test fault
  recovery without forcing real provider exhaustion. Any further change
  to write authority or owner exclusions requires explicit reviewed scope.

## P0 final implementation and acceptance candidate

The previous fourth Quality Gate [47631402439](https://github.com/vanishs/boxweave/actions/runs/47631402439)
passed, as did its 31-test CT gate and hosted transport test. This coherent
change implements P0.1–P0.3; P0.4 exact-head validation is pending.

- Work identity schema 2 binds a validated target, latest eligible human
  contribution, stable report content, reopen event identity (queried from
  pinned engine), discussion thread, PR head and substantive current-head
  reviews. Bot/owner comments, explicit command comments, labels and volatile
  CI/mergeability do not change ordinary work. The bounded comment window
  refuses unknown prior human history. Earlier edited comments that are not
  the latest eligible contribution are not automatically detected; explicit
  reassessment remains available. Reassessment binds the trusted event
  comment ID. Preview/apply/release contexts and individual effect identities
  are separate. Only preview is wired; future apply/release contexts must
  receive verified authority from P1/P4. Routine board/CI work is not inference.
- Receipt names move to v2. The earlier candidate v1 receipt format was never
  deployed by this PR, so no existing production v1 receipt migration is
  asserted. Artifacts remain finite-retention attempt witnesses, not an
  authoritative permanent conversation or publication database.
- Maintainer-only workflow_dispatch recover_run is an explicit original run
  ID for an ordinary preview of the same current semantic identity.
  Reservation matching and original attempt/job/step evidence must establish
  all previous attempts completed without starting the preview step.
  Ambiguous, active, canceled-after-start, successful or different-snapshot
  attempts are not automatically replayed or deleted. New reservation
  visibility confirms the complete prior/current producer set. The owner
  may inspect Actions logs before choosing recovery; no report writes.
- Single native Auto call preserved; process fixtures exercise quota denial,
  rate limit, authentication/provider error, session limit, timeout,
  no-decision, cancellation and unknown failures. Classification uses
  allowlisted structured diagnostic codes (not arbitrary message prose);
  actual provider code coverage and account-wide exhaustion are unverified.
  Unknown failure remains unknown in billing terms; no daily limit or
  fallback. The same scheduled batch stops on failure. Individual events
  remain independent; global pause is available.
- Sanitized outcome witness has a version, status, failure category, mode,
  publication=false, CLI invocations, model turns, optional input/output
  token counters and billed_credits=null. Missing outcome after interruption
  remains unknown, not a valid decision or evidence of publication.
  P1 must implement safe live effect reconciliation and durable conversation
  persistence; no production write authority enabled here.

P0.4 acceptance must check exact-head unit and fake-CLI runtime tests,
hosted artifact transport, and applicable Quality Gate. Live external
Issue/fork PR, actual trusted production receipt, actual provider exhaustion,
and owner billing settings are explicit production gaps, not reasons to
spend real credits or to invent a contributor. No production readiness claim.

## P1 shared publication candidate

P0 development checkpoint: exact-head [47632525079](https://github.com/vanishs/boxweave/actions/runs/47632525079)
Quality Gate and [47632525116](https://github.com/vanishs/boxweave/actions/runs/47632525116)
CT gate both passed (38 Python, 11 process and 7 pinned runtime cases,
hosted receipt transport). Production-only gaps remain as recorded.

P1.1 uses one reusable target runtime with separate read-only preview,
Issue-write and Discussion-write caller permissions. Publication requires
the explicit repository variable BOXWEAVE_TRIAGE_APPLY_ENABLED=true;
Discussion additionally needs BOXWEAVE_TRIAGE_DISCUSSIONS_ENABLED=true and
the actual repository feature. No settings changed. PRs and manual
dispatch remain preview. The upstream model phase is still dry-run, uses
the pinned engine validation and evidence checks, and collects only its
approved publication operations. Its child CLI receives no GitHub token;
the upstream read-only tool server uses the job's scoped GitHub token.
The separate deterministic publication step has no Copilot credential.
It verifies the visible immutable intent and original local plan, current
report and evidence before each effect. Public plan/outcome artifacts store
only metadata, hashes and public target/label identifiers. Raw plan, reply
text and evidence stay on the runner. The model cannot supply arbitrary
mutation operations. No label creation in model validation; configured
labels are set up deterministically before assessment in Issue apply.

P1.2 restores bounded minimal upstream conversation state from a
provenanced, completed state-upload step; no raw replies, tokens or
untrusted archive extraction. Genuine CT replies are recognized only from
GitHub Actions bot identity and the effect marker, and live history is
used for duplicate suppression. Silent/muted decisions have a state witness.
Owner-authored reports and automatic owner activity remain excluded;
maintainer unmute is recognized in live history at the next eligible event.
This is not permanent state beyond retention. Partial effects are verified
against live target state; a lost API response is accepted only if the
exact effect and unchanged other report fields can be read back. Missing
or ambiguous effects stop for maintainer review, never blind resend or
automatic re-inference. Cross-run replay of an unpublished raw reply is
intentionally unavailable: the private runner-local plan is not persisted
as public text. Maintainer dispatch kind=reconcile, number=<original issue>,
recover_run=<original run ID> now validates the original trusted intent and
reports actual label/comment/closure evidence without AI or any mutation.
A missing/ambiguous effect remains for review; duplicate linkage may be
unavailable from REST. Same-run verified lost-response recovery is automatic;
cross-run reconciliation is observation only, not blind replay. Conversation
uploads must also be visible before releasing the target job. The hosted
transport probe exercises bounded ZIP download and rejects PR-origin state.

P1.3 enables selective reporter follow-ups, label and response policy,
older duplicate / stable fixed / reporter-resolved closure only with
a verified explanation, complete history and no human/reopen override.
Out-of-scope closure, PR closure and Discussion moves/closure are excluded.
P1.5 uses the same reply-only adapter for Discussions if separately enabled;
the repository currently has Discussions disabled. No production write
activation has occurred.

P1.4 credential-free tests exercise the exact pinned publisher operation
collection, simulated partial/ambiguous mutations, stale evidence,
recovery and state schema/producer rules. Hosted acceptance and real
external/lab write positive paths remain pending. No new live model use
or fake contributor is needed for these deterministic tests. Keep draft.

## P2 PR-specific implementation candidate

P1 exact-head [CT gate 47634071814](https://github.com/vanishs/boxweave/actions/runs/47634071814)
and [Quality Gate 47634071827](https://github.com/vanishs/boxweave/actions/runs/47634071827)
both passed. This establishes development evidence, not a live external
publication or trusted state restore. P2 builds on the same local plan and
bounded receipt contracts; no live production activation.

P2.1 uses daily trusted REST discovery and eligible PR comment events;
manual dispatch remains read-only and fork PR workflow payloads cannot
authorize assessment. The opt-in apply lane needs both
BOXWEAVE_TRIAGE_APPLY_ENABLED=true and BOXWEAVE_TRIAGE_PRS_ENABLED=true.
Live base repository, open/ready state and excluded author are checked
again before preparation. The exact prepared head is carried into the
inference and publisher readbacks; stale heads stop without publishing.
Routine checks, labels and bot replies do not enter ordinary work identity.
Current-head substantive reviews use typed actors; owner activity, unknown
bots, stale/pending and quota-only review notices do not create a new
attempt. New heads, eligible review changes and reopen IDs can. The
schedule remains daily, not an instant push/review listener.

P2.2 reuses CT diff, policy, dependency, overlap and conflict evidence.
The pinned upstream evidence_tools omitted the PR number for diff
revalidation, and evidence_link assumed a URL even for diff records.
Pass the validated PR number and link diff citations to its files page;
reset the evidence reader for each verification and check the PR head
before/after. Checks now require the matching head and complete bounded
contexts; pending, failed, absent, and unknown states are distinguished.
No paid review request, contributor checkout, merge, approval or PR
closure. Apply allows only configured existing labels and a scoped
advisory comment through the same P1 publisher; it does not create a
second publisher or bootstrap labels with PR-specific authority. Human
merge remains required. The model CLI has no GitHub token; the scoped
read-only tool server still uses the job GitHub token (not a separately
minted read-only credential). No production permission changes performed.

P2.3 extends shared Python and exact-pinned Ruby tests for fork metadata,
gating, revision deduplication, stale evidence/heads, check state and
operation restrictions. Real external/fork PR and live revised Auto
evidence remain unavailable; no fabricated contributor or paid review.
Cross-run read-only publication reconciliation now accepts the original
Issue or PR apply lane and validates its retained intent against the live
report type and genuine reply marker. No replay or claim of effect
attribution, and no PR closure operation. A workflow structure test
asserts the exact caller lanes, minimum PR permissions and ordered
publication steps so helper-only tests cannot mask a missing ingress.
Exact-head hosted gates pending.

## P3 board and CI watcher candidate

P3.1 setup and operating instructions: [COPILOT_TRIAGE_BOARD_SETUP.md](COPILOT_TRIAGE_BOARD_SETUP.md).
A separate owner-created project, URL variable and project-only classic PAT
are prerequisites; no token requested in chat. Apply requires explicit
BOARD_ENABLED; manual board preview remains dry-run. The existing daily
coordinator hosts this independent job; no additional schedule or model.

P3.2 reuses pinned BoardSweep, BoardRules, ProjectBoard, preserving existing
option IDs and unmarked/manual cards. Add missing columns/fields/view,
set deterministic priority/next-step for new managed cards, filter open and
closed author identities and re-read current target before mutation.
A CT Next step marker and timestamps distinguish managed cards from
manual placements; this cannot provide an atomic compare-and-set against
simultaneous human changes. Closed scan retains upstream bounded history.
No judgement dispatch, paid review refresh, human review request or
repository write token in this lane. The common P2 lane handles assessment.
PR Sign off requires explicit complete current-head green checks and human
approval; unknown/pending does not imply merge readiness. Project-wide
field setup is opt-in and intended for a dedicated empty project.

P3.3 exact-head workflow inventory independently observes the current v1
push core quality-gate job (workflow ID 411809115). Branch-protection
contexts were inaccessible (403), so do not claim full protection status.
Reuse upstream draft/archival operations for a unique namespaced maintenance
card; fail closed on title conflict or duplicate card; do not archive for
unknown/pending/stale head/other failures. No public issue creation.
Real current v1 push 47628399943 was observed successful during research.
P2 exact-head Quality Gate 47635088448 passed. P3 first candidate validate
job 146038642390 passed 57 Python tests, the 18 existing runtime cases and
all shared publisher, PR, workflow and initial board fixtures. Follow-up
adds current-card re-read, strict final Sign off guard, review actor query,
missing-only CI draft field recovery and real hosted current-head read.
Final exact-head validation is pending.
The actual configured Project GraphQL schema, write effects, and live
positive external report remain rollout gaps. Credential-free CI health,
board ownership/lifecycle and workflow wiring fixtures are added.

## P4 unified maintenance candidate

Daily maintenance reuses the existing scheduled workflow and shared target
runtime. The inventory is read-only; ordinary manual scan does not enqueue
AI work. Manual backfill/backfill_apply selects historical open external
Issues (the latter requires global apply opt-in). Existing PR daily
reconciliation remains the PR backlog path. Daily Issue work covers initial
reports, missed deliveries and follow-ups; linked reports alternate ordinary
and newest-relevant verified stable release contexts by UTC day and report
number, never two jobs for the same target in one coordinator run. This
prevents a permanent release link from starving ordinary reconciliation. Ordinary event-driven
follow-ups remain independent. Discovery excludes owner and bots and checks
live target state again; semantic receipts suppress prior attempts including
silent decisions. Both PR and Issue matrices are serial and fail fast; daily
rotation improves progress after a repeated pre-reservation failure. The
Issue lane follows successful/skipped PR lanes; board/CI remains independent.
Pagination and matrix limits fail explicitly, not silently truncate. No
daily credit limit or new schedule.

Reuse BoxWeave RemoteStore read and validate_capsule/inventory on the
durable release-intent-journal; compare the current public release ID,
direct tag, exact notes and asset IDs/sizes/digests with the recorded
PUBLISHED_EXACT_READBACK. No App credentials, protected release job changes
or binary downloads. RC, draft, unpublished or mismatched metadata is not
eligible. Reuse pinned ReleasedFixes candidate ranking but compare exact
transaction source IDs, filter against eligible open inventory before
selection, do not trust footer text or truncate to ten issues. The latest
relevant verified stable context for each issue is bound to its numeric
release ID and existing work receipt. Recheck release before publication;
only a matching release evidence record can authorize release-specific
fixed closure (other P1 closure guards still apply). No unrelated labels
or duplicate closure in release context. Daily reconciliation handles
missed publication notifications without requiring an event from the
release App. Not an instantaneous release trigger. Historical releases
without a unified journal receipt are not eligible. Upstream associated
PR and closing-reference query bounds remain; this is plausible candidate
discovery, not proof every issue is linked. Actual production external
settlement and live write still require acceptance. Hosted read-only
journal verification and deterministic fixtures added. P3 Quality Gate
47636064756 passed. Initial P4 CT gate 47636766913 passed 63 Python tests,
18 existing runtime cases and the upstream release candidate fixture.
Hosted readback matched all three recorded stable versions (v1.0.1,
v1.0.2, v1.1.0) against current direct tags, notes and asset metadata.
Follow-up isolates unavailable historical release verification and candidate
scans with explicit DEGRADED warnings; other eligible ordinary reports
continue, but individual release dispatch and pre-publication verification
remain strict. It also binds the fresh candidate notes digest and recognizes
matrix caller names when reconciling original effects. Latest exact-head
gates pending. A failed PR assessment still conservatively stops the daily
Issue inference lane; independent manual backfill and board maintenance
remain available. No change to release orchestration or production flags.

## P4.5 cross-phase reliability hardening

P4 exact-head CT 47636982550 and Quality Gate 47636982590 passed.
P4.5.1: verify required Copilot and plan-encryption credentials before
uploading a reservation. Automatically recover only prior attempts with
definitive original no-start evidence. Owner explicit ordinary recovery
(preview or opt-in recover_apply with report_kind and recover_run) may also
recover a provenance-checked completed original denial (quota/rate/auth,
no decision, no publication plan/publisher). This does not establish zero
billing or account exhaustion. All other ambiguous/validated attempts stay
blocked. No automatic retry of denied model attempts. Receipt recovery
uses complete bounded pagination for large matrix jobs/artifacts.

P4.5.2: the target assessment job explicitly downgrades the caller token
to read-only; only a separate publisher job inherits the caller's
single-kind write authority. The caller holds the canonical target lock
across both jobs. A short-lived authenticated AES-256-GCM handoff uses
a 32-byte base64 repository secret TRIAGE_PLAN_KEY (owner configuration
before enabling apply; never put the key in chat/logs). AAD binds repository,
run, attempt, SHA and target/work identity. Raw plans/state stay local or
encrypted, only metadata witnesses are plaintext artifacts. Revalidate
the original live target, encrypted artifact and stable context on the
publisher runner; no Copilot credentials there. Evidence reader is fresh
for every verification, including Issues. Configured labels must exist
before apply (all four currently exist in BoxWeave); no label creation in
the read-only job. Actual hosted multi-job apply remains a rollout gap.

P4.5.3: a best-effort 120-second read-only prefilter uses the exact patched
upstream report query and shared work identity. Only a completely successful
original preview or apply (including confirmed state witness) is removed
from the scheduled matrix; uncertain work and commands reach the locked
target preparation. A read failure falls back to the original path rather
than dropping work. A PR publisher-only failure no longer blocks Issue
inference; model, unknown and setup failures remain fail-closed.

P4.5.4: cache numeric release candidate associations by source delta, verified
notes digest and release ID in a trusted scheduled metadata-only index.
Every stable receipt is still freshly verified; cache refreshes after seven
days because associated PR bodies can change. Only current eligible open
reports are selected, and release proof is rechecked before fixed closure,
including ordinary assessment. Cache corruption/missing/expiry only loses
optimization. No permanent task database. The board rechecks current CI
state before archiving and preserves manually modified reserved CI drafts.
Closed issue readback is permitted solely to verify a publisher's actual
closure, and scheduled replies respect the upstream consecutive reply cap.
Apply raw decision/reply text is suppressed in public logs; preview remains
inspectable. P4.5.5 adds a credential-free subprocess fixture through the
exact pinned assessment, actual MCP tool submission, reservation, encrypted
runner handoff, publication, closed issue readback, lost response, stale plan
refusal, and subsequent state restore. A separate hosted PR-only encrypted
transport probe and reusable preview rejection probe verify the job boundary.
These are not evidence of actual production writes or billable model behavior.
Exact-head acceptance pending.


## P5 consolidated development acceptance and rollout boundary

Reuse exact-head P4.5 baseline `2154f87b3dd26dbb9ae27f841b3789531834914d`
with both [CT 47639451645](https://github.com/vanishs/boxweave/actions/runs/47639451645)
and [Quality Gate 47639451656](https://github.com/vanishs/boxweave/actions/runs/47639451656)
completed successfully. Its 72 Python tests, 18 runtime/process cases,
pinned full runtime with fake GitHub/Copilot, shared publisher/PR/board/release
fixtures, hosted encrypted handoff and real metadata/receipt transport are
valid evidence at that commit; live stable journal readback covered v1.0.1,
v1.0.2 and v1.1.0. No actual production inference, write or billing was shown.

P5.1 adds observed inventory row/exclusion counters and metadata-only
per-assessment and publisher summaries based on existing outcome witnesses
and job status, not a separate ledger, global billing total or extra job.
Missing/canceled/ambiguous evidence is unavailable, not success or zero.
No raw model/report data in these summaries. P5.2 adds an offline pin
consistency test and opt-in public version metadata comparison with no
installation or automatic update. The actual public metadata check on
2026-12-06 matched CT v0.20.1 to the pinned commit and found npm CLI
1.0.121 (pinned 1.0.115), a separate review candidate; do not upgrade
during final acceptance. P5.3 reruns credential-free Python
tests and the exact-head hosted CT and Quality Gate; historical evidence
cannot substitute for the new candidate's required gate. P5.4 replaces
the outdated preview-only operating guide with [staged activation,
rollback, recovery, and runtime upgrade review](COPILOT_TRIAGE.md).
Actual owner credentials, write flags and account settings are unchanged.

Development checkpoint requires the final candidate's CT and Quality Gate
success. Production readiness is separate: owner-controlled paused merge,
billing review, scan/preview on trusted v1 and real eligible external
report, then independently reviewed Issue apply, PR apply and optional
Project/Discussion activation. Verify trusted positive state restore,
no duplicate effects and real external/fork event behavior. Do not fabricate
a report or exhaust real credits to prove denial; report unavailable
provider observations. The board is optional, and Discussions is deferred
unless explicitly requested. Keep PR draft pending exact-head CI and owner
review. No automatic merge or release publication.

## Historical evidence (chronological, not current instructions)

The following sections record what previous P0 changes actually implemented
and what was known at that time. Later sections and the revised plan above
supersede obsolete statements about work still pending.

## P0 implementation record — initial change

GitHub's official [cache trust rules](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#cache-access-for-low-trust-workflow-triggers)
also restrict default-branch cache writes from low-trust events. Upstream
v0.20.1 opts into cache writes on its assess workflow; copying this behavior
without evaluating cache isolation would not establish durable idempotency.
Its dry-run implementation does not save conversation state. Its allowance
check is only used when a fallback key is configured and reserves 50 premium
requests; that is not an appropriate free Auto credit threshold. Do not
introduce a threshold or an undocumented billing API dependency.

First change: remove the blocked privileged PR event; add a daily and
maintainer-dispatched read-only inventory of ready, open, external v1 PRs
from the fixed base repository REST API. Scan pages are bounded; incomplete
scans fail explicitly instead of looking empty. PR comment commands and
manual previews independently re-read live author, state, draft and base
identity before any model setup. Trusted assessment checkout uses the event
commit rather than a moving branch. Set repository variable
`BOXWEAVE_TRIAGE_PAUSED=true` to pause discovery and assessment; unset or
`false` resumes; other values fail closed. No write permissions or repository
settings changes. No contributor workflow results/artifacts are accepted.

The scan deliberately does not enqueue inference yet: connect it to the
common state/receipt layer in P0.2 before permitting scheduled assessment.
Manual PR previews and explicit eligible contributor commands remain
available. Scheduled detection is not instant and only open/ready PRs are
listed; P2 must define head/review-change and reopen behavior. Investigate
actual repository policy annotation if available. Hosted regression and
production external/fork positive-path acceptance remain pending; do not
mark P0 complete on the basis of inventory alone.

## P0 implementation record — attempt receipts and retry policy

Exact first-change validation [47629284660](https://github.com/vanishs/boxweave/actions/runs/47629284660)
passed 17 credential-free tests and Ruby syntax; [quality gate 47629284669](https://github.com/vanishs/boxweave/actions/runs/47629284669)
passed. Neither run is a production PR-event acceptance.

Use immutable Actions artifacts as bounded, inspectable attempt witnesses
([REST artifact listing](https://docs.github.com/en/rest/actions/artifacts)),
not a write-capable shared cache. A digest of the exact prepared report
(including PR head, reviews and comments; excluding runner-local state and
the repository-wide label catalog) identifies an attempt across ingress
types. The gate rechecks the prepared author and PR scope. The same target
job concurrency group serializes existing entry points. A complete name
lookup checks the producer's repository/head repository, v1 ref, workflow
ID/path, event, first attempt, and SHA. Fork/PR/other-workflow artifacts
cannot assert a receipt. No artifact content is downloaded or executed.
A failed or incomplete receipt lookup stops before AI. Successful upload
of a small metadata-only reservation is required before inference; any
previous reservation blocks the same report snapshot even if the previous
run failed or was interrupted. A separate completion witness records
only that the preview step completed (not that a decision was published).
Review the original run for outcome. No credentials, report text, prompts
or model output in artifacts. No GitHub issue/PR write permissions.

Tradeoffs: requested retention is 90 days, subject to repository policy,
deletion and API visibility; this is bounded attempt deduplication, not
an exactly-once permanent ledger or publication transaction. A reservation
may survive a failure before inference starts. An owner must inspect the
original run before authorizing recovery; do not automatically delete or
replay receipts. A changed report produces a new digest. P1 must implement
publication reconciliation and persistent conversation/mute state separately
from attempt receipts. Scheduled scan still does not enqueue inference;
connect only after positive-path receipt validation. Artifact API
permissions, upload visibility and interruption behavior require hosted
acceptance. No change to GitHub cache security policy.

Native Auto preview now invokes upstream ask_copilot once per prepared
attempt, without upstream automatic retries or fallback. This also stops
on quota/provider errors without relying on an undocumented quota API,
guessing the monthly allowance, or setting a daily credit cap. The existing
per-session limit and timeout stay. No-decision/transient failures now
require review rather than automatic retries; this is an intentional
reliability/cost tradeoff and needs live model regression. Distinguishing
confirmed monthly exhaustion from session limits, rate limits and generic
failures across different reports remains open; do not claim the global
account has exhausted credits on ambiguous errors. Use the pause setting
if confirmed exhausted. No billing setting is modified.

## P0 implementation record — scheduled assessment and original attempt identity

Second-change [CT validation 47630120784](https://github.com/vanishs/boxweave/actions/runs/47630120784) passed 24 Python tests, Ruby syntax, and the single-attempt wrapper regression. Full quality gate was in progress at review time.

Connect trusted scheduled PR inventory to a numeric matrix in the existing assessment job. The independent gate resolves each live PR again, so a closed, draft, retargeted, excluded or unavailable report cannot proceed. Manual scan remains inventory-only. The same target concurrency group, immutable report reservation, one native Auto invocation and no-write policy apply to each candidate. No fork code or artifacts enter the assessment. Zero eligible reports skip the matrix. More than 256 eligible reports fails explicitly at the GitHub matrix limit; do not silently truncate or introduce a daily credit budget.

Scheduled jobs run serially with fail-fast enabled: a failed provider call (quota, authentication, transient failure or invalid decision) stops the remaining queued candidates for that scheduled batch. This is deliberately conservative, not an assertion that every failure is monthly exhaustion; unrelated manual or automatic events remain independent. Account-wide monthly balance remains the provider's authority, and a maintainer can pause all new assessments using BOXWEAVE_TRIAGE_PAUSED. [GitHub's usage limits](https://docs.github.com/en/copilot/concepts/billing-and-usage/individuals/usage-limits) and [session limits](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/set-session-limit) distinguish provider allowance, rate limits and per-session limits. No paid fallback, manual daily cap, or undocumented quota API. The supported SDK account.getQuota path merits later evaluation only if stronger account-wide automation is needed; no added runtime dependency here.

A later rerun must not erase the identity of a prior reservation. Verify producer provenance using the REST endpoint for original attempt 1 rather than the mutable latest run object. Repository-level API availability and original-attempt metadata still need live confirmation. Additional tests exercise scheduled target revalidation, wrong-event injection, matrix limits and original attempt lookup. Hosted scheduling, real external/fork positive cases and actual quota exhaustion remain unverified; do not sign off production P0 until relevant evidence is obtained.

## P0 implementation record — hosted receipt transport and canonical identity

Third-change [CT validation 47630653957](https://github.com/vanishs/boxweave/actions/runs/47630653957) passed 28 Python tests, Ruby syntax and single-attempt wrapper. [Quality Gate 47630653920](https://github.com/vanishs/boxweave/actions/runs/47630653920) was still running when reviewed. The previous exact quality gate 47630120774 passed.

Actual repository REST reads on 2026-12-06 confirmed that the exact-name filter for artifact static-source-evidence-47630653920-1 returned one artifact (15979792009) with repository/head repository IDs, branch, SHA and producer run ID. Original-attempt endpoint for run 47609768654 returned the expected workflow ID 442648851, path, v1 branch, repository identities and attempt 1. This proves metadata shape, not positive CT reservation acceptance. The live open-PR list at the review point contained five reports (#242, #234, #160, #155, #154), all owner-authored drafts; none is an eligible external sample.

Add a no-AI hosted transport test to the ordinary owner same-repository PR validation workflow. Upload a synthetic per-run, per-attempt receipt, query it by exact name and ID, independently fetch its original attempt metadata, and assert the production trust rule rejects the PR-origin receipt. The fixture is retained one day; it is not a production attempt. Production now requires successful upload AND REST visibility of its own trusted reservation, and checks the normal prior-attempt lookup before invoking Copilot. A bounded metadata-visibility poll may wait briefly for API propagation, but never retries inference. Missing, expired, malformed, competing or mismatched evidence fails closed. Canonical positive decimal manual numbers prevent alternate textual spellings from creating separate target concurrency groups.

The hosted transport test exercises real API/token permissions and propagation but cannot prove a production event or a positive external/fork assessment. No owner exclusion bypass, paid fallback, fake external report, or real quota exhaustion is introduced to manufacture evidence. Subsequent phases must preserve those acceptance boundaries. P0 implementation remains under review pending hosted evidence; actual account-wide exhaustion and recovery after a reserved-but-not-run attempt remain explicit acceptance gaps.

P1 follow-up: review of the initial candidate found the reusable workflow tail missing; the subsequent change explicitly wires plan upload/visibility, deterministic publication, outcome and state persistence and tests the real state archive transport. Initial P1 fixture gate passed 42 Python tests and the shared publisher fixture, but cannot certify the corrected workflow until its exact-head checks pass.
