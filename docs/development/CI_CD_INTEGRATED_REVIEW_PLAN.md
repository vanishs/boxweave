# CI/CD integrated review — protected integration and release efficiency

## P0 — observed baseline and route reconciliation

Baseline protected v1 `f5a7e05aa154d083cc589b60aecae417e4a3a8ae`, tree
`b9d2b152b0c32e3f35f456b485554eaef8d14f69`, exact #287 accepted head
`911071eaf2230e661f76261ed34e5ed9a897091c`, same tree, original base
`110297c9bffeb84a0d086e702734e1e84d2299f6`. PR Quality
[48940408889](https://github.com/vanishs/boxweave/actions/runs/48940408889)
succeeded (9 successful, 8 conditional skipped jobs); S2 48940408942
30 success, Forward 48940408853 and Schema 48940408849 each 6 success.
The protected push [48942184210](https://github.com/vanishs/boxweave/actions/runs/48942184210)
was cancelled after 187 seconds wall time. It had executed static checks
and begun Python and both architecture jobs. This is not a completed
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
authorization. Live enablement inventory and complete consumer graph
remain to be checked before retiring any workflow.

Concrete defects: the static adapter's two-parent assumption excludes
actual squash integration evidence; a protected push whitespace check
against current origin/v1 can compare HEAD with itself; canonical CI
optimization guidance still describes superseded Draft deferral. Exact
protected binary provenance differs from PR SHA even when tree matches.
Release adoption explicitly consumes exact protected push RC.1 binaries,
and publication checks a genuine exact-source quality result; neither
can be removed simply by disabling push triggers.

## Adaptive implementation and acceptance

| Phase | Work and verification |
| --- | --- |
| P1 | Repair exact single-parent PR discovery for existing static groups; compare actual push delta; align canonical guidance. Real Git squash/merge, stale and foreign association, changed tree, attempt drift, API ambiguity, missing artifacts and fallback regressions. |
| P2 | Audit every full Quality command, Git/VCS/runner inputs and release consumers. Extend original-execution reuse for independently reviewed same-tree source groups, prioritizing full Python and Go race, without relabeling reused results as executed. Keep exact-source checks and full fallback. |
| P3 | Separate architecture-specific tests from commit-bound build and smoke; compare on-demand candidate build vs speculative push, including RC.1 adoption hit rate and latency. Preserve two architectures, embedded SHA/version, manifest and actual native gates. |
| P4 | Re-audit RC/Stable preparation, metadata closeout, artifact/journal retrieval, anonymous public verification and exact-source adoption; measure repeat reads/builds and retain protected authorization and resume safety. |
| P5 | Inventory live workflow states/callers, historical/manual routes, concurrency, reruns and reporter expectations. Consolidate only demonstrated duplicates; reconcile Skills and docs without changing historical evidence. |
| P6 | Run focused and complete source regressions and actual representative hosted PR/integration cohorts; compare completed wall/runner time, queue, API and artifact costs separately. Verify negatives, normal merge/release compatibility and report unresolved evidence. Do not create a release merely for measurement. |

No ruleset relaxation, forced green status, automatic publication or
unreviewed native-test removal. Historical #285 and #287 evidence remains
immutable. P1 implementation is the initial correction; further savings
and hosted effectiveness are not yet claimed.
