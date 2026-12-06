# P8 — Consolidated v1 reliability and capacity acceptance

This is the closeout of [#216](https://github.com/vanishs/boxweave/pull/216), including the inherited [#217](https://github.com/vanishs/boxweave/pull/217) tasks. See the [unified plan](V1_CAPACITY_SCALABILITY_RESEARCH_PLAN.md) and [historical R1–R6 evidence](RC21_PRODUCT_FOLLOWUP_RESEARCH.md). Scope is the justified current-policy implementations, not every suggested capacity expansion.

## Accepted code and regression evidence

Base `ad10f238268489fd817608833a860edefd76a3e3` (v1); accepted product code head `43060906ce3f87943e8565a386ceffacb4679d8a`, tree `35a0c7fcaf7f59c8485e2b51d15c0cb85c961e31`. At consolidation, GitHub compare was 15 ahead, zero behind, 92 changed files; no unresolved inline review threads. The whole diff did not modify workflows, VERSION (1.0.2), go.mod or go.sum. P8 adds documentation only. Exact-head required checks still govern the final PR; do not transfer the accepted product-code run to a different final commit as if it were its own run.

| Phase | Accepted source | Quality run | Installed/native run |
| --- | --- | --- | --- |
| P1 | 4a8ff700 | [47560544939](https://github.com/vanishs/boxweave/actions/runs/47560544939) | [47560544964](https://github.com/vanishs/boxweave/actions/runs/47560544964) |
| P2 | 31154d96 | [47565899424](https://github.com/vanishs/boxweave/actions/runs/47565899424) | [47565899412](https://github.com/vanishs/boxweave/actions/runs/47565899412) |
| P3 | cb7a28df | [47568797677](https://github.com/vanishs/boxweave/actions/runs/47568797677) | [47568797658](https://github.com/vanishs/boxweave/actions/runs/47568797658) |
| P4 | 44acf21d | [47571954145](https://github.com/vanishs/boxweave/actions/runs/47571954145) | [47571954152](https://github.com/vanishs/boxweave/actions/runs/47571954152) |
| P5 | 3d924ab8 | [47585176643](https://github.com/vanishs/boxweave/actions/runs/47585176643) | [47585176666](https://github.com/vanishs/boxweave/actions/runs/47585176666) |
| P6 | 1647f329 | [47588077662](https://github.com/vanishs/boxweave/actions/runs/47588077662) | [47588077657](https://github.com/vanishs/boxweave/actions/runs/47588077657) |
| P7 | 43060906 | [47591003397](https://github.com/vanishs/boxweave/actions/runs/47591003397) | [47591003408](https://github.com/vanishs/boxweave/actions/runs/47591003408) |

P0 research handed off to implementation; P1–P7 current-policy scope accepted. Exact product head quality includes successful source-s1, both architecture builds, exact-source manifest and gate. Forward default policy [47591003344](https://github.com/vanishs/boxweave/actions/runs/47591003344) succeeded. Native 47591003408 succeeded (30/30 jobs). Required and applicable checks are distinct from skipped release-only jobs; no release proof claimed.

Specific final-head native logs:

- [Exec retention 145897268446](https://github.com/vanishs/boxweave/actions/runs/47591003408/job/145897268446): both CLI and MCP reviewed release followed by independent same-Box original expiry with reviewed sibling SHA unchanged, native lost DELETE acknowledgement review and no retry, exact original audit and fixture cleanup.
- [Retirement 145897268186](https://github.com/vanishs/boxweave/actions/runs/47591003408/job/145897268186): retained identities and first/second network roundtrips, reinstall workload and old-token refusal PASS. Existing policy, not address-reuse authorization.
- [Native lifecycle 145897268430](https://github.com/vanishs/boxweave/actions/runs/47591003408/job/145897268430): root growth/shrink policy, PR216_P7_VOLUME_GROWTH_POLICY, PR216_P5_FILE_LOG_COVERAGE, backup/image/volume lifecycle and PR204_P4_MCP_END_TO_END PASS. Archive 186703313 bytes, 1425 readback pages, 16519 ms; independent witness scan 2563 ms; import-new terminal-read interval 17820 ms; artifact-image-import 13616 ms. These are API-stage measurements, not isolated native compression or an apples-to-apples wall-time speedup.
- [SDK compatibility 145897268478](https://github.com/vanishs/boxweave/actions/runs/47591003408/job/145897268478): previous official pinned SDK 1.6.1 discovery and native create/update/Exec/delete, current SDK output subset and installed OAuth grant refresh/replay/revocation PASS.
- [Physical quota 145897268667](https://github.com/vanishs/boxweave/actions/runs/47591003408/job/145897268667): existing ext4 Project quota physical near-limit witness, guest failure/exit-one evidence, exact cleanup PASS. Not proof of 2 TiB limits, physical reservation for Artifact staging, or all storage backends.

Existing nested startup/lifecycle, authorization races, offline repair, interrupted effect, quota/noquota/alternative pool and Forward lanes also passed at this code head. Preserve all existing safety oracles. Diff review of changed native probes confirms added same-Box GC witness (distinct originals, exact audit, sibling digest), file/log continuation/coverage and growth refusal/readback assertions; original positive and negative checks retained. No new CI job or mandatory coverage threshold.

Optional #215 Python suite: original `7f7f39527662e408412f9b2c9cb7ddce` exit zero, exact code checkout, 53 tests passed in 5.822s, offline full plan 19 cases / 273 steps / 579 assertions / 2 expected errors. These are runner/client/manifest tests and a plan, **not** 579 installed assertions executed or new real-native coverage percentage. No redundant full portable mutation suite against the older retained RC21 controller; existing exact candidate native and SDK gates provide the required installed evidence. The optional runner remains available to operators on matching authorized disposable installations.

## Improvements and remaining decisions

| Phase | Delivered and demonstrated | Deliberately not delivered |
| --- | --- | --- |
| P1 | GC hold narrowed only after exact review; unrelated originals collect, reviewed sibling remains. Larger diagnostic snapshot uses resource-aware budget; synthetic 100100 event + 1100 audit rows, 8200 retained rows per set with stable full digest and late-change/cancellation negatives. | Unlimited ledger growth/diagnostic memory, arbitrary GC release or new online SQLite protocol. |
| [P2](V1_NETWORK_CAPACITY_P2_DECISION.md) | Same-scan pure compilation reuse; every policy/journal/digest checked. Synthetic 1024-member/32-direction record 148963 bytes; 128 compile calls 924.763 ms to 16.954 ms. | Retired address reuse, authenticated history checkpoints, changed policy/retirement limits; no general end-to-end speedup claim. |
| P3 | Consistent original/attempt locators, bounded wait hints, observed guest outcome, error navigation and strict client receipt identity. | Live running Exec output, cancellation of dispatched work, new CLI/transport. |
| [P4](V1_BULK_DATA_P4_DECISION.md) | Distinct reservations and filesystem observation, early infeasible-range refusal, bounded cancellable digest, UNKNOWN retained. 32 MiB staged hash 328–336 MiB/s and actual RC21 64 MiB native file roundtrip verified and cleaned. | Multi-TB support, true atomic physical reservation, configurable durable policy, new data plane or idle-progress timeout policy. |
| [P5](V1_ARCHIVE_OBSERVATION_P5_DECISION.md) | Faster private projection only, both validation passes, aggregate logical archive bound, staging headroom checks, explicit read continuation and log page digest. Same-content 8 MiB projection fixture about 3–8x faster; mixed output ~1.1% larger, repeated fixture +2049 bytes. Native boundary and archive import passed. | Matched representative native performance/peak RSS/disk/CPU study; physical low-space staging stress and larger offsets/caps; no performance guarantee. |
| [P6](V1_CATALOG_DISCOVERY_P6_DECISION.md) | Alias-only Catalog and selection agree, exact pins, default and empty-catalog guidance, compatibility. | Raw native cache listing/adoption, automatic catalog downloads, changed ownership. |
| [P7](V1_RESOURCE_POLICY_P7_DECISION.md) | Shared resource dimensions/defaults, field diagnostics, checked binary units, positive growth and native refusal with unchanged size/replay. | Administrator-configurable controller limits or maximum physical resource provisioning; native aggregate Project pressure beyond existing gates. |

The above limitations are future work or separately approved design decisions, not silent PASS claims. Preserve the fixed current trust model and existing physical/backend boundaries. BH-019 strong nested isolation is separate post-v1 research, not resolved here. The dedicated release-request issue is not a release request. No open issue closed merely because this PR passed. #234 generated tool documentation, #224/#235 CI/CD and completed #225 recovery are separate; no duplicated scope. The retained P0 research Box and source/log worktrees are intentionally left as evidence, not claimed removed.

Public guidance: [using BoxWeave](../getting-started/USE_BOXWEAVE.md), [MCP contracts](../design/MCP_TOOL_CONTRACTS.md), [Doctor/Recover](../process/DOCTOR_RECOVER.md). Additive observable MCP semantics warrant Minor-class review at authorized release preparation; VERSION remains unchanged. No release tag, publication approval, upgrade or production mutation is inferred from acceptance. Merge is a distinct normal protected-v1 decision.


## Additional pre-merge review (after P8)

The owner requested a cross-phase code review after the documentation closeout. See [pre-merge hardening](V1_CAPACITY_PREMERGE_REVIEW.md) for the additional changes and their separate exact-head acceptance. The accepted P7/P8 evidence above remains historical, not the final amended candidate verdict.
