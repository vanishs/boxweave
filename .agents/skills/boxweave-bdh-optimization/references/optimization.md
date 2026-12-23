# Evidence-driven BDH optimization

Apply the canonical Skill's activation and scope. This optional reference helps choose and check a change; the Agent's normal solve loop executes it. Client discovery and intent are separate: a manual locator or retrieved request is not authorization. If the client lacks discovery, open the canonical Skill directly.

## Select a useful change or no change

Use the current source and relevant original evidence (a PR, CI run/attempt, Operation, regression, reproducible friction, or explicit correction). The optional signal tool only projects already selected reports; no requirement to use it. Check whether existing tools or corrected guidance already resolve the issue. Consider repeated effort, correctness, expected benefit and implementation/review cost, not an arbitrary observation count or numeric threshold.

| Finding | Reasonable disposition |
| --- | --- |
| Reproducible missing or misleading active knowledge | Correct the narrow relevant skill/reference; check task-relevant behavior and links. |
| Existing native or development tool already solves the problem | Prefer it; leave duplicate historical helper dormant. |
| An Agent missed an existing helper | Replay the original query. Fix the index, bilingual route or narrow guidance and check neighboring tasks still find their own destinations. |
| Repeated manual work has no suitable helper | Build a focused standalone helper with a stable input and observable output. Reuse the original case and a counterexample before adding it to discovery. |
| Real helper regression or recurring avoidable overhead | Fix the current helper and add relevant regression; compare the same useful outcome before and after. |
| Product defect, actual refusal, missing environment capability, or client limitation | Use the appropriate product/issue/installation/client route; don't change BDH to circumvent it. |
| Uncertain, unrepeatable or uneconomical candidate | Preserve evidence, defer or make no change. Revisit only if material new evidence arrives. |

A caller note, projected result, historical successful test or matching hash alone does not establish benefit. Separate observed correctness, current applicability, comparative cost and independent review; unknown measurements remain unknown.

## From a session to a reusable improvement

Trace the original goal through the actual steps. For example, a repeated check-counting task may need a saved-page reader; a missed reader needs a better route, not another parser. Compare both on the same head and pages. Verify that partial data and mismatched heads cannot report success. Report eliminated manual steps separately from any unmeasured time or token savings.

Look up [current assets](../../../../dev/INDEX.md) and `python3 dev/bwdev --json bob catalog` before adding an entry. Keep procedure in a canonical Skill or reference, not its client locator. For a new BOB helper, document required files, target identity, effects and verification in [lab tools](../../../../docs/development/LAB_TOOLS.md). Keep independent tools directly usable. Check affected discovery with `context --query`, including a near miss. Confirm the actual output or outcome as well as discovery; a better rank alone does not prove an Agent completed the task.

## Bounded scope review

Use the actual starting SHA and a small independently chosen file list from the current request. The existing scope diagnostic can review both before and after an edit:

```sh
python3 dev/bwdev --json scope --base START_SHA --allow .agents/skills/boxweave-verification/SKILL.md
python3 dev/bwdev --json scope --base START_SHA --allow .agents/skills/boxweave-verification/SKILL.md --expect-head TESTED_SHA --require-clean
```

Repeat --allow for each intended active file. The second example is for a clean, committed delivery candidate, not a prerequisite to local development. A stale or unknown base/head, outside-scope change, nonregular file, or dirty final candidate must be reconciled without overwriting retained work. Do not reset the original start or expand the file list simply to silence a finding. Use ordinary Git review for any separately authorized exception.

For BOB and independent development helpers the diagnostic also recognizes top-level `scripts/bob_*` and `scripts/dev_*` Python and shell tools, their Python tests, named catalog and CI readers (`mcp_catalog_diff`, `ci_run_report`, `ci_read_metrics`) and their tests, plus `LAB_TOOLS.md` and `CI_DEVELOPER_TOOLS.md` in `docs/development`. Each still needs an exact declared path, not a wildcard. This is not a general `scripts/` allowance. Review behavior separately: a matching filename does not permit changing an acceptance rule, running a mutating lab or altering CI policy.

The diagnostic sees committed history since the start (including later-reverted changes), staged, unstaged and untracked Git-visible changes. NO_VISIBLE_CHANGES means no changes observed in this scope review; it is not an independent no-effect or no-benefit verdict. SCOPE_MATCH is not PASS of tests, authorization, a lock, an ignored-file audit or a security boundary. Exact head and clean observations do not make it a concurrent snapshot. Preserve original bytes and run relevant checks separately. Routine maintenance excludes retired transfer/learning/evolution/episode/structured work modules as well as historical records, archived copies, key guidance, product source and CI policy. Existing explicit legacy commands and their original validators retain historical compatibility; they are not the new scope authority. Do not execute old candidate proposals as the current maintenance workflow.

## Verify and deliver

A normal change needs relevant actual checks (including negative cases where appropriate), exact source, preserved original evidence and a bounded review. Reuse existing verification and native/CI evidence at its true scope. If correcting a prior phase, document the correction and affected downstream checks in the existing PR. Keep useful independent work going during pending effects. If comparison is inconclusive, report local correctness and unresolved benefit separately. If no useful change exists, report that outcome and its reason; no empty commit, manufactured candidate, mandatory feedback or episode needed.

Examples from this modernization:
- P3 native transfer and warm Git already cover the observed input delivery; do not promote the old planner or recreate its journal on the strength of a historical success. Preserve both negative independent reviews.
- P4 historical head-association rejection is real evidence, not a current native test failure; do not weaken the guard to obtain green CI. P6 retrieval/Go diagnostics and P7 unknown-counter correction are examples of small active helper fixes with reproducible checks.
- P8 scope review itself can detect drift between a planned change and the actual candidate. A protected path or retired implementation must not be included in routine optimization. For a real compatibility defect with separate authorization, use the ordinary topic PR route and preserve existing history.

Outcome can be concise in the existing PR/handoff: actual request and source, selected evidence, disposition and reason, changed files or none, exact verified results, unresolved benefit/limitations and next useful action. No new mandatory record format or recurring optimization cycle. Never merge, publish or self-dispatch because a diagnostic or skill suggests it.

For an optimization on an existing PR with already observed prior results, choose relevant local checks from the current bounded delta. The optional `verify plan --since START_SHA` provides separate iteration hints while keeping the full PR classification. It does not automatically reuse acceptance or skip required checks; direct checks are sufficient when their scope is already known.
