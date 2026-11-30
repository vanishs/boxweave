# P2 — Forward-only upgrade

Status: R0 complete; R1 baseline and read-only review implemented; execution and R5 open.

P1 exact head 42f42a2 has 6/6 workflows and 29/29 N2 jobs successful. Additional storage-driver work is excluded by the owner. The bounded populated-host retirement and shared-host boot-fault caveats remain recorded; P2 does not claim to close those unrelated lanes.

## R0 decisions

Retain Schema 8. Define explicit `scoped-v2-schema8-forward-v1` compatibility lineage in fresh manifests and executable build information. Older prereleases without the lineage, even with Schema 8, are not upgrade sources; do not silently enroll old data. Only strict SemVer forward precedence; exact identity is a no-op, same precedence with a different build and downgrades are refused. No reverse migration or previous-version restore. Future changes to schema, helper/Guard protocol, durable journals or unit contracts require an explicit tested forward transition; do not treat this marker as permission to migrate.

Current server uses abrupt process exit on SIGTERM and async original dispatch; it lacks a general coordinated maintenance admission fence. The Root lifecycle helper has a separate read-only handle and can dispatch native effects. Local token/OAuth writers open SQLite independently; recovery has private worker paths. Existing retirement fence/drain is destructive and cannot be reused as an upgrade operation. Existing root maintenance flock only serializes root-local actions. Diagnostic snapshots capture DB+WAL without opening the source and are bounded; they are not backup/restore or a whole-state fence.

## R1 first implementation

`upgrade-plan` is root-local and read-only for the fixed installed target. It binds host, project, installed executable, manifest/unit digest and exact reviewed candidate SHA/build/baseline. Candidate bytes are read with the existing safe file reader and probed as the restricted service identity using a temporary non-writable copy. It reports exact unsettled originals and unreviewed effective unit blockers; live snapshot count is advisory and must be independently revalidated under a future fence. No mutating upgrade command is exposed. No new MCP tools, state schema or daemon.

## Remaining work

R2: durable root-owned forward-only intent/phase receipt, coordinated admission/dispatch and all local state-writer exclusion, exact immutable staged candidate, cold ledger and external-state evidence, fail-closed activation with the Guard left intact; ensure fresh/retirement/recovery commands cannot race an interrupted upgrade. Reject any unsupported active original without replay. R3–R5: resume/repair only exact target, prove native continuity using two distinct versions of this new baseline, active guest services, peers, forwards, credentials, receipts, transfers and interruption boundaries. Keep the pre-activation refusal distinct from after-activation forward recovery. No version rollback. Existing P1 fixture is pre-baseline and must not be converted implicitly.
