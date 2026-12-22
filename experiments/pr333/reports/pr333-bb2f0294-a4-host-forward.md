---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A4 Host and Forward on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a1i` UUID `c93a043a-fac1-48bb-b67a-ed19e64e38ac`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. Pair `pr333-a2-a` `bae69451-516b-4db2-97c4-bb039ce5d003` and `pr333-a2-b` `375b6ef0-59cd-4206-9b25-b0685fb87e4a`. PR remains draft.

## Delivery

Helper hashes: host `a5897e497785d4f309e069ac5f9c5e725b0278b8d8be847c5cab30cdda90be97`, forward `d3ddb85ef1db7ccca84ad7b6781f869e45577b44d1841a92b0157e4f143146a2`, host_r7 `36b9d5181a80272f4ffedbdad63252ed05f3f41f48564a845511fc6fad0f94cf`. Hash verify `2362438bc8ad4dd15f0a4711831cf3f6` mode 755.

## Results

Host isolation L0 `c98e0256bded6e5b422d9016a7b93dcc` guest exit 0 `PR333_A4_HOST_ISOLATION=PASS`. Bridge `10.171.71.1` port 18090. Both Boxes denied TCP loopback, TCP bridge and UDP bridge.

Forward/IPv6/metadata/extra address L0 `b0fbb697922abeeefca6efa240967610` guest exit 0 `PR333_A4_FORWARD=PASS`. Forward create `031c0ba47e343b3088a1db9cb30e3b2e`, delete `5059e40d5953470a5e19a589559e16b7`. Dummy interface was confined to the nested lab.

## Verdict

A4 Host isolation and authorized loopback Forward are **PASS** on this pinned build.
