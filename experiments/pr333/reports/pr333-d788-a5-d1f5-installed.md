---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A5 installed checks on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Receipt `/root/pr333/a6.receipt` sha256 `308480fb2ea48cde48a928e3b38e924ddf6c1ca0ffb7a22cdda345104237cdb0`. Nested lab Box was not rebooted. A7 parent was not rebooted.

Retained A2 pair: `pr333-d1f5-a2-a` `0bbd2ee1-37e0-4c4c-a6cf-2ed76fc08d9b` `10.136.199.147` and `pr333-d1f5-a2-b` `b60e5cbd-f4c4-4a05-945d-a299240a3333` `10.136.199.125`. Nested IDs from inner MCP are not L0-visible.

Lab inspect before A5 L0 `b6a11c21d9b5b822d529e57affc7d902`: pin `95fad942…` / `d1f5cb76` / 1.8.13; receipt present; image alias present; nested Boxes only the retained A2 pair.

## First matrix helper FAIL

Helper `scripts/pr333_d1f5_a5_matrix.py` `540e57cfdd6f2f86f8594dbc13573db6a700ec09a02f3a8909709ef081bcd1cc`. Delivery L0 `69d9b5678190ef80e05d5683b29483f9`. Hash verify L0 `fa1b0b31f700734f353142f5618f3a04`. Run L0 `36755581ef6954ed1ae4e7a1b40c2898` guest exit 1. Original was not replayed.

Pair A `a456d7e9-0ae3-4535-a896-eacaa5b657b2` `10.136.199.194`, B `08882611-b7c0-484e-bfd8-723b76050b36` `10.136.199.220`. Grant `45f5accb05d3364e4320557743d26192`. Live TCP/UDP holds OPEN then DROPPED after revoke `5d180d64a7a247c5cd50d1c9a5775824`. Fresh probes denied. Regrant `ae7a6f0316e1c7d48f6876a6feec7a53`. Internet off `bace0e1b132c9e41d3fea40cb8539444`. WAN-off probe `74f809992786e39b5b1f21f1a5bba72b` exited 124; helper required 7. Cleanup deleted the dedicated pair. Post-fail inventory L0 `0d18166b1d891b0c67166ae9dbd6b5fa`: isolation pair still Running.

## Second matrix helper FAIL

Helper `scripts/pr333_d1f5_a5_matrix_r2.py` `441aa8ba7c3610375aa90671944ecfeafd11e3fbb1a480f3f571a6466db19e8f`. Delivery L0 `8dbd45b41a367eff6c9c32c0dad6e38b`. Hash verify L0 `ed70b82c5bddd36e05cac168a7cb179d`. Run L0 `8cbc35060c1242f5f1ced6dd57353c7c` guest exit 1. Original was not replayed.

Pair A `6c9becfe-5793-409d-a1e4-d0b63b8b9d3e` `10.136.199.203`, B `37c6ce1c-def6-4128-bbd5-88d9e62f1099` `10.136.199.138`. Grant `f82be6111a5e64448c1a6b96d8c46ab9`. Live revoke `424aef717d2015c2b13c0f27df2e16ae`. WAN-off `1d59c2048e03fd67ec5fbab0a9d2c74e` exit 7. Internet-off UDP grant `b9157fdb14b7c5a459be15dc9545fc67` exit 0. WAN-on `aeea67653161b09bf1ee4cd77a048a8e` exit 0. Concurrent restart `c0a2f937bc5564e262b507af1a11ac46` and update `18d4ccc97ef35f9de0ba5e4d51f9ee11` both SUCCEEDED. C `3c660700-e0e1-4296-a3a7-ddd19d4e6e1f` create `7a59b26fc1a692c262b4e46a8f882551`, grant `61ca0fc824c70a4c1f0d12a4005bd16a`. Running delete `be6d0188f4a0c5c3fb9b17a853338c52` SUCCEEDED while the grant was still CONFIRMED. That is the existing dependent-delete cascade, including an internal stop. Inner inspect L0 `3acdbec5392bb2cd87e79bfd23cc9456`. Native C absent L0 `28d655013c73164cb28fb79d1782585e`. Helper expected `DELETE_REQUIRES_STOPPED` before revoke.

## Third matrix helper PASS

Helper `scripts/pr333_d1f5_a5_matrix_r3.py` `c635de8f1475c7d27e47e5b3baffa4249f51d96635dbfaf64869e88c864223cb`. Delivery L0 `1c7e8ef6e10c0220a9dfa5a457d6700b`. Hash verify L0 `2d0911d5aecebd2d519badd798704928`. Run L0 `c01e266e76740a043b2514dda047b72d` guest exit 0 `PR333_A5_MATRIX=PASS`.

Pair A `4a874351-19c5-461c-aeb5-97aeb751aed7` `10.136.199.110`, B `587312ac-9eaf-4d1b-9e4f-00f95d753ee8` `10.136.199.129`. Creates `4a2bb77ad3c2536aefa679b3eceff770` / `a3fa0549577673057c86b494f7617ad3`. Pre-grant denies both directions. Grant `222531502eaba717e16b048e634dbf5f` CONFIRMED. Approved TCP/UDP succeeded; reverse initiation denied. Live holds OPEN. Revoke `35aa6799cc8dc17c42da612f163d9dc6`: holds DROPPED; fresh TCP/UDP denied; row REVOKED.

Regrant `f85d5e2d8f1b729a8157a448800454e2`. Internet off `bde9a7f06337cefeb691869a7549dad8`. WAN-off `195a05ff877c611765cc876ff6d569f4` exit 7. Granted UDP with internet off `faed316ac6f232c0edc33dccde633886` exit 0. Internet on `40f96911366b950f07f3170fee7ab92b`. WAN-on `78895df6e2dd9d646cc950483812de49` exit 0.

Concurrent restart B `f984e027e6507f94d59dbab121de7928` and update A `0d2e24b7bc834b9a1f2ca6afd35d4838` both admitted and SUCCEEDED. After restart, granted TCP/UDP still succeeded.

C `60003a48-d570-40a1-9b83-6c89ad51d664` create `9069ae6c3d29aeae83e4a37336c8c4f0`. Grant C `3e4de2c2aebd2851009a0fccf72716ab`. Revoke C `55499d16bce6bdd7288e565c61a92f94` left C REVOKED and A→B CONFIRMED. Running delete `85920ca190b995d4d1ec0158164cf35b` FAILED `DELETE_REQUIRES_STOPPED`; C remained RUNNING. Stop `45abbc94a33b642c183eb48d565aba4c` left Status STOPPED. Delete `962f6b9bd2bf046340790fae4e43b4fc` SUCCEEDED. Native absence recorded. Final revoke `e0d6ea7c70a195011c3f50b0418581ef`; final deny exit 7. Cleanup deleted A/B. Isolation pair retained.

## Concurrent delete PASS

Helper `scripts/pr333_d1f5_a5_concurrent_delete.py` `6c2750643537e35ef78f2831eaa0b7ea2bc85d3dc5249284a154a2acb008cd93`. Hash verify included in L0 `ed70b82c5bddd36e05cac168a7cb179d`. Run L0 `9744b18f05ca9f9b19f09c07e042330f` guest exit 0 `PR333_A5_CONCURRENT_DELETE=PASS`.

Pair A `f8b6e9ba-ecc9-4350-9604-4ec95d0002fc`, B `0c763e46-dbd3-493a-b065-6a87bd787baf`. Grant `fc94450076fe06eccae5c15a90b531ae`. C `d44cc238-d43d-4102-b9a2-1da783ea8ebd` create `d3264d13b362feab0a5eb3b9243fc9d0`, grant `1abb077fe0ddd06d27e39f2d193ba07e`. Restart B admitted `0fe4ac651f370f4c275552741d191bca`. Overlapping delete of C refused `RESOURCE_BUSY` / `NOT_ADMITTED`, pointing at the restart original. C remained RUNNING. Restart original later SUCCEEDED. Same delete key retried after `NOT_ADMITTED`: delete `69986a95ef25be9fe54b288fc783b8e0` SUCCEEDED; C ABSENT. Unrelated A→B grant still allowed. Cleanup deleted the dedicated pair.

## Cleanup

Post-A5 inventory L0 `ff689868d8a120c711eea1c3d63c4222`: binary still `95fad942…`; receipt unchanged; helper hashes matched; nested Boxes only retained A2 pair Running `10.136.199.147` / `10.136.199.125`. Lab retained Running. Isolation pair retained.

## Verdict

A5 directional grant, reverse denial, live TCP/UDP revoke, internet toggle under grant, concurrent restart/update, stop-before-delete after revoke, and overlapping delete `RESOURCE_BUSY` distinct from `DELETE_REQUIRES_STOPPED` are **PASS** on d1f5cb76. First two helper FAILs are retained. Granted running delete cascade observed on r2 is recorded separately from the post-revoke stop-before-delete PASS.
