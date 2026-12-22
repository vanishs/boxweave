---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 routed IPv6 on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Nested lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Installed binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Guest `4d8599c9-17c9-4cf1-b1fb-dae51ffa9c65` IPv6 `fd42:7b98:31ab:5bee:9435:1dff:fee4:fcdb`. Sibling `78cdabd2-94b5-41e0-8c0f-6e59206f3eae` IPv6 `fd42:7b98:31ab:5bee:a8a7:beff:fe29:1f6d`. Fixture IPv6 `2001:db8:25:2026::2` in `s25simwan6`. Pin `5265642f0abc7c4c1ee13b38de0f037c20b5d0bac27493762fef5c0d58f2a3ac`. PR remains draft.

This is routed documentation-prefix proof on the existing simwan6 fixture. It is not public IPv6. L1 `curl -6 https://example.com` failed with curl exit 7. Default IPv6 on L1 `eth0` remains protected `fd42:13bd:c9f1:24a3::/64`.

Earlier bb2f0294 OPEN recorded only public `curl -6` failure and did not probe the simwan6 IPv6 address. On this d1f5 lab, guest ping6 to `2001:db8:25:2026::2` succeeded (`1f096427edcec47317fccf1ff4b82dd1`), and guest HTTPS to the existing simwan6 witness on port 18479 returned `S25_SIMULATED_IPV6_WAN_HTTPS_OK` while Internet was on (`b57d29d785d148f59c5033d9efa5e99e`). Port 8443 IPv6 was unused until the helpers below started a pinned responder.

## Fresh IPv6 HTTPS on/off/on

Helper `/root/pr333/pr333_d1f5_a3_ipv6.py` hash `5d6ba3088b509a0f455846208a188e4cf0a0f5c40a4637b360c9b2ea650af874` mode 755. Delivery `6b5afbf3e775c40940aa66c9e442475b`. Hash verify `1019d0c22cab87d579e4aa390c1898a6`. Run L0 `1596edf04b82996b3cda84e132399454` guest exit 0 `PR333_A3_IPV6=PASS`.

- Guest allow nested `caf00c973c84e98f85557324447e7b07` `PINNED_HTTPS_OK`.
- Sibling allow `3f9a12495a55fadf63d5796aeb10e9d1` `PINNED_HTTPS_OK`.
- L1 allow `PINNED_HTTPS_OK`.
- Disable nested `ebc25075e14c849b422e6cef0f6001ff` SUCCEEDED.
- Guest deny `a2c56e81263369285ae315045fee3dcb` `TCP_UNREACHABLE`.
- Sibling allow during off `3d6d0b60016c6f0e9acbb4a2ee61a46e` `PINNED_HTTPS_OK`.
- L1 allow during off `PINNED_HTTPS_OK`.
- Re-enable `d1bf46b20ff6fdd4135a326f76db6bf7`. Restore `100ee1948105c309accd7cd504f46cf3` `PINNED_HTTPS_OK`.
- Public IPv6 control in the same run: curl exit 7.

## Established IPv6 stream

Helper `/root/pr333/pr333_d1f5_a3_ipv6_stream.py` hash `442a8329aa477d4b956a45fea10b55ee83b926921406a3f98304284d47fc3cca` mode 755. Delivery `ab0e3c344c7f4d38df1c6306742989d7`. Hash verify `819d162e04d9b8495b9e6a3a16c78a1a`. Run L0 `3a293d81ce30bbb7990163497e0d78d4` guest exit 0 `PR333_A3_IPV6_STREAM=PASS`.

- Baseline before disable: L1 14, guest 14, sibling 15 STREAM_READ rows.
- Live IPv6 conntrack before disable: ESTABLISHED `src=fd42:7b98:31ab:5bee:9435:1dff:fee4:fcdb dst=2001:db8:25:2026::2 sport=58582 dport=8443` plus a TIME_WAIT tuple from an earlier probe. SHA `9938c201f9b70626b7fb191def02dce92f957f1ac9b1cc9af66a5bbe7a43e245`.
- Disable request ns `1797900360376215823`. Nested original `8caf48d1f698ee0068ea23abb8501c95` SUCCEEDED, created `1797900360448089478`, confirmed `1797900360908017775`, native `6c17f7a6-6a96-44a2-9808-800fb3f82fc2`.
- Conntrack after disable: 0 flows. SHA `8648d57f0408074ff3522cd5301ec8503de210fdc3f085b898ff10acc2abb301`.
- Guest last STREAM_READ seq 21, server `1797900360653628091`, 254.4 ms before confirm. Guest STREAM_READ after confirm: **0**. Raw guest reads after disable request and before confirm: seq 20–21, two rows. Guest STREAM_INTERRUPTED seq 22 at `1797900364658613488` TimeoutError.
- Fresh deny nested `2c2c013431da360c031adafff6fca964` `TCP_UNREACHABLE`. L1 allow during off `PINNED_HTTPS_OK`.
- L1 STREAM_COMPLETE 360. Sibling STREAM_COMPLETE 360. Re-enable `e39096e340f5b247f73375036700a852`. Restore `19e08f1111f5c7dbb611082c560952ee` `PINNED_HTTPS_OK`.
- Capture `/root/pr333/a3-ipv6-stream-d1f5.pcap` SHA `d500898f7e85776d06edd414ce32046216a687c2e78365ca7aceed356e130b3e`, 1560 lines. Capture is on `s25s6host`. Server writes 744.

Logs: guest SHA `7ded455b6f52e7454582efb5344b8f1a3c0528a10fa17b626cbb2c6876a6182c`. Sibling SHA `f98f0f906ef8efc41ae43d9b99978dd4197f3e550b627909be8d7f5e1d644a7b`. L1 SHA `9088234ed47afa4cf6459615a865cbba78d60154b3041a49c0dee067670174bc`. Server SHA `32ea4191c6b92e3f4dba6c84d541942b2bad351564508eb90331f062c236f01d`. Capture text SHA `5a6959b2883661aa8af747498c9989234d3f5e34e1221134e2cf36bf8cff9faa`.

IPv6 HTTPS test server was stopped by the helper. IPv4 ordinary-LAN responder remained running.

## Verdict

A3 routed IPv6 HTTPS on/off/on and established stream on this pinned d1f5 build are **PASS** from observed guest denial, sibling completion, L1 control, conntrack drain and restored HTTPS. Public IPv6 upstream remains failed with curl exit 7 and is not guest denial. A10 public IPv6 stays OPEN on the public-WAN fixture until that path exists.
