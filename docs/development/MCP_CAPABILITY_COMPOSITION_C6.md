# C6 Lifecycle and Volume composition

This candidate implements the explicit stopped-create → attach → start →
readiness flow using existing Tools. Each step has its own original; no
implicit rollback, cross-step worker claim, or operation replay. Read-only
attach persists mode in the original and compares the exact native device
on dispatch, readback and recovery. Detached Volume snapshot create,
restore and delete use one managed parent and an immutable child ID.
Restore uses Incus' synchronous acknowledgement and does not prune
newer snapshots. Explicit restart uses a distinct durable original with
the exact native restart task and Running poststate; readiness is separate.

The installed MCP witness extends the existing volume lane: a rejected
attachment leaves the stopped Box available, volume copy retains independent
data, snapshot restore brings back the original marker, native read-only
mount and write refusal are checked, and restart must replace PID 1.
The marker `PR208_C6_MCP_LIFECYCLE_VOLUME=PASS` refers only to an executed,
successful installed test. Source tests cover read-only recovery and
snapshot identity, exact-parent admission and original settlement.
No tool count or SQLite schema change. No merge or release implied.

Deferred: optional single-request initialization, history-inclusive copy,
root archives with external volumes attached, snapshot expiry modification,
and backend variants not demonstrated by this witness. Root archive
preconditions are unchanged. C7 integrated acceptance remains separate.
