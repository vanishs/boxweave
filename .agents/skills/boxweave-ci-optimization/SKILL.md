---
name: boxweave-ci-optimization
description: Analyze or improve BoxWeave CI/CD execution time, scheduling, repeated builds, evidence reuse, artifact transfers or API read cost while retaining acceptance. Not routine failed-job repair.
---

# Improve CI efficiency

Use when CI/CD performance or cost is the requested outcome. For an actual failed check, establish its original failure and correctness first; use verification guidance as relevant. An investigation alone does not authorize workflow edits, reruns or releases.

- Define the cost or latency to improve and the required acceptance that must remain equivalent. Bind the exact source/base, event, run, original jobs/attempts and applicable route. Reuse existing complete observations; start with a compact report rather than collecting every log.
- Separate elapsed window, dependency delay, completed runner execution, API observations, transfer bytes and actual build/test reuse. Compare like-for-like cohorts and identify the measured bottleneck or missing evidence before choosing a change. See [measurement](references/measurement.md).
- Choose the smallest justified improvement: eliminate duplicated work or reads, overlap independent preparation, reuse eligible exact inputs, or improve the actual expensive stage. Reuse the [existing implementation routes](references/changes.md); do not weaken acceptance, trust boundaries or native isolation for speed.
- Check the affected behavior, negative/fallback paths and unchanged required evidence. Compare observed outcomes and added costs; retain regressions and uncertainty. If no net benefit is established, defer or roll back the bounded change rather than force an adoption target.

No new gate, automatic CI dispatch, polling service or release authority. Optional existing-note tag: `skill.ci-optimization` + material evidence.


## Clean compatibility baseline

For PR #296 and later, distinguish the Schema 10 clean baseline from
pre-baseline release compatibility history. Preserve historical fixtures
and exact reproduction references; do not count them as PASS or repeat
old-version-only jobs. Preserve current refusal, lifecycle and release
gates. For subsequent supported release pairs, require both reviewed
upgrade and downgrade proof. See the baseline plan and compare actual
exact-head job durations, not configured timeouts.
