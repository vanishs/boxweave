---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 retained Forward/Peer and historical runtime on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. v1.7.1 binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`. PR remains draft. This updates earlier notes that retained Forward/Peer and historical runtime were OPEN.

## Retained Forward/Peer

Lab `pr333-bb2f-a9f` UUID `6104e075-279b-4886-afd4-b087228a5af1`. Forward seed `657ed12af73c3071a617fc00cff4afba` `PR333_A9_RETAIN_FORWARD=STOPPED_FIXTURE` UUID `4c4b42a1-8289-4491-9188-6229fcfd3813`. Peer seed `62c1de19dbee1eb38b332e8ec5a0c0bd`. Checkpoints `80f0bd58c675ee1facdac8b3ba7d21d5`. Hop `6be4ac2d995d610130f0d5454165b81b` guest exit 0 `A9_LEDGER_ROWS_UNCHANGED 4` `PR333_1C7F_A9_RETAIN_ROUNDTRIP=PASS` (helper name leftover). Post-hop `1635300581a7de295019276eddf5facc` `PR333_1C7F_A9_RETAIN_POSTHOP=PASS`. UUIDs a `73a8a2e6-af53-4ab5-8f9b-0a4b3ef0eeba`, b `4bf39580-0763-4958-b805-f5dfc40506a5`, f `4c4b42a1-8289-4491-9188-6229fcfd3813`. Forward marker `A9F`. `A9_LEDGER_ROWS_UNCHANGED 5`. Three Boxes stopped after packets.

## Historical runtime

Lab `pr333-bb2f-a9h` UUID `3bb58571-dc16-4a49-9c91-f9db56ce3e97`. Hop `e093717d612d56d0841ef3ac1f21a3ec` `PR333_A9_HIST_ROUNDTRIP=PASS`. Digest `46a2e26e3d4575f6dafa59540db0944d20e84c8bada74f1aef1041e1dff6dce3` matched UPGRADE_DIGEST and REUPGRADE_DIGEST. Candidate packets `1198163acf2fc38a9ba4b18f58061286` `PR333_A9_HIST_PACKETS=PASS`. Stop `2db6b68d449f8feb94e3d656b9b195ff`.

## Shares

Shares/revoked hop on `pr333-bb2f-a9p` remains the earlier PASS: hop `a371fccea012c55a60e0c2a0465c8808`, packets `41dd599b99957164a12785cfb2d60369`.

## Verdict

A9 retained Forward/Peer hop, Shares hop and historical runtime are **PASS** on this pinned build.
