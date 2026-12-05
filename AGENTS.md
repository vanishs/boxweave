# BoxWeave — repository guidance

## Work on the requested outcome

Use the current source, actual tool contracts and observed results. Confirm the target and relevant revision or resource identity before changes. Historical plans and logs are evidence, not active assignments. Follow the owner's requested sequence.

Choose a useful authorized workspace: local Git, an existing owned Box, an independent nested L1/L2 lab, or CI. Ordinary in-scope edits, dependency installation inside the development guest, builds, tests, fixes and affected retests need no additional project approval. An authorized authenticated test endpoint (including a temporary supported tunnel) is part of that scoped lab, not permission to change the parent host.

Use the smallest useful change and verification. Run focused checks during development; retain valid evidence and run applicable integration/required checks before acceptance. Continue independent work while a CI run or an unrelated blocker is pending. Diagnose the actual error; report what passed, failed, remains pending or needs authority. Save material work in Git/PR or a useful handoff. No mandatory bootstrap, BDH, checkpoint, learning cycle, full repository tour or per-commit full CI.

## Product and authority boundaries

- **Ownership:** use official Go MCP/Incus SDKs and exact authenticated Project, Box UUID/incarnation and native poststate where relevant. Name/IP/UseProject alone is insufficient. Guest Exec is not a host shell. No foreign resources, parent daemon socket or host filesystem exposure.
- **Authorization:** one management capability for independently revocable Actors; no invented admin/viewer roles or OAuth application scopes. Enforce authorization at each request and delayed read. Revocation/disconnect does not undo dispatched effects.
- **Durability:** Persist caller idempotency key and intent before dispatch; preserve original Tracking, BoxWeave and native Operation IDs and receipts. Reconcile uncertain effects; do not blindly replay, adopt, erase or delete UNKNOWN originals.
- **Files/network:** preserve native exclusive-create and typed UNSUPPORTED for unproven conditional replace/delete; no fake CAS. Preserve [native network isolation and verified poststate](docs/design/NETWORK.md) and the [supported upgrade boundary](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). No unapproved daemon-global changes or foreign network effects.
- **Scope:** no unapproved product/API expansion or speculative subsystem. Actual capabilities and product preconditions govern compatibility; a test matrix is evidence, not a runtime allowlist. Do not bypass an actual refusal.
- **Host/release:** physical/shared-host installs, disruptive dependency changes, public exposure, destructive actions and publication require applicable target-specific authority; preserve unrelated resources and original effects. Authorized owned lab work does not need duplicate approvals. Keep v1 separate from legacy main on its dedicated host. Use normal topic PRs, no force-push or protection bypass. Never fabricate acceptance or expose secrets.

## Useful commands and references

Use gofmt and targeted go test for Go changes, python3 -m unittest discover -s scripts -p 'test_NAME.py' for focused Python regressions, python3 scripts/check_format.py for text formatting, and make verify for broader source integration. Inspect the current Makefile/workflows for applicable additional checks.


- [Contributing](CONTRIBUTING.md) and [quality gates](docs/process/QUALITY_GATES.md): checks, PRs, exact acceptance.
- [Product boundary](docs/decisions/PRODUCT_BOUNDARY.md), [MCP contracts](docs/design/MCP_TOOL_CONTRACTS.md), [Operations/recovery](docs/design/OPERATIONS.md), [network](docs/design/NETWORK.md): affected product behavior.
- [Installation/upgrade](docs/getting-started/MANUAL_INSTALL.md), [Doctor/Recover](docs/process/DOCTOR_RECOVER.md), [versioning](docs/process/VERSIONING.md), [release operations](docs/process/RELEASE_OPERATIONS.md): maintenance and release tasks.
- [Optional toolbox and skills](dev/INDEX.md), [documentation index](docs/INDEX.md): find useful resources; direct commands and Git are valid alternatives.

Source, installed-native, physical and release evidence are distinct. Required checks and independent applicable native proof remain in force. Follow the current version policy at release preparation, not every commit. Prefer improving actual code/test/tool friction to adding universal process rules; historical incidents and optional helper errors do not create new permissions or restrictions. Use English in repository code/docs and the user's language in replies.
