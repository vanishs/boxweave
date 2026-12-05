# BoxWeave

**Give your AI agent a Linux workspace of its own — or an entire set of connected workspaces.**

BoxWeave is a self-hosted MCP server for creating and managing Linux containers with [Incus](https://linuxcontainers.org/incus/). Connect an MCP-capable AI client to your own server, describe what you want to build, and let it work inside isolated, persistent environments called Boxes.

No guest agent or SSH setup is required. Your AI client can run commands, work with files, build software and retrieve results directly through MCP. You keep control of the host and decide which clients may manage your Boxes.

[Quick start](docs/getting-started/QUICK_START.md) · [Current stable download](CURRENT_STABLE_RELEASE.md) · [What you can do](#what-you-can-do) · [Documentation](docs/INDEX.md) · [Develop BoxWeave](docs/development/README.md)

## Why BoxWeave?

- **Real development environments:** install packages, clone repositories, compile code, run tests and keep the workspace for another session.
- **More than one sandbox:** separate your application, database, build worker and test environment into independently managed Boxes. Connect only the workloads that need to talk.
- **Keep working after a disconnect:** recover the original operation, command output and exit status instead of starting from scratch. Output retention is bounded.
- **Reuse your work:** clone environments, create root filesystem snapshots, publish private images, export backups and attach independent storage volumes.
- **Your own infrastructure:** run on a compatible Linux server you control; the AI client can run elsewhere. No general host shell or Incus administrator credentials are exposed through MCP.

![BoxWeave architecture: AI client, MCP controller, restricted Incus Project and Boxes](docs/assets/boxweave-architecture.svg)

## Get started

You need a Linux amd64 or arm64 host with systemd and a compatible Incus installation. The [host preparation guide](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host) covers starting from a new Linux host as well as reusing Incus. Ubuntu LTS is the tested starting point; actual host capabilities determine eligibility. Use a dedicated or approved host.

1. **Install BoxWeave.** Follow the [quick start](docs/getting-started/QUICK_START.md) to download and verify a release, preview installation and run the guided installer. No local Go compiler is needed.
2. **Connect your AI client.** Follow the [connection guide](docs/getting-started/CONNECT_MCP.md) for local/private access or remote HTTPS (including temporary and named Cloudflare Tunnel) and OAuth.
3. **Try your first Box.** Ask your client to check host status, create a Linux Box, wait for readiness and run a small command.

> Create a Box called hello-box. Wait until it is ready, run uname -a inside it, and show me the command output and exit code. Keep the Box for later.

That is the basic workflow. You do not need to memorize the MCP tool schemas to start; your client discovers them from the installed server.

### Already have a compatible Incus host?

Follow the short [download, verification and installation steps](docs/getting-started/QUICK_START.md), then [connect your MCP client](docs/getting-started/QUICK_START.md#3-connect-a-client). Existing controllers use the [maintenance guide](docs/getting-started/MANUAL_INSTALL.md#existing-installations).

## What you can do

| I want to… | Ask the agent to… |
| --- | --- |
| Develop or test software | Create a Box, clone my repository, install dependencies, run tests and fix failures. |
| Test an integration | Create separate app and database Boxes; allow only the needed app-to-database connection. |
| Reuse an environment | Stop a Box and clone it, or publish a private image and create a new Box from it. |
| Preserve data separately | Create an independent volume and attach it at the required guest path. |
| Inspect a service | Read guest logs, inspect resource metrics and check the original command output. |
| Reach a running application | Create a native TCP/UDP forward on an approved host bind and verify the application from the intended client. |
| Resume interrupted work | Find the original operation and retrieve its status and output without blindly replaying it. |

See the [usage guide](docs/getting-started/USE_BOXWEAVE.md) for practical workflows and the [MCP reference](docs/design/MCP_TOOLS.md) for the public tool catalog.

## How it works

One BoxWeave controller manages only its own Incus Project and registered Boxes. Private Box-to-Box connectivity is denied by default; ordinary newly created Boxes have outbound internet enabled unless explicitly disabled. Directional peer grants and native port forwards are explicit.

An authorized MCP credential provides full management of this controller's owned resources, including guest-root commands. It is not a per-Box permission or a host-admin account. Keep credentials private and authorize only clients you trust. [BoxWeave-on-BoxWeave](docs/design/NESTING.md) lets an authorized Box host its own independent Incus and BoxWeave installation when native capabilities permit.

BoxWeave is not a general-purpose host administration service, Kubernetes replacement, managed website proxy or multi-host orchestrator. Read [product boundaries](docs/decisions/PRODUCT_BOUNDARY.md) for details.

## Release status and documentation

The [current stable record](CURRENT_STABLE_RELEASE.md) identifies the verified distribution and matching release files. Match the installer, binary and documentation to the exact release. See [versioning and client refresh](docs/process/VERSIONING.md) and [status](docs/STATUS.md) for the release policy and evidence limits.

| Start here | For reference |
| --- | --- |
| [Quick start](docs/getting-started/QUICK_START.md) | [MCP tool catalog](docs/design/MCP_TOOLS.md) |
| [Installation and host preparation](docs/getting-started/MANUAL_INSTALL.md) | [Architecture](docs/design/ARCHITECTURE.md) |
| [Connect an MCP client](docs/getting-started/CONNECT_MCP.md) | [Doctor and Recover](docs/process/DOCTOR_RECOVER.md) |
| [Test your installation with Python](docs/verification/MCP_PYTHON_ACCEPTANCE.md) | [Agent coverage testing](docs/verification/MCP_AGENT_ACCEPTANCE.md) |
| [Use BoxWeave for your projects](docs/getting-started/USE_BOXWEAVE.md) | [Develop BoxWeave](docs/development/README.md) |
| [Documentation map](docs/INDEX.md) | [Contributing](CONTRIBUTING.md) |
