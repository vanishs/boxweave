---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A1 installed fresh-install checks on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Candidate source was copied from retained lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. install.sh `b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` was not unlocked. A7 parent and a9e were not rebooted. Protected prefixes remain `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64`.

Three fresh nested labs were created. a9e pin L0 `74ffd47676fc1f45929dda07bd7a4fef` confirmed candidate `95fad942…`, commit `d1f5cb76`, version 1.8.13. L0 `box_wait_ready` on a1i L0 `6326bd9c7c3645160cf4f14575bba78e` timed out `READINESS_DEADLINE_ELAPSED` behind the parked UNKNOWN fence. Guest smoke L0 `044cfee38f479379bbd0e6a40a5d4d11` exit 0; later work used `box_exec`.

Helper `scripts/pr333_nested_host_setup.sh` `0151eecea9682ab7291ccac419f9e5d528ca998d48fd05a15ad76dcb8e9e6566` mode 755 size 3206. Helper `scripts/pr333_a1_fresh_apply.sh` `66de334d779a8a7adef60b2a9ccfb070d1793fdf11000ce0b30956901aa926b7` mode 755 size 3574 after delivery. Helper `scripts/pr333_a1_invalid_fresh.sh` `c65b3ec9c11bad64e7431ffa388a49388b7c2b71a3817521404c630c184df633` mode 755 size 4326 after delivery. Workspace copies remain mode 644.

## Interactive install PASS

Lab `pr333-d1f5-a1i` UUID `3bb69c45-6b83-40a4-b45d-1101a9bdf2f5` L1 `10.249.1.159`. Create L0 `7b41b695fb7068f6b62a96fba0af6d5c`. Nested setup L0 `fbb090918a1e5d66f005fd5b7736c797` `PR333_NESTED_HOST_SETUP=PASS project=user-1001 bridge=incusbr-1001 incus=7.8`. Candidate copy L0 `43923e09566a88b8d6e725020f361a20` / install.sh `112ca2c5791369d510d515c307fc102e`. Pin L0 `aa9bd9603b27114508291a6e8fbbf648`. Helper delivery L0 `1c820754eddfc97bb6a0cadd51594de0`. Hash verify L0 `5f4d52c7f6916092d41ee68552c6ac76`. Install L0 `7cfa966ca23b2eb67078c8ce9dccaf34` guest exit 0 `PR333_A1_FRESH_APPLY=PASS mode=interactive`. Typed `INSTALL SCOPED user-1001`, declined OAuth. Review digest `510d0458be5d554a6b242f8a818382744869e421ad9cb1fa8c86134918c5235e`. Host machine `94ff2deeeb79104a20417b4a34fbcb87bb23148a6205b806369dad28e6789b8b`. Gateway4 `10.77.80.1/24`. Post pin L0 `f833d88f012ce076c31d1dd8002e7346`: installed hash `95fad942…`, units active, tables `inet incus`, `bridge bw_pg_06fe7546881abc2d`, `inet bw_lan_06fe7546881abc2d`. Doctor ready true with `MODE_EVIDENCE_INCOMPLETE` coverage limit.

## Unattended install PASS

Lab `pr333-d1f5-a1u` UUID `1bf0a2a6-140c-47e8-bead-3a3f5c630df2` L1 `10.249.1.82`. Create L0 `484504e5bb7f99c1bb3620f16e33337d`. Smoke L0 `2ea18a3416b29e402930e657e87a6cb1`. Nested setup L0 `8b12ae104ef56bd255f9322970431769` PASS, gateway `10.171.88.1/24`. Candidate copy L0 `cdddf7544f43e9561f31ec9509e37e06` / install.sh `15cae480db05998404822cc9f84e99c6`. Pin L0 `04165af5fb48733e69fb4e422bc927f8`. Helper delivery L0 `9b283c423091820f2aa668c576c7552d`. Hash verify L0 `fa3d6766e6b24c0468c9f58cfde6ed5c`. Install L0 `51d7fa82c76e81f0496bb289d2dd2f23` guest exit 0 `PR333_A1_FRESH_APPLY=PASS mode=unattended`. Review digest `dd06e64ea26d55ab135cfcc7dfd735d62297abda57291ced5d2a41eaac1725fe`. Host machine `ac74ccfc0bf4cc698c4c47d3db8b4bec539b67fc07a801a42a79695208093323`. Post pin L0 `57cf2709a0c652d1bb52f58e10f138d4`: installed hash `95fad942…`, units active, same scoped tables, digest MATCH the unattended review.

## Invalid refusals PASS

Lab `pr333-d1f5-a1x` UUID `5665d22e-ef44-4514-8c8a-b2ef477ef298` L1 `10.249.1.181`. Create L0 `d0b0b75d6952b7e767a7f8debf4819b4`. Smoke L0 `1fc10e8a82ddb979067a50be818bf381`. Nested setup L0 `e2a5b20ee317a8ec0d2830be561ad5ed` PASS, gateway `10.84.183.1/24`. Candidate binary copy L0 `f685208649f600b9d9553773bac5c3c5`. install.sh copy L0 `64732fb40f8f683aa51d47f7ccf43095`. v1.7.1 copy L0 `639d6aab51f8f4a6faec20ed95fdf8c0`. First pin L0 `517f312b435906fa1f0911d0b611ff8a` hashes MATCH and empty install, but copied binaries were mode 644 so `boxweave version` printed Permission denied. Chmod L0 `5eba8b9578444ac2331de5e963c7317f` set 755. Helper delivery L0 `4f340ea940e676eadaaa1d3a778c8b64`. Hash verify L0 `f15582b08d7ae3fa1736ae0f557d7839`. Invalid run L0 `930eab479789ecd08b3a8b61dd8422f7` guest exit 0 `PR333_A1_INVALID_FRESH=PASS`.

| Case | Result | Refusal |
| --- | --- | --- |
| old-candidate | PASS refused | `INSTALL_CANDIDATE_LAN_PROTOCOL_UNSUPPORTED` |
| stale-binary-digest | PASS refused | local candidate SHA256 mismatch |
| invalid-protected | PASS refused | expected comma-separated canonical LAN protected prefixes |
| overlapping-owned-protected | PASS refused | invalid or overlapping foreign workload prefix `10.84.183.0/24` |
| missing-uplink | PASS refused | specify one reviewed LAN exit with `--lan-uplink` |
| stale-review-apply | PASS refused | scoped fresh review digest changed |
| conflicting-defaults | PASS refused | `LAN_DEFAULT_ROUTE_AMBIGUOUS` |
| changed-exit-after-review | PASS refused | apply with `incusbr0` refused `a bridge cannot be a LAN exit` |

Post inventory L0 `bde1f035df6ba95c7fa415d69b6494d6`: still only `table inet incus`; dummy0 absent; helper and candidate hashes unchanged; `A1X_POST_INVALID_EMPTY=PASS`. No `/usr/local/bin/boxweave`, service unit or state directory.

## Cleanup

a1i, a1u and a1x retained Running. a1i and a1u remain installed empty controllers. a1x remains an empty nested lab after refusals. a9e isolation pair retained. No A1 lab was destroyed.

## Verdict

A1 guided interactive install, unattended install, and invalid-input refusals are **PASS** on d1f5cb76. Valid installs agree with the approved network. Invalid attempts refused before persistent writes.
