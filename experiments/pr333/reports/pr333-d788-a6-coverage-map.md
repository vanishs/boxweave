---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A6 refusal versus deterministic coverage map

Owner comment `7934415378`. Installed identity remains d1f5cb76 / `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. This phase did not rerun installed A6 mutations on d1f5. Project restrictions were not relaxed. Columns keep installed drift, native prevention, and simulated drift separate.

Deterministic tests on the current product tree: `TestLANOwnedNICs`, `TestLANMigrationRechecksInstance`, `TestLANScopeReadsAndDrift`, `TestLANManagedBridge`.

| Case | Installed refusal / observation | Native prevention | Deterministic test | Uncovered |
| --- | --- | --- | --- | --- |
| Unexpected foreign bridge port before Create | bb2f `35551f42e0e77a400cf658e5dc659987` `PR333_A6_UNEXPECTED_PORT=PASS`; create with foreign port `ddda1baa2d8a84419bbb4b786e382ad9` FAILED. 944d `415555aeae1682377f14ca73886ca3dd` same refusal `LAN_CREATE_PREFLIGHT_UNVERIFIED`. | Create refused before a Box appeared. | `TestLANOwnedNICs` rejects extra/ambiguous NIC consumers. | d1f5 installed rerun not done this phase. |
| Unexpected port during Create handoff | 944d `09022ccf84c6ea8bf523b3a94b48a1b3` `PR333_A6_HANDOFF_PORT=PASS`; original create FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`. | Handoff mutation refused; Box absent. | `TestLANOwnedNICs` / `TestLANScopeReadsAndDrift` cover consumer and scope drift. | d1f5 installed handoff rerun not done. |
| MAC drift after stop | 944d MAC start `b440f93dd0ed1fc6b416f429f0123e48` FAILED `LIFECYCLE_PIN_UNVERIFIED`. 1c7f `fd6c257d4f7f13e745b88a1a13683e1c` same pin refusal. | Native MAC change was possible; Start refused. | `TestLANOwnedNICs` rejects `volatile.eth0.hwaddr` change. | d1f5 installed MAC rerun not done. |
| IPv4 drift after stop | 944d IPv4 start `43f47bad1616be6ee7290ef28caf7c65` FAILED `LIFECYCLE_PIN_UNVERIFIED`. | Address change possible; Start refused. | `TestLANOwnedNICs` rejects expanded IPv4 change. | d1f5 installed IPv4 rerun not done. |
| VLAN between reads | 944d and 1c7f: `Setting "vlan" on network devices is forbidden`. NIC unchanged after rejection. | Project prevention. Between-read VLAN change unobserved. | `TestLANOwnedNICs` rejects local and expanded `vlan` / `vlan.tagged`. `TestLANMigrationRechecksInstance` rejects `vlan` / `vlan.tagged`. | Real between-read VLAN injection remains unobserved while the project forbids it. |
| Route change between reads | 1c7f `d29313806d2c07cde3b8fa7eb31de4ba` `PR333_A6_ROUTE_INCARNATION=PREVENTED`: `Route "10.0.0.0/8" not allowed in project`. | Project prevention. | `TestLANOwnedNICs` rejects `ipv4.routes`. | Real between-read route injection unobserved. |
| Instance incarnation / UUID change | 1c7f UUID set refused `Changing "volatile.uuid" … is forbidden`. | Native/project prevention. | `TestLANOwnedNICs` and `TestLANMigrationRechecksInstance` reject UUID replacement. | Real between-read incarnation injection unobserved. |
| Peer retention across stop/start/restart | bb2f `c106645308423ca67eb2997fd85fab90` PASS. | Power kept originally verified NIC/UUID. | `TestLANMigrationRechecksInstance` requires unchanged UUID, devices, profiles and ACL. | d1f5 installed Peer-retention rerun not done. |
| Unrelated project churn | 944d unrelated project create; keep restart `ff0d857d34d86f5bdb8830416a21727a` SUCCEEDED. bb2f unrelated start `c5e2b57f2351ce3d1ebda4e6cff74606` SUCCEEDED. | No blanket failure from unrelated churn. | `TestLANScopeReadsAndDrift` refuses default/tenant/network tag and UsedBy drift, and accepts list reorder in `TestLANOwnedNICs`. | d1f5 installed unrelated-churn rerun not done. |
| Stop and disable-egress remain available | A3 d1f5 remaining rows already stopped-Box Internet update and disable. | Not an A6 mutation refusal. | `TestLANDisableOriginal` / `TestLANDisableFlowScope`. | None for the A3 d1f5 disable path. |

A6 installed PASS rows remain recorded on earlier binaries with explicit identity. They are not transferred automatically to d1f5. Between-read VLAN, route and incarnation injection remain unobserved because native/project policy prevents the mutation. That gap is recorded, not waived by relaxing Project restrictions.
