# Host Artifact Handoff — design investigation

Status: owner requested a separate design/development PR. This is a proposal, not an implemented interface, release approval, or permission to expose the Host filesystem. Keep GPU PR #249 independent.

## Problem and observed evidence

In #249, an exact test candidate was compiled inside L1 test2's owned build Box. The Agent verified the binary and matching installer but could not deliver them into the L0 operator's filesystem or invoke the Host-local upgrade. See [P5 evidence](https://github.com/vanishs/boxweave/pull/249#issuecomment-7505232367) and [preflight handoff](https://github.com/vanishs/boxweave/pull/249#issuecomment-7505304543). The product correctly confines guest file and Exec tools to owned Boxes. The operational friction is the last-mile transfer of already generated data, not missing Host administrator authority.

Useful general use cases: build output delivery, application configuration review, portable archives, reports and data exports. A Host-local operator may already use Incus file pull or MCP client downloads, but neither is a uniform BoxWeave-owned artifact handoff. Do not solve the upgrade case by adding a remote Host shell or automatic installer.

## Existing implementation and product constraints

- [Permanent product boundary](../decisions/PRODUCT_BOUNDARY.md), [scope](../product/SCOPE.md) and [security](../design/SECURITY.md) prohibit general Host shell/files and administrator passthrough, maintain one Layer-bounded Actor capability, and keep installation/maintenance Host-local.
- [MCP contracts](../design/MCP_TOOL_CONTRACTS.md#c4-file-and-artifact-composition-pr-208) already support `artifact_apply(action=from_file, source_box_id, source_path)` for exact owned regular guest files (0–128 MiB), private sealed file-kind Artifacts, SHA-256, independent resource IDs and durable operations. Artifacts survive source deletion. `artifact_read` supports paged read of sealed bytes; `box_file_transfer(mode=from_artifact)` only publishes to an exact owned guest.
- [Artifact handlers](../../internal/control/artifact_tools.go) and existing private stage/ledger logic enforce ownership, immutable sealed bytes, capacity, contiguous verified prefixes, and honest UNKNOWN. Existing Artifact caps are 2 GiB per object for archive kinds, 8 GiB logical reservation and 16 objects per layer; file-kind cap is distinct. Recheck actual source and supported kinds in P0; do not infer physical quota or automatic cleanup from logical caps.
- [Forward upgrade](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) requires exact reviewed target bytes, source/target lineage and native proof, explicit operator approval. SHA-256 establishes byte integrity, not provenance, legitimacy or execution authorization.
- No cross-layer resource authority or automatic forwarding. A Layer's own Host may be an ordinary Box of the parent Layer; the parent capability remains independent.

## Proposed architecture

Use the existing private Artifact Store, not a new MCP-writable Host directory.

1. Agent exports a regular owned guest file into the existing sealed Artifact Store through the existing MCP tool, retaining original operation and artifact IDs plus digest. No new Host path argument, no automatic delivery, no executable installation action.
2. Agent gives the operator the Layer identity, exact artifact ID, expected size/digest and intended purpose. These are untrusted data until the operator verifies them.
3. A narrowly scoped Host-local operator CLI may inspect/list eligible sealed artifacts and explicitly claim one by exact ID and digest. The operator alone selects an output location (prefer a newly created private export directory and fixed safe filename or explicit local destination). Candidate naming/CLI spelling is not decided. Prefer a verified regular file, exclusive creation, no overwrites, no symlink traversal, no arbitrary source paths, no trust in artifact labels or supplied filename. No new network listener or MCP tool if feasible.
4. Stage read verifies exact Layer, ownership/ledger, sealed state, object kind, byte count and independently recomputed SHA-256 at point of use. Publication should have bounded copy, no partial successful file, restrictive permissions, no execute bit, safe cleanup of only the new temporary file, and durability appropriate to documented guarantees. Design a no-clobber publication primitive and test concurrent rename/delete/claim. Do not expose private stage paths or grant the operator's authority to the MCP Actor. A claimed copy is operator-owned; its deletion is not an MCP action.
5. Operator reviews content and provenance independently and invokes existing installation or maintenance commands separately if desired. Never auto-execute, auto-extract, import into host system paths, trigger an upgrade, publish a release, or treat conversation consent as backend approval.

The initial feature should be **outbound handoff only**. Any Host-to-Box import, multi-artifact bundle, cross-Layer route, new token scopes or generalized file management needs separate justification. No arbitrary Host source/read, Host write, Host exec, permission expansion or automatic parent/child coordination.

## Threat model and design questions

Treat guest bytes, filenames, metadata, descriptions and receipts supplied by a client as untrusted. Review confused-deputy attacks, path traversal, symlinks/hardlinks, special files, TOCTOU, partial or interrupted copy, concurrent artifact deletion and repeated claims, actor/Layer boundary, disk exhaustion, sensitive content, tampered stage/ledger and upgrades/retirement. Prefer existing nonroot runtime and existing trusted local CLI boundary; do not introduce a root network service or make the private stage world/group-readable. Consider whether an existing authenticated local client download already suffices and compare added complexity. If safe exclusive host-local publication cannot be proved, do not implement it.

Audit must distinguish artifact creation, operator review/claim, destination publication and later installation; no claim of successful upgrade from file copy. Limit data in logs (no secret file content, no foreign IDs). Retention and capacity reuse must be explicit: do not change source deletion, existing expiry semantics, UNKNOWN or logical reservations merely to make a handoff succeed. Analyze compatible behavior across forward upgrade and retirement; no new schema or service unless justified.

## Rolling development plan

- P0: verify exact current v1 source, Artifact stage/ledger, existing local CLI identity/authorization and export mechanics; compare no-change/manual pull, authenticated local client download and a narrow claim CLI. Decide whether feature warrants implementation and document the precise scope exception, if any.
- P1: choose smallest local-only contract, threat model, resource/size/lifetime semantics, atomic/exclusive publication and audit/receipt model; establish refusal and interruption behavior. No public MCP expansion by default.
- P2: implement selected local operator interface and relevant unit tests, reuse existing Artifact store; preserve existing MCP and installed lineage. Review capacity/cleanup, privilege separation, exact digest and durable evidence.
- P3: installed integration: ordinary authorized owned file -> sealed artifact -> explicit Host-local claim -> verified bytes; source deletion independence; exact retry/conflict, revoked/foreign scope, tampered/missing/unsealed/oversize, symlink/special-file/existing destination and interrupted/concurrent cases. Prove no unintended Host effects; no auto-execution.
- P4: operator docs and usage guidance, contract/catalog consistency if affected, upgrade and retirement compatibility, exact-source acceptance, final review and decision. Revise subsequent stages when actual findings change the design; no public release implied.

P0 must decide whether this is a local export convenience within the current maintenance boundary or requires a precise owner-approved product-scope amendment. Do not silently weaken the security invariant or modify AGENTS.md for routine implementation details. No code or runtime change in this initial design checkpoint.
