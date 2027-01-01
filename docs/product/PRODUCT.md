# BoxWeave — product overview and FAQ

[README](../../README.md) ([简体中文](../../README.zh-CN.md)) · [Practical recipes](../getting-started/PROJECT_RECIPES.md) · [Quick start](../getting-started/QUICK_START.md) · [Use BoxWeave](../getting-started/USE_BOXWEAVE.md) · [Documentation map](../INDEX.md)

## The problem

An AI client can reason about code without necessarily having a suitable execution environment. A short-lived shell is useful for one command but may not retain packages, a database, build artifacts or service state across sessions. Projects with several services also need more than one working directory.

BoxWeave offers a self-hosted infrastructure layer for these tasks. The client selects and combines tools to create real Linux workspaces, execute commands, preserve environments, connect workloads and observe results. The operator supplies the host and decides which clients can access it. BoxWeave does not provide the AI model, choose a user's project or execute an autonomous development plan by itself.

## The mental model

| Concept | What it means in practice |
| --- | --- |
| AI agent / MCP client | The caller that plans work and invokes tools. It can run locally or remotely. |
| Controller | One BoxWeave installation that owns and journals a set of resources in its confined Incus Project. |
| Box | A persistent Linux system container with its own filesystem, processes and configured resources. Think of a small Linux workspace, not a full virtual machine. |
| Image and clone | Ways to reuse a prepared root environment without rebuilding every dependency from scratch. |
| Root snapshot / backup | Root-filesystem preservation and recovery mechanisms, with different portability and restore semantics. |
| Independent volume | Storage with a lifecycle separate from a Box; useful for data that should survive replacement of a root environment. |
| Host Shares (Layout v2) | [Trusted operator publication](../getting-started/HOST_SHARES.md) of selected Host data to a new Box's share; read-only inputs and explicitly delegated writable children on matching releases. Not arbitrary Host access or a persistent guest volume. |
| Device passthrough | [Operator-granted hardware](../getting-started/DEVICES.md), attached to an owned Box through typed configuration on matching builds. |
| Artifact | An independently sealed portable object for supported image, backup or file transfer. |
| Operation | Durable receipt for a requested effect; contains status/evidence and, for guest Exec, bounded retained output. |
| Peer / Endpoint Forward | Explicit directional private connectivity between owned Boxes, or a Host endpoint serving an owned guest service. TCP/UDP/Unix stream combinations are in the published Schema 10 lineage. |

This is a conceptual map. For formal terminology use the [glossary](../GLOSSARY.md); for exact behavior, [MCP contracts](../design/MCP_TOOL_CONTRACTS.md).

## Where it fits

- **Coding and maintenance:** reproduce a failure in a matching Linux environment, install a toolchain, run a test suite, and continue work in the same Box later.
- **Integration and service testing:** run separate application, database and test-client environments, connect only the required pairs and independently verify actual application behavior.
- **Reproducible environments:** build a reference environment, derive independent test Boxes from it, preserve selected root state and keep application data on separate volumes.
- **Remote development:** use a compatible MCP client without giving it a general shell on the controller's physical host. Local and private connections are equally valid.
- **Nested BoxWeave:** run another independent BoxWeave controller inside a supported nested Box, for your own projects or to test a candidate without replacing the outer controller. See [nested BoxWeave](../getting-started/NESTED_BOXWEAVE.md).

See [practical project recipes](../getting-started/PROJECT_RECIPES.md) for prompts, concrete results and cleanup considerations. Start with one retained Box; use a second only when separation of dependencies, data or lifecycles helps. Use [the usage guide](../getting-started/USE_BOXWEAVE.md) for detailed tool and resource choices.

## Capability boundaries

BoxWeave is deliberately smaller than a general infrastructure orchestrator. Its current [public catalog](../design/MCP_TOOLS.md) is the product's callable surface, not a list of everything the agent can do with Linux commands.

| Area | BoxWeave provides | The client or operator provides |
| --- | --- | --- |
| Development | Guest commands, files, transfer and environment lifecycle | Git access, package selection, code changes, build/test logic and task decisions |
| Application services | Linux environments, directional Peer grants and matching native Endpoint Forward | Application setup, service supervision in the guest, external DNS/TLS/proxies where needed |
| Reuse and data | Owned images, root snapshots/backups, clones, import/rebuild, volumes and artifacts; operator-published Host Shares, including explicit writable children on matching Layout v2 | Backup strategy, application-consistent data handling, input authorization, retention choices, off-host storage |
| Hardware-connected workloads | Character and block nodes, USB Unix-node hotplug and physical NICs | Host drivers, exact class/source grants, safe storage ownership, independent network policy, workload verification |
| Workspace organization | Bounded instance-local user metadata and exact owned-Box filtering | Nonsecret project/role/stage conventions, selection of the right UUID and task context |
| Security | Authenticated owned-resource management and native isolation policy | Host hardening, client trust, credential distribution, authorized external access |
| Recovery | Original durable operation status, bounded output and supported reviewed reconciliation | Task-level planning, interpretation of results, decisions about unverified or unsupported recovery |
| Deployment | Reviewed local install, supported forward upgrade, retirement, Doctor/Recover | A compatible host and Incus setup, appropriate capacity and real environment qualification |

This is not a general-purpose host administration API, a VM or cluster manager, an identity platform, a website reverse proxy, a general backup product or an arbitrary native Incus API gateway. See [permanent product boundary](../decisions/PRODUCT_BOUNDARY.md) and [scope](SCOPE.md) for the authoritative exclusions.

## Frequently asked questions

### Can BoxWeave replace my Shell MCP?

If you primarily need a persistent Linux environment for command execution and files, one Box can serve that purpose. It also lets you create additional workspaces without configuring another MCP Server. It is not a general host administration interface or an interactive terminal emulator. Use the [workflow examples](../getting-started/MCP_WORKFLOWS.md) for a first workspace.

### Is BoxWeave the AI agent?

No. ChatGPT, Codex, Claude Code or another compatible client provides the model and agent workflow. MCP (Model Context Protocol) is how that client discovers and calls BoxWeave's tools. A client that only reads repository documentation can learn about BoxWeave without being connected to a controller; it cannot operate an installed controller until it has a supported authorized connection.

### How is a Box different from a terminal, a VM or Docker?

A terminal is a way to run commands in an existing environment. A Box is a managed Linux system container that the client can create, stop, preserve, clone and connect to other Boxes. It shares a host kernel rather than running its own VM kernel. It can run normal Linux userspace software and, with a suitable guest image and environment, an init/service manager.

BoxWeave uses Incus system containers, not Docker's image/runtime API. You do not need to rewrite an application as a Docker image merely to work on it in a Box. Docker-specific workflows, privileged workloads, kernel-dependent features and VM-level isolation are not guaranteed. Use the environment that meets the workload's actual requirements.

### Why not give the agent SSH or unrestricted Incus access?

Those are useful administration interfaces, but can give broad access to the machine or daemon. BoxWeave instead supplies authenticated, typed operations over its registered resources. Native guest Exec still gives a trusted management client powerful access inside its Boxes. This is a different ownership and operation interface, not a claim that shell access or other container tools are inherently unsafe.

### Can I return to a project after closing ChatGPT or another client?

Yes, if the Box and its data are retained. Reconnect to the same authorized controller and inspect the existing Box and original operations. BoxWeave's durable operation journal is independent of the MCP session. An accepted operation can continue independently of the client connection; a running guest service depends on its own lifecycle and supervisor. Operation receipts and output are bounded, and client-side task context is not automatically restored. See [continuity](../design/OPERATIONS.md) and [interrupted work](../getting-started/USE_BOXWEAVE.md#if-work-is-interrupted).

### How can an agent find an existing project workspace?

Published matching builds support optional instance-local user metadata, such
as project, role or stage, and exact conjunctive filtering of owned Boxes.
This helps agents reconnect to useful workspaces and avoid unnecessary
duplicates. It is not permission delegation, a secret store or a memory
service. Use exact UUIDs and verify the actual installed discovery before
relying on the feature. See [usage](../getting-started/USE_BOXWEAVE.md#organize-workspaces-with-user-metadata-matching-newer-build).

### Can I give two agents different Boxes?

Separate independently revocable credentials identify different authorized Actors, but v1 does not provide per-Box roles or per-Tool permissions. Each granted management credential can manage the controller's owned resources. For independently managed environments, use separate suitably isolated controllers and credentials where the environment supports that design; do not assume this creates strong hostile-tenant isolation. See [security](../design/SECURITY.md).

### Does BoxWeave require a public domain, cloud account or SSH?

No. It supports authenticated local MCP on the controller's loopback listener. A compatible remote client needs a reachable connection; the operator can choose private networking, an existing SSH forwarding path, or an authorized HTTPS tunnel/proxy. OAuth and Cloudflare are optional, not required for local Bearer use. The [connection guide](../getting-started/CONNECT_MCP.md) compares the supported routes and shows how to configure and verify them.

### Does an MCP connection also publish my applications?

No. The MCP connection provides the authorized management interface; it is not a network proxy for every application in a Box. Use an explicit directional Peer grant for Box-to-Box access or a native Host-to-guest forward for application traffic. The new baseline supports a managed private Unix stream listener as well as network endpoints; validate the actual installed contract. If an application needs HTTPS, DNS or an external tunnel, configure it separately using the appropriate Host endpoint and access policy. See [connect workloads](../getting-started/USE_BOXWEAVE.md#connect-workloads) and [MCP connection options](../getting-started/CONNECT_MCP.md#choose-how-to-connect).

### Can it run on a machine that already has Incus?

The reviewed fresh installation supports eligible compatible initialized Incus environments while preserving unrelated resources. BoxWeave needs its dedicated confined scope and does not adopt existing unrelated instances. Existing BoxWeave installations use their matching reviewed maintenance path, not fresh installation. See [host preparation and installation](../getting-started/MANUAL_INSTALL.md).

### Can it preserve my work or move it to another controller?

Use the appropriate combination of clones, private images, root snapshots, portable backups and independent volume snapshots or copies. Root backups/snapshots do not include independent attached volumes automatically. A clone or imported Box gets a fresh managed identity and policy. Supported sealed artifacts are portable, subject to the matching import contract; arbitrary foreign backups and configurations are not automatically adopted. See the [storage and archive contracts](../design/MCP_TOOL_CONTRACTS.md#root-snapshots-backups-import-and-independent-artifacts-p4).

### Can I run another BoxWeave inside a Box?

Yes, conditionally. Each nested installation runs its own controller, confined Incus daemon and credentials. Users and developers can use this path. Storage, idmaps, kernel features, network isolation and deeper AppArmor behavior must actually work in the target. See [nested BoxWeave](../getting-started/NESTED_BOXWEAVE.md) and [design limits](../design/NESTING.md). There is no assumed unlimited depth or automatic parent/child controller management.

### Can an agent work with files already on my Host?

On a matching Layout v2 installation, [Host Shares](../getting-started/HOST_SHARES.md)
lets a trusted Host operator publish selected data into the intended Box
generation. Read-only input is the default. Since v1.11.0, the operator
can explicitly publish writable children under the same guest root.
The agent cannot select arbitrary Host paths through MCP. Use guest root
or an independent Volume for outputs unless writing to the selected Host
source is intended; consider [a separate delivery path](../getting-started/ARTIFACT_HANDOFF.md).
Host Shares have no independent Volume lifecycle or backup guarantee.

### Can I use a USB adapter, disk or network port in a Box?

Yes, with the v1.11.0 device tools and matching native support. A trusted
Host operator grants selected sources to the Project; authorized clients
can manage those devices on stopped owned Boxes. A USB VID/PID rule
matches Unix device nodes, not a complete USB controller. Physical NICs
provide an additional network path outside managed eth0 policy. Raw block
devices are operator-reserved and their data is not captured by root
backups. Start with the [device guide](../getting-started/DEVICES.md).

### Which version should I install?

Use the [verified stable release record](../../CURRENT_STABLE_RELEASE.md) and [release compatibility guide](../getting-started/RELEASE_COMPATIBILITY.md) for matching downloads and feature differences, and [current status](../STATUS.md) for source and tested evidence. Published binaries and specific native tests do not certify every physical host, storage driver, architecture or external network. The [quick start](../getting-started/QUICK_START.md) leads from host preparation through an authenticated first Box. Start with a small workload before relying on an installation for important work.

## Evaluate BoxWeave with an agent

An evaluation can start without a live deployment. Read the README, this overview, the relevant [scope](SCOPE.md), [tool catalog](../design/MCP_TOOLS.md) and [release/status](../STATUS.md) as needed. Distinguish current product contracts, installed discovery, historical investigations and untested proposals. Use exact release documentation for an older installed version. Do not infer compatibility or security guarantees from the existence of a tool name.

To operate BoxWeave for your own projects, use the [user guide](../getting-started/USE_BOXWEAVE.md). To change BoxWeave itself, use the [developer guide](../development/README.md). Both share installation and connection instructions; no development harness is required to understand or use the product.
