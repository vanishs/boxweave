# Native Filesystem P0 contracts

Applies to PR #202, based on v1 at `82f0d4fdb0be1bd0e0681f39df70f6bcc13a4f3b`.
[D01–D06](NATIVE_FILESYSTEM_OWNER_DECISIONS.md) and the
[R0 observations and original receipts](NATIVE_FILESYSTEM_R0_LAB.md)
bound this contract. Implement these contracts in their assigned P blocks.

## P0.1 Dependency baseline

Pin Go 1.26.10, Incus Go SDK 7.7.0, pkg/sftp 1.13.13, and stable MCP
Go SDK 1.8.0. The R0 loopback fixtures passed the core Resource and binary
budget tests with both MCP versions. This stage has no prerelease-only SDK
requirement. The Incus dependency graph raises go-sqlite3 to 1.14.53 and
updates OIDC/JOSE, compression, YAML, and golang.org/x modules. The checked-in
module graph is the exact version record. Existing Go builds, SQLite
state tests, OAuth/HTTP tests and native client tests cover the affected
product paths at source level.

The current runtime version predicate accepts Incus 7.5 and newer subject
to actual API extension and restricted Project admission checks. Keep
that gate and the installer's explicit package pins. Verify the candidate
with the existing authorized native suites on a baseline Incus 7.6
installation and an isolated restricted 7.7 installation, including
status/extensions, owned identity, file list/read/exclusive-create,
Operation poststate and installer/recovery entry points. Add an installed
7.5 compatibility lane if claiming that version for this candidate. Record
candidate binary hash, daemon package, Project, original Operation IDs and
independent native poststates. Stopped access remains a P1.2 gate.
The current RC15 status and the R0 lab are prior evidence only.

## P0.2 Public interface

Keep the 20 non-file Tool contracts and current discovery unchanged during
P0. Add search in P3 and transfer in P4 only after their respective gates.
List, search and read have read-only annotations. Apply and transfer are
mutating and use the existing Operation receipt and idempotency semantics.

Legacy list accepts box_id, path, optional cursor and limit (default 20,
maximum 50). Legacy read accepts box_id, path, optional zero-based byte
offset and length (default 16384, maximum 65536). Omitted mode keeps each
legacy input and output contract. Legacy apply requires mode=create, box_id,
path and idempotency_key, accepts optional content_base64 (empty file when
omitted), work_ref and agent_ref, and keeps its original receipt.
Discovery advertises only create for legacy apply. Replace and delete
continue to be refused without admission.

For new modes the table defines required fields after the discriminator.
A file reference is either box_id plus absolute guest path or uri, with
uri input restricted to read surfaces. When a table row uses source or
destination, the value is a strict object containing box_id and path.
Use nonnegative integer offsets and sizes, positive integer counts and
64-character lowercase hexadecimal SHA-256 values. Transfer IDs identify
the original begin Operation. An optional cursor is
available only for directory list and tree, where applicable. Additional
fields require explicit contract changes.

| Tool | Mode | Required fields |
| --- | --- | --- |
| list | list, stat, tree | box_id, path |
| list | batch_stat | box_id, paths |
| search | filename, text, regex | box_id, path, query |
| read | bytes, text, digest | file reference |
| read | lines | file reference, first_line, line_count |
| read | head, tail | file reference, line_count |
| read | batch | items (ordered single-file read requests, no nested batch) |
| apply | mkdir | box_id, path, idempotency_key |
| apply | batch_create | box_id, items (ordered create or mkdir actions), idempotency_key |
| transfer | copy | source, destination (each box_id and path), idempotency_key |
| transfer | begin | destination, size, sha256, idempotency_key |
| transfer | chunk | transfer_id, offset, content_base64, sha256, idempotency_key |
| transfer | commit, abort | transfer_id, idempotency_key |

Use strict per-mode object validation with unknown fields and ambiguous
reference forms rejected before dispatch. For explicit list and tree,
limit is optional; for explicit byte/text reads offset and length are
optional. Lines are one-based and the returned text preserves original
UTF-8 and line endings. Bound batch to 16 items and a common budget.
Existing mutation labels remain optional on new mutations. Read status via
operation_get using the original receipt. Preview awaits separate approval.
Existing-file mutation, alternate publication, staged download preparation
and experimental Files remain outside this contract.

New read results identify tracking_id and exact box_id/incarnation and path
for each item. Report complete, covered_bytes and covered_entries where
applicable, plus next_offset or an opaque cursor when continuation is
available. Metadata describes entry type and observed size, permissions
and modification time when available. Search returns ordered relative
paths and, for text/regex, one-based line numbers and bounded excerpts.
When the match limit is hit before the traversal ends, return incomplete
coverage. Cap a scanned line at 64 KiB and count its bytes against the
scan budget. An oversized line or unavailable subtree makes the scan
incomplete. Exhaustion without full coverage reports complete=false even
with zero matches. Search uses literal filename or UTF-8 text matching and
RE2 regex, with deterministic per-call caps of 32 MiB scanned, 4096 entries,
depth 16 and 100 matches. Cap decoded payloads at 64 KiB per request or
response in aggregate and the full encoded response at 512 KiB. Digest
scope identifies the bytes actually observed; pagination is non-snapshot.
Batch results preserve input order and report individual outcomes. Keep
existing error classes for malformed, unavailable, unauthorized and
conflicting requests; unsupported modes and capabilities fail closed.
No foreign path detail is included in identity failures.

Resource template `boxweave://boxes/{box_id}/{incarnation}/fs/{+path}`
uses lowercase canonical UUIDs, uppercase percent escapes for UTF-8 bytes
outside RFC 3986 unreserved characters, literal separators and no query
or fragment. Decode each segment once and require decode/re-encode equality,
valid UTF-8 and the existing safe guest path policy. Reject encoded
separators, dot segments, empty segments and wrong incarnation. Discover
only a static template. Bind reads to the current authenticated Actor and
revalidate exact Project/UUID/incarnation and permission before returning
data. Where negotiated, use private zero TTL. A resource read returns at
most 64 KiB raw, with larger files directed to paged Tool reads. Keep
Tools fallback for clients lacking Resources. Running is the legacy
capability; stopped access requires the P1.2 restricted native witness.

Acceptance cases cover omission versus explicit legacy defaults,
unknown/irrelevant fields, both/neither reference forms, ordering,
aggregate overflow, invalid UTF-8/regex, truncated zero-match search,
noncanonical URI, wrong incarnation/revoked principal and discovery
showing exactly the current 23 tools until supported additions ship.

## P0.3 Schema 8 and recovery

Schema 7 currently validates the declared SQLite schema and version before
normal startup and stores original receipts in operations, operation_events
and operation_resource_claims. Keep those associations. The DDL below is
the P4.2 design input. Run with SQLite foreign keys and exact schema
validation. Use nanosecond times. Store immutable project, destination UUID,
incarnation and path in the begin Operation intent.

```sql
CREATE TABLE file_transfers (
    begin_operation_id TEXT PRIMARY KEY NOT NULL REFERENCES operations(id),
    stage_id TEXT NOT NULL UNIQUE CHECK(length(stage_id)=32),
    total_bytes INTEGER NOT NULL CHECK(total_bytes BETWEEN 0 AND 67108864),
    sha256 TEXT NOT NULL CHECK(length(sha256)=64),
    expires_at INTEGER NOT NULL CHECK(expires_at>0),
    state TEXT NOT NULL CHECK(state IN (
        'RESERVED','OPEN','COMMITTING','COMMITTED','ABORTED','EXPIRED','UNKNOWN'
    )),
    final_operation_id TEXT UNIQUE REFERENCES operations(id),
    stage_device TEXT,
    stage_inode TEXT,
    stage_released INTEGER NOT NULL DEFAULT 0 CHECK(stage_released IN (0,1)),
    CHECK((stage_device IS NULL) = (stage_inode IS NULL)),
    CHECK(state NOT IN ('OPEN','COMMITTING','COMMITTED') OR stage_inode IS NOT NULL)
);
CREATE TABLE file_transfer_ranges (
    begin_operation_id TEXT NOT NULL REFERENCES file_transfers(begin_operation_id),
    byte_offset INTEGER NOT NULL CHECK(byte_offset>=0),
    byte_length INTEGER NOT NULL CHECK(byte_length BETWEEN 1 AND 65536),
    sha256 TEXT NOT NULL CHECK(length(sha256)=64),
    operation_id TEXT NOT NULL UNIQUE REFERENCES operations(id),
    verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)),
    PRIMARY KEY(begin_operation_id,byte_offset)
);
```

Validate lowercase hexadecimal values in admission. Check end bounds
without overflow and refuse any overlapping range, including a new key
for the same range. Resolve an exact key retry to its original Operation
before range admission. Serialize stage writes with durable per-stage
claims and enforce at most 4096 ranges per stage; cap controller-wide
unreleased reservations at 256 MiB and 16 stages, including zero-length
ones. Scope transfer access through the original Operation, current
principal and exact destination identity. No bytes or credentials in
SQLite or logs.

Reserve a stage and original receipt in one transaction, create a private
0600 exclusive file under a controller-owned 0700 stage directory and
sync file/directory before marking OPEN and recording device and inode
from the held file descriptor. An existing file with no recorded identity
blocks automatic adoption after a crash. Use generated hexadecimal names,
require a regular file opened relative to the trusted directory without
following links, and verify stage provenance before adoption or removal.
Serialize commit/abort/expiry with stage writes. Persist range intent
before I/O, sync and read back the range before committing its verified
mark and receipt; no SQLite write transaction held across I/O. Recovery
can acknowledge only the original pending range whose bytes and provenance
are independently verified. Absent or conflicting evidence retains the
original and blocks publication. Before commit verify contiguous coverage
and whole digest, then claim and revalidate the exact target. Copy uses
the existing durable Operation and ordered source/destination claims.
No Box-level claim is held between upload calls.

After dispatch, an uncertain native result becomes UNKNOWN and retains its
reservation and evidence. No replay, final-path deletion or adoption from
matching bytes alone. Restrict stage cleanup to proven owned stages after
a terminal verified disposition; retain original operation and range
metadata. Sync the stage directory before releasing accounting. On
restart, cover unlink-before-ack and refuse uncertain ownership. An orphan
without provenance requires manual review. Storage-full or sync failures
with no conclusive effect retain the original for reconciliation.

| Input | Expected startup or maintenance behavior |
| --- | --- |
| Fresh state | Schema 8 exact DDL; private stage root and bounded reservations |
| Schema 7 or other incompatible state | Refuse read/write runtime startup; preserve database and stage data |
| Schema 8 with altered DDL or unproven stage root | Fail closed and report a recovery blocker |
| Unresolved originals at retirement/uninstall | Preserve state and stages; report blockers and require explicit owner recovery |

P4.2/P4.4 tests must include fresh and incompatible installer/startup/
Doctor/retirement entry points, operation/range foreign keys, duplicate
and overlap races, two-Box claim ordering, wrong Actor/incarnation,
reservation overflow, missing/orphan/symlink stages, crash before/after
stage creation, sync-before-range-ack, native dispatch-before-receipt and
cleanup-before-release, plus abort/commit/expiry races and disk-full.
Verify Schema 7 receipts and files remain intact. SQLite/source fixtures
cannot attest a restricted native backend or power-loss behavior.
