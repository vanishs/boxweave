---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 remaining interrupt sites and unsettled-operations on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Candidate binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. PR remains draft. Two-ACL upgrade and downgrade holds with original resume on bb2f0294 are retained from `internal/pr333-bb2f0294-a9-refusals-interrupt.md`. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` remains parked.

Lab `pr333-d1f5-a9g` UUID `5f703e26-38f6-4e12-8bd0-7adde850b0b5`. Create L0 `89596fd2a91504fe303c982a20391c92`. Nested setup L0 `635b37a7d35673a1f7bfc9c0c65d4824` `PR333_NESTED_HOST_SETUP=PASS`. Fetch L0 `1dbd1edcf08a6bf7ff29fc58e72a84bd`. Apply L0 `0a6749b58261e20fa3cea853d835343a` `PR333_V171_FRESH_APPLY=PASS`. Build L0 `e5e9e5ae8c1e555c48e9066b9fdcfb9b` binary `95fad942…`. Host `781d5aeec98e7382cc0c9d78278d6998cf71848a189853308fc1940e6887b0c6`. LAN digest `79f2e302c6e44de5b300187d083cd7aac5f465576b9205da534c715cb216d641`. Uplink eth0 Index 245. Bridge incusbr-1001 Index 3.

Helper hashes and modes verified 755 before invoke. Resume used `--upgrade-resume` with the original review and no LAN flags.

## Guard interrupt and original resume

Helper `/root/pr333/pr333_d1f5_a9_interrupt_guard.py` hash `732c576d209753729402e940f07fb047869dfa5168b5959431ede3443cf1b83d`. Delivery L0 `4abd137c50a01efbbcd5f1f294003890`. Hash verify L0 `49f3fa3ead071d28e7de6044034552bc`.

Interrupt L0 `1840fcdf2e8eb8c4b54ff38138ce934a` guest exit 0 native `f739c24e-cacb-4d78-8a4e-78a4eb508490` `PR333_A9_INTERRUPT_GUARD=HELD`:

- PHASE_BEFORE IDLE. STATE_BEFORE no LAN record, no `bw_lan_*` table, binary `5c0a32e6…`.
- Plan review `27cbbc04e0b5e049ac9b2da49afabe31af8e2fa2493f4e510f64c906d76a155a`.
- POLL observed IDLE then DRAINING with no table, then ACTIVATING with `bw_lan_06fe7546881abc2d` and final LAN record.
- STATE_AT_INTERRUPT table present, final size 552, binary already `95fad942…`.
- PHASE_AFTER STARTING. Original held. HELD_REVIEW `27cbbc04…`.

Resume helper `/root/pr333/pr333_d1f5_a9_resume_held.sh` hash `7a52c1a7f1d802d93b2d4b7e5f25933d75ff7912f2c310e898b18448a1e7e0f2`. Delivery L0 `0b1af0a9288c604aa12ee5c28e5569fe`. Resume L0 `66438dd924d04f939ce7b0973199082f` native `608879ca-024b-4890-aabe-246fe06edf2a` `PR333_A9_RESUME_HELD=PASS`. PHASE_BEFORE_RESUME STARTING. Resume COMPLETE. Installed 1.8.13 `d1f5cb76`.

## Reverse publication interrupt and original resume

Helper `/root/pr333/pr333_d1f5_a9_interrupt_reverse.py` hash `dfa6f014e7484c5da0b901aa26ed9eacba6cd74fac6092728369902764d0269e`. Delivery L0 `4abd137c50a01efbbcd5f1f294003890`.

Interrupt L0 `ff5fc07ef5ae7e2574ca76258b6fff81` guest exit 0 native `56482c72-980d-46f0-bbd4-91e20a4b3440` `PR333_A9_INTERRUPT_REVERSE=HELD`:

- PHASE_BEFORE IDLE. STATE_BEFORE record present, table `bw_lan_06fe7546881abc2d`, binary `95fad942…`.
- Plan review `392f698dd67e74bbff36e3f0915bcf42d9f35b52103b396756c7e89bf0a52ec9`.
- POLL observed DRAINING with record and table still present, then STARTING with record absent and table absent.
- STATE_AT_INTERRUPT binary already `5c0a32e6…`. PHASE_AFTER STARTING. `upgrade-status` also printed `UPGRADE_ORIGINAL_RECEIPT_CHANGED` during the interrupt window.
- Original held. HELD_REVIEW `392f698d…`.

Resume L0 `1026d18b1e6e4270504b3fc3c256f884` native `11141d2f-3d3c-4fd6-b526-83f43ab4f352` `PR333_A9_RESUME_HELD=PASS`. Resume COMPLETE. Installed v1.7.1.

## Binary-switch interrupt and original resume

Helper `/root/pr333/pr333_d1f5_a9_interrupt_binary.py` hash `22e41077227f6b1b1325f34e6367022aa4d106a0df4a671d55ab7efb00e85685`. Delivery L0 `4abd137c50a01efbbcd5f1f294003890`.

Interrupt L0 `4ce9b4c2be4cf1a025695b7e30b202fb` guest exit 0 native `78a017b7-4a44-412a-9070-f910cd953589` `PR333_A9_INTERRUPT_BINARY=HELD`:

- BINARY_BEFORE `5c0a32e6…`. PHASE_BEFORE IDLE. Review `27cbbc04e0b5e049ac9b2da49afabe31af8e2fa2493f4e510f64c906d76a155a`.
- POLL observed DRAINING with source hash, then ACTIVATING with candidate hash `95fad942…`.
- PHASE_AFTER STARTING. BINARY_AFTER_INTERRUPT `95fad942…`. Original held.

Resume L0 `49943d75b1d4c3093047d5ef488d0beb` native `ff595071-9089-4fbc-9873-058f3cf26cff` `PR333_A9_RESUME_HELD=PASS`. Installed 1.8.13 `d1f5cb76`.

## Handoff interrupt and original resume

Helper `/root/pr333/pr333_d1f5_a9_interrupt_handoff.py` hash `4d64e89ca7ed7c01924bc147c1e94e23302d972327793a3c8f89fc7cbb57ff5c`. Delivery L0 `4abd137c50a01efbbcd5f1f294003890`.

Interrupt L0 `cb3c895956281c77c119d42f468526e5` guest exit 0 native `89f0631d-838c-4c67-8c79-932868894da0` `PR333_A9_INTERRUPT_HANDOFF=HELD`:

- PHASE_BEFORE IDLE. No fence or handoff file before apply. Review `392f698dd67e74bbff36e3f0915bcf42d9f35b52103b396756c7e89bf0a52ec9`.
- STATE_AT_INTERRUPT handoff true, fence false, LAN record absent, binary `5c0a32e6…`.
- PHASE_AFTER COMPLETE with `recovery_hint` `RESUME_DOWNGRADE_TARGET_STARTUP`. Original held for target startup cleanup.

Resume L0 `c9ec4c0c558162f66e9bdaeaf7918b4b` native `bdcb169b-b3ab-430e-943f-d7db23423ef1` `PR333_A9_RESUME_HELD=PASS`. STATUS_AFTER_RESUME IDLE. Installed v1.7.1. Historical handoff file remained after complete cleanup.

## Unsettled-operations plan refusal

First helper `/root/pr333/pr333_d1f5_a9_unsettled_plan.py` hash `9b1da19ddfb8e06bd589c637256c366df36aa85cabf83f044b0905728803c565`. Delivery L0 `273731ad69e4aaec6cf4a7edf23e6750`. Image import L0 `1d70089835b633cdb710332be4dbdf57` fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3`. Inner token L0 `3cad254cae7b9948443f105b211141fd` `PR333_INNER_TOKEN=PASS`. Run L0 `7b478184500ff621bd8f81917720bdab` guest exit 1: leftover running Box `10c95e70-bf5d-4eb4-b925-75e55ba43b3f` and in-flight exec `a7653d4d8c4dc928bda2786ed5d0143f` produced `LAN_PREPARATION_REQUIRED boxes=1`. That helper FAIL is retained and is not the unsettled-operations verdict.

Second helper `/root/pr333/pr333_d1f5_a9_unsettled_plan_r2.py` hash `dbeddb30f7599e49545e275aa223c665843e5be83e069110963bb5ae4154c5f3`. Delivery L0 `f97806a6421de85e65ed2329c9b4302f`. Hash verify L0 `c6f3633dec3d693c3c4ef51162857a38`. Run L0 `d02cb9bd6f35e84c41d50634cfec630d` guest exit 0 native `b6ae8783-f5a9-4419-9bce-33bcb2699999` `PR333_A9_UNSETTLED_PLAN=PASS`:

- Leftover exec `a7653d4d8c4dc928bda2786ed5d0143f` SUCCEEDED. Leftover Box stopped `f9323209d287368fbf438c55c1e51c00`.
- Create original `a0576e4fc16b831f42b57c0d25d47ba2` was VERIFYING at plan time.
- PLAN_RC 1. `ready` false. `pending_originals` 1. `owned_boxes` 1.
- Blockers: `LAN_MIGRATION_REQUIRES_SETTLED_ORIGINALS`, `UPGRADE_UNSETTLED_PERSISTENT_WORK: operations (count=1)`, `UPGRADE_NATIVE_OPERATIONS_ACTIVE: count=1`. Native sample `7e1a3b26-7012-4b6e-aaef-b1e85f0612e1`.
- Create later SUCCEEDED. No apply.

## Verdict

A9 empty guard, reverse-publication, binary-switch and handoff interrupt holds with original resume are **PASS** on d1f5cb76. Unsettled-operations plan refusal is **PASS**. Two-ACL successes remain retained from bb2f0294. Public IPv6 remains OPEN. A7 cold-boot remains BLOCKED. Experiment asset archive: branch `experiment/pr333-acceptance-assets` commit `7bc8ff4fe2e56c7c58ca21f01f51a1ac82d03118`. Paths: `scripts/pr333_d1f5_a9_interrupt_guard.py`, `scripts/pr333_d1f5_a9_interrupt_reverse.py`, `scripts/pr333_d1f5_a9_interrupt_binary.py`, `scripts/pr333_d1f5_a9_interrupt_handoff.py`, `scripts/pr333_d1f5_a9_resume_held.sh`, `scripts/pr333_d1f5_a9_unsettled_plan.py`, `scripts/pr333_d1f5_a9_unsettled_plan_r2.py`, `experiments/pr333/reports/pr333-d1f5cb76-a9-remaining-interrupt.md`, `experiments/pr333/INDEX.md`.

Merge recommendation HOLD.
