# Copilot Triage production stewardship integration

Status: P0 started; first event-ingress changes are under review; production acceptance pending.
Baseline: `84fa632b91f1fda6ae35f03de5ed816d3f4bce21` (v1 after #238).
Existing integration: #237, pinned Copilot Triage v0.20.1 and native Auto CLI 1.0.115.
Retain the lab-validated prompt compatibility changes unless new evidence warrants changes.

## P0 — Restore reliable event entry and establish production boundaries

### P0.1 — Confirm and fix PR event startup failure

Confirmed observations (2026-12-06 UTC): five Copilot Triage pull_request_target runs
reported startup_failure, including [47609426950](https://github.com/vanishs/boxweave/actions/runs/47609426950)
and [47627265113](https://github.com/vanishs/boxweave/actions/runs/47627265113) on the
#238 head. The first observed run had zero jobs; these are not Copilot inference
failures. Other affected runs: 47618909926, 47620903575, 47625946467.
The owner comment [47609441398](https://github.com/vanishs/boxweave/actions/runs/47609441398)
and manual author exclusion [47609768654](https://github.com/vanishs/boxweave/actions/runs/47609768654)
previously behaved as intended.

[GitHub's official event policy](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target#default-policy-for-pull_request_target)
states that enforcement of the default public-repository pull_request_target
block began December 2, 2026 for affected repositories. This is a strong
candidate cause; the repository-specific policy/annotation was not accessible
through the current connector, so the root cause is not yet proven.

Inspect the run annotation and applicable policy first. Prefer an ordinary,
unprivileged pull_request validation/event signal and trusted default-branch
assessment path (for example a bounded scheduled/API reconciliation or a
carefully validated workflow_run design). Evaluate alternatives rather than
assuming a direct trigger substitution will preserve fork secret access.
Do not execute or trust contributor workflow code, artifacts, or supplied
target identifiers in a privileged job; resolve current report identity,
author, head, and state using trusted API reads. Do not disable GitHub
security protections or opt out merely to remove the red CI status.
Acceptance: no startup_failure on supported events; owner and bot exclusion
before model setup; controlled external/fork PR positive path; no secrets in
untrusted workflow jobs; preserve required quality gates and manual previews.

### P0.2 — Common eligibility, state, and failure controls

Single author exclusion contract across automatic, manual, sweep, release,
and backfill entry points: vanishs-authored reports remain excluded, including
third-party comments; owner automatic activity and unlisted bots do not start
inference. No AI to enforce eligibility. Evaluate upstream conversation-state
cache and durable event/decision receipts, cache eviction, concurrent events,
partial publication, and retry/recovery. Avoid unnecessary infrastructure.
Add a fail-closed global pause, explicit no-paid-fallback, quota-exhaustion
handling, and bounded calls/timeouts. No artificial daily token or credit cap.
Verify that additional paid usage is disabled by the account owner; never
modify billing settings. Distinguish a zero-job startup failure from skipped
eligibility, provider failure, and a confirmed decision.

## P1 — Production Issue and Discussion maintenance

Enable eligible Issue/PR analysis, labels, evidence-backed comments,
duplicate and released-fix handling, essential clarification and mute/unmute
where supported. Assess follow-up cost and repeat-event behavior before
enabling ordinary comments. Use separate reviewed write permissions and
read-only previews. Test real external reports and controlled lab publication,
including wrong evidence, changed reports, injection, replay, and partial
write recovery. Automatic closure only under explicit deterministic
eligibility and sufficient evidence; leave uncertain/maintainer-involved
items for sign-off. Discussion support must account for the repository
feature setting; do not enable repository settings silently.

## P2 — PR analysis

Restore safe PR event coverage from P0.1; use CT's own scope, dependency,
review-finding, CI/mergeability and contribution-policy assessment. Do not
claim equivalent full code review or enable paid Copilot Code Review.
Keep merges human-approved. No checkout or execution of contributor code
in a secret-bearing assessment job. Avoid redundant inference on unchanged
head or review state.

## P3 — Project board and maintenance state

Reuse upstream board and deterministic sweep where suitable. Configure
project URL and minimum required project credential with owner assistance.
Apply the shared author exclusion before AI or board mutations for
excluded content; distinguish maintenance-task/CI facts from author-owned
reports. Verify board bootstrap, updates, archive, missing credential,
and recovery. Preserve manual placements; do not add a duplicate tracker.

## P4 — Stable release linkage, scheduled maintenance, and backlog

Integrate with BoxWeave's actual publication receipt and verified stable
metadata, not speculative RC/build success. Account for releases created
with GITHUB_TOKEN not triggering downstream workflows. No change to
release approvals or transaction ownership. Deduplicate by release identity
and candidate report; only released evidence can justify closure.
Daily primarily deterministic maintenance, bounded backlog backfill,
CI anomaly detection with coalesced maintenance tasks and no issue spam.
Never spend inference on excluded reports. No autonomous builds,
merges, version changes, or release publication.

## P5 — Acceptance, operations and documentation

Use existing 37 offline / 9 final live lab fixture evidence as a baseline,
not production certification. Add credential-free event and policy tests,
exact trigger validation, controlled non-owner Issue/PR tests,
publication and recovery tests, board and release replay tests,
and run existing applicable quality gates. Record actual results and any
unavailable evidence. Provide useful usage/failure reporting (distinguish
token counters from billed credits), pause/recovery instructions and pinned
upstream/CLI upgrade checks. Keep rollout staged and permissions minimal.
Board credential and account allowance verification are owner-dependent.
No claim of production readiness until acceptance is complete.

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
