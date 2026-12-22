# PR #333 installed acceptance report

HEAD: product `d788c2e461c3901567138fafabc46fcab5601e9e` on `codex/lan-boundary-v1` against `v1`. Installed lab identity remains `d1f5cb76c3268ced87fc08b10eb4992e11df0924` / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. d788c2e4 changed evidence tooling and docs only.
PR: https://github.com/vanishs/boxweave/pull/333 (draft).
Latest owner comment: `7934415378` (continue installed acceptance on d788 helpers, A7 first). Keep draft. Do not merge. Do not publish. A12 remains deferred.

Experiment asset archive: branch `experiment/pr333-acceptance-assets` commit `3ff012c0f98ac02b9ed145c2e6c501a24d91310a`. Draft archive PR https://github.com/vanishs/boxweave/pull/335. Do not merge that branch into #333 or `v1`. Original workspace helpers are tracked at `scripts/pr333_*`. Ordinary lab IPs, Box IDs and Operation IDs are retained unredacted. Index `experiments/pr333/INDEX.md`. This increment paths: `scripts/pr333_a1_fresh_apply.sh`, `scripts/pr333_a1_invalid_fresh.sh`, `scripts/pr333_nested_host_setup.sh`, `experiments/pr333/reports/pr333-d788-a1-d1f5-installed.md`, `experiments/pr333/reports/pr333-d788-a1-a11-matrix.md`.

## d788c2e4 phase

Details: `internal/pr333-d788-a7-preflight.md`, `internal/pr333-d788-a6-coverage-map.md`, `internal/pr333-d788-a3-a10-ipv6.md`, `internal/pr333-d788-a9-digest.md`, `internal/pr333-d788-a1-a11-matrix.md`.

- A7 first: d788 observer/checker delivered and verified. r4 L0 `74362ea554a5fe3eec0d89cf0dca1f3d` matched 99 UDP packets on same-controller `s25simwan6`. `--preflight` returned `A7_INCOMPLETE ValueError receiver shares controller boot identity`. Reboot skipped. Deny restored. Missing fixture: surviving authorized receiver outside the reboot domain that the guest can reach.
- A3/A10 public IPv6 recheck `b6e81ff7e4aed08ac411273e15d8dbae`: L1 curl -6 exit 7. OPEN. Routed IPv6 remains separate PASS.
- A6 coverage map later updated after installed d1f5 reruns. Project policy was not relaxed.
- A9 digest r2 `eb75f7702f69a529dde297bf1b153d1f`: stored digest MATCH; live indexes match; index+1 and extra Protected change the digest.

CI on d788c2e4: 58 checks, 50 success, 8 skipped, 0 fail.

## d1f5cb76 A6 installed reruns

Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Details: `internal/pr333-d788-a6-d1f5-installed.md`.

- Unexpected port L0 `c5074c763ec788f697fbd3375008aa9a` PASS. Foreign create nested `2ec73d956474f8695f1d31a855147a2c` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`.
- Handoff L0 `40005a3fc260ea2e40f835851febb4a7` PASS. Nested create `d6dbd9706b7bc1afd265885b027e08a4` FAILED `LAN_CREATE_PREFLIGHT_UNVERIFIED`.
- NIC drift L0 `d09519d6bf62e30b52842b390e7b2151` PASS. MAC start `5e5fe0f86fbc053ddb665738d6cac380` and IPv4 start `028974defb207bb2efa5ba8bfea2ef37` FAILED `LIFECYCLE_PIN_UNVERIFIED`. VLAN refused by project.
- Route/incarnation L0 `faee14d5afbb1f85d1228fbdab42437b` PREVENTED. Not between-read injection PASS.
- Peer retain r2 L0 `cfef61e99b6352d85efa7f82861c23b3` PASS. First helper L0 `01dd566637e513923f7fb2d375d3af99` and first cleanup L0 `d9bc72cb5f196cf4f0115be3db98d378` FAIL retained; originals not replayed. Cleanup r2 L0 `67ca4a895971a31c1d8158de45bf3fec` PASS.
- Post inventory L0 `c4f32c6d33948be9534b884b8c6b395e`: nested boxes empty, no foreign veth.

A6 installed PASS on d1f5. Between-read VLAN/route/UUID injection remains unobserved. A7 BLOCKED. Public IPv6 OPEN. HOLD.

## d1f5cb76 A2 installed checks

Lab `pr333-d1f5-a9e`. Details: `internal/pr333-d788-a2-d1f5-installed.md`.

- IPv4 isolation L0 `84dedf1f1865ae96037ca255bbbb3cc8` PASS. Pair `0bbd2ee1-37e0-4c4c-a6cf-2ed76fc08d9b` / `b60e5cbd-f4c4-4a05-945d-a299240a3333`.
- First IPv6 helper L0 `df449fbf62e2cf884930b1104614b14f` FAIL retained. r2 L0 `0fb0e3a290feeb980a804d1d432e4e82` PASS.
- Guest stop/start L0 `b287a95a71bcf59220743c57f5b35deb` PASS.
- Name reuse L0 `83c5f8c273a75b9c6572d13f404e4634` PASS. New UUID `b2e53b29-c886-4be1-85c4-cb16af4a9bb6`.
- Nested Incus restart L0 `c745fa57eaf2a5df6998c07384e70ea0` PASS. Lab Box was not rebooted.

A2 installed PASS on d1f5. Isolation pair retained. HOLD.

## d1f5cb76 A4 and A11 installed checks

Lab `pr333-d1f5-a9e`. Details: `internal/pr333-d788-a4-d1f5-installed.md`, `internal/pr333-d788-a11-d1f5-installed.md`.

- A4 Host isolation L0 `67f504039216514e9471a812ec005048` PASS.
- A4 extra address / IPv6 / metadata / loopback Forward L0 `f2048d7f5d6ce45b7e4ebab13874cc7b` PASS. Nested create `235130e378e251127541f22d41b42279`, delete `f1ea8385e34ddbc82d68fd90ba62bd9b`.
- A4 hairpin / permitted uplink client / alternate exit L0 `eeb85ca38f1aa54751920d15868ad119` PASS. Nested create `93726e2a83b593ae1e909318ceb94de3`, delete `e11147e31618a7ad97b1e23e0f281ca6`. Default exits both `eth0`.
- A11 healthy Doctor L0 `964435cc93f1d960088e1ce3b1c964b1` PASS. Five historical A6 failed operations only.
- A11 drifted read-only Doctor L0 `7c34e2201f4e77d14973193237a42810` PASS. No repair.
- A11 CLI/MCP L0 `2b5f9c2472e01c8e865a1cbd5a79c167` PASS. LAN and ledger hashes unchanged.
- Post-drift restore L0 `c02ab2bd70545c034acb3e3100df0df6` HEALTHY_OBSERVED.
- Leftover A4 Host listeners stopped L0 `f0672e076545edb3bd1dad38e434baae`. Post-hairpin inventory L0 `c4fc97524b8e1644f4204c38d019e656`: isolation pair retained Running; forwards 0.

A4 and A11 installed PASS on d1f5. Isolation pair retained. HOLD.


## d1f5cb76 A5 installed checks

Lab `pr333-d1f5-a9e`. Details: `internal/pr333-d788-a5-d1f5-installed.md`.

- First matrix L0 `36755581ef6954ed1ae4e7a1b40c2898` FAIL: WAN-off exit 124. Original not replayed.
- r2 L0 `8cbc35060c1242f5f1ced6dd57353c7c` FAIL: granted running delete `be6d0188f4a0c5c3fb9b17a853338c52` SUCCEEDED via dependent cascade. Original not replayed.
- r3 L0 `c01e266e76740a043b2514dda047b72d` `PR333_A5_MATRIX=PASS`. After revoke, running delete `85920ca190b995d4d1ec0158164cf35b` FAILED `DELETE_REQUIRES_STOPPED`. Stop `45abbc94a33b642c183eb48d565aba4c`. Delete `962f6b9bd2bf046340790fae4e43b4fc`.
- Concurrent L0 `9744b18f05ca9f9b19f09c07e042330f` `PR333_A5_CONCURRENT_DELETE=PASS`. Overlapping delete `RESOURCE_BUSY` while restart `0fe4ac651f370f4c275552741d191bca` DISPATCHING. Later delete `69986a95ef25be9fe54b288fc783b8e0` SUCCEEDED.
- Post inventory L0 `ff689868d8a120c711eea1c3d63c4222`: isolation pair retained Running.

A5 installed PASS on d1f5. HOLD.

## d1f5cb76 A1 installed checks

Details: `internal/pr333-d788-a1-d1f5-installed.md`.

- Interactive lab `pr333-d1f5-a1i` `3bb69c45-6b83-40a4-b45d-1101a9bdf2f5` L0 `7cfa966ca23b2eb67078c8ce9dccaf34` `PR333_A1_FRESH_APPLY=PASS mode=interactive`. Review digest `510d0458be5d554a6b242f8a818382744869e421ad9cb1fa8c86134918c5235e`. Post pin L0 `f833d88f012ce076c31d1dd8002e7346` MATCH.
- Unattended lab `pr333-d1f5-a1u` `1bf0a2a6-140c-47e8-bead-3a3f5c630df2` L0 `51d7fa82c76e81f0496bb289d2dd2f23` `PR333_A1_FRESH_APPLY=PASS mode=unattended`. Review digest `dd06e64ea26d55ab135cfcc7dfd735d62297abda57291ced5d2a41eaac1725fe`. Post pin L0 `57cf2709a0c652d1bb52f58e10f138d4` MATCH.
- Invalid lab `pr333-d1f5-a1x` `5665d22e-ef44-4514-8c8a-b2ef477ef298` L0 `930eab479789ecd08b3a8b61dd8422f7` `PR333_A1_INVALID_FRESH=PASS`. Post empty L0 `bde1f035df6ba95c7fa415d69b6494d6`.

A1 installed PASS on d1f5. HOLD.

## d1f5cb76 A8 installed interrupt and teardown

Details: `internal/pr333-d788-a8-d1f5-installed.md`. Disposable A1 labs were reused. a9e was not uninstalled.

- STAGE L0 `e4c8a13ff995983d0a5b311ff62016c6` PASS on a1x. ACTIVATE L0 `39f9a42c3be965a1f21996a75517cc6a` PASS. INSTALLED_STATUS L0 `5554ce9e26d3a095895bfa1692f7a4e1` PASS. CONTROLLER_DOCTOR L0 `9d5cf1acb9781fa5aeaa3a0bc9dbcf94` PASS; recover plan BLOCKED `STAGE_UNEXPECTED_LOCAL_ARTIFACT` after install already active.
- Decline L0 `7ffaac2e8a9873901e05f46a8db060c3` PASS on a1u. Empty uninstall/reinstall L0 `246317e4bf51e7a0f961bbdbbb229804` PASS. Interrupt uninstall+resume L0 `d1822d3018690679724b55dfd28d806a` PASS archive `retired-u5o59vwa`.
- Populated teardown L0 `8064fb177670412cbcb7e3e73d5e0a9f` PASS on a1i. Boxes `6bf2d933-2b4d-4ee2-bf3d-c73a88e23c9d` / `822d3e94-5c25-4ada-9b54-f7435e78e3d3`. Archive `retired-23vir4f3`.
- d788c2e4 hosted offline-empty/settled/original and S2.5 lifecycle jobs succeeded. Nested S2.5 isolated-runner jobs skipped.

A8 installed PASS on d1f5. HOLD.

## d1f5cb76 A3 retest on a fresh ordinary-LAN fixture

Fresh nested lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Nested 1.8.13 binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`, commit `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Hosted CI candidate digest `f9b6bd0467d7d521020f93b679020768a86fdee27c312a617884bbf7bc377bae` is not this nested binary. Previous bb2f binary `e146e948…` is not credited as d1f5 proof.

CI on this HEAD: 58 checks, 50 success, 8 skipped, 0 fail. Skipped set is the same distribution / prebuild / cgobuild / two-arch-manifest / release-tooling group as the previous HEAD.

| Row | Verdict | Evidence |
|---|---|---|
| A3 established IPv4 HTTPS stream | PASS | `internal/pr333-d1f5cb76-a3-stream.md`. Nested disable `5452356e625828e628074042c09be8e0`. Guest STREAM_READ after confirm: 0. L1 and sibling STREAM_COMPLETE 360. |
| A3 remaining IPv4 UDP/DNS/Peer/Forward/repeat/stopped | PASS | `internal/pr333-d1f5cb76-a3-remaining.md`. Live UDP drain, DNS while off, Peer during off, Forward FWDOK, stopped disable then deny. |
| A3 routed IPv6 HTTPS and stream | PASS | `internal/pr333-d1f5cb76-a3-ipv6.md`. Documentation prefix `2001:db8:25:2026::2`. Nested IPv6 stream disable `8caf48d1f698ee0068ea23abb8501c95`. Guest after confirm: 0. Conntrack after: 0. |
| A3 public IPv4 WAN on actual exit | PASS | `internal/pr333-d1f5cb76-a3-public-wan.md`. Fresh public-exit lab `pr333-d1f5-a10x`. WAN L0 `47190a046246909554b01a350daa7b0a`. Guest on/off/on 200/timeout/200. Sibling still 200 while off. Conntrack after disable 0. |
| A3/A10 public IPv6 upstream | OPEN | Public-exit L1 `curl -6 https://example.com` failed curl 7. Not guest denial. Routed IPv6 PASS is separate. |
| A7 extra-layer / cold boot | BLOCKED | `internal/pr333-d1f5cb76-a7-diagnosis.md` and `internal/pr333-d1f5cb76-a7-recursion.md`. Existing child remains enforce with no managed bridge. Fresh fixture default init failed exact `apparmor_parser` 243. Inner-daemon flag created `incusbr0` while the child stayed enforce, but grandchild start failed unconfined transition and BPF EPERM; `unchanged` was an unknown key on Incus 7.8 with daemon AppArmor disabled. Independent positive path on `pr333-d1f5-a3w` PASS and is not cold-boot proof. |
| A9 empty DRAINING hold / original resume | PASS | `internal/pr333-d1f5cb76-a9-interrupt-publication.md`. Fresh IDLE→DRAINING hold `18e0e2453a775e11b2e600458a8b0d31`; resume `2da663310c3c844acc6407cfdf458cd0`. |
| A9 temporary publication hold / original resume | PASS | Same report. Complete tmp 552 bytes held ACTIVATING; resume PASS. |
| A9 mid-write publication prefix | PASS | `internal/pr333-d1f5cb76-a9-midwrite.md`. Fresh lab `pr333-d1f5-a9mw`. TMP size 277 incomplete JSON; resume L0 `e78178cb1ca25ad8a54a751c0f8b2255`. |
| A9 digest vs index | observed | Policy extra prefix changed digest. Nested reboot changed live ifindex 237→239 and 3→2; recorded digest unchanged; settled doctor ready. |
| A9 remaining interrupt sites / unsettled-operations | PASS | `internal/pr333-d1f5cb76-a9-remaining-interrupt.md`. Guard hold `1840fcdf2e8eb8c4b54ff38138ce934a` resume `66438dd924d04f939ce7b0973199082f`. Reverse hold `ff5fc07ef5ae7e2574ca76258b6fff81` resume `1026d18b1e6e4270504b3fc3c256f884`. Binary hold `4ce9b4c2be4cf1a025695b7e30b202fb` resume `49943d75b1d4c3093047d5ef488d0beb`. Handoff hold `cb3c895956281c77c119d42f468526e5` resume `c9ec4c0c558162f66e9bdaeaf7918b4b`. Unsettled plan `d02cb9bd6f35e84c41d50634cfec630d` `LAN_MIGRATION_REQUIRES_SETTLED_ORIGINALS`. Two-ACL successes retained. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` parked. |

Merge recommendation: **HOLD**. Do not merge. Do not publish. Keep draft.

## Retained bb2f0294 matrix

The following sections record the previous HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Those PASS rows are retained with explicit identity, not transferred automatically to `d1f5cb76`. A3 established-flow FAIL on that binary remains historical.

CI on this HEAD: 58 checks, 50 success, 8 skipped, 0 fail. Required workflows [50848459854](https://github.com/vanishs/boxweave/actions/runs/50848459854) S2, [50848459898](https://github.com/vanishs/boxweave/actions/runs/50848459898) quality, [50848459908](https://github.com/vanishs/boxweave/actions/runs/50848459908) schema, [50848459999](https://github.com/vanishs/boxweave/actions/runs/50848459999) Forward completed success. Skipped: distribution / v1-prerelease-native-S2-isolated-runner; distribution / v1-prerelease-nested-S2.5-isolated-runner; distribution / v1-candidate-prebuild-verdict; distribution / v1-linux-${{ matrix.goarch }}-cgobuild; distribution-build counterparts; distribution-build / v1-exact-source-two-arch-manifest; distribution-build / v1-source-quality-release-tooling.

Hosted CI candidate digest `f9b6bd0467d7d521020f93b679020768a86fdee27c312a617884bbf7bc377bae` is not the nested lab binary. Nested 1.8.13 binary is `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. install.sh `b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80`. install.test `4797a5f638c6e2ae8c097072e6180e992a6a21e2614085ee15e18083c83e3e11`. Local `/tmp/pr333/candidate/boxweave` hash `0b1c6f50…` is stale and is not credited. Repo VERSION remains 1.7.1.

Merge recommendation: **HOLD**. Do not merge. Do not publish. Keep draft.

UNKNOWN original `9a7503d4727b03d5a5c74481bcc4839d` remains locked (`INSPECT_REQUIRED`, claim protection RETAINED). Conflicted packet keys were not replayed. Untracked `scripts/pr333_*` helpers were not committed. `pr333-a10-l1v` was not changed. A7 parent was not rebooted. AppArmor was not weakened.

Protected prefixes remain `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64`.

## 1c7f3774 evidence, recorded separately

Previous accepted SHA `1c7f3774e08fe9c367ffbad22b04327df3987cd1`. Nested 1.8.13 binary `abe8d7ffbd8246a931ef445817e91d8e5e325201429cb2a8d96b392dd2f4af07`. Details: `internal/pr333-1c7f3774-installed.md`, `internal/pr333-1c7f3774-a7-reach.md`. Those PASS rows are observations on the previous binary, not automatic final verdicts on `bb2f0294`.

| Lab | L0 UUID | Notes |
| --- | --- | --- |
| `pr333-1c7f-l1a` | `372748d5-f28b-4f58-a5dc-fc76031b6d96` | Unattended install, empty hop, A11, retained Forward/Peer hop |
| `pr333-1c7f-l1b` | `5ed92fda-6af9-4f34-80ae-002dbd5c8bcb` | Interactive install; A2/A4/A5/A6 |
| `pr333-1c7f-l1c` | `6abc0704-4374-4f08-8c96-e01333258cc4` | Invalid refusals, A8, historical runtime |
| `pr333-1c7f-a3w` | `d7369314-6581-43c2-bb0a-d8c3dca90ce9` | A3 ordinary LAN IPv4 |
| `pr333-1c7f-a10x` | `3a4aa89e-3c74-4ec6-97cb-0e404999653d` | A10 public WAN IPv4 |
| `pr333-1c7f-a9s` | `3f411fca-4993-40c7-970a-a7abc9f49060` | Shares/revoked hop |

1c7f3774 remaining OPEN then: A7 continuous UDP, A3/A10 IPv6, A3 established flow, A5 concurrent delete.

## bb2f0294 labs

| Lab | L0 UUID | Role |
| --- | --- | --- |
| `pr333-bb2f-a9e` | `baedfba9-02a6-448c-8f23-53bd7a481bd6` | Empty candidate, A1 unattended/invalid, A9 empty hop, A11; currently candidate after migrating interrupt attempt |
| `pr333-bb2f-a1i` | `c93a043a-fac1-48bb-b67a-ed19e64e38ac` | Interactive install; A2/A4/A6 unexpected port |
| `pr333-bb2f-l1a` | `a2a43477-96c8-4e8f-abf4-0e0ba15eb81c` | A5/A6 power and Peer retention |
| `pr333-bb2f-a3w` | `cc030c91-aa7b-4b1f-88dc-19e2b4382aef` | A3 ordinary LAN IPv4 and established stream |
| `pr333-bb2f-a10x` | `bb40c2b9-4cb5-4811-86fd-ea315fbc5edb` | A10 public WAN IPv4, churn, capture |
| `pr333-bb2f-a9p` | `ed88eefc-4939-45c6-b5b2-492844b08e97` | Shares/revoked hop |
| `pr333-bb2f-a9f` | `6104e075-279b-4886-afd4-b087228a5af1` | Retained Forward/Peer hop |
| `pr333-bb2f-a9h` | `3bb58571-dc16-4a49-9c91-f9db56ce3e97` | Historical v1.7.1 runtime hop |
| `pr333-bb2f-a8` | `a827ae32-9e49-4444-a8ef-52042603b245` | Installed A8 interrupt/teardown; currently uninstalled after populated teardown |
| `pr333-bb2f-a9r` | `a3d2b3ce-3a04-4e27-ae7d-e988f940b6aa` | A9 refusals and two-ACL interrupt; currently v1.7.1 after reverse two-ACL resume |
| `pr333-bb2f-a7p` | `68c20b02-3462-48cd-b6e1-5cd2f9f76491` | A7 surviving parent; Stopped; not rebooted |

## bb2f0294 matrix

| ID / case | SHA / binary / lab | Expected and observed | Control / operation / evidence | Fix and rerun | Cleanup | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| CI | bb2f0294 | Required workflows success; skips recorded | 58/50/8/0. S2.5 job `156939274614` Docker cleanup PASS. S2 native `156946945936` `P1B_SCOPED_S2_EXACT_CI_CROSSWALK=PASS`. | hosted | n/a | PASS hosted |
| A1 unattended | bb2f0294 `e146e948…` a9e / a9f / a8 | Fresh unattended install | a9e `9cac29033518f94eb8b47c1617537d6a`; a9f `586405d15889221a7c13e7cb82506550`; a8 `a950f27d1c039d84d3b7c5b02ec1a4fa` all `PR333_A1_FRESH_APPLY=PASS mode=unattended`. | installed | labs retained | PASS |
| A1 interactive | bb2f0294 a1i | Guided install; typed `INSTALL SCOPED user-1001` | `3ee8068db5ce6b79cad5085afa104424` `PR333_A1_FRESH_APPLY=PASS mode=interactive`. Digest `94e3a680…`. | installed | lab retained | PASS |
| A1 invalid | bb2f0294 a9e | Invalid inputs refuse before writes | `ac6fbbd566bad8c1a282ceb0594e6610` `PR333_A1_INVALID_FRESH=PASS`. | installed | dummy restored | PASS |
| A2 isolation / reuse / IPv6 / stop-start / Incus restart | bb2f0294 a1i | No implicit peer traffic; reuse new UUID; denial survives reboot and Incus restart | Isolation `95338486de30e88f67992a626ca81e6c`. IPv6 `480419bda257c629b829e39e1ddcbf69`. Reuse `bb3bb1021e3e32823bfc5de3362a0b58`. Guest stop/start `1f6640a746380c5b97433e67c4948993`. Incus restart `70ea03240b212f059d09482f4be831c1`. | installed | pair retained | PASS |
| A3 ordinary LAN IPv4 HTTPS | bb2f0294 a3w | on/off/on; protected deny; L1 control | Fixture `51578f4ed7f8dd592cd6c03da15a7876`. Install `0d877932069f5be13afd4c5d6df039d6` digest `9e014e2ea5e38c97c1cdcdfc32f12454bec6c483f10de1e79a4ed17e9efc9fef`. HTTPS `110fde43b5d518a0150ab8b139527fc9` `PR333_A3_ORDINARY_LAN=PASS`. Guest `cf91e2ae-2a00-448e-b314-9a4bf8f204c9`. Pin `95450df5…`. | installed | guests retained | PASS IPv4 HTTPS |
| A3 ordinary LAN IPv6 | bb2f0294 a3w | Independent IPv6 ordinary LAN | L1 default IPv6 remains protected `eth0`; L1 `curl -6` still fails exit 7. Fixture has no independent IPv6 path. | topology gap | guests retained | OPEN |
| A3 established LAN flow | bb2f0294 a3w | After confirmed Internet disable, no post-confirmation delivery of new denied frames; allowed client completes | Stream r2 `2c00e4c962c46e3841a408215c8c5229`. Disable `4f5c92f27a109cf0ef1dcdb8a209cede`. Guest continued 332 STREAM_READ rows after confirm while L1 completed 360. Fresh deny `TCP_UNREACHABLE`. Restore after re-enable. See `internal/pr333-bb2f0294-a3-stream.md`. | product fix Codex-owned | internet restored | FAIL |
| A4 Host / Forward | bb2f0294 a1i | Host isolated; explicit loopback Forward works | Host `c98e0256bded6e5b422d9016a7b93dcc`. Forward `b0fbb697922abeeefca6efa240967610`. Create `031c0ba47e343b3088a1db9cb30e3b2e`, delete `5059e40d5953470a5e19a589559e16b7`. | installed | Forward deleted | PASS |
| A5 stop-before-delete | bb2f0294 l1a | Running delete refused `DELETE_REQUIRES_STOPPED`; stop then delete; native absence | Running delete `adc9d2738dd18a7908868cf20b4c3379` FAILED `DELETE_REQUIRES_STOPPED`. Stop `d24e7b8026d37523fab0d668977349a0`. Delete `019ab7cc537d600c11f4f94e92a4919c`. Helper `e90afd62ca77d6eceb9f45c780a67cde` PASS. RESOURCE_BUSY distinguished from DELETE_REQUIRES_STOPPED. | installed | D deleted | PASS |
| A5 concurrent restart/update/delete | bb2f0294 l1a | Concurrent restart+update succeed; overlapping delete is RESOURCE_BUSY not DELETE_REQUIRES_STOPPED | Concurrent delete r2 `2d380869a1c384f55b06839776abcb52` `PR333_A5_CONCURRENT_DELETE=PASS`. Overlapping delete `NOT_ADMITTED` while restart `f0b877e5fceba8674707233c1352ae88` DISPATCHING. Later delete `ec327f8fb5adbcf7e2be93927566a766` SUCCEEDED. Remainder `7fa253546d7eb1992e0f4b5c49a0e1b0`: restart `efb7c97508516356aac2431ebf0c83dd` and update `e7f076145c2659f9872f2d52c22a86b9` SUCCEEDED. | installed | C deleted | PASS |
| A5 live TCP revoke | bb2f0294 l1a | Live TCP drops after revoke | Matrix `201da25cf50907fd6c35c53479229955`: grant `f490f96f8a9b56c9bd82773cab093561`, HOLD_STATUS OPEN then DROPPED after revoke `e86ee455a05c1b8916e2b4f5eaeae5db`. | installed | grant revoked | PASS |
| A6 Peer retention / NIC / unexpected port | bb2f0294 l1a / a1i | Start/restart keep originally verified NIC/UUID; Peer retained; foreign port refuses Create | Peer retain `c106645308423ca67eb2997fd85fab90` PASS. Unexpected port `35551f42e0e77a400cf658e5dc659987` `PR333_A6_UNEXPECTED_PORT=PASS`. Create with foreign port `ddda1baa2d8a84419bbb4b786e382ad9` FAILED; after removal create `895275c2c480545f6a0bfc1178b058d7` SUCCEEDED. | installed | probe deleted | PASS installed; between-read VLAN/route/incarnation injection unobserved |
| A7 surviving parent extra layer | bb2f0294 a7p | Child controller, inner guest UDP, child reboot | Nested Incus init failed `apparmor_parser` exit 243. Inner guest sender, `--positive` UDP and child reboot not started. Parent Stopped. See `internal/pr333-bb2f0294-a7-extra-layer.md`. | topology BLOCKED | parent retained Stopped | BLOCKED |
| A8 hosted | bb2f0294 CI | LAN table receipt markers removed | Empty `156939655840`, settled `156939655566`, original `156939655942` all `P2_LAN_TABLE_RECEIPT_MARKERS_REMOVED=PASS`. | hosted | n/a | PASS |
| A8 installed | bb2f0294 a8 | Decline, interrupt uninstall/resume, interrupt each install phase, empty reinstall, populated teardown | CONTROLLER_DOCTOR `8237008362fff49ebb7252fe4e68042c`. STAGE `62d0febf94b97616b815b8795f1b13f5`. ACTIVATE `ecddf7006ebf6df0661750a189d0199d`. INSTALLED_STATUS `8bb11e75079fc028948013ad8ed277c5`. Decline `e25de2746129b76e314e50bb95738dc3`. Interrupt uninstall `8dc3de472669f50f13ea4c9ee133817f`. Reinstall `9c2d2b7d43e2017476d3a9cb16031653`. Populated teardown `ef482aa5a939d4361de298928f006d17`. Later-phase recover reported `STAGE_UNEXPECTED_LOCAL_ARTIFACT` after install already active; doctor stayed ready. | installed | populated Boxes deleted with uninstall | PASS installed; exceptional UNKNOWN teardown remains hosted-only |
| A9 empty hop | bb2f0294 a9e | Empty candidate ↔ 1.7.1 | Downgrade `253f5a4648028126e69615666b6b6250`. Re-upgrade `8d08c2c1df239608cb1d41978ca53027`. Digest after re-upgrade `3bd37f67…` changed with uplink ifindex. | installed | lab retained | PASS with digest caveat |
| A9 retained Forward/Peer hop | bb2f0294 a9f | Stopped retained Forward and confirmed Peer survive hop; post-hop packets | Hop `6be4ac2d995d610130f0d5454165b81b` `A9_LEDGER_ROWS_UNCHANGED 4`. Post-hop `1635300581a7de295019276eddf5facc`. UUIDs a `73a8a2e6…` b `4bf39580…` f `4c4b42a1…`. | installed | Boxes stopped after post-hop | PASS |
| A9 Shares / revoked | bb2f0294 a9p | Confirmed Peer, revoked controls, Shares survive hop | Hop `a371fccea012c55a60e0c2a0465c8808`. Packets `41dd599b99957164a12785cfb2d60369`. | installed | Boxes stopped | PASS |
| A9 historical runtime | bb2f0294 a9h | Legacy boot/start/packets and complete hop | Hop `e093717d612d56d0841ef3ac1f21a3ec`. Packets `1198163acf2fc38a9ba4b18f58061286`. Digest `46a2e26e…` matched. | installed | Boxes stopped | PASS |
| A9 preparation refusals | bb2f0294 a9r v1.7.1 | Running, Peer, Forward, mixed, autostart, missing uplink, stale approval, missing protocol | Upgrade refusals `a7ad78e859958a8b89987b9ea4336f80`. Drift `cd4239f4eb999906d27afd71b1240a0e` `UPGRADE_REVIEW_CHANGED_OR_BLOCKED`. Missing protocol on a9e `0cac01ede8ff2df725a03ba717856f3b` `UPGRADE_DOWNGRADE_EXPLICIT_REQUIRED`. Ledger running r4 `45a816d526e63651882e38eccf08071f`: running-only `LAN_PREPARATION_REQUIRED boxes=1 blocking_peer_rows=0 blocking_forward_rows=0`; Peer `boxes=2 blocking_peer_rows=1`; Forward `boxes=1 blocking_forward_rows=1`. Earlier mixed running `7f379ba610a3b7dd4e731f307c34a379` and autostart `d4a932449941d0fafcbddb706cb58d84`. Native-only running/autostart helper PASS lines are not credited. Stopped+autostart-off plan with a live Peer was ready (`83afb344241a582f3d86d75966cae5bc`); start of the stopped grant source was refused `DEPENDENCY_REVIEW_REQUIRED`. | installed | Forward deleted; Boxes stopped autostart false | PASS running/Peer/Forward/mixed/autostart/uplink/stale/missing-protocol; unsettled-operations refusal OPEN |
| A9 interrupt | bb2f0294 a9e / a9r | Interrupt both directions at record publication, guard, partial ACL, binary switch, handoff; resume original | Empty DRAINING interrupt downgrade `7f7706217da131820f32c39d5d6dee19` and upgrade `46714111c7d600ec7c0c3796bb5d1b74` helper FAIL; originals later completed. Migrating helper on a9e `698cd93bb26ed652e602b1d9a9a46c86` fired on the already-present LAN record and did not hold; lab remained candidate. Two-ACL upgrade hold `e4c7191469e2bd19fa8ded930826fce6` phase ACTIVATING, changed ACLs grant-src and off, four unchanged; resume original `8cc0112783181dc47b3451f76730432e` COMPLETE review `27645d32…`. Two-ACL downgrade hold `f7db10cc16c33620d5b6c5cf13e3e364` same partial set; resume `4316d019f8924445948a3c965c4cf951` COMPLETE review `a60408b4…`. UUIDs unchanged. After reverse resume a9r is v1.7.1, `bw_lan_` absent. | installed | a9r v1.7.1 Boxes stopped; a9e candidate | PASS two-ACL upgrade and downgrade with original resume; FAIL empty DRAINING/migrating hold; record publication / guard / handoff / binary-switch empty sites remain OPEN |
| A10 public WAN IPv4 | bb2f0294 a10x | Reviewed public exit; guest on/off/on; protected deny; capture | WAN `f2a58362c53d99a5a63e1e9874a9d9d7` PASS. Capture r2 `2739c90fe3934165cddfee0003f013a8`: GUEST_WAN_ON 200, protected denied, L1 WAN 200, pcap 16949 bytes, PACKET_TOTAL 55, GUEST_SRC 0, L1_SRC 55, PROTECTED_EXACT 0. Capture is WAN-on path after the earlier off interval. | installed | guest retained | PASS IPv4; WAN-off interval not separately recaptured |
| A10 nested churn | bb2f0294 a10x | L2 isolation, grant, foreign isolation, NIC churn | Churn `c0704b2fd674f811521bc883378610d2` PASS. Foreign leftover `pr333-a10-foreign` still Running on nested default project. | installed | g1/g2 retained | PASS nested IPv4 churn |
| A10 public WAN IPv6 | bb2f0294 a10x | Independent IPv6 WAN | L1 default IPv6 is protected `eth0`; L1 `curl -6` fails. | topology gap | guest retained | OPEN |
| A11 Doctor / CLI-MCP | bb2f0294 a9e | Healthy and drifted read-only; CLI/MCP match docs | Healthy `d675827993f3e5489479436aebbfc798`. Drift `cd83a1839a7997e240557712d605f51b`. CLI/MCP `42ca26ec1a44a5eb31d36d10ad5f59a7`. | installed | LAN record restored | PASS |
| A12 | deferred | Owner excluded A12 | No new A12 work. | none | dedicated labs retained | deferred |

Details: `internal/pr333-bb2f0294-*.md`.

## Remaining blockers

- A3/A10 public IPv6 remain OPEN. Nested L1 public IPv6 HTTPS control still fails with curl 7.
- A7 extra-layer child controller remains BLOCKED. d788 `--preflight` refused the same-controller receiver. Parent was not rebooted. Independent positive receiver proof is not cold-boot proof.
- A6 true between-read VLAN/route/incarnation injection remains unobserved because project/native policy prevents the mutation.
- A9 remaining empty interrupt sites and unsettled-operations refusal are PASS on d1f5cb76. Digest recomputation on a3w MATCH True. Two-ACL successes remain retained from bb2f0294.
- A1, A2, A4, A5, A6, A8 and A11 installed PASS on d1f5cb76. A8 exceptional UNKNOWN teardown remains hosted-only.
- UNKNOWN originals remain locked.

## Recommendation

**HOLD.** Required A1–A11 rows are not all PASS on `d1f5cb76`. Keep the PR in draft. No merge or publication. A7 remains BLOCKED without a surviving receiver outside a rebooting controller. Public IPv6 stays OPEN until an independent IPv6 path exists. A8 is now PASS on d1f5. Do not weaken protected prefixes.
