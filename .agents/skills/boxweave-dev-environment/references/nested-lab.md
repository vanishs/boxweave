# Nested lab setup, identity and candidate pin

Use the [lab tools guide](../../../../docs/development/LAB_TOOLS.md) for the current commands. Confirm the owned Box UUID, guest readiness, nesting and that the target is the inner host, not the outer controller.

1. Reuse a matching owned lab when the assertion allows it. Create a separate disposable fixture when clean initial state is required.
2. For an empty nested host, deliver `scripts/bob_nested_host_setup.sh`, verify digest and mode, then invoke `--exact-nesting-host` in a separate Exec. The script prepares Incus only.
3. Record checkout, binary and delivered-file identity with `scripts/bob_lab_identity.py`. Bind a built candidate with `scripts/bob_candidate_pin.py` or `scripts/bob_lab_build.sh`. After a HEAD change, classify the delta with `scripts/bob_lab_delta.py`, then recheck pin commit and binary `build-info`. Documentation-only movement can reuse the installed binary; a hosted digest is not that binary.
4. Plan exclusive delivery with `scripts/bob_lab_delivery.py`, verify guest digest and mode, then invoke the helper separately. Use copy when a verified file already exists on another owned Box. After `INVALID_INPUT`, stop that original and do not change its transport. Classify saved Operation and output receipts with `scripts/bob_lab_receipt.py` when the session already holds the L0 reply.
5. Import the Project image with `scripts/bob_lab_image.sh` only after the inner Project exists.
6. Install or reseal with `scripts/bob_lab_install.py`: MATCH pin, reviewed `install.sh --local-binary`, then installed identity. Refuse `commit=unverified` and a copied binary. Plan first; apply only with the reviewed Project and both review digests.
7. After install, `scripts/bob_inner_token.sh` may write a private receipt. Invoke inner loopback MCP with `scripts/bob_inner_mcp.py` or `mcp_lab.py --token-receipt`. Never print or commit the token.
8. For files larger than the compact MCP scenario limit, use native transfer or `mcp_lab.py transfer-upload`. After interruption, resume the original transfer from `next_range` with `mcp_lab.py transfer-resume`. Observe originals with `mcp_lab.py operation`; treat `RESOURCE_BUSY` as poll-original, paginate output until `ended`, and keep guest stdout when that text is the evidence. UNKNOWN remains inspect-only. Inventory saved Box and Operation lists with `scripts/bob_lab_inventory.py`; follow `next_cursor` even on an empty page, and do not recover from that report.
9. Before a reboot-survival or public-IPv6 observation, classify saved preflight with `scripts/bob_lab_preflight.py`. A shared-boot or protected-prefix receiver is `BLOCKED`. Missing public IPv6 upstream is `OPEN`, not guest denial. Do not reboot or retry that unavailable upstream from the helper.
10. Classify a saved harness matrix with `scripts/bob_lab_harness.py`. Empty samples, missing counters, UNKNOWN, MCP errors, table-name presence and Start SUCCEEDED cannot PASS isolation or refuse rows. Keep OPEN distinct from FAIL.

A successful setup or pin check is not installed acceptance.
