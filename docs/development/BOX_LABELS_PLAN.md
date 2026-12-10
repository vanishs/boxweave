# Box labels — development and acceptance plan

Starting source: `3d97cc7a3000e6fb495d1d2187720c3c7a7be1a0` (v1, VERSION 1.3.2).
Owner request: independent PR, research, implementation, MCP descriptions, installed
upgrade and actual MCP acceptance on L1 test3, then CI. No publication or merge
is implied.

## P0 — decisions and constraints

- One multi-value set of string pairs; no surrogate record ID. The table
  `box_labels` is keyed by (box_uuid, key, value); exact duplicate pairs
  cannot exist. Store in the controller's SQLite ledger, not Incus, a
  guest, a second database or a permission mechanism. Labels are shared
  descriptive metadata within the authorized Project, not actor ownership,
  an access rule or an authoritative workflow state.
- Exact case-sensitive UTF-8 comparison. Proposed bounds: at most 32 pairs
  per Box, 64 UTF-8 bytes per key and 256 per value, nonempty keys/values,
  no NUL/control characters. Bound filter count and result pages. Use
  deterministic key/value order. Do not place credentials in labels.
- Create can set initial labels. Clone/import default to no inheritance,
  may accept explicit labels. Rebuild, snapshot restore, Start, Stop retain
  them; verified deletion removes the current label rows. A failed or UNKNOWN
  native operation cannot silently remove or assign metadata to an unverified
  Box. Initial labels bind to the original intent and verified UUID; replay
  returns the original receipt, not a second mutation.
- Update uses explicit additive/removal sets, applied atomically, exact-pair
  deletion, no wholesale implicit replacement. Metadata-only update must not
  require stop/restart or perform native configuration writes; preserve
  authorization, original idempotency and lifecycle identity. If mixing label
  and native updates cannot establish one unambiguous settlement contract,
  initially require separate calls. Add/remove of the same pair is invalid.
- List supports key-only and exact key/value predicates, conjunctive matching
  across conditions. Match before UUID keyset pagination (native status
  may still yield empty pages with cursor). Bind filters to any applicable
  cursor contract and preserve exact-name/status/explicit-ID behavior.
  Get and List return deterministic bounded label sets, including empty sets.
  No raw SQL or arbitrary query language.

### Current constraints observed

Source survey (L0 source Box operation `6fe5552761929873c0403e03484bcd93`,
guest exit 0) confirms Schema 8, strict exact table/index fingerprint checks,
one version row, foreign trigger/view refusal, and no generic migration.
Forward upgrade seals the complete logical ledger before/after activation
and requires the installed forward baseline/schema. A new table requires
a deliberate supported forward-only schema transition, not a hidden
startup DDL, a replacement database, weaker validation, or an unreviewed
migration. Investigate a narrowly reviewed v8-to-v9 migration with
old-schema exact validation, new-schema exact validation, fenced and
restart-safe transition, preservation of all existing logical rows,
and explicit handling of interrupted upgrades; prove fresh, old,
new, invalid and refusal cases. Do not widen unrelated compatibility.

L1 test3 observed at `1.2.0-0.gpu.9`, source
`ab17504f04064269f8befaa4ce14a91963082100`, binary SHA256
`bd36a67b0ea597e15ddde72c2afb7656442bfa858c63b9fdfda938c9d587e7c4`,
Schema 8, Project user-1001, ready. It reports existing UNKNOWN original
`ff803682f851521acb63f3dad9dea7e0` concerning Box
`7d23f459-4539-4d5c-acff-04fcab4ba265`.
This is not a disposable new incident. Identify the exact outer host and
matching installed source, inspect the original and actual upgrade-plan
blockers, preserve existing state. No claim release, fault injection,
reset, downgrade or forced upgrade merely to obtain test evidence.
If the supported reviewed path refuses, record the original and blocker;
use a separately identified disposable fixture for valid additional proof,
not as a substitute for the requested target.

## E3a — supported released database compatibility

Owner decision (2026-12-10): the pre-publication no-migration policy is over.
The first Labels schema change is the first application of the reusable
[E3a schema evolution plan](SCHEMA_EVOLUTION_PLAN.md), not a feature-private
migration path. E3a.1–.4 precede the remaining P1.3 lifecycle integration;
E3a.5–.6 run on the actual integrated candidate before final P3/P4 sign-off.
Keep P1.1/P1.2 prototype evidence; freeze the exact v8 definitions before
changing the current schema. No production migration or test3 upgrade yet.

## Ordered phases

| Phase | Exit criteria |
| --- | --- |
| P0 | Source/ownership/operation/schema and target inspection; exact design and migration strategy |
| P1 | P1.1/P1.2 source prototype passed; P1.3 implements E3a foundation, durable metadata receipts, verified lifecycle integration and focused regression |
| P2 | Existing MCP tools and typed contracts, deterministic bounded queries, compatibility, generated catalog/schema and user guidance |
| P3 | Build exact clean candidate, verify hashes, actual reviewed upgrade of L1 test3 and independent authenticated MCP acceptance; preserve original data and claims |
| P4 | Focused and applicable complete integration/CI checks, final evidence and outstanding limitations |

No new Tool names or extra scheduler. Source fixtures do not prove installed
acceptance. The installed build and client-discovered contract must be
observed independently after any upgrade.
