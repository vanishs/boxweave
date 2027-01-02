# CI/CD developer tools

Use an ordinary Git checkout or an authorized owned Box. These are optional direct entry points, not new admission gates. Local checks and CI metadata are not proof of installed-native acceptance or publication. Before waiting on a saved PR check census, classify it with `python3 scripts/bob_ci_schedule.py --observation /absolute/checks.json`. Empty checks on a base that required workflows do not list are `NOT_SCHEDULED`, not pending success. Cancelled or superseded checks are `CANCELLED`, not a current failure and not PASS.

## Select the smallest check

Run relevant Make groups, for example:

    make ci-format ci-yaml ci-shell
    make ci-python
    make ci-module ci-vet
    make ci-s1-cgo ci-s1-smoke ci-s1-mcp
    make ci-distribution-probes

The normal full source integration checks are in [Quality gates](../process/QUALITY_GATES.md). Exact source-impact planning is advisory:

    python3 scripts/ci_source_evidence.py plan --base BASE_SHA --head HEAD_SHA --stage pr

Use real commit IDs. The authenticated hosted adapter alone may consume eligible original static evidence. Do not forge hosted context or substitute local evidence for required CI.

## Offline native preflight

The current N2, S25 and S2 CI jobs share their original syntax and offline
regression groups with local development. Run from any directory using
the script path from the checkout:

    python3 scripts/ci_native_preflight.py n2
    python3 scripts/ci_native_preflight.py s25
    python3 scripts/ci_native_preflight.py s2-syntax
    python3 scripts/ci_native_preflight.py s2-crosswalk

These commands do not bootstrap a Host, run an installed lane, acquire
credentials or issue native evidence. S25's Go agent build and every actual
CI lane/receipt check remain in their respective workflows. The helper
groups Python tests in one process per preflight but does not share a
mutable native fixture, bypass a failed check or add a workflow job.
For complete offline Python discovery, `make ci-python` requires Git,
Python, POSIX shell/coreutils and a C compiler/development headers for the
private SQLite WAL regression. Install these in the development environment,
not by modifying an unrelated Host. A missing compiler fails before the
long test suite.

The complete discovered Python suite uses up to four worker processes on
Linux GitHub Actions, limited by CPU affinity. Modules and custom suites
stay intact except for the reviewed independent DuoDiscover test class
with per-case temporary roots. Module/class fixtures (including inherited
class fixtures) restore whole-module scheduling. Workers dynamically
claim the next module task, prioritizing observed expensive modules;
without timing history, larger test counts run first. Unseen modules
use the median observed seconds per test as an estimate. Shared fixtures
remain within one task and each task must report its original test count.

The quality gate restores and saves an optional, runner-local timing JSON
file using the Actions cache. Its keys identify the exact ordered test
IDs of a module or DuoDiscover shard; durations are scheduling hints only,
never test results or reusable acceptance. Missing, malformed or oversized
history falls back to normal scheduling. Only successful complete discovery
writes new timings. Local runs retain serial execution and the separate
OAuth regression still runs.

For a like-for-like CI comparison, use the original quality-gate job and
its exact event/head: compare the `Complete offline Python regression
(clean runner)` step, the optional timing restore/save steps, all
`Python module` and `Python group` observations, and the final
`Python complete` count. Compare the entire quality job separately and
record other reused/skipped steps. A cold run exercises dynamic scheduling;
a warm run also uses measured costs. Do not treat estimated cost or the
worker count as observed speedup. A failed worker, incomplete task, failed
test or count mismatch fails the gate even if all other tasks pass.
The quality race target removes the Go race runtime's per-process exit
sleep without removing instrumentation or changing the test corpus.

For sealed N2 releases the local direction-guard compilation overlaps the
Ubuntu index refresh and finishes before package installation. Scoped S2.5
builds its lab client during outer bootstrap. Both jobs wait for successful
completion before using the binaries. Neither builds a replacement release
candidate or changes the required native witnesses.

## Native lane and build inputs

    python3 scripts/ci_native_modes.py list --stage pr
    python3 scripts/ci_native_modes.py describe --lane scoped-noquota --stage pr
    python3 scripts/ci_native_build.py build --profile n2-a --source "$(git rev-parse HEAD)" --path /tmp/new-dev-candidate --temp-root /tmp
    python3 scripts/ci_native_build.py build --profile install-tests --source "$(git rev-parse HEAD)" --path /tmp/new-install-tests --temp-root /tmp

Use nonexistent output paths outside the clean exact checkout. These build profiles require Linux amd64, pinned Go and CGO. They compile or smoke-check development inputs, never release assets. The original N2 and S25 native runners retain actual isolated Ubuntu 24.04 nonroot/sudo, Incus and storage prerequisites. Local fixture execution does not satisfy physical quota, native or WAN evidence. The optional same-run N3 test-binary sharing uses repository variable BOXWEAVE_PR_NATIVE_SHARED_BUILD=1 on the first attempt of an exact same-repository PR. A/B candidates remain locally and independently built. Original N3 isolated network tests still execute three times on each disposable VM. Sharing requires original successful producer/job/archive and current actual lane identity, exact source/tree, exact artifact bytes and actual compatible runtime; rejected input falls back to local compilation. Producer build-environment digests are retained as provenance, not consumer equality gates. An aggregate queued run is not a producer success: an independently observed in-progress exact lane is mandatory even when the aggregate reports queued. Only short bounded visibility re-observation is permitted; no release input or authorization is changed.

### Run one native lane during development

The separate `v1 Native development (single lane; not acceptance)` workflow is manual only. After the workflow is available on the repository default branch, select your same-repository unprotected topic branch in Actions, choose one lane from `python3 scripts/ci_native_modes.py list --stage development`, and enter its exact 40-character commit SHA as `expected_source`. The branch must use ci/, dev/, docs/, feat/, fix/ or test/. Protected branches, tags, v1 and release refs are refused. The selected revision must contain the new caller and reusable workflow. With an already authorized GitHub CLI session:

    gh workflow run v1-native-development.yml --ref TOPIC_BRANCH -f lane=scoped-noquota -f expected_source=SOURCE_SHA

No token creation, automatic dispatch, production environment or release authority is supplied. The planner binds the actual dispatch ref, commit and one known lane; the reusable workflow validates the same context and flags. It uses a fresh Ubuntu 24.04 hosted VM and the existing N2 bootstrap, local A/B/N3 builds, installed assertions and mapped single-log verification. The three PR211 lanes retain all required assertions; the independent PR-only scoped-unknown-lab lane builds a tagged disposable candidate with its own exact identity and explicit fixture reviews (see [lab workflow](../../dev/README.md#disposable-unknown-fixture-workflow-p5)); the separate optional portable MCP report remains on the ordinary PR route. There is no shared build producer, sealed candidate, canonical S2 receipt or release artifact. Only an actual successful selected lane yields DEVELOPMENT_ONLY; a skipped or failed lane is not success. It never replaces applicable full PR, protected or RC/Stable acceptance. A PR edit can independently trigger normal PR CI; the manual dispatch itself is not a full PR run.

### Build once, test independently: optional install test artifact sharing

On an eligible first-attempt PR, the optional producer compiles the original N3 test recipe once with pinned Go, Linux amd64 and CGO. The fixed-schema job-output hint binds the recipe, repository run/PR/base/source/tree/attempt and producer fingerprint. It is a negative-only prefilter: missing, malformed or foreign hints fall back before acquisition reads. It is not an authorization or a success receipt. The exact original successful producer steps, active consumer lane, immutable archive digest and manifest (including file digest and recorded producer inputs) must still match, and original job binding and source identity are re-observed before publication.

The consumer does not need to reproduce the producer's compilation. Its kernel, installed package inventory, compiler bytes, Python, UID, locale, paths or image version need not match. For the currently observed N3 executable profile, validate the pinned source Go version, Linux amd64/GOAMD64=v1/CGO build metadata, exact ELF interpreter and libc.so.6 dependency, no unexpected loader search paths or audit dependencies, and successful test-list startup with eager dynamic symbol binding (LD_BIND_NOW=1). The loader resolves the actual required symbol versions rather than comparing distro package lists or a hard-coded GLIBC version. A future executable dependency/profile change falls back safely until reviewed. The original local N2 A/B builds and all native assertions remain unchanged.

Immediately after Ubuntu package installation, before N3 execution, recheck the private same-lane acquisition receipt, manifest digest, exact source, file bytes and actual loader startup again. If acquisition or startup compatibility is unavailable, compile locally. Once any actual isolated N3 test starts, its failure remains a failure; never replace a failing native test by retrying a local binary. Each VM still executes the original three isolated N3 tests. No release or single-lane manual development inputs are shared.

Only the original first-attempt PR scoped lane also rechecks that same already-acquired install test artifact immediately before D4/N4 recovery. The original local recovery compilation uses the identical package and recipe. The recheck binds the private lane receipt, source and manifest, all file bytes and loader requirements, plus exactly the two fixed recovery test entrypoints; an unavailable or incompatible artifact falls back to local compilation before effects. Both real recovery witnesses still execute on the same independent installed fixture. No extra download, shared mutable state, A/B candidate substitution or release reuse. The separate N2_N4_BUILD_SOURCE and recovery-test-build timing report actual binary use, not acceptance. Long S2 native phases and the D4/N4 stages emit advisory timings nested inside lane-specific; never sum nested stage durations with their containing stage.

`PREFILTER_IDENTITY`, `PREFILTER_INVALID`, `PREFILTER_UNAVAILABLE`, `MANIFEST_MISMATCH` and `RUNTIME_ABI` distinguish optional refusal paths; historical `PREFILTER_ENVIRONMENT`, `PREFILTER_TOOLCHAIN` and `MANIFEST_ENVIRONMENT` remain readable in reports. The full and nine detailed environment digests remain advisory on consumers; failure to gather them does not prohibit sharing. The producer still records stable build inputs. The P2 static-evidence fingerprint and all release acceptance rules are unchanged. See the [P11 design review](CI_CD_EFFICIENCY_FOLLOWUP_PLAN.md#p11-design-review-build-artifacts-not-build-cache-keys) for rationale and acceptance scope.

For the Schema 10 baseline PR route, use the committed lane planner rather than assuming historical A/B or common-suite behavior. The two `n2-critical` lanes build locally and start after exact impact scope; the remaining mapped lanes may use optional same-run N3 sharing. Distinct candidate B is required for the ordinary PR scoped-retirement upgrade witness; the other lanes reuse A for same-candidate refusal checks. Controlled release and manual development retain their separate route. The final S2 join includes critical, mapped and S25 producers; both historical and current route shapes are supported by the reporter. See the [P8 native follow-up](ENDPOINT_FORWARD_FRESH_BASELINE_PLAN.md#native-follow-up).

The S2 local log/receipt verifier is available as scripts/pr191_s2_witness_map.py --help. Its result indexes supplied logs or declared receipts; the hosted same-run DAG verifier independently binds original job and artifact evidence.

## Parallel read-only distribution builds

On a normal PR or eligible push, and the explicit Quality manual dispatch with distribution enabled, the two existing Linux CGO architecture builds are launched independently of the canonical Quality job. Both architectures retain the exact source check, original build recipe, native Go tests and same-run artifact upload. The prebuild invocation can only build: it cannot assemble a candidate manifest, publish, or issue a release receipt. A successful prebuild verdict requires the actual complete applicable matrix success, or an independently verified scope decision excluding candidate builds (reviewed docs/independent Python or journal-owned release scope). No additional architecture builds are launched in the finalize invocation.

The final distribution invocation joins successful Quality and prebuild results, reclassifies scope and requires all three classifications to agree; missing or contradictory evidence fails rather than silently claiming coverage. It runs the original distribution-specific source probes and assembles the exact two-architecture manifest only after the join. S1 remains dependent on Quality. A direct RC invocation defaults to the complete original route, with its original job and artifact names, native dependencies, exact attempt guards and non-cancelling release serialization. No release authority is inferred from early PR artifacts.

The prebuild uses a distinct non-cancelling concurrency group; the finalization and direct RC group is retained. Speculative work may be wasted when Quality fails, and the small extra scope/verdict jobs have execution and scheduling overhead. The diagnostic reporter derives historical vs parallel distribution routes from the exact source revision. Compare actual start/completion and dependency readiness separately; neither observed execution time nor a modeled critical path is a billing or wall-time guarantee.

## Static proof eligibility and exact read reuse

Static source evidence is optional. The reviewed contiguous workflow prefix and group-specific recipe blobs are checked against exact Git source; Go race/model and architecture proof additionally require their reviewed full workflow, Makefile and test corpus. No recipe pin is inferred from filenames or updated automatically. A changed/unreviewed recipe runs the checks; it is not a prohibition on editing a workflow. The P12 scheduling-only caller revision is explicitly reviewed along with the preceding revision. The consumer still requires the original full environment and eligible exact source inputs, successful original steps, run/attempt and artifact binding. Never treat a reused result as a new executed proof. The N3 artifact-compatibility policy is separate.

The adapter prints fixed diagnostic reasons for context, checkout, recipe, input environment, no eligible source group, and different producer environment. A recipe mismatch reports only fixed tracked paths. A missing, stale or failed original falls back to actual execution. Complete counted inventories reject duplicates, short pages and changing multi-page observations. Legacy PR readers resolve retained Job aliases to their actual originals; later failure/skipped execution cannot borrow earlier success. Diagnostic run capture uses its exact run-list observation and final independent detail observation, avoiding one redundant detail GET per listed run. Prepared release acquisition retains the original invocation-local snapshot and full seal checks; no release authority or cache across transactions is introduced.

## Diagnose original CI without rerunning

Ordinary PRs run the required quality job, parallel read-only architecture builds, dependent S1 and distribution finalization, and applicable native DAG, Forward and schema checks. Draft and Ready PRs complete the same applicable source and installed Native matrices; see [quality gates](../process/QUALITY_GATES.md#what-docs-only-prs-should-and-should-not-trigger). Protected v1 and controlled RC have distinct routes. Ordinary feat/v1-* pushes no longer duplicate quality/distribution before the PR; use the Quality workflow's explicit manual dispatch when needed, optionally enabling distribution on a non-release ref. The original S1 feature push and independent historical experiments remain. Unified release/request and its protected environments remain separate and non-cancelling.

Inspect a single original run or the complete exact-head census. Replace SOURCE_SHA and BASE_SHA with actual 40-character commits and use the actual PR and run IDs:

    python3 scripts/ci_run_report.py --source SOURCE_SHA --event pull_request --pr 224 --base BASE_SHA --run-id RUN_ID --live --save-snapshot /tmp/original-ci.json

The live mode uses an existing scoped GH_TOKEN with read access; it does not obtain credentials. For a public independent diagnostic use --public instead of --live; there is no fallback between credential classes. Omit --run-id for the bounded exact-head/event run census. For push routes provide --ref with the branch name. Manual and Unified requests have conditional inputs, so the reporter does not infer a fresh release build.

A supplied snapshot can be inspected from another checkout without changing HEAD:

    python3 scripts/ci_run_report.py --source SOURCE_SHA --event pull_request --pr 224 --base BASE_SHA --snapshot /tmp/original-ci.json --summary /tmp/ci-summary.md

Raw snapshots are private by default (mode 0600); do not blindly publish them. The report verifies exact repository, run, event, source and original job/attempt census. When historical Git objects are available, it reads committed workflow routes and whole-PR scope, not dirty files. If the base/source is unavailable, route expectations stay unknown or conditional. Path expectations are advisory; GitHub path limits, fork checks and workflow inputs can affect scheduling. The report distinguishes missing, pending, skipped by scope, required skipped, failure, cancellation and reported success, preserving every observed execution and selecting the latest actual lane attempt. GitHub partial reruns may assign fresh IDs to retained job records with old execution and step times; only exact retained aliases resolve to their original job/attempt, and aliases do not count as new executions or accept new evidence. Ambiguous aliases fail closed. A live PR association change is explicitly historical, never current-head acceptance. With an explicit --pr, live capture also obtains a single sanitized current PR identity after collecting original runs. The report keeps that observed head/base relevance separate from the run's original association and result. An old snapshot cannot establish the current live PR state.

Current ordinary PR workflows run on opened, synchronize and reopened, not a status-only Draft-to-Ready transition. Reuse the real completed checks for the same current head/base when marking Ready; do not synthesize statuses or bypass strict merge checks. Historical Draft-to-Ready transitions could create duplicate original runs. Inspect explicit run IDs and current exact head/base; the census still retains all runs and reports a multi-run association as ambiguous instead of selecting an older green result. The committed path model cannot prove the historical Draft event or runtime scope override. Historical runs using the former intentional Draft failure are still diagnosed as `DRAFT_ACCEPTANCE_DEFERRED`; the actual historical FAIL remains. Current full-scope Draft runs execute the full required source gate and applicable native lanes without artificial red results. Historical scope logs can supply `NATIVE_DRAFT_NOT_RUN`. Confirm its original job/attempt and actual skips, not just a green workflow. A required skipped lane stays unproved. For final acceptance inspect the actual exact-head/base cohort, whether originally scheduled while Draft or Ready, including every applicable installed lane and the current required Quality result. For historical efficiency comparisons account for both executions; a new Ready transition alone should schedule none. Optional prior-run source/RC adoption continues to reject ambiguous run inventories.

Observed execution seconds are sums of completed non-skipped original job intervals across attempts, not billed minutes. The execution_s_by_state totals separate successful, failed and cancelled original execution; unfinished jobs remain untimed. The execution window gives first completed execution start to last completion, the union of those execution intervals, and maximum overlap of completed jobs. These are not whole-run queue or billing measures; an unfinished job is not counted in the completed execution window.

The first-attempt Quality and same-run PR native dependency models use the route from the selected committed source and observed original Job IDs. They report the latest known dependency completion, its interval from run creation, and the interval from dependency completion to actual job start. This is a modeled lower bound on readiness, not an actual scheduler admission event. Job-created-to-start is an independent, potentially overlapping interval; never add it to dependency-to-start. Unknown routes, incomplete dependencies, contradictory timestamps and partial reruns do not manufacture a ready time. Runner queue and approval wait remain null without independent scheduling/approval observations. Root jobs have no modeled upstream Job dependency. A skipped dependency has a completion observation, not an execution. Neither modeled completion nor a green diagnostic grants acceptance.

The Markdown summary lists the slowest five completed original executions per run using Job ID links, and reports supplied-log coverage, observed HTTP attempts, response bytes, signed-download bytes and legacy CLI command counts. Missing counters stay unknown. Partial supplied-log totals are not estimates for the entire run. An observed skipped, unexpanded matrix placeholder is distinguished from two absent expected architecture jobs. The older bwdev ci command remains a compact run-level interface.

## Analyze actual log observations

Retrieve the original failed job log using authorized GitHub tools. Keep it private. Extract only recognized metrics and timing markers, with the original run/job/attempt identity:

    python3 scripts/ci_run_report.py observe-log --log /tmp/original-job.log --run-id RUN_ID --job-id JOB_ID --attempt 1 > /tmp/job-observation.json

Supply a JSON array containing one such observation per original job to the report's --metrics option. The report rejects foreign/duplicate job-attempt observations; no observed metric means unknown, not zero. The original log is still the authority for the error. For standalone per-invocation metrics, extract CI_READ_METRICS lines and run:

    python3 scripts/ci_read_metrics.py summarize /tmp/read-metrics.txt

Count each original invocation once. HTTP counts are opener-level observations, not CLI command counts or all wire traffic. No raw headers, token, signed URL or arbitrary failure text is retained by these counters. The reporter also provides compact first-failed-step navigation and bounded categories; use the original log and smallest relevant test. Source tests may use dev/go_failure_index.py; native checks may use the exact lane description.

The S2 hosted crosswalk emits an advisory summary from its already-read job census after original receipt validation, with no additional API queries. It cannot turn a running consumer into PASS or change the native/release gate.

## Compare native cohorts and effective N3 adoption

Capture two explicit first-attempt PR native runs using the existing snapshot command while their exact PR/head/base association is available. Extract each original job's sanitized observation using observe-log, assemble one JSON array per cohort, and compare:

    python3 scripts/ci_run_report.py compare-native --pr 224 --base BASE_SHA --before-source BEFORE_SHA --after-source AFTER_SHA --before-snapshot /tmp/before.json --after-snapshot /tmp/after.json --before-metrics /tmp/before-observations.json --after-metrics /tmp/after-observations.json

The report matches original N2 lane names, stage timings, per-lane read counters and modeled dependency intervals, shows producer dependency-to-start and job-created-to-start intervals separately, marks different source commits explicitly and counts actual N3 adoption only when the original verified acquisition and actual N3-use marker agree. A green optional step or upload is not adoption; unavailable logs remain unknown. Verified acquisition archive bytes count only observed successful transfers, including a later pre-execution fallback; these are not total HTTP bytes. The acquisition count and log coverage accompany the subtotal. Do not add it to signed-download counters as if they were independent traffic. Historical snapshots and supplied log observations are diagnostic data, not acceptance evidence. Partial reruns are analyzed through the original report rather than this first-attempt comparison. Record sanitized fallback reasons and fixed component digests (image, system, Go, tools, packages, locale, paths); never publish raw environment values. Compare complete original cohorts and runner variability before attributing elapsed changes to an optimization. A connector returning only the first page of jobs or omitting start/completion timestamps is insufficient for aggregate runner seconds or the execution window. Use the existing exact-run reporter or an authorized paginated Jobs API acquisition, check total_count and unique job IDs, and retain the attempt identity. If complete timestamps are unavailable, record timing as unmeasured even when the workflow conclusion is successful.

## Optional owned Box development profiles and local caches

For source/diagnostic work use an ordinary user in an owned lab Box or local checkout. No privileged Incus setup is needed for Python diagnostic scripts, fixture tests or source-only Go checks. For installed-native work follow the actual [development guide](README.md) and the lane's genuine nonroot/sudo, nesting, clean-host and storage requirements. Do not run a root-only substitute for a nonroot smoke test or manufacture a hosted context. A native assertion failure is not cured by changing its execution identity.

Existing optional profiles in [dev/profiles.json](../../dev/profiles.json) distinguish development, go-source, native-lab and experiment; consult [the Box development skill](../../.agents/skills/boxweave-dev-environment/SKILL.md) for authorized lab work. No profile or harness is a prerequisite. A normal developer can reuse private user-owned Go build/module caches across local iterations with the pinned Go toolchain, keeping them outside the checkout; for example inspect their existing locations with go env GOCACHE GOMODCACHE. If isolating a toolchain or experiment, use a separate private cache directory. Do not share a mutable cache between unrelated trust scopes or let diagnostic cache settings alter hosted static-fingerprint assumptions. Local caches and test success do not replace clean-host, physical native, protected or release evidence.

Keep exact run snapshots and original logs private outside the worktree; retain portable sanitized reports and exact source/run/job/attempt identifiers. Use a complete counted inventory (including all pages); some external connectors expose only the first job page. That integration limitation is not proof of a missing BoxWeave lane or a product defect. Use an authorized complete read or supplied complete snapshot rather than inventing absent jobs. Do not switch credentials or network identities to evade read limits.

## Resume original effects

A failed or rate-limited read is not permission to recreate an effect. Inspect the original operation receipt, exact release intent/run and relevant [release operations](../process/RELEASE_OPERATIONS.md). Never automatically rerun, cancel, merge or publish based on this diagnostic. Only applicable protected gates and exact original evidence authorize acceptance.

For a squash integration, the static-source adapter now resolves the original
PR through the exact merged commit association rather than treating its
single parent as the producer. It still records only executed groups in a
new original receipt. Inspect `STATIC_SOURCE_CHECK` and original run/job/
artifact IDs; do not infer full source or release acceptance from this
optional reuse. See the [integration audit](CI_CD_INTEGRATED_REVIEW_PLAN.md).

For the bounded independent Python scope, inspect the original
`CI_CHANGE_SCOPE` reason and the separate `full`, `catalog` and
`python` outputs. `INDEPENDENT_CONDITIONAL` in a historical route
report is a possible exclusion, not proof of the actual runtime
decision. A full-source override is passed consistently to Quality
and distribution; the independent Native force control remains
separate. Go race/model source reuse requires the exact reviewed
recipe/corpus, original executed steps and actual unchanged-input
confirmation. Use the original run/job/artifact proof and source
summary; a skipped original step, optional verification failure,
unreviewed source or different environment executes normally.
No candidate binary or installed proof is supplied by these checks.

For architecture costs, use the original `Full architecture Go
regression` and `Verify native target, source version, CGO and build
exact candidate` step durations separately. The build emits
`CI_CANDIDATE_COMPILE_SECONDS` and
`CI_CANDIDATE_LICENSE_SMOKE_SECONDS`; these are nested stage
durations, not additional runner time. `CI_ARCHITECTURE_REGRESSION`
reports REUSED or EXECUTE; REUSED includes immutable original
run/job/artifact identity. The evidence read is optional and bounded,
and only the matching architecture, reviewed recipe/corpus and
environment can qualify. Inspect actual original test and retain
steps, never infer adoption from a skipped step alone. Separate
warm/cold tool caches, PR/protected candidate cost and release
RC.1 adoption from Stable/later-RC on-demand builds.

For release-read investigations, the exact required-check name
filter reduces unrelated check-run payload while retaining all
attempts, complete suite census and newest-result policy. Bound
draft effects read the exact direct Tag ref; absence before
binding remains an independently established matching-ref
inventory. Use original invocation-local `CI_READ_METRICS`
categories and distinguish response bytes, logical requests,
HTTP attempts, signed downloads and elapsed runner time.
The seven-asset offline comparison in the integrated review
does not establish a hosted release timing improvement.

### Source scope, architecture and stale-run observations

The current reporter uses the shared regular-file raw-delta parser
for modern ordinary PR scope predictions. An exact base ancestor and
reviewed modification are required for independent Python eligibility;
new/deleted code, mode changes and diverged base cannot be predicted
as independent. A docs path candidate is conditional, not proof of a
runtime scope decision; confirm the original scope outputs and actual
required/skipped jobs. Historical route predictions are advisory.

When supplied with an explicitly requested PR's observed identity,
the reporter labels SUPERSEDED_HEAD, STALE_BASE, PR_CLOSED or
FOREIGN_PR_UNVERIFIED separately from the original run verdict.
CURRENT_PR_NOT_OBSERVED indicates no independent current PR identity.
Do not use those labels to convert failure/cancellation into success.

The existing observe-log command accepts the fixed
STATIC_SOURCE_CHECK, CI_ARCHITECTURE_REGRESSION,
CI_ARCHITECTURE_ORIGINAL_RETAINED, CI_ARCHITECTURE_FALLBACK,
CI_ARCHITECTURE_RECORD_REFUSED and CI_CANDIDATE_*_SECONDS markers.
Architecture logs bind to the matching original architecture job.
The Markdown summary shows original uncached-test and candidate-build
steps separately from nested compile/smoke timings and optional
receipt state. A reported REUSED marker does not prove adoption;
inspect the original authenticated receipt and actual test step.
Fallback/refusal categories expose no raw environment or exception.
Missing diagnostics are unknown, not zero or verified reuse.

See the [integrated route disposition](CI_CD_INTEGRATED_REVIEW_PLAN.md#p5--route-concurrency-diagnostics-and-guidance-reconciliation)
for the 35-workflow inventory and measured example. Preserve
historical/manual unique evidence routes until equivalence is proven.

### P6 acceptance corrections

The reviewed native runner image is architecture-specific:
ubuntu24 for X64/x86_64 and ubuntu24-arm64 for ARM64/aarch64.
The exact image version and tool/environment fingerprints still
must match; a historical receipt refusal is not retrospectively
accepted. Do not broaden runner eligibility or automatically repin
a Go corpus on every source change. The integrated P6 review records
the explicitly reviewed MCP description-only corpus, negative tests
and the complete original #287/#289 timing comparison. A full
successful PR cohort is not necessarily faster; independent-path
and same-tree protected reuse require actual qualifying hosted
events, separate from local Git/API-shaped fixtures.
