# BoxWeave — Agent-native infrastructure and MCP ecosystem strategy

> **Living product research, not an implementation roadmap.** Updated 2026-12-08 (Pacific). The owner has reaffirmed that BoxWeave is designed for Agents and MCP is its only remote management interface. The research directions below are candidates for discussion, not feature, milestone, implementation, release or merge approval. The [current product boundary](https://github.com/vanishs/boxweave/blob/v1/docs/decisions/PRODUCT_BOUNDARY.md) remains authoritative.
>
> **Historical continuity:** The complete 2026-11-16/17 original research (including all 19 interface candidates, the 4/8/12-tool options, source links, and native failure evidence) is preserved at [immutable revision `ae197671`](https://github.com/vanishs/boxweave/blob/ae1976715d9e7a10b5c0a15eb4334dca9c0fbcb0/docs/research/MULTI_BOX_PRODUCT_POSITIONING_NOTES_2026-11-16.md). This document replaces its forward-looking recommendations, not its dated evidence.

## 1. Product identity and strategy

**Agent-native infrastructure through MCP.** BoxWeave is a self-hosted control plane for persistent Linux environments, enabling authorized Agents to create, connect, operate and maintain multiple owned Boxes and their bounded relationships.

**Agents orchestrate Boxes; BoxWeave does not orchestrate Agents.** A Box is a managed unit; the environment, resource relationships, ownership and durable operation evidence are the product. The model, Harness, business workflow and decisions remain outside the controller.

- Upward: make standard MCP clients and Agent frameworks work reliably with BoxWeave. MCP is the sole remote management protocol. Host-local CLI remains the operator's installation, maintenance and diagnostic interface.
- Inward: improve infrastructure primitives, machine-readable observations, bounded composition, reliable operations and isolation. New Tools are justified by unmet Agent needs, not interface counts.
- Downward: make Boxes useful as ordinary persistent Linux environments for development, other Agent systems and application services. Prefer existing images, portable recipes and native capabilities over bundling third-party products.
- Outward: allow independently operated governance, workflow and client systems to consume MCP or run in Boxes. External adapters may exist independently; BoxWeave does not need to implement their protocols or become a general sandbox-provider API.

```mermaid
flowchart TB
  agents[Agents / Harnesses / MCP clients]
  governance[Optional external governance / client-side composition]
  mcp[Standard MCP — sole remote management interface]
  core[BoxWeave — owned infrastructure primitives and durable operations]
  boxes[Owned Linux Boxes — development, Agents, services]
  incus[Incus / Linux substrate]
  operator[Authorized local operator]
  agents --> mcp
  agents --> governance --> mcp
  mcp --> core --> boxes --> incus
  operator --> core
  operator --> incus
```

This is a conceptual ecosystem map, not a claim of implemented third-party integration or universal isolation.

## 2. Current baseline and historical changes

The original study used protected `v1` at [`4a45a80c`](https://github.com/vanishs/boxweave/commit/4a45a80c8de2fb36cde851a10e0f9c80f2f9b300), with 16 merged public MCP Tools and incomplete S4 networking. The current [source catalog](https://github.com/vanishs/boxweave/blob/v1/docs/design/MCP_TOOLS.md), read on 2026-12-08 (catalog blob `b56b5fbe8bf04fba5a0abde7c590f13a0b363e64`), lists 37 Tools. Source, release, installed capabilities and native acceptance are separate; inspect actual discovery and build identity for any test.

| Capability | Current source contract | Implication for research |
| --- | --- | --- |
| Lifecycle and guest work | Typed create/update/start/stop/delete, Exec, readiness, bounded file operations | Do not recreate existing primitives |
| Networking | Directional owned peer grants and native TCP/UDP forwards; default-deny private lateral access | Improve understanding and evidence rather than generic ACL administration |
| Observation | `box_get` includes peers, forwards, metrics and other sections; `box_activity_get` includes native-network inventory comparison and issues; `host_status` includes capacity observations | Much of the original topology/preflight proposal can be composed already; evaluate actual gaps |
| Reusable environments | Private images/aliases, clone, root snapshots, backup/import, independent volumes and artifacts | Environment recipes can be built externally with existing Tools |
| Continuity | Original Operation IDs, caller keys, bounded outputs, typed diagnostics and supported recovery | Reuse the journal; do not introduce a competing task engine |
| Client integration | Authenticated Streamable HTTP, embedded OAuth/Bearer, exact schemas, typed resource links, optional portable product Skills | Expand interoperability by verifying clients and existing contracts first |

See [security](https://github.com/vanishs/boxweave/blob/v1/docs/design/SECURITY.md), [operations](https://github.com/vanishs/boxweave/blob/v1/docs/design/OPERATIONS.md), [network](https://github.com/vanishs/boxweave/blob/v1/docs/design/NETWORK.md), [MCP contracts](https://github.com/vanishs/boxweave/blob/v1/docs/design/MCP_TOOL_CONTRACTS.md) and [product Skills](https://github.com/vanishs/boxweave/blob/v1/docs/getting-started/AGENT_SKILLS.md).

Do not infer strong tenant isolation from container boundaries. Current management credentials authorize all owned resources of one controller, including guest-root Exec. Separate Actors provide attribution/revocation, not per-Box RBAC. Separate nested controllers do not inherit authorization. Root-only backups omit independent volumes; clones do not inherit network grants or attached volumes and may copy guest secrets as filesystem data.

## 3. Ecosystem knowledge and what to learn

The following maps products by their relevant layer, not by popularity or a security/maturity ranking. The first four references were inspected through their public READMEs during the December discussion. The remaining comparisons carry forward the November research; recheck current upstream contracts, licenses, versions and actual compatibility before implementation. No integrated deployment or performance comparison is claimed.

| Project | Relevant capability / layer | BoxWeave research direction |
| --- | --- | --- |
| [AIO Sandbox](https://github.com/agent-infra/sandbox) | Docker environment with browser, Shell, files, VS Code, Jupyter and MCP | Run as an optional workload; learn reusable environment delivery and usability, not rebuild browser/IDE |
| [Gentle Shell](https://github.com/Gentleman-Programming/gentle-shell) | Pi-based coding Agent/Harness, proportionate workflows, focused subagents, recovery and review | Evaluate ordinary MCP client integration and portable Skills; BDH can learn from workflow evidence without becoming a Coding Agent |
| [Cordum](https://github.com/cordum-io/cordum) | External action policy, approvals, dispatch and audit; source-available BUSL-1.1 | Assess optional governed MCP access; only mediated actions are covered; no mandatory governance dependency |
| [mcpc](https://github.com/apify/mcpc) | General MCP CLI, sessions, auth, tool search and JSON composition | Independent client acceptance, Shell-capable Agent access, lower context overhead; not a container manager |
| [Daytona](https://www.daytona.io/docs/sandboxes) | Linked sandboxes, environment lifecycle and SDK | Multi-environment relationship UX; do not assume bidirectional links match directional grants |
| [OpenSandbox](https://github.com/opensandbox-group/OpenSandbox) | Sandbox APIs/SDKs and credential governance | Learn environment portability and security separation; no OpenSandbox API emulation in core |
| [Hostel](https://github.com/compforge/hostel) | Lightweight execution beds and OpenSandbox-compatible interface | Study portability tradeoffs, not duplicate its external API |
| [E2B](https://e2b.dev) and [Modal](https://modal.com/docs/guide/sandbox-networking) | SDK-oriented isolated execution and cloud sandbox lifecycle | Improve Agent experience; no cloud fleet platform or competing remote SDK protocol |
| [NVIDIA OpenShell](https://github.com/NVIDIA/OpenShell) and [Agent Substrate](https://github.com/agent-substrate/substrate) | Policy outside workloads, identity, network/credential boundaries | Study enforcement mechanisms and independent runtime compatibility |
| [Docker Sandboxes](https://docs.docker.com/ai/sandboxes/security/isolation/) | Isolated Docker engine within a microVM | Compare nested environment boundaries, not claim equivalent VM isolation |
| [Containarium](https://github.com/FootprintAI/Containarium) | Persistent Incus-based platform with broader tenancy and interfaces | Native lifecycle and operational lessons; preserve smaller product scope |
| [Kubernetes Agent Sandbox](https://github.com/kubernetes-sigs/agent-sandbox) | Declarative sandbox templates, claims, warm pools, reconciliation | Learn external desired-state composition and reuse; no Kubernetes controller in core |
| [AgentBox](https://github.com/leciric/agentbox) and [OpenLegion](https://github.com/openlegion-ai/openlegion) | Agent/workflow orchestration, isolated workspaces or messaging governance | Potential workloads or upstream consumers, not features to reproduce |
| [Pixels](https://github.com/deevus/pixels) and [Sandstorm](https://github.com/deeplethe/sandstorm) | Checkpoints, clones, lifetime and resource efficiency | Reuse native image/clone features; no assumption of automatic expiry or storage-independent speed |
| [Docker Compose](https://docs.docker.com/compose/how-tos/networking/) and [Incus](https://linuxcontainers.org/incus/docs/main/) | Declarative application composition and native infrastructure primitives | Keep workload orchestration in clients/guests; leverage native primitives through bounded MCP |

AIO Sandbox ships a Docker-based environment; this is not equivalent to an independent multi-Box lifecycle control plane. Gentle Shell and mcpc are clients/Harnesses; Cordum is a governance layer. A comparison of feature labels is not evidence of equivalent threat models.

## 4. Disposition of the original four research groups

| Original group | December disposition |
| --- | --- |
| A — topology, verification, preflight | Retain as the strongest core-facing research; reconcile with existing observation Tools |
| B — declarative environment | Move composition, desired-state manifests and plans toward Agent/client-owned recipes; avoid an internal reconciliation/workflow service |
| C — templates, clone, lifetime | Clone/image/snapshot already exist in source; favor portable recipes and environment distribution. Automatic expiration is separate and unapproved |
| D — egress and credentials | Study external governance and trusted enforcement first; do not add policy setters or a vault without a separately approved boundary decision and evidence |

Original Group A candidates are not an implementation checklist:

| Historical candidate | Current question |
| --- | --- |
| `box_topology_get` | Can existing bounded inventory, section reads and relation observations answer multi-Box graph queries consistently enough? |
| `box_peer_verify` | Can an owned directional runtime observation be supplied safely using existing capabilities, or is a new bounded semantic contract necessary? |
| `port_forward_verify` | Can current native device verification be complemented by scoped service reachability evidence without treating local checks as LAN/public proof? |
| `box_change_preview` | Is there a common missing read-only preflight beyond current capacity, dependency, blocker and recovery observations? A preview cannot reserve or authorize a later mutation |

Preserve the original three-plane evidence distinction: **desired/authorized intent**, **native configuration and observation**, **runtime behavior**. Never collapse them into one connected/safe boolean. Timeouts, absent services, IP reuse, incomplete native reads and stale evidence can invalidate an inference. Direction, protocol, address family, identity, coverage and observation time matter.

The historical [S4-B2 fault run](https://github.com/vanishs/boxweave/actions/runs/44034201810) reproduced a real discrepancy between failed ACL configuration and effective packet behavior on Incus 7.6. It is historical failure evidence, not a claim that current v1 has the same bug or a PASS. The original pinned report and verification conditions remain in the immutable November research. Retain this lesson whenever adding topology or verification output.

The previous 4/8/12-Tool budgets are retired as forward planning. Existing interface enhancements and client composition may produce better outcomes with zero new Tools.

## 5. Six research directions

| Direction | Concrete candidate work | Evidence / decision gate |
| --- | --- | --- |
| A. MCP client ecosystem | mcpc, official MCP Inspector, and at least one independent Agent/Harness; discover, authenticate, reconnect, read resources, exercise normal operations and error handling | Version-pinned client matrix and repeatable tests; distinguish protocol errors from product faults |
| B. MCP standards | Review protocol evolution and pinned Go SDK; evaluate Skills, Tasks and Resources, truthful annotations and discovery | Verify actual protocol/SDK/client support first; Skills reuse existing product guidance, Tasks project original Operations rather than adding a second journal, Resources preserve authorization and bounds |
| C. Infrastructure awareness | Owned multi-Box topology, peer/forward verification, change preflight and capacity; reconcile with current observation surface | Demonstrate a real information gap, independent observation semantics, negative cases and bounded cost; prefer extending existing reads |
| D. Work environment ecosystem | AIO Sandbox, Agent runtime, Docker/Compose, development and application recipes; versioned image/clone/artifact delivery | Test on disposable authorized Boxes; record native prerequisites, compatibility, build identity, persistence, readiness and cleanup. Keep bundled services optional |
| E. MCP composability | Compact structured results, bounded batch reads, resource references, client-side operation sequencing, declarative recipes and selective discovery | Measure calls, latency, output/context cost and failure handling on real workflows. Preserve each original receipt/key; no implied atomic batch rollback |
| F. External cooperation | Cordum-style external governance, OpenShell-style runtime policy, third-party Agents as consumers or workloads; use standard MCP | Show useful integration without mandatory dependencies or new remote protocols. Do not infer enforcement from hints or allow direct paths to invalidate a governance claim |

No specific feature in this table is approved by inclusion. Start with the existing MCP contracts and actual client behavior. For standards, consult the [official MCP specification](https://modelcontextprotocol.io/specification/latest), [Go SDK](https://github.com/modelcontextprotocol/go-sdk) and [Inspector](https://github.com/modelcontextprotocol/inspector); do not advertise experimental or unsupported capabilities. See [Agent Operation Continuity](https://github.com/vanishs/boxweave/blob/v1/docs/design/AGENT_OPERATION_CONTINUITY.md) for the existing Task/Operation seam.

External governance is not a substitute for BoxWeave ownership/isolation. Any meaningful security claim must include credential authority, direct access paths and the effects possible through guest-root Exec. Read-only annotations alone are not authorization. If the experiment cannot establish the claimed boundary, record that limitation rather than changing core scope by implication.

## 6. Proposed research sequence (discussion only)

| Stage | Work | Expected result |
| --- | --- | --- |
| P0 | Refresh inventory of existing/open work, exact upstream versions, gaps and representative Agent workflows | Deduplicated evidence-backed research backlog; revise the remaining stages |
| P1 | Third-party MCP client interoperability | Reproducible compatibility evidence; small fixes only where needed |
| P2 | MCP standards study | Supported/unsupported feature matrix and minimal proposals; defer immature extensions |
| P3 | Infrastructure awareness | Concrete topology, verification, preflight and capacity gap assessment |
| P4 | MCP composability | Measured workflow comparison using existing interfaces and minimal extensions |
| P5 | Work environment ecosystem | Optional reproducible recipes and compatibility results |
| P6 | External system cooperation | Narrow integration experiments and explicit authority/enforcement limitations |
| P7 | Consolidate, review and verify | Keep useful outcomes, discard speculative proposals, split approved implementation into focused PRs |

These stages describe a discussion structure, not an active task queue. Reassess benefit, cost, risk and current repository work at each stage; stop or remove a direction when evidence shows little additional value. A successful experiment does not automatically authorize a product feature.

## 7. Boundaries and decision criteria

- No REST, gRPC, provider-specific remote management protocol, or general Incus administrator passthrough. MCP-only is the owner's current product direction; independently operated adapters are not core commitments.
- No bundled Coding Agent, browser, IDE, general workflow scheduler, declarative environment reconciler, enterprise governance platform or multi-host orchestration.
- No generic host shell/files, arbitrary network controls, foreign adoption or new credential/tenant model without a separate product decision. Do not relax ownership, native isolation, credential checks, idempotency or UNKNOWN handling for compatibility.
- Prefer standard protocol features, existing primitives, external composition and optional workload recipes. A new Tool needs a demonstrated Agent-facing gap and a bounded, testable semantic contract.
- Evaluate integration by usable workflows, client compatibility, context/call cost, reliability, maintainability and actual enforcement evidence, not stars or raw Tool count.
- Preserve upstream source/version/date and distinguish documented features, independently verified results, unsupported features and unknowns. Compare security only with explicit threat models.

## 8. Research maintenance

Keep this PR as a Draft discussion record; update conclusions as the project evolves. The historical November revision remains available without copying its entire obsolete planning narrative. PR [#154](https://github.com/vanishs/boxweave/pull/154) remains separate historical architecture context; no socket/daemon split is implied. PR [#156](https://github.com/vanishs/boxweave/pull/156) records the earlier public positioning update.

Implementation proposals, exact tests, acceptance and release decisions belong in separately scoped work after owner discussion. This research refresh changes no runtime, public API, CI configuration or authoritative product contract.
