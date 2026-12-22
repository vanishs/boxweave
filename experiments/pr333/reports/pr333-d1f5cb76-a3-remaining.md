---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 remaining ordinary-LAN IPv4 rows on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Nested lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Installed binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`, commit `d1f5cb76…`, version 1.8.13. Guest `pr333-d1f5-a3g` UUID `4d8599c9-17c9-4cf1-b1fb-dae51ffa9c65` IPv4 `10.140.137.68`. Sibling `pr333-d1f5-a3s` UUID `78cdabd2-94b5-41e0-8c0f-6e59206f3eae`. Ordinary LAN `192.168.254.2`. Pin `5265642f0abc7c4c1ee13b38de0f037c20b5d0bac27493762fef5c0d58f2a3ac`. PR remains draft. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` left locked.

IPv4 established stream evidence is in `internal/pr333-d1f5cb76-a3-stream.md`. This note covers UDP, DNS, Peer, Forward, repeat disable and stopped update.

## Inventory and originals

Before remaining r2: L0 READY_OBSERVED, no VERIFYING/ADMITTED/DISPATCHING. Remaining r1 L0 `de79f790b777e03437e2c637855301fe` guest exit 1 after nested re-enable `4d3c2eb2204d68372b8e8afb63efa4e1` SUCCEEDED, because the helper reused idempotency key `pr333-a3-udp-reon-20261222d1f5r1` for both `box_update` and later `box_exec`. Conflicted key was not replayed. Nested inspect `6aa75771029331d7c0fb5b734fd1c1f9` showed the aborted nested originals all SUCCEEDED and no extra guest UDP after re-enable.

## Remaining r2

Helper `/root/pr333/pr333_d1f5_a3_remaining_r2.py` hash `c3ebcaa399f240e8270b05354b02d53ce86cc24a38771fb7703029f9c896c4c4` mode 755. Delivery `c5ea7548733d2ee4a18af53d2bcabe46`. Hash verify `915eefd49b3c0376b913f7fbfa727ace`. Run L0 `28ac3f14568fcc09649ce05f52943cf2` SUCCEEDED as L0 exec, guest exit 1, stderr `forward id missing after create`.

Observed before abort:

- UDP echo pid 15674 on `192.168.254.2:19262`.
- Guest UDP on nested `a4b6e28fbe3968cb2bf0ee2b7c4daf38` `UDP_ECHO ECHO guest-on-1`. Live conntrack `udp src=10.140.137.68 dst=192.168.254.2 sport=38251 dport=19262`.
- L1 UDP on `ECHO l1-on-1`.
- Disable nested `21162258fea663b432ffd7d9d84c0d52` SUCCEEDED. Conntrack after: 0 flows.
- Guest UDP off nested `a598c4dc8c3d4127a3b6c568eef0ea35` `UDP_FAIL TimeoutError`. Recv log has no `guest-off-1`.
- L1 UDP during off `ECHO l1-off-1`. Recv log: `guest-on-1`, `l1-on-1`, `l1-off-1`. Later harvest also shows restored `guest-reon-1`.
- L1 HTTPS allow during off `PINNED_HTTPS_OK`.
- Gateway DNS while off nested `f8b65973ddda80d99985f0b64870a366` `DNS_REPLY 61 12348180`.
- Re-enable nested `a6d9464aa94c1c40ac906951ba41fa06`. Guest UDP restore nested `37b63cef66d2a2c0440cfbe674d23b20` `UDP_ECHO ECHO guest-reon-1`.
- Repeat disable `08c34b666b39ec5f6dd4d100191c90e7` deny nested `d67b4c9f9f70e743fe9f95a6dc14ff1a` `TCP_UNREACHABLE`. Second disable `d3714b3a6007ed77116ae0d6f023afd8` deny `14814b6f0924688428f223c6fcc34e2a` `TCP_UNREACHABLE`. L1 allow during repeat. Restore `d3b866c502b13c0b5db8deec70a764ba` then `eedd2c00336010b9299289cb95f9c692` `PINNED_HTTPS_OK`.
- Peer without grant nested `e0163e5a03b5ae131dc903495bc216d1` `PEER_FAIL TimeoutError`. Grant `7630afaa32594ed8d17f0f17da630f45`. Guest-to-sibling `b59d993648500e02844bc0aacc637f39` `PEER_TCP PEEROK`. Reverse without grant `cfe2645cb52f719e5f136e0d35b2e07b` `PEER_FAIL`. Reverse grant `a558f5bf2be8f90fea0e2379a959cd66`. Sibling-to-guest `fe0eb79987d34806c43c15b3c76e5aab` `PEER_TCP PEEROK`. Internet off `482342e43b89c347c353b76718634631`. Peer during off `27a3ce02a1503f89874c7cf94c59dc88` `PEER_TCP PEEROK`. Ordinary LAN deny `164279b847efc51ac762d5425e4cb8cf` `TCP_UNREACHABLE`. Re-enable `da445a2d27a51184a52f10f114e9257f`. Revoke `c76f99f883fe8999f41912f6bf013a17` and `3f7259b2269dc57dcd07e6b80024c783`.
- Forward create nested `329166ad427a91beec57cb56a4c24a2c` SUCCEEDED, state CONFIRMED, listen `127.0.0.1:18143` connect `127.0.0.1:18142`. L1 probe `FORWARD_L1 0 FWDOK`. Helper then looked for `listen_port` and aborted before delete. That abort is a fixture bug, not a Forward product failure.

Harvest of r2 logs: UDP recv SHA `4a89e1135a00d308c5e06cd8b8565f601fe8c7cd7607b9d1af49f0c906b6eef8`. Live conntrack SHA `4e6480a441486a685925095183a270326293ed62739963330ab54d60db26efa6`. After SHA `8648d57f0408074ff3522cd5301ec8503de210fdc3f085b898ff10acc2abb301`.

## Remaining finish

Inspect `0661ed326f2fc8653e9afec6f17fc69b` confirmed leftover Forward `329166ad427a91beec57cb56a4c24a2c` still CONFIRMED, guest Running internet true. Helper `/root/pr333/pr333_d1f5_a3_remaining_finish.py` hash `0522beb97ae8e61dd86badea6c2c87549e538ad3e539d87579c9dce4dedf9e4c` mode 755. Delivery `95cea0381fc4535508964f1ed20f0b74`. Hash verify `cbe1553763dae43bdbfa98d0ab0ff7b2`. Run L0 `3fc7899f3e5ad314d811be99c6828318` guest exit 0 `PR333_A3_REMAINING_FINISH=PASS`.

- Leftover Forward probe did not return `FWDOK` because the r2 guest listener had already expired. Leftover delete nested `c35fec0695264e9df7b93b2386885b51` SUCCEEDED. Forward list then empty.
- Fresh Forward listen nested `7521af62e66ca31194483cbac3f7c640`. Create `ff6c81c922dc4b44d8000121f23df53f` CONFIRMED. L1 `FORWARD_L1 0 FWDOK`. Delete `f4b8e81a3f454ad8571132c23f834a41`. List empty.
- Stop nested `29dd9707e066e7d19bd97f28e188f4f7`. Stopped disable `5dfc4463e1a2f5d5b50a6fb63adda812`. `box_get` showed Stopped, internet false.
- Start `c4f79750f7ef7ee917ea7a5a446bb87a`. Ready `9bdb9d292fe1c91d519b462f3f5810f3`. Deny `cd51853c3c2e8e056f20c2a50cbff111` `TCP_UNREACHABLE`. L1 allow during that interval `PINNED_HTTPS_OK`. Re-enable `5e4ecf3903f190780dc6fe2b31fd7c5c`. Restore `739657819dce5467ce00c0c018758a91` `PINNED_HTTPS_OK`.
- Results SHA `cfcce21d99f293516dabb9464fdedbcaeff9d593da2267cd1c573ac6781a44da`.

Guest later Running with internet true. IPv4 HTTPS responder on `192.168.254.2:8443` still running.

## Verdict

A3 remaining ordinary-LAN IPv4 rows on this pinned d1f5 build: UDP on/off/restore, gateway DNS while off, sibling HTTPS stream completion already recorded, Peer both directions including during Internet off, loopback Forward, repeat disable, and stopped Box update are **PASS** from the observed receipts above. Public IPv4 WAN on the actual exit is **OPEN** on this ordinary-LAN fixture: guest `curl -4 https://example.com` timed out. Routed IPv6 is recorded separately.
