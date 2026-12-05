---
name: box-development
description: Develop or test inside an authorized Box; diagnose actual guest or native environment issues.
---

# Box development

Reuse a suitable owned workspace, or use local Git, VM or CI when simpler. Authorized nested L1/L2 build/install/test and authenticated remote-client setup are ordinary scoped development. Install needed dependencies inside the guest; keep the parent host, foreign resources and credentials separate. Match actual prerequisites to the test, not a historical fixture.

## Bounded guest source transfer

Use supported guest file/Exec or Git, verify destination and bytes, preserve original receipts. Optional `python3 dev/transfer_plan.py --help` helps with bounded transfers; normal supported alternatives are valid.

## Direct MCP orchestration

Discover actual tools and exact resource identities. Reconcile uncertain originals before dependent work; distinguish guest exit from Operation status. Bound reads. Diagnose actual errors; keep useful work and clean up only authorized fixtures.
