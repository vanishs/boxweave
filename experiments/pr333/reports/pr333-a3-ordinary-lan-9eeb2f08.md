---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 ordinary LAN on 9eeb2f08

HEAD `9eeb2f088716a7995a45ca572ae9bbedfbacebf4`. Lab `f3a42357-954c-4dcc-bb1d-dd9319be5b47` `pr333-a3-l1t`. Candidate 1.8.10 binary `fd9a220df6d2b781dc1a094bf117d0603da9f845b9626335bcd7bd0a3d911031`. Full matrix: `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`. HOLD, draft, no merge. UNKNOWN untouched.

## Setup

- Create `ba02ccad1691447f405b65358f20beed`. 4 CPU / 8192 MiB / 32 GiB, nesting true.
- Native-plan `34d24879328b539847d6a0b3e7342d66`. Native-bootstrap `ec95adb5fe37e63c600cbd2d185691d0` `new-daemon-ready`, Incus 7.8, no `incus admin init --auto`.
- Ordinary-LAN start `3b553a728ebc31b1fe10e2b0753e91f1`. Pin `571cb05764ab783935c03b64667b62877120521e2376a48c68312f46e2b952d8`. L1 `PINNED_HTTPS_OK`. Route `192.168.254.2 dev s25s6host src 192.168.254.1`.
- Install `3fc291905f9bf09c504659b8d2845b7f`. Uplink `s25s6host`. Protected `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64`. Digest `d0eb8527c99e1cee5ead74e8001fc931da1fc63b8b422282f1306f7779cfaf11`. Table `bw_lan_06fe7546881abc2d`.
- Guest create `4b321f7bc038288efb1aee8fadf763d1` UUID `2334ce31-bfdc-40fb-b2e2-26ed4da63b10` IPv4 `10.243.202.101` veth `vetheca25113`.

## HTTPS on/off/on

Helper r2 `67e8ca67ca12b0ba2c7db2e530f4db3e` `PR333_A3_ORDINARY_LAN=PASS`.

| Sample | Operation | Result |
| --- | --- | --- |
| Internet on allow `192.168.254.2` | `4dc8e55f5fd1a2dd5f65afdc4396a869` | `PINNED_HTTPS_OK` |
| Internet off | `52eb52fcae5dcbe795551531a7dc5994` | SUCCEEDED |
| Internet off deny `192.168.254.2` | `f8f7acbea6e291b68103786665ef1972` | `TCP_UNREACHABLE TimeoutError` |
| L1 allow during denial | host helper | `PINNED_HTTPS_OK` |
| Internet off deny `10.249.1.98` | `aac8fecbae7fa780d7d8630a7697bd19` | `TCP_UNREACHABLE TimeoutError` |
| Internet on | `61c81d367a4f0f8d11eced661c94fa3f` | SUCCEEDED |
| Internet on allow `192.168.254.2` | `2af6f477d8c5c7dd1de6a40236a3d16c` | `PINNED_HTTPS_OK` |
| Internet on deny `10.249.1.98` | `48ba9aa37c4c71a909cc9a1c524d7db8` | `TCP_UNREACHABLE TimeoutError` |

First helper `ee925d36dbc9af7f03a75eb4ce43f9ba` already got guest allow `4c2170e91ff596dff9023f51a3c2b197` `PINNED_HTTPS_OK`, then failed because inner output is `content_base64`.

## Capture

`db3231dd81c60805f5cff28c3707f950`. pcap `/root/pr333/a3-s25s6host.pcap` sha `69cfd88e923690c3ef59da0d720d15bb8fb181139744c6a96f2ef9d217258ab2`. 45 packets. Three completed HTTPS flows at 04:50:03, 04:50:11 and 04:50:18 UTC, all `192.168.254.1` ↔ `192.168.254.2:8443`. Guest traffic is NATed to the L1 ordinary-LAN address. No SYN reached `s25s6host` during guest denial.

## Coverage limits

This is a private routed namespace with a real installed guest. It does not establish physical LAN, public WAN, VLAN or IPv6. WAN TCP `03620aa69eb7ba7bc6d59c0fdf7fb01a` to `1.1.1.1:443` timed out; the runbook forbids redirecting real WAN through this fixture. Historical A3 internet/bootstrap rows remain on the 1.8.6 packet lab.

Responder and guest retained. Fixture not torn down.
