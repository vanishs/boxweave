# Nested lab development tools

Optional helpers for BoxWeave-on-BoxWeave work. They record identity, classify saved receipts, prepare a disposable nested host, and wrap the reviewed installer. They do not auto-apply install, grant authority, or turn a local observation into native acceptance. Prefer an existing tracked tool over a one-off lab script. See [script-first testing](AGENT_WORKFLOW.md#script-first-bob-testing) and [nesting](../design/NESTING.md).

Deliver each reviewed file to the exact owned Box, verify digest and mode with `scripts/bob_lab_identity.py`, then invoke it separately. Keep original Operation IDs. Do not hardcode one lab's Box UUID, address or binary digest into these tools.

## Identity and candidate pin

```sh
python3 scripts/bob_lab_identity.py --checkout /absolute/src --expect-commit "$SOURCE" --require-clean
python3 scripts/bob_lab_identity.py --checkout-status --checkout /absolute/src --expect-commit "$SOURCE"
python3 scripts/bob_lab_identity.py --file /absolute/scripts/example.py --expect-sha256 "$SHA256" --expect-mode 0755
python3 scripts/bob_lab_identity.py --binary /absolute/boxweave --expect-sha256 "$SHA256" --expect-build-commit "$SOURCE"
python3 scripts/bob_candidate_pin.py write --binary /absolute/boxweave --wrapper /absolute/install.sh --commit "$SOURCE" --output /absolute/pin.json
python3 scripts/bob_candidate_pin.py check --receipt /absolute/pin.json --expect-commit "$SOURCE"
```

A matching pin or identity report is byte evidence, not install approval. `--expect-build-commit` compares the binary `build-info` commit after a HEAD rebind. Compare installed `build-info` separately after activation. `--checkout-status` reports `MISSING`, `DIRTY`, `WRONG_COMMIT` or `MATCH` before `bob_lab_build.sh`. A missing checkout is not a candidate rebuild.

## Delivery, original receipts and evidence

Plan exclusive delivery from the local reviewed file, then deliver with the selected native route and verify the guest digest and mode:

```sh
python3 scripts/bob_lab_delivery.py plan --file /absolute/scripts/example.py --destination /absolute/guest/example.py --mode 0755 --output /absolute/delivery.json
python3 scripts/bob_lab_delivery.py plan --file /absolute/scripts/example.py --destination /absolute/guest/example.py --mode 0755 --copy-from /absolute/other-box/example.py --output /absolute/copy.json
python3 scripts/bob_lab_delivery.py verify --plan /absolute/delivery.json --receipt /absolute/guest-identity.json
python3 scripts/bob_lab_delivery.py followup --plan /absolute/delivery.json --receipt /absolute/refusal.json
```

Files up to 65,536 bytes use exclusive `box_file_apply`. Larger files use native transfer. A verified file already present on another owned Box can use native copy. Record the local mode separately from the required guest mode. After `INVALID_INPUT` or `NOT_ADMITTED`, stop that original. A later copy or transfer is a new logical mutation; do not change the refused request's transport. If verify reports matching bytes and a mode mismatch, chmod the guest file and re-verify; do not re-upload.

Cloud or connector sessions that already hold an L0 receipt can classify the next read without dispatching:

```sh
python3 scripts/bob_lab_receipt.py next --receipt /absolute/operation.json --expect-id "$OPERATION"
python3 scripts/bob_lab_receipt.py output --receipt /absolute/output.json --expect-id "$OPERATION"
python3 scripts/bob_lab_receipt.py transfer --receipt /absolute/transfer.json --expect-id "$TRANSFER"
python3 scripts/bob_lab_ready.py --box /absolute/box_get.json --wait /absolute/wait_ready.json
python3 scripts/bob_lab_activity.py --receipt /absolute/box_activity_get.json
python3 scripts/bob_lab_inventory.py --boxes /absolute/box_list.json --operations /absolute/operation_list.json --files /absolute/box_file_list.json --prefix owned-
python3 scripts/bob_lab_evidence.py --item delivery --commit "$SOURCE" --box-id "$BOX" --operation-id "$OPERATION" --guest-exit 0 --identity /absolute/identity.json --operation /absolute/operation.json
```

`RESOURCE_BUSY` and in-flight states poll the original. `INVALID_INPUT`, `NOT_ADMITTED`, `CONTROLLER_OR_NATIVE_UNVERIFIED`, `RESOURCE_NOT_FOUND_OR_NOT_OWNED` and other MCP tool errors stop that original. `OUTPUT_PENDING` reads the original output. `REQUEST_INTERRUPTED` inspects the original. Native `Running` is not guest readiness; classify a saved `box_get` plus `box_wait_ready` receipt with `scripts/bob_lab_ready.py`. `box_wait_ready` `TIMED_OUT` / `READINESS_DEADLINE_ELAPSED` is not proof that the guest is unready and is not a reason to replace the lab; Exec may still work, especially while a parked UNKNOWN fences readiness. `UNKNOWN` stays parked. `UNKNOWN_BLOCKER` stays inspect-only. Operation `SUCCEEDED` is not guest success: a recorded nonzero `guest_exit_code` stops that original after any required output read. Output pages follow `next_offset` until each stream has ended. An ended empty page with a later offset is still incomplete. A complete output page with a nonzero exit is `GUEST_EXIT_NONZERO`, not PASS. Saved transfer progress with `next_range` resumes that original; `AWAITING_COMMIT` commits that original; never begin again. List pages, including `box_file_list`, follow `next_cursor` even when the page is empty, and `complete: false` stays incomplete. `scripts/bob_lab_activity.py` follows activity cursors and keeps `attention_complete: false` from certifying absence. A claimed PASS without MATCH identity, SUCCEEDED state and guest exit 0 is recorded as OPEN. `scripts/bob_lab_evidence.py` exits nonzero unless the pack verdict is PASS. When product HEAD moved by documentation only, keep the installed commit and binary digest distinct from the product HEAD and from any hosted CI digest. Loopback clients still wait with [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`. These helpers do not poll, recover or settle UNKNOWN.

Classify a saved matrix fail-closed before crediting a harness PASS:

```sh
python3 scripts/bob_lab_harness.py --matrix /absolute/matrix.json
```

Empty samples, missing required counters or fields, `UNKNOWN`/`TIMED_OUT`, MCP tool errors, nft table-name presence, Start `SUCCEEDED` and a caller-stamped `traffic.pass` cannot PASS an observe, refuse or isolation row. Isolation stays `OPEN` until a deny probe records `expected: deny`, an observed drop or refuse, and a non-empty packet or byte sample. Delivered traffic against an expected deny is `FAIL`. The helper does not recover UNKNOWN or invent a refuse from a missing Ready row.

## HEAD rebind, receiver and public IPv6 preflight

Classify a HEAD movement before rebuilding or reusing installed rows:

```sh
python3 scripts/bob_lab_delta.py --installed-commit "$INSTALLED" --product-head "$HEAD" --checkout /absolute/src --from-commit "$INSTALLED"
python3 scripts/bob_lab_evidence.py --item reuse --commit "$INSTALLED" --product-head "$HEAD" --installed-commit "$INSTALLED" --installed-digest "$DIGEST" --hosted-digest "$HOSTED" --box-id "$BOX" --operation-id "$OPERATION" --guest-exit 0 --identity /absolute/identity.json --operation /absolute/operation.json
```

Documentation-only or helper-only deltas may reuse the installed binary. Product source changes require a rebuild. A hosted digest is never the nested lab binary identity.

Receiver and public-IPv6 checks classify saved observations. They do not reboot, and they do not retry an unavailable upstream:

```sh
python3 scripts/bob_lab_preflight.py receiver --observation /absolute/receiver.json --protected-prefix "$PREFIX"
python3 scripts/bob_lab_preflight.py ipv6 --observation /absolute/ipv6.json
```

A receiver that shares the controller boot identity, sits on a caller-supplied protected prefix, or is unreachable is `BLOCKED`. A different boot ID alone is not independence; reboot survival must be observed. `curl -6` exit 7 is missing upstream, recorded as `OPEN`, and is not guest denial. Routed IPv6 remains a separate observation.

## Nested host, image and candidate build

Run these only as guest root inside an owned empty nesting-capable Ubuntu 24.04 Box:

```sh
sh scripts/bob_nested_host_setup.sh --exact-nesting-host
sh scripts/bob_lab_image.sh --exact-nested-lab PROJECT
sh scripts/bob_lab_build.sh /absolute/src "$SOURCE" /absolute/dest
```

Host setup installs a signed Incus package and initializes an empty daemon. It refuses a populated Incus or BoxWeave tree. Image import reuses an existing `boxweave-ubuntu-24.04` alias in `default` or a `user-UID` Project. Candidate build requires the checkout Go pin and CGO already available; it does not download a compiler or install the binary.

## Reviewed install reseal

`scripts/bob_lab_install.py` requires a MATCH pin, refuses `build-info.commit=unverified`, and refuses a copied `/usr/local/bin/boxweave`. Plan is the default. Apply needs the reviewed Project and both review digests from that plan. After apply or a later `--action observe`, the helper re-runs installed identity and service checks. Do not treat `cp` as install, and do not auto-answer installer approval.

```sh
python3 scripts/bob_lab_install.py --exact-owned-lab --pin /absolute/pin.json --expect-commit "$SOURCE" --action plan --mode fresh --lan-uplink "$UPLINK"
python3 scripts/bob_lab_install.py --exact-owned-lab --pin /absolute/pin.json --expect-commit "$SOURCE" --action apply --mode fresh --project "$PROJECT" --confirm-host-sha256 "$HOST_REVIEW" --review-sha256 "$NATIVE_REVIEW" --lan-uplink "$UPLINK"
```

Use `--mode upgrade` to reseal an existing controller with the reviewed upgrade digests.

## Inner token and loopback MCP

After a reviewed fresh install, an owner-only loopback token receipt can be created without printing the token:

```sh
sh scripts/bob_inner_token.sh --exact-installed-lab PROJECT /absolute/token.receipt
python3 scripts/bob_inner_mcp.py --exact-installed-lab --receipt /absolute/token.receipt host-status
python3 scripts/mcp_lab.py --token-receipt /absolute/token.receipt operation "$OPERATION" --exec-output --keep-output
```

`scripts/bob_inner_mcp.py` consumes the token-create receipt, reports only the token ID, and stays read-only. `mcp_lab.py --token-receipt` uses the same receipt parser. Never print or commit the token.

## Larger candidate upload and original wait

`scripts/mcp_lab.py transfer-upload` still uses the compact scenario path for files up to 1 MiB. Larger reviewed files, up to the installed transfer limit, use the streaming begin/chunk/commit path with the same disposable-fixture opt-in, exclusive destination and digest check. Negotiate `--chunk-bytes` from the actual client and controller budgets. After interruption, read the original transfer with `transfer-status`, then continue that original from `next_range`:

```sh
python3 scripts/mcp_lab.py --allow-mutations --ack-disposable transfer-resume "$TRANSFER" --source /absolute/candidate --destination-box "$BOX" --destination-path /absolute/dest --run-id "$RUN" --journal /absolute/resume.jsonl
```

Resume never begins again and never overwrites. `RESOURCE_BUSY` polls the original, then exact-retries the same key.

`mcp_lab.py operation` waits the original, treats `RESOURCE_BUSY` as poll-original, and paginates Exec output until each stream ends. Add `--exec-output --keep-output` when the guest stdout itself is the evidence.

## Saved CI census

Required PR workflows may list only one base branch. Classify a saved check census before waiting:

```sh
python3 scripts/bob_ci_schedule.py --observation /absolute/checks.json --required-base v1
```

An empty census on a stacked base that the workflows do not list is `NOT_SCHEDULED`, not pending CI and not PASS. An empty census on the required base is `NOT_YET_VISIBLE`. Cancelled or superseded checks are `CANCELLED`, not a current failure and not PASS. Observed hosted success is still not native acceptance. This helper does not poll GitHub or rerun jobs.

## Related existing tools

Local exact-source build receipts remain [`scripts/bob_local.py`](../../scripts/bob_local.py). Native copy and small exclusive creates remain the routes in [source transfer](../../.agents/skills/boxweave-dev-environment/references/source-transfer.md). Live original Operation observation remains [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`; paginated Exec output stays `operation_output_get`. UNKNOWN inspect stays read-only: `mcp_lab.py recover` and [`scripts/bob_unknown_lab.py`](../../scripts/bob_unknown_lab.py). Nested unlock acceptance uses [`scripts/bob_unknown_unlock_prepare.sh`](../../scripts/bob_unknown_unlock_prepare.sh), [`scripts/bob_unknown_unlock_accept.py`](../../scripts/bob_unknown_unlock_accept.py), [`scripts/bob_unknown_unlock_nested.py`](../../scripts/bob_unknown_unlock_nested.py), [`scripts/bob_unknown_unlock_parent_stop.py`](../../scripts/bob_unknown_unlock_parent_stop.py), [`scripts/bob_unknown_unlock_parent_stop_lab.py`](../../scripts/bob_unknown_unlock_parent_stop_lab.py), [`scripts/bob_unknown_unlock_resource.py`](../../scripts/bob_unknown_unlock_resource.py), [`scripts/bob_unknown_unlock_network.py`](../../scripts/bob_unknown_unlock_network.py) and [`scripts/bob_unknown_unlock_lab_cleanup.py`](../../scripts/bob_unknown_unlock_lab_cleanup.py). Parent-stop prepare leaves an inner Exec in flight; the containing controller then stops and starts the nested host, waits until Incus and BoxWeave are ready again, and finish unlocks any resulting UNKNOWN. On an enforce nested host, [`scripts/bob_nested_host_setup.sh`](../../scripts/bob_nested_host_setup.sh) disables Incus AppArmor integration only for that inner daemon and refuses if the ancestor label changes. Receipt classifiers above only interpret a saved L0 reply. Use the reviewed installer for BoxWeave itself; a pin MATCH is not install approval.
