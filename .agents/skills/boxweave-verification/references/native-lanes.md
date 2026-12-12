# Native checks and exact evidence reuse

Read when a task genuinely needs native, architecture or release-related proof. Use [CI developer tools](../../../../docs/development/CI_DEVELOPER_TOOLS.md), [quality gates](../../../../docs/process/QUALITY_GATES.md) and [acceptance](../../../../docs/verification/ACCEPTANCE.md).

| Need | Existing route |
| --- | --- |
| Source iteration | Relevant direct test/Make group, nonempty local result |
| Whole-PR source impact | ci_source_evidence.py plan with exact base/head and stage |
| Single native development check | ci_native_modes.py list/describe and existing authorized manual development workflow when available |
| Native development inputs | ci_native_build.py exact clean source and actual supported Go/CGO/Linux environment |
| Full PR acceptance | Required quality job, applicable distribution, source and native jobs on actual current source; do not infer completeness from one run |
| RC/Stable | Separate current release transaction and protected acceptance, never a development result |

Examples: `python3 scripts/ci_native_modes.py list --stage development` and `python3 scripts/ci_native_modes.py describe --lane scoped-noquota --stage pr`. The output describes the real host and storage prerequisites; PLAN_ONLY is not executed proof. A native development dispatch needs its actual available workflow and explicit exact branch/SHA. Do not dispatch extra CI solely because a planning helper is used.

Static proof reuse is owned by the hosted adapter, including exact recipe/environment, original successful steps, run/attempt and artifact binding. Missing or stale proof executes checks normally. Native N3 same-run sharing is separate: exact producer/consumer identity, manifest/digest and compatible runtime, with local fallback before execution only. A test that already failed is not repaired by retrying another binary. Do not equate build success, an optional artifact or a green acquisition step with actual adoption. Preserve independent A/B builds and native assertions.

Parallel architecture prebuilds and finalization share exact source evidence but retain separate outcomes and joins; early green artifacts are not release authorization. Historical workflow definitions/registration and old branch-specific evidence do not establish current trigger applicability. Use exact committed source route, actual event/guards and complete observed job inventory. Do not delete, disable or weaken a workflow to reduce BDH overhead. Group coherent validated edits before pushing when practical, then observe the new exact head; prior-run cancellation does not erase actual failures or justify a forced retry.

For local changes to the S2 original-execution/receipt join, Actions acquisition or caller/producer partition, the existing `python3 dev/harness/check_runner.py test_pr191_s2_dag.py` (or explicit registered `verify run ci-s2-dag-fixture DIRECTORY`) exercises the synthetic full receipt set. `verify plan` recommends it for the reviewed fixture inputs alongside the narrower Gate and Witness checks where applicable. These are source regressions only; they do not dispatch Actions, fetch live artifacts or establish installed-native PASS. Use the original hosted evidence for actual acceptance.

For UNKNOWN recovery use the matching [installed lab workflow](../../../../dev/README.md#disposable-unknown-fixture-workflow-p5) only on an explicitly eligible disposable installation. The PR-only tagged lane proves synthetic entrypoints separately from genuine native cuts; it is not an ordinary release candidate. Check original IDs, claim/provenance, closure, independent new work and refusal evidence, not just the outer operation status. Run the complete local Python regression when changing lane routing: focused matrix tests alone can miss the committed-route reporter.

For interruption and storage-capability claims, keep the tested conditions attached to each witness. A normal installed restart, a live native stream interruption and a synthetic worker process exit prove different boundaries, not a combined installed crash mid-stream. Likewise, root-disk quota or another pool does not establish custom Volume quota or driver compatibility. Use complementary evidence for the initial supported scope; run a combined witness only when the assertion requires it, and record untested combinations without turning them into runtime restrictions.

For GPU changes, reuse the existing native/source and Forward fresh fixture regressions. Use the [opt-in GPU manifest](../../../../tests/mcp/README.md#shared-gpu-candidate-opt-in) for an explicitly selected matching disposable controller; inventory absence, shared configuration, real hardware execution, configured-GPU upgrade and nested/vendor/nonroot execution are distinct claims. Record skipped prerequisites as not assessed, not PASS. Do not add a hardware requirement to standard CI or replace original evidence with a new attempt.
