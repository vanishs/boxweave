---
name: box-development
description: Develop or test inside an authorized Box; diagnose actual guest or native environment issues.
---

# Box development

Reuse a suitable owned workspace, or use local Git, VM or CI when simpler. Follow [development autonomy](../../../AGENTS.md#development-autonomy): the containing Box can be the complete independent host for an inner controller. Use ordinary authorized local software and maintenance tools inside it, including supported lifecycle and test connections. Match actual prerequisites to the test, not a historical fixture.

## Bounded guest source transfer

Use supported guest file/Exec or Git, verify destination and bytes, preserve original receipts. Optional `python3 dev/transfer_plan.py --help` helps with bounded transfers; normal supported alternatives are valid.

## Direct MCP orchestration

Discover actual tools and exact resource identities. Reconcile uncertain originals before dependent work; distinguish guest exit from Operation status. Bound reads. Diagnose actual errors; keep useful work and clean up only authorized fixtures.
