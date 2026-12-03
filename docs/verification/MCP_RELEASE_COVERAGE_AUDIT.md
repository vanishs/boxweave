# MCP coverage and stable release gap audit

Updated 2026-12-02 Pacific, PR #215 P7.7-P7.9. This is a coverage and evidence ledger, not a publication decision. Use the exact installed build, scenario revision and current release candidate identity. The registered primary selectors are a reviewed, finite denominator, not the Cartesian product of all parameter values, input schemas, hosts or fault modes.

## Current portable plan

Generate a fresh plan from source:

```sh
python3 scripts/mcp_coverage.py
python3 scripts/mcp_acceptance.py --plan full
```

| Dimension | Planned / registered | Interpretation |
| --- | --- | --- |
| Public tools, any expected outcome | 37/37 (100%) | Historical RC21 representative Agent and Python PASS also exists; terminal cancellation was refusal-only in that baseline. |
| Primary selectors exercised | 107/117 (91.5%) | Includes expected negative paths; not 107 actual newly passed modes. |
| Primary selectors with required outcome planned | 106/117 (90.6%) | Supported positive modes require positive evidence, while explicitly unsupported replace/delete require safe negative evidence. Terminal cancellation refusal does not establish queued cancellation. |
| Selected parameter/behavior boundaries | 35/47 (74.5%) | Explicit, reviewed probes, not every parameter combination. |
| Portable workload | 19 cases, 273 steps, 579 assertions, 2 typed errors, 271 unique labels | The new full plan; P3/P4 historical installed reports retain their original 121/110 step denominators. |
| Specialist matrix | 22 indexed original native jobs, 102 witness requirements | Prior and exact intermediate source evidence separately identified in [P5 closeout](evidence/RC21_P5_CLOSEOUT.json). Do not add its count to the portable denominator. |

The [registry](../../tests/mcp/coverage-registry.json) enumerates the 37 tools, 117 primary selector partitions, unsupported negative-only modes and 47 selected named boundaries. The selector normalization deliberately groups default/legacy spellings, and does not claim all boolean flags, sizes, schemas, combinations, transports, or every possible error. Runtime batches write coverage-audit.json beside batch.json, verifying report/scenario digests, exact step identity, assertion results, original wait states and typed expected errors. Skips and missing reports never earn coverage. Positive and negative mode outcomes are separate. A report accounts for its supplied evidence, not its authenticity or the independent release verdict.

To recount an actual run with matching source and selected profile:

```sh
python3 scripts/mcp_coverage.py --batch-dir PATH_TO_RUN/suite/cases
```

Use --profile smoke or --profile affected with matching --case/--tag selectors when applicable. Do not mix source revisions or label recorded replay as real installed proof. Historical native counts are not copied into a new run report.

## P7 new witnesses and remaining mode gaps

P7 adds [four supplemental scenarios](../../tests/mcp/p7.json): inventory-readonly, artifact-staging-lifecycle, fixture-observations and snapshot-expiry. Fresh installed RC21 L1 Agent inventory executed the final 10 steps and all 28 assertions in 7.112 seconds; exact installed Project and four existing Boxes were unchanged. Staged Artifact begin/chunk/commit/read/delete and second begin/abort were independently verified using 3-byte synthetic data, exact receipts, full SHA-256 and post-cleanup absence; this proves staging/seal and readback, not that those bytes are a valid boot archive. Operation batch found/found/absent and Activity evidence were observed after deletion as direct Agent probes, not the exact final Python order. Existing test Box observation used only detail/metrics, standard directory metadata and a one-byte bounded console request; an independent 1 GiB test Volume was created, observed detached and native usage reported, then deleted and absence verified. No arbitrary guest data was retained. [Original evidence](evidence/RC21_P7_7_9_AUDIT.json).

| Remaining primary selector or expected outcome | Evidence disposition / required next witness |
| --- | --- |
| box_file_apply replace/delete | Fresh RC21 Agent schema rejection for both modes, identical full synthetic-file digest before/after; exact 07b69b4 installed raw HTTP S3 unsupported CAS denial plus independent fixed-ledger/native-absence marker. These are negative-contract witnesses, not supported positive mutation or portable typed NOT_ADMITTED coverage. |
| box_snapshot_apply update | Fresh RC21 Agent PASS: exact native update receipt and matching observed expiry, followed by snapshot and fixture deletion. New portable snapshot-expiry case encodes the same behavior with a generated future UTC date. |
| image_apply promote | Open pinned local-catalog alias/fingerprint -> independent owned image witness; a catalog with no aliases proves no populated promotion. |
| operation_recover reconcile | Exact 07b69b4 scoped job 144058436873 verified real MCP reconcile for Create/Delete original final-commit recovery and completed-pin no-native-replay. Specialized native evidence, not a portable invocation. |
| operation_recover project_repair_apply, discard_create_plan/apply | Exact 07b69b4 job 144058436405 verifies actual reviewed project repair apply, present/absent/interrupted Create review/apply, reconnect and revoked-Actor offline takeover. No repeat fault injection on a shared L1. |
| operation_recover gc_release_plan/apply | Historical C6 authenticated MCP positive apply (4fdbc2b) and exact e4bbd22 CLI/native GC witness; fresh matching RC21 MCP apply remains open. No inferred parity from CLI alone. |
| port_forward_create UDP | Exact 07b69b4 scoped job 144058436873 verified 314 UDP forward continuity packets and concurrent original UDP; retirement job 144058436774 verifies TCP/UDP continuity across the authorized loopback forward lifecycle. Physical external/LAN/public target proof remains distinct. |
| operation_cancel positive queued cancellation | Exact 07b69b4 job 144058436690 has fresh queued-undispatched cancel/no native effect marker and independent ledger checks. Portable terminal refusal remains distinct. |

The other selected boundary gaps (max artifact/range size, exact 64 KiB file and Exec argument limits, cursor/status combinations, ResourceLink wire, auth, crash, physical quota, reviewed recovery and external UDP) are visible in the machine report. P4 had 54/54 raw ResourceLink checks and P5 retained the stronger kernel, crash, authorization and reviewed-recovery witnesses. Historical witnesses are scoped to their actual revisions, environments and error semantics; some bounds still lack a selected portable case or exact final installed witness. There is no invented aggregate product coverage percentage.

## Stable release obligations (C01-C12)

The [mandatory consolidation ledger](../development/CONSOLIDATION_ACCEPTANCE.md) and [current acceptance map](ACCEPTANCE.md) remain authoritative. The historic 23-tool/schema-7 references describe earlier baselines, not the current 37-tool/schema-8 denominator. Keep original stronger witness IDs and exact release gating, including all 29 N2 release lanes, independent S2.5 and 72 S2 marker rows/23 producer receipts. No required check is removed or reduced to an advisory result.

| ID | Current bounded evidence / remaining requirement |
| --- | --- |
| C01 | Prior P7.1-P7.6 source 4b48b0d: all six workflows successful, including quality and dual-architecture candidate artifacts. New exact head and immutable reviewed stable build/assets not signed off. |
| C02 | Prior exact N2 lifecycle/native/restart/fault tests; verify final exact installed schema, original continuity and no foreign adoption. |
| C03 | RC21 representative 37/37 plus deeper files and current plan. Remaining selected mode/boundary gaps above, actual auth/SDK/OAuth and exact final native proof separate. |
| C04 | P3/P4 live directional IPv4/IPv6 and loopback forward; specialist networking. Target-specific public/LAN/UDP/reboot proof and open C04 disposition are not established by the portable suite. |
| C05 | P5 original native ACK/WAL/crash/overlap/recovery/retention evidence; do not replay UNKNOWN or replace native oracle. Final exact recovery/limits review and GC MCP gap remain. |
| C06 | Prior independent installed P1b/S25 and N2 fresh setup success; preserve installer/identity/refusal oracles and resolve documented H installation obligations at final target. |
| C07 | Prior N2 original retirement/offline/purge lanes successful; final exact native retirement and reviewed continuity required, no stale Legacy evidence substitution. |
| C08 | Prior CLI/MCP repair, original recovery, Doctor and typed diagnostic evidence; exact final operator leaf and root-local review coverage separate. |
| C09 | Prior independent nested controller and guest execution plus hosted real quota fixture; no hostile recursive isolation, physical reboot, real LAN/public IPv6 or current target qgroup attestation. #170 requires explicit final disposition or owner-approved bounded substitution. |
| C10 | Product runtime is unchanged in this test-only PR. Prior retained/retired code and workflow inventory evidence remains revision-bound; final independent source/retirement review required. |
| C11 | Prior 4b48b0d S2 and 32/32 PR N2 jobs successful; retain required 29 release lanes and original exact marker/candidate/signature checks; portable advisory smoke was independently FAIL (see below). |
| C12 | Exact final source/CI/evidence review, reconciled remaining release risks, trusted stable signatures and separate owner authorization remain open. |

Prior 4b48b0d CI: [quality](https://github.com/vanishs/boxweave/actions/runs/47047214250), [N2](https://github.com/vanishs/boxweave/actions/runs/47047214281), [S25](https://github.com/vanishs/boxweave/actions/runs/47047214323), [S2](https://github.com/vanishs/boxweave/actions/runs/47047214261), [S1](https://github.com/vanishs/boxweave/actions/runs/47047214305), [candidate](https://github.com/vanishs/boxweave/actions/runs/47047214229). All six completed success, N2 32/32 original job conclusions. The advisory profile failed despite the green job. Its exact downloaded [artifact](https://github.com/vanishs/boxweave/actions/runs/47047214281/artifacts/15691041945), job 144049862884, shows project-review-clean before PASS, review FAIL (MCPUnsafeMutation), remaining SKIP. This was a mixed-tool annotation classification bug, not an installed product repair failure. Only the four explicitly documented read-only Recovery modes now bypass the mixed-tool annotation's conservative classification; unknown modes and every mutation remain blocked unless the caller authorizes mutation. Original required gate tests were not changed.

## P7.9 one-command verification and efficiency

Final implementation 457f10ce091752b52733c160e0b1017b2956a57c passed 51/51 focused MCP tests (5.668 s) and 15/15 original S2 witness-map tests (0.164 s) on the owned development Box, original Exec 8858e050ac47ddbd2384313db520df88, guest exit 0. The new real local HTTP replay drives the actual public CLI subprocess, negotiates MCP, exercises the mixed read-only review twice, records 4/4 smoke steps and 21/21 assertions, verifies report accounting and no secret in outputs. This is synthetic HTTP evidence, not an actual installed CLI-issued credential. The hosted lane now invokes the same operator orchestration with its already-issued authorized fixture credential and preserves exact binary/source and independent empty native inventory checks. Its new artifact has a nested suite directory. Default hosted smoke remains advisory; full is opt-in. No additional live credential was created in this session.

The original-operation waiter now sends bounded wait_ms (at most 2000 and no more than the remaining declared wait budget), instead of repeatedly requesting instantaneous status. It retains original ID validation, UNKNOWN/timeout handling and bounded fallback polling. The regression observes actual replay wait budgets. CLI stage progress is explicit. No native full-batch speedup is claimed without a controlled installed comparison.

**Disposition:** P7.7 coverage accounting PASS; P7.8 expanded cases and release gap reconciliation delivered, but stable release gaps are not all closed; P7.9 implementation, focused/replay and selected real Agent evidence PASS, installed one-command full run with actual temporary CLI credential and final exact-head hosted artifact remain unverified. No full release signoff, publication or merge. Use [Python acceptance](MCP_PYTHON_ACCEPTANCE.md) on an authorized installed test controller for the remaining end-to-end run; review the original output and coverage-audit.json, then reconcile the independent stable requirements and owner decision.

## Follow-up — installed smoke and additional native gap evidence

The original hosted advisory failure is now resolved on exact source `07b69b49b6dc1e6b21dd05002cc6c0d914dfa2da`. [N2 run 47049762863](https://github.com/vanishs/boxweave/actions/runs/47049762863), job 144058436644, emitted MCP_PORTABLE_PROFILE=PASS and MCP_PORTABLE_EXIT=0. The downloaded [artifact 15691443427](https://github.com/vanishs/boxweave/actions/runs/47049762863/artifacts/15691443427) has actual installed source and binary identity, credential SUPPLIED_NOT_REVOKED, Project user-1002, owned/pending/directions 0, profile smoke, four passing steps, 21/21 assertions, five case tool calls, 1.082 s case wall and 1.672 s total operator wrapper wall. The hosted adapter used its original authorized test credential; do not claim auto-issued credential proof. This establishes the real installed shared operator orchestration for smoke, not full. All 32 original PR N2 jobs finished successfully. Exact source logs now prove raw unsupported conditional file refusal with fixed ledger/native absence, queued cancel, actual kernel quota, MCP reconcile, reviewed Project repair/discard and UDP continuity; fresh CLI GC recovery is not a substitute for fresh RC21 MCP GC apply. All observed markers and original L1 test receipts are in [follow-up evidence](evidence/RC21_P7_8_9_FOLLOWUP.json).

On L1 test1 RC21, a dedicated fixture `f1cc8c5f-521d-449d-8e93-0bda40d71a2f` was created and readied, with a synthetic 13-byte file. Connector schema rejected replace/delete before dispatch, the full file digest was unchanged, then the stopped fixture's exact snapshot expiry update and native readback succeeded (2026-12-05T06:00:00Z). Snapshot and Box delete originals succeeded and exact name listing was empty; Project returned to owned=4 and pending=0. No pre-existing Box changed. All three L1s and L0 report empty local image catalogs; no pinned catalog promotion is inferred. A new portable snapshot-expiry case uses a shared disposable fixture, generates a future whole-second UTC date in one-command input preparation, checks observed expiry, deletes only its snapshot, and restarts/readies the shared fixture. Offline regression on `bb8998c` original Exec `6f9efde3b46531537abfba6159b19c23` guest exit 0, 51/51 MCP tests (5.777 s), 15/15 original witness tests (0.159 s), workflow YAML parse and coverage plan 19 cases / 273 steps / 579 assertions. This is not yet the exact new installed full-run evidence.

The PR215 branch temporarily selects the existing optional full profile in the already-installed N2 advisory lane (repository variable still takes precedence). Other PRs keep smoke; original release and native gates are unchanged. Remove this one-time PR-number selector before merge and retain the full artifact's exact source association. The expected full result is not predeclared PASS. No new live credential was initialized; automatic LocalLease issuance/revocation must still be exercised by an authorized local operator in an appropriate disposable environment, without sharing a secret. Stable C04/H/physical/public and #170 explicit disposition remain independent. No stable release, merge, or blanket coverage claim.
