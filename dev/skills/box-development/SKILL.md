---
name: box-development
description: Choose an authorized development environment and preserve native ownership.
---

# Box development

## Reuse-first iteration
Reuse the existing suitable authorized workspace, including nested Boxes; local checkout, VM and CI are valid. Do not require a fresh Box, empty unrelated Project inventory or matching topology merely for functional testing. Observe versions, permissions and environment differences; accept the actual verified result within its scope. Investigate environmental differences when a test fails. Create a new Box only for a concrete test requirement or actual blocker. Actual product preconditions and authorization remain binding.

## Bounded guest source transfer
Use supported guest file/exec mechanisms and preserve original receipts. Verify exact destination and content digest. Optional `python3 dev/transfer_plan.py --help` provides a local planner; it is not authorization.

For unusually large inputs or a proven input error, consult the actual installed tool contract or matching source. Use normal supported source delivery and output pagination when useful. Do not carry version-specific numeric limits or historical failures forward as general workflow requirements.

## Direct MCP orchestration
Use actual tool discovery and exact resource identities. Resolve an uncertain effect through the original Operation before further dependent work. Bound observations, avoid blind replay, and report unavailable capabilities.

For a restart witness, process active and endpoint ready are separate
observations. Reconnect after the expected readiness observation, with a
bounded wait, and inspect the original receipt before further mutation.
Separate the required functional witness from optional destructive cleanup;
a denied cleanup is not evidence that the completed witness failed.
