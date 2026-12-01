# PR #208 C1 — SDK input/output implementation checkpoint

Implemented Box description, resource tuning, graceful stop timeout, image publication metadata and gzip selection, volume descriptions, and native metadata projections for Box/image/volume/archive children/host status/metrics. Presence-aware inputs propagate through durable intent, dispatch, exact readback, and recovery. No new tools or ledger migration.

Decisions: 512 UTF-8 byte descriptions; percent CPU allowance 1–100; positive shutdown timeout 1–600 seconds (default 30); gzip only or native default. Compression is requested rather than asserted as observed. Image upload/import formats and optional standalone metadata mutation modes are deferred.

Evidence: owned development Box `08e95578-f550-4f7a-be7e-4d0041eb720b`, baseline `2d2def562a14b5710a69a9f3338b2aeb696dd485`. Focused native/control/state/recovery tests and `git diff --check` succeeded (guest exit 0), Operation `180a11293493c09d0c56f96db00dd442`. Additional presence/readback tests are committed. No routine CI dispatch was made during local development.

Acceptance remains open until the new candidate is exercised on a supported Incus installation, including actual wire behavior and metadata roundtrips. A previous-version native environment or a mock is not candidate acceptance.

## Native acceptance and corrective iteration

Exact initial implementation `e960ae711fa1e098ce625c93b1ff0c26335bbd8b`: clean `go test ./...` passed all 11 packages (original `b4641d124c2f03cb673514e64396aa4a`). Installed via normal forward upgrade in owned Incus 7.6 lab `3d2c32fe-3a9d-459d-af6f-0c21a4c13bb3` (upgrade original `ed8e4171cd5ebc35e9c9cb827561ac74`, unchanged native structure/runtime witnesses). Actual HTTP MCP discovery: 37 tools, all C1 input properties present; host status and owned Box/image metadata readback verified.

Native results: image publish description/expiry and exported gzip magic passed (`cb34326b3c77b05b5471415cf1a0a2ff`); volume create description/content type passed (`94b15d0f2db3d624df68f9b5be9d9546`). Copy explicitly empty description inherited source description instead (original `4bece9bf700a67e4814a9e9cdee2331b`, UNKNOWN, retained). Corrected live original-copy finalization to check terminal native success and exact target identity, use ETag-conditioned update only if requested description differs, and verify metadata/config/creation identity. Recovery remains read-only; never replay or adopt the old UNKNOWN. Added regression for empty clear, no-op and invalid identity/attachment/ETag.

Snapshot create succeeded (`24725eba285801594a19e07202c7ecd6`), but MCP read returned a protocol error. Reproduced output schema validation failure in Go: embedded observation's hidden CreatedAt conflicted with ledger created_at. Explicit observation-field projection fixes both snapshot and backup view schema without changing public keys. Regression covers unavailable and observed metadata including explicit false/zero. Both corrective tests passed in original `b9cbb92d87193ce6806907f3e7f24391`.

Remaining: first Box create original `d5e3f91681854be0d37135a701d36b85` UNKNOWN without native acknowledgement; reserved identity and claims remain intact. Recovery inspect returns SCOPED_LIFECYCLE_ORIGINAL_ACK_UNPROVED; no replay or release. Exact native rejection cause still unknown. Corrected candidate native acceptance, graceful stop, Box create/update/clone/import tuning, backup and metrics roundtrips still outstanding. No public L1 changes. No claim of C1 signoff.
