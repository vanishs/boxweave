# BoxWeave

**Persistent Linux workspaces for AI agents. Your infrastructure, controlled through MCP.**

Give your AI agent somewhere to do real work: install software, edit files, build projects, run services and test changes in Linux environments it can reuse on a server you control.

BoxWeave is a self-hosted [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server built on [Incus](https://linuxcontainers.org/incus/). It exposes tools for managing Linux system containers, called **Boxes**, directly to compatible AI clients such as ChatGPT, Codex and Claude Code. The AI client does the reasoning; BoxWeave provides the environments and infrastructure operations. No guest agent or SSH server is required inside each Box.

[Get started](#get-started) · [Download a release](CURRENT_STABLE_RELEASE.md) · [What you can do](#what-you-can-do) · [Learn more](docs/product/PRODUCT.md) · [Documentation](docs/INDEX.md)

## Why BoxWeave?

A coding agent needs more than code generation: it needs somewhere to reproduce bugs, install dependencies and run real services. BoxWeave gives it persistent environments and infrastructure tools, not just a terminal.

- **Persistent by design.** Keep installed packages, source files and workspaces between sessions. Stop a Box and return to it later.
- **More than one environment.** Create separate development, test, application and database Boxes. Connect only the workloads that need to communicate.
- **Recover interrupted work.** Follow the original operation and retrieve retained command output and exit status after a disconnect instead of blindly repeating changes.
- **Reuse what works.** Clone a prepared environment, publish a reusable private image, preserve root data with snapshots/backups, or attach independent storage.
- **Run it yourself.** Use your own compatible Linux infrastructure and authorize the clients you trust. The client does not receive a general host shell or an Incus administrator account.

![BoxWeave architecture: an AI client controls owned Linux Boxes over authenticated MCP, with explicit private peer connections](docs/assets/boxweave-architecture.svg)

## What you can do

Ask your connected agent in natural language, for example:

> **Develop and test:** Create a development Box, clone my repository, install its dependencies and run the tests. Fix the failures, retest and keep the workspace for tomorrow.

> **Build a connected system:** Create an app Box and a database Box. Allow the app to reach the database privately, run the integration tests and report the actual results.

> **Reproduce a problem:** Clone my stopped test Box, reproduce the bug in the clone, and keep the original unchanged.

| Capability | What it gives your agent |
| --- | --- |
| Linux environments | Create, inspect, start, stop, restart, tune resources and remove owned Boxes; use supported images and optional nesting. |
| Commands and files | Run native guest commands, list/search/read files, create files and transfer data. Use normal Git and guest commands for complex edits. |
| Reusable environments | Clone, publish private images, manage root snapshots, export/import supported backups and rebuild Boxes. |
| Persistent data | Create, attach, grow, copy and snapshot independent volumes; transfer sealed artifacts. |
| Networking | Control Box internet access, grant directional private Box-to-Box access and forward owned TCP/UDP service ports. |
| Observability and continuity | Inspect Box resource usage and logs, track durable operations, retrieve retained outputs and reconcile supported uncertain effects. |

### Example projects to try

| Project | Example request to your agent |
| --- | --- |
| Debug a build | Reuse my development Box, reproduce the failing build, fix the code and rerun the tests. |
| Test a web application | Create separate web, API and database Boxes; configure only the required peer relationships and verify the application from a test client. |
| Preserve a working environment | Stop the workspace, make a separate clone and test an upgrade there; retain the original. |
| Keep data across rebuilds | Put application data on an independent volume, verify a backup, and attach it to the replacement Box when ready. |
| Move a build result | Identify the exact output file, create a sealed Artifact, and use the matching supported transfer or local delivery method. |
| Resume a long task | Reconnect, inspect the original Operation ID, read its actual result and continue from the retained workspace. |
| Test a GPU workload | On a matching GPU-capable host, inspect available cards, configure an owned stopped Box, then verify the actual guest workload. |

Explore [example workflows](docs/getting-started/USE_BOXWEAVE.md) or the [MCP tool catalog](docs/design/MCP_TOOLS.md). Your installed server's discovery determines its actual capabilities.

## How it works

One BoxWeave controller manages registered resources in its restricted Incus Project. Each Box is a Linux system container with a normal userspace, files, package manager and applications, not a full VM.

The agent connects through authenticated Streamable HTTP MCP. Ordinary Boxes have outbound internet by default, while private Box-to-Box access is denied until explicitly granted. Managed port forwarding can make a guest service reachable from an approved client network.

MCP listens on loopback by default; remote access is optional. A management credential can control **all owned resources of its controller**, including guest-root commands, not just one Box. Only connect clients you trust.

For the technical design, see [architecture](docs/design/ARCHITECTURE.md), [security](docs/design/SECURITY.md) and [networking](docs/design/NETWORK.md).

### Connection and application traffic are separate

```mermaid
flowchart LR
    A["AI / MCP client"] -->|"Authenticated MCP"| T["Local HTTP, private forward, or HTTPS"]
    T --> M["BoxWeave controller"]
    M -->|"Managed operations"| B["Owned Linux Boxes"]
    U["Application client"] -->|"Application protocol"| F["Optional host port forward"]
    F --> W["Application in an owned Box"]
    B -.-> W
```

You can run an agent against a private controller without publishing your applications. You can also publish a guest service without publishing the MCP endpoint. For a remote client, choose a transport appropriate to where that client runs; for a guest service, choose a separate [application forward](docs/getting-started/USE_BOXWEAVE.md#reach-a-guest-service-from-outside). Neither requires giving the agent a general-purpose host shell.

### Data and workspace lifecycle

```mermaid
flowchart LR
    I["Supported image"] --> B["Persistent Box"]
    B -->|"Stop / start"| B
    B -->|"Clone"| C["Independent Box"]
    B -->|"Preserve root"| R["Root snapshot / backup"]
    V["Independent volume"] <-->|"Attach / detach"| B
    R -->|"Supported export"| A["Sealed Artifact"]
```

A Box is not a disposable command. Root snapshots and backups differ from independent volume backups; deleting a Box does not delete its independent volume. Use the [storage and data guide](docs/getting-started/USE_BOXWEAVE.md#choose-the-right-storage-primitive) to choose what to retain, copy or export.

## Get started

Use a compatible Linux host with systemd and initialized Incus (Ubuntu LTS is the initial tested baseline). Published amd64/arm64 binaries need no Go compiler; actual native eligibility depends on the host.

1. **Install** — follow the [quick start](docs/getting-started/QUICK_START.md), including [host preparation](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host) if starting from a fresh Linux host. Download the matching release and run its reviewed installer. Releases containing the unified installer use the same `install.sh` for [forward upgrades](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline).
2. **Connect** — follow the [MCP connection guide](docs/getting-started/CONNECT_MCP.md). Use local/private Bearer authentication, or remote HTTPS and embedded OAuth. It covers Cloudflare Quick Tunnel, named tunnels, alternatives and client configuration.
3. **Create your first Box** — ask your connected agent:

> Create a Box called hello-box, wait until it is ready, run uname -a inside it, and report the command output and exit code. Keep the Box for later.

Your client discovers the installed tools; you do not need to memorize their schemas.

### Choose how to connect

The installed default MCP endpoint is `http://127.0.0.1:18650/mcp`. It requires authorization even on the controller host. For an actual deployment, use the listener reported by your installation.

| Client location | Recommended starting point |
| --- | --- |
| On the controller host | [Local Bearer connection](docs/getting-started/CONNECT_MCP.md#local-or-private-bearer-connection) |
| On your laptop or workstation with SSH access | [SSH local port forwarding](docs/getting-started/CONNECT_MCP.md#ssh-local-port-forwarding-lan-vpn-or-remote-ssh) |
| In the same authorized private network | [Private network / VPN](docs/getting-started/CONNECT_MCP.md#private-network--vpn) |
| Cloud client, temporary evaluation | [Account-free Cloudflare Quick Tunnel](docs/getting-started/CONNECT_MCP.md#remote-https--cloudflare-quick-tunnel) |
| Cloud client, stable domain | [Named Cloudflare Tunnel (dashboard or CLI)](docs/getting-started/CONNECT_MCP.md#remote-https--named-cloudflare-tunnel) or [HTTPS reverse proxy](docs/getting-started/CONNECT_MCP.md#other-https-reverse-proxies) |

For a browser-authorized MCP connection, configure the [OAuth password and exact HTTPS origin](docs/getting-started/CONNECT_MCP.md#configure-oauth), then register the URL ending in `/mcp`. The guide includes commands, client-specific setup, verification and common failure diagnoses. Cloudflare and OAuth are optional; they are not required for local Bearer access.

### Everyday operation

- **Reuse work:** give the client the existing Box identity instead of requesting a new one each time.
- **Verify real results:** check guest readiness and actual command output/exit status, not just an accepted Operation receipt.
- **Preserve data:** decide whether root data, independent volumes or portable Artifacts need backup before replacement or deletion.
- **Upgrade:** use the [matching verified release and reviewed forward installer](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline); refresh the client's tool discovery if needed.

For credentials, network access, capacity, recovery and retirement, use the [operator documentation map](docs/INDEX.md#use-boxweave).

## BoxWeave-on-BoxWeave

Where native nesting is supported, a Box can host its own independent Incus and BoxWeave installation. Develop and test a candidate inside a Box without replacing the outer controller. Each layer has separate credentials and resources; there is no automatic cross-layer orchestration. See [nested runtime compatibility](docs/design/NESTING.md) and [develop BoxWeave](docs/development/README.md).

## Is it right for your project?

BoxWeave is for persistent Linux workspaces, development, connected test services and reproducible experiments. It is not an AI model, a host administration API, a VM or cluster manager, a managed website platform or a multi-tenant security service. Containers share a kernel; do not assume VM-grade isolation. Read the [product overview and FAQ](docs/product/PRODUCT.md) for details.

## Learn more and contribute

| I want to… | Start here |
| --- | --- |
| Understand the product and decide whether to try it | [Product overview and FAQ](docs/product/PRODUCT.md) |
| Install, connect or maintain an installation | [Quick start](docs/getting-started/QUICK_START.md), [installation](docs/getting-started/MANUAL_INSTALL.md), [MCP connection](docs/getting-started/CONNECT_MCP.md) |
| Use Boxes for my own projects | [Usage guide and example workflows](docs/getting-started/USE_BOXWEAVE.md) |
| Understand exact capabilities and safety boundaries | [MCP catalog](docs/design/MCP_TOOLS.md), [contracts](docs/design/MCP_TOOL_CONTRACTS.md), [security](docs/design/SECURITY.md) |
| Check what is released or tested | [Stable distribution](CURRENT_STABLE_RELEASE.md), [status and evidence limits](docs/STATUS.md), [acceptance](docs/verification/ACCEPTANCE.md) |
| Develop BoxWeave itself | [Developer guide](docs/development/README.md), [internal architecture and component map](docs/design/ARCHITECTURE.md), [Contributing](CONTRIBUTING.md) |

New to BoxWeave? Try the first Box exercise and tell us what worked or what got in the way. [Open an issue](https://github.com/vanishs/boxweave/issues) for bugs, questions or use cases. Contributions using BoxWeave or other development environments are welcome.

Using an AI agent to evaluate BoxWeave? Start with the [product overview](docs/product/PRODUCT.md) and [documentation map](docs/INDEX.md), not archived experiments.

## License

BoxWeave source code is available under the [Apache License 2.0](LICENSE). Third-party components retain their applicable licenses and notices.
