---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A2 isolation on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a1i` UUID `c93a043a-fac1-48bb-b67a-ed19e64e38ac`, L1 `10.249.1.79`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`, digest `94e3a680707bd0d34aa3d3bdc5c525e8b36a47b4813ba6a3af6f7e83ebce1a6a`, Gateway4 `10.171.71.1/24`. PR remains draft.

## Delivery

Pin `d6fba0581f6f65b41b57594585df2149` matched the installed binary. Helper hashes: isolation `c7e3db0381923e0bf7578c6ef944733d1822ef8c503af23797578387c8ed4f67`, IPv6 `2754a49d054607425ccef5cb298a9213b7e912734dec772dce3ad283d2bece17`, reuse `5e0e8e7465ca46d0252bba9a54db1965ea4fb2134dd6eab4a4ee0f95b903aee2`, guest stop/start `a0dfe545927b570b24506180fcd80440fd8cf36eafaff4d98b4bb2fa0e5c4afe`, Incus restart `4bac823639222edd9eb1a73ae51d26db9401bf75682e2b388fbbb2baf3f3682e`, mcp_testkit `3b00a57d075fb08590a3e174bc8a374ccdd0bb38ff235144e188c05560409ba1`. Hash verify `1aaa165a177ae3542ad397e09110d7b2` and restart-helper verify `8b568f8718e4553814630ec50a75a936`. Token `7661b004031d1da9b007c1496ed64dd0` PASS. Image `0df115a4dd5b89cf8bd484186a287d47` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`.

## Results

IPv4 isolation L0 `95338486de30e88f67992a626ca81e6c` guest exit 0 `PR333_A2_ISOLATION=PASS`. Pair `pr333-a2-a` `bae69451-516b-4db2-97c4-bb039ce5d003` `10.171.71.153` and `pr333-a2-b` `375b6ef0-59cd-4206-9b25-b0685fb87e4a` `10.171.71.32`. NIC filtering and scoped ACLs present. Peer HTTP denied both directions.

IPv6 isolation L0 `480419bda257c629b829e39e1ddcbf69` guest exit 0 `PR333_A2_IPV6_ISOLATION=PASS`. Addresses `fd42:ab17:d783:3ec8:60c7:c2ff:fecc:3092` and `fd42:ab17:d783:3ec8:1c3a:ddff:fec6:3aad`. Local IPv6 HTTP succeeded; peer IPv6 HTTP denied both directions.

Reuse L0 `bb3bb1021e3e32823bfc5de3362a0b58` guest exit 0 `PR333_A2_REUSE=PASS`. Old UUID `bad72838-2a98-4300-a056-ec7eef4634bd`, new UUID `7b86474c-74d0-4cf6-83e0-d9cad337238e`, pair B `75d4c8be-4021-4024-93fe-91dc5661e65e`.

Guest stop/start L0 `1f6640a746380c5b97433e67c4948993` guest exit 0 `PR333_A2_GUEST_REBOOT=PASS`. Helper stopped and started `pr333-a2r-b`; peer denial remained.

Nested Incus restart L0 `70ea03240b212f059d09482f4be831c1` guest exit 0 `PR333_A2_INCUS_RESTART_ISOLATION=PASS`. Isolation pair IPs unchanged. Lab Box was not rebooted. A7 parent was not rebooted.

## Verdict

A2 default isolation, IPv6 isolation, name reuse, guest stop/start and nested Incus restart isolation are **PASS** on this pinned build.
