# Evidence-based BDH maintenance

Read only for explicitly requested BDH optimization. The [P2 reconciliation](../../../../docs/development/BDH_P2_KNOWLEDGE_RECONCILIATION.md) records candidate disposition; original histories remain immutable.

Distinguish incorrect/missing knowledge, tool friction, evidence/continuity gaps, product defects and actual client limitations. Reuse original PR/CI/receipt evidence and deduplicate repeated descriptions of the same event. Keep adverse and uncertain outcomes. An isolated incident is not a universal rule or a reason to impose daily learning records.

Select a bounded useful change within actual owner authority. Prefer fixing a skill/reference or existing tool to adding another runtime, scheduler, MCP endpoint or state store. Preserve original assets and protected guidance. Scope review is a diff diagnostic, not permission.

Compare equivalent verified outcomes first, then calls (including nested calls), output bytes, time, interventions, rework and tokens where observable. Include setup/evidence costs and negative cases. Helper correctness is not independent Agent usefulness. Reopen or leave dormant when evidence is worse or incomparable; no automatic episode creation.

L012/L014 have implementation drift; preserve hashes and review current destinations rather than relabeling old evidence. L013 nonempty-test invariant stays implemented; L015 stays an explicit candidate. L014's two REOPENs remain intact. No historical candidate is an active assignment.

## Selective capture and retrieval

Keep useful observations in the appropriate existing PR, issue, handoff or authorized local/client record. When already writing one, an optional short marker such as `BDH feedback: skill.task-resume` makes material friction or benefit discoverable. Use the active asset ID where known; include the original event reference, source revision when known, outcome and limitation in the same note. Ordinary prose and existing receipts remain valid. Skip routine successes without material information; no per-use report, extra call, separate commit, background collector or required format. Never copy private conversation or raw logs into a shared note. Affected asset does not imply it was used or caused the problem.

During explicit optimization, start with known current observations and direct evidence references. If their value is insufficient or the owner asks for broader review, selectively consult relevant prior PRs, failures/rework, user corrections, current skill/tool interactions and external practices when relevant. Use the available client's repository/comment search (for example a PR search scoped to this repository with `in:comments "BDH feedback" "skill.task-resume"`), local search or original links. Search hits are leads: verify original evidence and current asset relevance. Indexing, permissions, old untagged records and client coverage can be incomplete; direct known references take precedence. Do not scan every conversation, PR or asset. Broaden only for a specific unresolved question or a materially better candidate.

### Counts on demand

For selected evidence, group by affected asset and category, and deduplicate by the original incident or invocation identity, not the number of comments, reproductions or reports. Multiple outcomes may describe one incident; do not add category counts as if independent. Keep observed use, friction, benefit and correction separate; only count actual observed uses, never retrievals, recommendations or mentions as executions. If an existing tool or authorized client already provides invocation counts, preserve its scope and denominator. No additional instrumentation is assumed. Unbound or ambiguous observations remain qualitative; do not invent identities.

Report the selected scope and distinct observed counts (or unknown), not global frequency or success rate unless coverage and denominator are actually available. Missing search results do not establish zero incidents. Consider impact, severity, freshness, confidence and expected net benefit alongside recurrence; a serious single incident may outweigh frequent minor issues. Stop collecting when further evidence is unlikely to change the decision. Count from the existing selected records directly; use the projection below only when it reduces real effort.

## Selected evidence projection

The existing helper is for explicitly selected structured reports; it is neither a collector nor an asset-usage counter. Product defects and platform/client constraints stay in their proper issue/contract context, not automatic BDH changes.

If existing structured results are large or duplicated, optionally project up to eight selected local JSON reports:

```sh
python3 dev/bwdev --json signal --input doctor SOURCE_SHA OBSERVATION_REF /tmp/doctor.json
python3 dev/bwdev --json signal --input ci SOURCE_SHA ORIGINAL_RUN_ID /tmp/ci-report.json
```

Repeat --input to compare selected reports. Each input has kind, exact source SHA, non-secret evidence reference and explicit regular JSON file (512 KiB max). Kinds: doctor, context, verification (original local record), ci (exact ci_run_report output, selected run ID), operation (original operation_get output, exact operation ID), note (explicit three-field classification of an existing PR/handoff observation). For a note, supply domain BDH/PRODUCT/PLATFORM/ENVIRONMENT/CLIENT/UNCLASSIFIED, outcome HELPED/MISLED/RECURRED/UNCERTAIN/CORRECTED, and code from the helper's NOTE_CODES. Do not copy raw logs, arbitrary messages, credentials or payloads into a note. User corrections and qualitative claims remain caller-associated, not verified facts. The referenced original must remain available in the existing authorized context.

The projection includes only selected fields, expected source, original reference, raw input SHA-256 and binding label. It does not verify authenticity, freshness or current acceptance. Context and native receipts have no embedded source SHA; their source is explicitly caller-associated. Missing supplied counters and transfer snapshot/release flags remain null rather than zero or false; a false snapshot match is retained. Supplied counters are only for the recorded reads, never all-run traffic. Different normalized observations of the same identity remain visible and return REVIEW_REQUIRED; they may be legitimate successive observations, not proof of corruption. Identical projections collapse while retaining input digests, not a semantic claim that two raw reports are identical. No network, replay, history scan, writes, automatic collection or promotion. Review the output before sharing; caller-supplied references must be non-secret. If no structured report exists, normal PR prose is sufficient.

P7 does not require a second read to produce feedback. Prefer the existing result, including known failure/uncertainty, and use the smaller projection only when it removes real friction. For measured evidence preserve the comparator, count scope and actual outcome. Neither a local projection nor a correction note grants authority to modify a protected file, rerun, merge or release.
