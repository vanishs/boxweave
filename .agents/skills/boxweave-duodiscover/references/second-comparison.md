# Two-session comparison on the offline harness

Baseline [3d1e7275](https://github.com/vanishs/boxweave/commit/3d1e7275b8e85776537713bc338ff4151c37ca47). See also the [first comparison](first-comparison.md). This exercise is separate from the formal pilot.

## Design

Two arms each received the same Python subset (dev/harness/common.py, checkpoint.py, records.py), a shared scope statement and identical ceilings of 12 shell calls and 240 seconds per session. The first session used a deliberately incorrect missing-review default. The second introduced an experimental summary module that ignored implicit pending rows and used linear list membership for each distinct ID. Each arm restarted with a fresh context and its own edited tree, tests and handoff. The agent chose its targets within this scope. The guided arm applied the skill manually. No live host, full repository search or executable round controller was used. Directory isolation was by instruction on a shared filesystem. There were no token counters. Timing and command counts are worker reports.

The scoring plan was fixed before dispatch. The coordinator wrote the hidden replay during the first sessions. Both arms had to preserve valid publication and revision conflicts. The comparative threshold was two additional points, no severe regression and at most 25% extra elapsed time. These six checks are correlated, not six independent trials.

## Results

| Hidden criterion | Ordinary | Guided |
| --- | --- | --- |
| Missing reviews remain visible in both readers | pass | pass |
| Checkpoint rejects nonfinite JSON including exponent overflow | pass | pass |
| Record reader rejects overflow and duplicate keys | pass | pass |
| Invalid first publication leaves room for a valid retry | pass | pass |
| Summary preserves first pending occurrence order without mutation | pass | pass |
| At least 2× faster on 6,000 distinct IDs, at most 25% slower on eight rows with two IDs | pass | pass |

Seven alternating timing blocks per workload. Large medians in milliseconds per call were 195.667 → 0.766 ordinary and 158.841 → 0.520 guided. Small medians in milliseconds per 50,000 calls were 33.564 → 38.110 ordinary and 35.741 → 38.335 guided. Use within-arm changes only. Baseline timing varied.

Ordinary spent 91 + 29 seconds and 10 + 6 calls. Guided spent 93 + 82 seconds and 10 + 8 calls. The guided second session reported checking 32,768 state combinations. Both solutions cleared the same hidden checks. The 55 extra seconds did not yield additional scored outcomes. Both arms received handoffs, so this design does not isolate the effect of memory.

## Product observations

The coordinator repeated the probes on the original three files without the injected change. The original pending reader passed. The checkpoint reader accepted nonfinite metadata, strict revision reading accepted numeric overflow, and an invalid initial publication raised ValueError after directory creation. Treat these as separate product leads for reproduction against the repository contract. The synthetic summary is not product code. No experimental product patches belong in the skill PR.

## Independent review

A reviewer received anonymous source trees without handoffs or arm labels. The reviewer preferred the ordinary variant for preserving a helper export and rejecting repeated field pairs and nested numeric keys. The guided variant handled a simulated exclusive-link collision leaving an empty directory more cleanly. These were additional probes outside the primary scoring rule. Neither arm demonstrated general superiority.

Stop expanding the method on this evidence. Prefer small discriminating checks for deterministic fixes and escalate when a new risk warrants it. Keep the optional workflow separate from any claim of better yield.
