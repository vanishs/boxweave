---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A6 installed reruns on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed lab identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Empty lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Project VLAN/route/UUID policy was not relaxed. Between-read VLAN, route and incarnation injection remain unobserved because native/project policy refuses the mutation. That gap is recorded, not waived.

Default image import L0 `23457fd687ba5bd263c6f10a3acc89ba` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Helper hash verify L0 `b8a2094a2d6e1d9967fd0a53e87c9f7f`. Receipt mode 600.

## Unexpected foreign port and unrelated churn

Helper `scripts/pr333_d1f5_a6_unexpected_port.py` hash `e0cba4d8dd76e8a5a0681e50a20cadc927253dbb038570162868d275db318719`. L0 `c5074c763ec788f697fbd3375008aa9a` guest exit 0 `PR333_A6_UNEXPECTED_PORT=PASS`.

Keep Box `7bdd1981-4b00-41b8-9105-a54c71022fd8`. Foreign create nested `2ec73d956474f8695f1d31a855147a2c` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`. No probe Box appeared. Clean create nested `d16dcbb97729ed3ded7951044f4f54ca` SUCCEEDED. Unrelated project `pr333-unrelated` churn restart nested `38c6e543da3bcff9302aab16453e8377` SUCCEEDED. Probes deleted. First project-delete stderr `Project not found` is the helper's pre-create cleanup of a missing project.

## Handoff foreign port

Helper `scripts/pr333_d1f5_a6_handoff_port.py` hash `e3a6ea7952ced2477202247e41b6c79700088bd876f6c359c12d2637946337fe`. L0 `40005a3fc260ea2e40f835851febb4a7` guest exit 0 `PR333_A6_HANDOFF_PORT=PASS`.

In-flight create nested `d6dbd9706b7bc1afd265885b027e08a4` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`. Box absent. Clean create nested `e67e6f86d052adfc6f034e25b0a3601c` then delete.

## NIC, VLAN and IPv4 drift

Helper `scripts/pr333_d1f5_a6_nic_drift.py` hash `665a4551cd529151b058e83236e4dd861e7b7f80c76d950d6fbca2bb918a6ae5`. L0 `d09519d6bf62e30b52842b390e7b2151` guest exit 0 `PR333_A6_NIC_DRIFT=PASS`.

Probe `d73a420e-a763-4078-9e6d-5c4d14a79768` MAC `56:4c:a9:16:d6:eb` IPv4 `10.136.199.51`. MAC start nested `5e5fe0f86fbc053ddb665738d6cac380` FAILED `LIFECYCLE_PIN_UNVERIFIED`. VLAN set refused: `Setting "vlan" on network devices is forbidden`. IPv4 drift `10.136.199.2` start nested `028974defb207bb2efa5ba8bfea2ef37` FAILED `LIFECYCLE_PIN_UNVERIFIED`. Restored start nested `f1ae7d8facf73e02756edf7b396f66f0` SUCCEEDED. Probe deleted.

## Route and incarnation

Helper `scripts/pr333_d1f5_a6_route_incarnation.py` hash `41bed6c2d96c037ecb0610be6c5590f2ec955985468909f773a0d5e0776fa518`. L0 `faee14d5afbb1f85d1228fbdab42437b` guest exit 0 `PR333_A6_ROUTE_INCARNATION=PREVENTED`.

Probe `11b84815-febb-4f33-aa9b-28135e0af143` UUID unchanged. Route set refused: `Route "10.0.0.0/8" not allowed in project`. UUID set refused: `Changing "volatile.uuid" ... is forbidden`. Restored start nested `27e4e88febf189ac3a111cc9b4922c89` SUCCEEDED. Probe deleted. This is native/project prevention, not between-read injection PASS.

## Peer retention

First helper `scripts/pr333_d1f5_a6_peer_retain.py` hash `e7d2986b975f1a47c2d4500a71220c22423bee9fad65f5077a43f5a233c6b63a`. L0 `01dd566637e513923f7fb2d375d3af99` guest exit 1. Packet and identity checks completed and printed `PR333_A6_PEER_RETAIN=PASS`, then cleanup reused the in-test stop key and Delete `4db94211d6af4b99a158e3d75a965f46` FAILED because A was still running. Original was not replayed. Pair `79b64237-1688-4a7b-937e-5080cbc73600` / `800590fd-1bcb-447f-ac63-8ecddfd27ced` left running.

Cleanup helper `scripts/pr333_d1f5_a6_peer_cleanup.py` hash `99a15cf1c9df7beabca028047c5b495c1dcbc9935692f5e69f16b7ae10971381`. L0 `d9bc72cb5f196cf4f0115be3db98d378` guest exit 1: second revoke nested `8afe2198b2c8ac383480ce24836b1565` FAILED because the first helper had already revoked. Original was not replayed.

Cleanup r2 `scripts/pr333_d1f5_a6_peer_cleanup_r2.py` hash `9e145ca5e4afc6484180ccb0c6d9b1c0946bb30de25cb4b48842def205e0254e`. L0 `67ca4a895971a31c1d8158de45bf3fec` guest exit 0. Observed REVOKED row from nested `a92b6466326598ba739353481198693c`. Stop/delete both leftovers. `PR333_A6_PEER_CLEANUP=PASS`.

Retain r2 `scripts/pr333_d1f5_a6_peer_retain_r2.py` hash `0e10c7de02ccf97fbe288b217750d5947d37d5c2bd615d167002c89ebf608134`. L0 `cfef61e99b6352d85efa7f82861c23b3` guest exit 0 `PR333_A6_PEER_RETAIN=PASS`.

Pair `pr333-d1f5-a6-peer-a` `3d5b7006-d5dc-4cf8-9139-87a91338553c` `3a:d6:53:7c:0c:1b` `10.136.199.25` and `pr333-d1f5-a6-peer-b` `e2aefe3d-7e9b-4348-9d30-1f53f89dbd4b` `7a:ef:6c:af:14:e8` `10.136.199.115`. Grant nested `f58fbb0a8d8c350d2ff26233b35935ae` CONFIRMED.

Baseline A→B nested `5f92be68f3290bcfdc6658c5aac4a978` `TCP_OK PEER-OK`. Reverse nested `afd2b59183694d32d8e13621859c90e6` exit 7 TimeoutError.

Stop `b2e1d6b617ce8709079f1080b609cd70`, start `823825f4eb6b72e2d35424b48ef290dc`. UUID/MAC/IPv4 unchanged. Grant remained CONFIRMED. A→B `ec19a34e92b924cceed9377b7a69791b` `TCP_OK`. Reverse `4a8f7812ee3b1cd1c0fa18cc9f8bd0db` exit 7.

Restart `2536fef258b13dd879d13b5b114ee3c9`. Identities unchanged. Grant remained CONFIRMED. A→B `c4d3c03a6ca812646024a59b6c5dae02` `TCP_OK`. Reverse `334bbb59ae5dcfd7694079978a9e631b` exit 7.

Ordinary stop `213391b343ae52bb7b9a394687132352` then start `bb4bf14635dae50bbbaab408690ec7ae`. Cleanup revoke `bad9fe03dee51aa818f643a51929bcfc`, deletes `b0f29ef2e09cb4d70cc1415e1854bb6b` and `f10204d431865e7b9dad32b2555c34e3`.

Post-phase inventory L0 `c4f32c6d33948be9534b884b8c6b395e`: nested boxes empty, no foreign veth, only `default` and `user-1001`. Lab retained.

## Verdict

A6 installed unexpected-port, handoff, MAC/IPv4 drift, unrelated churn and Peer retention: **PASS** on d1f5cb76. VLAN, route and UUID injection remain **PREVENTED** by project/native policy. Between-read injection of those three fields remains unobserved.
