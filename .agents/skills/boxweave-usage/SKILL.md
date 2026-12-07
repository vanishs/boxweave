---
name: boxweave-usage
description: Use BoxWeave MCP for your own workloads and Linux workspaces; choose, reuse or manage owned Boxes, execution, storage and connectivity, or understand product capabilities.
---

# Use BoxWeave

BoxWeave provides persistent Linux environments through authenticated MCP; the client does the reasoning. Use this skill for the user's application or infrastructure task, not for developing BoxWeave itself. An explanation or capability question does not authorize changes.

- Identify the intended controller and owned workspace; reuse verified identity and current discovery. If the target or build is uncertain or changed, inspect `host_status` and the actual available tool definitions. Choose a suitable existing Box before creating one. Preserve valuable work and confirm the intended scope of replacement or deletion.
- Choose the smallest supported operation for the task. Use normal guest Git, commands and service management where appropriate; a Box is not the controller host. Keep controller credentials private. Use [workload choices](references/workloads.md) for lifecycle, data, file and network decisions.
- For mutations, preserve the original idempotency key and Operation ID. Follow actual read-only next actions and verify the requested postcondition; creation is not guest readiness, and Operation success alone is not successful guest execution. If an effect is uncertain, recover the original instead of replaying it.
- For a version, tool or behavior mismatch, use [matching contracts and adaptation](references/version-and-contract.md). Do not require a fresh version scan on every familiar action or assume the newest documentation describes an older installation.
- For a runtime fault rather than an ordinary workload choice, use the diagnostic skill if available, or the relevant matching product guide. Report the actual result, retained resource identities and any unresolved work. A refusal or missing observation is not permission to bypass a boundary. Continue useful independent work when possible.

The installed schemas and matching product contracts determine exact inputs and behavior; this skill is decision guidance, not a second API or required workflow. No repository checkout, developer harness or additional tool is required to use the supported MCP operations. Optional existing-note tag: `skill.boxweave-usage` + material evidence.
