---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 public IPv4 WAN on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Nested lab `pr333-d1f5-a10x` UUID `4dca7da7-0444-480a-a4fa-4cb3c734b54d`, L1 `10.249.1.206`. Nested 1.8.13 binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`, commit `d1f5cb76…`, protocol `scoped-lan-v1`. Hosted CI candidate digest `f9b6bd0467d7d521020f93b679020768a86fdee27c312a617884bbf7bc377bae` is not this nested binary. Previous bb2f binary `e146e948…` is not credited as d1f5 proof. PR remains draft. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` left locked. `pr333-a10-l1v` UUID `38b98b7f-594a-476b-8100-d9917401ee74` remains Stopped and was not changed.

Ordinary-LAN A3 on `pr333-d1f5-a3w` could not prove public IPv4 because guest `curl -4 https://example.com` timed out on that fixture. This lab uses the reviewed public exit `eth0`.

## Install and guests

Public install helper `/root/pr333/pr333_d1f5_a3_public_install.sh` hash `1a42cf78b0ad4b39398d40da8886d4f6bb05f1b604dbc9fc378abe72d4bce125`. Candidate build L0 `d29ca36edb83fedbe481f49238e09360` SUCCEEDED, commit `d1f5cb76`, binary `95fad942…`, install.sh `b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80`. Install L0 `daf1f20be2e41f6caee7c7d3e13a1834` guest exit 0 `PR333_A3_PUBLIC_INSTALL=PASS`. LAN digest `fe245868dea0b6a6ce3582535e8aa1024c07589576532103c210cf1d142d54f7`. Uplink `eth0` Index 233. Protected prefixes `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64` unchanged. Image import L0 `824c7ddcfbb7b0ab2a727079b9de77d8` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Token L0 `79b1853024cbaeac7c4f2ba6e01f830d` PASS.

Guest helper hash `b283cabdc42360e3e5a960e021b73c81d8dd78966c6c8979ebf2159bf1c6b96d`. Create L0 `3e1b7274727ea3cd3718065c3c4fda63` `PR333_A3_PUBLIC_GUEST=PASS`. Nested create `6136ec7a67704f66454cf10986eea959` guest `pr333-d1f5-a3wg` UUID `0cc857a2-b7cf-42b5-930c-da6f3a9aca80` ready `d651178abb0e9654c0f49116b146a6ab`. Nested sibling create `11121f00b2dbb910f02f864a2c0b2d43` sibling `pr333-d1f5-a3ws` UUID `041a7914-a329-42e0-99dc-9fbcd5d7f0b7` ready `29290e40e88ee576b08b07691fb40949`.

## Public WAN IPv4

WAN helper `/root/pr333/pr333_d1f5_a3_public_wan.py` hash `8b62197bf8d431a04890b2cf3cac42137a144efc9f7456e7843a799411b21fe0`. Route check `scripts/lan_route_check.py` hash `777e3969b105857fd9a91eb7e4b1c5a11e382a75b20fccc7fba7d159223bc7e1`. WAN L0 `47190a046246909554b01a350daa7b0a` guest exit 0 `PR333_A3_PUBLIC_WAN=PASS`.

- Guest `10.109.208.115`. Sibling `10.109.208.116`. Public `example.com` pinned `172.66.147.243`.
- `REVIEWED_EXIT eth0 FORWARDED_ROUTE eth0 EXIT_MATCH_ROUTE_ONLY ROUTE_RC 0`. Route match is a prerequisite, not the packet verdict.
- L1 HTTPS 200.
- Internet on nested `6def5708a3742845ae60219722b0c296` SUCCEEDED. Guest on HTTP 200. Sibling on HTTP 200.
- Conntrack before disable: 1 flow `tcp src=10.109.208.115 dst=172.66.147.243 sport=43188 dport=443` TIME_WAIT.
- Disable nested `99721b4b6409f2e5ff02250145308f30` SUCCEEDED. Conntrack after: 0 flows.
- Guest off curl 28 timeout HTTP 000. Sibling off still HTTP 200. Guest protected curl 28. L1 during off HTTP 200.
- Restore nested `47f83ba3bd4696becd21edad25a5ab0d` SUCCEEDED. Guest on2 HTTP 200.

Post-WAN inventory L0 `3a29b2915d53a768061c02a9ccce5941`: still binary `95fad942…`, digest `fe245868…`, Protected unchanged, recorded uplink Index 233, tables `inet incus`, `bridge bw_pg_`, `inet bw_lan_`, `bridge incus`, `netdev incus`. Guest Internet restored.

## Public IPv6

Same WAN run: L1 `curl -6 https://example.com` `PUBLIC_IPV6_RC 7` `Failed to connect to example.com port 443 after 2084 ms`. This is missing upstream IPv6, not guest denial. Routed documentation IPv6 PASS on the ordinary-LAN lab is recorded separately in `internal/pr333-d1f5cb76-a3-ipv6.md`.

## Verdict

A3 public IPv4 WAN on the actual reviewed exit on this pinned d1f5 build is **PASS** from observed guest on/off/on, sibling control during off, protected deny, L1 control, conntrack drain and restore. Public IPv6 upstream remains **OPEN**.
