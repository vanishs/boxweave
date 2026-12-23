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
forward original is unlocked, those rows can remain `UNKNOWN` or `PENDING`.
A live interrupt often leaves the leftover row `PENDING`. Grant, revoke,
delete, drain, Stop/Start retain, listener reservation, and offline
inventory now ignore a leftover `UNKNOWN` or `PENDING` network row only
when its original has the same protection-release witness. An unreleased
or orphan leftover grant still blocks. Later Create/Delete ACL checks
still follow the published Root policy. If the leftover grant already
reached that published policy, Root keeps the native direction even
though SQLite skipped the unlocked row. An unlocked unpublished leftover
journal does not block later boot-current checks. After those leftover
Boxes are deleted, uninstall and offline archive keep the unlocked
published leftover as history instead of requiring an empty Root policy.

Schema 10 still unique-indexes non-REVOKED listeners. A later ordinary
forward create on that listener, or Delete of the leftover Box, revokes
the protection-released leftover so the listener slot can be reused. The
original stays UNKNOWN. Unlock itself still does not rewrite the leftover
row. After that ordinary revoke, uninstall and offline archive keep the
REVOKED leftover as history. A REVOKED row whose original create already
succeeded still needs the matching successful delete proof.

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
published L0 cannot unlock. Parent-stop of a nested controller host is
therefore repeated from a candidate lab that can unlock, instead of
waiting on that published L0 original.

## Round 3: list and replay after unlock

`operation_get` already rewrote an unlocked UNKNOWN receipt away from
host-local review. `operation_list`, `Get`, scoped original reads and
same-key original replay still used `nextAction` alone, so reconnect
could still present `HOST_LOCAL_REVIEW` after protection was gone.
Those readers now use the same released-protection predicate. An
unreleased UNKNOWN still asks for host-local review.

A later parent-stop attempt on nested host `unlock-parent-host`
produced a real Create UNKNOWN before any inner Exec started. The nested
controller recorded `470b8ff043c5b6ca417df02fa5d34064` as
`POSTCONDITION_UNVERIFIED` / `VERIFY_CREATE_START_TERMINAL_FAILURE`
because the inner container start failed AppArmor `unconfined` on an
enforce nested host. Conflicting create returned `UNKNOWN_BLOCKER`.
MCP unlock `7d823af789f26390acbc36b8b9cf51ff` retired protection; the
original stayed UNKNOWN and inspect reported `NOT_REQUIRED`. Unlock did
not adopt the leftover stopped native instance. Nested parent-stop
acceptance now uses the documented inherited-enforce lab path.

Parent-stop of a nested controller host on lab `unknown-unlock-l1d`
then produced real UNKNOWN records. A short-timeout stop of the nested
host left L1d original `b66980e9019e862e34e9ea0746d2de06` as
`POSTCONDITION_UNVERIFIED`; unlock `d70ae3849489ab70a2bb1630e7964610`
retired protection and the original stayed UNKNOWN. Stopping that host
while inner Exec `25a1de151f810f011ceaccd17a1afdbb` was in flight left
the nested original UNKNOWN / `PROCESS_RESTART_OR_LOST_ACK`; unlock
`340ed37574fb747652d235ad4903ecfd` retired protection and later work
passed. The native stop can finish after the UNKNOWN receipt, so the lab
waits until the host is Stopped, then starts it and waits for Incus and
BoxWeave before finish. Full run `r3h` on host
`e0aa05ce-0745-4f58-b507-1f9120ffb86b` passed and cleaned up. Earlier
runs `r3f` and `r3g` produced the same inner UNKNOWN class and unlocked
after a delayed native stop; those leftover hosts were cleaned after
unlock.

Fresh lab `unknown-unlock-l1e` (`b22382f6-a842-4144-a556-2d16e31bd171`)
installed candidate `8e1222267bf921cbf36af45cc172403b159aea51`, binary
sha256 `09ccde9a9cea292052b08dd9269135b373bef3f3a4a4ca39d8dea0db2e10204b`,
identity MATCH. Acceptance run `r3e` L0 Exec
`a098479e678d569cbb564b9b9e3c56cb` SUCCEEDED, guest exit 0. Unreleased
UNKNOWN still asked for host-local review. After MCP unlock
`fcccff9082be99ad7e0f93ece6bd6dc9` of original
`c863a7d3fa0ed4c931318ce15a59d199`, `operation_get`, `operation_list` and
same-key replay no longer asked for host-local review. CLI unlock
`8568313b3a0c20bc238881b28959db5b` of original
`30f574c24f9a5845b7ab40b2125ed663` showed the same released-history
readers. Originals stayed UNKNOWN.

Nested run `r3e2` L0 Exec `f31c5724bb953cb690a66445eacbbd45` SUCCEEDED,
guest exit 0. L2 restart UNKNOWN `168f956efeeab0f8770deaa2e7e07422` MCP
unlock `65f650de3546407b5521c53105069e54`; SIGKILL UNKNOWN
`52767361de0392c0c171814b2e5d6732` CLI unlock
`b589236776ecc0fe279b032c524352fc`. Guest force-stop Exec
`f49fd85958c15f097ac44c0bc64c439c` stayed SUCCEEDED. L3 host
`79b4f4b1-8db3-4655-9048-116c808c563c` nested `r3e2l3` PASS, including
restart UNKNOWN `f405fc6ee3bb9493b014af06688db69b` and SIGKILL UNKNOWN
`60db5c2584a407c947fda220c09b0e5c`. L2 cleanup passed.

## Round 4: remaining reader and resource-history gaps

Owner decision: after unlock, an unproved Artifact or file transfer is
history. It must not keep occupying live capacity, blocking upgrade, or
leaving the object stuck with no cleanup path.

1. Read interfaces. `box_activity_get` overview and evidence, plus
   diagnostic next actions, use the same released-protection reader as
   `operation_get`, `operation_list` and original replay. An unreleased
   UNKNOWN still reports retained protection. Unlocked evidence reports
   that the original outcome remains unknown.
2. Shared reader. Receipt next actions stay centralized in
   `receiptNextAction`. Activity scans rewrite after closing rows because
   SQLite allows one connection.
3. Artifact and transfer history. Unlock still does not settle, replay,
   continue or rewrite the original UNKNOWN. After that original is
   released:
   - live Artifact and transfer reservations skip the historical UNKNOWN
   - upgrade skips unlocked UNKNOWN transfer rows and their pending ranges
   - continuing chunk/commit on that unverified object stays refused
   - abort, and Artifact delete, become the cleanup path for the leftover
   - startup Artifact range recovery skips a historical UNKNOWN chunk whose
     object was already aborted or deleted, so the controller can restart
   - installed Artifact/transfer UNKNOWN needs a 1 MiB tail chunk and an
     immediate freeze after admission, because a warm range can settle in
     tens of milliseconds
4. Tests. Focused Go tests cover the readers and the Artifact/transfer
   history path. Nested acceptance checks activity readers after unlock.
   Remaining installed nested proof uses a fresh lab because same-version
   different-build upgrade is refused. A live Peer interrupt on lab
   `unknown-unlock-l1g` left the grant row `PENDING` after unlock; later
   readers must treat that leftover the same as leftover `UNKNOWN`. Lab
   `unknown-unlock-l1i` then unlocked a live forward UNKNOWN whose leftover
   stayed `PENDING`. Admission allowed Stop, but `PowerForwards` still
   required every non-REVOKED row to be CONFIRMED, so Stop failed
   `POWER_FORWARD_UNVERIFIED`. Stop/Start retain, later same-listener
   create, and Box Delete now treat that unlocked leftover as history.
   Lab `unknown-unlock-l1j` then unlocked live Peer and forward UNKNOWN
   records and deleted the leftover Boxes. SQLite already treated the
   leftover Peer grant as history, but uninstall still required the
   published Root policy to be empty. Unlock does not rewrite that
   published leftover, so retirement and offline archive now keep an
   unlocked published leftover as history. A live CONFIRMED grant still
   blocks uninstall.
5. Usage edges, no product expansion. Unlock stays one original at a time.
   Unlock does not adopt a leftover Create instance. Same-version
   different-build upgrade stays refused. Published outer L0 cannot unlock
   its own UNKNOWN until that controller is upgraded.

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
