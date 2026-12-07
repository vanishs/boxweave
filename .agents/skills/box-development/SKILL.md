---
name: box-development
description: Develop BoxWeave, provision or reuse an owned Box, build or upgrade a nested controller, transfer source, or diagnose guest dependencies and native environment issues.
---

# Box development

Prefer BoxWeave-on-BoxWeave when useful. Identify the exact owned workspace, source revision and available tools before creating another environment. An inner controller can use the containing Box as its independent host; do not inherit outer-host authority. Use ordinary local Git, VM or CI when simpler.

- See [developer setup](../../../docs/development/README.md) and [nesting](../../../docs/design/NESTING.md). Check actual prerequisites; do not force a historical fixture.
- Prefer Git for tracked source; use the native file tools for untracked inputs, generated artifacts or bounded file delivery. Select the route from [source transfer](references/source-transfer.md), not from the old planner. Match exact destination, bytes and required mode; retain original receipts and reconcile uncertainty.
- Use [CI developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md) for local checks and builds; a local result is not hosted/native acceptance.
- Match the required Go version and CGO/host prerequisites to the task before building or choosing an installed fixture. Use [build and install recovery](references/build-install.md) for a local candidate or supported upgrade; don't make native setup a prerequisite for source-only work.

When already documenting material BDH friction or benefit, optionally tag the existing note `BDH feedback: skill.box-development` with the original evidence; no separate report.

The old transfer planner remains available for explicit reviewed use, not a default transfer workflow. The previous skill body and original evidence are retained at their historical paths.

Read only when relevant: [environment and prerequisite recovery](references/environment.md) or [source transfer and receipt integrity](references/source-transfer.md).
