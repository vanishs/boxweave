# BoxWeave — repository guidance

## Work on the requested outcome

Follow the owner's scope and sequence. Use current source, actual tool contracts and observed results; confirm the target and revision/resource identity. Historical records are evidence, not active tasks.

Choose an authorized local Git workspace, owned Box, independent nested lab, VM or CI. Ordinary in-scope edits, guest dependencies, builds, tests and retests need no extra approval. An authorized test endpoint does not grant parent-host access.

Make the smallest useful change and run relevant checks. Reuse valid evidence; perform applicable integration and required acceptance before claiming completion. Continue independent work during waits, diagnose actual failures, and save material work in Git/PR or a useful handoff. Report limitations and unresolved effects. No mandatory bootstrap, BDH, checkpoint, learning cycle, repository tour or per-commit full CI.

## Stable boundaries

- **Ownership and authorization:** enforce exact authenticated ownership and resource identity, native poststate and independently revocable Actors on each request and delayed read. No foreign resources, host filesystem or parent daemon socket exposure. Guest Exec is not a host shell; use official Go MCP/Incus SDKs. See [security](docs/design/SECURITY.md).
- **Durability:** persist caller idempotency key and intent before dispatch; preserve original Tracking, BoxWeave/native Operation IDs and receipts. Reconcile uncertainty, never blindly replay, adopt, erase or delete UNKNOWN originals. Disconnect/revocation does not undo dispatched effects. See [operations](docs/design/OPERATIONS.md).
- **Product scope:** preserve the [product boundary](docs/decisions/PRODUCT_BOUNDARY.md), [MCP/file contracts](docs/design/MCP_TOOL_CONTRACTS.md), [native network isolation](docs/design/NETWORK.md) and [supported upgrade lineage](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). No unapproved product/API expansion or bypass of actual refusals. Test matrices are evidence, not runtime allowlists.
- **Authority:** physical/shared-host installation, disruptive dependency changes, daemon-global changes, public exposure, destructive actions and publication require applicable target-specific authority; preserve unrelated resources and original effects. Authorized owned lab work needs no duplicate approval. Keep v1 separate from legacy main on its dedicated host. Normal topic PRs only; no force-push, protection bypass, secrets or fabricated evidence.

## Find only what you need

Use the [task-based documentation map](docs/INDEX.md#develop-and-verify) or [optional toolbox](dev/INDEX.md) for relevant references; direct source, Git and tests are valid alternatives. Run [applicable checks](docs/process/QUALITY_GATES.md); source, installed-native, physical and release proof are distinct. Follow [versioning](docs/process/VERSIONING.md) at release preparation, not every commit. Use English in repository code/docs and the user's language in replies.
