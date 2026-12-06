# P2 — network capacity evidence and reclamation decision

Status: safe current-policy improvements and synthetic acceptance; proposed
reuse and checkpointing are **not implemented or approved**. Part of
[#216](https://github.com/vanishs/boxweave/pull/216). Retain the
[H4B proposal](../history/development/PR188_H4B_RECLAMATION_DESIGN.md)
and current [network contract](../design/NETWORK.md). This is its
implementation-oriented decision record, not a migration or operational
runbook. No change to public APIs, privileges, schema, limits, or address
eligibility is included.

## P2.1 and P2.2: measured evidence and implemented change

The isolated research guest used exact parent
`4a8ff70015921ecf1a9ae6272f00cd07538a254d`; Go 1.26.10, two CPUs.
P1's quality and native runs 47560544939/47560544964 both passed.
All measurements below are source fixtures, not physical guest or packet proof.

| Test | Actual result |
| --- | --- |
| Allocator retained churn /24, /21 | 253 / 2045 distinct IPv4/IPv6/MAC tuples; exact remaining upper bound, no prior tuple reuse, exhausted before reservation |
| Identity and peer budget | Existing last-admission/replay, future Delete reserve, last grant/revoke and invalid historical lineage tests passed |
| One-direction record, 2 / 32 / 256 / 1024 members | 1449 / 5391 / 35115 / 137697 bytes |
| 1024 synthetic members, 32 active directions | 148963-byte canonical record; actual write/read and exact v2 digest match; within 262144-byte bound for this fixture |
| Alternating 31/32-direction projections with 1024 members, 128 pure compile calls | 924.763 ms uncached / 16.954 ms cached; one measurement, not whole-operation or benchmark distribution |
| 8 / 16 / 32-original chain, four-member fixture | Before: 9.57 / 15.97 / 33.13 ms; after: 10.64 / 23.46 / 25.68 ms, noisy single observations; not a general scan speedup guarantee |

Receipts: allocator baseline `a3e0a03a32573e4dcfa428fd818fd168`;
original scale `c411efd281cbc930bbeacc58af4080e9`;
original chain `ef8fc048d647e6e24944d1f7436d1f98`;
optimized regression `d0a80266cf9b6caa9c709c032657b6cb`;
maximum fixture `3c83e75698e841479f9a10f328a3be87`.
All terminal guest exit zero, outputs verified. See PR comments 7444275469
and 7444341415 for installed read-only baseline and original evidence.

The full policy log is linear in history length to verify, and repeated
publication is quadratic cumulatively. 8192 copies of the 148963-byte
fixture would occupy 1220304896 bytes of policy records alone, not including
nine-file effect journals, inode overhead or backups. This is an
extrapolation, not an observed disk usage or a worst-case bound.
Three installed read-only Layer-1 observations showed retained address
counts 7, 21, 2 and no native-only blocked addresses; no exhaustion incident
or leak was observed. Do not exhaust those shared installations.

The safe optimization retains every full pre-effect, pre-publication and
post-publication scan. Within one scan a bounded two-entry cache reuses
only pure guard compilation for exact member and grant slices and exact
installation record. Every policy identity, predecessor, canonical digest,
direction delta and nine-file journal is checked independently. Canonical
bytes already verified by the reader supply the exact previous v2 digest.
Propagate caller cancellation through production scans; return no
completed evidence on cancellation, and never replay an ambiguous effect.
No persistent cache, mtime trust, checkpoint, tail-only shortcut, history
deletion or larger capacity. Preserve post-write verification even under
the common Root lock; it detects durable anomalies independently. Cache
parity, malformed fields, installation change, cancellation and historical
missing-stage negative controls cover the optimization.

## P2.3: recommended address eligibility, separate from identity

Recommend a narrowly scoped follow-up after owner approval: reclaim only
the IPv4 address of a fully proven retired identity, derive fresh UUID,
incarnation, MAC and IPv6 for the new original, and keep the old MAC/IPv6
excluded. This reduces the first limiting resource without deliberately
reusing an entire link-layer/dual-stack identity. It is a refinement of H4B
alternative B and **requires the same independent stale-flow and native
absence proof**. A new MAC alone does not make a reused IPv4 safe. If
IPv4-only reuse cannot meet those proofs, retain all holds. Do not reuse
addresses just because Delete reports SUCCEEDED or a lease is absent.
Never repurpose RELEASED as AVAILABLE.

Current schema and readers prevent a one-line filter:
- network_bindings is keyed by Project/UUID/incarnation/NIC and retains
  historical RELEASED tuples; active IPv4/IPv6/MAC uniqueness is separate.
- network_address_fences is keyed by bridge/family/address, so it cannot
  represent multiple historical owners of a reused address in place.
- network_address_holds.go includes all historical bindings, fences and
  create-pin claims; scopedRetiredClaims requires exact original keys.
  StageCreateBinding and root audit readers must agree about exclusion.
- A verified Delete finalizes dependencies, ownership and immutable
  receipts together. Restores, backups, snapshots, clone/import lineage,
  abandoned Creates and Root boot/recovery all have independent readers.

Proposed data model (not current schema): immutable historical
identity/address-generation lineage and original claims, separate current
address-eligibility/occupancy projection keyed by exact Project/bridge/family
and address, with generation and original references. Preserve one active
or uncertain owner per address in a transactional unique index. A fresh
generation references its retired predecessor and Root evidence. Never
rewrite the previous original or remove idempotency mapping. A service-side
hold query must use the same authenticated generation rules as reservation,
finalization, recovery and maintenance, not simply exclude old rows by
state. Historical UUIDs and all original claims remain inspectable.

Proposed transition:
1. Candidate is a terminal verified Delete, exact Create/Delete/UUID,
   incarnation, bridge, tuple, ACL and trusted Root lineage; no outstanding
   dependent/restore/peer/forward/GC or UNKNOWN claim. Preserve original
   history and reserve eventual retirement capacity.
2. Trusted Root lifecycle lock fences the exact affected address and
   generation. Independently verify actual absence of old native instance,
   ACL, lease, stale route/neighbour/FDB and restorable native references.
   Verify the selected address's stale flow exclusion (both directions,
   protocol families, zones/NAT as applicable), plus whole-bridge default
   deny and unrelated flow continuity. Unsupported observations refuse.
3. Record immutable pre-effect intent and independently verified postimage
   and terminal proof. After durable Root proof, one SQLite transaction
   rechecks exact old generation, claims and revision, publishes
   eligibility; the next Create atomically consumes that eligibility
   with a new original and fresh identity. Before exposure independently
   verify deny-by-default and exact native identity. No whole-bridge
   cleanup, stale lease timer assumption or automatic retry on uncertainty.
4. Root/SQLite non-atomicity requires durable phase barriers and recovery of
   the same original only. Lost ACK or interrupted proof retains a hold.
   An older backup, rollback, or incompatible installation cannot restore
   old eligibility. Until forward migration and boot/recovery/retirement
   compatibility are established, no generation writes.

Design decision required: authorize this changed reuse semantic, and agree
whether IPv4-only scope (recommended initially) is preferable to full tuple
reuse. Current P2 retains the existing policy, even at exhaustion.
The lifetime 8192 retirement identity budget remains independent: address
reuse does not solve it. Do not increase it without archived-lineage proof.

## P2.4: authenticated history checkpoints

Recommend a distinct follow-up after address eligibility is proven.
Keep all original operation/intent/key mappings. A versioned Root checkpoint
must bind installation identity, monotonically increasing generation,
predecessor and archive digests, covered sequence interval, active and
retained-denied projection, retained identity lineage, exact current guard
digest and reserved revoke capacity. Archive the covered records and
original journals immutably before publication. Atomic publication must
not allow old and new generations to dispatch concurrently. Boot and
recovery require the same anchored generation and complete tail, not a
self-signed assertion from the service database. A digest alone without
independently established trusted predecessor/anti-rollback state is
insufficient. Preserve all old receipt lookup and independent archive
verification. No silent truncation, deleting revoked rows on live
endpoints, renumbering, accepting a rolled-back checkpoint, or expanding
limits. Decide archive retention and backup/upgrade compatibility first.

## P2.5: acceptance boundary and remaining work

Current-policy source tests: complete retained allocator, admission reserve,
canonical record and cache/digest parity, missing/forged stage, unsafe
native projection and cancellation refusal. Integrated candidate CI is
required for the Root code change. Reuse installed native baseline and run
existing disposable S2 suite on the exact new head; historical baseline
must not be relabeled new candidate proof.

New reclamation/checkpoint behavior is **deferred**, not a PASS or a new
feature. The existing H4B acceptance list remains mandatory for a later
approved implementation: dedicated disposable topology, churn across
actual pool boundary, old/new generation isolation, stale lease/flow
negative controls, concurrent reservation and restore, retained receipts,
boot and rollback, interrupted transitions and reserve for every revoke.
Physical 1024-guest/8192-event scale is not proven. No packet/reboot/crash
claims for unimplemented reuse. The safe current-policy work may proceed
independently; the owner decisions and native proof are outstanding.
