# UNKNOWN protection and unlock unification

Owner-requested implementation, 2026-12-22. Exact v1 base
`c4f4ebd8d4db05363230d8491a58c8f33723bc0f`. This plan replaces the
discussion-only investigation with the confirmed product behavior:

- Any UNKNOWN original can be unlocked through MCP or CLI.
- Unlock only removes protection. It does not settle, replay, adopt, delete
  or change Incus.
- Before unlock, the original still blocks conflicting work.
- After unlock, the original remains UNKNOWN history and must not block
  later work.
- Previously unrecoverable UNKNOWN records, and future unseen
  `error_class` values, must unlock the same way.

The older [UNKNOWN recovery consolidation plan](UNKNOWN_RECOVERY_CONSOLIDATION_PLAN.md)
remains historical. It still assumed no generic unlock.

## Mid-plan correction: keep Schema 10

The discussion draft proposed a new `unknown_unlocks` table and Schema 11.
Current production catalog has **zero** migration edges. Schema 10 is a
frozen clean-install baseline. A schema bump would be a separate
compatibility project.

Unlock therefore records durable history on existing Schema 10 tables:

- a separate `operation_recover` receipt
- `recovery_audit.decision='UNKNOWN_UNLOCKED'`
- an original event `UNKNOWN_UNLOCKED_NO_REPLAY`

No new table. Historical contained-local close, contained Update release
and legacy `RELEASED` rows remain readable as already-unlocked protection.

## Target model

1. **Result**: `operations.state` may stay UNKNOWN. Same-key replay returns
   the original receipt and never redispatches.
2. **Protection**: a row is still defending if it is in-flight, or if it is
   UNKNOWN and not protection-released.
3. **Unlock**: one transaction writes the unlock witness. MCP and CLI call
   the same store function.
4. **Settlement**: optional reconcile may later prove SUCCEEDED or FAILED.
   Settlement is not required to unlock.

The single protection predicate is
`effectiveClaimReleasedPredicate`, extended so a valid unlock witness
counts as released for every action, including `box_peer_set` and endpoint
forwards. Call sites that currently ignore released history, or that keep
Peer UNKNOWN latched after generic release, must use this predicate.

## Mid-plan correction: upgrade helper treated the old install as a copied binary

`scripts/bob_lab_install.py` refused `--mode upgrade` whenever the currently
installed controller did not already match the new candidate digest. That
made a reviewed nested reseal impossible. Upgrade now only requires a real
installed service with a verified build commit. Fresh install still refuses
a copied `/usr/local/bin/boxweave`.

## Mid-plan correction: leftover UNKNOWN peer and forward rows

Unlock does not rewrite `peer_grants` or `forward_claims`. After a peer or
forward original is unlocked, those rows can remain `UNKNOWN`. Grant,
revoke, delete, drain and offline inventory still treated any `UNKNOWN`
grant or forward as a live fence. Those readers now ignore a leftover
`UNKNOWN` network row only when its original has the same protection-
release witness. An unreleased or orphan `UNKNOWN` grant still blocks.

## Mid-plan correction: delete still requires a stopped Box

A running Box still returns `DELETE_REQUIRES_STOPPED`. That is the normal
Delete contract, not an UNKNOWN lock. Acceptance now stops the Box after
unlock, then deletes it.

## Mid-plan correction: drain and uninstall still treated unlocked UNKNOWN as unsettled

Unlock left the original UNKNOWN and did not rewrite leftover peer or
forward rows. Drain, scoped retirement and offline archive still required
the older contained-local or Update retirement proofs, so a generic unlock
could free live work and still block maintenance. Those readers now skip
an UNKNOWN original that has the unlock witness. Leftover UNKNOWN peer and
forward rows are ignored only when that same original is released.

Same-version different-build upgrade remains a product refusal. A nested
lab that still runs the previous 1.8.0 build cannot retire through that
old binary after unlock; a fresh disposable lab is required for the new
candidate.

## Mid-plan correction: upgrade and repair still saw released history

Admission already ignored a released UNKNOWN, but upgrade, Project repair
and local reviewed settlement still treated any remaining UNKNOWN row as
unsettled unless it matched the older contained-local or Update leaves.
A generic unlock sets `claim_protection=REVIEWED_RELEASED`. Those
maintenance filters now skip that released history. The original stays in
the complete ledger witness.

## Mid-plan correction: uninstall inspect must tolerate older ledger fixtures

The uninstall SQLite snapshot started reading Schema 10 unlock columns
unconditionally. Offline FakeHost fixtures and schema 5 ledgers have no
`operations.resource_key` and no peer/forward `operation_id`, so inspect
failed closed on missing columns. Unlock skip now runs only when those
witness columns exist. Older schemas still fail closed on unresolved
UNKNOWN, and a Schema 10 unlock still retires protection.

## Round 2: inspect, diagnosis and nested layers

Admission and navigation already treat an unlock witness as released.
Inspect, Doctor recover-plan and automatic recovery still keyed some
views off the legacy `Released` audit flag. After unlock, inspect could
keep asking for recovery even though later work was free.

`RecoveryTarget.ProtectionReleased` now records the unified predicate.
Inspect after any protection release reports `NOT_REQUIRED` /
`ORIGINAL_PROTECTION_RELEASED`. Optional reconcile still uses observe
proof and may later settle the original. Automatic recovery and Doctor
recover-plan skip an already released original.

Nested round-2 acceptance creates second-layer Boxes on the new
controller, produces UNKNOWN by controller restart and by SIGKILL,
records a forced guest stop, unlocks, then installs a third-layer
controller and repeats the same checks there.

A later nested pass found three remaining mismatches. Unlock receipts
used `unlock:` resource keys and a `mode=unlock` intent, so
`operation_get` reported `RECOVERY_LINK_UNVERIFIED`. Activity still
listed unlocked UNKNOWN Peer/Forward leftovers as live issues. A second
unlock with a new key failed even though protection was already gone.
Unlock of an already released original now records
`ORIGINAL_PROTECTION_ALREADY_RELEASED` without rewriting the original.
Unlock receipts navigate to the original. Activity skips those released
network leftovers.

Third-layer Boxes created by an enforce nested controller still need
the documented inherited-enforce lab path: inner-daemon-only
`INCUS_SECURITY_APPARMOR=false`, ancestor label unchanged, and
`lxc.apparmor.profile=unchanged` for deeper native starts. That is not
a product default and not an unconfined fallback.

A later nested pass found the third-layer installer copy used the
thin checkout `install.sh` without `scripts/install_core.py`, so the
inner plan refused. Nested delivery now copies the reviewed
self-contained candidate wrapper when present, otherwise the checkout
wrapper together with `install_core.py`. Nested layers also check
`host_status` after unlock and unlock one SIGKILL original through CLI.

After unlock, `operation_output_get` still reports an unverified Exec
outcome when output metadata is missing, but its next action reads the
original instead of requiring recovery inspection. `operation_get` also
rewrites the unlocked UNKNOWN receipt next action from host-local review
to the released-history navigation.

Nested acceptance records that product `box_stop` returns
`RESOURCE_BUSY` while Exec is in flight. A native guest force-stop and
an idle short-timeout product stop currently settle without leaving
UNKNOWN. Controller restart and SIGKILL still produce UNKNOWN, and
those originals unlock on the second and third layers. Stopping the
outer lab Box from published L0 can itself leave an L0 UNKNOWN that
published L0 cannot unlock.

## Implementation sequence

1. Add unlock write and the unified released predicate.
2. Switch admission, Create, capacity, readiness, Delete, peer, volume,
   GC, recovery settlement, Doctor, upgrade, uninstall and navigation to
   that predicate.
3. Expose `operation_recover mode=unlock` and
   `boxweave recover --action unlock`.
4. Update contracts, generated MCP catalog and focused tests.
5. Debug on a nested lab Box until the acceptance checks pass.

## Acceptance

- Any action and any `error_class` can unlock through MCP and CLI.
- Before unlock, conflicting work still returns `UNKNOWN_BLOCKER`.
- After unlock, same-box work, Delete, wait_ready, new Create, capacity,
  Doctor, upgrade and uninstall no longer fail because of that original.
- Unlock does not change Incus. A Create that already left a Box keeps it.
- Same-key replay of the original mutation still returns the original
  UNKNOWN receipt.
- Unlock of one layer does not touch another layer's ledger.
