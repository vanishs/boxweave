# BDH P7 — lightweight feedback from existing evidence

Status: P7 implementation and repository-local validation complete after P7-R1; hosted integration and independent Agent trials pending. Incoming head d9f94957b8784113cb86965cd48e49e23b6c7215. Final tested implementation 2a6712e19931e9dda7dc98682d970ad6c11bb6eb.

## Design and actual integration

The legacy feedback/learning modules bind immutable observations to assets, attempts and evidence, preserve negative outcomes and reconcile duplicate associations. Their full audit also depends on historical candidates and structured task boundaries. Retain those implementations, original histories and compatibility tests; do not import them into the daily skill path.

Three canonical daily references now explain where material feedback is useful: source-transfer (actual route, prerequisites, counts and complete evidence), ci-recovery (actual failure, original attempt/association and measured reads), continuity (resource refusal, original identities and output cursors). Preserve a short finding in the existing PR or handoff only if it is useful. No daily record, new inbox, scheduler, daemon, background collection or required tool call. The existing maintenance reference explains optional selected evidence projection and the limitations of caller claims. The registry entry is Explicit, not a normal recommendation.

New optional bwdev signal projects explicitly selected local JSON files; six input kinds: doctor, context, verification, ci, operation and a controlled note. One to eight files, 512 KiB maximum each; exact supplied source and bounded non-secret reference; original CI run or Operation identity checked. For doctor/verification/CI, compare reported source; context, native receipts and notes remain CALLER_ASSOCIATED rather than source-verified. No raw logs, paths, commands, arbitrary messages or credentials are extracted; references must be non-secret and output must be reviewed before sharing. No writes, network, replay, learning scan, automatic promotion or implied permission. Identical selected facts collapse with distinct input digests retained; different projections of one identity remain visible and return REVIEW_REQUIRED (they can be successive observations). This is a local projection of selected caller reports, not evidence authenticity or acceptance verification.

Notes have three controlled classification fields. The actual resource-contention note references P5's witnessed refusal and correction to continuation guidance. PRODUCT labels the restriction's domain, CORRECTED labels the advice, not a fixed product defect. No further product change is implied. Explicit user correction is a separate classification; never copy private conversation contents into repository records. Original CLI snapshot preserved under dev/legacy/p7/; v1 CLI already retained in P1. Original feedback.py, learning.py and all original learning records are unchanged.

## Executed evidence and measurements

Reused owned L0 research Box d5a72ae4-7654-426b-a4de-edb5728ce788 and isolated checkout. Initial validation Operation 22c18ff196d446ed3481a02d938a594b on 3a1ca8afcd6b876f4bf4d0c8ff5726473125a6c4, then corrected validation Operation 7ec4b93d37078ff0e270cd337ee8c5da on 2a6712e19931e9dda7dc98682d970ad6c11bb6eb. Both terminal guest exit zero, both output streams read to end. Original evidence files kept in isolated private temporary directory /tmp/bdh-pr244-p7-oo0e_kh7; the existing P4 registered check record and private snapshot were reused. No raw reports published to Git.

| Selected report or reference | Preserved observation |
| --- | --- |
| P3 transfer 55fe59b75d8679de3230c24851fc76b6 | COMMITTED, verified prefix/total 79657, chunk 32768, stage released and snapshot matched original. Does not establish live file bytes. |
| P4 CI run 47701870974 attempt 1 | Historical FAIL, LIVE_HEAD_CHANGED, 35 original executions, one failed. Supplied read counters unavailable (null); no all-run traffic claim. |
| P4 local registered fixture record | PASS, clean reported source binding, exit 0, 2479 output bytes; historical local evidence only. |
| P5 Operation 43a2f38f25631e5a03554485d3af74b1 | SUCCEEDED, guest exit 0; output metadata RECORDED_NOT_LIVE_VERIFIED, not output consumption. |
| P5 continuation report | Explicit resource-contention classification; retains actual NOT_ADMITTED witness in the referenced report. |
| P7 doctor, using P6 diagnostic | Go 1.22.2 below required 1.26.10, BLOCKED under explicit compatibility requirement. |
| P7 context, using P6 retrieval | Chinese CI query returns verification, ci-run-report and ci-native-inputs. |

Eight input selections including one exact repeated Doctor report, seven distinct projections. Original input hashes unchanged. Final selected unique input total 193555 bytes; projected stdout 4536 bytes (97.66% smaller), median of three local invocations 55.2 ms including process startup. First implementation 4280 bytes, 52.5 ms; P7-R1 intentionally retains additional evidence. No network request during projection; setup included original Operation reads, prior saved CI snapshot offline replay, and local report generation, not counted as projection time. This is selective summarization, not lossless compression, equivalent full-history audit, token savings, or end-to-end Agent speedup. Historical broad learning audit was 53544 bytes and serves a different purpose, so do not compare them as equivalent. Actual P3 call-count and P4 capture/replay metrics remain in original phase reports with their comparator limitations.

## P7-R1 correction and final acceptance

Review after first 200-test pass identified lost distinctions: transfer snapshot association and absent stage-release flag, missing supplied CI counters versus observed zero, and Doctor's observed worktree. Preserve those fields; unknown remains null or explicitly unrecognized, false remains false. Existing tests extended to cover missing/zero counters and false/missing flags. Final actual historical CI counters are null, and observed transfer snapshot and release true. The new tool's no-legacy-import/no-input-write test and all retained old tests pass.

| Check | Result |
| --- | --- |
| Full BDH regression (eight new P7 tests) | 200/200 PASS, 40.478 s |
| Deterministic Eval | 24/24 PASS |
| Doc audit unit tests | 5/5 PASS |
| Focused doc audit | 14 documents, zero findings |
| Format | PASS, 2082 selected tracked files |
| Whole-PR whitespace | PASS |
| Original baseline blob retention | 340/340 PASS |
| Protected guidance/product/CI and original learning code/records | unchanged |

Eight original baseline snapshots remain archived, 332 original blobs at their original paths. P7 adds an intermediate CLI snapshot without changing that baseline count. Hosted check observation on final tested implementation head returned four checks: two pending, one in progress, one queued. No final hosted/native/release signoff or independent Agent productivity claim.

Next P8: explicitly authorized optimization should consume the relevant existing finding or optional projection, not require a feedback file. Select small evidence-backed changes or no change, verify allowed scope and actual useful outcome, preserve originals and existing checks. No automatic execution, mandatory lifecycle or promotion of historical candidates.
