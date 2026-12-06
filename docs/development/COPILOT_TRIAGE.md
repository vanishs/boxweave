# Copilot Triage repository maintenance

BoxWeave uses [Copilot Triage](https://github.com/crmne/copilot-triage)
v0.20.1 (commit `da40025ec5ef48aecd6080893734b526a24e8850`) with
native Copilot CLI 1.0.115, Auto model and default reasoning effort.
This is repository stewardship, not a BoxWeave runtime dependency,
release approval, or independent code review. The pinned upstream engine,
evidence validation and prompt compatibility patches are retained.

## Safety and operating policy

- The original author `vanishs` and bots are excluded before inference and
  managed report/card mutations; their reports stay excluded even when another
  user comments. Automatic owner/bot events are skipped. Missing identity,
  wrong repository/ref, repeated run, stale target and unknown evidence fail
  closed. Only trusted v1 policy and pinned upstream code are checked out.
- One native Auto CLI invocation per reserved attempt; no paid fallback or
  Copilot Code Review, no automatic model retry, no arbitrary daily cap.
  Provider allowance and upstream per-session limit are distinct. Confirm
  the actual account allowance and disable paid additional usage in GitHub
  Copilot settings; token/model call counts do not establish actual charges.
- Apply is explicit opt-in. The model job has read-only repository permissions.
  A separate kind-scoped publisher authenticates a short-lived encrypted plan,
  rechecks evidence/target and verifies actual effects. Issue labels and
  selective replies, confirmed duplicate/fixed/reporter-resolved closures
  only; fixed closure requires verified published stable release evidence.
  PR labels and advisory replies only; no PR merge, closure, approval,
  contributor code execution or paid review. Uncertain decisions stay human.
- PRs are discovered by daily trusted API scan, not privileged fork events.
  Eligible issue opens/reopens and explicit commands are event-driven;
  ordinary reporter follow-ups are selective in apply mode. Daily scheduled
  reconciliation covers eligible ready external v1 PRs and open external
  Issues, including missed deliveries and verified stable release settlement.
  Board and CI maintenance are deterministic and independent of inference.
  No new public maintenance issue, release publication or release credential.

## Staged activation (owner-controlled)

Use [repository Actions settings](https://github.com/vanishs/boxweave/settings/secrets/actions)
and [Copilot Triage workflow](https://github.com/vanishs/boxweave/actions/workflows/copilot-triage.yml).
Do not paste credentials into issues, chats, workflow logs or commits.

| Configuration | Meaning |
| --- | --- |
| `BOXWEAVE_TRIAGE_PAUSED=true` (variable) | Emergency stop for new work; unset or false permits operation. Invalid values fail closed. |
| `COPILOT_GITHUB_TOKEN` (secret) | Existing supported native Copilot credential, used only by eligible assessment. |
| `TRIAGE_PLAN_KEY` (secret) | 32 random bytes encoded as base64; required for apply. Generate locally with `openssl rand -base64 32`, store directly in the repository secret. Do not rotate while a handoff is in flight. |
| `BOXWEAVE_TRIAGE_APPLY_ENABLED=true` (variable) | Enable eligible Issue apply (including scheduled backlog). Unset or false returns to preview. |
| `BOXWEAVE_TRIAGE_PRS_ENABLED=true` (variable) | Additional opt-in for PR publication, requires global apply. |
| `BOXWEAVE_TRIAGE_DISCUSSIONS_ENABLED=true` (variable) | Additional opt-in only if Discussions is enabled and separately accepted. Currently deferred; no automatic move-to-Issue. |
| `BOXWEAVE_TRIAGE_PROJECT_URL`, `TRIAGE_PROJECT_TOKEN`, `BOXWEAVE_TRIAGE_BOARD_ENABLED` | Optional independent Projects lane; see [board setup](COPILOT_TRIAGE_BOARD_SETUP.md). |

1. Before reviewed merge, set pause true and leave all write opt-ins unset
   or false. Check candidate CT and required quality gates by exact head;
   review the production evidence gaps in the [development plan](COPILOT_TRIAGE_PRODUCTION_PLAN.md).
   Verify the account's real Auto allowance and paid additional usage setting.
   The integration cannot read or enforce account billing settings.
2. After owner-approved merge, confirm v1 and remove pause (false/unset)
   with apply/PR/Discussion/board writes still disabled. Run workflow on v1
   with kind `scan` (no number) for no-AI inventory. Observe scheduled or
   event preview on a real eligible external report; manual `issue` or
   `pull_request` plus its number is also a read-only preview.
   Verify original actor exclusion, actual native Auto decision, usage and
   duplicate delivery; if no eligible external report exists, leave the
   positive-path acceptance pending rather than manufacture a contributor.
   A schedule may initiate preview inference; pause again if necessary.
3. Only after review, configure plan key, confirm all policy labels exist
   (`bug`, `enhancement`, `documentation`, `question`; check current
   `.github/triage.yml`), and enable global Issue apply. This affects all
   eligible community events and the daily Issue backlog, not just one
   selected Issue. Verify a real eligible Issue's decision, authenticated
   handoff, effect readback, state receipt and subsequent duplicate handling.
   Disable apply if unexpected effects occur; do not re-run blindly.
4. Separately enable PR publication only after Issue apply acceptance and
   real external/fork PR preview evidence. Verify advisory effect, same-head
   dedup and changed head/review handling. Separately activate the optional
   board via its read-only preview and owner-approved board_apply.
   Discussions stay off unless owner enables the feature and accepts its
   real workflow. No fake contributor or deliberate quota exhaustion.

## Manual operations and recovery

Use Actions > Copilot Triage > Run workflow, branch **v1**, first attempt.
Normal manual `issue`, `pull_request`, `discussion` plus canonical report
number are read-only previews; `scan` is inventory-only.
`backfill` previews the eligible open Issue backlog (can use Auto);
`backfill_apply` explicitly selects the same backlog for publication with
global opt-in. PR backlog runs via daily reconciliation. All remain subject
to eligibility, reservation, quota and pause checks. `board` is dry-run,
`board_apply` requires board opt-in. The daily job runs at 06:17 UTC.

- Start recovery with the original run ID and its reservation, decision
  outcome, sanitized publication plan, publication outcome and state witnesses.
  `reconcile` with `recover_run` inspects original trusted publication intent
  against current GitHub effects; it is read-only and cannot replay missing
  mutations. Partial or ambiguous effects need human review.
- A provenance-checked definitive no-start reservation may auto-recover.
  For an explicitly supported original denial before decision/plan, review
  the original run, fix the credential/provider cause and dispatch ordinary
  preview with report number and `recover_run`, or `recover_apply` with
  `report_kind`, number and `recover_run` plus the proper write opt-ins.
  Do not delete artifacts, rerun old workflows or replay ambiguous effects
  to bypass the receipt. Explicit commands (/triage, /triage reassess) are
  new guarded work identities; never use them merely to bypass uncertainty.
- On quota/rate/auth/provider failure the scheduled inference batch stops
  conservatively; a quota code is not proof of account-wide monthly exhaustion.
  Set pause true if allowance is exhausted or incident scope is unclear.
  A publisher-only failure can leave independent Issue/board work available.
- Pause or disable write opt-ins for future work; they do not undo completed
  comments, labels, closures, board moves, or guarantee cancellation of
  in-flight jobs. Cancel active runs if necessary, then inspect original
  effect receipts and live state. Restore human intent manually if needed.
  Revert the reviewed integration through a normal PR only after reconciling
  active effects. Never delete the ledger to simulate rollback.

## Observability and limits

Actions run Summary reports observed inventory rows, author exclusions /
other ineligibility, unique eligible reports, planned work, early dedup and
degraded discovery. Each assessment/publisher job reports sanitized metadata:
disposition, prior-attempt block, CLI invocations, model calls, decision and
failure status, observed tokens, verified publication and effect counts.
Inspect original gate/prepare steps for precise skip reasons. No extra
aggregation workflow, API polling or model use. Jobs skipped by caller or
canceled before summary, missing artifacts, and partial writes are not zeros.
These are per-job observations, not a permanent exactly-once ledger, global
billing report or total of all historical activity. Preview logs can show
decision text; apply summaries contain no raw plan/reply text.

Receipts and state artifacts have bounded retention (normally 90 days,
encrypted handoff one day), subject to deletion/API visibility. Early settled
dedup is best effort, and release association cache expires after seven days.
Only verified durable stable publication journals are consumed; legacy
releases without proof are excluded. Release settlement is daily, not an
immediate webhook. Inventory and association scans are bounded; unknown
evidence never authorizes a closure. Real provider allowance, actual external
events/writes/state restoration, Project write permissions, and Discussion
activation remain separate rollout evidence, not inferred from fixtures.

## Pinned runtime upgrade review

Run from the repository root:
```sh
python3 .github/triage/runtime_versions.py
python3 .github/triage/runtime_versions.py --latest
```
The first checks that every CT checkout uses the same full commit and a
single CLI version is pinned; the second reads public latest stable CT
release/commit and npm latest metadata with bounded requests. A different
version is only a review candidate; unavailable is not up-to-date. No installs,
credentials, billing call or scheduled upgrade. Review upstream release
notes, source/schema, Ruby preparation/evidence/publication and prompt/CLI
compatibility, command and error event format, board/release behavior and
allowance changes before proposing pins. Update all five CT refs together
and the CLI pin/docs if applicable. Run the CT validation workflow with
credential-free fixtures (including actual pinned engine, full runtime,
replay, failure, state and hosted transport), then required quality gate;
use a small owner-approved real Auto preview only if needed. Keep previous
pins until review and acceptance. No automatic production rollout.

See [phase evidence and remaining conditions](COPILOT_TRIAGE_PRODUCTION_PLAN.md).
