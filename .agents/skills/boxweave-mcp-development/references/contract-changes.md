# Change the contract, not a second API

Start from the affected source and actual request. These paths identify existing implementation seams, not a mandatory repository tour.

| Concern | Current authority and implementation route |
| --- | --- |
| Registration and transport | [Server](../../../../internal/control/server.go), domain registration files in [control](../../../../internal/control), [SDK binding](../../../../docs/design/MCP_BINDING.md). Use the official SDK and typed handlers; do not invent a dispatcher. |
| Input and admission | [Strict registration](../../../../internal/control/strict_tool.go), [UX constraints](../../../../internal/control/mcp_ux.go), relevant domain validators and policy constants. Derive final schema from the typed input and existing schema composition. Preserve unknown-field rejection, exact names, conditional modes, omitted/zero/null semantics and runtime byte/cross-field checks. |
| Success and error | Typed output and [ToolFailure](../../../../internal/control/tool_failure.go), [behavioral contracts](../../../../docs/design/MCP_TOOL_CONTRACTS.md). Keep error metadata separate from success schema. Preserve safe code/category/admission/next_action and original receipt identity. Do not expose raw private backend errors or claim NOT_ADMITTED unless proved. |
| Durable effects | [Operations](../../../../docs/design/OPERATIONS.md), original receipt/recovery tests and [product boundary](../../../../docs/decisions/PRODUCT_BOUNDARY.md). Distinguish transport loss, admission, native effect and guest exit. No new-key replay or weakened ownership/authorization. |
| Output and efficiency | Prefer existing field selection, pagination, bounded batches and optional resource references where supported. Preserve default behavior, full relevant evidence, explicit partial coverage and continuation; a smaller response must not hide UNKNOWN, refusal or guest exit. SDK read-only hints are not authority and mixed modes have distinct effects. |

Before a change, distinguish a real defect against an existing promise from a new public promise. For input changes consider callers using the old shape and the new shape, absent/zero/null versus explicit inputs, invalid combinations and unknown properties. For output changes consider missing optional versus null/zero, typed errors, lossless bytes, cursors, resource links and clients that only expose text. An additive property is not automatically compatible with every consumer. Test the actual affected modes, not just the happy path or a tool count.

## Keep product knowledge synchronized

Use [generated catalog](../../../../docs/design/MCP_TOOLS.md), [exact schema](../../../../docs/design/MCP_SCHEMA.json) and [generator](../../../../scripts/mcp_catalog_docs.py). Modify the real registration/handler and appropriate existing behavior contract when required. The current-worktree capture uses the final SDK discovery, not an independent parser of Go struct tags. Regenerate through the existing command and review exact field/annotation/description differences, preserving unmodified metadata and schema array order. Check narrative contracts independently: a matching generated catalog does not prove runtime semantic compatibility.

For native metadata, preserve exact local-versus-inherited observation, explicit patch semantics and bounded scan continuation even with zero matches; metadata is not authority or a SQL mirror. Use the matching behavioral contract for limits and lifecycle.

For a public change, inspect only relevant product Skills, their references and documentation examples. Keep facts in the canonical contract and runtime constants; correct stale decisions or links, not every mention. The installed-version bridge in product usage/diagnostics should continue to handle older contracts without guessing. If a change conflicts with a frozen historical blob-retention mapping, preserve the original evidence exactly and use the established explicit retention route rather than weakening the oracle or silently rewriting history.

Consult [versioning](../../../../docs/process/VERSIONING.md) when reporting observable compatibility impact. BoxWeave's Minor is MCP-contract-oriented, not a universal backward-compatibility promise. An unchanged catalog alone does not establish behavioral equality; exact release classification and publication remain separate. Do not force a client refresh, SDK upgrade or new release simply to review a source contract.

## Description-only revisions

Follow the [public MCP description policy](../../../../docs/design/MCP_TOOL_CONTRACTS.md#public-mcp-description-policy).
Put cross-tool guidance in the existing Server Instructions, retain local
standalone effect/recovery safeguards, and express field-specific semantics
in schema descriptions. Use current actual runtime constraints as authority.
Clients may omit initialization instructions; never depend on those alone.
For a wording-only revision, compare authenticated discovery before/after
with only description fields stripped; all other tool/schema/annotation/
resource-template metadata must remain identical. Regenerate the catalog and
run the official SDK initialization, standalone mutation safety and affected
mode tests. Report actual character counts separately from real model uptake,
tokens, calls and latency. Do not infer compatibility or a release decision
merely from the smaller descriptions.
