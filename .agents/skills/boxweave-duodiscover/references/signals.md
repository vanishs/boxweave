# D6 · Turn user observations into testable leads

[Dimension register](improvement.md) · [Aggregate schema and ranking](round-details.md#rank-real-symptoms-without-collecting-traces)

Use when user friction is visible in authorized reports, CI or local aggregates. Separate symptoms observed on a specific revision from hypotheses carried over from another deployment. Inventory does not fetch issues, inspect hosted CI or collect traces.

## Establish the observation

1. Identify the affected operation, expected result, actual result, deployment revision and a bounded exposure window. For an issue without a denominator, preserve the report as qualitative evidence. Never invent counts or substitute the current SHA for the observed revision.
2. Remove arguments, credentials, private host details and raw payloads. For a comparable cohort aggregate affected and total counts per tracked source, tool and event. Deduplicate retries of the same request consistently with the chosen unit. Keep the provenance and time window separately. Only supply fields accepted by the schema.
3. Use the optional local `--signals FILE` argument with inventory. Invalid input stops before source tests or a new inventory receipt. Correct the source or explicitly proceed without numeric evidence and disclose the gap. A historical failure remains a lead to reproduce. A missing signal says nothing about safety.
4. Compare the shortlist against the full queue. Trace the affected tool to a caller and a second reader. Check whether the observed error is an expected refusal. Compare a valid request and the original failing boundary. A frequent retry can indicate a documentation or caller problem even when controller behavior is correct.

## Challenge promotion

With a fixed inspection allowance compare the same checkout with and without authorized counts. Include a rare wrong result, a common retry, an ambiguous small denominator and an expected refusal. Vary row order and check both the promoted and displaced source. Reject stale SHA, duplicate keys, duplicate observations, invalid counts and untracked paths. Preserve an earlier failure receipt on rejection.

Measure distinct user-impacting causes actually reproduced in the inspection budget, displacement of stronger leads and cost of preparing and interpreting signals. A higher rank is only evidence of exposure. Stop after one decisive contrast or when provenance cannot support a stronger claim. Keep private material out of Git.

## Handoff

Send [D1](discovery.md) the revision, affected user outcome, observation unit, counts or uncertainty, reproduction and expected refusal. Send [D2](exploration.md) the displaced alternative and [D3](memory.md) the condition that would make a stale report actionable.
