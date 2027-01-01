<div align="left">
  <img align="left" src="docs/assets/boxweave-logo.svg" alt="BoxWeave logo" width="100" />
  <h3>BoxWeave</h3>
  <div>
    <a href="README.md">English</a> ·
    <a href="README.zh-CN.md">简体中文</a>
  </div>
  <br clear="all" />
</div>

**Self-hosted Linux infrastructure for AI agents, managed through MCP.**

Give your AI agent its own Linux environment — or an entire connected set of them. Start with a single shell for running commands, installing packages and working with files. When the task grows, let the agent create more environments, run services, test changes, preserve data and return to the same workspaces later. Everything runs on infrastructure you control.

BoxWeave is an open-source [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server built on [Incus](https://linuxcontainers.org/incus/). Connect a compatible client such as ChatGPT, Codex, Claude Code or your own MCP application to manage persistent Linux system containers called **Boxes**. No BoxWeave-specific SDK, guest agent or SSH server inside each Box is required for the ordinary MCP tool path.

**One MCP connection. One Box for everyday tasks, or many Boxes for larger projects.** Your AI client decides what to do; BoxWeave gives it the environments, tools and infrastructure operations to do it.

[Get started](#get-started) · [Download a release](CURRENT_STABLE_RELEASE.md) · [Use cases](#real-world-use-cases) · [What you can do](#what-you-can-do) · [Learn more](docs/product/PRODUCT.md) · [Documentation](docs/INDEX.md)

```mermaid
---
config:
  layout: elk
  htmlLabels: false
  fontFamily: Arial, sans-serif
  flowchart:
    nodeSpacing: 22
    rankSpacing: 35
    wrappingWidth: 300
    subGraphTitleMargin:
      top: 8
      bottom: 15
    curve: linear
    diagramPadding: 12
---
flowchart TB
    A["AI Agent / MCP client<br/>ChatGPT · Codex · Claude Code"]:::actor
    O["Host operator<br/>Install · upgrade · credentials"]:::actor
    U["Application client<br/>Browser · CLI · service"]:::actor
    subgraph H["Self-hosted Linux host"]
        M["BoxWeave controller<br/>Auth · ownership · tools<br/>SQLite · durable Operations"]:::ctrl
        F["Endpoint Forward<br/>TCP · UDP · Unix stream"]:::edge
        X["Sealed Artifacts<br/>Transfer · delivery"]:::data
        Q["Host Shares<br/>Operator-selected data"]:::data
        subgraph P["Restricted Incus Project"]
            direction LR
            W["Workspace Boxes<br/>Shell · files · builds · tests"]:::work
            R["Reusable resources<br/>Images · snapshots · backups<br/>Independent volumes"]:::data
            S["Service Boxes<br/>Web → API → Database"]:::work
        end
        M --> X
        M -->|Incus SDK| P
        M ~~~ Q
        Q -->|Read-only view| W
        F -->|Guest service| S
    end
    A -->|MCP · Bearer / OAuth| M
    O -->|Local CLI| M
    U -->|Application traffic| F
    style H fill:none,stroke:#879db9,stroke-width:1.5px
    style P fill:none,stroke:#70aa9e,stroke-dasharray:5 4
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

One authenticated connection can manage multiple owned Boxes in a restricted Incus Project. The host operator installs the controller and authorizes the client; application traffic and local administration remain separate. The [network example](#connection-and-application-traffic-are-separate) below shows how to connect services when needed.

### Try it with a real task

> Find my existing development Box, or create one if none is suitable. Prepare a Python environment, run a small test, report its actual output and exit code, and leave the Box available for tomorrow.

The client can inspect the existing environment, perform the work inside Linux and return the exact Box and Operation identities. Next time, refer to the same Box rather than starting over.

| What you want to do | Start here |
| --- | --- |
| Give an agent its first persistent Linux workspace | [Quick start](docs/getting-started/QUICK_START.md) |
| Connect ChatGPT, Codex, Claude Code or another MCP client | [Connection guide](docs/getting-started/CONNECT_MCP.md) |
| Build software, preview a service, process data or preserve results | [Practical project recipes](docs/getting-started/PROJECT_RECIPES.md) |
| Check what your installed build can actually do | [Release compatibility](docs/getting-started/RELEASE_COMPATIBILITY.md) · [verified Stable distribution](CURRENT_STABLE_RELEASE.md) |
| Run another BoxWeave controller inside a Box | [Nested BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md) |

**Version note:** the [published stable release](CURRENT_STABLE_RELEASE.md) uses the `scoped-evolution-v1` clean-install lineage with Schema 10 / Layout v2, Endpoint Forward and, since v1.11.0, operator-granted device passthrough. v1.8.0 was the first published release of that lineage. v1.7.0 and earlier are outside it, even if their format numbers match. Future supported release pairs must independently qualify upgrades and downgrades. See [release compatibility](docs/getting-started/RELEASE_COMPATIBILITY.md).

## Why BoxWeave?

A useful AI agent needs somewhere to act. Sometimes that means running a Python script. Sometimes it means building a project that needs several compilers, a database, a web service and a clean environment to reproduce a bug. Those tasks should not require the user to manually create a different remote shell for every workspace.

BoxWeave starts with the familiar Linux command and file workflow, then gives the agent the ability to manage the environments themselves. Unlike a one-off command result, a retained Box has its own installed software, root filesystem and processes. Unlike a single fixed shell endpoint, BoxWeave lets an authorized client select, create, inspect, stop, clone and connect owned workspaces through one MCP interface.

- **Persistent by design.** Keep installed packages, source files and workspaces between sessions. Stop a Box and return to it later.
- **More than one environment.** Create separate development, test, application and database Boxes. Connect only the workloads that need to communicate.
- **Recover interrupted work.** Follow the original operation and retrieve retained command output and exit status after a disconnect instead of blindly repeating changes.
- **Reuse what works.** Clone a prepared environment, publish a reusable private image, preserve root data with snapshots/backups, or attach independent storage.
- **Run it yourself.** Use your own compatible Linux infrastructure and authorize the clients you trust. The client does not receive a general host shell or an Incus administrator account.

### Start small, grow when you need to

| Start with | Grow into |
| --- | --- |
| One general-purpose Linux Box | Separate Boxes for unrelated tasks, tools or projects |
| A shell and a filesystem | Managed environment lifecycle, resource settings and reusable images |
| A local application process | An application and database in separate Boxes, with explicit connectivity |
| One build or data-processing job | Repeated experiments from a retained or cloned environment |
| Files in one workspace | Independent persistent volumes, snapshots and portable Artifacts |

You do not have to use every capability. Keep one Box if that is all your agent needs. Additional Boxes and infrastructure tools become useful when a task needs separation, repeatability or independent lifecycles.

## What you can do

The agent discovers available MCP tools and combines them with ordinary Linux software inside the Box. You can describe the desired result in natural language; you do not need to build your own orchestration application just to use the server.

### A closer look at the capabilities

| Area | Typical operations |
| --- | --- |
| Compute | Select a supported Linux image, create a Box, configure CPU, RAM and root disk size, inspect readiness and stop or restart it. |
| Workspace organization | Set and filter nonsecret, instance-local key/value metadata to find the right Box across projects and sessions. |
| Command execution | Run guest commands with a selected working directory, environment, user and timeout where supported; read stdout, stderr and the recorded exit result. |
| File access | Browse, search and read files; create files and directories; use native transfer or guest tools for larger work. |
| Environment reuse | Clone an existing environment, create a private reusable image, or use supported root backup/import and rebuild operations. |
| Storage | Attach independent volumes and preserve their data separately from a Box's root filesystem. v1.3.0 adds portable Volume backups and detached Volume file access. |
| Host Shares (Layout v2) | Trusted Host operators can publish selected files or mounted directories under a new Box's `/mnt/shares` with read-only inputs and explicitly delegated writable children on matching builds; no arbitrary Host path is accepted from MCP. [Guide](docs/getting-started/HOST_SHARES.md). |
| Connectivity | Control guest internet access and grant directional Peer access. On the new baseline, Endpoint Forward maps an owned guest TCP/UDP/Unix service to an approved Host listener or managed private Unix socket. [Network guide](docs/design/NETWORK.md#native-forwarding). |
| [Device passthrough](docs/getting-started/DEVICES.md) | Connect a serial adapter, USB sensor, dedicated block device or spare network port to a Linux Box with operator-approved sources. |
| GPU and nesting | On eligible native hosts and matching builds, configure supported shared GPU devices, run nested containers, or install another BoxWeave controller inside a Box. Verify the actual workload and nesting limits. [Nested BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md). |
| Continuity | Follow durable Operation IDs, inspect actual outcomes and bounded retained command output, and use supported recovery for interrupted effects. |

The [tool catalog](docs/design/MCP_TOOLS.md) and [exact contracts](docs/design/MCP_TOOL_CONTRACTS.md) describe the product API. Your installed server's discovery determines its actual capabilities; the development branch can contain functionality not yet available in the published release.

## Real-world use cases

These are examples of workloads an authorized MCP client can carry out using ordinary Linux tools and BoxWeave's environment management. They are not special built-in applications or separate products.

### 1. Replace a single-machine Shell MCP with a dedicated Linux workspace

If your main requirement is to give an AI client a Linux shell and a place to store files, you can start with just one Box. Keep a general-purpose workspace for scripts, package installation, document processing, CLI utilities and everyday experiments.

> Create a Box called personal-workspace. Install the Python tools I need for this project, create a working directory, and run my script. Keep the environment so I can continue using it tomorrow.

When you start another project, reuse that Box or create a separate one. The same MCP connection can manage both without configuring a second shell server. The agent can inspect the environment, run commands, access files and manage the Box's lifecycle. A local shell session's working directory or exported variables are not automatically preserved between separate Exec calls; use the explicit command context or persistent files.

**When to use it:** You want the AI to have its own Linux environment rather than a shell on your main computer or server.

**When not to use it:** Your task specifically requires administering the existing host OS, its files or its privileged devices. BoxWeave intentionally does not expose a general host shell. It is also not an interactive terminal emulator.

### 2. Remote coding workspace for ChatGPT, Codex or Claude Code

A cloud-connected agent may be able to read code without having access to your local compiler or project dependencies. Give it a retained development Box where it can clone a repository through an approved access method, build it, run tests and keep the environment between conversations.

> Use my existing backend-dev Box. Reproduce the failing test, make the smallest useful fix, rerun the relevant tests, and report the actual exit status. Leave my workspace available for the next session.

You can work with Python, Go, Node.js, Rust or another supported Linux toolchain without making each project's dependencies part of the controller host. Git workflows, code review and the agent's own reasoning remain client responsibilities. Reconnect to the same Box for follow-up work.

### 3. Build, preview and test a full-stack application

Rather than running every dependency in one terminal, put the frontend, API, database and test runner into separate Boxes when that separation is useful. They can have different software versions, resource needs and lifecycles.

> Create a web Box, an API Box and a database Box. Grant only the peer relationships needed by the application. Start the services, run an integration test and report the result. Create a host-loopback forward for the web preview only if needed.

An optional host forward exposes only the selected guest service at an approved Host endpoint. Start with loopback and verify the real application; the new baseline can also allocate a private Unix stream listener for a compatible Host process. Peer grants are directional, not per-port firewalls. For remote HTTPS previews, the operator configures a suitable separate proxy or access path; BoxWeave does not automatically publish websites or provision domains. See [service preview recipes](docs/getting-started/PROJECT_RECIPES.md#2-preview-a-multi-box-application).

### 4. Data analysis, reporting and file processing

Run a Python/R data-processing task in a dedicated Linux environment with the relevant libraries and source files. Preserve intermediate data, generated charts and results so later tasks can build on the same analysis.

> Put the supplied dataset in an analysis Box, install the required libraries, check the data quality, generate the report and export the result files through the supported delivery path.

This works for ordinary code-based analytics, data conversion, report generation, batch processing and reproducible notebooks where the required tools run in Linux. Choose the transfer method for the actual destination: a controller-local Artifact export is not automatically a download to your chat or desktop client. See [Artifact handoff](docs/getting-started/ARTIFACT_HANDOFF.md). Keep credentials and sensitive datasets within the authorized workflow; hosting the execution yourself does not mean the AI client never receives data.

**Bring your own data:** on a matching Layout v2 installation, the Host operator can place a reviewed dataset into the intended Box's [read-only Host Shares](docs/getting-started/HOST_SHARES.md). The Agent can read it at `/mnt/shares` and write derived results to its own root or independent Volume. No general Host filesystem access is needed. Choose the real output destination separately: a sealed Artifact, a retained Volume or an authorized handoff to your client.

### 5. Automated browser and application testing

Install an appropriate headless browser and testing framework inside a Box when the guest environment supports them. Keep a separate test environment and the browser dependencies rather than changing the development workspace.

> Use a test Box to run the Playwright end-to-end tests against my development application. Collect failed-test screenshots, logs and reports, then preserve the workspace for debugging.

Browser automation is implemented by the installed guest software, not by a native BoxWeave browser API. The client can execute the test program and retrieve generated files using existing tools; it does not receive a built-in live desktop, mouse/keyboard stream or browser-specific MCP tools.

### 6. Repeatable software builds and regression testing

Prepare a known working toolchain, keep its private image or stopped source, and create separate environments for testing changes. Use independent Boxes when parallel jobs or incompatible dependencies would otherwise interfere with each other.

> Clone my prepared build Box into a clean test Box. Build the new version, run the regression suite, preserve the original environment and deliver the compiled artifact with its checksum.

This can complement an existing CI system or support investigations before committing changes. BoxWeave is not a CI scheduler, package registry or deployment pipeline. Job orchestration, test logic and release decisions remain outside the controller.

### 7. Personal services and long-lived automation workspaces

A Box can run ordinary Linux services, scripts and scheduled jobs using the guest's own tools and service manager. Use separate environments for services with different lifecycles or data.

> Set up my internal report generator in a dedicated Box, configure it using its normal service manager, verify the service and retain its data on an independent volume.

This is useful for a self-hosted lab, personal utility services and long-running project tasks. The guest service must be configured to survive the initial command and to start when appropriate. BoxWeave is not itself a background job scheduler, website hosting service or guarantee of service availability.

### 8. Experiment with changes without replacing your original workspace

Use a disposable Box or clone a stopped workspace before testing a package upgrade, dependency migration or application configuration change. Retain the original and compare actual outcomes.

> Make a separate clone of my stopped test environment. Try the new dependency version there, run the same test suite, compare results and leave the original unchanged.

For valuable data, plan and verify independent backups before destructive operations. Boxes share the host kernel, so use a VM or another appropriate stronger isolation boundary for hostile or untrusted workloads that require one.

### Organize multiple workspaces with metadata (matching newer build)

When installed discovery advertises `user_metadata`, give Boxes descriptive keys such as `project=website`, `role=test` and `stage=review`. An agent can find a matching environment, check its exact UUID and continue work instead of creating duplicates.

> Find my Boxes with project=website and role=test, show the matching identities, and reuse the correct one. After the tests finish, set stage=review on that Box.

Metadata is instance-local, single-value per key and visible inside the guest. It is not an access-control mechanism, secret store or task scheduler. A clone or import receives only explicitly supplied metadata; stop/start retains it. Follow all list cursors, including empty pages. See [metadata usage](docs/getting-started/USE_BOXWEAVE.md#organize-workspaces-with-user-metadata-matching-newer-build).

### 9. Local GPU workloads and container infrastructure labs

Where the controller's native environment supports it, configure an eligible stopped Box with a shared GPU and test the real workload, such as a compatible media-processing task or a GPU-enabled development tool. Alternatively, use a supported nested Box to test an independent container environment.

> Inspect the available GPU inventory, configure an eligible test Box, and verify that the intended workload actually uses the selected hardware rather than falling back to software.

GPU models, drivers, nested environments and native permissions vary. GPU sharing is not an exclusive reservation or guaranteed GPU isolation. See the [GPU usage guide](docs/getting-started/USE_BOXWEAVE.md#use-a-shared-gpu-matching-gpu-capable-build) and [nesting design](docs/design/NESTING.md).

For more operational detail, see [Use BoxWeave](docs/getting-started/USE_BOXWEAVE.md).

### 10. Connect a Box to real hardware

Give a home automation service a Zigbee adapter at a predictable guest path.
Run a network appliance lab with a dedicated Ethernet port while keeping
the Host management interface separate. Test storage software against a
disposable file-backed loop device. An agent can configure the device,
start the Box and check that the workload actually sees it.

Passthrough is opt-in for the entire Project. Raw storage permits writes
to Host data and a dedicated NIC has its own network path. Start with the
[device guide and first safe experiment](docs/getting-started/DEVICES.md#first-experiment).

## How it works

### The three parts

| Part | Responsibility |
| --- | --- |
| Your AI client | Understands the task, discovers tools, selects Boxes, chooses commands and interprets results. |
| BoxWeave controller | Authenticates the client, manages owned environments and their resources, tracks durable operations and verifies supported effects. |
| Your Linux host and Incus | Supply native container execution, storage and networking on the infrastructure you operate. |

One BoxWeave controller manages registered resources in its restricted Incus Project. Each Box is a Linux system container with a normal userspace, files, package manager and applications, not a full VM.

The agent connects through authenticated Streamable HTTP MCP. Ordinary Boxes have outbound internet by default, while private Box-to-Box access is denied until explicitly granted. Managed endpoint forwarding can publish a guest service to an approved Host network listener or a private, controller-managed Unix stream socket.

MCP listens on loopback by default; remote access is optional. A management credential can control **all owned resources of its controller**, including guest-root commands, not just one Box. Only connect clients you trust.

For the technical design, see [architecture](docs/design/ARCHITECTURE.md), [security](docs/design/SECURITY.md) and [networking](docs/design/NETWORK.md).

### Connection and application traffic are separate

```mermaid
---
config:
  htmlLabels: false
  fontFamily: Arial, sans-serif
  flowchart:
    nodeSpacing: 22
    rankSpacing: 35
    wrappingWidth: 300
    subGraphTitleMargin:
      top: 8
      bottom: 15
    curve: linear
    diagramPadding: 12
---
flowchart TB
    A["AI / MCP client"]:::actor -->|Authenticated MCP| M["BoxWeave controller<br/>Manages Peers and forwards"]:::ctrl
    U["Application client"]:::actor -->|Application traffic| F["Host endpoint<br/>Network binds default to loopback"]:::edge
    subgraph P["Owned Boxes · explicit directional Peer grants"]
        direction LR
        W["Web Box"]:::work -->|Peer| S["API Box"]:::work
        S -->|Peer| D["Database Box"]:::work
    end
    F -->|Forward to Web Box| P
    style P fill:none,stroke:#70aa9e,stroke-dasharray:5 4
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

The two paths have independent authorization and purpose. The Web Box → API Box → Database Box arrows illustrate separate explicitly granted Peer directions, not default private connectivity or a per-port ACL. TCP/UDP/Unix Endpoint Forward is part of published v1.8.0 and later; check your installed tool discovery. You can run an agent against a private controller without publishing your applications. You can also publish a guest service without publishing the MCP endpoint. For a remote client, choose a transport appropriate to where that client runs; for a guest service, choose a separate [application forward](docs/getting-started/USE_BOXWEAVE.md#reach-a-guest-service-from-outside). Neither requires giving the agent a general-purpose host shell.

### Data and workspace lifecycle

```mermaid
---
config:
  htmlLabels: false
  fontFamily: Arial, sans-serif
  flowchart:
    nodeSpacing: 22
    rankSpacing: 35
    wrappingWidth: 300
    subGraphTitleMargin:
      top: 8
      bottom: 15
    curve: linear
    diagramPadding: 12
---
flowchart TB
    I["Linux image"]:::data -->|Create| B["Persistent Box<br/>Root files · tools · apps"]:::work
    H["Host Shares input"]:::data -->|Read-only view| B
    B -->|Clone| C["New Box"]:::work
    B -->|Snapshot / backup| R["Root preservation"]:::data
    B <-->|Attach / detach| V["Independent volume"]:::data
    B -->|File export| A["Sealed Artifact<br/>Size · SHA-256"]:::state
    R -->|Backup export| A
    V -->|Detached backup export| A
    A -->|Verified handoff| D["Host delivery / other recipient"]:::edge
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

A Box is not a disposable command: ordinary stop/start retains its root files. Root snapshots are local preservation points; supported root backups can be exported as sealed Artifacts. Independent volumes are not included automatically in a root snapshot, clone or backup. Deleting a Box does not delete its independently managed volume. Host Shares remain operator-owned data, including writable children. Device nodes and raw device contents are also external to root data; remove passthrough before snapshot, backup or transfer. Use the [storage and data guide](docs/getting-started/USE_BOXWEAVE.md#choose-the-right-storage-primitive) to choose what to retain, copy or export.

### What persists, and what does not?

| When this happens | What to expect |
| --- | --- |
| A client disconnects or a chat ends | A retained Box and its files remain. Accepted durable operations can be tracked later using their original IDs. |
| A Box stops and starts | Its retained root filesystem and attached data survive ordinary stops; its previous process and shell-session state do not automatically resume. |
| A Box is cloned | The new Box receives a new managed identity; source data and network relationships follow the matching clone contract, not arbitrary host state. |
| Root data is restored or replaced | Root filesystem changes follow the selected restore/rebuild contract. Independent volumes have their own lifecycle and protection requirements. |
| A Box is deleted | Its root environment is removed after the verified deletion; independently managed volumes and exported Artifacts are separate resources. |

Persisting the Linux workspace does not persist a client's conversation or reasoning state. If you switch MCP clients, identify the existing Box and give the new client enough task context to continue. The same controller's authorized clients can inspect the retained resources.

### How an agent executes and verifies work

```mermaid
---
config:
  htmlLabels: false
  fontFamily: Arial, sans-serif
  themeVariables:
    actorBkg: "#edf3fc"
    actorBorder: "#9aafd1"
    actorTextColor: "#243953"
    actorLineColor: "#9aafd1"
    noteBkgColor: "#e8f6f2"
    noteBorderColor: "#70aa9e"
    noteTextColor: "#184d45"
  sequence:
    actorMargin: 65
    messageMargin: 24
    mirrorActors: false
    diagramMarginX: 12
    diagramMarginY: 12
---
sequenceDiagram
    participant U as AI / MCP client
    participant M as BoxWeave
    participant B as Linux Box
    U->>M: Discover tools, select or create Box
    M->>B: Verify readiness
    U->>M: Submit command
    M-->>U: Original Operation ID
    M->>B: Execute in guest
    B-->>M: Output and exit status
    U->>M: Read original Operation and output
    M-->>U: Verified result or explicit uncertainty
    Note over M,B: Retain workspace for later sessions
    U->>M: Next session: reuse the same Box
```

A task typically starts with tool discovery and workspace selection. Keep the original Operation ID, inspect actual output and guest exit status, and report the result or explicit uncertainty. A later session can reuse the same Box rather than creating a duplicate environment.

## Get started

Use a compatible Linux host with systemd (Ubuntu LTS is the initial tested baseline). On Ubuntu 24.04, Ubuntu 26.04, Debian 12 and Debian 13 the reviewed installer can prepare missing Python 3 and a current Incus daemon after you approve that host plan. Published amd64/arm64 binaries need no Go compiler; actual native eligibility depends on the host.

1. **Install** — follow the [quick start](docs/getting-started/QUICK_START.md), including [host preparation](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host) if starting from a fresh Linux host. Download the matching release and run its reviewed installer. Releases containing the unified installer use the same `install.sh` for [forward upgrades](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline).
2. **Connect** — follow the [MCP connection guide](docs/getting-started/CONNECT_MCP.md). Use local/private Bearer authentication, or remote HTTPS and embedded OAuth. It covers Cloudflare Quick Tunnel, named tunnels, alternatives and client configuration.
3. **Create your first Box** — ask your connected agent:

> Create a Box called hello-box, wait until it is ready, run uname -a inside it, and report the command output and exit code. Keep the Box for later.

Your client discovers the installed tools; you do not need to memorize their schemas.

### What you need

- A Linux host you administer, such as an eligible home server, development machine, cloud VM or supported independent nested Box.
- systemd, sufficient storage and compute resources, and either an already compatible Incus daemon or a first-wave host that you allow the installer to prepare.
- A matching published BoxWeave release or an explicitly reviewed development build.
- An MCP client that supports the selected HTTP transport and authentication, and a network route from where that client actually runs.

You do not need a dedicated public IP, public DNS name, Cloudflare account, separate guest SSH server or AI model running on the controller host for ordinary local usage. Remote connections have their own requirements. A consumer device or VPS is not automatically eligible simply because it can run Linux; check the [host preparation guide](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host).

### Your first few tasks after connecting

Try a few simple requests before moving important data or creating services:

1. Ask the agent to inspect the controller and list the owned Boxes. Confirm that it is the intended controller.
2. Create a small named workspace, wait for readiness, and execute a harmless command such as `uname -a`.
3. Ask it to create a small text file inside the Box and read it back.
4. Stop the workspace when no work is running, then start it again and verify that the file remains.
5. Reuse the same Box for the next task. Create a second Box only when the work benefits from one.

The agent should report actual results rather than merely saying that the request was accepted. A failed command, interrupted connection or uncertain operation needs inspection of the original receipt, not automatic recreation of the workspace.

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

### Common connection questions

**Can I connect from a cloud AI client while BoxWeave runs at home?** Yes, if the client supports an authorized reachable transport and its account permits the connection. Use the remote HTTPS route or another supported private connector; do not give a cloud client a localhost URL belonging to your laptop.

**Do I need a new MCP server for each Box?** No. The controller exposes the owned Boxes through the same MCP connection. Your client selects the appropriate Box. For independently authorized management boundaries, use separate eligible controllers rather than assuming per-Box credential permissions.

**Can I keep my existing AI tools?** BoxWeave supplies the Linux execution and environment layer. Existing Git, search, database and other MCP integrations can remain connected to the AI client. They are not automatically installed into each guest and their credentials are not automatically passed to Boxes.

### Everyday operation

- **Reuse work:** give the client the existing Box identity instead of requesting a new one each time.
- **Verify real results:** check guest readiness and actual command output/exit status, not just an accepted Operation receipt.
- **Preserve data:** decide whether root data, independent volumes or portable Artifacts need backup before replacement or deletion.
- **Handle uncertain work:** preserve the original Operation ID. Inspect it, then [unlock](docs/design/UNKNOWN_UNLOCK.md) if later work must proceed. Unlock retires protection; the original stays UNKNOWN and Incus is unchanged. Reconcile is optional when independent proof exists. Unrelated work can continue when independently safe.
- **Maintain the controller:** use [matching verified releases and reviewed maintenance](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline), then refresh client discovery. The Schema 10 / Layout v2 baseline requires a clean install, not an upgrade from an earlier lineage. Future supported release pairs must prove both upgrade and downgrade; older historical routes do not apply across the baseline.

For credentials, network access, capacity, recovery and retirement, use the [operator documentation map](docs/INDEX.md#use-boxweave).

## Nested BoxWeave

A Box can host another complete BoxWeave controller. On a suitable host this is a normal independent installation for users and for development: its own Incus, credentials and MCP endpoint. Published v1.9.0 lab evidence installed the first nested controller on the default path. Deeper stacks depend on the actual Incus, AppArmor and Project conditions; one recorded experimental path reached BoxWeave at L5 and a container at L6, without independent AppArmor isolation at each depth.

Start with [nested BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md). The [design notes](docs/design/NESTING.md) explain layer ownership and security limits. [Test results](docs/verification/NESTED_BOXWEAVE_RESULTS.md) record what was actually demonstrated and will be updated as later runs complete. Each layer authenticates independently; there is no automatic cross-layer orchestration.

## Is it right for your project?

BoxWeave is designed for agent-driven work that benefits from Linux environments you control. It starts at the scale of a personal shell, and grows to multiple workspaces and connected services on the same controller.

| Your requirement | Consider |
| --- | --- |
| Give my AI one persistent Linux environment | One Box; no need to create a fleet |
| Separate projects or incompatible dependencies | Several independently managed Boxes |
| Test real services that communicate with one another | Boxes with explicit peer relationships and optional forwards |
| Keep my own compute and data infrastructure | Self-hosted BoxWeave on an eligible host |
| Administer the controller host or an existing unrelated server | A separately authorized host administration interface |
| Run hostile multi-tenant workloads with a separate kernel | An appropriate VM or stronger isolation platform |
| Use a managed web browser/desktop or a hosted elastic sandbox fleet | A service that provides those specific capabilities |

BoxWeave is not an AI model, a host administration API, a VM or cluster manager, a managed website platform or a multi-tenant security service. Containers share a kernel; do not assume VM-grade isolation. It is not a replacement for every shell MCP, sandbox or DevOps product. Its particular role is to give compatible agents persistent, manageable Linux infrastructure over MCP.

### Trust and ownership

The operator chooses the host, authorizes the clients and decides whether any external connections are needed. BoxWeave manages its registered resources within a restricted Incus Project, rather than handing a client the native administrator socket. A management credential is powerful: it can operate the controller's owned resources, not just one assigned Box. Do not give mutually untrusted users credentials to the same controller and assume per-Box access control.

MCP is the control path; application traffic and independent external services have their own access policies. Use the [security reference](docs/design/SECURITY.md) and [network design](docs/design/NETWORK.md) when deciding whether a deployment is appropriate.

### Check the installed version

The [release compatibility guide](docs/getting-started/RELEASE_COMPATIBILITY.md) retains historical feature comparisons and identifies the published Schema 10 / Layout v2 lineage. The [stable release record](CURRENT_STABLE_RELEASE.md) identifies the actual published version and verified assets. Check installed host_status, tool discovery and matching version documentation before relying on Endpoint Forward, Host Shares, device passthrough, GPU, Volume portability, Artifact delivery, user metadata or nested BoxWeave. An unchanged tool count does not imply an unchanged API. A published binary does not certify every host, client, network or workload.

Read the [product overview and FAQ](docs/product/PRODUCT.md) for more about the scope and limits.

## Learn more and contribute

| I want to… | Start here |
| --- | --- |
| Understand the product and decide whether to try it | [Product overview and FAQ](docs/product/PRODUCT.md) |
| Install, connect or maintain an installation | [Quick start](docs/getting-started/QUICK_START.md), [installation](docs/getting-started/MANUAL_INSTALL.md), [MCP connection](docs/getting-started/CONNECT_MCP.md) |
| Use Boxes for my own projects | [Project recipes](docs/getting-started/PROJECT_RECIPES.md), [usage guide](docs/getting-started/USE_BOXWEAVE.md), [concrete MCP workflow examples](docs/getting-started/MCP_WORKFLOWS.md) |
| Connect real devices to a Box | [Device passthrough guide](docs/getting-started/DEVICES.md), [recorded L0 acceptance](docs/verification/DEVICE_PASSTHROUGH_RESULTS.md) |
| Run BoxWeave inside a Box | [Nested BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md), [test results](docs/verification/NESTED_BOXWEAVE_RESULTS.md) |
| Understand exact capabilities and safety boundaries | [MCP catalog](docs/design/MCP_TOOLS.md), [contracts](docs/design/MCP_TOOL_CONTRACTS.md), [security](docs/design/SECURITY.md) |
| Check what is released or tested | [Stable distribution](CURRENT_STABLE_RELEASE.md), [status and evidence limits](docs/STATUS.md), [acceptance](docs/verification/ACCEPTANCE.md) |
| Develop BoxWeave itself | [Developer guide](docs/development/README.md), [internal architecture and component map](docs/design/ARCHITECTURE.md), [Contributing](CONTRIBUTING.md) |

New to BoxWeave? Try the first Box exercise and tell us what worked or what got in the way. [Open an issue](https://github.com/vanishs/boxweave/issues) for bugs, questions or use cases. Contributions using BoxWeave or other development environments are welcome.

Using an AI agent to evaluate BoxWeave? Start with the [product overview](docs/product/PRODUCT.md) and [documentation map](docs/INDEX.md), not archived experiments.

## License

BoxWeave source code is available under the [Apache License 2.0](LICENSE). Third-party components retain their applicable licenses and notices.
