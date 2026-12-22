---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A6 refusal versus deterministic coverage map

Owner comment `7934415378`. Installed identity remains d1f5cb76 / `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. This increment reran installed A6 mutations on empty lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Project restrictions were not relaxed. Columns keep installed drift, native prevention, and simulated drift separate. Installed detail: `internal/pr333-d788-a6-d1f5-installed.md`.

Deterministic tests on the current product tree: `TestLANOwnedNICs`, `TestLANMigrationRechecksInstance`, `TestLANScopeReadsAndDrift`, `TestLANManagedBridge`.

| Case | Installed refusal / observation | Native prevention | Deterministic test | Uncovered |
| --- | --- | --- | --- | --- |
| Unexpected foreign bridge port before Create | d1f5 L0 `c5074c763ec788f697fbd3375008aa9a` `PR333_A6_UNEXPECTED_PORT=PASS`; nested create `2ec73d956474f8695f1d31a855147a2c` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`. Earlier bb2f/944d same refusal. | Create refused before a Box appeared. | `TestLANOwnedNICs` rejects extra/ambiguous NIC consumers. | None for this installed rerun. |
| Unexpected port during Create handoff | d1f5 L0 `40005a3fc260ea2e40f835851febb4a7` `PR333_A6_HANDOFF_PORT=PASS`; nested create `d6dbd9706b7bc1afd265885b027e08a4` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`. | Handoff mutation refused; Box absent. | `TestLANOwnedNICs` / `TestLANScopeReadsAndDrift` cover consumer and scope drift. | None for this installed rerun. |
| MAC drift after stop | d1f5 MAC start `5e5fe0f86fbc053ddb665738d6cac380` FAILED `LIFECYCLE_PIN_UNVERIFIED`. Earlier 944d/1c7f same pin refusal. | Native MAC change was possible; Start refused. | `TestLANOwnedNICs` rejects `volatile.eth0.hwaddr` change. | None for this installed rerun. |
| IPv4 drift after stop | d1f5 IPv4 start `028974defb207bb2efa5ba8bfea2ef37` FAILED `LIFECYCLE_PIN_UNVERIFIED`. | Address change possible; Start refused. | `TestLANOwnedNICs` rejects expanded IPv4 change. | None for this installed rerun. |
| VLAN between reads | d1f5: `Setting "vlan" on network devices is forbidden`. NIC unchanged after rejection. | Project prevention. Between-read VLAN change unobserved. | `TestLANOwnedNICs` rejects local and expanded `vlan` / `vlan.tagged`. `TestLANMigrationRechecksInstance` rejects `vlan` / `vlan.tagged`. | Real between-read VLAN injection remains unobserved while the project forbids it. |
| Route change between reads | d1f5 L0 `faee14d5afbb1f85d1228fbdab42437b` `PR333_A6_ROUTE_INCARNATION=PREVENTED`: `Route "10.0.0.0/8" not allowed in project`. | Project prevention. | `TestLANOwnedNICs` rejects `ipv4.routes`. | Real between-read route injection unobserved. |
| Instance incarnation / UUID change | d1f5 UUID set refused `Changing "volatile.uuid" … is forbidden`. | Native/project prevention. | `TestLANOwnedNICs` and `TestLANMigrationRechecksInstance` reject UUID replacement. | Real between-read incarnation injection unobserved. |
| Peer retention across stop/start/restart | d1f5 r2 L0 `cfef61e99b6352d85efa7f82861c23b3` `PR333_A6_PEER_RETAIN=PASS`. UUID/MAC/IPv4 retained. Reverse deny retained. First helper L0 `01dd566637e513923f7fb2d375d3af99` completed packets then failed cleanup; not replayed. | Power kept originally verified NIC/UUID. | `TestLANMigrationRechecksInstance` requires unchanged UUID, devices, profiles and ACL. | None for this installed rerun. |
| Unrelated project churn | d1f5 keep restart nested `38c6e543da3bcff9302aab16453e8377` SUCCEEDED during `pr333-unrelated` create. | No blanket failure from unrelated churn. | `TestLANScopeReadsAndDrift` refuses default/tenant/network tag and UsedBy drift, and accepts list reorder in `TestLANOwnedNICs`. | None for this installed rerun. |
| Stop and disable-egress remain available | A3 d1f5 remaining rows already stopped-Box Internet update and disable. Peer r2 ordinary stop nested `213391b343ae52bb7b9a394687132352` SUCCEEDED while the grant was confirmed. | Not an A6 mutation refusal. | `TestLANDisableOriginal` / `TestLANDisableFlowScope`. | None for the A3 d1f5 disable path. |

A6 installed rows are now recorded on d1f5cb76. Between-read VLAN, route and incarnation injection remain unobserved because native/project policy prevents the mutation. That gap is recorded, not waived by relaxing Project restrictions.
