# Source transfer and original-effect integrity

Use current [MCP contracts](../../../../docs/design/MCP_TOOL_CONTRACTS.md) and [operations](../../../../docs/design/OPERATIONS.md). The actual installed tool schema and client payload budget determine available routes. Historical RC14 payload limits and manual 16/32 KiB part sizes are not universal current limits.

## Choose the smallest supported route

| Input and objective | Prefer |
| --- | --- |
| Tracked source available by repository/ref | Ordinary Git fetch/checkout in an isolated owned workspace; verify exact SHA/tree and dirty state |
| Existing file in an owned Box on the same controller | Native box_file_transfer copy to a new path when supported; same-Box copy is also useful |
| Existing sealed file artifact | Native from_artifact when actually discovered and authorized; no need to download/reupload |
| Sealed Artifact needed outside the guest | [Artifact handoff guide](../../../../docs/getting-started/ARTIFACT_HANDOFF.md): choose native Host delivery or independent recipient copy by actual destination, installed contract and authorization |
| Small new file or a few independent new files | Exclusive box_file_apply create or supported batch_create within actual aggregate payload budget |
| Larger new file from caller bytes | Native box_file_transfer begin/chunk/commit with an appropriate negotiated quantum and attempt budget; `mcp_lab.py transfer-upload` streams files above the 1 MiB scenario helper limit |
| Guest-local source edits/build | Normal guest Git or bounded typed Exec; not a custom patch transport |

Native file transfer is not a Git tree synchronizer. Verify executable modes separately; for a Git checkout prefer Git's tree/mode handling. Native upload/copy is exclusive, not overwrite or CAS; do not infer native fsync or atomic visibility. Follow actual file contract for replacement/deletion. Read only needed text, lines or bounded digest when supported instead of returning entire files; digest coverage does not guarantee a consistent snapshot.

For connector-only Git delivery of a reviewed large or merged tree, the existing [manifest-only comparison](../../boxweave-verification/references/evidence.md#retained-helpers-use-only-for-a-concrete-gap) can identify exact paths, modes and blobs without exporting content. Reuse blobs already verified in remote-known parent trees when the connector supports references; send bytes only for new blobs. Verify the complete returned tree SHA against the tested local tree, retain all intended merge parents, and update the topic ref against its observed head. Manifest output is not acceptance. A returned commit SHA is not proof that the topic branch advanced. After an ambiguous commit/ref error, read the actual branch or PR head and the exact candidate before retrying. If the candidate is unreachable and the branch is unchanged, prefer ordinary Git where available, or supported file updates using current blob identities for small changes; preserve concurrent edits and verify the final whole-PR diff. Do not force-push, bypass an authorization refusal, or repeatedly retry an unreadable candidate.

## Script-first BOB test delivery

Use the [repository workflow](../../../../docs/development/AGENT_WORKFLOW.md#script-first-bob-testing)
for multi-step test logic. A tracked script at the verified checkout is
already delivered source; otherwise create or transfer the reviewed file
to the exact owned Box, confirm complete bytes and mode, then separately
invoke that file. `scripts/bob_lab_delivery.py` plans the exclusive apply,
transfer or copy route; `scripts/bob_lab_identity.py` can record that digest and
mode check. After `INVALID_INPUT`, stop that original; a later copy or
transfer is a new logical mutation. If verify reports matching bytes and a
mode mismatch, chmod the guest file and re-verify; do not re-upload. Record
the original transfer and guest exit evidence.
Reuse a reviewed script across native lab and CI checks. Do not transform
a denied effect into an uploaded or indirectly invoked script.

## Native upload and resume

1. Bind the expected whole byte length and SHA-256, exact owned destination and new logical mutation key. Select chunk_bytes and max_range_attempts according to observed controller/client capacity, not a fixed historical size. Larger permitted chunks reduce operations but must fit the actual client and server byte budgets, and leave an appropriate attempt budget.
2. Begin once. Observe the admitted original and retain its transfer_id. Read transfer_progress from the original; use its next_range offset/length, not a guessed offset. A supported batch read can group already known independent operation IDs; it does not create a new effect.
3. Submit only the next verified range with canonical base64, chunk SHA-256 and a distinct logical key. Observe the actual chunk result and the original's prefix before continuing. After interruption, read the original transfer and exact previous receipts; never create another begin or replay a guessed request. Classify saved `transfer_progress` with `scripts/bob_lab_receipt.py transfer`, then resume that original from `next_range` with `mcp_lab.py transfer-resume`. Correct ordinary invalid inputs only within authority; respect actual refusals and UNKNOWN.
4. Commit once when the entire prefix is verified and the original reports readiness for commit. Observe the commit and original final state/stage release. Verify the destination's complete bytes/digest and required mode under an appropriate consistent observation (for isolated stable fixture, independent guest read is useful). A matching chunk hash alone is not full destination evidence. Report open/unknown effects and retain original IDs; do not automatically abort someone else's pending work.

For exact retries of the same logical request, keep the original key and intent; observed duplicate responses must identify the same original. A new key is a new effect, not a retry. No implicit overwrite, re-dispatch or transport/encoding workaround for a refused request.

## Retained candidate, not default

The old dev/transfer_plan.py and regression tests remain unchanged for explicit reviewed comparison. Its useful ideas are bounded manifests, exclusive paths, exact receipt association, durable intent and negative integrity controls. L005/L014 contain functional successes, two independent REOPENs and substantial journal overhead. Current native transfer provides much of the capability directly; do not rebuild it unless a concrete unmet use case and matched evidence justify that.

[P3 same-payload witness](../../../../docs/development/BDH_P3_BOX_DEVELOPMENT.md) verifies Git export, three-range resume, one-range upload, native copy, duplicate original and collision refusal. These observations justify route selection, not a universal performance ratio or current stable-release/native acceptance.

When a transfer exposes a reusable capability or measurable friction, retain its original receipt, actual bytes/mode, route prerequisites and counted calls (including setup/controls separately). Record a small finding in the existing PR/handoff only if useful; never copy raw payloads. For later explicit improvement, the [selected evidence projection](../../boxweave-bdh-optimization/references/evidence-and-candidates.md#selected-evidence-projection) can summarize an existing Operation report without a new read or transfer. No required learning step.
