# BoxWeave Development Harness (BDH) — toolbox and workflow

Optional BDH CLI reference; use the current checkout's command help and relevant canonical Skills. Ordinary Git, native tools and direct checks are valid alternatives. Historical protocols below are opt-in compatibility routes, not active tasks.

## Skill-native entry

Select only relevant canonical skills: [Box development](../.agents/skills/boxweave-dev-environment/SKILL.md), [MCP development](../.agents/skills/boxweave-mcp-development/SKILL.md), [verification](../.agents/skills/boxweave-verification/SKILL.md), [CI optimization](../.agents/skills/boxweave-ci-optimization/SKILL.md) and [task resume](../.agents/skills/boxweave-task-resume/SKILL.md) for repository work. For ordinary product workloads and live runtime symptoms, see the [two independently portable product skills](../docs/getting-started/AGENT_SKILLS.md). The [explicit BDH optimization entry](../.agents/skills/boxweave-bdh-optimization/SKILL.md) is only for an owner request. The [explicit DuoDiscover entry](../.agents/skills/boxweave-duodiscover/SKILL.md) is a separate owner request for one bounded optimization round. Clients with repository skill discovery can select them when relevant; a GitHub/MCP-only agent can open the same links directly. Claude locators delegate to the canonical files. Real client activation depends on the client and permissions. The legacy skill bodies remain at their original paths for history, not as additional default instructions.

## Universal entry

Use the current [repository guidance](../AGENTS.md) and relevant source.

### Nested development is a normal workflow

Start with [Develop BoxWeave](../docs/development/README.md) for source, environment and candidate setup. Use the [development autonomy](../AGENTS.md#development-autonomy), [nested BoxWeave](../docs/getting-started/NESTED_BOXWEAVE.md), [layer-relative nesting](../docs/design/NESTING.md) and [nested test results](../docs/verification/NESTED_BOXWEAVE_RESULTS.md) guidance. No separate harness approval is needed for ordinary authorized lab work.

### Separate current work from historical learning

Historical learning and work records are evidence, not assignments. Ordinary local failures are diagnostic facts, not new product constraints.

## Lightweight feedback (optional)

Reuse an existing PR, CI, Operation or source result when it exposes a material reusable improvement or correction. No feedback step is required for ordinary tasks. See [evidence-based maintenance](../.agents/skills/boxweave-bdh-optimization/references/evidence-and-candidates.md#selected-evidence-projection) for an optional read-only `bwdev signal` projection and its limitations. It does not scan or write the legacy learning store.

## Explicit BDH maintenance

Ask the Agent for `BDH优化` or `BDH optimization` to make comparable work easier for the next Agent without lowering acceptance standards. The [canonical optimization skill](../.agents/skills/boxweave-bdh-optimization/SKILL.md) reviews the available session for repeated effort, mistakes and corrections across BOB, Skills, BDH, standalone tools and guidance. It selects useful changes, verifies the motivating cases and delivers through normal Git/PR review. No change is valid. This is not an automatic background task or permission to change product behavior, weaken gates, run live effects or merge.

Narrow the request in ordinary language, for example `BDH优化，只针对BOB` (BOB only), `BDH优化，重点降低Token消耗` (prioritize token cost) or `BDH优化，只调查不修改` (findings only, no edits or PR). The Agent must respect the actual request even when the optional locator does not recognize a phrase.

`python3 dev/bwdev --json context --query 'BDH optimization, BOB only, read-only' --compact` only locates the Skill and preserves recognized qualifiers in `optimization_hint`. It never reads a conversation or executes the workflow. Native client discovery varies; point the Agent to the canonical file if necessary. See [bounded review examples](../.agents/skills/boxweave-bdh-optimization/references/optimization.md) for optional scope checks with `--expect-head` and `--require-clean`.

## Explicit DuoDiscover round

Ask the Agent for `DuoDiscover` to run one bounded autonomous optimization round over the reviewed [objective families](../.agents/skills/boxweave-duodiscover/references/families.json). The agent discovers the workload and freezes a round contract before any candidate edit. Questions, quotations and status queries stay read-only. This instruction is independent of BDH优化. Lookup locates the Skill; it does not start a round, merge a PR or change ordinary development.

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
For targeted bilingual discovery, use `context --query '测试失败' --limit 3 --compact` or the detailed default. `--all` remains strict; a targeted query reports missing references and returns valid remaining assets with REVIEW_REQUIRED. Do not interpret partial discovery as complete inventory. Query-only discovery assumes the current BoxWeave context unless the query explicitly points elsewhere; it is not general intent detection. Prefer known paths or explicit `--path` when the scope is already known. An empty result is valid; do not use BoxWeave recommendations for an unrelated project merely because a generic technical term matches.
Use `checkpoint capture` and `checkpoint check` with the
[template and example](templates/CHECKPOINT.md); persist the local checkpoint
through an authorized remote branch or PR. The commands do not claim native
readiness, automatically resume work, or replace existing gates. For an explicit
checkpoint review, use `checkpoint check FILE --expect-work-ref ACTIVE_REF
--expect-repository OWNER/REPO` with identities obtained from the current task,
not copied from the checkpoint. See [task continuation](../.agents/skills/boxweave-task-resume/references/continuity.md).

Run focused tests with `python3 dev/harness/check_runner.py 'test_bwdev*.py'` (or make test-bwdev).
Run the applicable checks at the relevant integration/acceptance boundary; ordinary local iterations can use focused tests. The optional `verify plan` also selects existing BOB, installer/uninstaller, release and native-preflight regression groups for affected script inputs. These are advisory source checks, not a hosted acceptance decision.

## BOB source-side discovery, planning and report review

The optional `bwdev bob` entry locates existing development tools and reuses
the existing MCP profile planner and acceptance report indexes. It does not run live tests, change a Host,
transfer credentials, or establish installed acceptance.

```sh
python3 dev/bwdev --json bob catalog
python3 dev/bwdev --json bob mcp-plan smoke
python3 dev/bwdev --json bob mcp-plan affected --tag file
python3 dev/bwdev --json bob mcp-report RUN_A RUN_B
```

The catalog reports which entrypoints and guides are present in the checkout,
including the local composition CLI, nested [lab tools](../docs/development/LAB_TOOLS.md),
typed MCP workflow runner and
[offline native preflight](../docs/development/CI_DEVELOPER_TOOLS.md#offline-native-preflight).
Planning returns the existing profile plan plus observed local source identity,
status and evidence kind. Use the original maintained tools for their actual
supported work, with their own authorization and evidence requirements.
The optional typed [MCP workflow composition](../tests/mcp/README.md#typed-workflow-composition)
reuses the existing scenario runner for file and Artifact stages. No
persistent BOB state or mandatory BDH step is needed.
Report review reads the existing index.json for each explicitly selected run,
compares selected cases and summarizes recorded source, verdict, stage calls
and duration. It does not inspect credentials or resume work. Counts exclude
activity not reported by the original stages; owner shell actions are unknown
unless independently observed. Recorded PASS is not newly verified live PASS.
Focused regression: `python3 dev/harness/check_runner.py 'test_bwdev_bob*.py'`.
An offline plan or a locally present script is not proof of native readiness.

## Local workspace and maintenance composition

The optional `scripts/bob_local.py --help` exposes reviewed local Git bundle
preparation, exact clean source checks/build, and private evidence indexes.
`workspace` reuses the selected nonempty Python checks and the existing
candidate build/SQLite smoke recipe with the repository's Go pin. It does
not publish or install a candidate. The resulting binary, matching wrapper,
source and digests can be carried using the existing transfer tools.
`maintenance-observe` reads the expected installed build, install/upgrade
status and maintenance Doctor. `maintenance-plan` invokes only the matching
read-only install, upgrade, retirement or retirement-resume plan. The raw
native review remains in the private evidence directory; a returned plan is
not approval or proof of readiness. Actual Apply, Recover and Resume keep
their existing operator and exact-original contracts. These local adapters
are distinct from the authorized MCP connection; no inherited authority.

The local `maintenance-triage` entry compares an explicitly selected saved
Doctor observation and up to four installed-context plans against exact
clean installed and candidate source checkouts. It recognizes the current
literal capability source contract, historical state-layout marker and
missing-original diagnostics. A Project policy `MATCH` belongs to its
installed version; it does not prove compatibility with a newer candidate.
The `maintenance-plan --kind project-repair` adapter invokes only the
installed version's existing read-only repair plan. Neither command changes
native policy, starts a transaction, performs repair or confers authority.
The comparison is advisory, not proof of live state or independent same-host
identity; use current native review before effects.

Use `bob_local.py maintenance-preflight` to compose a successful workspace
build receipt, exact candidate source and verified wrapper/binary bytes with
the existing native read-only install or upgrade plan. Upgrade additionally
requires the exact installed source and a current installed observation.
For a historical predecessor requiring documented cold Project preparation,
explicitly select `--kind upgrade-preparation` (with exact installed source)
or the corresponding terminal pipeline action. The direct
`maintenance-plan` variant requires the exact distinct installed commit.
The adapter checks the installed Project and build, observed stopped state
and IDLE Forward status before invoking the candidate's existing preparation
plan. An active or unverified controller or a non-IDLE original stops the
stage without invoking that native plan. It never pauses/restarts services,
applies Project policy, or treats a policy MATCH as an upgrade result.
This action is explicitly selected, never an automatic fallback from a
refused upgrade or retirement. See the historical preparation procedure in
[Doctor and Recover](../docs/process/DOCTOR_RECOVER.md).
The evidence index links each original stage and advisory diagnosis; a
returned plan remains REVIEW_REQUIRED. `mcp_lab.py continue-review` binds an
existing journal to the expected run ID, and optionally reads its original
Operations through the existing authorized read-only client with explicit
Project and installed commit. It separates missing receipts, UNKNOWN,
in-progress originals and recorded completion from live postconditions.
The `mcp_lab.py recovery-review ORIGINAL_ID` entry additionally calls the
existing native recovery inspect mode against an explicitly bound Project
and installed commit, and projects the disposition, claim state and native
next-action kind. It does not apply the suggested effect.
None of these interfaces replay original effects or authorize recovery.

### Portable source receipt

`bob_local.py bundle-export --root ROOT --commit SHA --output-dir NEW_DIR`
exports the exact clean, non-shallow checkout's HEAD and reachable history as
`source.bundle`, with `index.json` recording the source commit/tree, size and
SHA-256. Transfer both files by the existing authorized native copy or other
applicable transport. On the recipient use `bundle-import --receipt RECEIPT
--receipt-sha256 REVIEWED_SHA --bundle RECEIVED_BUNDLE --commit SHA
--output-dir NEW_DIR`. It checks the actual receipt and bundle bytes and
prepared Git tree, not the sender's filesystem paths. A receipt digest
is an identity binding, not an independent signature or transport grant.
No overwrite or implicit network checkout is performed.

### Portable candidate receipt

`bob_local.py candidate-export` accepts an exact clean source checkout,
successful original workspace build receipt and its reviewed SHA-256.
It emits a portable receipt for the already-built binary and matching
source wrapper. Transfer the binary and receipt through the existing
authorized file transport. `candidate-import` takes the reviewed receipt
digest, explicit received binary path and matching local source. It
verifies bytes, commit/tree, version, architecture and wrapper digest,
including the canonical checkout launcher and authoritative core (or exact
historical embedded render) when present, then makes an exclusive private
copy without executing it. A checkout-wrapper digest is not a standalone
Release installer digest. Historical inline-installer receipts remain valid
for their exact source; a receipt missing a required core identity is not
valid for a core-backed source. Reissue evidence from the exact build instead of editing receipts.

The typed `candidate-export` stage references an earlier successful
workspace build with `build_from`; `candidate-import` accepts the reviewed
receipt, receipt_sha256 and binary paths. Terminal maintenance preflight
can reference the imported stage with `build_from`. Its evidence identifies
received bytes separately from local build proof. Receipt hashes are not
signatures, release provenance or maintenance approval. No lifecycle
effect is performed by import.

### Explicit local lifecycle execution (development)

The same optional CLI exposes a typed `lifecycle-plan`, `lifecycle-apply`
and `lifecycle-inspect` interface. Initial adapters cover exact fresh install,
empty scoped retirement, normal reviewed Drain, forward upgrade, Project policy repair and issue-bound recovery. Use an
exact matching clean source checkout;
fresh install and upgrade require the verified candidate binary and SHA-256;
upgrade also binds the exact predecessor with --installed-commit.
The plan runs the existing read-only native wrapper, stores its private log
and binds the exact source, wrapper, binary, Project and native plan bytes
in `review.json`. The retirement binding also records the checkout
uninstaller core. Previously recorded reviews lacking the required core
identity remain historical evidence; obtain a fresh review before any new
execution, never rewrite or replay an original. Review the original native
plan and its effects. The
receipt SHA-256 identifies the review; it is not approval.

An authorized local caller can explicitly select `lifecycle-apply --kind
install|retirement|upgrade|project-repair|recover-issue --root ROOT --commit COMMIT --project PROJECT
--output-dir REVIEW_DIR --receipt-sha256 SHA --approve-local` after that
review. This dispatches only the matching documented native apply, with its
original exact review checks. The explicit approval must come from the
authorized caller; the read-only pipeline cannot grant it. The result
records native exit and bounded postconditions. Inspect the same directory
after interruption; do not replay an uncertain effect. Normal reviewed online Drain validates its separate archived handoff. Exceptional offline retirement, resume and arbitrary shell commands are not implemented by this execution adapter. Native operator workflows remain intact.

Issue-bound recovery uses `lifecycle-plan --kind recover-issue --original OPERATION_ID` against the exact installed source. Supply `--issue ID` to select an exact issue, or omit it for a current scoped Doctor lookup that refuses ambiguous or non-retained originals. Apply requires
the separately reviewed receipt, explicit local approval, reviewer and
distinct recovery key. The original native JSON is passed unchanged to the
native CLI. Expired or unsupported reviews refuse without dispatch. A
`DURABLE_REVIEW_VERIFIED` result records the native durable postcheck, not
independent Native settlement or a successful original effect. Follow the
same original Operation and Activity with an independently authorized client.
Use the read-only `recovery-observe --review-dir REVIEW_DIR --receipt-sha256 SHA
--output-dir NEW_EVIDENCE_DIR --token-file EXISTING_AUTHORIZED_TOKEN_FILE`
(or `--token-env` with an existing authorized environment variable).
The helper verifies the exact recorded local intent and successful durable
postcheck, then reads the original, separate recovery and Activity evidence
through the existing loopback client without mutation authority. It writes
private independent observation records in the new directory. Expiry of the
original approved plan does not prevent reading its historical receipt, and
does not authorize another Apply. `INDEPENDENT_DURABLE_RECOVERY_VERIFIED`
requires matching scoped original identity, exact recovery link and disposition,
claim protection, Activity provenance and audit. Missing or inconsistent
evidence requires review. Native live poststate and restored new work remain
separate checks; a reviewed closure preserves UNKNOWN. No credential issuance.

For an independently authorized file Artifact recipient, the typed
`artifact-handoff` pipeline stage binds project, expected_commit, artifact_id,
size and sha256, uses the existing Artifact reader and verifies the local
published bytes. A read-only pipeline requires an explicitly configured
client but not mutation or disposable-workload flags. No new credential
issuance or transport path is added.

The terminal `lifecycle-review` pipeline stage produces the same
`review.json` receipt accepted by `lifecycle-apply`; build or imported
candidate receipts feed fresh install and upgrade. For installed retirement,
Project repair and issue recovery the build reference is null. The manifest
does not contain approval, reviewer or recovery key. A ready effect stops at
review; a verified no-change Project repair completes without dispatch.

## Composed development pipeline

The optional `scripts/bob_local.py pipeline-catalog` describes typed stages.
`pipeline-plan MANIFEST` validates the exact source and ordered dependencies
without connecting. `pipeline-run MANIFEST --plan-sha256 SHA --output-dir NEW_DIR`
reuses source-bundle export, source preparation, workspace checks/build,
MCP file workflow, independent-recipient Artifact delivery, recorded
continuation review, native-lane description and terminal maintenance or
lifecycle review. An MCP stage uses one explicitly configured existing
authorized loopback client; only the mutating workflow requires the
disposable-fixture opt-in. No connection is inferred from the source checkout.
Native lane description is plan-only and does not relax hosted-runner gates.
A `source-prepare` stage refers to an earlier `source-bundle` with
`bundle_from`; `workspace-from-source` refers to an earlier preparation with
`source_from`. The prepared checkout must match the original commit/tree.
The build receipt is passed directly to preflight; native maintenance review
stops the pipeline. The manifest contains no credential or approval fields.

`pipeline-inspect --output-dir DIR --plan-sha256 SHA` validates stored intent
and result records, receipt digests and the actual MCP workflow journal bytes.
Older unbound journal records remain historical evidence, not resume inputs.
For a terminal lifecycle review it also projects any existing separately
recorded local execution, checking the action, Project, source and original
review receipt identity. This is historical execution evidence, not a new
native observation or an approval; the pipeline's original review verdict
remains unchanged. An incomplete execution is explicitly unverified.
An incomplete intent is an
inspection boundary, not permission to retry. This is recorded evidence,
not live postcondition proof. Existing independent module entrypoints remain
available. Use `pipeline-run ... --stop-after STAGE_ID` to pause at a successful
nonfinal stage, then `pipeline-resume MANIFEST --plan-sha256 SHA --output-dir DIR`
to execute only the exact unstarted suffix. The explicit pause record binds
the completed prefix receipts and remaining stage IDs. A directory lock
serializes active runs and inspection; the intent is persisted before each
stage. Resume revalidates the exact source and manifest, existing receipt
digests, and original adapter prerequisites. Missing intent alone is not
a pause authorization; partial or failed stages require original evidence
review, not automatic replay. Paused status is not a completed pipeline.

Actual native lifecycle Apply/Recover/Resume require their original
contracts and are not executed by the current stage set.

## Documentation audit

Use the optional, offline Python helper only when it helps review a documentation change. No installation, token, network request or new CI/hook gate is needed.

```sh
python3 dev/doc_audit.py
python3 dev/doc_audit.py docs/design/MCP_TOOLS.md README.md
python3 dev/doc_audit.py --include-history --json
```

Default scope is tracked current Markdown (historical archives, all five retained original skill bodies and exact-path historical records are excluded). Explicit files/directories narrow the report; duplicate prose is compared against current documents. Use `--include-history` to include archive links in a broad review. Historical material is checked for links only, not current-fact drift. Untracked files are not silently included.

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
permission to stop. See [phase-wide continuation](../.agents/skills/boxweave-task-resume/references/continuity.md#continue-independent-work).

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

Retained explicit compatibility only; not a normal development route. Prefer Git or the current [native transfer guidance](../.agents/skills/boxweave-dev-environment/references/source-transfer.md). The unchanged planner and its tests remain available for a specifically justified comparison or recovery of an existing original bundle. Use actual current admission and recovery contracts.

For the original complete procedure, see the [retained toolbox snapshot](legacy/p2/README.md.original.txt) or the [original offline procedure](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/dev/README.md#offline-transfer-preparation-candidate). The snapshot is historical, not current authority.

### Remote transfer composition (candidate)

The same [retained original procedure](https://github.com/vanishs/boxweave/blob/e17381e4b21fde0116210bcb7b6bd02aa575de82/dev/README.md#remote-transfer-composition-candidate) explains the legacy journal and remote composition. Both independent REOPEN decisions remain evidence. Do not initialize a new bundle just to follow the old procedure; use the current native capability when appropriate. The old JS template remains historical at its original [pre-retirement revision](https://github.com/vanishs/boxweave/blob/ecc2b42a3c6356859e9eab76a3196cf7ac3b67c7/dev/examples/TRANSFER_REMOTE_STEP.js).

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

Use start/resume/status/finish only for a selected harness workflow. See [AGENTS.md](../AGENTS.md) for scope and completion.

## Workflow profiles

Select a profile only when using the CLI. Match the actual environment and task risk; no profile grants new authority.

## Local commit batches

Reuse the authorized workspace across slices; follow the [fast development policy](../docs/development/AGENT_WORKFLOW.md#fast-development-strict-acceptance) and [current evidence guidance](../.agents/skills/boxweave-verification/references/evidence.md#retained-helpers-use-only-for-a-concrete-gap) for optional committed batch and manifest-only delivery. Exit 3 denotes delivery limitation after passing local checks. Historical command details remain in the [retained verification reference](skills/verification/SKILL.md#committed-local-batch-candidate).

### Disposable UNKNOWN fixture workflow (P5)

The `boxweave_lab` build tag is for dedicated disposable acceptance
installations only, not published candidates. Its build-info has
`unknown_lab_enabled: true`; default builds omit the marker and cannot
invoke the lab routes. The ordinary exact release candidate check rejects
the marked build. Enrollment requires an empty verified Schema 9
installation, inactive controller, existing authorized direct actor and
explicit root-local review. Only fresh, stopped, actor-created fixture
Boxes in that installation qualify (at most three); no existing ordinary
workload can be enrolled. The root-owned volatile enrollment expires
after one hour or reboot, and each native review after two minutes.

The local lab-only commands are `lab-unknown-enroll`,
`lab-unknown-inject` (USER_CLI), and `lab-unknown-developer` (DEV_TOOLS).
They use distinct review/apply steps and explicit approval. The initial
fixture actions are box_start, box_stop and box_restart; a synthetic
UNKNOWN never dispatches the requested native action. The reason is a
bounded code, not proof or authorization. Same-key replay returns the
original identity, while a changed payload or source conflicts.

For already-authorized BOB work, `scripts/bob_local.py --help` lists the
typed `unknown-lab-*` receipt routes: enrollment plan/apply, fixture
creation, injection plan/apply, recovery plan/apply and new-work
verification. Use the exact prior review/fixture receipt and SHA-256;
the adapter derives the original Create/UNKNOWN/recovery binding. The
existing authorized MCP client is used for creation and observation.
Explicit local review and separately authorized service stop/start remain
required; the helper does not issue credentials, operate arbitrary
workloads or automatically approve a mutation. The original UNKNOWN
remains historical and released after closure, while independent new
work must succeed and be observed natively. Source tests do not establish
installed-lab acceptance; that is the P6 witness.
