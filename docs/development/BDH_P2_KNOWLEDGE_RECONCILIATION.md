# BDH P2 — knowledge reconciliation and retention

Status: implementation prepared; local verification pending. Original v1: e17381e4b21fde0116210bcb7b6bd02aa575de82. Incoming P1 head e0a18f88b8bfe0cd69ecaca94a7e1e6b349cd143. The [340-entry disposition map](BDH_P2_ASSET_DISPOSITION.json) identifies original blob, retained path, disposition and practical destination for each P0 census entry. This is a scoped capability review, not semantic recertification of all product-specific historical assertions. Current contracts, product code and CI fixtures remain read-only authority.

## Reusable knowledge

| Topic | Current destination | Original evidence and decision |
| --- | --- | --- |
| Environment and prerequisites | [environment](../../.agents/skills/box-development/references/environment.md) | L001/L002/L006, H5 and P0 missing utility. Check actual prerequisites, reuse isolated checkout; no mandatory profile. |
| Source transfer integrity | [source transfer](../../.agents/skills/box-development/references/source-transfer.md) | L005/L014, current native transfer contract, exact receipts, bytes and modes. Legacy planner explicit only. |
| Test/evidence correctness | [evidence](../../.agents/skills/verification/references/evidence.md) | L002/L003/L010/L011/L013/L015; nonempty runner, source identity, original assertions and optional candidate tools. |
| CI and operation observation | [CI recovery](../../.agents/skills/verification/references/ci-recovery.md) | L007/L012, CI/polling checkpoints; current CI tools, bounded original reads, no guessed quota. |
| Continuation and handoff | [continuity](../../.agents/skills/task-resume/references/continuity.md) | L008/L009, early checkpoint, phase and finish history; Git/PR/receipt first, ledger explicit. |
| Feedback/evolution | [evidence-based maintenance](../../.agents/skills/bdh-optimize/references/evidence-and-candidates.md) | L012–L015, two REOPENs and agent-agnostic improvement research; evidence over mandatory cycle. |

Six on-demand references under four canonical skills. Daily entries remain concise. No duplicate client procedures, new executor, learning writes, or new runtime loop.

## Learning candidates and episodes

The Box probe read all 57 learning revisions (5 L012, 2 L013, 48 L014, 2 L015) and 34 episode revisions (two 17-revision histories), emitting distinct observation deltas, final attachments and episode task states. P0 audit found L012 and L014 IMPLEMENTATION_CHANGED_OR_MISSING. Preserve those findings; do not rewrite historical attachment hashes to force a pass.

| Candidate | Extracted invariant / corrected interpretation | Disposition |
| --- | --- | --- |
| L012 rev 1–5 | Exact head and original run association, cancellation vs failure, separate native proof. Two helped observations; stale attachment. | Knowledge absorbed; current CI tools evaluated in P4. |
| L013 rev 1–2 | Nonempty discovery across versions; actual exit, existing check_runner and zero-test regression. | Implemented invariant retained; no new wrapper. |
| L014 rev 1–48 | Exact request/receipt association, exclusive paths, bounded transfer, byte and mode integrity, interrupted intent, no replay, independent benefit. 36 observations: 27 helped, 2 misled, 1 recurred, 6 uncertain. | Remains unpromoted; explicit only. P3 compares Git and native transfer with old planner. |
| L015 rev 1–2 | Exact staged/tree identity, bounded framed reads and original results. One recurred observation; reduced output in selected historical deliveries is not whole-task savings. | Existing helper/tests retained; use only if actual need. |

L014 rev20 and rev31 record counterexamples to pre-dispatch readiness and unrelated receipt association. Later corrections and technical reviews did not establish utility. Rev26 and rev37 retain independent REOPEN decisions, not benefit-confirmed. Historical lanes A/B/C reported 73/250/81 MCP calls; C did not execute the candidate, and comparison was nonblind/incomparable. Do not turn them into a percentage benefit. Native box_file_transfer now supports copy and resumable begin/chunk/commit in current source contracts; actual installed discovery/authority governs. Old RC14 limits and custom planner assumptions are not current defaults.

L001–L011 and the November 26–28 inbox cycles additionally identify missing prerequisites, clean fixtures, dirty/staged evidence, exact mode, bounded observation, phase identity and premature termination. Reuse existing tools and original receipts. A client call ceiling is not an inferred product limit. Historical product conversion/retirement files and old authorizations remain evidence, not an active queue.

## P2-R1 retention correction

P1 archived original CLI/context/verification code but changed dev/INDEX.md and dev/README.md without separate original copies. Restore exact v1 blobs under dev/legacy/p2/ as inert text snapshots, with original relative links retained as text. All other baseline assets remain at original paths or dev/legacy/p1/. No original skill body, learning revision, episode, critical guidance or product/CI file is edited. Retain current old protocol implementations and tests, not default invocation.

## Evidence and remaining limits

Original read-only probes in retained L0 checkout /tmp/bdh-pr244-p1-zdx4e0r4/repo: 03a01e009984e0f7c315e02fe9c494df (asset/inbox scan), 548d5b947f40b6e221e57d0408863c9b (learning/episode review), both guest exit zero. The per-file disposition map classifies historical product-specific assertions as evidence, not revalidated or rewritten policies. P9 extends the map if indirect references are found.

Next P3: evaluate native transfer and ordinary Git in matched feasible tasks before modifying any old planner. P4: use current CI and nonempty evidence. P5: real handoff and dependency work. P6–P8: no entire-history loading in ordinary discovery; preserve evidence and explicit maintenance. Independent live-client activation and Agent utility remain unverified.
