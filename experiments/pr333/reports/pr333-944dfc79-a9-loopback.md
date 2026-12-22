---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 944dfc79 A9 retained loopback Forward

HEAD `944dfc791831e036112e6c58fadf4073fd06fe28`. Owner comment `7909784978`. PR remains draft/HOLD. A12 deferred. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` not unlocked. Untracked helpers not committed.

## Lab and candidate

- L0 lab `pr333-a9-l1f` UUID `2a890c89-caf2-4f00-a3bc-33519e3682c8`, L1 `10.249.1.101`.
- Nested setup `e62032d29eff8a12b88e0738a169ca18` `PR333_NESTED_HOST_SETUP=PASS`.
- Candidate build `038dce33cf0887e2c6e21485c7d7b47e` 1.8.13 binary `d75d47f5cf3f492dca631745a9352ebaa4a18e80a74904a0bdb918a22362d1de`.
- Fresh install `641f1b985bcea52dd2a9e5c93872f54d` `PR333_A1_FRESH_APPLY=PASS mode=unattended`. Empty digest `3928804ffe821df519df5a1e66d7a27e28466f6b550b15edaaab493d460b7287`.
- Image `dd2e5ea300cefea28ef268c45912adab` `PR333_DEFAULT_IMAGE=PASS`.
- Token `5075c3f39c4e9dd759b9b9a8cdc2318a` PASS. Doctor `9ba33d233055af6e1f679642d7d04054` PASS, issue count 0.

## TCP loopback retention

First seed `4e7f0c978ffdf219120c30e1e8afd532` created Box and Forward, then failed because Incus 7.8 `config device get` has no `--expanded`. Fixture was retained. Helpers now read expanded devices from `incus config show --expanded`.

- Box `pr333-a9-fwd` UUID `47c6df6f-8c97-46c1-ad31-2b4b746413e4`, autostart false before Forward.
- Create original `268de1f3d82ce64c55253f19f6a05f91`. Forward original `bcb1e30078b9027de800a3cca866e64a`. Device `bwpf-bcb1e30078b9027d`.
- Resume seed `ee4f31e3ad565d8adbd52a5a31bdb0e3` `PR333_A9_LOOPBACK_SEED=PASS`. Marker `PR333-A9-944D-LOOPBACK`. Local and expanded listen `tcp:127.0.0.1:18211`, connect `tcp:127.0.0.1:8080`.
- Stop `2f1f6567742a2a48a6b77e89708f4ff5` / inner `3672bab7d794a4e2839d57b265b1f640` `PR333_A9_LOOPBACK_STOP=PASS`. Listener gone; CONFIRMED ID and proxy survived.
- Round trip `f1e354acba581f33a2cc4fab956c064b` `PR333_A9_LOOPBACK_ROUNDTRIP=PASS`. v1.7.1 SHA `5c0a32e6…`, commit `05448a92…`. Four ledger rows unchanged. Native proxy unchanged on both hops. LAN record and `bw_lan_` absent while 1.7.1.
- After re-upgrade, installed digest is `58776193107513cecc6e3ffa789198cb7d0f6aafc9578e20f5d3c12db464be0f`. Boundary prefixes, uplink `eth0`, MAC and HostSHA256 match the empty install. NativeReview changed from `f793986f…` to `2b79dfb9…` after the Box existed. Digest at stop before downgrade was not captured.
- Start `f740d705cbc3c14713b133190f826daf` inner start `c23e81bdc0dc99ac9fca81ab787581b4` `PR333_A9_LOOPBACK_START=PASS`. Same marker. Five checkpoints `A9_LEDGER_ROWS_UNCHANGED 5`.
- Restop after comparison `3aee66dcc90c54a9fe2f560a1e227b20` inner `da21f2d11b3f7324aff098e3756f564c`. Delete `98bfe9a61d503f8c76f1604854c07d7e` inner `7c8a1ccd5913a0ef5e8da1d82d998751` `PR333_A9_LOOPBACK_DELETE=PASS`.

## UDP and negatives

- UDP `c30d3e10e832886dc0b4726f4c2eb718` `PR333_A9_LOOPBACK_UDP=PASS` UUID `9a8a77fc-3216-4aaf-8f18-9cef572214b1` Forward `57ab1d87afbe702812dc57c233ee96f2`. Echo before and after stop/start.
- Negatives `d6e2afe08e9acceaa1d3e1e7e6d5817e` `PR333_A9_LOOPBACK_NEGATIVES=PASS`. External, Unix and mixed stop `DEPENDENCY_REVIEW_REQUIRED` `NOT_ADMITTED`. Running downgrade plan refused `LAN_MIGRATION_STOP_BOXES_AND_DISABLE_AUTOSTART`. Occupied retained port returned no original marker (`TimeoutError`).

## Remaining

A10 IPv4 public WAN on `pr333-a10-l1x` and A3 IPv4 ordinary LAN on `pr333-a3-l1v` are PASS. Details: `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/internal/pr333-944dfc79-a10-a3.md`. Keep `pr333-a10-l1v` as negative control. A9 Peer/Shares/historical fixtures remain on older binaries. A2/A7 cold boot still OPEN. Next unresolved: A6/A7 on 944dfc79.
