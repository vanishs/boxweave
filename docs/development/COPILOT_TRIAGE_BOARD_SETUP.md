# Optional Copilot Triage project board

The P3 maintenance lane is independent of AI and of Issue/PR publication.
The CI observation runs without a project. Board operations are disabled
until a dedicated project and credential are configured. No account or
repository settings are changed by this PR.

## Configure after reviewed merge

1. Create a dedicated, preferably private, empty GitHub Project under
   [your account](https://github.com/users/vanishs/projects). Keep its URL,
   in the form `https://github.com/users/vanishs/projects/NUMBER`.
2. In [personal access tokens (classic)](https://github.com/settings/tokens),
   create a token with only the `project` scope, following the pinned CT
   README's user-owned Project guidance. Use an expiration. This integration
   does not request repository reviews, dispatch other workflows, or need
   `repo` access for BoxWeave's public repository. Store it in repository
   Actions secrets as `TRIAGE_PROJECT_TOKEN`. Never paste the token into
   issues, comments, chat, or the repository.
3. Set repository Actions variable `BOXWEAVE_TRIAGE_PROJECT_URL` to that
   project URL. Keep `BOXWEAVE_TRIAGE_BOARD_ENABLED` unset initially.
4. Dispatch **Copilot Triage**, branch v1, kind `board` (no report number).
   This previews the deterministic lane; it cannot create fields or cards.
   Check the CI summary and project accessibility.
5. After reviewing preview and production rollout evidence, set
   `BOXWEAVE_TRIAGE_BOARD_ENABLED=true` and dispatch kind `board_apply`.
   This initializes the six columns, Priority, Next step and board view
   using the pinned upstream ProjectBoard. The daily schedule then uses
   the same lane. Setting the variable to false/unset returns it to preview;
   BOXWEAVE_TRIAGE_PAUSED=true pauses new work.

## Behavior and limits

- Six columns: Sign off, Decide, Do, Their move, Not now, Done.
  Priority is Normal for new ordinary cards, High for a configured bug,
  Urgent for the CI draft. Next step is deterministic. Done retains finished
  managed cards for seven days. Existing options are preserved, not renamed
  or deleted. Existing unmarked cards and newer human status edits are
  left alone; existing managed cards are re-read immediately before a move
  or archive. A CT-owned card has a Next step beginning with `CT: `;
  remove that prefix or move it manually to stop automated placement.
- Excluded authors/bots are filtered before placement, dismissal and closed
  work archival. The live repository identity is checked before mutation.
  PR placement is limited to v1; absent/pending/unknown checks cannot
  justify Sign off. No new paid or human review request; the human may
  request their own review manually. No automatic merge, closure, dispatch,
  or project changes by a model. P2 owns PR assessment.
- CI watches the actual current v1 push workflow ID 411809115
  (`.github/workflows/quality-gate.yml`), job `quality-gate`. A confirmed
  failure creates one namespaced urgent draft; an exact current successful
  push with a successful core gate archives it. Pending, canceled, unknown,
  stale head or unrelated workflow/distribution failure does not confirm
  recovery. If a previous CI card creation stopped before setting fields,
  the next sweep fills only missing fields. Other distribution/native
  failures need their own investigation.
  No public maintenance issue spam. The observed health is included in
  Actions summary even without a project. The branch-protection context
  list was not readable via the current integration; this is a core-source
  gate watcher, not proof that every branch-protection check is green.
- The upstream closed inventory is the 100 most recently updated closed
  issues and PRs per type; older cards may require manual review. The
  current metadata/timestamp ownership test is conservative, not a
  transactional guarantee against simultaneous human edits. An interrupted
  new placement may need manual completion; unmarked cards are not
  automatically adopted. Project field/view creation and actual read/write
  permissions still require a real configured project for acceptance.
