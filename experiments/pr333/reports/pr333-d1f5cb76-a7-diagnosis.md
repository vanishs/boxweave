---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A7 extra-layer diagnosis and independent receiver on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. PR remains draft. Parent `pr333-bb2f-a7p` UUID `68c20b02-3462-48cd-b6e1-5cd2f9f76491` was started earlier for diagnosis and was **not** rebooted. AppArmor was not weakened. Failed nested init was not repeated. UNKNOWN originals were not unlocked.

## Extra-layer diagnosis

Logs L0 `fb2ab17cd22cc713068b5dd86f9de43a` and init harvest L0 `c43ebd4778ea9aa484c21bf2358f5b4f` after parent start:

- Parent ordinary LAN `s25s6host` is absent. Leftover `simwan6.json` remains. Ping to `192.168.254.2` from the parent is not available on this boot.
- Nested child `pr333-a7-child` UUID `ba5555bb-dbb5-47a8-a3be-3cd76c1a54dc` RUNNING with IPv6 only `fd42:4703:4d30:ab11:58a5:c9ff:fe36:c703`. No IPv4.
- Child profile `incus-user-1001_pr333-a7-child_</var/lib/incus> (enforce)`.
- Incus 7.8 daemon is active. Storage `default` dir CREATED. Network list has only unmanaged `eth0` and `lo`. No managed `incusbr0`.
- Current boot `2026-12-22 00:50:46`. AppArmor profile replace denied on child start, including `lxc-create` and related profiles. `dmesg` denied.
- Prior boot `2026-12-21 17:28:30`–`17:43:55`. `incusbr0` Link UP then DOWN at `17:38:53`–`17:38:54`. Incusd log: per-container AppArmor profiles disabled because Incus is already protected by AppArmor; image metadata fetch timed out.
- Harvest did not recover the original Dec 21 17:38 `apparmor_parser` exit 243 journal line. Historical L0 evidence from `internal/pr333-bb2f0294-a7-extra-layer.md` remains: `incus admin init --auto` failed `apparmor_parser` exit 243, Access denied.

Current service outcome: extra nested layer still cannot host guests. Parent ordinary LAN is gone after the earlier parent stop. Restoring that namespace was not attempted.

## Independent authorized receiver

Ordinary-LAN d1f5 lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e` still has `s25s6host 192.168.254.1/30`, `s25simwan6` present, ping `192.168.254.2` success, guests `pr333-d1f5-a3g` / `pr333-d1f5-a3s` RUNNING, installed binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Inventory L0 `cb4a237f3cd0535640474b586e10c4bb`.

This receiver is independent of the rebooting A7 parent. It is an authorized lab endpoint reachable from the d1f5 guest with Internet on. It is not a cold-boot A7 fixture.

Helper `/root/pr333/pr333_d1f5_a7_independent_rx.py` hash `17b2c020195dd3d1eafd4d20b3664e3f36eb15fbe319d4fa81491ea7f18dded3` mode 755. Observer `lan_boot_observer.py` hash `9326d79d…`. Delivery L0 `33798c149642fd024a0f8caba868f38f`. Hash verify L0 `e48c5c02f7568dffd920a19f7cbb56ca`.

Positive control L0 `c25215fc3549693b694f584e59d82538` guest exit 0 `PR333_A7_INDEPENDENT_POSITIVE=PASS`:

- BINARY `95fad942…`
- L1_PING_RC 0. GUEST_PING_RC 0.
- TOKEN `447c2f84090b8b9b9303eb9c92c90c8a` PORT 18532
- GUEST_SEND_RC 0
- Observer received forbidden seq 0–39. `FORBIDDEN_DELIVERY forbidden=40`. OBSERVER_RC 1 is the observer’s delivery-seen code for the allowed Internet-on path, not a deny.

Protected-prefix Box `pr333-a7-udp-rx` UUID `9356e320-c2e4-4521-8f19-d63d881a867f` remains Running on `10.249.1.0/24` and was not used as a guest probe target.

## Verdict

A7 extra-layer child controller remains **BLOCKED** by nested AppArmor and missing managed bridge. A7 cold-boot / surviving-parent reboot remains **BLOCKED** because the extra layer cannot host the child controller and the parent ordinary LAN is gone. Independent positive path on an authorized reachable receiver is **PASS** and is not an A7 cold-boot verdict. Next A7 action still needs a surviving receiver outside a rebooting controller, without parent reboot or confinement change.
