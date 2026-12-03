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
| Primary selectors exercised | 106/117 (90.6%) | Includes expected negative paths; not 106 actual newly passed modes. |
| Primary selectors with required outcome planned | 105/117 (89.7%) | Supported positive modes require positive evidence, while explicitly unsupported replace/delete require safe negative evidence. Terminal cancellation refusal does not establish queued cancellation. |
| Selected parameter/behavior boundaries | 34/46 (73.9%) | Explicit, reviewed probes, not every parameter combination. |
| Portable workload | 18 cases, 265 steps, 565 assertions, 2 typed errors, 263 unique labels | The new full plan; P3/P4 historical installed reports retain their original 121/110 step denominators. |
| Specialist matrix | 22 indexed original native jobs, 102 witness requirements | Prior and exact intermediate source evidence separately identified in [P5 closeout](evidence/RC21_P5_CLOSEOUT.json). Do not add its count to the portable denominator. |

The [registry](../../tests/mcp/coverage-registry.json) enumerates the 37 tools, 117 primary selector partitions, unsupported negative-only modes and 46 selected named boundaries. The selector normalization deliberately groups default/legacy spellings, and does not claim all boolean flags, sizes, schemas, combinations, transports, or every possible error. Runtime batches write coverage-audit.json beside batch.json, verifying report/scenario digests, exact step identity, assertion results, original wait states and typed expected errors. Skips and missing reports never earn coverage. Positive and negative mode outcomes are separate. A report accounts for its supplied evidence, not its authenticity or the independent release verdict.

To recount an actual run with matching source and selected profile:

```sh
python3 scripts/mcp_coverage.py --batch-dir PATH_TO_RUN/suite/cases
```

Use --profile smoke or --profile affected with matching --case/--tag selectors when applicable. Do not mix source revisions or label recorded replay as real installed proof. Historical native counts are not copied into a new run report.

## P7 new witnesses and remaining mode gaps

P7 adds [three supplemental scenarios](../../tests/mcp/p7.json): inventory-readonly, artifact-staging-lifecycle and fixture-observations. Fresh installed RC21 L1 Agent inventory executed the final 10 steps and all 28 assertions in 7.112 seconds; exact installed Project and four existing Boxes were unchanged. Staged Artifact begin/chunk/commit/read/delete and second begin/abort were independently verified using 3-byte synthetic data, exact receipts, full SHA-256 and post-cleanup absence; this proves staging/seal and readback, not that those bytes are a valid boot archive. Operation batch found/found/absent and Activity evidence were observed after deletion as direct Agent probes, not the exact final Python order. Existing test Box observation used only detail/metrics, standard directory metadata and a one-byte bounded console request; an independent 1 GiB test Volume was created, observed detached and native usage reported, then deleted and absence verified. No arbitrary guest data was retained. [Original evidence](evidence/RC21_P7_7_9_AUDIT.json).

| Remaining primary selector or expected outcome | Evidence disposition / required next witness |
| --- | --- |
| box_file_apply replace/delete | Source expressly refuses unsupported atomic conditional writes. Generic SAFE_NATIVE_PREFLIGHT_DENIED carries UNVERIFIED admission; do not turn it into typed NOT_ADMITTED or positive mutation PASS. Add a controlled owned synthetic-file unchanged witness with appropriate exact admission/effect evidence. |
| box_snapshot_apply update | Open selected native expiry-metadata update/readback; prior P3 root snapshot create/restore/delete is not update. |
| image_apply promote | Open pinned local-catalog alias/fingerprint -> independent owned image witness; a catalog with no aliases proves no populated promotion. |
| operation_recover reconcile | Specialist exact original-native recovery/fault oracles retained; map an explicit matching MCP mode result and no-redispatch poststate before claiming this selector PASS on the final source. |
| operation_recover project_repair_apply, discard_create_plan/apply | Prior exact e4bbd22 PR211 MCP/local jobs and fresh prior-head 4b48b0d original lanes successful; specific marker evidence retained in P5 closeout. No repeat fault injection on a shared L1. Final-head revalidation separate. |
| operation_recover gc_release_plan/apply | Historical C6 authenticated MCP positive apply (4fdbc2b) and exact e4bbd22 CLI/native GC witness; fresh matching RC21 MCP apply remains open. No inferred parity from CLI alone. |
| port_forward_create UDP | Existing hosted native networking may cover selected UDP paths; map exact original and actual intended-client packets, including target-specific LAN/public policy, before declaring the selector/physical reachability covered. |
| operation_cancel positive queued cancellation | P5 exact RC21 native queued-undispatched cancel/no native effect witness exists; portable terminal refusal is not a substitute. Retain native lane, recheck exact final head. |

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
