---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A8 installed interrupt, decline, reinstall and teardown on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` was not unlocked. A7 parent `pr333-bb2f-a7p` and retained lab `pr333-d1f5-a9e` were not rebooted. a9e was not uninstalled. Protected prefixes remain `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64`. Host and ancestor AppArmor were not weakened.

Disposable A1 labs were reused after the A1 PASS. Matching uninstall source hashes `uninstall.sh` `4edd0934de77e532018f937c56600698d715d3e81a1edf319970537fa9cd156b` and `scripts/uninstall_core.py` `5c8455517a5be238c5426dc9a3a7c7c11ae0df1c20bc7c7acb17a54540f0d966` match d1f5cb76 and d788c2e4. The original populated helper requires `e373e5ba`; the d1f5 helper requires `d1f5cb76`.

## Interrupt install

Helper `scripts/pr333_a8_interrupt_install.py` `c60fe28aeb98b0de444779a05b783f5fd77569c19895b3b453c8e6c13ddac282` mode 755 size 9702. Lab `pr333-d1f5-a1x` UUID `5665d22e-ef44-4514-8c8a-b2ef477ef298` L1 `10.249.1.181`. Candidate `/root/pr333/candidate` hash `95fad942…`. Uplink `@default`. After each recovery except the last, the lab was empty-uninstalled so the next interrupt could start from an empty controller.

| Phase | Verdict | Evidence |
| --- | --- | --- |
| STAGE | PASS | Delivery L0 `b7bf747f6d807ddf3a615b8b19e293d0`. Hash verify L0 `f4b0463fe1dc3e96ddc24093e5f48378`. Run L0 `e4c8a13ff995983d0a5b311ff62016c6` `PR333_A8_INTERRUPT_INSTALL=PASS phase=STAGE`. Recover applied 12 times to STAGED, then activated. |
| ACTIVATE | PASS | Empty pin L0 `2113c27512729dc6218fb95cfbdb20ba`. Run L0 `39f9a42c3be965a1f21996a75517cc6a` `PR333_A8_INTERRUPT_INSTALL=PASS phase=ACTIVATE`. Recover apply count 0 because install-status was already active. Doctor `UNVERIFIED` with `MODE_EVIDENCE_INCOMPLETE`. |
| INSTALLED_STATUS | PASS | Empty after ACTIVATE L0 `6a2b94f82f79b3d978c13734b72c5eef`. Uninstall L0 `367b0982d8ea9fa0afaa944d3dab5110` archive `retired-kpdz2cw7`. Run L0 `5554ce9e26d3a095895bfa1692f7a4e1` `PR333_A8_INTERRUPT_INSTALL=PASS phase=INSTALLED_STATUS`. |
| CONTROLLER_DOCTOR | PASS | Empty after STATUS L0 `366f5de69141897778a0758c8b2bb459`. Uninstall L0 `95f8e2bafee4fcf96a8afd48e0e4beab` archive `retired-16azleaw`. Run L0 `9d5cf1acb9781fa5aeaa3a0bc9dbcf94` `PR333_A8_INTERRUPT_INSTALL=PASS phase=CONTROLLER_DOCTOR`. After interrupt, install-status was already active. Recover plan `BLOCKED` `STAGE_UNEXPECTED_LOCAL_ARTIFACT`. Doctor RC 0. Same recovery observation as the bb2f0294 CONTROLLER_DOCTOR row. |

Post pin L0 `78cff29eebfaef60a87b8fa76b5ad2a1`: a1x remains installed `d1f5cb76` / 1.8.13, service active, scoped tables present.

## Decline, empty uninstall/reinstall, interrupt uninstall

Lab `pr333-d1f5-a1u` UUID `1bf0a2a6-140c-47e8-bead-3a3f5c630df2` L1 `10.249.1.82`. Source pin L0 `5e7d97e919784926996ede9207f1eb54`.

| Case | Verdict | Evidence |
| --- | --- | --- |
| Decline | PASS | Helper `scripts/pr333_a8_decline.sh` `1a424a4ec1db37de8c76fed38b3e4320559822649e4e6b7d91e635bf78c8c087`. Delivery L0 `2ce7a8733a65cb11258a2f62b19a9e50`. Hash L0 `d75bc93a53e60b827c5f59d48b574ade`. Run L0 `7ffaac2e8a9873901e05f46a8db060c3` `PR333_A8_DECLINE=PASS`. Plan ready True. Controller unchanged. Post pin L0 `7fd513269498710c8df2a689f6c8a968`. |
| Empty uninstall/reinstall | PASS | Helper `scripts/pr333_a8_uninstall_reinstall.sh` `0bcde9b8e9e1fe13ba41903ee8334284fca49ccedc7cbfa1dd6bbc4e595c3b4f`. Delivery L0 `730386cbd011b27fe953dfe7eb42b1f9`. Hash L0 `776482514dabbe042d6aa5c581d0e9db`. Run L0 `246317e4bf51e7a0f961bbdbbb229804` `PR333_A8_UNINSTALL_REINSTALL=PASS`. Reinstalled `95fad942…` / `d1f5cb76`. Units active. `bw_lan_06fe7546881abc2d` restored. |
| Interrupt uninstall + resume | PASS | Helper `scripts/pr333_a8_interrupt_uninstall.py` `b2fbf5af7a0bdf7fad71470139867a5c1ebfe1138aee5ac399f3e9f702858cd6`. Delivery L0 `ed841f2f1fb835577e4cb80e4e2c0e7b`. Hash L0 `8f032d4701abc5aac57b6f0c0a1e4c1c`. Run L0 `d1822d3018690679724b55dfd28d806a`. Audit after interrupt `STARTED` review `210e1c6e254177d373438606a1e1db43c4e713435ed2cf9ba41c33b77a5eef3b`. Resume original. Archive `/var/lib/boxweave/retired/retired-u5o59vwa`. `PR333_A8_INTERRUPT_UNINSTALL=PASS`. |

Post pin L0 `a60f5694d24dbb760e479c11a74a815c`: a1u uninstalled; only `table inet incus`.

## Populated teardown

Lab `pr333-d1f5-a1i` UUID `3bb69c45-6b83-40a4-b45d-1101a9bdf2f5` L1 `10.249.1.159`. Inventory L0 `4e518a01827a81cf4b488d49ea626a48`: installed empty, commit `d1f5cb76`. uninstall_core.py was 298255 bytes, above the 65536 inline create limit, so the first apply was `INVALID_INPUT` and was not retried by changing transport of that original. Transfer copy from a1u L0 `e8a317ea6634a3b470cd5bcdf07edd35` succeeded. Prep hash L0 `4277915ff29bea167e43ab16275e96d8` MATCH. Image import L0 `096bd7cbdd5c04ad46ccb27697f61789` `PR333_DEFAULT_IMAGE=PASS` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Token L0 `11b106982e10b1cf8694f588a1f07908` `PR333_INNER_TOKEN=PASS`. Receipt contents were not archived.

Helper `scripts/pr333_d1f5_a8_populated_teardown.py` `a2c3c9fa9747468e0edeaacb2e4b8261f4262815fba98e1d2069211306ca9789` mode 755 size 7435. Run L0 `8064fb177670412cbcb7e3e73d5e0a9f` `PR333_A8_POPULATED_TEARDOWN=PASS`.

- A `pr333-a8p-a` UUID `6bf2d933-2b4d-4ee2-bf3d-c73a88e23c9d`. Create nested `2afd47790f8b55b4620c73892504c006`, wait `75a7085338c212cb111fa90c8d58ab59`, autostart off `ad8461ee683ee3a83d78d822d71d9af2`, stop `e1d369371a98824ecd2d00adc2465499`.
- B `pr333-a8p-b` UUID `822d3e94-5c25-4ada-9b54-f7435e78e3d3`. Create nested `5ccf60710512658bbf2919487c85e06d`, wait `4ee3a8c4418028dbade92f96abfbb0d3`, autostart off `c127c1f9c6066ee86a06fba7136f3791`, stop `68a700c64032380d46bba42fd5b3aa3f`.
- Nested IDs are not L0-visible. Plan ready True. Uninstall RC 0. Review `076723a6dd53a635c9f2fb5295bd7526951c3c37777483672c76a617b4d5e566`. Archive `/var/lib/boxweave/retired/retired-23vir4f3`.
- Post pin L0 `f5c4fc651381fa1054f629b874504f36`: controller absent; owned Boxes empty; tables `inet incus`, `bridge incus`, `netdev incus`.

## Hosted

d788c2e4 CI: 58 checks, 50 success, 8 skipped, 0 fail. Hosted jobs `n2-independent / installed-lifecycle (scoped-offline-empty)`, `(scoped-offline-settled)`, `(scoped-offline-original)`, `(scoped-unknown-lab)`, `(scoped-retirement)` succeeded. `s25 / s25-scoped-nested-startup-and-lifecycle` succeeded. Nested S2.5 isolated-runner jobs were skipped. Hosted CI digest `f9b6bd0467d7d521020f93b679020768a86fdee27c312a617884bbf7bc377bae` is not the nested lab binary.

## Cleanup

a9e isolation pair still Running L0 `fe6274bf57bc8d2ada84c3dfac693684`. a1x retained installed after the last interrupt recovery. a1u and a1i retained uninstalled. Exceptional UNKNOWN teardown remains hosted-only.

## Verdict

Installed A8 interrupt, decline, empty uninstall/reinstall, interrupt uninstall+resume and populated teardown are **PASS** on d1f5cb76 / `95fad942…`.
