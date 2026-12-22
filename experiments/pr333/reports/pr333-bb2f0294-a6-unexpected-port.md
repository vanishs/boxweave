---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A6 unexpected port on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a1i` UUID `c93a043a-fac1-48bb-b67a-ed19e64e38ac`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. Helper hash `66fa6df7…` mode 755. PR remains draft.

L0 `35551f42e0e77a400cf658e5dc659987` guest exit 0 `PR333_A6_UNEXPECTED_PORT=PASS`. Create with foreign port `ddda1baa2d8a84419bbb4b786e382ad9` FAILED. After removal, create `895275c2c480545f6a0bfc1178b058d7` SUCCEEDED. Unrelated project start `c5e2b57f2351ce3d1ebda4e6cff74606` SUCCEEDED. Probe deleted `ce1c5122ccc91a592c40c8fe76e75b9a`.

Between-read VLAN/route/incarnation injection remains unobserved because project/native policy prevents the mutation.

## Verdict

A6 unexpected foreign bridge port is **PASS** on this pinned build. Peer retention across power remains the earlier PASS.
