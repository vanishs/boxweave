---
name: box-development
description: Develop or test inside an authorized Box; diagnose actual guest or native environment issues.
---

# Box development

Reuse a suitable owned workspace, or use local Git, VM or CI when simpler. Follow [development autonomy](../../../AGENTS.md#development-autonomy): the containing Box can be the complete independent host for an inner controller. Use ordinary authorized local software and maintenance tools inside it, including supported lifecycle and test connections. Match actual prerequisites to the test, not a historical fixture. For releases with the unified installer, prefer the reviewed install.sh plan/interactive/apply path for forward upgrades; preserve original receipts and use the exact status/resume route in the [maintenance guide](../../../docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline).

## Bounded guest source transfer

Use supported guest file/Exec or Git, verify destination and bytes, preserve original receipts. Optional `python3 dev/transfer_plan.py --help` helps with bounded transfers; normal supported alternatives are valid.

## Direct MCP orchestration

Discover actual tools and exact resource identities. Reconcile uncertain originals before dependent work; distinguish guest exit from Operation status. Bound reads. Diagnose actual errors; keep useful work and clean up only authorized fixtures.

## Local CI/CD iteration

Use the same source-check Make targets, read-only lane description, exact-source development build and report scripts used by CI. See [CI/CD developer tools](../../../docs/development/CI_DEVELOPER_TOOLS.md). A local build or supplied snapshot is not hosted-native acceptance. Use the actual required native prerequisites rather than setting hosted environment markers manually.
