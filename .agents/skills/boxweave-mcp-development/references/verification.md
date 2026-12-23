# Select interface evidence

Use the existing source, fixture and acceptance paths. Pick checks for the actual affected surface; no mandatory native controller setup for source-only work.

## Registered metadata and generated reference

From the repository root, use the matching Go toolchain and existing generator:

```sh
make mcp-catalog
make mcp-catalog-check
```

If make is unavailable, the equivalent existing commands are `python3 scripts/mcp_catalog_docs.py` and `python3 scripts/mcp_catalog_docs.py --check` (use the appropriate Go executable). The check is read-only. The [source fixture](../../../../scripts/release_fixtures/catalog_capture_test.go.txt) uses authenticated loopback discovery in an isolated test, including pagination and independent Actors; it needs no installed controller or production credential. Preserve full tool objects and static resource templates rather than selected summaries. If prerequisites are unavailable, record the blocked actual capture; a JSON render from a checked-in schema is not a fresh discovery.

The [catalog generator tests](../../../../scripts/test_mcp_catalog_docs.py) check exact nested metadata, drift, invalid captures and non-mutating check behavior. For example, changing an advertised input bound requires the actual strict schema and runtime validator to agree; test old/new boundary cases, regenerate both outputs and compare with the original source. A deliberate change to a strict constraint can be breaking even with the same tool count.

For a wording change, run `python3 scripts/mcp_catalog_diff.py --before "$BASE_SHA" --after "$HEAD_SHA"` with two full, reviewed local commits. It runs the authenticated source fixture in temporary worktrees. Review the changed tools, total prose characters and first paragraph of server instructions (512 UTF-8 bytes maximum). Exit 0 means `UNCHANGED` or `WORDING_ONLY`, 1 means structural differences, 2 means no usable comparison. Unknown metadata, data literals, array order and server versions remain structural. A wording-only result is not behavioral, installed or release compatibility proof.

## Behavioral and client evidence

- Select existing tests in [internal/control](../../../../internal/control), e.g. strict input and SDK handshake tests for registration, UX tests for byte bounds/output integrity, domain tests for actual behavior, operation/authorization tests for original effects or refusal. Prefer the exact affected assertion and a positive plus relevant negative case. Use a full required check when applicable.
- For new long-running private reads or exports, compare sibling handlers through the final publication boundary, not only admission and native I/O. Where the existing contract requires a live credential at publication, exercise revocation or expiry during final validation with an isolated fixture; assert no published result and the expected stage, reservation and original-operation state. Preserve the separate settlement rules for already-dispatched mutations.
- For an output-only proposal, compare unchanged default and chosen bounded responses on the same input/state; test complete pagination, stable identities and partial/unavailable observations. Compare actual serialized response bytes/calls, not inferred model tokens. For resource links, inspect actual wire envelopes and authenticated resource policy; rendered connector text cannot prove raw links.
- For installed evidence, use the [scenario suite](../../../../tests/mcp/README.md), [Agent acceptance](../../../../docs/verification/MCP_AGENT_ACCEPTANCE.md) or [Python acceptance](../../../../docs/verification/MCP_PYTHON_ACCEPTANCE.md) as applicable. The offline command `python3 scripts/mcp_acceptance.py --plan affected --tag file` demonstrates scenario selection only; choose the actual affected case/tag. Inspect the plan before any authorized disposable-fixture effects. No production credential, live fault injection or broad native run just to review a schema.
- On a live mismatch, first bind the actual server and available discovery. A source candidate can differ from older installed versions or client cache; do not use latest JSON as the installed contract. Verify the actual negotiated client if needed and report what could not be observed.
- Preserve original receipts and typed refusal assertions, exact source/build and actual guest results. Never replace expected results to conceal a regression or count an offline plan as executed acceptance.

Report what changed, affected callers/contract modes, proof and cost where observed, remaining compatibility limitations and whether matching generated docs/Skills need correction. Reuse the existing [quality gates](../../../../docs/process/QUALITY_GATES.md) and verification Skill for final evidence/CI; keep release acceptance separate.
