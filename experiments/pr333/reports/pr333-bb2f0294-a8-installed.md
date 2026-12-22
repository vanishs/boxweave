---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A8 installed interrupt and teardown on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a8` UUID `a827ae32-9e49-4444-a8ef-52042603b245`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. PR remains draft.

## Installed rows

- CONTROLLER_DOCTOR interrupt L0 `8237008362fff49ebb7252fe4e68042c` `PR333_A8_INTERRUPT_INSTALL=PASS phase=CONTROLLER_DOCTOR`. Recover plan was BLOCKED `STAGE_UNEXPECTED_LOCAL_ARTIFACT` after install already active; doctor stayed ready.
- STAGE L0 `62d0febf94b97616b815b8795f1b13f5` PASS.
- ACTIVATE L0 `ecddf7006ebf6df0661750a189d0199d` PASS.
- INSTALLED_STATUS L0 `8bb11e75079fc028948013ad8ed277c5` PASS.
- Decline L0 `e25de2746129b76e314e50bb95738dc3` `PR333_A8_DECLINE=PASS`.
- Interrupt uninstall+resume L0 `8dc3de472669f50f13ea4c9ee133817f` `PR333_A8_INTERRUPT_UNINSTALL=PASS` archive `retired-jmi06s29`.
- Empty uninstall/reinstall L0 `9c2d2b7d43e2017476d3a9cb16031653` `PR333_A8_UNINSTALL_REINSTALL=PASS`. Binary `e146e948…` / `bb2f0294`. Units active. `bw_lan_` restored.
- New token L0 `c5e94b6343e5c1e626b6868db0deb428` `PR333_INNER_TOKEN=PASS`.
- Populated teardown L0 `ef482aa5a939d4361de298928f006d17` `PR333_A8_POPULATED_TEARDOWN=PASS`. Boxes `pr333-a8p-a` `bd6ccb18-6f7e-46c8-8561-a5bd1cd069cb`, `pr333-a8p-b` `4ea00543-0760-41a8-ba4f-da0981bb46fb`. Archive `/var/lib/boxweave/retired/retired-iv1pag3k`. Post inventory `8d4b5a6366ed30781ab0dc1a44e98d20`: tables only `inet/bridge/netdev incus`. Lab currently uninstalled.

## Hosted

Empty `156939655840`, settled `156939655566`, original `156939655942` all `P2_LAN_TABLE_RECEIPT_MARKERS_REMOVED=PASS`. S2.5 job `156939274614` Docker cleanup PASS.

## Verdict

Installed A8 interrupt, decline, reinstall and populated teardown are **PASS** on this pinned build. Exceptional UNKNOWN teardown remains hosted-only.
