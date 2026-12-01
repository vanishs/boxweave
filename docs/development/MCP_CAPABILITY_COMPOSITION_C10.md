# C10 - Local resource metadata and composition acceptance

Status as of 2026-12-01: **local implementation and installed acceptance PASS; product-source submission BLOCKED; remote C10 product CI not run.** This record does not assert that the PR head implements C10.

## Scope and implementation

C10 completes useful metadata fields on existing owned resource workflows, rather than introducing additional tools or an orchestration subsystem.

- Volume description update and explicit clearing.
- Detached Volume Snapshot creation with optional expiry; snapshot description and expiry update; observed description, expiry, and configured size.
- Box Snapshot expiry update and observed expiry readback.
- Operation history resource references and durable metadata-update evidence, including value-stable description recovery evidence.

The local candidate retains 37 public Tools and Schema 8. Omitted metadata fields preserve existing values. Existing ownership, ETag, idempotency and native verification requirements remain. No automatic rollback, history-inclusive volume copy, raw native config writer, or attached-volume root archive is introduced. Archive UNKNOWN remains within the existing manual recovery boundary.

## Exact local candidate

| Item | Value |
|---|---|
| Product base in PR | bda17231783bae1a4dc4324291b6d9171d90e07e |
| Initial local implementation commit | a58a0e67e2fcd3cebf35799edf276a7a765171ca |
| Final local candidate commit | 90973aa28996dae10dbe72c0b013fb47124212c2 |
| Final tested tree | 8733fcac373cdd8ba27a5a00372bf9e8c627bf9b |
| Local worktree | /root/pr208/c10-bda1723 |
| Local branch | pr208-c10-closeout |
| Installed version | 1.0.0-dev.pr208-c9.2.c10.2 |
| Binary SHA-256 | 5aaf6cca4fcca2602e26d79709fa2f9489fc6db93066dfb4a31b4eaf321ec524 |

The closeout commit synchronizes actual MCP field descriptions and the local public tool catalog. The local branch retains the complete implementation and tests. The version uses a numerically increasing SemVer component because the earlier spelling c10 sorts below c9 when embedded in a single alphanumeric prerelease identifier.

## Source verification

- Initial candidate: full Go tests (11 packages), vet, format check, and diff check passed; original L0 Operation eeb4c7a35674dba9bafd3fbdd590dc24.
- Focused race run: fdb91025f381e0dd64258501450943ce passed. Metadata recovery ledger test: 0525b22ecd5b296c4b1090dba23d05e5 passed, including rejection of changed recovery proof, stable explicit-empty description evidence and exact retry. This is simulated UNKNOWN after a synchronous ACK, not a real native process-interruption trial.
- Final candidate: focused Control tests 194a9185b3f2d21056ae749da019d1f5 passed. Format and build ea77173786d0028821145dca54defd64 passed. Final full Go suite (11/11, cache reused for unchanged packages), vet and diff check 864612596942d27de6a802f77d0f5ded passed with guest exit 0.

## Installed MCP and native acceptance

Forward upgrade b9062a1dfb790b1692966b5ac7e88334 completed, with unchanged original Box boot/structure/runtime hashes. A prior upgrade-plan invocation used umask 077, which masked the temporary executable's permissions and prevented the restricted service account from inspecting build identity. Normal installation umask 022 resolved the preflight. No protection or parent-host policy was changed; installer behavior under restrictive umask is a separate usability observation.

The clean final end-to-end script is retained in the authorized controller lab as /root/c10-closeout-accept.py, log /root/c10-closeout-accept.log. Original L0 Operation 0a4f06e71ae4925a1b15a1b672096d3d, guest exit 0, empty stderr. Exact live discovery confirmed 37 Tools and corrected descriptions and action enums. All four markers passed:

- C10_DISCOVERY_DESCRIPTIONS_PASS
- C10_VOLUME_METADATA_PASS
- C10_VOLUME_COMPOSITION_PASS
- C10_BOX_SNAPSHOT_EXPIRY_COMPOSITION_PASS

Coverage includes empty description, omitted field preservation, expiry readback, exact original replay, conflicting replay rejection, wrong parent and attached update rejection, resource-filtered operation history, Volume data restore and independent copy, Box Snapshot metadata update and persistent root-file verification before/after restore and restart. Representative originals: Volume Snapshot update 85733c454d120fbd6b418eb831d3c87f; Box Snapshot update 70d31807aaad4490592e302bba1fbaf5; restore 68f4a7fc42a3b3d7200dd5474e2d24da; delete fixture Box 3eb5595a7134812f77b47ebeee378877.

The final work_ref PR208-C10-closeout has 50 admitted operations, all SUCCEEDED, with no continuation. The script also separately checks guest exit status and literal restored data. Final host is READY, with no sampled attention items. The original five running Boxes, two independent Volumes and three sealed Artifacts remain; the closeout fixtures were deleted. Previous C10 script failures (temporary file cleared on restart and a cleanup-helper argument mismatch) are superseded by this clean final script and retained historical evidence.

## Remaining delivery boundary

A previous GitHub code-blob upload was blocked by the platform safety check. The denied action was not retried through another route. The complete local code remains intact; an incomplete product tree has not been published. This standalone evidence record is not a product contract change on the remote branch. The last verified C9 product revision had 7/7 successful workflows. A green check on this documentation-only revision cannot certify the unpublished C10 product tree.

The installed server's native MCP discovery is verified. The external connector still advertised older C9 definitions during the closeout audit, so its schema cache is a separate client-side issue. Product-source publication, exact published tree verification and required CI remain open. No merge or release is claimed.
