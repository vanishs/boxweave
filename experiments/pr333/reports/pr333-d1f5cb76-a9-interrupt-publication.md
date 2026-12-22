---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 empty DRAINING, publication, digest and index on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Candidate binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. PR remains draft. Two-ACL upgrade and downgrade holds with original resume on bb2f0294 are retained from `internal/pr333-bb2f0294-a9-refusals-interrupt.md`. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` remains parked.

The previous empty DRAINING helper FAIL on bb2f treated a completed original as a hold. The d1f5 helper requires idle and interrupts only a fresh DRAINING transition for the intended original.

## Empty DRAINING hold and original resume

Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. v1.7.1 apply L0 `6cd391c55159cb80c96614bee2594056` `PR333_V171_FRESH_APPLY=PASS`. Candidate build L0 `1735b807714d585616c9d29d68d0817a` binary `95fad942…`.

DRAINING helper `/root/pr333/pr333_d1f5_a9_interrupt_draining.py` hash `f312a93ad1c0327a4d77dd1940e496f320a635a1a2509d4ae42f243630e8c6fb` mode 755. Delivery L0 `403b9cd617a6ce9d7cabbb2efe14d264`. Hash verify L0 `dc3b7026774ca057f14a59c3a6c785c7`.

Interrupt L0 `18e0e2453a775e11b2e600458a8b0d31` guest exit 0 native `dda44b66-0902-452f-b16d-6f235e59cac3` `PR333_A9_INTERRUPT_DRAINING=HELD`:

- PHASE_BEFORE IDLE. RECORD_BEFORE final False tmp False.
- Plan review `4976972eb69998297b0c5cafd87421acf95646576052835ba93d24b862115fcc`. lan_sha256 `7d69377bea0e855685c1f47e04632583a76f71b639b1f1272985a20c42fdde45`. Uplink eth0 Index 235. Protected unchanged. Target commit `d1f5cb76`.
- Poll observed IDLE then DRAINING. RECORD_AT_INTERRUPT still no tmp/final.
- PHASE_AFTER DRAINING. PUBLICATION_TMP_SEEN False. Binary still 1.7.1. HELD_REVIEW `4976972e…`.

Resume helper `/root/pr333/pr333_d1f5_a9_resume_original.sh` hash `45f071cbe771c5fe5fc80ea81c8fa0999b293aeec335ed631bc84216cdf562c9`. Delivery L0 `f74fd22209712cf226f7e24f935624c7`. Hash verify L0 `88166337a3d535808041aee7cabd0bb7`. Resume L0 `2da663310c3c844acc6407cfdf458cd0` native `f317cea9-6fc6-425b-ad02-2e3e8eae249d` `PR333_A9_RESUME_ORIGINAL=PASS`:

- STATUS_BEFORE_RESUME still DRAINING review `4976972e…`
- Resume COMPLETE. UPGRADE_COMPLETE. STATUS_AFTER_RESUME IDLE.
- Installed 1.8.13 `d1f5cb76`. LAN_DIGEST `7d69377b…` matched the original plan. Uplinks eth0 Index 235. Protected unchanged.
- Resume used `--upgrade-resume` with the original review and no LAN flags.

## Temporary publication hold and original resume

Lab `pr333-d1f5-a9pub` UUID `b990e303-582d-4bc0-9e8b-46c2e6dff199`. Create L0 `a6d65480e99096d6f424bccbcef0f620`. Nested setup L0 `c7cf7841ee0c5ed30fa66a7950f1dba1` `PR333_NESTED_HOST_SETUP=PASS`. Fetch L0 `28419d9f2c22d5f040c2fde8d62d8734`. Apply L0 `35e39df01b9717b7999fe7300cb18969`. Build L0 `177454d9c9278973a94e11bf9cc2e3e5` binary `95fad942…`.

Publication helper `/root/pr333/pr333_d1f5_a9_publish_interrupt.py` hash `303fd9b8d9c9e75511f634f2aee06bd0f105ee088e331108553242f2b6db8323` mode 755. Bound to `/root/pr333/candidate` and a fresh work directory. Required no pre-existing LAN record. Delivery L0 `92233d8c81965e38248db71df00f5986`. Hash verify L0 `9e3c408224966b8c547dc4a5f11f4d85`.

Publication L0 `d196aabd3ebab6ba5259d9cdad808010` guest exit 0 native `f1b37a6a-d234-4e7a-a030-15c274944919` `PR333_A9_LAN_PUBLISH_D1F5=PASS`:

- RECORD_BEFORE final False tmp False. Plan digest `28f1e1482fd18cdfe8e1a8a9bbe6fdb9e42dc95a8d0fc47100f519c6ef72af64`. Review `b0bda9b7a32067fa96e6a104841532d77e1b13b4714711b137cfa198f5296728`.
- TMP_SEEN uid=0 mode=0o600 nlink=1 size=552 sha256 `70b97051dfc0e1aa374a34d06a169bf1638593457e21c972ca9b97383c70eab6`.
- STATUS_WHILE_FROZEN and STATUS_AFTER_INTERRUPT phase ACTIVATING. TMP_AFTER_KILL size 552 same sha. Final absent.
- Resume original review COMPLETE. Installed `d1f5cb76` 1.8.13. FINAL_SHA `70b97051…` matches frozen tmp. tmp gone.

Product publication writes half the approved bytes, then the remainder, then `RENAME_NOREPLACE`. This run held after the complete tmp write and before rename. Mid-write prefix `0 < size < 552` was not observed. Suspect residue was not erased.

## Digest versus interface indexes

v1.7.1 plans on a9pub before hop, helper hash `580cef44c7c93a702055c90efa42e00c7790b11c3eb1b5b79c7048e509a65633`. Delivery L0 `1716ffea7274090d449d6c844598638d`. Hash verify L0 `d845d25defaaa5c4540fc853489d3b68`. Plans L0 `aba28845bb42ac1494a9e57a71e67a9b` `PR333_A9_V171_DIGEST_PLANS=OBSERVED`:

- Live eth0 Index 237 MAC `8e:64:a2:0b:6d:e1`
- Same Protected lan_review `28f1e148…` review `b0bda9b7…`
- Extra `192.0.2.0/24` lan_review `8e6c3037d6a093bc5dc09558ddf186a0f8caea6ba020685b8f7b3fc33c488200`
- POLICY_DIGEST_CHANGED True

After hop on a9e, digest compare L0 `815603f9d9980a87bbf2da985da9ea81`: INDEX_MATCH True, MAC_MATCH True, digest `7d69377b…`. Same-protocol upgrade plans refused `LAN_EXIT_CHANGE_UNSUPPORTED` because the lab is already the candidate. Pre-restart inventory L0 `7b1ce0ba8a6e2b19c4c9d01861f0dbf0`: digest `7d69377b…`, recorded and live uplink Index 235, owner Index 3.

After-power helper `/root/pr333/pr333_d1f5_a9_after_power.py` hash `90736e8a867391c512d546dcf222e8a20d85f21a06f5afc18054b2623bc025bb` mode 755. Delivery L0 `cbcee72d9deff2c3c6ecbe55c53098ff`. Hash verify L0 `731ddab452b57fb9eb93036a75ba041a` matched. Mode 493.

Before nested restart of a9pub, L0 `c24f7d7a9f01dfeeaed9e461b308f7da`:

- RECORD digest `28f1e148…`. Recorded uplink Index 237. Recorded owner Index 3.
- LIVE_UPLINK index 237 MAC `8e:64:a2:0b:6d:e1`. LIVE_BRIDGE index 3.
- DOCTOR_RC 0. ready true.

Nested restart L0 `74fbe7c0b8a1e527909034f0093aa8e0` SUCCEEDED. This is a nested lab restart, not an A7 parent reboot.

Immediate after-restart L0 `4d7a96b956c4acfdec910133ea9ad22a`:

- Digest still `28f1e148…`. Recorded uplink Index still 237. Recorded owner Index still 3.
- LIVE_UPLINK index **239**, MAC unchanged. LIVE_BRIDGE index **2**.
- DOCTOR_RC 1, CONTROLLER_INACTIVE, because services had not yet started. That early doctor is not the settled verdict.

Settled after-restart L0 `0c96a3df1ac563a06a37fe9f10355120`:

- Same digest `28f1e148…` and same recorded indexes 237 / 3.
- Live uplink 239, live bridge 2, MAC unchanged.
- DOCTOR_RC 0. ready true. operator_summary HEALTHY_OBSERVED. controller_protection MATCH.

Index-only reboot therefore changed live ifindex while the recorded LAN digest stayed the same. Policy digest change on v1.7.1 plans was observed separately. The digest requirement is recorded, not waived: recorded digest still includes the pre-reboot indexes, and live rebind after name/MAC match is the observed runtime behavior.

## Verdict

| Case | Verdict |
| --- | --- |
| Empty DRAINING fresh-transition hold | PASS |
| Original resume after empty DRAINING hold | PASS |
| Two-ACL upgrade/downgrade holds | retained PASS from bb2f |
| Temporary publication hold after complete tmp write | PASS |
| Mid-write publication prefix | PASS on `pr333-d1f5-a9mw`; see `internal/pr333-d1f5cb76-a9-midwrite.md` |
| Policy digest change on extra Protected prefix | observed |
| Index-only live ifindex change after nested reboot, digest unchanged | observed |
| Guard / handoff / binary-switch / reverse publication interrupt sites | OPEN |
| Unsettled-operations preparation refusal | OPEN |
