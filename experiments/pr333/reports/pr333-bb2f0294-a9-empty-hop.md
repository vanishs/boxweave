---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 empty v1.7.1 round trip on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested empty lab `pr333-bb2f-a9e` UUID `baedfba9-02a6-448c-8f23-53bd7a481bd6`, L1 address `10.249.1.151`. Installed candidate 1.8.13 binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`, commit `05448a92d4e7e9566dc49215b4142c944ef205e5`. PR remains draft. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` was not unlocked.

## Reconnect and start

On reconnect the lab was Stopped. No L0 `box_stop` original was listed for this UUID. Start original `d11532999e5f8ad06bafb1816d1c7eb4` SUCCEEDED, native `30cdc909-ca1a-484f-bfc0-c6112f0a7d2c`. Re-pin `16423c66f7653f4f7960089068763568` guest exit 0: installed and candidate binary `e146e948…`, LAN digest `f4afc5e31c10e96eadadb11f1b51cccd2e1f41cd0bc1b07a7aaa8f99e54e8991`, nested project empty, tables `inet incus`, `bridge bw_pg_06fe7546881abc2d`, `inet bw_lan_06fe7546881abc2d`. Wrappers: candidate→v1.7.1 `8d97ad1dc0a90f5cac324538b46912f6d9e3711b969b4c1be8fc6df4f731f632` mode 755; v1.7.1→candidate `d873684fabab5295efdfb776e879e00915c5d630950f502c07cf151014ab0553` mode 755.

## Hop

Downgrade L0 `253f5a4648028126e69615666b6b6250` guest exit 0 `PR333_EMPTY_CANDIDATE_TO_V171=PASS`. Source `e146e948…` / `bb2f0294`. Target `5c0a32e6…` / `05448a92`. After downgrade: version 1.7.1, `bw_lan_` absent, `bw_pg_` and `inet incus` retained.

Re-upgrade L0 `8d08c2c1df239608cb1d41978ca53027` guest exit 0 `PR333_EMPTY_V171_TO_CANDIDATE=PASS`. Restored `e146e948…` / `bb2f0294` / `scoped-lan-v1`. `bw_lan_06fe7546881abc2d` restored. Nested project stayed empty.

## Post-hop pin

L0 `37c242c830ea6c2912c7b078184aa101` guest exit 0. Binary still `e146e948…`. Units active. Nested project empty. Digest after re-upgrade `3bd37f67fda3054c24704284ab5cef5c5dd8f341413269edb98c6629e2fea4bf`. Gateway4 `10.141.163.1/24`, Gateway6 `fd42:cb80:28c5:7387::1/64`, Protected prefixes unchanged, uplink name `eth0` and MAC `9e:c3:e8:47:df:f2` unchanged. Uplink ifindex changed from 197 to 209; NativeReview changed. This is the same class of empty-hop digest change recorded on 1c7f3774.

## Verdict

A9 empty candidate ↔ v1.7.1 hop is **PASS** on this pinned build, with a digest caveat from uplink ifindex. Populated retained Forward/Peer/Shares hops are recorded separately in `internal/pr333-bb2f0294-a9-retain-hist.md`.
