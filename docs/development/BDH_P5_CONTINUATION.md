# BDH P5 — practical task continuation

Status: P5 implementation and repository-local validation complete; hosted integration and independent Agent trials pending. Incoming PR head 8901c24873dcb420a8836736bb3dfaf1e03a2b28, base e17381e4b21fde0116210bcb7b6bd02aa575de82. Reused original L0 Box d5a72ae4-7654-426b-a4de-edb5728ce788, controller RC21. No new Box, mandatory task store, dispatcher, learning cycle or product/CI policy change.

## Actual handoff from existing evidence

Initial exact PR read found current head 8901c24873dcb420a8836736bb3dfaf1e03a2b28, quality run 47705793507 and S2 run 47705793429, both attempt 1 pending. Recovered the prior P4-R2 original by work_ref and exact Box: 2835c7b69d327edb4e5de4d86d907316. A supported single batch read of three known originals returned FOUND for that source test (guest exit 0), P3 transfer 55fe59b75d8679de3230c24851fc76b6 (COMMITTED, prefix 79657, stage released), and copy 7aeddfb72c1c79b1e315f4e9d2b9ffef (SUCCEEDED). These are past-source observations; no new native effects or current-head acceptance inferred. One batch call rather than three separate observations for these known IDs; no elapsed/token claim.

Controlled producer original 8b191dcf0baabcae0ee1413114a1ee9e, tracking 866bede5fb26c1e66e5caaa130e6bcf5, work_ref PR244/P5/handoff, created isolated retained work /tmp/bdh-pr244-p5-lh2xvy19/retained-work.txt and observed actual incoming checkout. Initial read VERIFYING, rediscovered with exact work_ref/Box via operation_list. Subsequent batch read found original terminal with guest exit 0 and independent source observation 00060098dfe84d898e82902c744cf1f2 (guest exit 0, clean exact incoming HEAD). The latter was admitted after the producer completed; no concurrent native execution claim. Producer and consumer labels distinguish controlled call roles, not independent model agents or separate authentication.

Read original both streams, limit 1024: stdout next_offset 1024, ended false; stderr next_offset 27, ended true. Both available, not truncated. Continued only stdout from raw offset 1024 with original ID, obtained next_offset 7781, ended true, available, no truncation and exit zero; original final marker observed. UTF-8 Chinese characters mean character offsets are not byte offsets. No producer rerun; a terminal receipt alone did not prove output consumed. Retained fixture hash bad46922ccd476fba8e7451c31d29ed324da504a68a29814cac35f8f1e6dcdbb.

Additional original 43a2f38f25631e5a03554485d3af74b1 observed active. A logically independent read-only guest Exec was refused RESOURCE_BUSY, admission NOT_ADMITTED, original VERIFYING; no new Operation admitted. Respected refusal; instead read GitHub PR identity while original still VERIFYING. Actual resource admission matters, not just DAG independence. This is a controlled cross-call recovery, not crash recovery, a lost acknowledgement, or a real independent Agent trial.

## Changes and rationale

Current checkpoint check lacked an independently expected work_ref/repository check. Add optional flags to reject wrong task/repository before returning the old next_safe_action. Preserve existing CLI and record schema; matching identities are not native/CI proof. Retain exact original checkpoint.py, existing task DAG, workflow and tests. No duplicate task executor. Canonical task-resume now describes minimal handoff, actual resource refusal, exact original output paging and changed CI identity. Toolbox link corrected to canonical reference. Seven new regression cases cover identity mismatch, caller claim, dirty retained work, conflicting output claims, independent ready work and CLI refusal. Historical original files remain in existing archives.

Next: P6 compact discovery; P7 feedback only from actual observations; P8 explicit maintenance; P9 retained blobs and compatibility; P10 independent client trials; P11 exact-head integration.

## Final local acceptance

Exact tested source e87459d298b1673f629e99c54fef5a2c824c5a53. Original concurrent fixture 43a2f38f25631e5a03554485d3af74b1 subsequently reached SUCCEEDED, guest exit zero, stdout 36 bytes and stderr 0 bytes, both consumed. The refused independent Exec was not replayed; the retained file was checked by the later authorized validation operation. All required fixture outputs are consumed. No unresolved native effect from P5's probes.

Original validation Operation 98d03b03bc55e6b26e8b317ba3ec3ebe: terminal guest exit zero and both streams consumed; independent retained work SHA-256, original blob retention and protected-path checks passed. Individual checks:

| Check | Result | Seconds |
| --- | --- | ---: |
| New continuation regression | 7/7 PASS | 0.327 |
| Full BDH regression (includes those seven) | 183/183 PASS | 40.457 |
| Deterministic Eval | 24/24 PASS | 1.032 |
| Doc audit tests | 5/5 PASS | 0.228 |
| Focused doc audit | 4 documents, zero findings | 0.171 |
| Format | PASS, 2073 tracked files | 2.321 |
| Whole-PR whitespace | PASS | 0.008 |
| Retained baseline blobs | 340/340 PASS | not separately measured |
| Retained fixture content | SHA-256 matches | not separately measured |

333 baseline blobs remain at original paths and seven exact original snapshots are archived. Original checkpoint implementation now in dev/legacy/p5/checkpoint.py. New expected identity flags are optional and read-only, preserve historical record format and do not grant authority. The controlled fixture roles used the same authorized client, not independent agents. No crash recovery or end-to-end agent utility claim. Observed hosted checks on the tested implementation head: n2-mapped / installed-lifecycle (scoped-s2-native) pending; n2-mapped / installed-lifecycle (scoped-delete-ack) pending; n2-mapped / installed-lifecycle (scoped-create-ack) pending; n2-mapped / installed-lifecycle (scoped-stop-ack) pending; n2-mapped / installed-lifecycle (scoped-create-wal-before) pending; n2-mapped / installed-lifecycle (scoped-delete-wal-before) pending; n2-mapped / installed-lifecycle (scoped-exec-wal-before) pending; n2-mapped / installed-lifecycle (scoped-exec-wal-after) pending; n2-mapped / installed-lifecycle (scoped-delete-wal-after) pending; n2-mapped / installed-lifecycle (scoped-create-wal-after) pending; n2-mapped / installed-lifecycle (scoped-auth-races) pending; n2-mapped / installed-lifecycle (scoped-malformed-exec) pending; n2-mapped / installed-lifecycle (scoped) pending; n2-mapped / installed-lifecycle (scoped-overlap) pending; n2-mapped / installed-lifecycle (scoped-physical-quota) pending; n2-mapped / installed-lifecycle (scoped-altpool) pending; n2-mapped / installed-lifecycle (scoped-sdk-compat) pending; n2-mapped / installed-lifecycle (scoped-exec-crash) pending; n2-mapped / installed-lifecycle (scoped-exec-retention) pending; n2-mapped / installed-lifecycle (scoped-update-ack-wal-after) pending; n2-mapped / installed-lifecycle (scoped-update-transport) queued; n2-mapped / installed-lifecycle (scoped-update-ack-wal-before) pending; n2-independent / installed-lifecycle (scoped-update-ack-receipt) pending; n2-independent / installed-lifecycle (scoped-noquota) pending; n2-independent / installed-lifecycle (scoped-pr211-automatic) pending; n2-independent / installed-lifecycle (scoped-pr211-mcp) pending; n2-independent / installed-lifecycle (scoped-update-ack) pending; n2-independent / installed-lifecycle (scoped-offline-original) pending; n2-independent / installed-lifecycle (scoped-pr211-local) pending; n2-independent / installed-lifecycle (scoped-offline-empty) pending. Final head still requires applicable hosted integration. P5 local acceptance complete; P6 next.
