# Copilot Triage maintenance preview

BoxWeave uses [Copilot Triage](https://github.com/crmne/copilot-triage) at
v0.20.1 (commit `da40025ec5ef48aecd6080893734b526a24e8850`) with
Copilot CLI 1.0.115 in native Auto mode, without an explicit reasoning effort.
The two prompt-only compatibility changes are identical to the accepted
[release-lab candidate](https://github.com/vanishs/boxweave-release-lab/actions/runs/47605967573).
The upstream engine, evidence validation and scoped tools are retained.
The lab recorded 37/37 offline and 9/9 final live fixture passes. These are
not actual repository event or billing acceptance.

## Cost and eligibility

- The original author `vanishs` is excluded from all Issue, PR and Discussion
  assessments, including other people's comments and manual dispatches.
  Automatic events from that account and bots are also skipped.
- The job-level condition skips owner-authored automatic events before runner
  allocation. The independent Python gate fails closed on missing authors,
  wrong repository/ref, and invalid input; manual dispatch resolves the target
  author with a read-only GitHub API call before CLI installation.
- Automatic triage is limited to newly opened/reopened issues, opened/ready
  PRs, new discussions, and explicit `/triage` or `/triage reassess` comments
  on eligible reports. Ordinary comments, PR pushes, drafts, rerun attempts,
  and schedules do not start inference. There is no release-triggered sweep.
- The owner can manually preview an eligible external report through Actions
  > Copilot Triage > Run workflow on v1. Owner-authored targets remain excluded.
- Discussions are currently disabled on the repository; no setting is changed.
- The existing `COPILOT_GITHUB_TOKEN` is needed only for the final eligible
  inference step. No external provider fallback, project token, or Copilot
  review token is used. The upstream CLI cap is 30 AI Credits per invocation
  (minimum supported value), not the actual charge. No daily cap is established.
  Keep paid additional usage disabled; actual billing must be checked separately.

## Rollout boundary

This first integration is intentionally **read-only**. GitHub token permissions
are read-only, dry-run is fixed on, and review requests are off. Decisions and
usage appear in Actions logs/summary; no automatic labels, public comments,
closure, transfers, or board mutations. Only trusted v1 code and pinned upstream
code are checked out, never the contributor's branch. No paid fallback.
Dry-run does not save conversation state, so persistent idempotency and public
publication remain unverified. Per-target concurrency prevents simultaneous
assessments; it does not guarantee deduplication of separate deliveries.

Before enabling publication, verify a real external report, actual allowance,
and repeated-event handling. Any move to write permissions is a separate
reviewed change. The policy lives in `.github/triage.yml`; eligibility is
enforced by the workflow and `.github/triage/gate.py`, not by an AI prompt.
Update both owner checks together if the exclusion policy changes. A PR check
runs the gate regression without secrets or AI.
