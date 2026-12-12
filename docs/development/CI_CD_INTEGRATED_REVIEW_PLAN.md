# CI/CD integrated review — protected integration and release efficiency

## P0 — observed baseline and route reconciliation

Baseline protected v1 `f5a7e05aa154d083cc589b60aecae417e4a3a8ae`, tree
`b9d2b152b0c32e3f35f456b485554eaef8d14f69`, exact #287 accepted head
`911071eaf2230e661f76261ed34e5ed9a897091c`, same tree, original base
`110297c9bffeb84a0d086e702734e1e84d2299f6`. PR Quality
[48940408889](https://github.com/vanishs/boxweave/actions/runs/48940408889)
succeeded (9 successful, 8 conditional skipped jobs); S2 48940408942
37 success (complete paginated inventory; the earlier 30-row wrapper
was incomplete), Forward 48940408853 and Schema 48940408849 each 6 success.
The protected push [48942184210](https://github.com/vanishs/boxweave/actions/runs/48942184210)
was cancelled after 187 seconds wall time. It had executed static checks
and completed Python, Model, module checks and amd64 build; Race and
arm64 were cancelled. This is not a completed
timing comparison or protected PASS. The exact merged-commit PR API
association identifies #287, the original same-repository head/base and
merge time. The strict v1 ruleset 26842628 requires the genuine
Actions quality-gate, an up-to-date PR and resolved review threads,
with no change proposed to protection.

The 35 committed workflow definitions were scanned for event and caller
routing. Ordinary PR Quality, S2, Forward and Schema run opened,
synchronize and reopened, not ready-for-review. Quality alone also
runs on protected v1 push, calling speculative distribution and its
final join. S2 calls N2 and S25; historical feature pushes and manual
native routes remain separate. Copilot triage is advisory and its
assessor is reusable; it is not acceptance. RC branches retain legacy
read-only candidate and N2 routes; unified release request/orchestration
and protected stable/legacy dispatch are separate, with their own
authorization. The live state of every committed workflow was subsequently checked below;
complete assertion-level caller equivalence is still required before retirement.

Concrete defects: the static adapter's two-parent assumption excludes
actual squash integration evidence; a protected push whitespace check
against current origin/v1 can compare HEAD with itself; canonical CI
optimization guidance still describes superseded Draft deferral. Exact
protected binary provenance differs from PR SHA even when tree matches.
Release adoption explicitly consumes exact protected push RC.1 binaries,
and publication checks a genuine exact-source quality result; neither
can be removed simply by disabling push triggers.

## P0.1 — Complete hosted cost baseline

All counts below are from the original attempt-1 jobs endpoint with
`per_page=100`, with returned row count checked against total_count.
Runner-seconds sum completed successful job start-to-end durations; this
is occupied execution time, not elapsed PR latency, billed minutes or a
predicted saving. Cancelled or failed work is recorded separately.

| Exact cohort (#287 final accepted head) | Run | Successful / total jobs | Successful runner-seconds |
| --- | --- | ---: | ---: |
| Quality | 48940408889 | 9 / 17 | 758 |
| S2 | 48940408942 | 37 / 37 | 7770 |
| Schema | 48940408849 | 6 / 6 | 765 |
| Forward | 48940408853 | 6 / 6 | 908 |
| Total | four workflows | 58 / 66 | 10201 |

The complete S2 inventory is 1 scope + 1 build + 1 S25 + 11 independent
N2 + 22 mapped N2 + 1 crosswalk = 37 jobs. The prior 30-row result was
only a first-page view, not the matrix size. The three Native workflows
consume 9443 of 10201 successful runner-seconds (~92.6%, 157.4 min).
Quality's 758 seconds (~12.6 min) includes parallel architecture work
(amd64 144 s, arm64 153 s), source S1 79 s and distribution finalization.
Within the 310-second quality-gate job: vet 41 s, catalog 6 s, Python
58 s, model 6 s, module 2 s, race 169 s and build 2 s. Race alone is
not the principal repository-wide capacity cost. S2's longest actual
lane is scoped-s2-native at 709 s; scoped 470 s, S25 453 s and
retirement 352 s also matter for elapsed latency.

Earlier unchanged head `5c79cd505200407e97d7909dba44c80b67d58183`
had a successful Draft cohort (Quality 48937598724, S2 48937598631,
Schema 48937598664, Forward 48937598694), 9904 successful runner-seconds.
The redundant Ready cohort (48939396661, 48939396656, 48939396618,
48939396703) consumed another 10036 successful runner-seconds, excluding
its failed crosswalk job. All 36 S2 producer jobs succeeded, but
[150524618150](https://github.com/vanishs/boxweave/actions/runs/48939396656/job/150524618150)
failed when it correctly refused the now-obsolete association:
expected 5c79cd5, observed 911071e. The original log states exact
producer PR association head mismatch. This is superseded evidence,
not a product regression or permission to downgrade the strict join.
Avoid needless old cohorts; classify supersession distinctly in the
reporter without converting genuine failures into success.

The cancelled protected push 48942184210 had 11 job records; 2 completed
successfully (152 s), quality ran 182 s before cancellation and arm64
165 s before cancellation. Completed Python 61 s, vet 49 s, model 6 s,
module 2 s; race stopped after 35 s. The amd64 candidate job completed
in 144 s. At least 499 runner-seconds were occupied by the four jobs
with measurable duration including cancelled work. There was no complete
protected quality or two-architecture acceptance. Do not use this
cancelled run as a performance baseline for completed full integration.

## P0.2 — Frequency and actual language boundaries

A read-only Git/source survey at #289 head `648248552352e40bdd394588e3c75dd668ae3f1b`
in an existing disposable source lab (box_exec
`be0e9ee951c598c20d10944306f3c784`,
`f1839dacf1a526bc7ae5c9f64328be7b` and
`6d26869ca285cb29f736b81dadbf3cc8`, exit 0) observed
2366 tracked files: 936 Go files (474 test files), 379 Python files
(160 test modules by filename), 603 Markdown, 268 JSON, 50 shell,
36 YAML and 3 C files. These are inventory counts, not executed test
counts. Most product Go files are in internal/state, internal/install,
internal/control, internal/native and cmd/boxweave; Go probes also live
under scripts. Python covers release control, CI evidence, native
harnesses, installer wrappers, SDK/MCP test helpers and BDH. The repo is
not a single-language project.

An exact first-parent sample of 30 protected integrations ending at
f5a7e05 (each compared with its actual first parent) found 10 with
changes to .go/go.mod/go.sum and 20 without. Ten of the 20 were
journal-owned VERSION or metadata integration commits (#263, #265,
#270, #274, #278, #279, #281, #282, #284, #286); the remaining ten
were ordinary integrations without Go-path changes:
#260, #262, #264, #269, #271, #272, #273, #277, #280, #285.
Thus 10/20 ordinary integrations in this sample are language-scope
candidates, not necessarily safe skips. Some already hit documentation
scope, and CI/workflow/release changes may affect Go assertions and
candidate identity. This is a small recent integration sample, not a
measurement of all PR commits or a 50% saving claim.

A scan of Go directives and direct external-path references found no
go:embed/go:generate declaration in this checkout; scripts/check_yaml.go
explicitly reads tracked YAML via Git. Go tests include runtime fixture
creation and native/CGO behavior. Absence of a literal import or path
match does not prove input independence: generated fixtures, indirect
subprocess calls, environment, Go module graph, tags and test data must
remain part of the review. Python tests include cross-language entry
points in test_bob_candidate, test_bob_lifecycle, test_bob_preflight,
test_ci_native_build, test_ci_native_preflight, test_ci_source_checks,
test_guided_upgrade, test_install_wrapper_generation,
test_pr191_cli_wrapper, test_schema_evolution_demo, test_v1_release_manifest,
test_v1_stable_gate and release tests. Python-only is not equivalent to
runtime-independent, and Go-only is not equivalent to Python-independent.

### Actual command and input groups

| Group | Current assertions and important coupling | Initial safe direction |
| --- | --- | --- |
| Integrity | Exact checkout, scope/hook regression, tracked format, YAML parser, shell syntax, event-base whitespace | Retain gate; only proven irrelevant static groups may be excluded or reused. |
| Go core | go vet, module verify/tidy, Go build, uncached race across ./..., tagged s1lab and boxweave_lab UNKNOWN tests | A reviewed independent non-Go delta may omit product regression; unknown Go/CGO/module/test input changes execute. |
| Model | 1024-state and Native model assertions via Go | Separate from installed Native; tied to product/model and test inputs. |
| Python | All scripts/test_*.py plus H3A OAuth, including Git/event, wrapper and compiler fixtures | Retain complete regression on Python/shared/CI changes initially; split only after dependency review and execution evidence. |
| Catalog | make mcp-catalog-check; generated MCP docs/schema and Go executable | Treat contract/schema inputs and generator as shared; do not infer independence by suffix. |
| S1 | CGO-disabled negative compile, real SQLite smoke and HTTP/MCP/SDK checks | Match exact product/build inputs; do not silently lose unique assertions in common-source reuse. |
| Distribution probes | Two tagged Go probes, Python marker agreement, shell syntax | Retain affected compile and contract checks even if full Go race is not applicable. |
| amd64/arm64 | Exact version/SHA build, license audit, real SQLite smoke and architecture-local go test -count=1 ./... | Separate ordinary architecture test evidence from commit-bound binary proof; retain release candidate identity. |
| Installed Native | S2/N2/S25, Forward and Schema real installation/operation lanes | Separate impact groups; no skip of affected installer, runtime, fixture, evidence verifier or shared helper. |
| Release | Exact version preparation, original artifacts, approval/journal, 30 release Native lanes / 72 mapped markers, public readback and closeout | Keep formal publication checks and identities; do not substitute development lane or an old check label. |

The existing ci_change_scope.classify() is primarily full/docs-only
(or exact stable closeout). Non-doc Python and workflow edits normally
run the full source gate. It uses a broad documentation extension check
outside .github and a moving origin merge-base for ordinary PRs, whereas
native_pr_delta already verifies event repo IDs, exact head, current
base, ancestry, complete NUL-delimited raw diff, regular modes and
supported actions. The native classifier has conservative exact-path
NATIVE_OFFLINE_RELEASE and SPECIALTY_RELEASE_ONLY exclusions. It is
not a general language selector. Unreviewed non-Go changes still run
Native. Align source, distribution and Native decision inputs with the
stronger exact-delta contract rather than multiplying classifiers.
BW_SOURCE_FORCE_FULL is still passed by Quality after the Draft policy
was removed; the current ordinary classify() does not use it. Review
and remove or deliberately redefine this stale interface together with
tests and canonical docs, not in isolation.

### Proposed impact contract for P2 (design, not a new current policy)

Use independent groups, not a single full boolean or a suffix switch.
The required quality-gate must always report a real outcome for the
current PR. Classification evaluates the whole exact base-to-head delta,
not just the last commit. A second Python-only commit in a PR that
already changed Go must not erase the earlier Go obligation. For a
current protected push use exact before/after and uniquely verified PR
association when reusing original evidence. A new revision must obtain
its own actual required status; old green checks are not current checks.

The minimum first rollout should recognize reviewed regular text docs,
independent BDH/developer tooling and a reviewed exact offline Python
path set, including their test inputs. Preserve complete Python for
Python/CI changes, validate relevant format/YAML/shell and catalog
checks, and omit expensive product/installed work only when its
independence is demonstrated. A Python module imported by native
harness, release candidate builder, installer or evidence consumer
cannot be categorized by its extension. Conversely, retain Python tests
that exercise generated product schemas or Go binary contracts when Go
changes. Mixed changes union their obligations. Unknown new files,
renames, deleted inputs, symlink/mode changes, stale base, unobservable
history, classifier or verification-recipe changes, release routes,
unverified forks and unsupported events default to all applicable
checks. Force-full and explicit reruns remain available and auditable.

The later reuse adapter must keep four different outcomes: executed
PASS, original-evidence verified/reused, not applicable (NOT_RUN), and
failed/unobservable. Original evidence binds repo/workflow/run/attempt,
job/step, source/base/tree, exact reviewed input closure and toolchain
where relevant. It cannot be recursively relabeled as fresh execution.
A failed or superseded newer attempt, malformed/ambiguous association,
missing artifacts or read failure does not authorize selecting an older
green record. Bound authenticated read time and fall back to actual
execution. Keep existing approval, strict required-check source and
release-native boundaries. Full-check controls must work even if scope
or optional reuse fails.

GitHub's own guidance supports keeping the required workflow rather
than relying on workflow-wide paths-ignore (a filtered required check
can remain pending), requiring checks against the latest SHA, and
keeping original SHA/ref for reruns:
[workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax),
[required checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks),
[reruns](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs),
[concurrency](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency).
Use internal complete Git deltas and fail-closed job/step decisions.
Do not install a new status writer or lower the ruleset. The current
concurrency boundary intentionally protects release/native originals;
do not enable indiscriminate cancellation merely to reduce runner use.

## P0.3 — Release and workflow consumer reconciliation

All 35 committed workflow filenames were queried individually through
the authenticated workflow metadata endpoint; all 35 report active
(including reusable/manual/historical workflows). Active is not proof
of current ordinary invocation. Current ordinary chain:

- quality-gate -> v1-s1-check and v1-release build/finalize.
- v1-s2-native -> v1-n2-installed-lifecycle and v1-pr191-s25-scoped,
  then same-run strict crosswalk.
- Forward and Schema are separate ordinary PR impact workflows.
- Unified release request/orchestration is separate from ordinary PR
  and protected push validation. Legacy release/v1.*-rc.* routes retain
  read-only candidate and N2 behavior; v1-stable-release is explicitly
  read-only/manual and points to Unified for publication. Native
  development, production App preflight, historical feature push/manual
  workflows and Copilot triage have different purposes.

Do not delete 35 workflows or consolidate by count alone. Retire a
historical route only when no current caller, documented manual
capability or distinct assertion remains. Map all original evidence
consumers before changing job names/steps/outputs.

Source review identified release_intent.check_quality, release_acceptance,
release_closeout and release_controller_recovery as exact-source
quality consumers; release_prepared_build and release_artifact_fetch
can adopt exact protected/branch RC.1 binaries; release_evidence_reuse
checks the original claim/crosswalk and current required quality.
The source-only regression helper in release_acceptance validates
unchanged tree for a specific Python step and is not a blanket
replacement for the required gate. ci_candidate_build.py binds
main.version and main.commit with ldflags, performs real CGO/SQLite
schema-9 smoke and license checks. A PR artifact with a different SHA
cannot be relabeled as a protected squash artifact even if its tree
matches. Keep exact candidate build on demand or as a verified
speculative producer until P3/P4 measure the tradeoff. P1 static reuse
is only an optional verified group optimization, not the general
protected quality solution.

During this audit v1 advanced independently to
`a35e5c138f24dfb14ea1fc5b088db98c4fa4ad29` via #288, a VERSION-only
release preparation; #289's research anchor remains the exact earlier
tree. Do not interfere with that live release. Inspecting the actual
#288 PR cohort confirms existing special cases:

| Original run | Executed success / total | Successful runner-seconds |
| --- | ---: | ---: |
| Quality 48942666881 | 6 / 16 | 604 |
| S2 48942666856 | 1 / 6 | 7 |
| Forward 48942666848 | 1 / 2 | 6 |
| Schema 48942666773 | 1 / 5 | 11 |

Native and speculative architecture jobs were deferred in the verified
Stable VERSION scope; full Quality ran 475 s including Python 92 s and
race 264 s, plus S1 and distribution source checks. This is real evidence
that narrower classification can avoid substantial work without calling
it Native PASS; it is not proof that a general non-Go shortcut is safe.
Protected VERSION push 48943597645 was still running at observation;
the speculative candidate scope had completed without architecture jobs,
but full source checks were executing. Unified Stable 48942503238 was
also in progress: validate 3 s, read-only preparation 43 s, protected
version preparation 688 s, amd64 prepared build 141 s; arm64 still
running. No final release result, timing improvement or native
acceptance is asserted. P4 must finish that transaction's read-only
retrospective and compare actual release stages and API metrics before
altering release behavior.

## P0.4 — Implementation priorities and acceptance

P0 investigation is complete for the initial bounded implementation
design. This does not assert a complete dependency-closure proof for
every file or a hosted optimization result. The next phase must
validate the exact reviewed allowlist and group-specific closure using
negative tests before enabling a skip. P1's pre-existing correction at
6482485 has 75 focused offline tests and whitespace PASS recorded in
#289; hosted Quality, Forward and Schema passed at the P0 observation,
S2 was still running. Verify terminal evidence for the final revision,
not this historical snapshot.

| Phase | Work and exit criteria |
| --- | --- |
| P1 | Finish acceptance of existing squash association, exact event whitespace and guidance correction. Exercise two-parent, squash, non-PR push, stale/foreign/missing association, different tree and ambiguous/rerun evidence; verify original actual CI. |
| P2.1 | Specify one exact-delta input contract, group plan and reason codes for Quality, distribution, Native and reporter. Preserve stable VERSION/closeout, explicit full controls, same-head and all prior PR obligations. Review actual dependency closures and classify historical sample offline. |
| P2.2 | Implement conservative language/impact selection for known independent Python, BDH and docs; retain Python regression, applicable checks and a real quality verdict. Test mixed deltas, Go+Python successive commits, new dependencies, fixture/mode changes, workflow/self edits, stale base, fork and forced/unknown paths. Initially retain Python on shared and Go changes. |
| P2.3 | Extend original-execution reuse for independently reviewed source groups on identical protected integration; no transitive receipts. Prioritize full Python and Go race, separate model/catalog/module/build obligations. Test exact-source versus tree-only input identity, runner/recipe mismatch, duplicate/missing/expired evidence, API failures and latest-attempt drift. |
| P2.4 | Harmonize Native, Schema and Forward impact with shared group plan. Prove independence with caller/helper/fixture inventory and hosted positive and negative tests; distinguish NOT_RUN from PASS. Optimize high-cost Native skips for independent edits before tuning individual product lanes. |
| P3 | Separate architecture regression, exact-SHA candidate build/smoke and manifest. Compare speculative protected builds with explicit release/on-demand paths, keeping necessary source and release checks. Prove RC.1 artifact adoption, same-tree different-SHA rejection, missing producer fallback and both architectures. |
| P4 | Re-audit actual RC/Stable transaction, exact quality consumers, journal and artifact/API reads, authenticated/public quota, publication and resume. Coordinate release changes only after current transaction observation; preserve actual native gates and authorization. |
| P5 | Reconcile all 35 live routes, historical/manual assertions, concurrency, rerun and stale-head diagnosis, reporting and BDH/docs. Consolidate only verified duplicates; keep old evidence immutable. |
| P6 | Compare matched completed hosted ordinary code, independent Python, docs, mixed, workflow/self-change, stable metadata/version and protected integration cases. Measure wall time, queue, completed runner-seconds, failed/cancelled work, API calls and bytes separately. Verify current exact-head quality and applicable installed/release assertions; no manufactured release for measurement. |

The target is fewer unnecessary executions, not fewer assertions. Preserve
strict ruleset and merge/publication authority, real negative behavior,
exact binary identity and fallback; do not cancel an accepted original
or promise a particular cost reduction before measured evidence.

## P1/P2 — Bounded implementation and original verification

P1's exact squash discovery, event-base whitespace comparison and
historical static recipe compatibility are implemented. The original
6482485 hosted Quality, Forward and Schema completed successfully;
the S2 run was superseded and cancelled. The later 08df98c cohort's
Quality, Forward and Schema also passed; S2 had not completed at the
implementation observation. These are historical observations, not a
current-head acceptance. Real protected post-merge adoption has not
yet been observed.

P2.1/P2.2 share the existing exact regular-file event delta between
ordinary hosted source/distribution and non-release Native scopes.
Quality's existing `full` output now describes the product/full
candidate path; `python` independently describes complete Python
regression. `INDEPENDENT_PYTHON` is limited to modified known offline
release paths already reviewed for Native independence, the explicitly
reviewed doc-audit and Go failure-index developer tools and their
listed test, and existing canonical skill Markdown modifications.
Regular reviewed documentation may coexist. A new/deleted code
input, shared helper, classifier/workflow, mode, nonregular file,
foreign/stale/unverified PR, mixed Go change or explicit rerun uses
full applicable checks. Stable VERSION and journal closeout routes
remain distinct. `BOXWEAVE_PR_SOURCE_FULL` explicitly forces full
source scope in Quality and distribution and disables optional source
reuse; `BOXWEAVE_PR_NATIVE_FULL` remains the independent Native override.
Legacy feature/manual/protected-push behavior is retained. The
protected push still creates its exact candidate where previously
required; P3 owns that identity and build tradeoff.

The independent path executes formatting, YAML, shell, full Python
and applicable catalog checks, without running product Go Race,
model/module/build, S1 or speculative PR candidate jobs. Some Python
and YAML checks themselves invoke Go; this is deliberate. The three
ordinary Native workflows recognize the shared independent set
through their existing exact scope adapter; their existing reviewed
specialty-only exclusions remain. Native deferral means NOT_RUN, not
installed acceptance. Reporter classification of possible independent
paths is conditional, not an acceptance inference. The first rollout
does not blanket-exempt dev/, scripts/, .py or all Markdown.

P2.3 adds optional original Go race/model reuse only for a verified
same-tree protected integration of a successful original PR.
The reviewed full workflow, Makefile and pinned Go/test corpus must
match. Original artifact, run/job/attempt, actual named test steps,
same environment and distinct successful confirmation of unchanged
post-test inputs are required. A continue-on-error verifier alone is
not sufficient: the separate confirmation step is conditioned on its
actual outcome. Missing or changed proof runs the tests; no transitive
receipt is emitted for reused tests. A different Go/test corpus must
execute until its independence is reviewed. Python reads Git/event
metadata in actual regression fixtures, so complete Python, module
integrity, catalog, source build and exact distribution/native/release
assertions remain current as applicable. No general Python reuse or
arbitrary Go-tree proof is claimed; broader review is a P2/P6 follow-up,
not an implicit approval to skip.

Focused local verification: existing isolated source lab, local
code-only commit 356a2551254c8f48d99a0c287a93486c0379d220, tree
b9d7d9e28d9790f94b70c3e2f8fdf3c75044ee79; the remote code tree was
reconstructed byte-for-byte. Operation 63b8964540cebf8e8c5a44d7e6ebcd93
(exit 0) verified clean source, exact reviewed static and regression
recipe pins, whitespace, 27 scope tests, 31 evidence tests and 21
reporter tests. Earlier operation f725d80e54cd10e4a66db89b50570379
(exit 0) additionally passed 14 source-check, 16 S2 witness-map and
8 local-hook tests, with all existing historical scope tests preserved.
Initial optional recipe read failure in synthetic repositories was
corrected to retain valid independent static proof and execute the
unreviewed regression. The initial full make invocation was blocked
by missing make/PATH in the disposable lab; direct Python command
execution with the existing Go toolchain was initiated separately.
Historical replay from the shallow test checkout did not cover the
30-integration range; do not claim a measured hit rate. The P0
complete-history inventory remains the baseline.

Hosted acceptance for the new revision, a real independent-only
PR case and a real protected same-tree adoption are outstanding.
The current PR edits the verification recipe itself and must run
full applicable CI. No release is dispatched and no protection or
approval policy is altered. P3/P4/P5/P6 remain in the coordinated plan.

## P3 — Architecture regression and exact candidate identity

### Decision and measured baseline

The original ordinary architecture step combined target checks, exact
version/SHA compilation, license and SQLite smoke, and uncached Go
regression. The last successful #287 PR (48940408889) occupied 144 s
amd64 and 153 s arm64 (combined step 124 s and 136 s respectively).
These aggregate step timings do not identify the actual avoidable test
time. Stable v1.5.0 run 48942503238 completed successfully; prepared
architecture jobs occupied 141 s amd64 and 163 s arm64 (build steps
122 s and 144 s). Both original job logs (150534172637 and
150534172672) explicitly report
`PREPARED_BUILD_SOURCE=REBUILD_REQUIRED reason=VERSION_MISMATCH`:
the Stable version cannot reuse an RC.1 binary. The verified Stable
VERSION-only scope already avoids speculative RC.1 builds.

Retain the default exact speculative RC.1 producer for ordinary
full-scope PR/protected push and the existing on-demand prepared
release fallback. RC.1 adoption is valuable only for identical
version/commit/architecture and reviewed producer inputs; not every
protected push is released as RC.1. Without measured RC.1 hit-rate
and latency evidence, do not disable all speculative candidates or
introduce a new release selection switch. P4/P6 should measure the
actual separate test/compile/smoke stages and original adoption rate.
The existing branch-specific and protected candidate routes remain
unchanged in authority.

### Implementation

- Preserve the original two native runner architecture jobs, candidate
  step and artifact names, prebuild verdict, source join and manifest.
  Execute uncached architecture Go regression in a separately named
  step, before producing the exact candidate binary. Candidate
  compilation, license audit and real SQLite smoke remain mandatory
  for an applicable build, with separate compile/smoke timing markers.
- `ci_architecture_evidence.py` uses the existing hosted source context,
  reviewed Go/test corpus, Makefile and exact workflow recipe pins,
  clean exact tree, architecture-specific native runner/toolchain and
  environment fingerprints. A real first-attempt PR test can retain a
  small architecture-specific original receipt after unchanged inputs
  are rechecked. Optional preparation/record/retention errors never
  imply successful original execution.
- On a verified protected integration, resolve the actual same-tree
  merge/squash origin through original Git ancestry and the exact
  same-repository PR association. Require a successful unambiguous
  first-attempt original Quality run, its exact architecture job,
  actual successful context/test/record/upload steps, immutable
  artifact digest and job window, matching source/tree/arch/environment
  receipt, and re-observed run/association. A 20-second bounded read,
  missing/expired/ambiguous evidence, new recipe/corpus, mismatched
  environment, forced full or rerun falls back to actual uncached Go
  regression. The two architectures are independent; no reused or
  protected result becomes a fresh PR producer.
- Retain historical P2 source workflow pin and static evidence
  semantics. Read-only Actions/PR permissions are passed to the
  relevant reusable jobs. No new write credential, release
  dispatch, publication approval or protection change.
- The original RC.1 acquisition and on-demand rebuild logic remains
  intact. Its binary is validated against the exact version/SHA,
  native architecture, licenses and SQLite smoke; test proof does not
  authorize binary adoption, manifest creation or publication.

### Verification and remaining hosted proof

Focused Box operation 6adf35558a12914a3318b9c7f5558537 exited zero:
124 tests passed (architecture evidence 5, source evidence 31,
source checks 14, candidate build 5, release acquisition 21,
change scope 27, reporter 21). A subsequent fixture refinement
(2cad8546c2de01bf615d5f9924bc132d, exit 0) passed all 6 architecture
tests, including unreviewed recipe and wrong native runner refusal.
The final code-only tree is 482f7787a9da267f204356f7f594fb49d8b8b52c,
reconstructed byte-for-byte from the tested Box checkout.

Real amd64 operation 8e11ee6031b0209777365675440e2af6 used Go
1.26.10 and CGO. Two local commits with identical tree
707215e22d2bc3fe69644257814faceb8e91188a
(9d526fe6b13ee7fc1935c841bcaf0c255413265f and
899be527512f48b380aa2d54519864e886388376) produced distinct exact
v1.5.0-rc.1 binaries, both passed license and schema-9 SQLite smoke,
and both rejected the other's SHA. Measured compilation was 13.781 s
and 3.202 s respectively (warm cache on second build); license/smoke
3.273 s and 2.953 s. These are local observations, not comparable
hosted cold timings. The subsequent full Go test in the same
operation reached the 240-second execution timeout (exit 124);
the recorded completed package checks passed, but complete local
Go acceptance is not claimed. No local arm64 runner is available
in this lab; actual hosted arm64 and the final current-head
architecture/manifest assertions remain mandatory. Synthetic
authenticated fixtures cover both architecture receipt routes,
not real ARM execution. Protected same-tree adoption, actual
hit-rate and end-to-end cost comparison remain hosted acceptance
work in P6; no release was dispatched for this test.

P3 implementation is complete for the bounded reviewed inputs.
A changed Go/test corpus deliberately executes until its closure
is reviewed; this is not a blanket guarantee of skipped tests on
every merge. P4 release-chain analysis remains next.

## P4 — RC/Stable transaction and authenticated read efficiency

### Observed production routes

The latest successful Stable v1.5.0 run 48942503238 had 44 job
records, including conditional skips. Original successful durations
(seconds) were capture 43, version preparation 688, amd64 build 141,
arm64 build 163, package 13, original package verification 20,
seal bind 10, Native crosswalk 33, publication review 17,
publication 125 and closeout 115. The version preparation log
(150530826061) records 181 authenticated preparation metadata
attempts (13,503,943 response bytes), 39 preparation effects,
and a pending quality check followed by a passed check and
an unstable merge state. GitHub's normal clean-merge requirement
remains decisive. Previous Stable run 48648867516 had preparation
578 s and publication 152 s. These are different candidates,
not a controlled latency experiment.

The failed Stable v1.4.0 publication (48753830595, job
149890761082) reached a confirmed anonymous HTTP 403 with remaining
quota zero. The newer v1.5.0 original publication log
(150539186556) records preflight remaining 58, two anonymous
publication metadata attempts, seven public asset downloads,
seven authenticated asset downloads, and independent public
Git tag verification. Existing bounded quota preflight, original
intent recovery, authenticated digest reuse and public-readback
boundary already address that failure mechanism. Do not remove
the public observation or increase the allowed wait merely to
improve a timing statistic.

The latest published RC observed in the release list is v1.1.0-rc.1
(December 6 UTC), followed by seven Stable releases (including v1.1.0) through v1.5.0.
Its successful Unified RC run 47605123005 was a publication
resume, not a fresh build. Job 145941953991 took 242 s and
recorded 25 anonymous publication metadata attempts and 45
authenticated asset reads (646,472,305 signed-download bytes).
That older receipt predates the current seven-asset and reduced
public-read policy, and is not a matched performance baseline.
Older v1.0.1/v1.0.2 RC source pushes used the legacy controlled
candidate route. There is no measured current tag-only RC adoption
cohort in this sample. Retain the P3 speculative candidate policy
and on-demand fallback rather than claiming an adoption rate or
removing protected exact two-architecture acceptance. Stable/later
RC binaries require their own version and source.

The current prepared package independently acquires both original
architecture archives, and the verification job observes those
originals plus the package. Native workers independently acquire
candidate bytes, and the crosswalk reads actual original lane
receipts. Publication and resume use the exact reserved claim and
seal; existing cached crosswalk metadata still has independent
original-identity checks. Preserve these separate proof boundaries,
approval rechecks, journal readback, mutation guards and 30 native
lanes/72 mapped markers. The existing immutable Git object and
journal snapshot caches already avoid repeated identical object
downloads; mutable refs and authorization are not cached across
effects. Do not use a previous green status or shared candidate
bytes as a substitute for an exact current check or installed proof.

### Implemented bounded optimizations

- The shared required-quality inventory now requests only
  `check_name=quality-gate&filter=all` on ordinary exact-source
  check-runs reads. It retains all attempts and same-name apps,
  complete pagination, exact source/suite/app validation, a
  before/after full check-suite census, the capped-suite fallback
  and newest-check failure/pending semantics. The authenticated
  Actions read endpoint accepts the exact fixed query; the old
  unfiltered endpoint remains available for diagnostics. This is
  a payload optimization, not an authorization or count shortcut.
  GitHub documents the check-name filter and 1000-suite cap at
  https://docs.github.com/en/rest/checks/runs .
- On a journal-bound release ID, the Publisher reads the exact
  authenticated direct Tag ref, not a prefix enumeration. An
  absent/forbidden/malformed/annotated ref fails closed; only
  pre-binding creation retains authoritative matching-ref
  absence detection. The draft guard reads authenticated Latest,
  the live bound release and its exact direct Tag once per guard,
  rather than twice observing the Tag with no intervening effect.
  The final visibility guard still repeats its full inventory
  after byte verification; original reconciliation retains its
  independent live read. All effect authorization, source, Latest,
  inventory, byte, public proof and resume rules remain unchanged.
- No new polling daemon, no modification to preparation wait
  interval or merge state, no weakened exact source or approval
  policy, and no new release dispatch. A broader VERSION-only
  source skip needs separate dependency review. Existing
  optional read-only/RC.1 adoption remains distinct from Stable
  publication authority.

### Validation

Live authenticated connector comparison on exact Stable source
a35e5c138f24dfb14ea1fc5b088db98c4fa4ad29 returned 16 ordinary
check records, 49,342 serialized characters, versus one filtered
record, 3,079 characters (93.76% less serialized data for that
response). Both contained the same completed successful
quality-gate ID 150534101897, GitHub Actions App 15368. This is
a response-size observation, not an observed reduction in all
transaction HTTP calls or wall time.

Focused lab operation a2fd80168337f96ce3a6057bedf75231 initially
passed inventory 15, publication HTTP 31, artifact acquisition 21,
intent 18, prepare 10 and closeout 16 tests. One existing real-HTTP
fixture failed because it did not implement the newly used direct
Tag GET. After adding that endpoint, the final publication module
passed all 21 tests. The original and changed production adapters
were exercised through the same seven-asset request fixture
(operation 3fae7c9e8338651528c60036352c5edc, exit 0):
authenticated pre-visibility Tag reads fell from 42 to 33
(26 direct, seven pre-bind prefix), with 22 authenticated Latest
reads, no pre-visibility anonymous reads, two public REST metadata
reads, one credential-free Git Tag and all seven public asset
downloads unchanged. Negative checks cover wrong name, foreign
app/newer failed/pending check, wrong source, direct Tag 403/404/429,
annotated Tag, changed bound identity, and exact request ordering.
132 focused tests passed across these modules after the fixture fix;
the final code-only commit aad1a145a2db6719868df679e7c63ec37778bc59
has tree 9c7bc29f08f532b1374ec20c6e86e4e7a84395b2, reconstructed
byte-for-byte remotely. The full Python/H3A run is separately
tracked as original operation 5077393fd23254295739c6259c4e6cef.
No new actual publication was performed. Full current-head hosted
CI, actual release/RC.1 hit-rate, integration reuse and net
end-to-end timing remain P6 or a subsequent genuine authorized
release, not acceptance inferred from fixture timing.

P4 bounded implementation and read-only historical investigation
are complete. P5 route/report/documentation reconciliation is next.

## P5 — Route, concurrency, diagnostics and guidance reconciliation

The exact P4 head 77ca4af494b3331b31af96090cb71cb74fbaeb88
was checked in the existing source lab. Original read-only operation
5ebc6b1e7bb946b3df3cb3c6599d3011 scanned event declarations, reusable
callers and concurrency; operation 2b47511ac99a798ee77bfc0852fe31f3
enumerated all 35 tracked workflow definitions with their explicit events
and callers. All 35 registered workflow paths were independently read
through the authenticated GitHub workflow metadata endpoint, all active.
The collection endpoint was unavailable through the connector; the
individual fixed-path observations completed in bounded batches. These
are current registrations, not proof that all 35 run on ordinary PRs.

### Disposition of all 35 workflows

All names below are in .github/workflows/ and omit only the .yml suffix.
Retain the current workflow/job/step identities consumed by evidence
readers; no file is retired without unique assertion/caller equivalence.

| Route group | Workflow names | Disposition |
| --- | --- | --- |
| Ordinary PR (4) | quality-gate, v1-s2-native, v1-forward-install-policy, v1-schema-evolution-installed | Opened/synchronize/reopened; same applicable Draft/Ready scope. Quality retains v1 push and S1 feature/manual; S2 and Forward retain named feature/manual routes; Schema is PR-only. |
| Reusable / independent candidate (4) | v1-release, v1-s1-check, v1-n2-installed-lifecycle, v1-pr191-s25-scoped | Quality calls S1 and separate distribution build/finalize; S2 calls N2/S25; explicit N2 manual and legacy RC pushes preserved. N2 and distribution retain original legacy RC consumers. S25 is call-only. |
| Release control (4) | v1-release-request, v1-release-orchestration, v1-production-app-preflight, v1-stable-release | Authorized issue-comment bridge, protected dispatch/transaction, explicit credential preflight and manual read-only Stable candidate remain separate. |
| Advisory (2) | copilot-triage, copilot-triage-assess | Independent issue/discussion/comment/schedule/manual/PR advisory route and its reusable assessor. No acceptance authority. |
| Native developer entry (1) | v1-native-development | Explicit single-lane development dispatch calls N2; not final acceptance. |
| Historical S1/S2.5 (2) | v1-s1-a071-block-disk, v1-s25-bh018-native | Named feature/manual block-device and isolated native Exec investigation; no ordinary PR trigger. |
| Historical S3/S4-A (3) | v1-s3-file-installed, v1-s3-file-native, v1-s4-a-installed | Separate installed file/MCP, native SFTP negative and original grant/atomic lifecycle assertions; named feature/manual. |
| Historical S4-B1/B2 (5) | v1-s4-b1-native, v1-s4-b2-bridge-ownership-native, v1-s4-b2-controller-root-installed, v1-s4-b2-dedicated-native, v1-s4-b2-quiescent-native | Distinct ACL, bridge ownership, controller-to-root, dual-stack/lease and quiescent failure-barrier investigations; named feature/manual. |
| Historical S4-B3/B4 (6) | v1-s4-b3-final-closure-native, v1-s4-b3-final-gates-native, v1-s4-b3-foreign-revoke-native, v1-s4-b3-grant-native, v1-s4-b3-stale-etag-native, v1-s4-b4-forward-native | Distinct contention, foreign-flow/restart, grant/revoke, stale ETag and proxy proof; named feature/manual. |
| Historical S5/UNKNOWN (4) | v1-s5a1-installed, v1-s5a2-installed, v1-s5b-peer-production, v1-unknown-create-repair | Three explicit historical installed/recovery/Peer dispatches and named feature/manual UNKNOWN Create recovery. |

No current ordinary duplicate trigger was found beyond already removed
Ready-only/feature-wildcard routes. The historical workflows have no
ordinary PR/v1 wildcard path. Distinct purpose and manual availability
do not establish full assertion-level equivalence; retain rather than
delete to improve a workflow count. No workflow file, trigger, protection,
App scope, or publication authority was changed in P5.

The three ordinary Native workflows use a PR-number group only for
same-repository, non-release, first-attempt opened or real synchronize
events. Only a synchronize with changed before/after and exact new
head enables running cancellation; reopened, explicit attempts,
foreign, feature, manual and release paths use run/attempt identities.
GitHub concurrency is not a FIFO queue or an atomic latest-head guard:
a pending same-group run may be replaced even with
cancel-in-progress false, and out-of-order admission must not be
interpreted as a current acceptance. Quality has no global
running cancellation; its exact-source distribution consumers and
candidate groups retain the earlier separate prebuild/finalize and
non-cancelling RC serialization. Unified orchestration and legacy
Stable candidate stay non-cancelling. Do not cancel accepted evidence
or change release scheduling on a historical timing model.
Check current exact head/base and all applicable actual attempts;
do not reinterpret superseded historical errors as product PASS.

### Reporter and BDH corrections

- Extract the already reviewed regular raw Git delta parser from the
  live classifier without changing its input or event authority.
  The modern advisory route uses exact base ancestry and this parser,
  including add/delete/mode rules. Independent Python is only a
  reviewed modification, not a newly added/deleted file or an
  arbitrary product-tree Markdown. Diverged base, empty/unregular
  input and mixed source paths do not select the lightweight candidate.
  Historical workflows retain their historical path approximation.
  Modern docs path candidates are conditional, not assured skips:
  runtime event, overrides, rerun and journal checks remain authoritative.
- A live exact-run report with an explicitly requested PR observes its
  current identity once after the run census, sanitizing only number,
  state, head/base and head repository ID. The original run association
  and current requested PR relevance are separate. SUPERSEDED_HEAD,
  STALE_BASE, PR_CLOSED, FOREIGN_PR_UNVERIFIED and
  CURRENT_PR_NOT_OBSERVED do not alter any original verdict.
  Caller snapshots remain advisory; current observations can age.
  No automatic dispatch/rerun/cancel, new status or acceptance claim.
  Preserve original job aliases, attempts and state; include execution
  seconds by original outcome, not billed cost.
- The existing observe-log/report path now retains fixed source-group,
  architecture preparation, receipt retention/refusal, compile and
  license/smoke markers. The architecture marker must match the
  original job's architecture; duplicate, foreign and unsupported
  observations are rejected. The Markdown summary shows actual test
  and build step durations separately from nested log timing and
  reported reuse. Skipped tests or optional step green are not proof
  of adoption. No raw path/environment/error is retained.
- Architecture evidence preparation/record now emits only fixed
  fallback/refusal phases (checkout/recipe, native runner, tools,
  target, original proof/read, input drift and receipt). Original
  acceptance predicates, recipe pins, evidence archive and mandatory
  test/build fallback are unchanged.

The actual P3 first-attempt Quality run 48947479365 completed
successfully. Its original jobs 150546652254 (amd64) and
150546652250 (arm64) give the following direct observations:

| Stage | amd64 | arm64 |
| --- | ---: | ---: |
| Uncached Go regression step | 66 s | 88 s |
| Exact candidate build step | 53 s | 62 s |
| Nested compile marker | 51.448 s | 60.021 s |
| Nested license/SQLite smoke | 1.635 s | 1.879 s |
| Original architecture receipt | Retained | Not retained |

Both actual architecture tests and builds passed; the ARM receipt
upload was skipped, and its old log only said
CI_ARCHITECTURE_ORIGINAL_RETAINED=false. The underlying reason is
not established by that log. Do not assume a particular tool/image
mismatch or broaden the fingerprint. The new diagnostic phases will
make a subsequent actual refusal actionable. These are real split
stage measurements, not evidence of protected reuse or net savings.

P3 and P2 full historical cohorts completed all four workflows.
P4 exact head's Quality, Forward and Schema passed at the P5 audit;
S2 was still running. Do not treat a superseded historical success
as latest acceptance. All 146 focused tests passed on the P5 code
(operation cf24cf8ea20e20b23bb080890e522040, guest exit zero):
27 scope, 26 report, 31 source evidence, 7 architecture, 10 native
performance, 14 source checks, 16 S2 witness, 15 release inventory.
Code-only local commit 0eac8e5e4ba646eab941fe43b56e82bc2356f8a0,
tree 09d66f0b14b17795cdfa0c6fdc97e45e12f46820, was reconstructed
byte-for-byte remotely. Full Python/H3A verification is tracked by
original operation 75054ac3ae6b9c799eec7dd27ac0604b; record the
terminal result separately. Current-head hosted verification, actual
protected reuse/ARM receipt eligibility, independent-only and mixed
PR cases and matched end-to-end measurement remain P6. No release,
extra runner dispatch, or settings mutation was performed.

## P5.5 — MCP global semantics and Agent-facing description review

Owner-requested presentation review before P6. Starting exact #289 head
598be6ac6a0bf378723857bd122c060dce70f282. Read the complete generated
37-tool catalog and all registered description sources, original
Server Instructions and continuity hint, input descriptions and annotation
contracts; inspect generator, official SDK handshake and historical A1
verification, release classification fixtures and relevant client probes.
Source survey operations 8c36f403db1e0a9c56be5568ac30d498,
b7bdc325f994f7b30fe680180419392a, aae4d3a70c45a7db5b2ac5414acd8511,
667f90daf66f4a8efb88f73386f5767b and
1b81be21093c19160cf56b275a66e0f2 completed. Baseline 315 description
fields; 22 mutating/mixed-mode tools had the identical 148-character
continuity hint and the idempotency-key description appeared 38 times.
Some parameters had descriptions only in tool prose, so suffix-only
removal would lose meaningful constraints.

The official MCP guidance (2025-11-03, https://blog.modelcontextprotocol.io/posts/2025-11-03-using-server-instructions/)
supports centralizing common instructions, but client injection is
not guaranteed. Keep the pinned negotiated 2025-11-25 wire contract;
no SDK/protocol migration. The official Go SDK test establishes
delivery of InitializeResult.instructions; real ChatGPT/Codex model
consumption is not established by SDK delivery or installed tool discovery.
The earlier A1 design deliberately retained a standalone mutation hint.
The new design preserves that fallback; the first paragraph is bounded
and names exact original-list and original-get tools.

All 37 registered descriptions were rewritten in their actual owning
registration files. Instructions now explain the product and resource
relationships, least-effect tool selection, exact IDs, original recovery,
readiness versus native state and guest exit, bounded coverage and
authorization. The common fallback and idempotency field descriptions
are shorter. Add focused field guidance for missing creation defaults,
source selection, guest UID/GID, file transfer and reviewed recovery modes;
retain dynamically sourced limits and existing schema shape. Keep explicit
destructive effects, review/approval and no native replay, original
lifecycle/network proofs, volume detachment, archive sealing versus import,
and external exposure rules local to tools. Annotations remain exactly
unchanged because the existing reachable-mode effect contract remains valid.

Actual final authenticated discovery, original Box operation
ebf8f9feeeaabfc0a059fef3ca67e000 (guest exit 0), generated both
references and independently checked regeneration. Recursive comparison
of the entire old/new discovery after removing only description fields
was exactly equal, including tool names, schema constraints, annotations
and resource templates. Final measured text lengths (literal characters):

| Surface | Before | After |
| --- | ---: | ---: |
| 37 tool descriptions | 24736 | 16213 |
| All generated discovery descriptions | 48990 | 41039 |
| Server Instructions | 2124 | 2591 |
| Combined descriptions and Instructions | 51114 | 43630 |
| operation_recover | 2314 | 1387 |
| volume_apply | 1959 | 973 |

All 37 tool descriptions became shorter. The combined total fell by
7484 characters; this is not a tokenizer or model-call savings claim.
The focused official SDK handshake/strict schema, agent preflight,
file workflow, archive schema and Peer admin-boundary tests passed;
7 catalog-generator and 22 release-version-plan Python tests passed.
Strengthen first-paragraph exact tool-name and standalone reviewed
recovery safeguards in existing SDK tests. Source-only presentation
change: no handler/admission/runtime policy, protocol, schema shape,
default, permission, release workflow or installed service change.
The generated MCP_SCHEMA.json remains the exact tool/template catalog;
Instructions remain independently tested at initialization instead of
adding a new field to that reference format. Actual hosted acceptance,
full current-head source/native checks and real model-use comparison
are still outstanding. The description edits are Go-source and catalog
changes and therefore must take the applicable full CI route. Do not
repin previously reviewed Go regression or architecture reuse without
a new closure review; the existing conservative fallback is expected.
No release or client refresh was performed. P6 remains the next phase.

## P6 — Integrated acceptance, measured comparison and final corrections

### Actual hosted findings and corrections

Initial exact P5.5 head db7981b4a1c8c4ffc9b7062a74f6d597038b04cd
and current v1 base 9bfffe85a5f74b0cfde47d9c9f3650cf2cb14447
were independently verified. The completed P5 cohort's Quality
48950420384 failed in the Python suite; actual job 150556032747
reported test_weak_unrelated_free_text for "Optimize a Python function
that runs in CI". The changed BDH registry description made an
unrelated request select tool.ci-run-report. Restore a precise
CI run/report-specific registry description while retaining richer
reporting in its developer guide. The P5.5 Quality 48952020840
also failed that assertion. Both P5.5 architecture jobs
150561346536 and 150561346590 failed the same SDK contract test,
TestS3FileToolDescriptionsDiscloseUnsupportedConditionalModes.
Restore explicit SFTP O_EXCL and UNSUPPORTED conditional replace/delete
wording in the actual file tool registration; regenerate the catalog.
Do not weaken the existing test or change the file operation handler.

The historical ARM evidence-retention failure is now actionable.
Original P5 arm64 job 150556103662 reports
CI_ARCHITECTURE_FALLBACK=RUNNER_ENVIRONMENT and subsequent
RECORD_INPUTS_MISSING; runner provisioning and setup-go cache logs
identify ubuntu-24.04-arm / ubuntu24-arm64. The verifier incorrectly
required ImageOS=ubuntu24 for both native architectures. Accept only the
reviewed architecture-specific tuple (X64, x86_64, ubuntu24) or
(ARM64, aarch64, ubuntu24-arm64); keep the exact image version,
tool/environment digest and all existing origin, tree and artifact
checks. Test both accepted tuples, foreign/missing images, cross-arch
mismatch and image-version fingerprint change. A subsequent actual
hosted ARM receipt is still needed; historical failed proof is not
retroactively accepted.

The P5.5 wording-only Go changes correctly refused the old corpus
pin. Review exact Go/test delta from c2ce38c to the corrected source
(21 changed files, all internal/control): actual tool/Instructions
literals, field-description assignments and two discovery assertions.
No handler, module, fixture, Makefile or workflow execution change.
The prior reviewed closure 876656d2ccaeec023997d2aa68886af8cfcf20539aaf3b5b11b19852b9446f2b
is retained; add only exact reviewed closure
d026306694ff3fa3056b2625b4ce89f9605995a59c8df022c44e52fafc1f89dd.
New/unreviewed Go inputs still execute. This is a reviewed corpus
extension, not a dynamic self-approval or unconditional same-tree
Go reuse rule. No new proof source, approval or publication route.

### Comparable measurements and limits

Complete original first-attempt job inventories (per_page=100,
returned counts checked against total_count), successful execution
seconds and observed job start-to-completion window:

| Workflow | #287 accepted baseline seconds / window | #289 P3 complete seconds / window |
| --- | ---: | ---: |
| Quality | 758 / 446 | 804 / 486 |
| S2 | 7770 / 1133 | 7741 / 895 |
| Schema | 765 / 212 | 721 / 213 |
| Forward | 908 / 400 | 882 / 397 |
| Total successful execution | 10201 | 10148 |

Baseline run IDs 48940408889, 48940408942, 48940408849,
48940408853; P3 48947479365, 48947479353, 48947479348,
48947479349. Both cohorts actually passed all four workflows,
58 successful and 8 skipped jobs. Summed per-job creation-to-start
intervals were 5979 and 5578 seconds respectively; they include
dependency/runner waiting and overlap, not critical-path queue time.
The S2 elapsed window fell from 1133 to 895 seconds but the cohorts
have different source and scheduling, and full successful execution
was only 53 seconds lower (~0.52%). Do not claim a measured causal
speedup of full PRs or billed cost. The split P3 architecture Go
test stages occupied 66 + 88 seconds, separate from 53 + 62 seconds
of exact candidate building; these are potentially avoidable on a
qualified protected integration, not realized savings. Quality P4
was 818 successful seconds. P4 S2 48949001823 had 35 successes
(6624 seconds) and 2 cancelled jobs (625 seconds), not a complete
cohort. P5 Quality had 329 successful and 147 failed seconds;
P5.5 Quality had 16 successful and 377 failed seconds. Preserve
these actual original outcomes rather than reporting an apparent
improvement from incomplete or failed runs. P4 measured 93.76%
less serialized required-check response and 42-to-33 authenticated
Tag reads in the matched offline seven-asset fixture; those are
not all-request or end-to-end release timing reductions.

### Pre-merge validation and remaining acceptance boundary

Source lab operation 698f73770c96e16ccfbe4e9e5dc72915 reviewed
the exact Go delta. Operation 022e46875c8979bcf69c302470cd4a88
passed nine BDH integration tests, eight architecture evidence tests,
the formerly failing SDK file description assertion, catalog generation,
and checked the existing Makefile and workflow recipe identities.
Final code-only local commit 840b25f2c2e4e139f1dbc07706e8429d75d79133,
tree 4a6d2028796d6e1b73a961069a2feebf38184d28,
was reconstructed exactly on GitHub. Operation
a0869bb3b68ae4f82aef76c658733b4e (guest exit 0) confirmed
current exact recipe eligibility, 32 source evidence tests, 27
scope tests, authenticated 37-tool catalog drift check, full
1449-test Python suite and nine H3A wrapper tests. Original operation
8464f52ce31fb9303b6f7eaf306bcc73 (guest exit 0) passed the
entire internal/control Go package (22.582 s), including the actual
previously failing file contract. Clean source/whitespace checked.

The scope fixtures exercise exact event/base/head, ordinary Go,
independent Python and BDH modifications, docs, mixed whole PR,
workflow/self-change, unknown/new/deleted/mode changes, stale/fork,
force/rerun, protected push, exact stable VERSION and journal-owned
metadata cases, including negative/missing-evidence paths. Real
Git integration fixtures verify merge/squash origin and both
architecture proofs under authenticated API-shaped fixtures.
These are executable local tests, not hosted independent-only PRs.
The current #289 modifies the workflow and Go source, so full applicable
CI is mandatory; no narrow last-commit classification. Genuine
independent/docs/mixed cohorts on the revised protected baseline,
actual ARM receipt retention, same-tree protected adoption, and actual
RC/Stable read/latency comparison require the subsequent normal
accepted integration or separately authorized release. Do not open
misleading calibration PRs against the old v1 recipe or manufacture a
release. Current-head Quality, S2, Forward and Schema must all
complete successfully before merge. No merge/release/branch-rule
change in this stage. P6 pre-merge implementation and local
verification complete; hosted and post-integration acceptance
explicitly remain open, with no efficiency claim beyond the evidence
above.
