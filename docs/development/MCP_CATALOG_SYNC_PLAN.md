# MCP documentation synchronization — investigation and implementation plan

Status: P0–P6 source implementation and local acceptance complete; hosted PR checks remain pending. Original planning base: v1 at `f45a0c30728ca175afd87c029a356112efd0b462`; implementation and baseline discovery: v1 at `95a230c58725eb91c950920d12a708d6b7283b42`. No release, installed-native or merge claim.

## Goal

Make the public MCP catalog and machine-readable reference reproducible from the actual registered tools, final SDK schemas, annotations and descriptions. Eliminate hand-maintained inventories, counts, parameter lists, and duplicated numeric limits wherever the source can express them. Keep explanatory contracts and practical examples readable for users and Agents. A documentation generator is a development aid, not another production service or required Agent entry workflow.

## Initial evidence and reuse opportunities

- [Service and registration](../../internal/control/server.go), [strict registration helper](../../internal/control/strict_tool.go), and [schema refinements](../../internal/control/mcp_ux.go) are the actual implementation path; inspecting only Go structs or source text would miss SDK normalization, schema refinement, defaults and custom validation.
- [Authenticated HTTP fixture and discovery test](../../internal/control/server_test.go) runs a real SQLite-backed SDK service with an absent Incus socket. It already independently checks the expected tool inventory and mutation/read behavior.
- [Release catalog capture fixture](../../scripts/release_fixtures/catalog_capture_test.go.txt) performs authenticated protocol initialization, paginated discovery, and multiple-Actor comparisons. [Release planner](../../scripts/release_plan.py) already consumes source-bound capture for compatibility analysis. Investigate reuse before creating a second capture implementation. Do not change release fingerprints, original evidence, or release approval semantics merely to generate docs.
- Current [tool catalog](../design/MCP_TOOLS.md) and [detailed contracts](../design/MCP_TOOL_CONTRACTS.md) have overlapping prose and source-dependent facts. Some limits are in schema descriptions, some in actual Schema constraints, some in Go constants/validation, and some in runtime responses or negotiated capabilities. These are distinct evidence classes.

## Design principles

1. Source discovery is the canonical **source-level** public surface. Actual authenticated installed discovery plus build identity is authoritative for a particular deployment. Never advertise a new source feature as present in an older binary.
2. Capture the real registered, final SDK-exposed metadata without invoking mutating tools, opening a production ledger, requiring a live Incus daemon, or introducing a public metadata endpoint.
3. Preserve exact JSON Schema semantics including nested properties, references, required/optional fields, enumerations, composition, additional properties, annotations, descriptions and output schemas when present. Do not invent defaults, permissions or output schemas that are absent.
4. Numeric constraints not exposed by Schema must come from the relevant implementation constant or validator through a narrowly justified shared source metadata mechanism, or remain an explicit link to the runtime contract. Do not extract guessed numbers from prose or misrepresent byte limits as character limits. Distinguish static, conditional, negotiated and environment-dependent limits. Keep independent behavior tests: generating both implementation assertions and tests from one self-confirming table is not verification.
5. Prefer a small stable human-readable Markdown catalog and an exact machine-readable JSON reference if useful; evaluate whether detailed generated parameter tables improve readability. Avoid putting huge raw schema dumps into README or AGENTS.md. Retain hand-written semantics, examples, failure behavior and safety boundaries in the canonical contract pages.
6. Deterministic generation from the same source: no timestamps, absolute paths, random tokens, host identity, environment-specific noise or unstable order. Preserve array order where meaningful. Fail explicitly on incomplete discovery or invalid output. No secrets in generated files.
7. Use the smallest suitable development environment: BoxWeave-on-BoxWeave preferred where useful, ordinary local checkout/VM/CI equally valid. No mandatory fresh host, public tunnel, live mutation, BDH, or full native CI per edit for source-only catalog generation.

## Stages

| Stage | Work and expected result |
| --- | --- |
| P0 | Deep investigation and proof of concept: enumerate registration and schema transformation paths, release capture and fingerprint dependencies, actual tools/list metadata, handwritten duplicate facts, static/runtime/conditional limits, output formats and existing tests. Compare candidate approaches using real source discovery and timings. Record source revision, observed catalog, limitations, reusable assets, and an implementation choice before P1. |
| P1 | Reuse or extract a small authenticated source-discovery capture path from the existing service/test fixture; support all pages, distinct identities, valid protocol negotiation, safe failures, canonical serialization and tests. Keep release capture compatibility and separate existing installed checks. |
| P2 | Generate the canonical human-readable inventory and exact machine-readable Schema reference (or justify a smaller representation). Evaluate stable generated sections versus separate generated files, preserve navigation/anchors, and eliminate duplicated manual counts. |
| P3 | Resolve parameters, defaults and limits that are not faithfully represented in final discovery. Prefer existing validated constants and metadata; introduce only necessary shared facts or link to canonical behavioral contracts. Verify cross-field and conditional behavior independently. Do not expand product/API scope. |
| P4 | Reconcile current user, developer and Agent-facing documentation; keep practical examples and behavioral prose in appropriate pages, link to canonical reference, retain historical counts and immutable evidence. Coordinate with #233 so its reorganized docs are preserved. |
| P5 | Provide one convenient local generation command and read-only drift check, with explicit outputs and actionable errors. Reuse existing format/test/CI paths and coordinate with #224's CI efficiency work. Measure cost and affected-path selection; do not add unnecessary long-running jobs, duplicate builds or broad mandatory reading. No automatic pushes or release effects. |
| P6 | Verify determinism, exact discovery parity, regression and negative cases, schema/constraint change detection, unchanged protected release fingerprints for unchanged contracts, current docs navigation, and actual installed comparison on a matching authorized candidate where useful. Record evidence and remaining differences; batch coherent changes, then use normal PR verification. |

## Acceptance

- A clean checkout can generate/check documentation without an installed controller or external credentials; fixture credentials remain local and ephemeral.
- Generated inventory, count, schemas and annotations correspond exactly to fully paginated authenticated discovery of the selected source. Differences from installed older versions are explicit, not silent.
- Changing tool registration, a description, an enum, a required property, a schema constraint or a source-backed documented numeric limit produces the relevant deterministic documentation change or an actionable drift finding.
- Nested schemas, absent optional metadata, byte-versus-character boundaries, conditional/default semantics, malformed/partial discovery, duplicate names and pagination failures have focused tests.
- Existing independent authorization, inventory, validation and behavior tests retain their purpose. A source capture is not native, physical or release acceptance.
- User/developer guides remain short and link to the canonical references. Historical documents are not mechanically rewritten.
- The generation/check workflow is quick enough for normal iteration; existing CI is reused where applicable, with no new universal development restriction.

## Coordination and exclusions

This PR is separate from #233 (documentation reorganization) and #224 (CI/CD efficiency). Start from protected v1; rebase or reconcile the documentation changes against their actual merged heads before integration. Do not overwrite the other PRs' guidance or repeat their work. No new MCP tools, network exposure, runtime dependency, schema behavior change, release publication, or independent documentation framework is assumed. If P0 identifies a genuine API change, separate that proposal from documentation synchronization.

After completion, retain the plan as historical engineering evidence, not required reading for unrelated development.


## Implementation and source acceptance (2026-12-06)

### P0 — investigation and choice

Inspected registration in server.go and the domain-specific registration files,
strict typed registration, SDK-derived object schemas, configureUXSchema and
configureFileWorkflowSchema, the SQLite/loopback two-Actor fixture, release planner
capture and canonical_catalog, source and behavior tests, the current docs and
quality-gate change-scope logic. The existing source discovery is a better
authority than parsing Go struct tags or descriptions: it includes the final SDK
schema composition, output schemas and annotations. The old handwritten catalog
duplicated both counts and tool descriptions; one handwritten Exec signature even
listed the non-existent output_limit field.

The existing exact-commit release capture succeeded twice on the selected v1
source with Go 1.26.10: 37 tools, 37 input and output schemas, 37 annotations,
one private guest-file resource template, no concrete resources, protocol
2025-11-25. Complete snapshots were byte-identical (401,761 bytes in the
pretty-printed evidence) at 9.58 and 9.68 seconds. The existing fixture negotiates
and initializes, bounds HTTP responses and pagination, compares two distinct
Actor captures, and does not invoke mutation handlers. No live Incus socket,
external credentials, or new public endpoint is necessary.

Compared two capture approaches in the development Box: the existing release
detached-worktree capture proves an exact commit, but cannot see uncommitted
development edits without a separate commit. A Go overlay of the same test-only
fixture onto the current working tree produced identical raw discovery, with no
tracked-file injection or Git worktree setup; initial overlay run 9.10 seconds,
warm runs 1.68–1.75 seconds. Choose overlay for docs, retain the release planner's
exact-source capture and canonical fingerprint. No second schema or discovery
implementation, runtime exporter or production dependency.

### P1–P5 — implementation

- P1: reused the authenticated release probe through the Go overlay. Added
  bounded, duplicate-safe JSON parsing, metadata validation, fail-closed
  source-fixture collision and incomplete-output handling. Refactored the
  existing paginator into a testable helper without changing its successful
  output or release planner invocation. Credentials are generated locally by
  the fixture, not taken from a workflow token or production ledger.
- P2: generated a single marked region in MCP_TOOLS.md and exact
  MCP_SCHEMA.json; the current JSON is 399,212 bytes. Preserve all tool metadata,
  nested Schema keys and array order; sort only discovery collections and JSON
  object keys. Omit fixture-specific build/version, timestamps and concrete
  runtime resources; include protocol, tools and static templates (and prompts
  if advertised). Use the SDK read-only hint literally, not as authorization.
- P3: shared existing resource-policy descriptions; bound Exec and Artifact
  descriptions to runtime constants and transfer max/defaults to the state
  constants. Refactored Exec's validation/error descriptions without changing
  existing values or behavior. Keep byte-vs-character, cross-field,
  negotiated and environment-dependent limits in linked runtime contracts,
  not a guessed parallel schema. No API expansion, new schema constraint or
  new runtime capability.
- P4: preserved v1's merged documentation organization and catalog prose,
  linked exact schema from the contract and documentation index, repaired
  stale Exec signature, removed duplicated static resource/Exec numbers, and
  retained practical behavioral and historical semantics. README/AGENTS
  need no new required reading. Installed discovery remains authoritative.
- P5: make mcp-catalog and make mcp-catalog-check share one capture/render
  implementation. Check is read-only and identifies changed output paths.
  Existing quality-gate checks all full source changes and catalog-only
  Markdown edits, while unrelated docs-only PRs keep the lightweight path.
  No separate CI job, full native test per regeneration or automatic push.
  Full gate selection remains conservative; JSON edits are not classified
  as ordinary Markdown-only changes.

### P6 — observed acceptance

- Repeated actual captures and generation/check: identical output and exact
  equality of all 37 discovered tool objects and the resource template.
  Protected release canonical fingerprint before/after:
  `ffaed3ec361b5f4ee42926b1c36fb7554419d196919e8f6abef06081eb42d4e5`;
  compatibility differences empty. No release policy/planner/fingerprint
  algorithm change.
- Seven focused Python tests cover absent optional metadata, nested composition,
  unknown SDK fields, array preservation, counts/descriptions/annotation/schema
  drift, duplicate/malformed capture, missing fixture result, regions and
  non-mutating check. Real shared paginator tests cover empty continuation,
  ordered collection, missing collection, malformed/duplicate identities,
  invalid/repeated/null cursors and 100-page exhaustion.
- A temporary real Exec runtime constant change (256 to 257 KiB) made
  make mcp-catalog-check fail and report both outputs (7.96 seconds after a
  source edit), while both original file digests remained unchanged. Restore
  then check PASS in 1.75 seconds. No experimental limit remains.
- Independent authenticated handshake/inventory, authorization, Exec byte
  validation/redaction/output, native byte bounds and resource policy tests
  passed. Fifteen CI classifier, eight local-hook classifier and five
  documentation audit regression tests passed. Repository format check
  (2032 tracked files), YAML check (35 files), diff whitespace and selected
  doc audit passed, with no findings on the selected current documents.
- Full Go source regressions in internal/control, internal/native and internal/resourcepolicy passed (21.754 s, 3.371 s and 0.003 s). The existing release planner (13 tests) and version-policy (22 tests) regressions passed.
- Source-only verification does not certify installed/native or physical
  behavior. The current installed controllers are not matching this source
  candidate; no upgrade or release was required for this documentation change.
  Existing source/installed separation and normal hosted PR checks remain.
