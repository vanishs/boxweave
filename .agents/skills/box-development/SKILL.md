---
name: box-development
description: Develop BoxWeave, provision or reuse an owned Box, build or upgrade a nested controller, transfer source, or diagnose guest dependencies and native environment issues.
---

# Box development

Prefer BoxWeave-on-BoxWeave when useful. Identify the exact owned workspace, source revision and available tools before creating another environment. An inner controller can use the containing Box as its independent host; do not inherit outer-host authority. Use ordinary local Git, VM or CI when simpler.

- See [developer setup](../../../docs/development/README.md) and [nesting](../../../docs/design/NESTING.md). Check actual prerequisites; do not force a historical fixture.
- Prefer Git for repository synchronization where available; otherwise use supported bounded guest file and Exec routes. Verify exact destination and bytes. Retain original Operation receipts, reconcile uncertainty, and distinguish guest exit from durable Operation status.
- Use [CI developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md) for local checks and builds; a local result is not hosted/native acceptance.
- For upgrades use the current [installer guide](../../../docs/getting-started/MANUAL_INSTALL.md). Diagnose actual failures before repeating work or installing dependencies.

The old transfer planner remains available for explicit reviewed use, not a default transfer workflow. The previous skill body and original evidence are retained at their historical paths.

Read only when relevant: [environment and prerequisite recovery](references/environment.md) or [source transfer and receipt integrity](references/source-transfer.md).
