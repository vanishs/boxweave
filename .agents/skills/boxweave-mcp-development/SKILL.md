---
name: boxweave-mcp-development
description: "Develop or review BoxWeave's public MCP interfaces: registered tools, schemas, compatibility, typed errors, bounded results, generated documentation and affected client tests."
---

# Develop BoxWeave MCP interfaces

Use for changes or technical review of BoxWeave's MCP contract, not ordinary tool parameter lookup, live client/cache diagnosis or generic CI recovery. A review request is not permission to change the interface.

- Identify the exact starting source, affected tool/mode and intended observable change. Read the registered handler, typed schema and [behavioral contract](../../../docs/design/MCP_TOOL_CONTRACTS.md) together; installed discovery identifies an actual server, not an unbuilt candidate. Reuse the existing SDK, ownership and durable-operation boundaries.
- Design the smallest compatible change. Inspect input admission, conditional modes, output/error semantics, pagination, idempotency and original effects as applicable. Do not add parallel tools or broaden permissions merely to simplify an Agent workflow. See [contract changes](references/contract-changes.md).
- Keep registered definitions, behavioral documentation, generated catalog/schema and affected guidance aligned. Generate from actual source discovery instead of hand-editing generated output. Review affected product Skills when an interface changes; avoid copying mutable schema facts into them. For an explicitly approved compatibility reset, distinguish the new installed catalog from historical tools, record the baseline and affected client refresh, and retain future compatibility verification rather than introducing unapproved alias tools.
- Prefer the existing Python runner, mcp_lab CLI or SDK for independent-client acceptance; improve tooling when a demonstrated gap warrants it. See [credential lifecycle](../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md#task-bounded-credential-lifetime).
- Select the cheapest evidence that can establish the changed behavior, including relevant positive, refusal and compatibility cases. Use [verification routes](references/verification.md); distinguish source capture, actual client wire behavior, installed/native and release proof. Report compatibility impact and unresolved evidence; release decisions follow the existing policy.

Use the existing development environment and verification guidance as relevant, not as mandatory additional Skills. Optional existing-note tag: `skill.mcp-development` + material evidence.
