# P3 — Integrated acceptance and handoff

Status: R0 evidence reconciliation, bounded R1–R4 integrated review and documentation complete. R5 **OPEN**: the reviewed candidate passes its hosted gates and ordinary forward transition, but shared-host boot failure containment and host-power-interruption forward repair remain unproved. Not a release or unconditional P3 PASS.

## Exact source and original observations

Reviewed source [94028fc](https://github.com/vanishs/boxweave/commit/94028fc43ab9ea7fc2d05bdc5fc476a7b3038dc8), PR #203. Compared against 7c058a3: only the supplemental postactivation test, N2 marker requirement and P2 report changed. No product change between those two sources. Independently retrieved all six exact-source workflow results and N2 job results, and inspected original installed-job logs rather than using prior status prose.

| Gate | Exact-source result |
| --- | --- |
| [S1](https://github.com/vanishs/boxweave/actions/runs/46367562557) | PASS |
| [Quality](https://github.com/vanishs/boxweave/actions/runs/46367562569) | PASS |
| [Nested lifecycle](https://github.com/vanishs/boxweave/actions/runs/46367562551) | PASS |
| [amd64/arm64 candidate artifacts](https://github.com/vanishs/boxweave/actions/runs/46367562535) | PASS (build, not arm64 native) |
| [N2](https://github.com/vanishs/boxweave/actions/runs/46367562548) | 29/29 PASS |
| [S2 crosswalk](https://github.com/vanishs/boxweave/actions/runs/46367562545) | PASS |

N2 candidate SHA256: 057ebc42adcf602b2da47b674f8d473f039e4fb13d613ecabfb69f2a14a93323; installed source 94028fc43ab9ea7fc2d05bdc5fc476a7b3038dc8. [Retirement and forward upgrade job](https://github.com/vanishs/boxweave/actions/runs/46367562548/job/141676687168), transcript SHA256 5a4868f149cb7efdba3c318e3eca767286cc7d3c71787ac28d357b9c3b49e7d0: ordinary retirement/purge preserved unrelated ACL; fresh reinstall; running and stopped owned Boxes retained; exact original DRAINING cut and STARTING cut both passed; cancellation after activation refused; same-original resume, downgrade refusal, state continuity and 14/14 TCP/UDP samples passed. Original credential, output and staged transfer remained usable; exact instance/Incus PID and Guard start identity checks passed. The two builds have different versions and bytes, not different product code.

[Offline original retirement job](https://github.com/vanishs/boxweave/actions/runs/46367562548/job/141676687231), transcript 0c800d20f322a4f2fe01ab46c54b9352b2ffb7d76e9f0d291ac51257019f47c4: reserved-collision refusal, unrelated ACL preserved through purge, original UNKNOWN archive unchanged, interruption/resume, foreign state unchanged. [Settled offline retirement](https://github.com/vanishs/boxweave/actions/runs/46367562548/job/141676687531) PASS. [Physical quota lane](https://github.com/vanishs/boxweave/actions/runs/46367562548/job/141676687851) independently observed real kernel EDQUOT and exact cleanup; this does not certify every dir pool or the separate populated fixture. [S2 native](https://github.com/vanishs/boxweave/actions/runs/46367562548/job/141676687542) passed peer/packet, delete/replay, separate Project same-name/foreign UUID denial and foreign state preservation. These are distinct fixtures and not proof that all tests ran on one populated host.

## Remaining gaps and decisions

- P1 populated lab evidence is preserved, including unchanged foreign running workload during installation and directional ICMP. Hosted N2 closes the corrected retirement tests and general native regressions, not retirement while that specific foreign application is running. No direct new live operation was issued in P3. Do not replay historical refused combined invocation.
- Shared daemon boot: Guard remains an Incus required boot dependency. Failure can prevent startup of unrelated workloads. The owner-approved requirement to preserve unrelated workloads on a populated host is not fully satisfied at boot. Keep the current fail-closed guard; no dependency removal or scope relaxation without verified replacement. A disposable real boot/fault test and safe design are still needed.
- Upgrade interruption: DRAINING and STARTING process interruptions are proved. Source review of forward_upgrade_apply.go, forward_upgrade_gate.go, forward_upgrade_receipt.go and forward_upgrade_witness.go confirms the native witness incorporates Incus PID, guest PIDs and Guard monotonic activation identity. A host reboot can change that witness and fail closed; there is no tested structural-versus-uptime forward repair contract. SEALED/partial ACTIVATING/COMPLETE crash cuts, actual power interruption, large-state capture and effective unit drop-in environments are not certified. The nested lab's refusal is a valid negative test, not successful upgrade. Do not bypass the receipt or restore a prior version.
- Independent negative and positive native evidence is bounded; physical arm64 and non-dir drivers are not certified. Alternate driver work excluded by owner; no historical-schema compatibility or rollback work.
- Source review here is focused, not a full independent security audit of all 59 changed files. No new product source or CI workflows introduced. Documentation-only reconciliation preserves the tested product tree; CI for the documentation commit is a separate observation.

## Next acceptance actions

1. Prove shared-host boot/failure containment with an independent foreign workload and safe owned fail-closed behavior; if not possible, request an explicit scope decision rather than declaring universal compatibility.
2. Define and test forward repair after actual reboot without asserting uninterrupted traffic across a reboot or accepting changed native ownership; exercise remaining durable cuts and original preservation in disposable native fixtures.
3. Reconcile final exact-head CI and review against those results. No merge or publication implied.
