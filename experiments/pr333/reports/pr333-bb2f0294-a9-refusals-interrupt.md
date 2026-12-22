---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 preparation refusals and interrupt on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. PR remains draft. No successful conversion was applied except the original two-ACL resumes below.

## Refusal lab

`pr333-bb2f-a9r` UUID `a3d2b3ce-3a04-4e27-ae7d-e988f940b6aa` L1 `10.249.1.20`. Nested setup `e90c5cdc9af59b20cf823ae3ad2f1f5a`. v1.7.1 apply `2c2598d2f378482c17af343da0f3611c`. Candidate hashes matched. Upgrade refusals `a7ad78e859958a8b89987b9ea4336f80` `PR333_A9_UPGRADE_REFUSALS=PASS`: missing-uplink rc=1, stale-upgrade-digest rc=1, old-wrapper rc=2. Drift `cd4239f4eb999906d27afd71b1240a0e` `A9_DRIFT_RC=1` `UPGRADE_REVIEW_CHANGED_OR_BLOCKED: host or review digest mismatch`. Missing-protocol on empty a9e `0cac01ede8ff2df725a03ba717856f3b` `A9_MISSING_PROTOCOL_RC=1` `UPGRADE_DOWNGRADE_EXPLICIT_REQUIRED`.

Native-only running helper `f01ff4215949ef8819d21f7358e45df0` and autostart helper `23e1dbac01a7a4907d31e06874276ab7` printed PASS with `unverified empty LAN bridge` / `UPGRADE_SHARES_PROJECT_CHANGED` and owned_boxes 0. Those lines are not credited.

Ledger seed `3cf514b3c533a05b69e60b62f766245e` `PR333_A9_POPULATED_SEED=PASS`. Mixed running `7f379ba610a3b7dd4e731f307c34a379` `LAN_PREPARATION_REQUIRED boxes=6 blocking_peer_rows=1`. Mixed autostart `d4a932449941d0fafcbddb706cb58d84` `LAN_MIGRATION_STOP_BOXES_AND_DISABLE_AUTOSTART`.

Stopped+autostart-off plan with a live Peer was ready: L0 `83afb344241a582f3d86d75966cae5bc` PLAN_RC 0. Start of stopped grant-src was refused `DEPENDENCY_REVIEW_REQUIRED` (`868a8dbeddbbb43c9c816119d86d1527`). Isolated running/Peer/Forward refusals were therefore re-run after revoke, MCP start, then plan.

r4 helper hash `0fd2f92db6971ae56ca4e11b82c745d36740c28bffa8dbcf199342d7f8af29e8` mode 755. L0 `45a816d526e63651882e38eccf08071f`:

- running-only: start `fa84d1cebda5a8f7baec3c7b0628dfc0`, PLAN_RC 1, `LAN_PREPARATION_REQUIRED boxes=1 blocking_peer_rows=0 blocking_forward_rows=0`, `PR333_A9_RUNNING_ONLY_REFUSAL=PASS`
- Peer: grant `12eafdefb2bd6f956b75371ea2cf4024`, PLAN_RC 1, `boxes=2 blocking_peer_rows=1 blocking_forward_rows=0`, `PR333_A9_PEER_REFUSAL=PASS`
- Forward: create `4f50963bdc4634420b7138510cbca013`, PLAN_RC 1, `boxes=1 blocking_peer_rows=0 blocking_forward_rows=1`, `PR333_A9_FORWARD_REFUSAL=PASS`
- helper then failed on `endpoint_forward_delete` because v1.7.1 delete schema rejects extra `box_id`

Forward cleanup `7e9820eb61a0471dacf54751ae394431`: delete `949eb7f16d6093e4a5a682e654aa2d29` SUCCEEDED, stop `6f70829bc8961069c089318b9abbfaea`, forwards empty. Inventory `275146c06ec6d2bba5efe31cc5e43bf8`: still v1.7.1, six Boxes STOPPED, autostart false.

## Empty interrupt attempts

Empty a9e downgrade interrupt `7f7706217da131820f32c39d5d6dee19` and upgrade interrupt `46714111c7d600ec7c0c3796bb5d1b74` helper FAIL; originals later completed. Migrating helper on a9e `698cd93bb26ed652e602b1d9a9a46c86` interrupted immediately because the LAN record already existed, then status IDLE; lab remained candidate `e146e948…`. Record-publication helpers remain pinned to candidate-4dbe and were not invoked unchanged.

## Two-ACL interrupt and original resume

Helper `pr333_a9_interrupt_two_acl_r3.py` hash `2d13c1acae94b8fe875446278c6835119f5695fb3bd1dafb4fcbad801b0d6038` mode 755.

Upgrade hold L0 `e4c7191469e2bd19fa8ded930826fce6` `PR333_A9_INTERRUPT_TWO_ACL=HELD`. Review `27645d328ef567f8e9cba43241324fea3050b35c2d1f47ea70da63a8de26bc35`. Phase ACTIVATING. Changed ACLs `pr333-a9-grant-src` and `pr333-a9-off`; four unchanged. UUIDs unchanged. Binary already `1.8.13`. Resume original L0 `8cc0112783181dc47b3451f76730432e` `UPGRADE_COMPLETE`. After resume all six ACL descriptions were `BoxWeave LAN boundary`.

Downgrade hold L0 `f7db10cc16c33620d5b6c5cf13e3e364` HELD. Review `a60408b40df0a2bcc8a5047a6c10771ea1b90b5edea24ba5ce15d4c3b39ffa49`. Same partial ACL set. Resume original L0 `4316d019f8924445948a3c965c4cf951` `UPGRADE_COMPLETE`. Post inventory `6b43255ef8d5348b3f8cc8a9b5d76437`: v1.7.1 `5c0a32e6…`, tables without `bw_lan_`, same UUIDs, Boxes STOPPED.

## Verdict

A9 running, Peer, Forward, mixed, autostart, missing-uplink, stale-approval and missing-protocol refusals are **PASS** on this pinned candidate wrapper against published v1.7.1. Two-ACL interrupt and original resume are **PASS** in both directions. Empty DRAINING/migrating hold is **FAIL**. Record publication, guard, handoff and binary-switch empty sites remain **OPEN**. Unsettled-operations refusal remains **OPEN**.
