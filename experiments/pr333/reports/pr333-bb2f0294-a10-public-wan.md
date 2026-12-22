---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A10 public WAN and nested churn on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a10x` UUID `bb40c2b9-4cb5-4811-86fd-ea315fbc5edb`, L1 `10.249.1.124`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. PR remains draft. `pr333-a10-l1v` was not changed.

## Install

Create L0 `3c931ce39b92a6284f23d9bfd9e7328d` SUCCEEDED. Nested setup `5ec739e465b0384864c793bcb2279454` `PR333_NESTED_HOST_SETUP=PASS`. Candidate hashes matched. Public install helper hash `d7835f7a5f65e60b3bd06e0585ada2931df80973ad9229b77e5ae73e1ec9c7bb` mode 755. Install L0 `3803672ee456779fed3dc50941bd5c1e` guest exit 0 `PR333_A10_PUBLIC_INSTALL=PASS`. Digest `e9e23c446eebedf33a9ce2d0e27c80438f485a9407918f4656f3c8983b280eaa`. Uplink `eth0`. Protected prefixes unchanged. Gateway4 `10.241.111.1/24`.

Image L0 `fda605500db663db97030222d21bd2d7` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Token `c458b5bb1b93944b6c689d95597f331d` PASS.

## Public WAN IPv4

Guest helper hash `9187263d6feeac98b071e78aa6a96ae33092b32781b135c39268a3a3ab2f75b5`. Guest create L0 `e2e45a3463c739b0c7c40f1e3191d105` `PR333_A10_GUEST=PASS`. Nested create `8e0406f17789b3c31bfcc118526e5cf7`. UUID `f76b5b95-4b22-4247-b092-76b8fe125610` `10.241.111.115`.

WAN helper hash `89245fa7e534baf0b599f709d469e54a40383e1c743cf6c18f4a0c2070284f4d`. Route check hash `777e3969b105857fd9a91eb7e4b1c5a11e382a75b20fccc7fba7d159223bc7e1`. WAN L0 `f2a58362c53d99a5a63e1e9874a9d9d7` guest exit 0 `PR333_A10_PUBLIC_WAN=PASS`. Public `example.com` pinned `172.66.147.243`. Route `REVIEWED_EXIT eth0 FORWARDED_ROUTE eth0` `EXIT_MATCH_ROUTE_ONLY`. L1 HTTP 200. Internet on nested `afdd0b803a499a9a1138b1e980dc9201`, guest on HTTP 200. Internet off nested `4e04e7ac6091c78c5b7da4131ddbc5f0`, guest timeout 28. Protected `10.249.1.1` timeout 28. L1 during off HTTP 200. Internet on nested `4320f39e0ffcbfee013e111897cd181e`, guest HTTP 200. tcpdump was absent on this L1; packet capture was not collected.

## Nested churn

Churn helper hash `90c6f68fcc9988c4b61e84ad38568cf662e8a3980504eb0c54d39d6d80b222fc`. Churn L0 `c0704b2fd674f811521bc883378610d2` guest exit 0 `PR333_A10_CHURN=PASS`. g2 create nested `6717f97a191f2ea38c908e158362e1c7` UUID `25dc116a-607c-4ccb-9200-82e9aa854c53` `10.241.111.242`. Foreign `pr333-a10-foreign` `10.48.190.201`. Pre and post churn: g1↔g2 and g1→foreign ping 100% loss; local HTTP and guest WAN succeeded. Grant nested `381002eb740d095814c7cbbba8d2d180` allowed g1→g2 HTTP; reverse exit 7; revoke `1a39a38c49430a1f23e18ec38753280c` then deny. Stop `cc663c1ef34097b5a1854489140eb496`, start `4ea223074da7b6df53e82cce8750ea62`. veth `vethdd5d02d7` → `veth1d260911`, UUID unchanged. Peer left REVOKED. Foreign guest remains on nested default project.

## IPv6

Probe L0 `2f300149da3dccb670fac5e8eb5c405c` guest exit 0. L1 default IPv6 is protected `eth0` via `fe80::1266:6aff:fe63:aed8`. L1 `curl -6` example.com failed exit 7. Guest has nested ULA `fd42:1212:798e:549b:d85b:b8ff:fe16:11c8`. Guest `curl -6` example.com timed out exit 28. Public IPv6 remains OPEN independently of the IPv4 WAN PASS.

## Verdict

A10 public IPv4 WAN on/off/on and nested IPv4 churn are **PASS** on this pinned build. Capture is OPEN because tcpdump is absent. Public IPv6 remains OPEN.
