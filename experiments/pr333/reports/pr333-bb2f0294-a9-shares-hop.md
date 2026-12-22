---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 Shares/revoked hop on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a9p` UUID `ed88eefc-4939-45c6-b5b2-492844b08e97`, L1 `10.249.1.117`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. PR remains draft. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` was not unlocked.

## Seed and hop

Nested setup `825e17e7a241652662d72e2963df332a` `PR333_NESTED_HOST_SETUP=PASS`. Unattended install `5bc460684266978262d62f3c1eae78dd` `PR333_A1_FRESH_APPLY=PASS mode=unattended`. Post-install pin `09bc6cfe1f2bcdd992a401b46673588f`: binary `e146e948…`, digest `78f013876b09434e62fe1cc0f77613dbf4cc644a4fd48ee1ec39b7205cf04d45`, Gateway4 `10.251.122.1/24`. Token `9bb0cd160832694a1c0e392b22d55dc4` PASS. Image `95cbae57554d0f98a760309dff849dff` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Fetch v1.7.1 `309c97698cd908801bcf01cc0ebfe061` PASS.

Seed `5d79186e439833db7371c6c84f56594f` `PR333_A9_RETAIN_SHARES_SEED=PASS`. Nested create: ga `ed191a299d7ce1d2d195187892bff170`, gb `be73133304186444b1273bb3867832f4`, ra `8f916ec27fcf051b168dfe57ba9a23af`, rb `9842aa6e85a783ccb0483baef734bb57`. Grant `83d15db38ea386fb374a71594b8a2cec`. Revoke `94ca57cd2eed68b6e9962d243cb891d6`. Stop `74b769e1472365feaf12d53d7f525471` PASS. Inventory `324e2dbe2c62f42507cd8b395c1e937e`: ga `04c027ad-06ec-4f1f-a6d7-7d630faf802f`, gb `d821545f-632d-40ad-bbb1-0d2970edf9af`, ra `36f2465b-4105-46c1-8f3a-346ec2dc9bb2`, rb `df3ecce3-757a-43fe-8a66-73a8cb4143a3`, all STOPPED, autostart false.

Roundtrip `a371fccea012c55a60e0c2a0465c8808` guest exit 0 `A9_LEDGER_ROWS_UNCHANGED 4` `PR333_A9_RETAIN_ROUNDTRIP=PASS`. Digest after re-upgrade `9769481cb22fec24a264187aa5875f518f0cc9a067b3284386d89808471b76b0`. NativeReview changed; Gateway4, uplink name and MAC unchanged.

## Post-hop packets

Packets L0 `41dd599b99957164a12785cfb2d60369` SUCCEEDED guest exit 0. Nested starts `d8d83ae34b610e4bf5e629aa0f65c886`, `25d8992dd36bba3ef7607e88a0f8afb6`, `cdbc9c9e7ca539bc022aa04dbd90d70b`, `fa33f94cd272d958bbfad12c2c68238f`. Addresses: ga `10.251.122.182`, gb `10.251.122.82`, ra `10.251.122.178`, rb `10.251.122.247`. Same UUIDs. `PR333_A9_RETAIN_SHARES_PACKETS=PASS`.

Post-packets pin `5e5f504174cf55c193a6476d6d42bf40` guest exit 0: installed binary still `e146e948…`, commit `bb2f0294`, digest `9769481c…`, Protected prefixes unchanged, Gateway4 `10.251.122.1/24`. Four retained Boxes RUNNING.

Ordinary MCP stop after packets `db7064ce47f789f7953a16ed3d9b68b8` guest exit 0. Nested stops `cf2fa85a084317701a0f51f498fcf00f`, `9617d29e0d41114b5d3461ddfbde0d56`, `f846563cf59a07249fdc8c7b084c3619`, `69d359a174662fd89a295b5d0e5af320`. Four Boxes Stopped. `PR333_BB2F_A9_POSTPKT_STOP=PASS`.

Retained Forward/Peer hop and historical runtime are recorded in `internal/pr333-bb2f0294-a9-retain-hist.md`.

## Verdict

A9 Shares/revoked hop and post-hop packets are **PASS** on this pinned build, with a digest caveat from NativeReview. Retained Forward/Peer hop and historical runtime are PASS on separate labs.
