# P2 — Forward-only upgrade

Status: R0–R2 implementation delivered; R3/R5 source and native verification open.

P1 exact head 42f42a2 has 6/6 workflows and 29/29 N2 jobs successful. Additional storage-driver work is excluded by the owner. The bounded populated-host retirement and shared-host boot-fault caveats remain recorded; P2 does not claim to close those unrelated lanes.

## R0 decisions

Retain Schema 8. Define explicit `scoped-v2-schema8-forward-v1` compatibility lineage in fresh manifests and executable build information. Older prereleases without the lineage, even with Schema 8, are not upgrade sources; do not silently enroll old data. Only strict SemVer forward precedence; exact identity is a no-op, same precedence with a different build and downgrades are refused. No reverse migration or previous-version restore. Future changes to schema, helper/Guard protocol, durable journals or unit contracts require an explicit tested forward transition; do not treat this marker as permission to migrate.

Current server uses abrupt process exit on SIGTERM and async original dispatch; it lacks a general coordinated maintenance admission fence. The Root lifecycle helper has a separate read-only handle and can dispatch native effects. Local token/OAuth writers open SQLite independently; recovery has private worker paths. Existing retirement fence/drain is destructive and cannot be reused as an upgrade operation. Existing root maintenance flock only serializes root-local actions. Diagnostic snapshots capture DB+WAL without opening the source and are bounded; they are not backup/restore or a whole-state fence.

## R1 first implementation

`upgrade-plan` is root-local and read-only for the fixed installed target. It binds host, project, installed executable, manifest/unit digest and exact reviewed candidate SHA/build/baseline. Candidate bytes are read with the existing safe file reader and probed as the restricted service identity using a temporary non-writable copy. It reports exact unsettled originals and unreviewed effective unit blockers; live snapshot count is advisory and must be independently revalidated under a future fence. R1 initially exposed no mutating command; R2 adds the explicitly reviewed execution path below. No new MCP tools, state schema or daemon.

## R2 implementation

A root-owned fixed upgrade receipt binds the original review and exact staged candidate. The runtime coordination inode is created on fresh install and by the existing Guard boot command. Shared lifetime locks cover installed CLI/state writers and the Root helper; a separate OFD request lock drains HTTP and periodic retention work before stopping the controller/helper. The durable receipt blocks new commands and the Python uninstaller across process death. Only the exact target executable may start the fixed service while the postflight fence is held. The Guard remains active and no Incus service or guest power mutation is requested.

The coordinator records DRAINING, SEALED, ACTIVATING, STARTING and COMPLETE. It verifies all persistent SQLite rows through a private schema-validated snapshot (including auth, original receipts and staged transfers), external state/root journal file identities and bytes, exact native ownership/policy/forward observations and running guest PIDs. It seals the state while both writers are stopped, replaces only the reviewed binary and manifest with fsync/atomic publication, and independently verifies before reopening. Resume uses only the retained exact target. Pre-activation cancellation is permitted only while the source binary and manifest remain unchanged; it is not a version rollback. Once ACTIVATING is recorded cancellation is refused.

The initial implementation is intentionally same-baseline only; pending/UNKNOWN original, pending file ranges, uncertain GC, changed native state or unreviewed effective unit overrides refuse with the original preserved. The existing diagnostic snapshot's 32 MiB capture bound is a limitation, not a general storage compatibility claim. Real reboot changes the native uptime witness and can block automatic continuation; this requires explicit forward repair design and native proof. No schema migration, downgrade or restore from an older database.

## Verification

Source tests cover version ordering, exact review, receipt validity, coordination lock exclusion and logical credential fingerprint continuity. The existing hosted N2 retirement/reinstall lane is extended after its already-proven second install to use its two distinct builds, running and stopped owned Boxes, TCP/UDP traffic, original token/Exec replay, staged upload and a real process interruption while a conflicting lifetime lock is held. It retains the existing CI gates and requires explicit P2 markers; no new workflow. These are tests to be executed, not claimed PASS results. R5 still needs successful exact-head native evidence and additional interruption-boundary evaluation.
