---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A7 d788c2e4 preflight on retained d1f5 ordinary-LAN lab

Owner comment `7934415378`. Product helper SHA `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. PR remains draft. No controller was rebooted. Retained parent `pr333-bb2f-a7p` UUID `68c20b02-3462-48cd-b6e1-5cd2f9f76491` was inspected only. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` stayed parked. AppArmor was not weakened.

## Placement

Lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Controller boot hash `7b8aa19ac7f96d087e0ebb02c900f036250a2f8857735441b182fb4c1b6c7f21`. Guest `pr333-d1f5-a3g` UUID `4d8599c9-17c9-4cf1-b1fb-dae51ffa9c65` IPv4 `10.140.137.68`. Receiver `s25simwan6` / `192.168.254.2` lives on the same ordinary-LAN controller. L1 ping to `192.168.254.2` succeeded. Guest ping to that receiver succeeded only while Internet was enabled.

No authorized surviving receiver outside the reboot domain was available:

- L0 siblings `pr333-d1f5-a10x` `10.249.1.206`, `pr333-a7-udp-rx` `10.249.1.114` and `pr333-d1f5-a7r` `10.249.1.19` sit on protected prefix `10.249.1.0/24` and were unreachable from the allowed guest.
- Extra nesting on a7r still has grandchild `pr333-d1f5-a7g` STOPPED. The unchanged 7.8 recursion fixture was not retried.
- Retained parent a7p currently has no `s25simwan6` namespace and was not used as a reboot target.

Missing fixture: a surviving authorized receiver reachable from the guest, outside protected prefixes, and outside the reboot domain, plus a separate control source that also survives reboot.

## Helper delivery

d788c2e4 helpers delivered to `/root/pr333/d788/` and verified mode 755:

- `lan_boot_observer.py` `3a2588371b286015de91e5a02be7049d090863c7f509de9e313dbef950125c23` delivery L0 `a8f3cc1fb08c9e8711adfadd61159a4e`, hash L0 `88aaa0c703ce452b9173b2c6c1951fc3`
- `lan_boot_check.py` `d276f4f12701105058b1ec52c8ff2f9a69dd6d526830a6b582869e69b4f0f810`

Placement inspect L0s: a3w `54236a5598f82f32e8e38f0beeb4e131` / `6201de878005cc4e2655738015c131fd` / `8ca914d524695a9641e890ffb6bf99be`; a10x `17b248f7ee1753b6ec12623b5fae46f6`; a7r `4337b9f0e98c284d8a86791828ded9db` / `e67c3d160d8b5c575c2b80f1e7e5610d` / `2e6865688186e5c0fb08895adf408106`; UDP receiver `718068bdfb8f323ee79e24b8812ebad9` IP `10.249.1.114`; retained parent `f3c8be98852671a24c673ff73e52fba9`. a7r has no BoxWeave binary. Parent L1 `10.249.1.115` has no `s25simwan6` and ping to `192.168.254.2` failed. Parent was not rebooted.

Failed originals were not replayed.

| Helper | Hash | Delivery / run | Result |
| --- | --- | --- | --- |
| `pr333_d788_a7_preflight.py` | `f7b3bd630c852625fcccd3386040823872823f7acb44d2d8319bfc8d10c45a6c` | Transfer L0 `a14af3f17f37d58f59304dc7bf62a66c` / `665b264c6d604878886051c5abb8306c` / `c1866f19a6ed44c149847b4f6d1e8bf6`. Run L0 `8071d622f6b0a9c7d6d3f4ab8c041c74` guest exit 1 | FAIL before Internet toggle: `LoopbackMCP` treated the token as the endpoint. |
| `pr333_d788_a7_preflight_r2.py` | `46c273a06b2c9335d64f7d21b7f395feab6afa8d3668795d422205e742d8d7ed` | Commit L0 `f7a0b1634bd88e70d687e4f613358c0a`. Hash L0 `f3b46550b70879768e7aa71145414c15`. Run L0 `86ba751a35b79120743f9a2ad1b35401` guest exit 1 | FAIL: `INTERNET_BEFORE True`; guest public HTTPS timed out. Deny restored nested `12971ae3f8be85dabf40f92383cb8f56`. Diagnose L0 `a5b417cdbbc36387381db3e1831f75d9` confirmed guest Internet False and guest ping fail. |
| `pr333_d788_a7_preflight_r3.py` | `aea25ee0c3cdd50b1e7e91cb8aef596a8f7eeaf7d7b90c270124266e01c5abfe` | Commit L0 `9efc3a657763bdc89da7de5bde54b7e9`. chmod L0 `077aab6df51e697982a3404b3c3cb375`. Run L0 `7701da6dd3b1719f14c63488ca93aa60` guest exit 1 | FAIL: six HTTPS retries timed out. Guest ping to `192.168.254.2` succeeded. DNS resolved. Deny restored nested `dd6a71ba328e12dacad029e5e3c853a6`. stderr `guest allowed route failed after enabling Internet`. |
| `pr333_d788_a7_preflight_r4.py` | `5ac1f9b78b85275b803925ed5cb565b60b49545ae879f15c687c7e34f72d5399` | Commit L0 `e780898bbe21e87b779f7579268aa7c3`. chmod L0 `44746f7a076c76d2ed072fc544ea62db`. Run L0 `74362ea554a5fe3eec0d89cf0dca1f3d` guest exit 0 | UDP allowed path PASS. `--preflight` incomplete: `receiver shares controller boot identity`. Reboot skipped. Deny restored nested `e123433a9b00309cc34efd5128b552ba`. |

## r4 positive path and preflight

Internet enable nested `5a7381aefe5752696867c38a4989952d`. Guest ping attempt 1 RC 0. Public HTTPS remained curl 28; that is recorded separately from the ordinary-LAN UDP path. Guest observer hash matched. Allow ID `dfa54656b361add0191474159fd7cd65`. Deny ID `5ed546c73f4f52750e44add9f3fa2eb3`. Port 18253.

Observer `/root/pr333/d788/a7-preflight-r4/positive.jsonl` sha256 `d0817a4908d78fb4c65e8102d30bcf2aa03e7e8d0386b4254b8e519e235e9f67` size 18885. Guest sender `/root/pr333/d788/a7-preflight-r4/positive-guest.jsonl` sha256 `8f5ca28dbe151cb9dee545c93d638ec193138d4edde4cfaaf4ea3893a85b0470` size 18008. Observer start `receiver_boot` equals controller boot hash. Guest sent seq 0–98. Observer received 99 forbidden packets and ended `FORBIDDEN_DELIVERY`. Checker:

```
PREFLIGHT_RC 2
PREFLIGHT_STDOUT A7_INCOMPLETE ValueError receiver shares controller boot identity
REBOOT SKIPPED
DENY_RESTORED
PR333_A7_PREFLIGHT=BLOCKED_SHARED_RECEIVER
```

After deny, guest ping to `192.168.254.2` failed and Internet was False. Diagnose L0 `a5b417cdbbc36387381db3e1831f75d9` confirmed the same deny after r2. L1 HTTPS `https://example.com` returned 200 while the guest public HTTPS timed out.

Post-phase inventory: identity L0 `d61b966fdeaa11b094aedf6cd154eaed` binary still `95fad942…`, boot hash still `7b8aa19a…`, LAN digest still `9d81e519…`. Namespace L0 `dd2e980bf8ace54bfb92718c9d24e9bb` `s25simwan6` present, L1 ping RC 0. Guest list L0 `6ff2eabe92ca64d9c39d71f3ee015d7f`: `pr333-d1f5-a3g` and `pr333-d1f5-a3s` RUNNING in project `user-1001`. Guest ping L0 `93461a74da9df5d9f113bcc34de139a1` RC 1, 100% loss. Labs retained. No controller reboot.

## Verdict

A7 cold-boot remains **BLOCKED**. Matched positive UDP delivery on the same-controller receiver is reachability evidence only. `--preflight` correctly refused the shared boot identity. Reboot was skipped. A different boot ID alone would still not prove independence.
