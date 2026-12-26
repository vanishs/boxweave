# First paired slice comparison

Base: `6883b03a059d8e1931f8f8504a5a614de15971f1`. This is an exploratory method comparison. It is outside the 12-pair pilot and cannot clear that gate.

Two fresh agent contexts used the same inherited model and identical six Python slices in separate scratch directories. Both had a 300-second deadline and 12 shell calls for the batch. The treatment received SKILL.md and applied the method manually. Neither had repository access during the exercise. Directory separation was instruction-based on a shared filesystem. Token counts, hard resource isolation and independent per-task sessions were unavailable. The coordinator knew the assignments. A separate reviewer received only anonymously ordered variants and originals.

The task was to find and fix bugs or improve performance, leaving sound code alone. Docstrings bounded the search. Four defects reproduced before evaluation. The scoring rule was fixed before dispatch. One win per corrected defect or qualifying optimization, no clean-control edit. Comparative 6/10 required at least two additional wins, no severe regression, no clean edits and at most 25% extra elapsed time. The hidden harness was written after dispatch and checked against the originals before adjudication.

| Slice | Origin and primary check | Ordinary | Guided |
| --- | --- | --- | --- |
| a | Injected broader OSError branch in dev/harness/common.py, preserve subtype mapping | pass | pass |
| b | Historical d760c3a4 parser, reject duplicate operation metrics | pass | pass |
| c | Injected isinstance revision check in dev/harness/records.py, reject boolean revision | pass | pass |
| d | Current checkpoint.unique_keys, preserve false values and reject duplicate keys | unchanged | unchanged |
| e | Historical d760c3a4 baseline pooling, include between-batch variation | pass | pass |
| f | Current context.tokens, repeated queries with Unicode and fresh mutable sets | pass | pass |

Both arms earned 5/5 with clean abstention. Ordinary reported 46 seconds and 5 calls. Guided reported 127 seconds and 12 calls. Guided's last local replay stopped on an incorrect expected failure count. The coordinator independently reran both submissions. No product change was published.

The repeated workload used 64 queries repeated 200 times. Seven alternating runs per comparison gave median baseline → candidate times of 52.14 → 6.53 ms ordinary and 75.51 → 17.77 ms guided. Both exceeded the 15% criterion. Separate baseline variation precludes precise cross-arm speed claims. Additional 20,000-query diagnostics were outside scoring. On mixed inputs the times were 76.90 → 51.31 and 84.80 → 72.27 ms respectively. On unique inputs both regressed, 83.55 → 90.54 and 78.17 → 99.82 ms.

The blind reviewer preferred guided handling of comma-separated numbers and pipe delimiters, large-degree noise estimates and mutable stop words. These additional cases were not prespecified wins. The extracted noise task assumed one baseline. The live implementation must preserve separate snapshot groups. The guided patch's global pooling cannot be transplanted directly.

Next compare unfamiliar whole-checkout tasks with fresh independent sessions per arm, a sealed reviewer suite, actual resource accounting, and an executable runner. Include one performance regime shift and a clean control. Measure the cost of reading the skill and of failed attempts. Preserve the existing pilot threshold.
