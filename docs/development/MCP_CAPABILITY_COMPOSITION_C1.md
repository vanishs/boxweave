# PR #208 C1 — SDK input/output implementation checkpoint

Implemented Box description, resource tuning, graceful stop timeout, image publication metadata and gzip selection, volume descriptions, and native metadata projections for Box/image/volume/archive children/host status/metrics. Presence-aware inputs propagate through durable intent, dispatch, exact readback, and recovery. No new tools or ledger migration.

Decisions: 512 UTF-8 byte descriptions; percent CPU allowance 1–100; positive shutdown timeout 1–600 seconds (default 30); gzip only or native default. Compression is requested rather than asserted as observed. Image upload/import formats and optional standalone metadata mutation modes are deferred.

Evidence: owned development Box `08e95578-f550-4f7a-be7e-4d0041eb720b`, baseline `2d2def562a14b5710a69a9f3338b2aeb696dd485`. Focused native/control/state/recovery tests and `git diff --check` succeeded (guest exit 0), Operation `180a11293493c09d0c56f96db00dd442`. Additional presence/readback tests are committed. No routine CI dispatch was made during local development.

Acceptance remains open until the new candidate is exercised on a supported Incus installation, including actual wire behavior and metadata roundtrips. A previous-version native environment or a mock is not candidate acceptance.
