# Evidence-based BDH maintenance

Read only for explicitly requested BDH optimization. The [P2 reconciliation](../../../../docs/development/BDH_P2_KNOWLEDGE_RECONCILIATION.md) records candidate dispositions; preserve original histories.

Distinguish knowledge, tool/discovery friction, continuity gaps, product defects and client/environment limitations. Prefer fixing or simplifying existing assets to new runtimes, schedulers, endpoints or stores. Preserve protected guidance; scope review is diagnostic, not authority. Compare equivalent verified outcomes, then calls (including nested calls), output bytes, time, interventions, rework and tokens where observable. Include setup, evidence and negative-case costs. Helper correctness is not independent Agent benefit; keep worse or incomparable outcomes and defer/reopen when appropriate.

L012/L014 have implementation drift; preserve hashes and review current destinations. L013 nonempty-test invariant stays implemented; L015 remains an explicit candidate. Preserve both L014 REOPENs. Historical candidates are evidence, not assignments.

## Selective capture and retrieval

Keep material helpful, misleading, failed or corrected observations in the appropriate existing PR, issue, handoff or authorized local/client record. When already writing a note, optionally include the stable affected asset ID (e.g. `skill.task-resume`), original event reference, known source revision, outcome and limitation. Ordinary prose, legacy markers and receipts remain valid; the stable evidence ID does not change with the client-facing Skill name. Skip routine successes without useful new information; no per-use report, extra call, separate commit, background collection or required format. Do not copy private conversations, credentials or raw logs. An affected asset need not have been used or caused the problem.

During explicit optimization, start with concrete observations and exact references. If useful, selectively seek relevant past tasks, failures/rework, user corrections, skill/tool interactions, asset defects and external practice. Prefer direct original comment/receipt reads when IDs are known. Otherwise use targeted repository/comment or local search (e.g. scoped PR search with `in:comments "skill.task-resume"`); narrow results before fetching whole discussions. Verify original evidence and current applicability. Search hits are leads; permissions, indexing and untagged records can limit coverage. Broaden only for a specific unresolved question or a materially better candidate, not to fill a source quota. Stop when further evidence is unlikely to change the decision.

### Counts on demand

Group selected evidence by affected asset/category; deduplicate by original incident or invocation, not mentions, retries, comments or multiple receipts. Keep conflicting observations visible and distinguish use, friction, benefit and correction; outcomes may overlap. Ambiguous identities remain qualitative. A read, recommendation or search hit is not a skill execution.

Reuse already authorized counters when available: availability, injection, activation, tool invocation and verified task outcome are different events. Codex `skill.injected`, Claude Code `claude_code.skill_activated` (names may be masked), and ADK/OTel traces are not interchangeable or proof of access here. Preserve client/version, source, time window, scope and coverage; join comparable populations only. Do not enable telemetry, collect private traces or guess masked identities. Report distinct observed counts, not global frequency or success rate without a matching denominator. Missing evidence is unknown, not zero.

Consider impact, severity, freshness, recurrence, confidence and total expected cost/benefit; a serious single incident may outweigh frequent minor issues. Check contrary and helpful no-change cases, since selected feedback is biased toward notable events. Check root cause and current asset before changing it. For guidance drift, compare the observed package/guidance revision, actual controller build and matching contract. A correct canonical skill with a stale external copy or client cache is a no-change case for canonical guidance; repair only an evidenced current defect or distribution mismatch. Product/interface defects require their own authorized scope. Reuse focused regression/evaluation for material repeatable problems, including wrong/unnecessary activation, no-change and contrary outcomes. Prefer no change or removing redundant active guidance when justified. No automatic episodes, promotion or new evaluation system.

## Selected evidence projection

Count directly from selected records; the existing helper only projects structured reports, not collection or usage statistics. Use it if it saves effort, not to read again just for feedback.

```sh
python3 dev/bwdev --json signal --input doctor SOURCE_SHA OBSERVATION_REF /tmp/doctor.json
python3 dev/bwdev --json signal --input ci SOURCE_SHA ORIGINAL_RUN_ID /tmp/ci-report.json
```

Repeat `--input` for up to eight explicit regular JSON files (512 KiB max each), with kind, exact source SHA and non-secret original reference. Kinds: doctor, context, verification (original local record), ci (exact ci_run_report output and selected run ID), operation (original operation_get output and exact ID), note (three controlled fields of an existing observation). Note fields: domain BDH/PRODUCT/PLATFORM/ENVIRONMENT/CLIENT/UNCLASSIFIED, outcome HELPED/MISLED/RECURRED/UNCERTAIN/CORRECTED, and code from NOTE_CODES. Never include arbitrary messages, payloads, raw logs or credentials. Original evidence must remain available in the authorized context.

Output is selected fields, expected source, original reference, raw input SHA-256 and binding label, not proof of authenticity, freshness or current acceptance. Context/native receipts lack embedded source SHA; source and qualitative notes are caller-associated. Missing counters and transfer snapshot/release flags stay null; false snapshot matches stay false. Counters cover recorded reads only, not all-run traffic. Different normalized observations of one identity remain visible as REVIEW_REQUIRED; they may be successive states, not corruption. Identical projections collapse with input digests retained, not semantic equivalence of raw reports. No network, replay, history scan, write, automatic collection or promotion. Review before sharing. Preserve comparator, count scope and actual outcome; ordinary PR prose suffices without a report. A projection or note grants no permission to modify protected files, rerun, merge or release.
