---
name: verification
description: Diagnose a failing test or GitHub Actions CI job, select relevant source or native checks, or verify a BoxWeave development result.
---

# Verification and CI recovery

Bind the task to the actual repository, PR/base/head, candidate or merge-result source and original run/job/attempt. Decide which assertion needs proof before running another check. Source, hosted, installed-native and release evidence remain distinct; missing, skipped, pending or stale required proof is not PASS.

- For failure navigation, first inspect the original job and failed step. Use the [CI recovery reference](references/ci-recovery.md) for the current exact-run reporter, private snapshots, partial reruns and read limits. Prefer an authorized direct connector for a small known job; reuse the original snapshot for repeated analysis.
- For local checks, use [test and evidence selection](references/evidence.md), the [quality gates](../../../docs/process/QUALITY_GATES.md) and existing Make or Python commands. Check the whole PR diff for whitespace before publishing, not only the last commit. Optional `bwdev verify plan` recommends existing focused fixtures; it is advisory.
- For native work, use [CI lanes and reuse](references/native-lanes.md) and the current acceptance contract. Do not turn a local candidate or one-lane result into full PR/native/release proof.
- Record exact original evidence and actual inner test results, continue independent work during waits, and avoid redundant intermediate CI-triggering updates when useful local checks can be batched before delivery. If already documenting material BDH friction or benefit, optionally add `BDH feedback: skill.verification` to that note with the original evidence; no separate report.

## Candidate helpers

The original Go failure index and staged batch helpers remain available for explicit use where useful; their output is navigation/delivery evidence, not acceptance. The previous skill body is retained for historical compatibility.
