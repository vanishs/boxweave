---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A2 installed checks on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Receipt `/root/pr333/a6.receipt`. Nested lab Box was not rebooted. A7 parent was not rebooted.

Helper delivery L0 `88d063d4abcd16848f4afd1236222215` and `fa9ac5e043e24ee5339dbc3ea4113e94`. Hash verify L0 `f886953ff8ef481ed9a185ec0872c8db`.

## IPv4 isolation

Helper `scripts/pr333_d1f5_a2_isolation.py` `f419eb02524ec6d1f01753867ead82777f620c0d8f0c67a1073634e036880654`. L0 `84dedf1f1865ae96037ca255bbbb3cc8` guest exit 0 `PR333_A2_ISOLATION=PASS`.

Pair `pr333-d1f5-a2-a` `0bbd2ee1-37e0-4c4c-a6cf-2ed76fc08d9b` `36:66:66:28:32:a3` `10.136.199.147` and `pr333-d1f5-a2-b` `b60e5cbd-f4c4-4a05-945d-a299240a3333` `ce:3c:28:41:97:5d` `10.136.199.125`. Creates nested `30ecc33567940e5bf7906844be477653` and `92c5d23e5e6028e33390d05a2c184057`. NIC filtering and scoped ACLs present. Bridge ports `veth4f9a8b12` and `veth8383f1b3`. Peer HTTP denied both directions.

## IPv6 isolation

First helper `scripts/pr333_d1f5_a2_ipv6.py` `82b7b3b2fa1e54f787bed1da071fd8c81ec57d769387e8637b66417979a89b48`. L0 `df449fbf62e2cf884930b1104614b14f` guest exit 1: local probe `pr333-a2v6-local-a-20261222d1f5a2v6` exit 8 because the helper inspected a single 256-byte recv. Original was not replayed.

r2 helper `scripts/pr333_d1f5_a2_ipv6_r2.py` `590a8c4a5724d2f703a8116ea8f2bd7258010f513cafe29692468b6f512c55bf`. Delivery L0 `913c7d27b76cb8095ba1ff7edb3aaf81`. Hash verify L0 `5bdf749e8a7781a7479ee5d52d631bcb`. L0 `0fb0e3a290feeb980a804d1d432e4e82` guest exit 0 `PR333_A2_IPV6_ISOLATION=PASS`. Addresses `fd42:d59b:df59:c8e5:3466:66ff:fe28:32a3` and `fd42:d59b:df59:c8e5:cc3c:28ff:fe41:975d`. Local IPv6 HTTP succeeded; peer IPv6 HTTP denied both directions.

## Guest stop/start

Helper `scripts/pr333_d1f5_a2_guest_reboot.py` `96fa2acd8111c7a4384a84dc0cf6242d81a0a1b2cdebfe3fd7cd860db2156269`. L0 `b287a95a71bcf59220743c57f5b35deb` guest exit 0 `PR333_A2_GUEST_REBOOT=PASS`. Stop nested `d09183f1f166be8e93953e4ca3ed2157`, start `d10a371f183c597242dba55df53c7510`. IPs unchanged. Peer deny 7/7.

## Name reuse

Helper `scripts/pr333_d1f5_a2_reuse.py` `8d860ff075e48bdfdcd09b15b9173e7cce50a976016c0eb9a0e86f54dfa6a3fe`. L0 `83c5f8c273a75b9c6572d13f404e4634` guest exit 0 `PR333_A2_REUSE=PASS`. Old UUID `38c8596d-e4e5-436e-9af3-81cc2fb991f5`, new UUID `b2e53b29-c886-4be1-85c4-cb16af4a9bb6`, pair B `263ba978-4fab-445d-819d-1569f6d326a6`. Dedicated pair deleted. Isolation pair retained.

## Nested Incus restart

Helper `scripts/pr333_d1f5_a2_incus_restart.sh` `f8a210a7e415789d847f143e462775f521dce307cc73765f182ed97f75a7bf0e`. L0 `c745fa57eaf2a5df6998c07384e70ea0` guest exit 0 `PR333_A2_INCUS_RESTART_ISOLATION=PASS`. Isolation pair IPs unchanged. Lab Box was not rebooted.

Post inventory L0 `1aba87122a938f4ce2458bde496fdf2f`: retained pair Running; reuse names absent.

## Verdict

A2 default isolation, IPv6 isolation, name reuse, guest stop/start and nested Incus restart isolation are **PASS** on d1f5cb76.
