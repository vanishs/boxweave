# CI/CD and release efficiency — PR 285 (adaptive implementation plan)

## Status and scope

P0 initial investigation: complete for the sampled routes, 2026-12-11 UTC.
This is the active follow-up to [P10–P15](CI_CD_EFFICIENCY_FOLLOWUP_PLAN.md)
and the [release streamline investigation](RELEASE_STREAMLINE_P0.md), not a
reopening of historical acceptance. Each phase begins with an exact-current-
head dependency and evidence review; revise this plan when that review
disproves an assumption. Batch coherent source/test/doc changes before
pushing. Do not dispatch production releases merely to benchmark a change.

Initial PR #285 head: `94610a9b915ce77ecf4f639cf6844a796edef3c0`,
base/prepared v1.4.0 source: `47f383dc0ad5bd5759fca607fd9d19a06ab4d146`.
Original product PR #283 head: `9e876cb9524251ccd9e34e2908014b1262394e03`.
The earlier #285 correctness fixes and offline proofs remain the starting
point, not an indication that the new optimization phases have passed.
Original v1.4.0 intent remains PUBLISHING/VISIBILITY_PENDING at initial
observation, with the public release and seven matching asset metadata
digests but no recorded independent public receipt or selector promotion.
Reconcile that transaction independently through its original authorized
resume; never replace it, rebuild the sealed candidate, retire a public
release, or merge an optimization merely to force it through.

## P0.1 — measured baseline

Complete original job pages (30/page; no first-page extrapolation).
Execution window = earliest started non-skipped job to latest completed
non-skipped job; includes inter-job gaps, excludes initial run queue.
Runner-minutes = sum of completed non-skipped job durations, including
failed execution, not billed minutes. Rounded to 0.1 minute. Release rows
exclude separately triggered VERSION PR, protected push and metadata PR
workflows; workflow windows overlap, and are not additive wall time.

| Exact original run | Census success / fail / skipped | Window min | Runner-min |
| --- | --- | ---: | ---: |
| [#283 Quality](https://github.com/vanishs/boxweave/actions/runs/48747235244) | 9 / 0 / 8 | 7.0 | 12.7 |
| [#283 installed Schema](https://github.com/vanishs/boxweave/actions/runs/48747235275) | 6 / 0 / 0 | 7.2 | 14.8 |
| [#283 S2 Native](https://github.com/vanishs/boxweave/actions/runs/48747235234) | 35 / 0 / 1 | 16.7 | 125.5 |
| [#285 initial Quality](https://github.com/vanishs/boxweave/actions/runs/48761121905) | 9 / 0 / 8 | 6.7 | 12.3 |
| [#285 initial S2 Native](https://github.com/vanishs/boxweave/actions/runs/48761121892) | 35 / 0 / 1 | 16.2 | 123.5 |
| [#283 protected merge push](https://github.com/vanishs/boxweave/actions/runs/48753752793) | 8 / 0 / 9 | 8.3 | 12.4 |
| [v1.4.0 VERSION PR #284 Quality](https://github.com/vanishs/boxweave/actions/runs/48754094077) | 6 / 0 / 10 | 6.3 | 7.0 |
| [#284 Native scope](https://github.com/vanishs/boxweave/actions/runs/48754094012) | 1 / 0 / 5 | 0.1 | 0.1 |
| [v1.4.0 prepared protected push](https://github.com/vanishs/boxweave/actions/runs/48755158721) | 8 / 0 / 9 | 8.0 | 10.5 |
| [v1.3.2 recorded metadata push](https://github.com/vanishs/boxweave/actions/runs/48659212971) | 4 / 0 / 12 | 0.5 | 0.6 |
| [#283 tag-only RC failed preparation](https://github.com/vanishs/boxweave/actions/runs/48751089687) | 2 / 1 / 12 | 2.6 | 2.3 |
| [v1.4.0 Stable original](https://github.com/vanishs/boxweave/actions/runs/48753830595) | 40 / 1 / 3 | 29.7 | 147.3 |
| [v1.3.2 Stable original](https://github.com/vanishs/boxweave/actions/runs/48648867516) | 42 / 0 / 2 | 55.7 | 150.8 |
| [historical v1.1.0 RC](https://github.com/vanishs/boxweave/actions/runs/47599114615) | 40 / 1 / 3 | 53.1 | 152.1 |

These are different sources/routes, not a controlled before/after trial.
The historical RC is pre-tag-only/full-native and cannot predict current RC
latency. No successful production tag-only branch RC was observed in the
journal at P0. The failed current RC executed capture (1.8 min) and prepare
(0.5 min) only. Never count skipped producers as successful acceptance.

### PR critical path and actual cache evidence

- #285 changed 11 release-controller, workflow, test and documentation
  files, no Go product code. Yet the full 32 N2 lanes, S25, shared producer
  and S2 crosswalk ran. Native accounted for 123.5/135.8 runner-min
  (90.9%) of the two runs. `.github/workflows/v1-s2-native.yml` includes
  `scripts/**`; only an exact journal-owned VERSION PR currently defers
  Native. The required Quality job must remain universally present.
- #285 Quality job 149901016338: 4.8 min; Go race 2.3, full offline Python
  1.0, vet 0.8. Both distribution builds already run alongside Quality.
  S1 waits for Quality and lasts 1.5 min. #283 Quality was 5.6 min.
  Do not optimize formatting milliseconds at the expense of the matrix.
- #285 Native jobs 149901316195 (scoped, 11.1 min), 149901315622
  (scoped-s2-native, 9.3), and 149901315227 (retirement, 5.9) actually
  restored the same ~292 MiB setup-go cache and verified shared artifact
  16509998520 (17,506,257 archive bytes, 4.1–6.5 s acquisition);
  N2 A/B local builds still took approximately 10–13 s combined.
  Their logged native bootstrap was 44–60 s, with the majority of the
  long lanes spent executing the actual installed lifecycle. Shared producer
  job 149901015990 took 0.5 min (install-tests build 8.482 s).
  This is 3 sampled consumer logs, not a 32/32 adoption claim or a measured
  saving. At this warm-cache profile another shared A/B binary is not
  obviously a net win and would jeopardize the independent A/B contract.
- In #285, scoped-s2-native started 10:11:11Z, scoped started 10:14:50Z
  despite the same shared producer finishing 10:11:07Z; the latter
  ended 10:25:58Z, consumer finished 10:26:51Z. The dependency-to-start
  gap is real; runner availability versus per-mode concurrency versus
  platform scheduling is not yet resolved. N2 concurrency currently
  serializes per PR/mode with cancel-in-progress false. Quality only
  cancels its own source job. Inspect superseded runs before changing
  workflow concurrency. Never cancel an active protected release.
- Schema #283: three historical upgrade lanes each independently start
  with 1.2.0/1.1.0/1.0.0; their jobs are chained by needs
  (2.4 + 2.2 + 1.8 min plus gaps), while demo (3.3) and other baseline
  lanes run separately. Investigate whether sequencing is a deliberate
  resource bound versus a correctness dependency; compare independent
  VM/parallel scheduling, not one mutable migrated DB reused for all
  baselines. No removal of backward-baseline proof.
- `ci_source_evidence.py` currently only reuses four static groups on
  same-tree protected/metadata paths under exact reviewed recipes.
  Actual preflight markers (outside embedded Python fixture output):
  #285 Quality 0/4 (0.391 s), #283 protected push 0/4 (0.738 s),
  #284 VERSION PR 0/4 (0.717 s), v1.4.0 prepared push 0/4 (0.692 s).
  No adoption claim. The last three are worth diagnosing: producer
  success can still be pending when a fast next stage starts; recipe,
  environment, exact source, archive expiry or run identity can also
  refuse reuse. Reuse diagnostics must explain the actual reason.
  Current Go dependency/build cache hit does not imply test-result reuse.

### RC/Stable route, duplication and limits

- **RC:** read-only capture -> protected recomputation/admission ->
  two architectures (attempt exact RC.1 adoption; otherwise build) ->
  package -> verify -> seal -> distribution review -> publish ->
  atomic RC_NO_STABLE_MUTATION. Branch RC must not move VERSION or
  become a protected Stable/RC baseline. Existing exact RC.1 adoption
  checks actual producer recipe, source, version, both original artifacts,
  ELF, license and smoke; do not just loosen the checks. Ordinary PR
  artifacts are scoped by source VERSION, while allocator may choose
  a different target/core/suffix, making exact adoption impossible.
  Separate compilation reuse from final version-specific linkage.
  Capture of #283 ran 1.6 min; full-history bug reproduced in #285.
- **Stable:** capture -> protected VERSION preparation (normal PR,
  required Quality, merge) -> exact candidate builds and package/seal ->
  30 N2 lanes + S25 and exact crosswalk -> separate authorized review ->
  publication -> metadata-only closeout. Actual v1.4.0 preparation
  7.8 min, including Quality waiting from 09:26:31Z to 09:31:52Z
  (observed state transitions, not a pure queue estimate).
  amd64/arm64 prepared builds 2.6/1.7 min; package/verify/bind about
  0.7 runner-min collectively but distinct transitions and runners.
  Native critical lanes 10.3/8.9 min and S25 7.0; S2 crosswalk 0.6,
  review 0.3, publication 2.5 before the public-read failure.
- VERSION PR #284 already deferred its speculative distribution builds
  and 32-lane development native matrix. The next protected push
  still ran two speculative RC architecture builds (2.4/2.3 min)
  concurrently with the actual prepared Stable architecture builds.
  Investigate deferring only proven journal-owned VERSION-merge push
  speculative RC binaries; keep mandatory exact protected Quality,
  source validation and actual Stable distribution/native. Normal
  protected pushes may need RC.1 artifacts for future RC; do not apply
  a generic push skip. Prior Stable metadata closeout fast path is
  demonstrably effective and must be preserved.
- Observed API/transfer counters are from actual original log metrics,
  not simulated test output; only selected jobs were read:

| Job / category | Authenticated HTTP attempts | Anonymous observations / signed download bytes |
| --- | ---: | --- |
| RC capture 149866829057 | 9 metadata/inventory | one public manifest, 936 signed bytes |
| Stable prepare 149876484253 | 146 preparation metadata + 39 effects + 4 planner metadata/inventory | one public manifest, 936 signed bytes |
| Stable N2 critical 149882641249 | 6 Actions metadata + 1 archive | 39,346,141 signed bytes |
| Stable crosswalk 149890197945 | 42 Actions metadata + 33 archives | 78,591,696 signed bytes |
| Stable review 149890550925 | 7 Actions metadata + 1 archive + 4 preparation + 1 publication metadata | 5,757 signed bytes |
| Stable publisher 149890761082 | 115 Actions metadata + 5 archives + 39 preparation metadata + 17 preparation effects + 139 publication metadata + 10 publication effects + 7 authenticated asset | 78,579,794 Actions and 78,327,749 asset signed bytes; first anonymous REST read failed |

  Effects are actual HTTP attempts including content-addressed journal
  updates; do not equate them with distinct release mutations. The
  publisher re-verifies original provenance rather than blindly consuming
  a report. Crosswalk/consumer package bytes and metadata may be redundant;
  deduplicate immutable reads or aggregate receipts only after proving
  unchanged trust and producer identity. No extrapolated whole-run totals.
- The Stable publication at 09:54:27Z made v1.4.0 public; at 09:54:28Z
  anonymous API 403 remaining=0 (reset 10:31:14Z) blocked first
  independent readback. Not an upload failure, not proof of an absent
  release. Protected metadata closeout was skipped. Current prior
  #285 preflight can wait up to one reset before mint and grants an
  extra ten-minute confirmed-read budget; this improves robustness
  but can occupy the serialized release runner after approval. A quota
  snapshot is not a reservation. Reducing the necessary independent
  anonymous calls is more valuable than making all waits longer.
  Public REST limit and public asset delivery are distinct. Internal
  metadata already mostly uses scoped credentials; preserve genuinely
  independent public proof, never rotate identities or bypass quota.

## P0.2 — external evidence and adoption decisions

Reviewed 2026-12-11. Use practices that match the repository's actual
workload rather than importing another build system or copying a
performance headline.

- [Apache Software Foundation infrastructure guidance](https://infra.apache.org/github-actions-optimization.html)
  describes Airflow's production selective-check workflow: a full run
  has 239 jobs, common PRs use roughly 30–40 or fewer. Adopt conservative
  whole-PR impact decisions, explicit force-full, superseded PR
  cancellation and measured queue use. Do not adopt its scheduled-only
  main canary substitution: BoxWeave needs exact protected release
  evidence and has different trust/native boundaries. Evaluate
  lightweight metadata-only runners separately; never use unprivileged
  container runners for Incus/native tests.
- [GitHub concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
  and [dependency caching](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)
  document PR-specific cancellation and branch/merge-ref cache scope.
  Use latest-head cancellation only for disposable superseded PR
  evidence, with exact identity checked downstream. Maintain noncancelled
  protected release serialization. Caches are optional and scoped;
  reject untrusted writes into protected cache scope, compare restore
  cost/size as well as hits.
- [Bazel remote cache](https://bazel.build/remote/caching) and
  [Go command documentation](https://pkg.go.dev/cmd/go) support
  input/recipe/toolchain-bound reuse and diagnostic cache hits. Apply
  that principle to existing Go compilation and immutable artifacts;
  not Bazel migration, not remote mutable Incus state, not removal of
  explicit uncached/race/native assertions. Measure on matching CGO,
  architecture, toolchain and environment profiles.
- [GitHub artifact provenance](https://docs.github.com/en/actions/concepts/workflows-and-actions/workflow-artifacts)
  distinguishes immutable build evidence from replaceable dependency caches.
  Preserve existing original producer run/job/attempt, artifact ID,
  digest, seal and exact source, rather than trust a cache hit as a pass.
- [GitHub REST practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)
  and [rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
  favor bounded reads, authenticated conditional reads when semantics
  permit, and honoring server backoff. [Quota endpoint](https://docs.github.com/en/rest/rate-limit/rate-limit)
  itself does not use primary quota but can have secondary limits.
  Avoid polling the same unchanged response, validate live mutable
  state at effect boundaries, and never reuse a stale negative as
  absence. [Release API](https://docs.github.com/en/rest/releases/releases)
  supplies release/asset identities; [Git ls-remote](https://git-scm.com/docs/git-ls-remote)
  directly observes remote ref/object identity. Evaluate an independently
  credential-free exact public Git tag read in place of an anonymous
  REST ref call, not a fallback credential or limit-evasion route.
  Retain public release identity, all public bytes and independent
  Latest. [Documented Latest links](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)
  are useful for public usability, but a redirect alone does not prove
  release ID, exact asset inventory or draft/prerelease policy.

## P0.3 — decisions, implementation sequence and acceptance

At the start of every phase record the latest exact head/base, actual
relevant dependency/consumer graph, observed baseline and current
journal/route when applicable. Investigate source, actual logs and
negative paths before coding. For each proposed change document:
what changes, preserved assertions, actual input closure/identity,
fallback and a falsifying test; compare execution window, cumulative
runner-min, cache/adoption and bytes/API counts where measured. A faster
run with missing required evidence is not success. Reorder/defer a step
if new measurements show a better opportunity. No mandatory new harness
or extra production publication gate.

| Phase | Work and exit criteria | Initial priority |
| --- | --- | --- |
| P0 | This baseline, existing optimization inventory, source/route review and external evidence. Deeper per-phase review remains necessary; initial plan is not a claim of full implementation. | Complete initial investigation |
| P1 | Release correctness/public readback. P1a evaluate exact direct public Git ref vs anonymous REST, test actual public observation and malformed/foreign/annotated/missing/transport negatives, retain authenticated tag and public Release/Latest/assets; measure fixed successful call count. P1b review preflight wait budget vs availability and serialization; consider later single Stable Latest+inventory proof only if all exact identity and re-observation assertions remain equivalent. Check quota headers, expiry, pre-effect/partial/reconcile and read-only diagnostics. Preserve old receipt format and original v1.4.0. | High, initial correctness fix already in #285; optimization open |
| P2 | PR latest-head feedback. P2a trace all workflow trigger/concurrency groups and artifact consumers; cancel only superseded disposable same-PR runs, never a release or required producer for a live consumer; test changed-head, same-head reruns, manual/fork, docs and path-filter behavior. P2b construct conservative whole-PR native impact classification with actual transitive Go/CGO/installer/shell/Python/config/build/test oracle closure. Release-control-only edits may defer irrelevant development Native only when exact input independence is proved; any unknown, mixed, workflow/selector/fixture/oracle or product delta defaults full. Preserve required quality-gate, source/distribution/release acceptance and explicit full override. P2c audit existing specialty/schema path filters against actual dependencies and verify independent lanes; compare impact-aware scope with scheduling and runner pressure. | Highest recurring cost |
| P3 | Duplicate PR/protected/Stable work. Investigate same-tree and exact journal-owned VERSION PR/merge, diagnose actual 0/4 static hits, widen only provable immutable inputs; preserve all required current checks. Consider deferring speculative ordinary RC builds only for verified Stable VERSION merge where actual prepared Stable builds remain required. Review S1/catalog/test/build dependencies and quality split/parallelism. Do not reuse a different version or commit as binary identity; do not delete protected push validation or generalize closeout. Compare savings against extra setup or wait. | High |
| P4 | Native critical path. Profile scoped and scoped-s2-native stage/markers, actual bootstrap/Go/test durations and queue/dependency gaps. Evaluate prioritizing long lanes, independent schema jobs, splitting a long lane only on explicit independent clean fixtures with complete witness map, or grouping short independent read-only steps only if clean isolation retained. Compare warm/cold cache, archive transfer and producer wait. No blanket matrix reduction, shared mutable Incus, A/B replacement or skipped physical/negative proof; no global fail-fast change without preserving diagnostic evidence. | High, only measured changes |
| P5 | RC/Stable build, artifact and API efficiency. Trace exact RC.1 adoption refusal reasons and version-aware compilation/cache; preserve final exact linkage and seal. Audit per-lane package acquisition, crosswalk archives, repeat review/approval metadata, authenticated asset checks, pagination, journal and PR poll. Consolidate safe same-job read-only checks or immutable receipt observations where identity and approval boundaries permit; keep protected token/environment stages distinct. Conditional GET only with bound ETag/auth/representation and verified retained data; never cache live effect preconditions as authority. Compare actual adoption, duplicate bytes, API attempts, queue, cost. | High on CD, staged |
| P6 | Integrated acceptance and documentation. Compare exact-head matched cohorts (controller-only, docs, product, mixed, native/schema, protected merge, authorized RC/Stable and original resume as actually exercised). Retain Quality, all applicable Native/installed assertions and release provenance, negative/fallback tests, exact-tree delivery, recorded NOT_RUN vs PASS. Review BDH/Skills references affected by actual changes; update existing docs and operator guidance. Keep production dispatch separately authorized and no merge until owner acceptance. | Final |

Targets are engineering hypotheses, not promised numbers: for a proven
release-controller-only delta, avoid most of the observed 123.5
runner-min of unrelated development Native without reducing applicable
release verification; for rapid successive commits, avoid work on obsolete
heads. For product changes, improve the 16–17 min execution window and
125 runner-min using actual profiling, not a mandatory reduction in lane
count. Aim to avoid the ~4.7 runner-min of verified duplicate speculative
VERSION-merge builds if the dependency investigation supports it. Reduce
first-public-proof anonymous REST observations from three to two where
equivalent direct Git proof is verified, and reduce redundant authenticated
observations and transfers without lowering evidence. Track preflight/
backoff and actual human review separately, not as test execution.

Rejected or deferred: wholesale build-system replacement; external runner
or cache service migration without a measured need; sharing mutable
native host state; removing full Stable native acceptance; treating
an authenticated release view or a skipped test as an independent public
proof; speculative credential/IP rotation; moving PR checks to scheduled
canaries; arbitrary release approval/serialization weakening. The current
tag-only RC already omits full Stable-specific native acceptance with an
explicit coverage boundary; do not count that existing distinction as a
new optimization.

## P0 handoff

Initial #285 correctness head completed both hosted workflows (9/0/8 and
35/0/1). Current P0 is a baseline, not final signoff. Remaining empirical
gaps include all-lane adoption and duration census of build/cache/stage
markers, mixed/superseded commit cohorts, actual current tag-only RC
success, and representative end-to-end Stable resume after rate limit.
Do not create new releases solely for measurement. Recheck the original
v1.4.0 state before any later merge or publication. No settings, release,
journal or production host mutation was performed in P0.

## P1a checkpoint — direct public ref observation

2026-12-11. Re-read the exact #285 initial source, HTTP adapter, publication
readback fixture, quota preflight and diagnostic consumer. Public Git
`ls-remote` can establish the exact ref object without the REST core quota
because the Git ref itself is the required identity. Use it on the normal
path, not as a fallback after a rate limit. The separate authenticated
direct-commit assertion and exact candidate SHA comparison remain in
publication; the Git result is not a standalone proof of object type.
Fixed public HTTPS remote, fresh temporary directory, no inherited Git
config or credential environment, no redirects, 30-second bound, exact
tag and peeled-ref patterns, reject annotated/malformed/foreign/duplicate
observations. Exit 2 with empty output is an observation of missing exact
ref; other failures are unavailable, never absence. Preserve independent
public Release metadata, all seven public asset bytes, Latest, receipts,
authorization, and historical replay.

- Original operation `f8e20ce04028023ba883fc27d72b31c4` completed with
  guest exit 0. Focused publication HTTP, durable publication, status,
  orchestration: 64 tests passed. Real temporary Git fixture observed
  direct/annotated/missing tag behavior; mocked failure and credential
  isolation paths passed.
- Complete seven-asset fixture: before visibility 22 authenticated Latest
  checks, zero anonymous metadata reads; first public proof two anonymous
  REST metadata reads + one public Git tag observation + all seven public
  downloads. No mutation retry. Quota preflight threshold now two, not
  three; preflight/backoff policy otherwise unchanged pending P1b.
- Actual credential-free read-only public v1.4.0 tag matched original
  `47f383dc0ad5bd5759fca607fd9d19a06ab4d146`.
  This establishes the Git transport observation, not a new receipt or
  end-to-end publication. No GitHub write, tag mutation, intent resume,
  or new release was dispatched by the test.
- P1a implementation and focused validation complete locally; hosted
  exact-head and full integrated release acceptance remain open.
  P1b must review long preflight waits, release serialization, actual
  quota observations and remaining public REST calls before changing
  the wait policy. Do not count a fixture as a hosted latency saving.

## P2 checkpoint — whole-PR native scope and latest-head scheduling

Re-investigated on the current #285 head, synchronized with v1 closeout #286.
Implemented P2a–P2c together to avoid one intermediate CI run per edit.

- **P2a:** S2, schema and Forward PR routes coalesce whole disposable
  first-attempt same-repository ordinary PR runs on a changed synchronize
  event. Manual, fork, release, reopened and explicit rerun routes retain
  independent run/attempt identities. Quality and distribution are not
  cancelled across runs: a live exact-source RC/Stable consumer may need
  their result. The reusable N2 producer retains isolated run/attempt/lane
  identity. There is no new token, cancellation API or release permission.
  GitHub concurrency is scheduler coalescing, not an atomic latest-head
  assertion; reordered delivery or a duplicate event can still require a
  rerun of the current head. Never interpret a cancellation as PASS.
- **P2b:** remove S2 PR path filters; the scope job compares the complete
  exact PR base/head Git delta, including modes, with no rename elision.
  Only regular documentation and modified audited offline release paths
  may defer native work; unknown paths, shared release planning/build
  helpers, workflows, fixtures, or mixed product changes are full.
  Same-repository, exact event identity and up-to-date ancestry are
  required. Journal-owned Stable VERSION and metadata closeout retain
  their existing proof checks. Repository variable
  BOXWEAVE_PR_NATIVE_FULL=1 forces full PR Native; rerun-all also defaults
  full. The scope is a NOT_RUN verdict, not installed acceptance.
- **P2c:** replace narrow Forward/schema PR path filters with the same
  whole-PR gate and a separately audited release-only independence list.
  The specialty fixtures use the actual product, wrapper and shared
  installed helpers; schema also uses candidate build and license helpers.
  Changes outside the reviewed exclusion set deliberately execute both
  specialties rather than risk an omitted input. This widens coverage
  and may increase cost for product changes; measure rather than assume
  net savings. The three historical schema upgrades now depend only on
  scope and run independently on separate hosted VMs; the 1.3.2,
  fresh-v8 and coordinator-cut proof lanes remain unchanged.

Dependency investigation distinguished release helper names from native
build and witness imports; notably release_plan.py and release_licenses.py
cannot be treated as irrelevant merely because of their names. The S2
exclusion set is deliberately narrow; current #285 changes the workflow
and shared classifier, so it must execute the full matrix. The CI census
now models the new unconditional workflow triggers and conditional jobs
without calling a deferral PASS. It retains historical path-filter routes.

Local focused checks: 22 scope, 20 S2 gate, 17 run-report and 28 native-build
regressions passed (87 total). Real temporary Git fixtures cover whole-PR
mixed deltas, unchanged head reruns, forced-full, unknown release files,
wrong PR identity, stale base, symlinks/mode changes and independent schema
job dependencies. Actual GitHub cancellation, hosted scope behavior and
before/after runner-minute comparison remain P6/hosted evidence, not local
proof. No production release dispatch or host mutation.

### P2 hosted correction — retain current acceptance contracts

Original exact-head 70385c4: schema workflow 48774450562 passed all seven
jobs (including the scope and six independent real installed proofs).
Quality 48774451027 and S2 48774450683 failed in the shared offline
witness-map suite: 23 assertions still assumed the removed PR path
filter. Forward 48774450606 passed the scope, fresh and two legacy
lanes but failed both historical upgrade lanes at the outdated
separate-preparation expectation. Original logs identify the common
causes; no native failure is inferred from the S2 preflight rejection.

Update the witness-map regression to assert unconditional PR scheduling,
the actual shared scope verdict for every original cutover/oracle path,
and successful-scope-only deferral. Preserve lane, receipt and native
assertions. The Forward fixture now tests the integrated E3c Project
evolution introduced by 66018ce0: verify reviewed source/target identity,
the exact absent-only defaults and complete native pre/postimages,
read-only planning, stale authorization refusal at wrapper and
coordinator, and declined interactive approval with the original service
still running. Preserve the actual published v1.3.0 refusal, owned
inventory/process/data/actor continuity, exact no-op, retirement and
unrelated native settings checks. No production implementation changes
or weakening of either acceptance route.

Local original operations 2c1f583ccd53f6d9fcf55608c0e6a4bb and
de579988bb63a0dcfd71db51c3df5829: N2, S2.5 and crosswalk offline
preflights passed; direct full Python discovery 1379 tests passed
(guest exit 0). The first operation's final make invocation could not
run because this Box has no make; equivalent Python discovery was
executed separately with the installed C compiler. Hosted exact-head
rerun remains required. Do not start P3 implementation before resolving
these acceptance failures; no publication or production effects.

## P2 hosted acceptance and P3 — repeated exact-source work

P2 correction 6f6b349: Quality 48781027282, Native 48781027158,
Forward 48781027131 and schema 48781027098 all completed successfully.
The installed checks now accept the current coordinator, without relaxing
any of the original assertions. P2 closes implementation/hosted regression;
cancellation and matched-cohort performance evidence remain P6.

P3 reviewed current head 6f6b349 / protected base 01cd24e7. Two actual
static reuse blockers were identified, not inferred from the hit rate:

- Quality job 149969182783 on the P2 correction reported
  STATIC_SOURCE_RECIPE common=quality-gate.yml, with all four individual
  recipes matching, then RECIPE and retained=false. Exact diff from
  protected v1 showed only the removed quality-job concurrency stanza
  and comments before the retained static recipe boundary. Accept both
  reviewed prefixes and the P3 exact prefix (only additional
  pull-requests:read for authenticated merged-PR observations). No
  wildcard workflow trust, no checker or fingerprint relaxation.
- Protected pushes 48753752793 and 48755158721 made just one authenticated
  metadata request before reporting unavailable event=pull_request.
  Both original PR workflows had already completed successfully before
  these lookups. Exact read-only observations 9bc1838df001cd2f5e477b021a45d1e6
  showed the unique successful first-attempt original runs 48747235244
  and 48754094077 had empty pull_requests arrays after merge.
  The exact merge commit association query (operation
  216a1314443c33ed815844076da37fb8) returned the single closed #284
  with merged_at, exact merge SHA, original head SHA/branch and v1
  base SHA. Three anonymous investigation reads only; runtime fallback
  uses the authenticated read-only Quality token. Empty arrays (never
  malformed/nonempty mismatches) may now acquire the complete unique
  merged PR association using exact two-parent Git ancestry and equal
  source trees. Re-observe the original run and association after archive
  verification; preserve exact original first-attempt job, step,
  artifact, tree, environment and group digests. Extra cost: two
  authenticated association reads in the eligible missing-association
  case, none when normal association is present. No acceptance based on
  a public observation or transitive receipt.

P3 also defers speculative RC.1 builds on the protected VERSION merge
only, when authenticated checkout data and the replay-validated original
Stable journal bind the nonforced protected push, first parent, exact
one-parent VERSION-only branch, identical merged tree, original PR
number, Stable plan and merge-authorized state. MERGE_PENDING covers
the existing race before the writer records SOURCE_READY; subsequent
states require exact merged_source. Missing, ambiguous, stale, unrelated,
manual, forced, rerun, nonregular or mixed inputs keep both architecture
builds. Required Quality, source distribution probes, current Stable
prepared architecture builds/package/seal and all release-native lanes
remain unchanged. The original same-run prebuild decision remains
authoritative at finalize. The historical duplicate build cost was
4.7 runner-min on 48755158721, not a measured new saving.

S1 already consumes same-run common Quality evidence; its unique checks
and exact architecture Go/CGO/SQLite builds are not substitutes for
protected source validation. No broader test/race or binary reuse was
adopted without independent input and actual performance proof. Static
environment/tool/image fingerprints remain deliberately strict, so
environment mismatch, expired evidence or an unavailable observation
still executes current checks. No waiting/polling added; the existing
20-second optional reuse read budget remains.

Hosted matched merge/Stable VERSION observations, actual reuse and
net benefit are still pending. No formal release or merge was performed.

Verification: 107 focused regression cases passed; after final association
re-observation hardening, full Python discovery passed 1384 tests plus
9 H3A checks; format 2326 files, YAML 36 files and staged whitespace
passed (operation 8cb8dcdb5d4980179b04fffb98b885c2, exit 0).
P2 schema lane logs 149969318628, 149969318701 and 149969318708 show
all three historical upgrades starting within 1.32 s and completing
within a shared 155.80 s log window. Their prior serial lane durations
summed to approximately 6.4 min before queue gaps; different source and
runner observations, not a controlled total-run comparison.

## P4 — critical native path, conservative installed test reuse

P3 exact head 5d0a780 / base 01cd24e7: all four hosted workflows
succeeded (Quality 48811187232, S2 Native 48811187140, Forward
48811187159, schema 48811187149). Static evidence recording was restored:
job 150074678620 retained artifact 16535362771 (540 bytes), preparation
0.388 s, reused 0/4 on this ordinary source PR. Protected merge and
Stable VERSION skip/hit rate remain untested in the new route.

P4 inspected the original successful lanes in two successive exact-head
cohorts. Durations below are literal emitted stage timings in seconds,
not controlled comparative savings or billing. Acquisition time includes
original verification and download, not the later local N3 recheck.

| Original job | Lane | A/B build | Shared acquisition | Bootstrap | N3 | Lane-specific |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 149969605905 (P2) | scoped | 14 | 3.783 | 111 | 9 | 470 |
| 149969605354 (P2) | scoped-s2-native | 14 | 3.450 | 41 | 9 | 539 |
| 149969604287 (P2) | scoped-offline-original | 14 | 4.532 | 45 | 9 | 144 |
| 150075241974 (P3) | scoped | 9 | 6.223 | 42 | 9 | 390 |
| 150075241519 (P3) | scoped-s2-native | 11 | 3.881 | 46 | 9 | 386 |

S2.5 job 149969292566 took about 444 s, including 70.124 s local
candidate compilation and 55 s native bootstrap. P3 shared producer
150074783934 compiled install-tests in 11.056 s (34,464,456 bytes;
17,506,256 byte archive 16536572389). The P3 scoped lane started several
minutes after the shared producer finished despite being first in its
matrix. Actual runner availability and scheduler order are not established.
Creating a new shared S2.5 candidate dependency or changing matrix order
alone is not a demonstrated net improvement. Keep its distinct profile.

The largest repeated gap in scoped was between N4 reincarnation and
the first D4 Box create (79.986 s on P2, 59.087 s on P3). Source review
found a second local go test -c ./internal/install compilation in that
interval. The gap includes the initial D4 operation, so do not label
all of it build time. The existing producer already compiles exactly
that test package with identical Go recipe and the consumer acquired
its bytes for N3. A real offline compile in the development Box
(operation 7c4f3949156e58d1e073865796ac1813) took 14 s and listed both
fixed D4/N4 recovery entrypoints with actual eager loader startup.
No privileged native fixture was executed by this offline test.

P4 uses the original already-verified install-tests artifact for
those two entrypoints only in the original scoped first-attempt PR
lane. Recheck same-run acquisition identity, lane, exact source,
manifest/file digest and pinned Go/ELF runtime requirements after
preceding native work, and require both fixed test names. No extra
archive acquisition; if any recheck is unavailable, compile locally
before recovery. Actual installed D4 and incomplete-original N4
assertions, ordering and failure behavior are unchanged. Local A/B
candidates, all 32 PR lanes, all three N3 executions and release/manual
local recovery compiles remain. Mark recovery adoption separately
from N3, with a separate timing stage and explicit fallback reason.

Do not split the main S2 lane merely to shorten a green matrix.
Its complete probe binds one original ledger, service identity,
simulated and real WAN observations, spool and foreign-native
witnesses. P2/P3/P4 artifact/volume/environment subprobes require
clean dedicated inventory and currently run in that same reviewed
sequence. Splitting adds another actual clean bootstrap and changes
the proof union; scoped's shared N4/D4 and last incomplete-original
sequence also requires preserved state. A separate fixture design
would need matched savings and full witness-map equivalence first.
Never remove the three N3 repetitions or shorten required network
failure observations to improve a timing result. Keep package
selection, signature, real Incus initialization and independent
isolation; observed bootstrap variability (41–111 s) is not an
argument to reuse mutable native hosts.

Add fine-grained advisory timings for the existing S2 file/core,
environment, volume, archive, final ledger/foreign and advisory
research phases, and the N4 lifecycle/D4 recovery stages. They are
subintervals of lane-specific, not additive runner-minutes. Use
them to identify actual future splitting or setup benefit instead of
claiming the entire old log gap as savings. No acceptance-marker or
release-workflow changes. Hosted P4 adoption and matched duration
comparison remain required; no formal release or merge performed.

Local P4 verification: 94 focused Python regressions passed
(operation 1dbc1dec0e95d35fdb2e9733d9301d42); full Python 1387
tests and nine H3A checks, both modified shell syntax checks,
2326-file format, 36-file YAML and staged whitespace passed
(operation f37fe4858008be713a780f8d7f8a666b, guest exit 0).
The actual offline compile/list and the two original installed
test entrypoint source reviews passed; these are not installed
native acceptance. Exact hosted current-head execution remains open.

## P5 — release archive and read-boundary efficiency

Reviewed exact P4 head e5a273d / base 01cd24e7. P4 hosted Schema,
Forward and Quality succeeded; Native was still active during this
investigation. P5 changes are confined to the release controller, documentation and
offline fixtures; no release was dispatched or merged.

Rechecked original v1.4.0 jobs 149890197945 and 149890761082. Actual
crosswalk: 33 authenticated archive redirects, 78,591,696 signed bytes,
42 metadata reads, 13.196 s archive request time. Actual publisher:
5 authenticated archive redirects, 78,579,794 signed Actions bytes,
115 Actions metadata reads, 17.219 s archive request time; 7 authenticated
asset downloads (78,327,749 signed bytes), 139 publication metadata
reads and 10 publication effects. The latter includes live tag, draft,
Latest, asset, authorization and effect-boundary observations.
N2 149882641249 already used just one package archive (39,346,141 bytes).

Existing package and candidate-bind contract establishes original
architecture byte identity before native work. The durable journal
seal binds both original jobs/attempts/artifact IDs/digests and
package asset hashes. Every native lane already calls acquire_prepared
with the bound digest: fresh complete run/job/artifact inventories,
independent original metadata reads, exact package ZIP hash and
unpacked byte verification, reconstructed architecture origins, all
expiry checks, then exact full seal digest comparison. This is not
trusting a producer's self-reported checksum. The initial full
three-archive verification and reserved-build checks remain unchanged.

Extend this existing verified-bound mode to the Stable crosswalk
(already transitively depends on candidate-bind), authorized final
publisher and original partial-publication recovery. The crosswalk uses
the same durable digest as native lanes. The publisher gets the digest
from the validated original journal row or already accepted publication
capsule, never from an untrusted downloaded report; rechecks any retained
crosswalk seal before acquisition and compares the full reconstructed
report, approval and capsule before effects. Review-side reconstruction
of a failed original crosswalk can use that same durable digest; still
reads all 30 original lane ZIPs when the report does not exist. Legacy
unbound helper callers keep the full archive path. No fallback to a
different candidate if original metadata, bytes or expiry drift.

Expected per completed Stable first publication: crosswalk 33 -> 31
and publisher 5 -> 3 Actions archive redirects/downloads, with four
fewer signed downloads overall (roughly 78 MB combined from the
historical v1.4.0 transfer profile). This is a model using actual original
package and total-byte observations, not a new hosted release result.
Original per-artifact metadata checks, 30 successful lane assertions,
72 mapped markers, exact Quality and separate native authorization
remain required. Tests check same seal with 6 metadata reads and
3 -> 1 archives, plus changed/expired architecture identity, retained
report mismatch, wrong durable digest before native collection,
reconstruction and approval propagation. No receipt schema changes.

RC ordinary adoption reviewed: Stable and later RC need their own
version linkage, and branch RC.1 must match tracked source VERSION and
the protected reviewed workflow/build recipe. A version mismatch now
fails the optional path before checking recipe or contacting Actions.
Expose sanitized fallback stage (SOURCE_VERSION, REVIEWED_RECIPE,
ORIGINAL_PROVENANCE, BINARY_VALIDATION) while retaining the original
fallback reason and reserved output refusal. No broader candidate
identity/recipe acceptance, no speculative version-neutral binary or
extra external cache. Existing Go cache can reuse compilation but not
the final exact version-specific linkage. Current successful ordinary
tag-only RC adoption data is still insufficient; no hit-rate claim.

Audit of publisher read graph: current draft verification uses one
invocation-local verified asset identity cache only with matching
fresh digest and metadata; it already avoids re-downloading unchanged
authenticated assets while still reading live inventory. Retained
crosswalk already avoids 30 original native ZIPs while re-reading all
30 individual artifact metadata. Repeated approval and protected
source checks surround every actual effect; final draft and Latest
are re-observed after byte verification. Do not replace these checks
with cached mutable authority. Full release inventory is required
before binding a draft ID, and known IDs use direct observation.
Pagination preserves complete inventories and drift detection.
Conditional GET without evidence of unchanged representation and
exact cache lifetime is deferred; the measured additional reduction
here is archive requests/bytes, not an invented 115->N metadata
count. P1b independent public quota wait/serialization remains open.

P4 hosted scoped job 150089692093 succeeded: original N3 and N4 both
VERIFIED_SAME_RUN, recovery-test-build elapsed_s=0 (whole-second
resolution), D4 installed recovery 38 s and original D4 no-replay
and N4 partial Forward continuity assertions PASS. Its lane-specific
time was 341 s versus 390/470 s in the earlier two cohorts, not a
controlled causal saving. The original complete job census observed
34 successful, 1 active (scoped-s2-native) jobs, before the final join.
No assertion of whole-workflow success at that observation.

The exact v1.4.0 architecture upload logs supply the historical sizes:
amd64 job 149880717430, artifact 16505976437, 20,381,147 bytes;
arm64 job 149880717771, artifact 16506630706, 18,845,056 bytes.
Each bound reacquisition avoids 39,226,203 bytes under that profile;
two such stages model 78,452,406 fewer signed archive bytes.

P5 local verification: 118 focused cases plus the subsequent RC
early-refusal regression, full Python 1392 tests and nine H3A checks,
2326-file format, 36-file YAML and staged whitespace all passed
(operation a74dc4e484b0fd32a60308f442504795, guest exit 0).
Actual hosted release replay and net effect remain unverified.

## P1b — bounded quota admission and recorded-receipt resume

Revisited after P5 source head 683d71b, base 01cd24e7, before any
new production dispatch. In original v1.4.0 publisher 149890761082,
public visibility had already changed when the first anonymous REST
GET failed at 09:54:28Z with remaining=0 and reset 10:31:14Z.
That is approximately 36 min 46 s until reset, not a failed upload
and not a measured wait by the new preflight. The previous policy
allowed a single reset wait up to 3605 s before App mint, within a
65-minute preflight and 115-minute publication job. This serialized
workflow can hold the release slot while idle; the quota observation
is not a reservation, and changing runners or rotating identities to
evade limits is not an acceptable remedy.

Keep the fixed two anonymous REST observations (Release inventory
before public asset download and independent Latest after the download
and exact public Git tag). In Stable, Latest may identify the same
release, but moving its only observation before transfer loses the
final Latest assertion, and moving the only public inventory read to
the end loses the original pre-transfer public identity binding.
RC needs a different Stable Latest identity anyway. Do not collapse
the two observations or substitute authenticated data for public proof.
Keep the original seven independent public byte reads and all
authenticated effect-time checks. The quota endpoint is a separate
capacity hint, not primary quota consumption or visibility proof.

Choose a short bounded admission policy: 600 s maximum explicit
pre-mint rate-limit sleep, one re-observation; a longer indicated wait
prints RELEASE_PUBLIC_QUOTA_DEFER with safe numeric duration and fails
closed. Reduce the preflight step to 15 minutes and the whole job
to 65 minutes, keep the post-mint writer at 45 minutes. No concurrency
group change, automatic rerun, queue bypass or competing intent. This
trades automatic completion after a long reset for earlier release of
the serialized runner and a fresh authorized original resume. The
historical 2206-second reset interval would be outside this budget;
it is not a claim that a future run would otherwise have waited 2206 s.
Other release effects and closeout keep the existing serialized
journal model.

The rate-limit transport previously debited the ten-minute
post-visibility budget only when extending its per-request deadline.
Multiple short throttles could therefore exceed the supposed aggregate
limit. Now every confirmed anonymous REST metadata rate-limit sleep
in publication-readback mode consumes one invocation-local 600-second
budget, with bounded per-request retry count. The quota endpoint's
rate-limit handling belongs to its preflight caller, preventing hidden
nested throttle waits. Normal authenticated reads, signed asset
transport, public Git and mutation semantics are unchanged. Transient
read retry remains distinct from rate-limit sleep accounting.

Final route audit: the existing release_native_approval.recorded_resume
already reads and validates a PUBLISHED receipt and current authenticated
release identity, returns an empty publication_environment, and bypasses
the entire protected publisher via its existing workflow condition.
A redundant prototype additional preflight journal read was therefore
removed before delivery. Keep that existing faster recorded resume; no
extra credential or API request, no new authorization path. An original
public-but-unrecorded PUBLISHING row still needs the independent proof.
The live journal was observed read-only: original v1.4.0 intent
c7162bba1e3ab1176582c9f1242836901a7bfe0bfbeb1b6504b3591dcfc723f2
revision 17, PUBLISHED / PUBLISHED / closeout COMPLETE, release
477975044, PUBLISHED_EXACT_READBACK receipt; no pending intents.
This is a current recorded-state observation, not new public-byte proof.

Focused offline validation: 135 tests across transport, publication,
orchestration, status, inventory, closeout, approval, recovery and RC
distribution (operation 0549cc158d0ea167e33fdb60ffe44602, exit 0).
The prototype (including the subsequently removed extra receipt check)
also passed full Python 1395 tests, nine H3A, format 2326 files and YAML
36 files (operation e731ea12754effe9fbca774fb3159a33, exit 0).
Final delivery retests the affected paths after removing that redundant
code. No real release, quota reset wait, production effects or hosted
P1b acceptance were performed. Retain P6 integrated verification.

Final P1b delivery: 101 focused transport/publication/orchestration/
status/approval/closeout tests, format 2326 files, YAML 36 files and
staged whitespace passed (7541ef7439a0557e50b0b70ab1dcf0a4, exit 0)
after removing the redundant prototype path. The earlier 1395-test
full suite applies to the prototype tree, not an exact final-tree claim.

## P6a — Go race and concurrent-scenario cadence investigation

Owner extension: reduce repeated race and expensive concurrent-scenario
execution while a PR is still being developed. Prefer complete, fresh
acceptance immediately before a protected v1 merge over discovering
regressions only after merging. This extends P6; it does not authorize
weakening existing source, release, or native evidence requirements.

### Measured baseline

Exact P5 head 683d71bd008b1588e78be1b74cb5f5b34485c7e3,
base 01cd24e755268d873f5cf74a57cb7b286b92acbb. All four original
hosted workflows completed successfully. Quality job 150099978783:
`make ci-race` at 15:54:42.718Z through `make ci-build` at
15:57:52.856Z, 190.14 seconds. P3 job 150074678620:
15:17:32.935Z to 15:21:05.869Z, 212.93 seconds. These are step
elapsed times, including compilation and the subsequent s1lab test.

| Package | P5 race package seconds | P5 ordinary amd64 seconds | P5 ordinary arm64 seconds |
| --- | ---: | ---: | ---: |
| internal/state | 93.854 | 23.497 | 35.408 |
| internal/control | 64.927 | 14.266 | 15.865 |
| internal/install | 39.460 | 5.229 | 5.671 |
| internal/native | 29.661 | 2.765 | 2.496 |

Ordinary architecture build jobs 150100076696 and 150100076599
are the same source, different runner contexts; these are not a
matched hardware benchmark. Package elapsed times overlap and
must not be summed as workflow wall time. Five development commits
with only the final one executing this original race step would avoid
about 760 seconds of gross race-step execution before accounting for
replacement feedback, compilation/cache changes, and scheduling.
The actual net saving and critical path must be measured.

The current Makefile explicitly disables Go result caching using
`-count=1`. GitHub's setup-go build/cache restoration does not
establish fresh execution or guaranteed cross-commit cache hits.
Both ordinary architecture jobs also run ordinary Go tests. Keep
architecture-specific evidence distinct; avoid counting a native
or ARM64 assertion as redundant merely because its Go test name
matches an amd64 test.

Native concurrent scenarios are not synonyms for the race detector.
The current source includes concurrent OAuth revocation, SQLite
open/migration, recovery-key replay, capacity admission, network
lease races, and root-journal exclusion tests. Some ordinary Go
tests invoke subprocesses or external fixture inputs. Native
`scoped-auth-races`, `scoped-overlap` and other lifecycle lanes
exercise real installed behavior. P5 scoped job 150100550314
confirmed same-run N3/N4 reuse and a 331-second lane-specific stage;
scoped-s2-native job 150100550858 had 387 seconds of lane-specific
work, including 108 seconds core, 95 seconds archive and 58 seconds
volume. Neither total proves concurrency alone is the bottleneck.

A matched local profiling operation
dc7f12172b60c4ca58df358c244d7b3b was admitted on the exact P1b
checkpoint 926f7615b6a25f039546c47d32db03af55819aac, Linux amd64,
Go 1.26.10, two reported CPUs: sequential `go test -json -race
-count=1 ./...` and ordinary `go test -json -count=1 ./...`.
The operation was still VERIFYING at this checkpoint; no local
timings, PASS, or result-cache claim is inferred. Collect its terminal
exit and package/test event durations before selecting slow cases.

### Cadence alternatives and guardrails

- Reject push-to-v1-only full acceptance: it detects races after the
  protected branch has already changed, and the current release
  controller consumes the exact-source required quality result.
- Prefer a development feedback tier and a fresh final acceptance
  tier. Same-repository ordinary Draft PRs are a plausible explicit
  development signal; forks, release-owned branches, reruns, unknown
  identity, ready PRs, protected pushes and manual full checks keep
  the full route. A final readiness transition and later head changes
  must obtain the complete applicable acceptance for the exact head
  and current protected base. Do not run an unconditional post-merge
  race duplicate solely to compensate for a missing pre-merge gate.
- GitHub considers skipped required jobs successful. A green
  lightweight quality-gate or a skipped race step is therefore not
  sufficient for safe draft deferral. Review the existing strict
  quality-gate ruleset (documented in QUALITY_GATES.md) and choose
  an explicit non-success/incomplete required verdict or a proven
  distinct final required check. A fast draft feedback result is not
  merge or publication acceptance. Test the same-SHA draft-to-ready
  transition, newer commit, base advance, reopened/rerun, and
  release-owned routes; never accept stale evidence.
- GitHub merge queues support organization-owned public repositories
  and qualifying organization Enterprise Cloud private repositories.
  Do not assume this repository has merge-queue support or change
  ownership/protection settings to implement the experiment.
- Built-in Go test result caching is suitable for explicitly
  non-acceptance development feedback; it does not constitute
  repeated fresh race/concurrency execution. Keep `-race -count=1`
  at the final applicable acceptance boundary. Use exact reviewed
  dependency closure rather than name-based Race/Concurrent filters.
  Unknown inputs, changed fixtures, or unreviewed recipes fall back
  to full acceptance.

References reviewed:
[Go race detector](https://go.dev/doc/articles/race_detector),
[Go test caching](https://go.dev/src/cmd/go/internal/test/test.go),
[GitHub required check semantics](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks),
[GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows),
[GitHub merge queue availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue).

### P6a implementation and acceptance work items

1. P6a.1: finish matched ordinary/race per-package and per-test
   profiling; inspect expensive case bodies, fixture repetition,
   compile time and cache behavior. Compare default package
   parallelism before tuning runner concurrency.
2. P6a.2: audit existing required quality semantics, source-s1,
   architecture joins, exact ordinary RC.1 adoption and release
   acceptance consumers before introducing a development tier.
   Evaluate same-head multiple run association (ready-for-review
   can create another run) and existing static evidence recipe
   pins. Implement the smallest fail-closed draft/final route
   only when these dependencies are preserved; use normal
   protected-branch checks, not a settings bypass.
3. P6a.3: separate only measured expensive, independently classified
   Go stress/concurrent scenarios from ordinary feedback when
   justified. Preserve normal behavioral coverage and the final
   complete uncached race and tagged s1lab suite; inspect native
   lane dependencies separately. No blanket exclusion of tests
   named Concurrent or Race, no shared mutable native state.
4. P6a.4: validate the draft development sequence, actual ready
   transition, later commit, strict base change and failure
   cases; compare total runner-minutes, wall time, number of full
   executions, and actual final acceptance. Update Quality Gate
   documentation and BDH only for the behavior actually delivered.

No workflow cadence or protection settings were changed during
this investigation. All P6a implementation/hosted transition
acceptance remains open. P5 is now all-green; P1b retains its
validated exact checkpoint and may be advanced with this document
without cancelling the previous native run.

### P6a.1 and P6a.2 — measured race overhead and bounded draft feedback

The first local profiling operation dc7f12172b60c4ca58df358c244d7b3b
reached terminal guest exit 124 for the combined 600-second operation.
Its complete race command exited 0 in 456 seconds: 924 top-level
tests / 2666 successful test and subtest events, no failed test
events; 13 packages passed and one package has no tests. The ordinary
command was interrupted before state finished. Independent
ordinary-only rerun 06e1fbf0c0b8feb7efd20a9f00b87c19 passed in 238 s
(exit 0), with the same 2666 successful test/subtest events.
Both ran on exact P1b source 926f761, Linux amd64, Go 1.26.10,
CGO enabled, two reported CPUs, no Go test result cache (-count=1).
This is a same-lab sequential comparison, not a controlled
cold-cache or repeated randomized benchmark.

| Package | Race seconds | Ordinary seconds |
| --- | ---: | ---: |
| state | 254.748 | 208.756 |
| control | 69.650 | 23.719 |
| install | 42.703 | 19.183 |
| native | 29.416 | 3.595 |

Full command wall time was 1.92x with race, including build and
runner/load/cache differences. The historical hosted ci-race step
remains the appropriate gross saving baseline (190–213 s per
development run); do not sum overlapping package or child times.

Slow race cases (seconds) include TestP5PortableRootStageProfile 23.89,
TestNetworkHistoryBeyond256AndExactCorruption 13.81,
TestP1DiagnosticHistoryBeyondLegacyLimits 11.49,
TestP2BootPolicyChainScale 10.42,
TestS2InFlightMCPReadRechecksCredentialBeforePrivateResponse 7.50,
TestProjectCapacityConcurrentAdmissionAndReplay 7.11,
TestN3NativeNetworkLedger1024ProjectLimitAndNoPartialReport 7.07,
and TestP2BootPolicyScale 7.06. Ordinary slow cases include
TestNetworkHistoryBeyond256AndExactCorruption 10.81,
TestProjectCapacityUnknownCreateStillOccupiesSlot 6.96,
TestN3NativeNetworkLedger1024ProjectLimitAndNoPartialReport 6.82,
TestProjectCapacityConcurrentAdmissionAndReplay 6.78 and
TestS2InFlightMCPReadRechecksCredentialBeforePrivateResponse 6.35.
Source review identifies large sequential fixtures as well as real
concurrent scenarios: 100100 operation events and 1100 recovery
audit rows, 2048 retired network entries with corruption checks,
repeated full boot policy projection and chain validation,
8 MiB portable root compression and independent hash checks,
1024-capacity admission/replay and credential expiry during
long-poll. Do not remove their thresholds, safety assertions or
ordinary architecture proof to obtain a speedup.

Implement the first bounded cadence change in the existing
required quality-gate (no new required status, settings or write
permission). Only ordinary exact same-repo first-attempt Draft PRs
with verified current v1 base/head may defer ci-race, which also
includes the original tagged s1lab test. Keep normal static, Python,
model, module and build steps, and independent ordinary
two-architecture test/build producers. Draft full-scope check ends
with explicit non-success DEFERRED_NOT_ACCEPTED, not a green
skipped or neutral gate. This is an intentional required-check
deferral, not an assertion of test failure; ready_for_review is an
explicit trigger for full checks at the same SHA. Rerun all jobs
or BOXWEAVE_PR_SOURCE_FULL=1 forces normal source checking.
Normal ready, protected, manual, release, fork and unverifiable
routes retain original applicable scope. No change to Native
cadence in this step, no test source modification.

S1 and distribution finalize depend on successful quality-gate
and therefore do not execute their final checks in an incomplete
draft run. Independent speculative architecture jobs retain ordinary
tests and experimental RC.1 binary producer opportunity; do not
treat the draft source gate as release acceptance. Exact static/RC
optional producer selectors currently require a unique run for a SHA;
a ready transition can introduce another run. Keep conservative
fallback to complete execution/rebuild rather than adopting an
ambiguous older result. Review actual same-SHA evidence in P6a.4
before relaxing selection. Update the reviewed static workflow prefix
only for the trigger/override change; original checker commands and
evidence are unchanged. P6a.3 remains open: classify and measure
expensive ordinary concurrency/scale cases and Native lane
dependencies separately. No hosted draft-to-ready verification
or actual merge is claimed by this source checkpoint.

Focused source validation: 113 tests passed across change scope, source
checks/evidence, release orchestration, artifact fetch/adoption and RC
distribution; format 2326 files, YAML 36 files and staged whitespace
passed (operation ef528a8b69beac99d3a6beba05b59c36, exit 0).
The final addition to this record changes documentation only. Hosted
Draft deferral, same-SHA ready transition and final full acceptance
are not established by these fixture tests.

### P6a.3 — native cadence and ordinary Go scope decision

P1b/P6a investigation head 92cde3ff completed all four hosted
workflows successfully (Quality 48823764568, Schema 48823764483,
Forward 48823764455, S2 48823764585). This is the pre-cadence
comparison baseline; it is not proof of the following implementation.

The P5 ordinary architecture test/build jobs 150100076696
(amd64) and 150100076599 (arm64) logged exact candidate
build/SQLite PASS at 15:52:12.839Z and 15:52:14.822Z;
the final test result at 15:53:37.101Z and 15:53:56.091Z.
The post-build ordinary suite, including test compilation,
therefore took approximately 84.3 and 101.3 seconds respectively.
The slowest package runtime was 23.497/35.408 s, not the entire
test step. The same-lab ordinary suite was much more I/O/load
sensitive, particularly state (208.756 s), and is not a hosted
wall-time forecast. The real concurrent capacity and credential
tests cost 6.78 s and 6.35 s in the lab. Large fixture cases also
test actual bounded capacity, history completeness, corruption
rejection, archive integrity or recovery. No generic test name
regex, blanket short-mode exclusions, or smaller fixtures are
justified by the data. Keep the ordinary uncached architecture
test/build contract intact, including native CGO/SQLite on both
architectures and optional exact RC.1 artifact adoption. The
expensive race/s1lab duplicate on drafts is already addressed by
P6a.2. Further Go compile-cache tuning requires matched hosted
measurements; do not add a separate ordinary test run to drafts.

The installed development matrix is the larger observed cost:
P0 baseline Native 123.5 runner-minutes / 16.2 min window,
32 N2 lane modes plus S2.5 and the final mapped S2 crosswalk.
P5 scoped lane-specific work was 331 s; scoped-s2-native 387 s.
The full crosswalk binds the complete mapped original lane
inventory; removing arbitrary auth-race/overlap/stress jobs
would invalidate that proof. Installed Forward has five matrix
modes; schema has six independent historical/fresh/demo jobs
as observed on the complete pre-cadence runs. Do not selectively
reuse mutable Incus or SQLite state, remove a lane, or weaken
actual per-lane evidence.

Apply the same exact ordinary first-attempt Draft predicate to
otherwise-full S2, Forward and schema impact decisions, only
when the whole PR is verified and the source scope is not docs-only.
Existing reviewed exclusions take precedence. Defer the original
applicable suite together, report DEFERRED_DRAFT_FINAL_ACCEPTANCE
and NOT_RUN (no receipts or native PASS); the source required
gate separately remains non-success for full-scope draft feedback.
No new branch rule, write credential, lane, or publication scope.
All three workflows explicitly trigger on ready_for_review.
The existing whole-PR impact classifier recognizes that event
and runs its original applicable matrix; a malformed draft=true
ready event cannot enter the draft deferral. Keep the isolated
ready/reopen/rerun concurrency routes, exact same-run native
producer/crosswalk checks, 32 N2 modes, all S2.5, Forward and schema
assertions. The native force-full and source force-full overrides
disable the draft-specific deferral as documented; existing
independent scope exclusions remain when only source is forced.
Manual, rerun, release-owned, unknown identity/base and ready
routes retain normal behavior. No changes to actual release
native gates or artifact selection.

This deliberately reduces early installed/native feedback;
agents can force a full native run when investigating a real
native issue. The existing v1 ruleset enforces quality-gate,
not the three separate native workflow completions. Do not
claim that ready automatically makes a merge wait for every
native check: explicit applicable Native acceptance remains
part of the project merge procedure. A green scope-only
workflow is NOT_RUN. Verify final exact-head native receipts
and all applicable jobs before merging. P6a.4 must verify
actual same-SHA Ready transition and results; no real merge or
release is authorized by this optimization.

The large native runner-minute reduction is a projected
per-disposable-draft benefit, not a measured after-change
result. The final ready run pays the original applicable
native cost and later Ready commits run again. For source
changes in drafts this is preferable to speculative partial
lane adoption or name-based Go test filtering.

P6a.3 validation: 153 focused tests passed across exact scope,
source checks/evidence, Native binary/DAG, release artifact
fetch/orchestration and RC distribution. A nonexistent standalone
test_ci_job_history module yielded no tests, not a regression.
The full offline Python discovery (1397 tests, 144.805 s,
operation 3038bc4b5f2f9b86abb8fef3fa24de0d) exposed 25 subtest
failures in two historical witness-map tests: their mocked
native_pr_delta returned a delta without supplying the now-read
PR event. The conservative result was EXECUTE_UNVERIFIABLE.
Corrected only the two synthetic event fixtures, retaining all
original assertion expectations. Final affected witness-map 16
tests and scope 26 tests passed; nine H3A, format 2326 files,
YAML 36 files and staged whitespace passed (operation
ba04de43e1e1c990c7efd624749b97af, exit 0). Exact final-tree
full Python/hosted execution remains to be checked; do not claim
the previous full suite passed.

Live read-only Ruleset 26842628 re-observed active on refs/heads/v1:
strict required quality-gate from integration 15368, no bypass
actors, PR and resolved reviews, deletion/non-fast-forward
prohibited. No settings changes. GitHub documentation confirms
skipped/neutral required jobs may count as success; an older
check attached to an older run of the same workflow on the same
commit does not count toward the requirement if a newer run
exists. See [required status checks](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).
The real ready-for-review event remains the authoritative test
of fresh source and native check results in P6a.4.

### P6a.4 — actual hosted Draft-to-Ready acceptance

Exact tested source eb77d2b51d009b870cabcb613c68ddf3eae28fef,
tree c73695454bba6c0714e99a47d26e88149697c11f, PR 285,
base 01cd24e755268d873f5cf74a57cb7b286b92acbb, 2026-12-11.
No new source commit between Draft and Ready. All three cohorts
use complete authenticated job inventories (per_page=100,
received count equals total_count), excluding skipped job durations.
All four Ready runs were independently observed completed success,
original attempt 1, pull_request, exact same repository ID 1428014084,
with the exact same PR/base/head association. No rerun alias is
counted as another execution in these cohorts.

| Workflow | Previous full 92cde3f (run / seconds / executed jobs) | Draft eb77d2b (run / seconds / executed jobs) | Ready eb77d2b (run / seconds / executed jobs) |
| --- | --- | --- | --- |
| Quality | 48823764568 / 848 / 9 | 48828570831 / 463 / 5 | 48837355008 / 825 / 9 |
| S2 | 48823764585 / 7750 / 36 | 48828570578 / 10 / 1 | 48837354859 / 7705 / 36 |
| Schema | 48823764483 / 1081 / 7 | 48828570589 / 8 / 1 | 48837354824 / 943 / 7 |
| Forward | 48823764455 / 818 / 6 | 48828570641 / 14 / 1 | 48837354644 / 934 / 6 |
| Total | 10497 / 58 | 495 / 8 | 10407 / 58 |

Previous full run 174.95 runner-min; disposable Draft 8.25
runner-min (-95.28%); Ready 173.45 runner-min. Max individual
workflow execution window 943 / 187 / 1115 seconds respectively
(excludes initial queue, includes inter-job gaps; not billing or
whole-PR wall time). Ready is 18m35s, longer than the earlier
full S2 window; final acceptance is intentionally not eliminated.
This is an observed adjacent-commit and same-SHA route comparison,
not a controlled causal benchmark. Actual Draft+Ready combined
181.70 runner-min. A two-full-run baseline would be 349.90
runner-min at the prior observed rate; the modeled reduction is
48.07%, not a second independently measured counterfactual.
Further disposable development iterations amortize final acceptance.

Draft quality job 150136423399: 1397 Python tests passed,
all other applicable source steps and both architecture producers
succeeded; race/s1lab skipped and only explicit verdict step
failed, emitting CI_DRAFT_SOURCE=DEFERRED_NOT_ACCEPTED.
Scope jobs 150136423551 / 150136422750 / 150136422659
each emitted DEFERRED_DRAFT_FINAL_ACCEPTANCE and actual Native
NOT_RUN; no lane, S25 or crosswalk claimed success in the Draft.
Original Draft workflows' overall green Native scope is NOT_RUN.

Ready quality job 150167602540 emitted CI_SOURCE_CADENCE=NORMAL;
full Python 1397 tests in 82.764 s, full race plus tagged
s1lab step 205 s, actual amd64/arm64 CGO producer jobs
150167735195 / 150167735299, S1 150172160433 and exact
two-arch manifest 150172723352 all successful. Original Draft
verdict step skipped in Ready. Scope jobs 150167603486,
150167602537 and 150167609414 emitted EXECUTE_IMPACT_OR_UNKNOWN.
Ready S2 all 32 N2 modes, S25, original producer and final
crosswalk succeeded (36 actual jobs); job 150179157831 emitted
P1B_SCOPED_S2_EXACT_CI_CROSSWALK=PASS after original 23
receipt acquisitions (22 mapped lanes plus S25). Schema seven
jobs and Forward six jobs all succeeded, no skipped matrix.
No protected or release-native assertion was removed.

The authenticated check-runs census returned all 91 records for
this exact head. Original failed quality check 150136423399 and
new successful quality check 150167602540 both belong to
GitHub Actions app 15368. The existing release check_quality
selector requires the newest exact-head app check; no older
success or green skipped job is substituted. PR observed open,
Ready, mergeable (GitHub's mergeable field is not all required
project acceptance). Current ruleset 26842628 remains unchanged.
No merge, production release, permissions or settings change.

### P6 — integrated review, delivery and remaining empirical boundaries

- P1a direct credential-free Git tag observation was exercised on
  the actual v1.4.0 public tag and fixture negatives. Two anonymous
  REST observations remain independent of seven public byte reads.
  P1b quota preflight and cumulative budget/receipt recovery
  regressions are included in the final hosted 1397-test suite.
  Live journal re-observation: v1.4.0 intent
  c7162bba1e3ab1176582c9f1242836901a7bfe0bfbeb1b6504b3591dcfc723f2
  rev17 PUBLISHED / closeout COMPLETE, no pending intents.
  This is recorded-state observation, not fresh release proof.
- P2 exact whole-PR and specialty scheduling, P3 source evidence
  and Stable VERSION classification, P4 native binary reuse and
  preserved lane assertions, P5 bound archive acquisition and RC
  version mismatch diagnostics passed their focused and integrated
  regression paths. Prior P4/P5 actual scoped N4 adoption and
  recovery markers are retained in the earlier checkpoints.
  P6a Ready confirms the complete original applicable source and
  installed suites on the revised route, not a new release replay.
- Hosted branch history read for fix/release-rc-lineage-public-quota
  returned all 36 original PR runs, no cancelled runs or attempt
  greater than one; the expected Draft non-success and earlier
  P2 regression failures are the only non-success observations.
  No actual superseded-cancellation or all-jobs-rerun cohort is
  established by this history. Preserve the tested event/identity
  fallbacks; do not dispatch an extra expensive run solely to fill
  the metric. Docs-only, mixed, manual, release/fork and stale-base
  negatives have local exact-Git/fixture evidence; the new Ready
  run is an observed mixed/full source cohort, not a separately
  observed live docs-only or forced-full example.
- Same-SHA Draft/Ready intentionally produces two ordinary
  Quality runs. The existing optional static evidence producer
  and RC.1 adoption selectors require one unique original run;
  the two-run inventory makes that optional path ambiguous and
  safely falls back to current execution/rebuild. Do not change
  adoption authority to select the newest or earlier green run
  without independent recipe/identity/attempt and terminal-state
  evidence. This cost is distinct from the successful required
  quality check's newest-check semantics. Real new-route protected
  merge/static adoption, authorized branch RC and Stable
  publication/resume performance remain unmeasured until normal
  authorized use; no production release or merge solely for CI
  optimization. P3 speculative 4.7 runner-min and P5 four fewer
  archives / historical 78,452,406 byte model are not new measured
  production savings.
- Review existing BDH assets, update canonical CI optimization
  references and developer instructions for Draft NOT_RUN, current
  Ready checks, same-head multiple original runs, and comparative
  measurement. Existing diagnostics remain read-only and advisory;
  distinguish the deliberate quality verdict from an earlier
  regression, and recognize the exact supplied native deferral
  log marker. Retain raw failed/skipped states and ambiguity,
  complete original run/attempt census, no new status or authority.
  Do not create a separate tool, duplicate Skill, or rewrite
  historical witness records. The final diagnostic/documentation
  commit needs its own applicable source and Ready CI; retain
  the actual previous acceptance as a separate exact-source record.

Final P6 closeout source verification: 125 focused report, scope,
source evidence, artifact, RC, controller recovery and BDH tests,
format 2326 files, YAML 36 files and staged whitespace passed
(operation 0d6e9eef924ab3f8dbbf30183479bc4a, exit 0). This final
documentation addition does not change the tested implementation.
Final delivered head's applicable hosted checks remain required;
prior same-SHA Draft/Ready proofs above retain their original identity.

### Follow-up — status-only Ready transition (PR #287)

The historical P6a evidence above remains valid for its original deferred
Draft policy. Commit `7909736` on #287 restored the same applicable full
CI in Draft and Ready; leaving the four `ready_for_review` triggers then
scheduled a second complete cohort at unchanged head/base. For #287
head `5c79cd5`, original runs 48937598724, 48937598631, 48937598664 and
48937598694 completed successfully; the later Ready transition scheduled
48939396661, 48939396656, 48939396618 and 48939396703 again.

Remove only that status-only trigger from Quality, S2, Schema and Forward.
Keep opened/synchronize/reopened, existing manual or push routes, strict
up-to-date merge protection, full applicable source/native checks and
historical recipe recognition. No additional adoption or fabricated check
is needed: the actual existing checks remain associated with the same
unchanged PR revision. An updated head/base or missing/failed evidence
still requires normal verification. The edited workflow itself needs a
new exact-head CI cohort. Live non-trigger behavior is not claimed from
source tests alone.

The subsequent protected-push duplication and full CI/CD integration audit
are tracked in [CI/CD integrated review](CI_CD_INTEGRATED_REVIEW_PLAN.md).
