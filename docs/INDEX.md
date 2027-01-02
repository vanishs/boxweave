# BoxWeave documentation

New to BoxWeave? Start with the [README](../README.md) ([简体中文](../README.zh-CN.md)) and [product overview and FAQ](product/PRODUCT.md). For actual work, choose [use BoxWeave](getting-started/USE_BOXWEAVE.md) for your own workloads or [develop BoxWeave](development/README.md) to change this project. Both share [installation](getting-started/MANUAL_INSTALL.md) and [MCP connection](getting-started/CONNECT_MCP.md). Choose a guide based on what you want to do. Historical engineering records are retained separately from current instructions. The table below identifies where shared current facts live; overview pages link to them rather than maintaining independent copies.

| Fact | Reference |
| --- | --- |
| Public tools and inventory | [Catalog](design/MCP_TOOLS.md), [exact JSON schemas](design/MCP_SCHEMA.json); installed discovery for a particular server |
| Runtime metrics, minimal guests and watchdogs | [Runtime health](runtime-health.md) |
| Exact wire behavior, parameters and limits | [MCP contracts](design/MCP_TOOL_CONTRACTS.md) |
| Database schema version and compatible lineage | [State source](../internal/state/store.go), [installation/upgrade](getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) |
| Ownership, network policy and durable effects | [Security](design/SECURITY.md), [network](design/NETWORK.md), [operations](design/OPERATIONS.md) |
| Device passthrough and hardware evidence | [Device guide](getting-started/DEVICES.md), [wire contract](design/MCP_TOOL_CONTRACTS.md#box-devices), [L0 results](verification/DEVICE_PASSTHROUGH_RESULTS.md) |
| Nested BoxWeave / BoxWeave-on-BoxWeave | [User guide](getting-started/NESTED_BOXWEAVE.md), [design](design/NESTING.md), [test results](verification/NESTED_BOXWEAVE_RESULTS.md) |
| Published release and default selector | [Verified release record](../CURRENT_STABLE_RELEASE.md), [selector](../V1_PUBLISHED_RELEASE) |
| Version policy, release procedure and required checks | [Versioning](process/VERSIONING.md), [release operations](process/RELEASE_OPERATIONS.md), [quality gates](process/QUALITY_GATES.md) |

Historical counts and versions in dated plans, tests and reports remain valid evidence of their own revisions.

## Use BoxWeave

| Goal | Guide |
| --- | --- |
| Evaluate capabilities, use cases, fit and limits | [README](../README.md), [product overview and FAQ](product/PRODUCT.md) |
| Install and create a first Box | [Quick start](getting-started/QUICK_START.md) |
| Run BoxWeave inside a Box | [Nested BoxWeave](getting-started/NESTED_BOXWEAVE.md), [design limits](design/NESTING.md), [recorded test results](verification/NESTED_BOXWEAVE_RESULTS.md) |
| Prepare a new host or install a controller | [Detailed installation](getting-started/MANUAL_INSTALL.md) |
| Connect a local or remote MCP client | [Connection options and diagram](getting-started/CONNECT_MCP.md#choose-how-to-connect) |
| Configure Cloudflare Quick or named Tunnel | [Account-free tunnel](getting-started/CONNECT_MCP.md#remote-https--cloudflare-quick-tunnel), [dashboard and CLI named tunnel](getting-started/CONNECT_MCP.md#remote-https--named-cloudflare-tunnel) |
| Connect by SSH, VPN or HTTPS reverse proxy | [SSH forwarding](getting-started/CONNECT_MCP.md#ssh-local-port-forwarding-lan-vpn-or-remote-ssh), [private networking](getting-started/CONNECT_MCP.md#private-network--vpn), [HTTPS proxy](getting-started/CONNECT_MCP.md#other-https-reverse-proxies) |
| Set or change OAuth password/origin, configure and check a client | [OAuth](getting-started/CONNECT_MCP.md#configure-oauth), [client registration](getting-started/CONNECT_MCP.md#register-the-client), [verify and troubleshoot](getting-started/CONNECT_MCP.md#verify-the-connection) |
| First Box, build/test, persistent storage, network and interrupted work | [Practical project recipes](getting-started/PROJECT_RECIPES.md), [usage guide](getting-started/USE_BOXWEAVE.md), [optional product Skills](getting-started/AGENT_SKILLS.md) |
| Connect serial, USB Unix nodes, raw storage or a dedicated network port | [Device passthrough](getting-started/DEVICES.md) |
| Publish trusted Host data to a Box (Layout v2) | [Host Shares](getting-started/HOST_SHARES.md) |
| Upgrade or retire a controller | [Existing installations](getting-started/MANUAL_INSTALL.md#existing-installations) |
| Diagnose or recover interrupted work | [Doctor/Recover](process/DOCTOR_RECOVER.md), [UNKNOWN recovery](process/UNKNOWN_MANUAL_RECOVERY.md), [UNKNOWN and unlock](design/UNKNOWN_UNLOCK.md), [optional diagnostic Skill](getting-started/AGENT_SKILLS.md) |
| Follow concrete tool sequences for Box, Exec, files, Volume and Artifact workflows | [MCP workflow examples](getting-started/MCP_WORKFLOWS.md) |
| Compare release capabilities and identify the new clean-install baseline | [Release compatibility](getting-started/RELEASE_COMPATIBILITY.md) |
| Check release availability or version changes | [Current stable distribution](../CURRENT_STABLE_RELEASE.md), [Status](STATUS.md), [Releases](https://github.com/vanishs/boxweave/releases), [versioning and client refresh](process/VERSIONING.md) |
| Test an installed controller | [Python acceptance](verification/MCP_PYTHON_ACCEPTANCE.md), [Agent acceptance](verification/MCP_AGENT_ACCEPTANCE.md) |
| Check nested BoxWeave depth and isolation evidence | [Nested test results](verification/NESTED_BOXWEAVE_RESULTS.md) |
| Understand terminology | [Glossary](GLOSSARY.md) |

## Develop and verify

Choose the row matching the requested change. Start from the relevant source or original failure; open references only for the affected behavior. Paths are starting points, not an exhaustive implementation map.

| Task | Source / entry point | Relevant reference |
| --- | --- | --- |
| Ordinary code change | [Develop BoxWeave](development/README.md), affected package/tests | [Workflow](development/AGENT_WORKFLOW.md), [lab tools](development/LAB_TOOLS.md), [quality gates](process/QUALITY_GATES.md) |
| MCP tool, schema or client behavior | [Control](../internal/control), installed tools/list | [Catalog](design/MCP_TOOLS.md), [exact JSON](design/MCP_SCHEMA.json), [contracts](design/MCP_TOOL_CONTRACTS.md), [binding](design/MCP_BINDING.md), [optional MCP development skill](../.agents/skills/boxweave-mcp-development/SKILL.md) |
| Original Operation, UNKNOWN or retry | [State](../internal/state), [recovery](../internal/recovery) | [Operations](design/OPERATIONS.md), [UNKNOWN recovery](process/UNKNOWN_MANUAL_RECOVERY.md), [UNKNOWN and unlock](design/UNKNOWN_UNLOCK.md) |
| Device configuration, grant and activation behavior | [Native device adapter](../internal/native/device.go), [power path](../internal/native/device_power.go) | [Device contract](design/MCP_TOOL_CONTRACTS.md#box-devices), [L0 acceptance](verification/DEVICE_PASSTHROUGH_RESULTS.md) |
| Native Box, file, network or nested behavior | [Native adapter](../internal/native), affected tests | [Contracts](design/MCP_TOOL_CONTRACTS.md), [network](design/NETWORK.md), [BoxWeave-on-BoxWeave](design/NESTING.md), [nested test results](verification/NESTED_BOXWEAVE_RESULTS.md) as applicable |
| Install, upgrade, Doctor/Recover | [Installer guide](../internal/install/AGENTS.md), [diagnostics](../internal/diagnostic) | [Installation](getting-started/MANUAL_INSTALL.md), [Doctor/Recover](process/DOCTOR_RECOVER.md) |
| Database schema or persisted data evolution | [State](../internal/state), [forward upgrade](../internal/install) | [Executable paired migration example](../tests/schema_evolution/README.md), [E3a schema evolution](development/SCHEMA_EVOLUTION_PLAN.md), [versioning](process/VERSIONING.md#upgrade-compatibility-is-separate) |
| CI failure or test design | Original failing job/log, [Makefile](../Makefile), [scripts](../scripts) | [Quality gates](process/QUALITY_GATES.md), [acceptance](verification/ACCEPTANCE.md) |
| CI efficiency or scheduling | Exact original run/attempt and [developer tools](development/CI_DEVELOPER_TOOLS.md) | [Optional CI optimization skill](../.agents/skills/boxweave-ci-optimization/SKILL.md) |
| Explicit DuoDiscover round | Reviewed [objective families](../.agents/skills/boxweave-duodiscover/references/families.json) and current SHA | [Optional DuoDiscover skill](../.agents/skills/boxweave-duodiscover/SKILL.md) |
| Installed MCP coverage | [Scenario reference](../tests/mcp/README.md) | [Agent guide](verification/MCP_AGENT_ACCEPTANCE.md), [Python guide](verification/MCP_PYTHON_ACCEPTANCE.md) |
| Release or version preparation | [Workflow files](../.github/workflows), actual release record | [Versioning](process/VERSIONING.md), [release operations](process/RELEASE_OPERATIONS.md), [closeout](process/RELEASE_CLOSEOUT.md) |
| Resume interrupted work | Git/PR, original Operation IDs and actual results | [Optional resume skill](../.agents/skills/boxweave-task-resume/SKILL.md) |
| Documentation change | Affected document and canonical fact source above | [Optional documentation audit](../dev/README.md#documentation-audit) |
| Find a tool or skill | [Toolbox](../dev/README.md), [asset registry](../dev/INDEX.md) | Use only a relevant asset |
| Historical investigation | [Archive](history/README.md) | Exact original revision and evidence |

## API and design reference

| Topic | Reference |
| --- | --- |
| MCP | [Tool catalog](design/MCP_TOOLS.md), [contracts](design/MCP_TOOL_CONTRACTS.md), [binding](design/MCP_BINDING.md) |
| Product boundary | [Scope](product/SCOPE.md), [requirements](product/REQUIREMENTS.md), [boundary](decisions/PRODUCT_BOUNDARY.md), [defaults](decisions/DEFAULTS.md), [operational policies](decisions/P0_OPERATIONAL_POLICIES.md) |
| Runtime | [Architecture](design/ARCHITECTURE.md), [Incus integration](design/INCUS_INTEGRATION.md), [technology](design/TECH_STACK.md), [guest management](design/GUEST_MANAGEMENT.md), [security](design/SECURITY.md), [nesting](design/NESTING.md) |
| Network | [Network design](design/NETWORK.md) |
| Durable work | [Operations](design/OPERATIONS.md), [UNKNOWN and unlock](design/UNKNOWN_UNLOCK.md), [tracking](design/TRACKING_CONTEXT.md), [continuity](design/AGENT_OPERATION_CONTINUITY.md), [development loop](product/DEVELOPMENT_LOOP.md) |
| Maintenance | [Dependency lifecycle](process/DEPENDENCY_LIFECYCLE.md) |


This is a navigation map, not a required reading sequence. Current source, the installed tool schemas and matching release contracts determine behavior. Dated reports describe their original evidence; publication and native acceptance are separate.
