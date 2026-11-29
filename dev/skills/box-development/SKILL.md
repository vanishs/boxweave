---
name: box-development
description: Choose an authorized development environment and preserve native ownership.
---

# Box development

## Reuse-first iteration
Reuse the existing suitable authorized workspace, including nested Boxes; local checkout, VM and CI are valid. Do not require a fresh Box, empty unrelated Project inventory or matching topology merely for functional testing. Observe versions, permissions and environment differences; accept the actual verified result within its scope. Investigate environmental differences when a test fails. Create a new Box only for a concrete test requirement or actual blocker. Actual product preconditions and authorization remain binding.

## Bounded guest source transfer
Use supported guest file/exec mechanisms and preserve original receipts. Verify exact destination and content digest. Optional `python3 dev/transfer_plan.py --help` provides a local planner; it is not authorization.

When preparing large ordinary authorized inputs, check the installed interface bounds rather than discovering them through failed calls. In the current RC15 source, `box_exec` accepts 1–64 arguments, each 1–4096 UTF-8 bytes; `operation_output_get` accepts a page limit up to 65536 bytes (`internal/control/box_tools.go`, `operation_output_cancel.go`). File list limit is 50, not 100. Prefer normal source checkout or the existing bounded file-transfer interface for source delivery; use supported output pagination and preserve exact original receipts. These numbers are version-specific caller-input constraints, not universal preflight gates. Correct proven input errors only; do not repurpose this guidance to circumvent safety refusals or uncertain effects.

## Direct MCP orchestration
Use actual tool discovery and exact resource identities. Resolve an uncertain effect through the original Operation before further dependent work. Bound observations, avoid blind replay, and report unavailable capabilities.
