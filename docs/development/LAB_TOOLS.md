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

`RESOURCE_BUSY` and in-flight states poll the original. `INVALID_INPUT`, `NOT_ADMITTED`, `CONTROLLER_OR_NATIVE_UNVERIFIED`, `RESOURCE_NOT_FOUND_OR_NOT_OWNED` and other MCP tool errors stop that original. `OUTPUT_PENDING` reads the original output. `REQUEST_INTERRUPTED` inspects the original. Loopback clients can wait with [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`. The saved-receipt helpers do not poll, recover or settle UNKNOWN.

- `UNKNOWN_BLOCKER` points to inspect on the blocking ID. For an UNKNOWN original, save the full `operation_get` reply. Matching `RETAINED` routes to inspect; `REVIEWED_RELEASED` routes to `box_activity_get` evidence. Stale navigation requires another read. Missing proof never justifies a retry. Activity and inventory list hints are not proof of release. `unknown_history` separates those hints and released evidence from blockers; check `claim_protection`. Follow `next_cursor` even on empty pages; `complete: false` or `attention_complete: false` cannot certify absence.
- A successful upload begin does not prove commit. Check `transfer_progress` for that exact ID: use an offered `next_range` or `AWAITING_COMMIT` only on the original transfer. Poll pending or mismatched snapshots. Park an UNKNOWN stage even after unlock. Only a committed upload leads to destination verification; never begin again from this report.
- Native `Running` is not guest readiness; use `scripts/bob_lab_ready.py`. A `box_wait_ready` timeout is not proof of unreadiness or reason to replace the lab. Exec `SUCCEEDED` is not guest success. Follow raw `next_offset` until each stream ends; a later empty page alone is incomplete. A nonzero `guest_exit_code` stops that original after required output reads (`GUEST_EXIT_NONZERO`).
- A claimed PASS without MATCH identity, SUCCEEDED state and guest exit 0 is recorded as OPEN. `scripts/bob_lab_evidence.py` exits nonzero unless the pack verdict is PASS. Keep installed commit and binary digest distinct from a documentation-only HEAD and any hosted CI digest.

## UNKNOWN unlock acceptance

`python3 dev/bwdev --json bob catalog` locates the `lab-unlock-*` scripts. These are **mutating** scenarios on authorized disposable labs, not diagnostics for an existing blocker. See [related tools](#related-existing-tools) for the setup and scenario scripts. Keep [`bob_unknown_evidence.py`](../../scripts/bob_unknown_evidence.py) beside the receipt, inventory, activity and unlock scripts when delivering them individually. Verify each file before invocation.

The restart scenario must find its own interrupted Exec on the expected Box, never another UNKNOWN. After unlock the shared reader checks the still-UNKNOWN original, diagnostic, paged list and overview, activity evidence and separate unlock receipt backlink. It follows empty pages until the target is found or the bounded walk fails. The same-key scenario also checks the returned original. These observations prove neither the interrupted effect nor native poststate. A successful follow-up Exec needs its own guest exit 0.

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

## Nested host, service identity, image and candidate build

Run these only as guest root inside an owned empty nesting-capable first-wave Box (Ubuntu 24.04/26.04 or Debian 12/13). Identity prep is for a new Layout v2 lab; skip it on a retained installed controller:

```sh
sh scripts/bob_nested_host_setup.sh --exact-nesting-host
sh scripts/bob_lab_service_identity.sh --exact-new-layout-v2
sh scripts/bob_lab_image.sh --exact-nested-lab PROJECT
sh scripts/bob_lab_build.sh /absolute/src "$SOURCE" /absolute/dest
```

Host setup installs a signed Incus package and initializes an empty daemon. It refuses a populated Incus or BoxWeave tree. Product nanny acceptance must not use this helper to skip the installer, and the product installer does not disable inner AppArmor. Fresh install still needs the dedicated Layout v2 service identity before the installer can plan:

```sh
sh scripts/bob_lab_service_identity.sh --exact-new-layout-v2
```

That helper creates the `boxweave` account and `/var/lib/boxweave` tree from the installation guide, then uses the confined Incus user socket to provision `user-UID`. It refuses an existing account or tree, does not add `incus-admin` or `sudo`, and does not install BoxWeave. A missing identity is `INSTALL_MISSING_SERVICE_IDENTITY`, not a copied-binary or pin failure. Image import reuses an existing `boxweave-ubuntu-24.04` alias in `default` or a `user-UID` Project. Candidate build requires the checkout Go pin and CGO already available; it does not download a compiler or install the binary.

For product nanny acceptance on an empty first-wave nested host, deliver the reviewed checkout and candidate, verify identity, then invoke `scripts/bob_nanny_accept.py` separately:

```sh
python3 scripts/bob_nanny_accept.py --exact-owned-lab --source /absolute/src --binary /absolute/boxweave --sha256 "$SHA256" --expect-commit "$SOURCE" --action plan
python3 scripts/bob_nanny_accept.py --exact-owned-lab --source /absolute/src --binary /absolute/boxweave --sha256 "$SHA256" --expect-commit "$SOURCE" --action full
```

The helper reviews host preparation, continues into controller install, checks Doctor, then retires the controller while retaining Incus and requiring AppArmor to stay enabled. It does not disable AppArmor.

## Reviewed install reseal

`scripts/bob_lab_install.py` requires a MATCH pin, refuses `build-info.commit=unverified`, and refuses a copied `/usr/local/bin/boxweave`. Plan is the default. If the installer prints `host_prep_sha256`, apply that digest first; the installer then continues into the controller review. Controller apply still needs the reviewed Project and both review digests from that plan. After apply or a later `--action observe`, the helper re-runs installed identity and service checks. Do not treat `cp` as install, and do not auto-answer installer approval.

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
python3 scripts/bob_ci_schedule.py --check-runs /absolute/page1.json --check-runs /absolute/page2.json \
  --base v1 --head "$PR_HEAD" --required-check quality-gate
```

Use the first form for a flattened observation or the second for saved GitHub Checks `{total_count, check_runs}` pages from one head. Repeat `--required-check` for each expected name. Mixed heads, repeated IDs or inconsistent totals are rejected. Partial pages, unverified conclusions or missing, skipped or ambiguous required names cannot yield `OBSERVED_SUCCESS`. A legacy combined commit status is not the Checks census. Read `verdict` and `attention` for next steps, not the exit code alone; `pass` is always false.

An empty census on a stacked base that the workflows do not list is `NOT_SCHEDULED`, not pending CI and not PASS. An empty census on the required base is `NOT_YET_VISIBLE`. Cancelled or superseded checks are `CANCELLED`, not a current failure and not PASS. Observed hosted success is still not native acceptance. This helper does not poll GitHub or rerun jobs.

## Related existing tools

Local exact-source build receipts remain [`scripts/bob_local.py`](../../scripts/bob_local.py). Native copy and small exclusive creates remain the routes in [source transfer](../../.agents/skills/boxweave-dev-environment/references/source-transfer.md). Live original Operation observation remains [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`; paginated Exec output stays `operation_output_get`. UNKNOWN inspect stays read-only: `mcp_lab.py recover` and [`scripts/bob_unknown_lab.py`](../../scripts/bob_unknown_lab.py). Nested unlock acceptance uses [`scripts/bob_unknown_unlock_prepare.sh`](../../scripts/bob_unknown_unlock_prepare.sh), [`scripts/bob_unknown_unlock_accept.py`](../../scripts/bob_unknown_unlock_accept.py), [`scripts/bob_unknown_unlock_nested.py`](../../scripts/bob_unknown_unlock_nested.py), [`scripts/bob_unknown_unlock_parent_stop.py`](../../scripts/bob_unknown_unlock_parent_stop.py), [`scripts/bob_unknown_unlock_parent_stop_lab.py`](../../scripts/bob_unknown_unlock_parent_stop_lab.py), [`scripts/bob_unknown_unlock_resource.py`](../../scripts/bob_unknown_unlock_resource.py), [`scripts/bob_unknown_unlock_network.py`](../../scripts/bob_unknown_unlock_network.py) and [`scripts/bob_unknown_unlock_lab_cleanup.py`](../../scripts/bob_unknown_unlock_lab_cleanup.py). Parent-stop prepare leaves an inner Exec in flight; the containing controller then stops and starts the nested host, waits until Incus and BoxWeave are ready again, and finish unlocks any resulting UNKNOWN. On an enforce nested host, [`scripts/bob_nested_host_setup.sh`](../../scripts/bob_nested_host_setup.sh) disables Incus AppArmor integration only for that inner daemon and refuses if the ancestor label changes. Receipt classifiers above only interpret a saved L0 reply. Use the reviewed installer for BoxWeave itself; a pin MATCH is not install approval.
