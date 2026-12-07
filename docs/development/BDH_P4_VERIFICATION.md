# BDH P4 — practical verification and current CI integration

Status: P4 implementation and local validation complete after P4-R2; hosted integration and independent Agent trials pending. Incoming source 50975e7653534dc807ab20adf6acc823109048a4, base e17381e4b21fde0116210bcb7b6bd02aa575de82. Existing CI and product policy are unchanged.

## Real original-run investigation

Initial exact-head census observed quality 47704826532 pending and native 47704826533 queued, not PASS. Initial attempt job census returned 2 of 2 each; running inventories are observations, not proof no more jobs will be scheduled. Historical branch census returned 25 runs: 14 cancelled, 6 nonterminal, 2 success, 3 failure. These are observations across different revisions, not a success-rate measure.

- Historical quality run 47701321341, source 2ff3eae1454cb6ea8811fc8fb4bd25a046626f93, attempt 1 job 146245803350: format and YAML passed; actual Reject newly introduced trailing whitespace step failed, exit 2, new blank line at EOF in BDH_P0_RESEARCH.md. Current whole-PR git diff --check, staged and unstaged checks pass on the incoming source. Add a targeted negative fixture and explicit layer-specific advice.
- Historical S2 run 47701870974, source 909294c149f20c1099369ddca09e07f3674ef2aa, attempt 1: complete 35-job connector census, 34 successful jobs and failed crosswalk job 146251635619. Both original crosswalk fixture suites passed (15 and 20 tests); actual verifier failed with producer PR association head mismatch, observed e0a18f88b8bfe0cd69ecaca94a7e1e6b349cd143. Do not classify this as a failed native assertion on the current head, or weaken the exact-source guard. The original failed crosswalk remains failed. The log contained one sanitized authenticated metadata attempt (12,812 response bytes, 204 ms), not a full-run total.
- Historical quality run 47702756466, source e0a18f88b8bfe0cd69ecaca94a7e1e6b349cd143, attempt 1: 17/17 returned job records, actual required quality and architecture builds successful, dependent final manifest successful; several conditional jobs skipped. This is historic source evidence, not current native acceptance.

Repeated phase publication while long native jobs are running creates superseded runs and association drift. Prefer coherent locally verified updates before pushing, combine report/plan changes when practical, and do not rerun obsolete heads. The observed 25-run census is not a basis for removing workflows: existing exact identity guards, required checks, distribution joins and distinct native assertions remain useful. Prior 41 registered/34 tracked inventory remains historical; current event/source/guard determines applicability. No CI classifier, gate, workflow enablement or release policy modified.

## Measured direct reporter and local planner

Reused L0 research Box, exact incoming checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo. Original operation 2a79769723b6eadc95ec4c0e4a18b0d7 reached terminal guest exit zero and both streams consumed. Individual commands all returned zero. Independent explicitly public diagnostic (not a credential fallback) for run 47701870974: 3 HTTP attempts, 164,782 response bytes, 1.883 s, 35 original executions, LIVE_HEAD_CHANGED, aggregate FAIL. Raw JSON 186,521 bytes; private snapshot mode 0600. Offline replay 0.113 s, identical run rows, summary 1,662 bytes, zero fresh API calls by design. These are one observed original and one replay, not a universal speedup or token estimate. Raw snapshot and summary remain in /tmp/bdh-pr244-p4-e_iui13q; no raw logs or credentials published. Job supplied-log counters were absent in the report and remained null; the separate crosswalk log metric above is not added to reporter capture traffic.

Whole-PR Git diff check 0.007 s, staged 0.003 s, unstaged 0.008 s. Exact ci_source_evidence.py plan 0.176 s LOCAL_PLAN_ONLY, full mixed PR and four static groups EXECUTE (no reviewed reuse eligible). ci_native_modes.py development list 0.043 s, 32 lanes; scoped-noquota describe 0.044 s PLAN_ONLY, non-root fresh Ubuntu 24.04 hosted VM with sudo, independent Incus, ext4 without quota/project. No native dispatch/build was performed. The existing source-only Box does not satisfy those prerequisites.

The prior bwdev verify plan 0.098 s recommends recovery-fixture merely because a skill reference contains recovery in its name. Narrow that suggestion to actual source/test paths, add optional direct current CI fixture routing, and expose direct committed/staged/unstaged whitespace commands. No duplicate reporter, CI launcher, new approval gate or required extra check. Preserve prior verification implementation in original P1 baseline archive and the current P3 snapshot. Existing explicit verify commands remain supported. New focused regression covers routing, conservative unknown base, nonempty runner registration, separate diff layers and historical EOF failure. P4-R1 corrects the current CI developer guide's old skill link and retains its exact original blob; no policy change.

## Next decision

Use the new verification references and existing CI helpers. P5 should distinguish actual original vs superseded CI head during handoff and continue independent ready work; P6 should prioritize exact relevant compact job/asset lookup rather than whole snapshots; P7 should retain bounded negative evidence and invocation-local counters; P8 should use evidence, not arbitrary workflow changes; P9 verifies archive and active links; P10 independent agent comparisons remain pending. P11 requires final exact-head applicable hosted checks.

## P4-R2 — immediate correction

First implementation 0c6153fde2e9622ac5a8c45dbf80910f513ca23c, original validation Operation a916a5e3ad251eec4046ea47821b547f: guest exit zero, both streams consumed, 176 BDH, 125 CI and 35 S2 regression tests passed. Local CI fixture run/inspect was bound to the exact clean head; historical offline replay retained the failed Job and LIVE_HEAD_CHANGED. However, the focused doc audit reported two missing candidate-helpers anchors from the rewritten verification skill. Restore the original heading, not duplicate skill bodies. Also add the direct ci_source_checks and ci_candidate_build test registrations and routing cases so the advisory plan does not omit their own fixture families. Revalidate before P4 signoff. The doc-audit command exit zero alone is not evidence of zero findings.

## Final P4 acceptance

Exact corrected source ada5d3bd387eddae2aec88ed63afef57b5c1f6e4. Original L0 Operation 2835c7b69d327edb4e5de4d86d907316 reached terminal guest exit zero, both streams consumed; individual commands and independent assertions passed. The final local plan has 14 available checks (four original, ten new optional fixture registrations), recommends scope/format/bwdev for this PR instead of the unrelated recovery fixture, and exposes the actual committed/staged/unstaged whitespace commands. First implementation's registered ci-report-fixture run and inspect returned local PASS and LOCAL_RECORD_MATCH; this evidence is bound to that original source, not a new proof at the corrected head. The corrected head reran the complete fixture families.

| Check | Result | Wall seconds |
| --- | --- | ---: |
| Exact whole-PR diff whitespace | PASS | 0.008 |
| BDH regression (includes seven new P4 cases) | 176/176 PASS | 39.853 |
| CI tooling regression | 125/125 PASS | 4.269 |
| S2 CI gate fixtures | 20/20 PASS | 0.171 |
| S2 witness map fixtures | 15/15 PASS | 0.227 |
| Deterministic Eval | 24/24 PASS | 1.034 |
| Doc audit tests | 5/5 PASS | 0.225 |
| Format | PASS, 2069 selected files | 2.350 |
| Focused document audit | 7 documents, zero findings | 0.172 |
| Baseline blob retention/protected diff | 340/340 PASS; protected paths unchanged | not separately measured |

334 baseline blobs remain at original paths, six exact original snapshots are retained under legacy; the additional intermediate verification snapshot is not counted as a baseline entry. Current CI developer guidance changed only its outdated skill link. P4-R1 (locator and retention) and P4-R2 (anchor and missing fixture routing) are complete. Hosted quality was queued, distribution scope pending, native build and S25 in progress on the tested corrected head when observed. Final integration remains pending. Local acceptance is not current native or release proof. No native dispatch, workflow modification or merge performed.
