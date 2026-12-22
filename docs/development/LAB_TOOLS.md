# Nested lab development tools

Optional helpers for BoxWeave-on-BoxWeave work. They record identity and prepare a disposable nested host. They do not install a controller, grant authority, or turn a local observation into native acceptance. Prefer an existing tracked tool over a one-off lab script. See [script-first testing](AGENT_WORKFLOW.md#script-first-bob-testing) and [nesting](../design/NESTING.md).

Deliver each reviewed file to the exact owned Box, verify digest and mode with `scripts/bob_lab_identity.py`, then invoke it separately. Keep original Operation IDs. Do not hardcode one lab's Box UUID, address or binary digest into these tools.

## Identity and candidate pin

```sh
python3 scripts/bob_lab_identity.py --checkout /absolute/src --expect-commit "$SOURCE" --require-clean
python3 scripts/bob_lab_identity.py --file /absolute/scripts/example.py --expect-sha256 "$SHA256" --expect-mode 0755
python3 scripts/bob_lab_identity.py --binary /absolute/boxweave --expect-sha256 "$SHA256" --expect-build-commit "$SOURCE"
python3 scripts/bob_candidate_pin.py write --binary /absolute/boxweave --wrapper /absolute/install.sh --commit "$SOURCE" --output /absolute/pin.json
python3 scripts/bob_candidate_pin.py check --receipt /absolute/pin.json --expect-commit "$SOURCE"
```

A matching pin or identity report is byte evidence, not install approval. `--expect-build-commit` compares the binary `build-info` commit after a HEAD rebind. Compare installed `build-info` separately after activation.

## Delivery, original receipts and evidence

Plan exclusive delivery from the local reviewed file, then deliver with the selected native route and verify the guest digest and mode:

```sh
python3 scripts/bob_lab_delivery.py plan --file /absolute/scripts/example.py --destination /absolute/guest/example.py --mode 0755 --output /absolute/delivery.json
python3 scripts/bob_lab_delivery.py verify --plan /absolute/delivery.json --receipt /absolute/guest-identity.json
```

Files up to 65,536 bytes use exclusive `box_file_apply`. Larger files use native transfer. After a refusal, keep the original route; do not switch transport.

Cloud or connector sessions that already hold an L0 receipt can classify the next read without dispatching:

```sh
python3 scripts/bob_lab_receipt.py next --receipt /absolute/operation.json --expect-id "$OPERATION"
python3 scripts/bob_lab_receipt.py output --receipt /absolute/output.json --expect-id "$OPERATION"
python3 scripts/bob_lab_inventory.py --boxes /absolute/box_list.json --operations /absolute/operation_list.json --prefix owned-
python3 scripts/bob_lab_evidence.py --item delivery --commit "$SOURCE" --box-id "$BOX" --operation-id "$OPERATION" --guest-exit 0 --identity /absolute/identity.json --operation /absolute/operation.json
```

`RESOURCE_BUSY` and in-flight states poll the original. `UNKNOWN` stays parked. Output pages follow `next_offset` until each stream has ended. A claimed PASS without MATCH identity, SUCCEEDED state and guest exit 0 is recorded as OPEN. Loopback clients still wait with [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`. These helpers do not poll, recover or settle UNKNOWN.

## Nested host, image and candidate build

Run these only as guest root inside an owned empty nesting-capable Ubuntu 24.04 Box:

```sh
sh scripts/bob_nested_host_setup.sh --exact-nesting-host
sh scripts/bob_lab_image.sh --exact-nested-lab PROJECT
sh scripts/bob_lab_build.sh /absolute/src "$SOURCE" /absolute/dest
```

Host setup installs a signed Incus package and initializes an empty daemon. It refuses a populated Incus or BoxWeave tree. Image import reuses an existing `boxweave-ubuntu-24.04` alias in `default` or a `user-UID` Project. Candidate build requires the checkout Go pin and CGO already available; it does not download a compiler or install the binary.

After a reviewed fresh install, an owner-only loopback token receipt can be created without printing the token:

```sh
sh scripts/bob_inner_token.sh --exact-installed-lab PROJECT /absolute/token.receipt
```

## Larger candidate upload

`scripts/mcp_lab.py transfer-upload` still uses the compact scenario path for files up to 1 MiB. Larger reviewed files, up to the installed transfer limit, use the streaming begin/chunk/commit path with the same disposable-fixture opt-in, exclusive destination and digest check. Negotiate `--chunk-bytes` from the actual client and controller budgets. After interruption, read the original transfer; do not begin again.

## Related existing tools

Local exact-source build receipts remain [`scripts/bob_local.py`](../../scripts/bob_local.py). Native copy and small exclusive creates remain the routes in [source transfer](../../.agents/skills/boxweave-dev-environment/references/source-transfer.md). Live original Operation observation remains [`scripts/mcp_lab.py`](../../scripts/mcp_lab.py) `operation`; paginated Exec output stays `operation_output_get`. UNKNOWN inspect stays read-only: `mcp_lab.py recover` and [`scripts/bob_unknown_lab.py`](../../scripts/bob_unknown_lab.py). Receipt classifiers above only interpret a saved L0 reply. Use the reviewed installer for BoxWeave itself; a pin MATCH is not install approval.
