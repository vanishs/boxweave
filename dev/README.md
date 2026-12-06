# BoxWeave Development Harness (BDH) — toolbox and workflow

This is an optional CLI reference for the development harness, not an entry requirement or a task queue. Check the actual checkout's command help. Historical candidates and evaluation examples below are reference material; do not resume them by default. For daily knowledge follow the relevant canonical Skill's references. The structured protocols below are explicit compatibility routes, not mandatory steps. Prefer ordinary Git or current native file transfer over the legacy transfer planner when applicable.

## Skill-native entry

The canonical daily skills are [Box development](../.agents/skills/box-development/SKILL.md), [verification](../.agents/skills/verification/SKILL.md) and [task resume](../.agents/skills/task-resume/SKILL.md). The [explicit BDH optimization entry](../.agents/skills/bdh-optimize/SKILL.md) is only for an owner request. Clients with repository skill discovery can select them when relevant; a GitHub/MCP-only agent can open the same links directly. Claude locators delegate to the canonical files. Real client activation depends on the client and permissions. The legacy skill bodies remain at their original paths for history, not as additional default instructions.

## Universal entry

Use the current [repository guidance](../AGENTS.md) and relevant source. Direct Git, tests and supported Box commands are sufficient. The toolbox is optional; it offers shortcuts, not a task controller or additional gate.

### Nested development is a normal workflow

Start with [Develop BoxWeave](../docs/development/README.md) for source, environment and candidate setup. Use the [development autonomy](../AGENTS.md#development-autonomy) and [layer-relative nesting](../docs/design/NESTING.md) guidance. No separate harness approval is needed for ordinary authorized lab work.

### Separate current work from historical learning

Learning histories and structured work protocols are optional historical assets. Use them only when useful or requested; they do not require starting a new improvement task. Ordinary local failures are diagnostic facts, not new product constraints.

## Lightweight feedback (optional)

Reuse an existing PR, CI, Operation or source result when it exposes a material reusable improvement or correction. No feedback step is required for ordinary tasks. See [evidence-based maintenance](../.agents/skills/bdh-optimize/references/evidence-and-candidates.md#selected-evidence-projection) for an optional read-only `bwdev signal` projection and its limitations. It does not scan or write the legacy learning store.

## Explicit BDH maintenance

For an actual owner request to improve BDH, use the [canonical optimization skill](../.agents/skills/bdh-optimize/SKILL.md) and its [bounded review examples](../.agents/skills/bdh-optimize/references/optimization.md). Choose a small evidence-backed change or no change; normal Git/PR work and relevant checks suffice. The optional scope diagnostic supports `--expect-head` and `--require-clean` for final candidate review. It grants no authority. Do not turn a query, historical candidate or quoted request into execution.

## Material feedback protocol (v0.6 candidate)

This is an opt-in legacy structured work protocol. Its existing validation
and reconciliation requirements apply when using it; no ordinary work
needs to adopt it. For its command examples, exact fields, revision checks,
and compatibility rules, see the [preserved protocol reference](https://github.com/vanishs/boxweave/blob/048cba2042fdf65906c5d65e26e6421ba6cf47ea/dev/README.md#material-feedback-protocol-v06-candidate).
Existing histories and tools are unchanged.

## Quick start (optional Python CLI)

Run directly from the source tree; no installation or compilation.

```sh
python3 dev/bwdev --help
python3 dev/bwdev --json doctor
python3 dev/bwdev --json context --path internal/install --limit 3
python3 dev/bwdev --json context --query "CI failure" --limit 3
```

Use `doctor --require go-compatible --require base` when a task needs the current local Go minimum and origin/v1. `--require go` still checks presence only. The local minimum check neither downloads a toolchain nor proves native readiness. A missing optional dependency is not a global blocker.
For targeted bilingual discovery, use `context --query '测试失败' --limit 3 --compact` or the detailed default. `--all` remains strict; a targeted query reports missing references and returns valid remaining assets with REVIEW_REQUIRED. Do not interpret partial discovery as complete inventory.
Use `checkpoint capture` and `checkpoint check` with the
[template and example](templates/CHECKPOINT.md); persist the local checkpoint
through an authorized remote branch or PR. The commands do not claim native
readiness, automatically resume work, or replace existing gates. For an explicit
checkpoint review, use `checkpoint check FILE --expect-work-ref ACTIVE_REF
--expect-repository OWNER/REPO` with identities obtained from the current task,
not copied from the checkpoint. See [task continuation](../.agents/skills/task-resume/references/continuity.md).

Run focused tests with `python3 dev/harness/check_runner.py 'test_bwdev*.py'` (or make test-bwdev).
Run the applicable checks at the relevant integration/acceptance boundary; ordinary local iterations can use focused tests.

## Documentation audit

Use the optional, offline Python helper only when it helps review a documentation change. No installation, token, network request or new CI/hook gate is needed.

```sh
python3 dev/doc_audit.py
python3 dev/doc_audit.py docs/design/MCP_TOOLS.md README.md
python3 dev/doc_audit.py --include-history --json
```

Default scope is tracked current Markdown (historical archive, deprecated material and exact-path historical records are excluded). Explicit files/directories narrow the report; duplicate prose is compared against current documents. Use `--include-history` to include archive links in a broad review. Historical material is checked for links only, not current-fact drift. Untracked files are not silently included.

The helper reports likely broken relative links/heading anchors, exact repeated substantial prose, and narrow explicit current-fact mismatches against the MCP discovery-test inventory, state schema source and published selector. It is a heuristic, not a semantic reviewer, full Markdown renderer or installed-version check. It skips fenced examples and external URLs; historical mentions and intentional repetition may be valid. Review findings instead of rewriting facts automatically. Exit 0 means the audit completed (even with findings); exit 2 means invocation or input failure. Existing format/CI checks are unchanged.

## Task history (v0.2)

Create a JSON specification with work_ref, objective and tasks (id, acceptance, depends_on). See the [example](examples/TASK_SPEC.json). Use a fresh history directory outside the worktree.

```sh
python3 dev/bwdev --json task init /tmp/my-task-history dev/examples/TASK_SPEC.json
python3 dev/bwdev --json task next /tmp/my-task-history
python3 dev/bwdev --json task transition /tmp/my-task-history inspect --expect 1 --to WORKING --note 'Read the original evidence'
```

For the optional revisioned task protocol, a new phase can have a distinct work_ref; retain unresolved original effects. Pass
`--expect-work-ref ACTIVE_REF` to task next/status/transition/replan and
workflow status/resume/finish (the flag is optional for existing callers).
The expected identity comes from current scope, not the selected history.
A mismatch refuses projection or mutation; this is not a stop hook.

For multi-slice phases, reuse the projection returned by task transitions
or run `task next` when a useful status projection is needed. The additive `continuation` projection lists WORKING
and ready PENDING actions, blockers and waiting dependencies:
CONTINUE, REVIEW_BLOCKERS, or REVIEW_EXIT. A successful read is not
permission to stop. See [phase-wide continuation](../.agents/skills/task-resume/references/continuity.md#continue-independent-work).

Task states are PENDING, WORKING, BLOCKED and RECORDED. RECORDED only records a claimed result and reference, never product acceptance. Publish each revision exclusively; reconcile divergent copies through Git/PR. No distributed claims, automatic native replay, remote sync or proof of evidence authenticity.

## Verification toolbox (v0.3)

```sh
python3 dev/bwdev --json verify plan
python3 dev/bwdev --json verify run bwdev /tmp/my-check-evidence
python3 dev/bwdev --json verify inspect /tmp/my-check-evidence
```

Plan uses actual merge-base, committed, staged, unstaged and untracked paths. A missing base means conservative full scope. Only explicit registered source checks run; no native mutations or CI calls. Local PASS on a dirty tree remains UNBOUND. Inspect compares the observed clean HEAD, not evidence authenticity. Use the normal CI and installed/native contract for acceptance. The output digest is recorded; v0.5 can retain a private local diagnostic log with --retain-log. Never publish raw logs blindly.

## CI/CD iteration and diagnosis

The [CI/CD developer tools](../docs/development/CI_DEVELOPER_TOOLS.md) guide contains direct, optional commands for canonical Make check groups, conservative source planning, native lane/build inputs, exact original run/job/attempt reporting, and sanitized API metrics. The commands work from an ordinary checkout or an owned Box; they do not manufacture hosted acceptance. For a historical run use the exact source and run ID, not the latest PR head.

## Learning toolbox (v0.4)

Historical learning records are optional evidence. Use `bwdev learn --help`
for explicit review of an existing inbox. Keep original evidence; a recorded
review status does not establish independent utility or confer authority.
[Preserved learning toolbox reference](https://github.com/vanishs/boxweave/blob/048cba2042fdf65906c5d65e26e6421ba6cf47ea/dev/README.md#learning-toolbox-v04).

## Demand-driven evolution (v0.5.1)

Only when explicitly authorized, review the relevant evidence and choose a
bounded improvement. Prefer the host's existing task tools and Git/PR
records. No learning or implementation episode is needed for ordinary
development. Existing local histories remain readable.

### Residual opportunity review (v0.7 V1a candidate)

[Preserved optional residual review protocol](https://github.com/vanishs/boxweave/blob/048cba2042fdf65906c5d65e26e6421ba6cf47ea/dev/README.md#residual-opportunity-review-v07-v1a-candidate).
No new mandatory metadata or evaluation for ordinary work.

### Durable decisions and improvement episodes (v0.7 V1b/V2 candidate)

[Preserved optional episode protocol](https://github.com/vanishs/boxweave/blob/048cba2042fdf65906c5d65e26e6421ba6cf47ea/dev/README.md#durable-decisions-and-improvement-episodes-v07-v1bv2-candidate).
Existing explicit selections, revision checks and evidence retain their
meaning; they do not automatically dispatch or establish product acceptance.

### Offline transfer preparation (candidate)

With a reviewed Python checkout, prepare a bounded manifest and exact
exclusive-create requests without network dispatch:

    python3 dev/transfer_plan.py plan --source SOURCE --output NEW_LOCAL_DIR --box BOX_UUID --target /tmp/NEW_FILE --work-ref WORK --transfer-ref UNIQUE_TRANSFER

Source is nonempty, up to 4 MiB, with 1..40960-byte parts (at most 128).
The output directory must not exist. Keep the original canonical bundle
in a trusted local durable filesystem; request JSON and readback pages
contain source bytes, not safe to commit indiscriminately. Each action
has a stable key and exact path. Read current canonical status, never
a saved NOT_SUBMITTED snapshot:

    python3 dev/transfer_plan.py assess BUNDLE

Before EVERY connector dispatch, including assembly, atomically append
and fsync its exact intent (expected revision from current assess):

    python3 dev/transfer_plan.py begin BUNDLE --expect N --action ACTION

Only a newly returned DISPATCH_INTENT_RECORDED permits the caller, with
existing authority, to send that exact request once. The helper never
dispatches. A concurrent claim, failed/uncertain begin, interrupted
caller or missing receipt must be reconciled using the original key
and actual original Operation, never begin again or use a stale output.
Use the returned request file only for this immediate dispatch; confirm
its SHA256 against the returned request_sha256. Preserve the original
receipt before independent readback. Append the actual receipt and/or
readback (not a replacement snapshot):

    python3 dev/transfer_plan.py record BUNDLE --expect N --action ACTION --receipt RECEIPT_JSON

Receipt fields: idempotency_key, operation_id, state, pages, exit_code.
Use UNKNOWN with no invented Operation ID, pages or exit code if the
original response is unavailable. Record observed success before or
with readback; only assembly uses actual guest exit code. Reconcile via
original Operation or manual owner review if no original receipt can
be recovered; no reset to NOT_SUBMITTED, no automatic retry. Missing or
changed history fails closed; legacy assess MANIFEST JOURNAL is refused.
A copied/relocated bundle is not a new dispatch authorization. This
local journal is not a distributed lock, tamper-proof storage or native
power-loss proof. Keep actual original bundle, do not restore an older
snapshot or copy it into a competing writer. No API credentials, network
client or new MCP Tool.

Only after all part and manifest receipts and bytes match, durably begin
the assemble action, then invoke the same reviewed helper in the owned
guest once via a short explicit argv with the returned exact key/path:

    python3 /REVIEWED/CHECKOUT/dev/transfer_plan.py assemble EXACT_GUEST_MANIFEST

The assembly uses verified ordered parts and exclusive same-directory
hard-link publication; it never replaces or removes the final target or
original parts. Existing files and unsupported publication fail closed.
Observe actual guest exit zero, independently read every final page, and
assess again. VERIFIED_READBACK means supplied bytes and receipts match,
not authenticated remote evidence or native crash/power-loss proof.
The helper cannot establish authority, remote persistence or independent
utility. Manual fallback: [Box skill](skills/box-development/SKILL.md).


### Remote transfer composition (candidate)

The original offline commands remain valid. On remote connector surfaces
with expensive guest Exec round trips, a fresh claim can emit the exact
canonical request bytes in its original JSON output:

    python3 dev/transfer_plan.py begin BUNDLE --expect N --action ACTION --emit-request

After an actual original successful effect and full independent MCP
readback, stage the receipt JSON via exclusive create. If that receipt
creation is verified and the adjacent next action is authorized, use:

    python3 dev/transfer_plan.py advance BUNDLE --expect N --action PREVIOUS --receipt RECEIPT_JSON --next-action NEXT

This appends a verified receipt at N+1 and then attempts a distinct,
fsynced claim at N+2. It is not an atomic multi-action transaction.
An interruption between the two leaves READY for the next action;
after the claim it leaves RECONCILE. A nonverified receipt returns
ADVANCE_NOT_READY and no claim. A stale revision or competing writer
fails closed. Do not retry advance against a guessed revision.
Only a freshly admitted, successful original control Exec with both
complete streams and a matching claim/request digest can authorize the
explicit next call. A duplicate control response is never permission.
Preserve original control and effect IDs and keys. The planner does not
call MCP, authenticate supplied receipts, or confer authority.

Use the authorized MCP tools directly with the Python planner. Retain the
original request, admission Operation and nested Tracking ID, exact Box/work
identity, expected journal revision and independent readback. Never reconstruct
a missing admission from matching bytes or another Operation. Stage verified
receipt JSON via exclusive create before recording or advancing. For final
assembly, stage the ordered independent MCP readback pages in the bundle,
then use record-assembly-pages with the original Operation and observed
guest exit code. Missing, extra or invalid pages fail closed. Preserve
original UNKNOWN effects and never replay an uncertain mutation.

The experimental client-side JS template and its Node test wrapper were
retired by explicit owner decision. Python remains the BDH script system.
Historical transfer measurements and both REOPEN decisions remain evidence,
not current client guidance or established utility. See the
[historical V4c report](../docs/history/development/BDH_V07_V4C_IMPLEMENTATION.md)
and [original template at the pre-retirement commit](https://github.com/vanishs/boxweave/blob/ecc2b42a3c6356859e9eab76a3196cf7ac3b67c7/dev/examples/TRANSFER_REMOTE_STEP.js).

## Integrated workflow (v0.5)

If an explicitly chosen local workflow is useful, these commands compose
existing observations. Ordinary development can use Git/PR and direct checks.

```sh
python3 dev/bwdev --json start --profile development --path internal/install
python3 dev/bwdev --json start --profile development --spec dev/examples/TASK_SPEC.json --history /tmp/my-history
python3 dev/bwdev --json status /tmp/my-history
python3 dev/bwdev --json resume /tmp/my-history --checkpoint /tmp/my-checkpoint.json
python3 dev/bwdev --json eval
```

Start reports selected assets, environment observations and a verification
plan. Environment review does not prevent an explicitly requested local task
history from being created; it does not certify missing native capabilities.
Historical learning appears only when requested. Resume/status can summarize
existing task history with or without a checkpoint. They do not replay effects.
Known unresolved originals still require independent reconciliation.

Finish without structured feedback produces an advisory summary, identifies
missing optional records under `not_supplied`, and reports `SUMMARY_ONLY`
rather than claiming protocol closure. Actual conflicting evidence, known
unresolved outputs and unfinished tasks remain visible. An explicitly selected
legacy structured protocol (work history or legacy learning flags) retains
its consistency and closure requirements. Use --export for an optional
private local JSON handoff. None of these summaries establishes product
acceptance or grants merge permission.

Use the current commands above or CLI help for the installed checkout.
The [environment profiles](profiles.json) are optional observations for a selected workflow, not installers or universal functional-acceptance gates. Differing environment observations should guide diagnosis of an actual failure, not invalidate a passing test of the same supported behavior. Apply [AGENTS.md](../AGENTS.md) to authority and actual product preconditions. Use [Eval cases](evals/README.md) when changing the harness.

## Start, continue, finish

For an explicitly selected harness workflow, use start/resume/status/finish as appropriate. These commands observe or record work; they do not authorize new effects, require new improvement tasks or decide release acceptance. Ordinary tasks can use direct source checks and a concise report instead. Use the scope and completion guidance in [AGENTS.md](../AGENTS.md).

## Workflow profiles

Select a profile only when using the CLI. Match the actual environment and task risk; no profile grants new authority.

## Local commit batches

Reuse the authorized workspace across slices. Follow the [fast development
policy](../docs/development/AGENT_WORKFLOW.md#fast-development-strict-acceptance)
and [committed batch candidate](skills/verification/SKILL.md#committed-local-batch-candidate).
The verification mode checks a clean exact local range without network access.
The optional [manifest-only route](skills/verification/SKILL.md#manifest-only-delivery)
compares Git objects independently of the worktree. Exit 3 reports a
delivery limitation after passing local checks, with the exact-tree record
retained; ordinary JSON is returned if only framing fails. Normal Git and
direct tests remain valid alternatives. The helper does not decide which
product checks or CI are mandatory.
