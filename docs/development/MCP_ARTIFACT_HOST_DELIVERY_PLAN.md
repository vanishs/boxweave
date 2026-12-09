# MCP Artifact Host Delivery — development plan

Status: proposed implementation in a dedicated draft PR. Owner-approved direction: enable Host delivery by default, keep the implementation small, and share the existing Go local export flow as far as its authority and concurrency contracts permit. Baseline: 6e8d10906e76426b165792e79b7400676060bcb2. This is a new bounded product-scope decision, not a claim that the current release exposes Host delivery through MCP.

## Outcome

| Entry | Recipient | Disposition |
| --- | --- | --- |
| `boxweave artifact-export-local` | Controller's own Host | Retain local operator contract; share export core |
| `artifact_apply(action=export_local)` | Controller's own Host | Add default-enabled bounded delivery |
| `scripts/artifact_handoff.py` | Independently authorized MCP client machine | Retain unchanged unless an actual compatibility defect is found |

Reuse [the existing local handoff](HOST_ARTIFACT_HANDOFF_PLAN.md) and [user guide](../getting-started/ARTIFACT_HANDOFF.md). The Python recipient, testkit, lab and acceptance runner remain independent clients and test tools. No general Go MCP client, new service, role, credential class or mandatory extra approval for ordinary authorized export. No general Host filesystem API, arbitrary absolute destination, source path, overwrite, executable installation, automatic consumer, cross-Layer route or inherited authority.

## Proposed minimal contract

Extend the existing artifact_apply tool, not its tool count. The proposed export_local mode selects an exact owned SEALED file-kind Artifact, reviewed size and SHA-256, optional relative subdirectory and filename within /var/lib/boxweave-delivery, and the ordinary idempotency key. Preserve the current ID.bin naming default and CLI behavior for existing callers. Choose exact field names and whether metadata is explicit or derived in P0; do not expose a caller-supplied ledger, source inode or delivery root. Keep the existing 128 MiB file-kind limit initially. Retain private 0600 regular-file output, exclusive publication, bounded copying and digest/readback. Default availability does not mean automatic delivery without an authenticated request.

The delivery root is dedicated to this Layer, outside private controller state, provisioned with safe ownership/mode through normal installation/forward-upgrade handling. Verify existing directories rather than silently adopting, replacing or widening permissions on conflicting paths. No separate enable switch or per-request local operator approval for MCP export. Keep CLI's existing local identity/approval gate. If prerequisites cannot be established, report a typed refusal, not a fallback to a different path.

Use the current service's authenticated principal and exact owned Artifact observation, existing durable Operation admission/idempotency and revocation/lifecycle rules. Separate these from local CLI authorization. No local identity impersonation or fake CLI approval. Extract a narrow shared Go copy/publication core from internal/state/artifact_local_export.go; reuse its sealed metadata, pinned source and destination descriptors, size/hash/readback, no-replace publication and uncertainty handling. Avoid a second independent exporter, opening a new writable ledger, or a long SQLite transaction across copying. Reuse the live Store and existing lifecycle claims where suitable; confirm actual composition before choosing the refactor.

Keep directory confinement and source ownership checks, safe relative paths, no symlink/mount aliases, no clobber and bounded shared capacity. Choose the smallest credible delivery budget and concurrency/accounting mechanism in P0, covering both entry points, existing files, staged copies and repeated export/delete cycles; no new general storage manager. Clarify operator-owned delivered-file lifecycle and cleanup/retirement behavior, including crash partials. Do not silently remove delivered files or alter existing Artifact retention. Do not assume a free-space observation or a per-file limit proves a shared quota.

## Rolling development sequence

- [ ] P0 — audit current CLI, shared state helpers, artifact_apply admission/worker, installed service filesystem policy, upgrade/retirement, schemas and existing tests. Confirm a minimal design, directory provisioning, capacity, publication/UNKNOWN reconciliation and compatible request/receipt. Compare existing local and Python paths. Update this plan based on source and observed evidence; avoid premature abstractions.
- [ ] P1 — factor the shared Go export core and prove unchanged CLI behavior, preserving existing protected read-only observation and audit guards. Implement narrowly bounded relative destinations and shared copy/publication behavior with focused negative tests.
- [ ] P2 — integrate default-enabled delivery root into applicable installed and upgrade paths, preserving existing contents and rejecting incompatible directory identity. Add the one artifact_apply mode using existing authentication, authorization, idempotency, operation evidence, capacity and lifecycle protections. Bind publication to original identity; uncertain effects remain UNKNOWN without speculative replay.
- [ ] P3 — align actual registered schema, generated MCP catalog, typed diagnostics, user guide and relevant product boundary/scope/security documents with the implemented limited exception. Keep CLI compatibility, 37 tool names and Python independent-client behavior. Do not rewrite unrelated developer/test scripts.
- [ ] P4 — focused and installed acceptance: ordinary and empty exact file, nested relative directory, CLI and MCP independent verified output, Python regression; deny foreign/missing/unsealed/wrong digest and unsafe destination; no overwrite, concurrent exports/capacity, credential revocation, interrupted and uncertain publication, source deletion and upgrade/retirement behavior. Verify bytes, ownership, modes and absence of unrelated effects independently. Compare data path and observed cost without requiring a speed target.
- [ ] P5 — final bounded review, applicable quality/Forward/native CI, exact-source evidence and owner merge decision. Reuse verified results only at their actual scope. Record unresolved cases and revise earlier implementation if new evidence changes the design.

Acceptance is the smallest coherent product change, not maximum interface parity. No release, merge, runtime effect or test PASS is claimed by this opening plan.
