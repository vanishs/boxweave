# v1 repository standards, commit gates and merge protection

This document separates fast development feedback, actual Git hooks, required GitHub checks and release/native acceptance. See [AGENTS.md](../../AGENTS.md). Historical phase names and dated witnesses do not create additional gates for unrelated tasks.

## Development checks

Use relevant commands while editing; the full applicable suite is an integration/acceptance boundary, not a requirement before each local commit. Reuse valid exact-input evidence and avoid repeating a suite immediately before an installed hook runs it on unchanged inputs.

| Scope | Useful checks |
| --- | --- |
| Changed Go code | gofmt, focused go test packages/cases; affected race/CGO tests |
| Source integration | make verify, plus applicable complete quality-gate and specialized checks in current workflows |
| Changed text/config | python3 scripts/check_format.py, git diff --check, git diff --cached --check; YAML parser and shell syntax where applicable |
| Candidate distribution | Exact source, version, both architecture builds, manifest, real SQLite/CGO smoke and relevant tests |
| Installed/native behavior | Appropriate authorized native fixture and independent observations for affected assertions |

The optional make hooks command installs the tracked repository-local hooks. If installed, pre-commit checks staged format/whitespace and pre-push runs the configured verification. Those are local checks, not server-side protection; connector/API commits do not execute them. Use appropriate verification for the actual change and retain the required GitHub gate. See the [Makefile](../../Makefile) and [workflow](../../.github/workflows/quality-gate.yml) for current commands.

## What docs-only PRs should (and should not) trigger

The required quality-gate job runs on every PR targeting v1. Keep this status name and authoritative classification; a path filter on the required workflow can leave a PR without its required check.

The scripts/ci_change_scope.py classifier verifies the exact complete event-base-to-head PR delta, not just the last commit. For ordinary PR exclusions the same-repository event, current v1 base, checked-out head, ancestry and regular file modes must agree. For a reviewed regular text-documentation delta in the documented paths, the job runs repository formatting, changed-line whitespace and scope/hook regression checks. It does not verify prose meaning or run unrelated Go/native work. The read-only candidate workflow still runs its small scope job, skipping expensive builds/manifest. S1 retains its event conditions; ordinary PR native workflows use a separate exact whole-PR impact gate. An unknown/mixed diff, missing base, manual quality dispatch or ordinary protected/release ref is full; no documentation shortcut for a workflow/config/script change. In particular, a PR template change under .github is FULL under the current classifier. The local hook fast path follows its own staged/whole-branch scope rules; the actual authoritative GitHub PR base remains decisive.

**Stable metadata closeout exception:** on the exact same-repository journal-owned metadata PR or protected v1 push, the shared source/candidate classifier can select `STABLE_METADATA_CLOSEOUT` when the entire delta is the two regular metadata files of an already published Stable. The fetched tag, original journal receipt, exact event branch/base, Git tree and rendered files must match. PR_PENDING is supported before the writer records the PR number; MERGE_PENDING and COMPLETE cover merge/readback. Missing or mismatched evidence falls back to full CI. The required quality-gate still runs scope/hook regressions, formatting and exact event-base whitespace checks; candidate jobs report that no new candidate was built.

**Stable VERSION preparation:** the non-release Native workflow may defer its duplicate development matrix and the ordinary candidate workflow may omit speculative RC binary/package jobs for an exact journal-owned Stable VERSION-only PR. The required quality-gate, S1 and distribution source/negative checks remain full. The original same-run candidate scope decision is carried into finalize, independently of the source-scope verdict. On the exact journal-owned protected VERSION merge push, speculative RC.1 binaries may also be deferred: full required Quality and distribution source checks still execute, and the final prepared Stable build produces its own exact artifacts. Missing or mismatched event, Git tree, journal, protected identity or original merge authorization defaults to full candidate builds; rerun or manual routes are not eligible. The scope reads the actual same-repository PR event, replay-validated original intent, protected base, exact branch commit, mode and VERSION bytes; an unrelated, RC, stale, malformed or unproved PR runs the normal matrix. A deferred matrix is NOT_RUN, not native acceptance. The full actual prepared Stable release-native lanes, exact candidate proof and publication approval remain mandatory. No branch rules change.

**Ordinary PR Native impact and scheduling:** S2, installed Forward and
schema workflows trigger on every PR to v1, without PR path filtering.
For full acceptance, a successful exact-head scope job may defer only
independently reviewed regular documentation, existing independent
Python/developer/skill modifications or reviewed release-only inputs;
missing identity, diverged base, unknown paths, mixed/product changes and
changed shared helpers run the full applicable jobs. The same scope
rules apply to Draft and Ready PRs; Draft status is not an
input-independence proof. The specialty routes have a distinct reviewed
release-only exclusion set because their fixture dependencies differ.
Use repository variable `BOXWEAVE_PR_NATIVE_FULL=1` or rerun all jobs to
force full Native; no deferral is acceptance. Ordinary same-repository,
non-release first-attempt opened/changed-head synchronize PR runs share
the native workflow's PR group. Only an exact changed-head synchronize
may cancel an active original. Reopened, explicit reruns, manual,
feature, release and fork routes use distinct run/attempt groups.
GitHub may replace pending same-group work even when running
cancellation is disabled; admission is not an atomic latest-head
guarantee. Check the actual current head and required results.
Quality and distribution evidence remains independent across runs;
the non-cancelling candidate build/finalize groups and serialized
release writer are not a FIFO queue. The schema specialty workflow retains
its fresh-v10 same-layout installed proof. Forward runs fresh only;
pre-baseline release compatibility rows are NOT_RUN. Ordinary PR N2
lanes reuse the installed candidate for repeated refusal checks, with
a distinct second candidate retained in scoped-retirement for the
reviewed upgrade. The two critical lanes start independently of the optional
shared build; 11 ordinary PR lanes keep the full common fixture, while 22
retain the native/authenticated preflight and every lane-specific assertion.
Repeated common checks and historical P2/P4 advisory research omitted on
those routes are NOT_RUN, not PASS. The crosswalk must join all actual
critical, mapped and S25 producers. Controlled release and manual
development lanes retain their original common fixture requirements. Source, current security, exact-head native and
release evidence remain required. See the [baseline record](../development/ENDPOINT_FORWARD_FRESH_BASELINE_PLAN.md)
for historical reproduction and future paired compatibility obligations.

**Draft PR checks:** Draft and Ready code PRs execute the same applicable source, S1, architecture/distribution and independent non-release native suites. No Draft-only deferral or intentional red verdict. Existing verified documentation-only and release-control scope exclusions remain; unverified inputs run full checks. Use `BOXWEAVE_PR_NATIVE_FULL=1` or rerun all jobs to force native checks beyond scope exclusions. Use `BOXWEAVE_PR_SOURCE_FULL=1` to force full source and ordinary candidate scope (including disabling optional source reuse); the verified Stable-version speculative build exception remains separate. A green source gate is actual source success, not native or release acceptance. Inspect the exact current head and every applicable native lane before merge. The four ordinary PR workflows trigger on `opened`, `synchronize`, and `reopened`, not `ready_for_review`: changing Draft to Ready alone creates no new CI run. Reuse the existing actual current-head/current-base results without creating a replacement status. A new commit (including updating to the required v1 base), reopening, or an explicit rerun still runs the applicable checks. Missing, failed, stale, cancelled or incomplete evidence does not become PASS; resolve it through the normal checks and strict branch protection. Historical duplicate cohorts remain distinct, and optional previous-run evidence adoption still falls back to full checks/build on ambiguity. No branch protection or publication policy change.

Ordinary feature work uses PR checks instead of duplicate wildcard feature-push checks. The protected v1 push, original S1 feature route, controlled RC route, and historical specialized native triggers remain. Use the Quality workflow's explicit manual dispatch for source checks without a PR; the optional distribution input also runs read-only two-architecture checks on non-release refs. A manual result does not replace applicable PR/protected checks. See [CI/CD developer tools](../development/CI_DEVELOPER_TOOLS.md) for exact-head diagnostics and shared commands.

See the [historical fast-path smoke](../history/verification/QUALITY_GATE_WITNESSES_2026-11.md#documentation-only-fast-path-smoke) when investigating changes to this mechanism. A dedicated docs-only follow-up experiment is useful when the classifier itself changes; it is not a gate for every documentation task.

## Compatibility and acceptance

Native test matrices record demonstrated behavior, not an exhaustive compatibility allowlist. Use actual capabilities and product preconditions; investigate environment differences when they affect a test. Keep source, installed-native, physical/external and publication proof distinct. Do not weaken an assertion or treat skipped, failed, cancelled, stale or pending required evidence as PASS. See [acceptance](../verification/ACCEPTANCE.md).

## Server-side v1 merge rule

Live readback on 2026-12-11 (unchanged from 2026-12-04): [Ruleset #26842628](https://github.com/vanishs/boxweave/rules/26842628) is active for refs/heads/v1, requires strict/up-to-date quality-gate from GitHub Actions (integration ID 15368), a PR and resolved review threads. Approving review count is 0; bypass actors are empty, non-fast-forward and deletion prohibited. The earlier 2026-11-27 disabled observation is superseded. No settings were modified in this documentation review.

Check current settings when relevant; never bypass the actual protection or force-push. The [example configuration](../../.github/rulesets/v1-required-quality.example.json) is a reference, not an executable settings update. Historical [negative merge-gate witness](../history/verification/QUALITY_GATE_WITNESSES_2026-11.md#actual-negative-merge-gate-witness) retains its original evidence.

## Owner directive — Box-first development and functional acceptance (updated 2026-11-20 PT)

The owner clarified on 2026-11-29 that ordinary authorized functional testing does not need extra environment-only admission gates. A reusable owned Box, local checkout, VM or CI is suitable when it can demonstrate the intended behavior. Apply [development autonomy](../../AGENTS.md#development-autonomy) at any supported nesting depth. Local lifecycle administration and authenticated lab endpoints are normal scoped engineering activities. A fresh host, specific storage driver or topology is needed only when the actual assertion requires it. Do not broaden parent-host privileges or alter unrelated resources to make a test green.

An independently verified functional result counts at its demonstrated scope, including inside a reused Box. Preserve exact source/binary, actual operation/guest exit, relevant native postconditions and limitations. Use a clean native runner for assertions that need it; a mock cannot prove packet, kernel or physical effects. Preserve original UNKNOWN effects and actual refusals.

Retain useful work and clean up authorized ephemeral fixtures. Deleting a retained development workspace beyond the granted scope needs owner authority, but is not a condition for completing an unrelated task or obtaining functional PASS. A concise Git/PR handoff is sufficient when useful.

## Phase / publication gate beyond syntax

The tag-only Unified RC route is a distribution gate, not an alternative to
ordinary PR/merge checks or Stable acceptance. Exact original amd64 and arm64
producer identity, native CGO/SQLite and license smoke, package inventory,
checksums, authorization and independent public readback are required. Full
source regression, N2/S2.5 and additional product gates are NOT_RUN on this RC
route. The Stable route retains its original full-native evidence contract,
and historical release reservations retain their original requirements.
An experimental branch RC never changes Stable metadata.


Original S1–S5/S2.5 signoffs and the historical acceptance ledgers are evidence, not a second active phase queue. Current mandatory source/native/architecture and release-provenance assertions remain applicable to the corresponding candidate and must be satisfied for merge/publication as required. No source-only green check proves installed or release acceptance. Use [release operations](RELEASE_OPERATIONS.md), [versioning](VERSIONING.md) and [current acceptance](../verification/ACCEPTANCE.md).

For a typical source iteration start with a focused test; use make verify for broader integration. No mandatory BDH or duplicate full local run.

### Protected integration evidence reuse

A normal squash integration has one parent but may have the identical tree
of the accepted PR. The optional static source adapter resolves a unique
closed merged PR for the exact integration commit, original first-parent
base, same repository and identical tree. It re-observes the association
and original run after acquisition. A missing or ambiguous association,
changed source, expired artifact, changed attempt or incompatible recipe/
environment does not authorize PR evidence reuse. A verified empty PR
association retains only the existing narrow previous-push static rule.
The protected push checks its actual event delta for whitespace rather
than a potentially empty HEAD-to-origin/v1 diff. Other applicable source and exact candidate checks remain current, except the separately reviewed optional Go Race/Model reuse below; release authorization is unchanged.

### Independent Python and reviewed Go regression inputs

An exact first-attempt ordinary PR that modifies only reviewed existing
independent offline Python/developer or canonical skill text paths,
plus reviewed documentation, selects `INDEPENDENT_PYTHON`. The actual
required gate executes format, YAML, shell, full Python regression and
catalog validation when affected. Product Go tests, S1 and speculative
PR binaries are not applicable; the corresponding ordinary Native
scope checks may defer their installed jobs. A native scope verdict
is NOT_RUN, never PASS. Non-Go extension alone is insufficient;
new/shared/unknown/mixed inputs and stale or unverifiable event
identity retain full applicable checks. Python regression itself may
compile Go helpers.

Full Python discovery on Linux Actions uses up to four worker groups,
with intact module/custom-suite tasks except the reviewed independent
DuoDiscover shards. Workers claim tasks in duration-aware priority order;
optional cached timings are scheduling hints only. Every discovered task
must complete successfully with the planned test count, and every worker
must exit successfully. Local runs remain serial. This changes scheduling,
not which tests qualify for the gate. Race tests remain freshly executed
and instrumented when reuse is ineligible.

On a verified same-tree protected merge/squash, optional Go race/model
reuse additionally requires the pinned reviewed workflow, Makefile
and Go/test corpus, matching original environment and static receipt,
successful actual original named test steps and the original
`Confirm unchanged regression inputs` step. All missing or changed
evidence falls back to execution. The confirmation is conditional on
the actual verifier outcome, not its continue-on-error conclusion.
No inherited test result becomes an original producer. Python and
exact commit/version candidate builds remain current when applicable.
See the [integrated review](../development/CI_CD_INTEGRATED_REVIEW_PLAN.md#p1p2--bounded-implementation-and-original-verification).

### Independent architecture regression and exact candidate builds

On an ordinary applicable two-architecture build, uncached Go
regression is a distinct step from exact commit/version compilation,
license and SQLite smoke. On an exact protected integration of the
same reviewed PR tree, an original architecture-specific test may
be reused only with verified original run/job/attempt, actual
successful steps, artifact identity, matching reviewed recipe,
native runner environment and unchanged inputs. Missing or changed
proof, rerun and forced-full scope execute the test. No test receipt
is a binary receipt, and no inherited receipt becomes a fresh
producer. Applicable exact candidate binaries, two-architecture
manifest, prepared release validation and release-native gates
remain required. The existing on-demand prepared release fallback
and Stable VERSION exception are retained; no new publication route.
