<div align="left">
  <img align="left" src="docs/assets/boxweave-logo.svg" alt="BoxWeave logo" width="100" />
  <h3>BoxWeave</h3>
  <div>
    <a href="README.md">English</a> ·
    <a href="README.zh-CN.md">简体中文</a>
  </div>
  <br clear="all" />
</div>

**面向 AI Agent 的自托管 Linux 基础设施，通过 MCP 管理。**

给你的 AI Agent 一个专属的 Linux 环境，或者一整套互联的 Linux 环境。从一个 Shell 开始，执行命令、安装软件、处理文件；随着任务复杂度增加，让 Agent 创建更多环境、运行服务、测试变更、保存数据，并在下次使用时继续之前的工作。所有这些都运行在你自己掌控的基础设施上。

BoxWeave 是一个基于 [Incus](https://linuxcontainers.org/incus/) 的开源 [MCP（Model Context Protocol）](https://modelcontextprotocol.io/) Server。连接 ChatGPT、Codex、Claude Code 或你自己的兼容 MCP 客户端，即可管理可长期保留的 Linux 系统容器，我们称它们为 **Box**。通过常规 MCP 工具使用 BoxWeave 时，无需专用 SDK，也不需要在每个 Box 内安装 Agent 或 SSH Server。

**一个 MCP 连接：日常任务只需一个 Box，复杂项目可以使用多个 Box。** AI 客户端负责理解任务和决策，BoxWeave 提供实际执行所需的环境、工具和基础设施管理能力。

[快速开始](#快速开始) · [下载发行版](CURRENT_STABLE_RELEASE.md) · [实际使用场景](#实际使用场景) · [功能介绍](#功能介绍) · [产品介绍](docs/product/PRODUCT.md) · [文档导航](docs/INDEX.md)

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
    A["AI Agent / MCP 客户端<br/>ChatGPT · Codex · Claude Code"]:::actor
    O["宿主机管理员<br/>安装 · 升级 · 凭据"]:::actor
    U["应用客户端<br/>浏览器 · CLI · 服务"]:::actor
    subgraph H["自托管 Linux 宿主机"]
        M["BoxWeave 控制器<br/>认证 · 所有权 · 工具<br/>SQLite · 持久化 Operation"]:::ctrl
        F["Endpoint Forward<br/>TCP · UDP · Unix stream"]:::edge
        X["已封存 Artifact<br/>传输 · 交付"]:::data
        Q["Host Shares<br/>管理员选择的输入"]:::data
        subgraph P["受限 Incus Project"]
            direction LR
            W["工作环境 Box<br/>Shell · 文件 · 构建 · 测试"]:::work
            R["可复用资源<br/>镜像 · 快照 · 备份<br/>独立 Volume"]:::data
            S["服务 Box<br/>Web → API → 数据库"]:::work
        end
        M --> X
        M -->|Incus SDK| P
        M ~~~ Q
        Q -->|只读视图| W
        F -->|Box 内服务| S
    end
    A -->|MCP · Bearer / OAuth| M
    O -->|本地 CLI| M
    U -->|应用流量| F
    style H fill:none,stroke:#879db9,stroke-width:1.5px
    style P fill:none,stroke:#70aa9e,stroke-dasharray:5 4
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

一个经过认证的连接即可管理受限 Incus Project 内的多个 Box。宿主机管理员安装控制器并授权客户端；应用流量和本地管理操作独立于 MCP。下文的[网络示意图](#mcp-管理流量与应用流量相互独立)展示了如何按需连接服务。

### 试着让 Agent 完成一个实际任务

> 找到我已有的开发 Box，如果没有合适的就创建一个。准备 Python 环境，运行一个小测试，报告实际输出和退出码，然后保留这个 Box 供明天继续使用。

客户端可以检查已有环境、在真实 Linux 中完成工作，并返回准确的 Box 与 Operation 身份。下一次直接指定原 Box 继续工作，不必从头开始。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 给 Agent 第一个持久化 Linux 工作环境 | [快速入门](docs/getting-started/QUICK_START.md) |
| 连接 ChatGPT、Codex、Claude Code 或其他 MCP 客户端 | [连接指南](docs/getting-started/CONNECT_MCP.md) |
| 开发软件、预览服务、分析数据或保留成果 | [实用项目工作流](docs/getting-started/PROJECT_RECIPES.md) |
| 确认已安装版本真正支持哪些功能 | [版本兼容性](docs/getting-started/RELEASE_COMPATIBILITY.md) · [已验证的 Stable 发行版](CURRENT_STABLE_RELEASE.md) |
| 在 Box 内再运行一套 BoxWeave | [嵌套 BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md) |

**版本提示：** [当前已发布稳定版](CURRENT_STABLE_RELEASE.md) 使用 `scoped-evolution-v1` 全新安装谱系，采用 Schema 10 / Layout v2 和 Endpoint Forward；v1.11.0 新增由宿主机管理员授权的设备直通。v1.8.0 是该谱系的首个正式发行版。v1.7.0 及以前版本不属于该谱系，即使数据格式编号一致。未来受支持的版本对须独立验证升级和降级。参见[发行版兼容性](docs/getting-started/RELEASE_COMPATIBILITY.md)。

## 为什么选择 BoxWeave？

AI Agent 要真正完成任务，就需要一个能够实际执行操作的环境。简单的任务可能只是运行 Python 脚本，复杂的项目则可能需要多种编译工具、数据库、Web 服务，以及一个用于复现 Bug 的干净环境。用户不应该为了每个工作环境都手动配置一个新的远程 Shell。

BoxWeave 从熟悉的 Linux 命令执行和文件操作入手，进一步让 Agent 自己管理这些环境。不同于一次性命令的执行结果，一个保留的 Box 拥有自己的已安装软件、根文件系统和运行进程；不同于固定连接到单台机器的 Shell MCP，BoxWeave 允许已授权的客户端通过同一个 MCP 接口选择、创建、查看、停止、克隆和连接受管工作环境。

- **持久化工作环境：** 在不同会话之间保留已安装的软件包、源代码和工作目录。停止 Box 后，可以在需要时重新启动并继续使用。
- **按需创建多个环境：** 为开发、测试、应用和数据库分别创建 Box，只为需要通信的环境建立连接。
- **接续中断的任务：** 客户端断开连接后，可以查询原 Operation（操作记录），读取保留的命令输出和退出状态，而不是盲目重复执行。
- **复用已有成果：** 克隆已经准备好的环境，发布可复用的私有镜像，通过 Snapshot（快照）或 Backup（备份）保留根文件系统，也可以挂载独立存储。
- **自托管：** 使用自己管理的兼容 Linux 基础设施，仅授权可信客户端。客户端不会因此获得宿主机的通用 Shell 或 Incus 管理员权限。

### 从一个 Box 开始，按需扩展

| 初始需求 | 可以进一步扩展为 |
| --- | --- |
| 一个通用 Linux Box | 为不同任务、工具或项目分别创建 Box |
| Shell 和文件系统 | 环境生命周期管理、资源配置和可复用镜像 |
| 一个本地应用进程 | 分别运行应用和数据库的 Box，并显式配置连接关系 |
| 一次构建或数据处理任务 | 基于保留环境或克隆环境开展重复实验 |
| 一个工作环境中的文件 | 独立持久化 Volume、快照和可移植 Artifact |

不必一开始就使用所有功能。如果 Agent 只需要一个 Linux 环境，保留一个 Box 即可。当任务需要环境隔离、可重复执行或独立的生命周期时，再使用更多 Box 和基础设施管理工具。

## 功能介绍

Agent 会发现当前可用的 MCP Tools，并结合 Box 内的常规 Linux 软件完成任务。你可以直接用自然语言描述目标，无需为了使用 BoxWeave 而自行开发一套编排程序。

### 主要能力

| 类别 | 典型操作 |
| --- | --- |
| 计算资源 | 选择支持的 Linux 镜像，创建 Box，配置 CPU、内存和根磁盘大小，检查就绪状态，停止或重启 Box。 |
| 工作环境组织 | 设置、筛选不含秘密信息的实例本地键值元数据，跨项目和会话定位合适的 Box。 |
| 命令执行 | 在 Box 内运行命令，按支持情况指定工作目录、环境变量、用户和超时；读取 stdout、stderr 及记录的退出结果。 |
| 文件访问 | 浏览、搜索、读取文件，创建文件和目录；较大的数据可以使用原生传输能力或 Box 内的工具处理。 |
| 环境复用 | 克隆现有环境，创建可重复使用的私有镜像，使用支持的根文件系统备份、导入及重建功能。 |
| 存储 | 挂载独立 Volume（存储卷），使数据独立于 Box 的根文件系统保留。v1.3.0 新增可移植 Volume 备份及未挂载 Volume 的直接文件访问。 |
| Host Shares（Layout v2） | 可信宿主机管理员可向新 Box 的 `/mnt/shares` 发布选定文件或挂载目录，默认只读；匹配版本还可显式发布可写子项。MCP 不接受任意宿主机路径。[使用指南](docs/getting-started/HOST_SHARES.md)。 |
| 网络连接 | 控制 Box 的互联网访问，显式授予单向 Peer 访问。新基线的 Endpoint Forward 可将自有 Box 的 TCP / UDP / Unix 服务映射到获准的宿主机监听端点或私有受管 Unix Socket。[网络指南](docs/design/NETWORK.md#native-forwarding)。 |
| [设备直通](docs/getting-started/DEVICES.md) | 将获准的串口、USB 设备节点、独立块设备或空闲物理网口交给 Linux Box，由 Agent 配置并验证实际访问。 |
| GPU 与嵌套 | 在满足原生环境要求的宿主机和相应版本上，配置支持的共享 GPU、运行嵌套容器，或在 Box 内再安装一套 BoxWeave，并验证实际运行情况。详见 [嵌套 BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md)。 |
| 任务接续 | 通过持久化 Operation ID 查询原操作，检查实际执行结果及有限保留的命令输出，对支持的中断操作进行恢复。 |

完整 API 见 [MCP 工具目录](docs/design/MCP_TOOLS.md) 和 [接口契约](docs/design/MCP_TOOL_CONTRACTS.md)。请以实际安装的 Server 所发现的工具及参数为准；开发分支可能包含尚未正式发布的功能。

## 实际使用场景

以下场景是已授权的 MCP 客户端结合 BoxWeave 的环境管理能力和常规 Linux 工具可以完成的任务，并非 BoxWeave 内置的独立应用或专用产品。

### 1. 用专属 Linux 工作环境替代单机 Shell MCP

如果你的主要需求只是让 AI 拥有一个可以执行 Linux 命令、保存文件的环境，那么从一个 Box 开始即可。将它作为长期使用的通用工作环境，运行脚本、安装软件包、处理文档、使用 CLI 工具和开展日常实验。

> 创建一个名为 personal-workspace 的 Box。安装这个项目需要的 Python 工具，创建工作目录并运行我的脚本。保留环境，明天我还要继续使用。

开始另一个项目时，可以复用原 Box，也可以创建一个独立 Box。两者都由同一个 MCP 连接管理，无需再配置第二个 Shell Server。Agent 可以查看环境、运行命令、访问文件并管理 Box 的生命周期。需要注意，不同 Exec 调用之间不会自动保留上一次 Shell 会话的当前目录或导出的环境变量；应显式指定执行上下文，或使用持久化文件。

**适合：** 希望给 AI 一个独立 Linux 环境，而不是让它直接使用主力电脑或宿主机的 Shell。

**不适合：** 必须直接管理现有宿主机操作系统、宿主机文件或特权设备的任务。BoxWeave 不提供通用宿主机 Shell，也不是交互式终端模拟器。

### 2. 为 ChatGPT、Codex 或 Claude Code 提供远程开发环境

运行在云端的 Agent 可能能够阅读代码，却无法访问你的本地编译器或项目依赖。为它提供一个长期保留的开发 Box，让它通过获准的访问方式克隆 Git 仓库、构建项目、运行测试，并在不同对话之间复用环境。

> 使用我现有的 backend-dev Box，复现失败的测试，进行必要的最小修复，重新运行相关测试并报告实际退出状态。保留工作环境，供下次会话使用。

可以在 Box 中使用 Python、Go、Node.js、Rust 等适用的 Linux 工具链，无需将各项目的依赖安装到控制器所在的宿主机。Git 工作流、Code Review 和任务推理仍由 AI 客户端负责。后续工作只需重新连接并使用同一个 Box。

### 3. 全栈应用的开发、预览与测试

不必把所有依赖都放在同一个终端环境中。当项目需要隔离时，可以让前端、API、数据库和测试程序分别运行在不同的 Box 中，拥有各自的软件版本、资源配置和生命周期。

> 创建 Web Box、API Box 和 Database Box。只建立应用实际需要的 Peer 连接。启动服务，执行集成测试并报告结果。如有必要，仅为 Web 预览创建宿主机 loopback 端口映射。

可选的宿主机端点映射只在获准的宿主机端点提供选定的 Box 服务。优先使用 loopback，并实际验证应用；新基线也可为兼容的宿主机进程分配私有 Unix 流式监听端点。Peer 授权是单向的 Box 对关系，不是按端口防火墙。远程 HTTPS 预览由管理员单独配置代理或访问路径；BoxWeave 不会自动发布网站或申请域名。详见[多 Box 应用预览工作流](docs/getting-started/PROJECT_RECIPES.md#2-preview-a-multi-box-application)。

### 4. 数据分析、报告生成和文件处理

在专用 Linux 环境中安装所需的 Python/R 库，准备源文件并运行数据处理任务。保留中间数据、生成的图表和处理结果，后续任务就可以在同一分析环境中继续进行。

> 将提供的数据集放入 analysis Box，安装所需的库，检查数据质量，生成报告，并通过支持的交付方式导出结果文件。

适用于可以在 Linux 中运行的代码式数据分析、格式转换、报告生成、批处理和可复现的 Notebook 等工作。请根据实际交付目标选择传输方式：将 Artifact 导出到控制器宿主机，不等于自动下载到聊天客户端或桌面客户端。详见 [Artifact 交付指南](docs/getting-started/ARTIFACT_HANDOFF.md)。凭据和敏感数据应在获准的工作流程内使用；计算环境由自己托管，不意味着 AI 客户端完全不会接收到数据。

**使用自己的数据：** 在匹配的 Layout v2 安装上，宿主机管理员可以将经过审查的数据集发布到目标 Box 的[只读 Host Shares](docs/getting-started/HOST_SHARES.md)。Agent 从 `/mnt/shares` 读取，处理结果写入自己的根文件系统或独立 Volume，无需开放通用宿主机文件访问。结果的交付位置需单独选择：已封存 Artifact、保留的 Volume，或获准的客户端交付路径。

### 5. 浏览器自动化与应用测试

在 Box 的实际环境支持时，可以安装合适的 Headless Browser（无头浏览器）和自动化测试框架。为测试单独保留环境和浏览器依赖，避免影响日常开发环境。

> 在 test Box 中使用 Playwright 对我的开发应用运行端到端测试，收集失败测试的截图、日志和报告，保留工作环境以便继续调试。

浏览器自动化由 Box 内安装的软件实现，而非 BoxWeave 原生浏览器 API。客户端可以执行测试程序，并通过已有工具获取产生的文件；BoxWeave 不内置实时桌面、鼠标键盘交互画面或浏览器专用 MCP Tools。

### 6. 可重复的软件构建与回归测试

准备一套已验证的工具链，保留其私有镜像或停止状态的源 Box，再创建独立环境测试新变更。不同任务需要并行运行，或者依赖版本相互冲突时，可以使用多个 Box。

> 将已准备好的 build Box 克隆为干净的测试 Box，构建新版本并运行回归测试，保留原环境，并交付编译产物及其校验值。

BoxWeave 可以补充现有 CI 系统，也可以用于提交变更前的排查和测试。它不是 CI 调度器、软件包仓库或部署流水线。任务编排、测试逻辑和发布决策仍由控制器之外的系统或客户端负责。

### 7. 个人服务与长期自动化工作环境

Box 可以利用自身的 Linux 工具和服务管理器运行常规服务、脚本及定时任务。对于生命周期或数据需求不同的服务，可以分别使用不同的 Box。

> 在专用 Box 中部署我的内部报告生成服务，使用常规服务管理器配置它，验证实际运行情况，并将服务数据保存在独立 Volume 中。

适用于自托管实验室、个人工具服务以及长期项目任务。需要在 Box 内正确配置服务，使其在初始命令退出后继续运行，并在适当时机启动。BoxWeave 本身不是后台任务调度器或网站托管服务，也不提供服务可用性保证。

### 8. 在不替换原环境的情况下验证变更

在测试软件包升级、依赖迁移或应用配置变更之前，可以创建一个临时 Box，或者克隆已经停止的工作环境。保留原环境，并比较变更前后的实际结果。

> 将我已停止的测试环境克隆到一个独立 Box，在其中尝试新版本的依赖，运行相同测试并比较结果，保持原环境不变。

对重要数据，在破坏性操作前应规划并验证独立备份。Box 共享宿主机内核；对于需要更强隔离的恶意或不可信工作负载，应选择符合要求的 VM（虚拟机）或其他隔离方案。

### 使用元数据组织多个工作环境（相应新版）

当已安装版本的工具发现结果包含 `user_metadata` 时，可以为 Box 设置描述性键值，例如 `project=website`、`role=test` 和 `stage=review`。Agent 能找到匹配的工作环境、核对准确的 UUID 并继续任务，而不必重复创建 Box。

> 查找 project=website 且 role=test 的 Box，显示匹配的身份信息并复用正确的环境。测试完成后，将该 Box 的 stage 改为 review。

元数据属于实例本地配置，每个键只有一个值，在 Box 内可见，不是权限控制、秘密存储或任务调度机制。克隆、导入仅使用显式提供的元数据，停止和启动会保留元数据。查询时需要遍历后续游标，包括没有匹配项的页面。详见 [元数据使用指南](docs/getting-started/USE_BOXWEAVE.md#organize-workspaces-with-user-metadata-matching-newer-build)。

### 9. 本地 GPU 工作负载与容器基础设施实验

在控制器的原生环境满足条件时，可以为符合要求的停止状态 Box 配置共享 GPU，并运行实际工作负载，例如兼容的媒体处理任务或支持 GPU 的开发工具。也可以在支持嵌套的 Box 内测试独立容器环境。

> 检查当前可用的 GPU，配置符合要求的测试 Box，并验证目标程序确实使用了选定硬件，而不是回退到软件处理。

GPU 型号、驱动、嵌套环境以及原生权限会影响实际兼容性。GPU 共享不等于独占分配，也不保证 GPU 工作负载之间的隔离。详见 [GPU 使用指南](docs/getting-started/USE_BOXWEAVE.md#use-a-shared-gpu-matching-gpu-capable-build) 和 [嵌套架构](docs/design/NESTING.md)。

更多实际操作请参阅 [BoxWeave 使用指南](docs/getting-started/USE_BOXWEAVE.md)。

### 10. 将真实硬件接入 Box

在家居自动化 Box 内使用 Zigbee 串口适配器，在网络实验 Box 内使用独立物理网口，或用文件支持的独占 loop 设备测试存储软件。Agent 可以配置设备、启动 Box、检查节点并验证实际工作负载。

设备直通按 Incus Project 显式授权。块设备可直接修改宿主机存储，独立物理网口不受受管 eth0 的 Peer 和 Internet 策略约束。使用前请阅读[设备直通与安全实验指南](docs/getting-started/DEVICES.md#first-experiment)。

## 工作原理

### 三个组成部分

| 组成部分 | 职责 |
| --- | --- |
| AI 客户端 | 理解任务、发现工具、选择 Box、决定执行哪些命令并解释结果。 |
| BoxWeave Controller（控制器） | 对客户端进行认证，管理受管环境及其资源，记录持久化 Operation，并验证支持的操作结果。 |
| Linux 宿主机与 Incus | 在你管理的基础设施上提供原生容器运行、存储和网络能力。 |

每个 BoxWeave 控制器只管理其受限 Incus Project 中登记的资源。每个 Box 都是一个 Linux 系统容器，拥有常规的用户空间、文件、软件包管理器和应用程序，而不是完整的 VM。

Agent 通过经过认证的 Streamable HTTP MCP 连接访问控制器。普通 Box 默认可以访问互联网，但 Box 之间的私有访问默认禁止，需要显式授权。受管端点映射可以通过获准的网络监听端点或私有 Unix 流式 Socket 发布 Box 内的服务。

MCP 默认只监听 loopback（本机回环地址），远程访问是可选项。一份管理凭据能够管理**该控制器的所有受管资源**，包括在 Box 内以 root 身份执行命令，而不是仅限于某个指定 Box。只连接你信任的客户端。

技术设计详见 [系统架构](docs/design/ARCHITECTURE.md)、[安全机制](docs/design/SECURITY.md) 和 [网络设计](docs/design/NETWORK.md)。

### MCP 管理流量与应用流量相互独立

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
    A["AI / MCP 客户端"]:::actor -->|已认证 MCP| M["BoxWeave 控制器<br/>管理 Peer 与端点映射"]:::ctrl
    U["应用客户端"]:::actor -->|应用流量| F["宿主机端点<br/>网络监听默认 loopback"]:::edge
    subgraph P["自有 Box · 显式单向 Peer 授权"]
        direction LR
        W["Web Box"]:::work -->|Peer| S["API Box"]:::work
        S -->|Peer| D["数据库 Box"]:::work
    end
    F -->|映射至 Web Box| P
    style P fill:none,stroke:#70aa9e,stroke-dasharray:5 4
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

两条连接路径各有独立的授权和用途。Web Box → API Box → 数据库 Box 的箭头分别表示显式获准的 Peer 方向，并非默认私有连通或按端口 ACL。TCP / UDP / Unix Endpoint Forward 自已发布的 v1.8.0 起提供，请检查已安装 Tools。可以让 Agent 连接私有控制器，而不对外发布应用；也可以对外提供 Box 内的某项服务，而不公开 MCP 端点。对于远程 MCP 客户端，应根据客户端实际运行的位置选择连接方式；对于 Box 内的服务，应单独配置 [应用端口映射](docs/getting-started/USE_BOXWEAVE.md#reach-a-guest-service-from-outside)。这两种情况都不需要向 Agent 提供通用宿主机 Shell。

### 数据与工作环境的生命周期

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
    I["Linux 镜像"]:::data -->|创建| B["持久化 Box<br/>根文件 · 工具 · 应用"]:::work
    H["Host Shares 输入"]:::data -->|只读视图| B
    B -->|克隆| C["新 Box"]:::work
    B -->|快照 / 备份| R["根数据保留"]:::data
    B <-->|挂载 / 卸载| V["独立 Volume"]:::data
    B -->|文件导出| A["已封存 Artifact<br/>大小 · SHA-256"]:::state
    R -->|备份导出| A
    V -->|卸载后备份导出| A
    A -->|经验证的交付| D["宿主机交付 / 其他接收方"]:::edge
    classDef actor fill:#edf3fc,stroke:#9aafd1,color:#243953
    classDef ctrl fill:#17365a,stroke:#6384aa,color:#ffffff,stroke-width:2px
    classDef work fill:#e8f6f2,stroke:#70aa9e,color:#184d45
    classDef data fill:#f0f3f8,stroke:#9bafc7,color:#334b68
    classDef edge fill:#fff1df,stroke:#d4a36c,color:#744717
    classDef state fill:#edf0fa,stroke:#9ca6cc,color:#344161
```

Box 并非一次性命令的运行环境：普通停止和启动会保留根文件。根快照是在本地保留状态的机制；受支持的根备份可以导出为已封存 Artifact。独立 Volume 不会自动包含在根快照、克隆或备份内，删除 Box 不会同时删除独立管理的 Volume。Host Shares（含可写子项）仍属于管理员提供的外部数据。直通设备及其实际数据也不属于 Box 根文件系统；快照、备份或迁移前须解除直通。请根据 [存储与数据指南](docs/getting-started/USE_BOXWEAVE.md#choose-the-right-storage-primitive) 选择需要保留、复制或导出的内容。

### 哪些内容会保留，哪些不会？

| 发生的操作 | 预期结果 |
| --- | --- |
| 客户端断开连接或结束对话 | 保留的 Box 及其文件仍然存在。已受理的持久化 Operation 可以通过原 ID 继续查询。 |
| 停止并重新启动 Box | 普通停止操作会保留根文件系统及已挂载的数据，但不会自动恢复之前的进程和 Shell 会话状态。 |
| 克隆 Box | 新 Box 获得新的受管身份；源数据与网络关系依据相应克隆契约处理，不会任意复制宿主机状态。 |
| 恢复或替换根文件系统数据 | 按选定的恢复或重建契约修改根文件系统。独立 Volume 有自己的生命周期及数据保护要求。 |
| 删除 Box | 在确认删除完成后，其根文件系统环境被移除。独立管理的 Volume 和已导出的 Artifact 仍是单独的资源。 |

保留 Linux 工作环境并不意味着同时保存了客户端的对话历史或推理状态。如果更换 MCP 客户端，需要明确原 Box 的身份，并提供足够的任务上下文，以便新客户端继续工作。同一控制器的已授权客户端都可以查看这些保留的受管资源。

### Agent 如何执行并验证任务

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
    participant U as AI / MCP 客户端
    participant M as BoxWeave
    participant B as Linux Box
    U->>M: 发现工具，选择或创建 Box
    M->>B: 验证就绪状态
    U->>M: 提交命令
    M-->>U: 原始 Operation ID
    M->>B: 在 Box 内执行
    B-->>M: 输出与退出状态
    U->>M: 查询原 Operation 与输出
    M-->>U: 已验证结果或明确的不确定状态
    Note over M,B: 保留工作环境供后续会话使用
    U->>M: 下一次会话：复用原 Box
```

一次任务通常从发现工具和选择工作环境开始。保留原始 Operation ID，查询实际输出和退出状态，再向用户报告结果；如果无法验证，则明确说明不确定状态。后续会话可以复用原 Box，而不是重复创建环境。

## 快速开始

准备一台支持 systemd 的兼容 Linux 宿主机（Ubuntu LTS 是最初的测试基线）。在 Ubuntu 24.04、Ubuntu 26.04、Debian 12 和 Debian 13 上，经你确认主机准备计划后，安装器可以代为安装缺失的 Python 3 和当前 Incus。已发布的 amd64/arm64 二进制文件不需要 Go 编译器；是否符合实际运行条件取决于宿主机环境。

1. **安装** — 按照 [快速入门](docs/getting-started/QUICK_START.md) 操作。如果从一台全新的 Linux 宿主机开始，请先参考 [宿主机准备](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host)。下载匹配的发行版，按安装程序提供的检查和确认流程安装。包含统一安装程序的版本使用同一个 `install.sh` 执行 [向前升级](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline)。
2. **连接** — 参考 [MCP 连接指南](docs/getting-started/CONNECT_MCP.md)，选择本地或私有网络 Bearer 认证，或者远程 HTTPS 与内置 OAuth。指南包含 Cloudflare Quick Tunnel、Named Tunnel、其他连接方式及客户端配置。
3. **创建第一个 Box** — 向已连接的 Agent 提出请求：

> 创建一个名为 hello-box 的 Box，等待它就绪，在其中执行 uname -a，报告命令输出和退出码，并保留这个 Box 供后续使用。

客户端会发现已安装版本所提供的 Tools，你无需记住它们的参数 Schema。

### 需要准备什么？

- 一台由你管理的 Linux 宿主机，例如符合条件的家用服务器、开发机、云端 VM 或支持独立嵌套控制器的 Box。
- systemd、足够的存储和计算资源，以及已经兼容的 Incus，或者一台你允许安装器代为准备的第一批系统主机。
- 对应的 BoxWeave 正式发行版，或者明确经过审查的开发构建。
- 一个支持所选 HTTP 传输方式及认证方式的 MCP 客户端，以及从客户端实际运行位置到控制器的网络连接。

普通本地使用不需要公网 IP、公网域名、Cloudflare 账号，也无需为每个 Box 单独安装 SSH Server，或在控制器宿主机上运行 AI 模型。远程连接有其自身要求。并非所有能运行 Linux 的设备或 VPS 都符合安装条件，请参考 [宿主机准备指南](docs/getting-started/MANUAL_INSTALL.md#1-prepare-the-host)。

### 连接成功后，先试试这几个任务

在导入重要数据或运行服务之前，可以先做几项简单的操作：

1. 让 Agent 查看控制器并列出受管 Box，确认连接的是预期控制器。
2. 创建一个小型、具名的工作环境，等待就绪并执行简单的命令，例如 `uname -a`。
3. 让 Agent 在 Box 内创建一个小型文本文件，再读取它。
4. 确认没有正在执行的任务后停止 Box，然后重新启动，检查文件是否仍然存在。
5. 下一项任务继续使用同一个 Box；只有确实需要第二个独立环境时，再创建新的 Box。

Agent 应报告实际结果，而不是仅仅告知请求已受理。命令失败、连接中断或操作结果不确定时，应检查原始 Operation 记录，而不是直接重新创建环境。

### 选择连接方式

安装后的默认 MCP 端点为 `http://127.0.0.1:18650/mcp`。即使从控制器宿主机本地访问，也必须经过认证。实际部署应以安装环境报告的监听地址为准。

| MCP 客户端所在位置 | 推荐的连接方式 |
| --- | --- |
| 控制器宿主机本地 | [本地 Bearer 连接](docs/getting-started/CONNECT_MCP.md#local-or-private-bearer-connection) |
| 有 SSH 访问权限的笔记本或工作站 | [SSH 本地端口映射](docs/getting-started/CONNECT_MCP.md#ssh-local-port-forwarding-lan-vpn-or-remote-ssh) |
| 同一个获准访问的私有网络 | [私有网络 / VPN](docs/getting-started/CONNECT_MCP.md#private-network--vpn) |
| 云端客户端，临时试用 | [无需账号的 Cloudflare Quick Tunnel](docs/getting-started/CONNECT_MCP.md#remote-https--cloudflare-quick-tunnel) |
| 云端客户端，固定域名 | [Cloudflare Named Tunnel（Dashboard 或 CLI）](docs/getting-started/CONNECT_MCP.md#remote-https--named-cloudflare-tunnel) 或 [HTTPS 反向代理](docs/getting-started/CONNECT_MCP.md#other-https-reverse-proxies) |

如果客户端需要通过浏览器完成 MCP 授权，请先配置 [OAuth 密码和准确的 HTTPS Origin](docs/getting-started/CONNECT_MCP.md#configure-oauth)，再向客户端注册以 `/mcp` 结尾的 URL。连接指南提供具体命令、各客户端配置、验证方法以及常见故障排查。Cloudflare 和 OAuth 都不是本地 Bearer 连接的必选项。

### 常见连接问题

**BoxWeave 运行在家里，云端 AI 客户端可以连接吗？** 可以，前提是客户端支持获准且实际可达的传输方式，并且其账号允许该连接。可以选择远程 HTTPS 或其他受支持的私有连接方式。不要将自己电脑上的 localhost URL 直接填入运行于云端的客户端。

**每个 Box 都需要单独配置 MCP Server 吗？** 不需要。控制器通过同一个 MCP 连接管理其受管 Box，客户端选择对应的 Box 即可。如果需要独立授权的管理边界，应使用符合条件的独立控制器，而不是假定同一控制器的凭据具有按 Box 划分的权限。

**原来使用的 AI 工具还能继续用吗？** 可以。BoxWeave 提供 Linux 执行环境和基础设施管理能力，原有的 Git、搜索、数据库等 MCP 集成可以继续连接在 AI 客户端上。这些集成不会自动安装到每个 Box 内，其凭据也不会自动传给 Box。

### 日常使用建议

- **复用已有工作：** 向客户端提供现有 Box 的身份信息，而不是每次都要求创建新环境。
- **验证实际结果：** 检查 Box 就绪状态、真实命令输出和退出码，而不是只看 Operation 是否受理。
- **保留数据：** 在替换或删除环境之前，确认是否需要备份根文件系统、独立 Volume 或可移植 Artifact。
- **处理不确定操作：** 保留原 Operation ID。先检查原件，后续还要继续时再[解锁](docs/design/UNKNOWN_UNLOCK.md)。解锁只拿掉防护，原件仍是 UNKNOWN，也不会改 Incus。证据足够时才可选结算。经独立验证安全的无关工作可以继续。
- **维护控制器：** 使用[匹配且经过验证的发行版及经审查的维护流程](docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline)，之后刷新客户端的工具发现。Schema 10 / Layout v2 基线要求全新安装，不能从早期谱系升级进入；未来受支持的版本对需要同时验证升级和降级，历史路线不适用于跨基线操作。

有关凭据管理、网络访问、容量、故障恢复及卸载，请参考 [管理员文档导航](docs/INDEX.md#use-boxweave)。

## 嵌套 BoxWeave

一个 Box 可以再承载一套完整的 BoxWeave 控制器。在合适的宿主机上，这是面向用户和开发的独立安装路径：内层有自己的 Incus、凭据和 MCP 端点。已发布的 v1.9.0 实验里，默认路径可以把第一层嵌套控制器装起来。再往下取决于实际的 Incus、AppArmor 和 Project 条件；一次记录在案的实验路径做到了 L5 安装 BoxWeave、L6 只作为容器，但没有做到每一层独立的 AppArmor 隔离。

请先看 [嵌套 BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md)。[设计说明](docs/design/NESTING.md) 解释各层归属和安全边界。[测试结果](docs/verification/NESTED_BOXWEAVE_RESULTS.md) 记录实际验证到的深度，之后还会继续追加。各层独立认证，不提供自动跨层编排。

## BoxWeave 适合你的项目吗？

BoxWeave 面向需要自行掌控 Linux 环境的 Agent 工作流。你可以从一个个人 Shell 工作环境开始，在同一个控制器上逐步扩展为多个工作环境和互联服务。

| 你的需求 | 可以考虑 |
| --- | --- |
| 让 AI 拥有一个可持久化的 Linux 环境 | 使用一个 Box 即可，无需创建大量环境。 |
| 分离不同项目或相互冲突的依赖 | 使用多个独立管理的 Box。 |
| 测试真实的互联服务 | 使用显式 Peer 连接及可选端口映射的 Box。 |
| 自己掌控计算和数据基础设施 | 在符合条件的宿主机上自托管 BoxWeave。 |
| 管理控制器宿主机或现有的其他服务器 | 使用单独授权的宿主机管理接口。 |
| 运行需要独立内核的高风险、不可信多租户工作负载 | 选择适当的 VM 或更强的隔离平台。 |
| 使用托管浏览器、远程桌面或弹性扩缩容的云端 Sandbox 集群 | 选择提供这些特定能力的服务。 |

BoxWeave 不是 AI 模型、宿主机管理 API、虚拟机或集群管理器、网站托管平台，也不是面向不可信多租户的安全服务。容器共享内核，不能假定它具有 VM 级隔离能力。它也不是所有 Shell MCP、Sandbox 或 DevOps 产品的通用替代方案。BoxWeave 的定位是通过 MCP 为兼容的 Agent 提供可持久化、可管理的 Linux 基础设施。

### 信任与资源管理边界

管理员选择宿主机、授权客户端，并决定是否需要建立外部连接。BoxWeave 在受限 Incus Project 内管理已登记的资源，而不是向客户端直接开放原生管理员 Socket。一份管理凭据拥有较大的权限，可以操作该控制器的所有受管资源，而不仅仅是分配给某个客户端的 Box。不要向彼此不信任的用户发放同一控制器的管理凭据，并假定存在按 Box 划分的访问控制。

MCP 是管理通道；应用流量和独立外部服务有各自的访问策略。决定部署方式时，请参考 [安全机制](docs/design/SECURITY.md) 和 [网络设计](docs/design/NETWORK.md)。

### 确认已安装版本

[版本兼容性指南](docs/getting-started/RELEASE_COMPATIBILITY.md) 保留历史功能比较，并说明已发布的 Schema 10 / Layout v2 谱系。[当前稳定版发布记录](CURRENT_STABLE_RELEASE.md) 标明实际已发布版本及经过验证的发行文件。在使用 Endpoint Forward、Host Shares、设备直通、GPU、Volume 可移植备份、Artifact 交付、用户元数据或嵌套 BoxWeave 前，请检查已安装的 host_status、工具发现结果及匹配版本文档。工具数量不变并不代表接口不变。发行版发布也不意味着所有宿主机、客户端、网络及工作负载都已完成兼容性验证。

更多产品范围和能力边界，请参阅 [产品介绍与 FAQ](docs/product/PRODUCT.md)。

## 更多文档与参与贡献

硬件接入请参阅[设备直通指南](docs/getting-started/DEVICES.md)及 [L0 实测记录](docs/verification/DEVICE_PASSTHROUGH_RESULTS.md)。

| 我想要…… | 从这里开始 |
| --- | --- |
| 了解 BoxWeave，判断是否适合自己 | [产品介绍与 FAQ](docs/product/PRODUCT.md) |
| 安装、连接或维护 BoxWeave | [快速入门](docs/getting-started/QUICK_START.md)、[安装指南](docs/getting-started/MANUAL_INSTALL.md)、[MCP 连接指南](docs/getting-started/CONNECT_MCP.md) |
| 使用 Box 开展自己的项目 | [实用项目工作流](docs/getting-started/PROJECT_RECIPES.md)、[使用指南](docs/getting-started/USE_BOXWEAVE.md)、[MCP 工作流示例](docs/getting-started/MCP_WORKFLOWS.md) |
| 在 Box 内再运行 BoxWeave | [嵌套 BoxWeave](docs/getting-started/NESTED_BOXWEAVE.md)、[测试结果](docs/verification/NESTED_BOXWEAVE_RESULTS.md) |
| 了解准确的能力与安全边界 | [MCP 工具目录](docs/design/MCP_TOOLS.md)、[接口契约](docs/design/MCP_TOOL_CONTRACTS.md)、[安全机制](docs/design/SECURITY.md) |
| 查看已发布或已验证的功能 | [稳定版发行信息](CURRENT_STABLE_RELEASE.md)、[当前状态及验证范围](docs/STATUS.md)、[验收说明](docs/verification/ACCEPTANCE.md) |
| 参与 BoxWeave 自身的开发 | [开发者指南](docs/development/README.md)、[内部架构与组件说明](docs/design/ARCHITECTURE.md)、[贡献指南](CONTRIBUTING.md) |

第一次使用 BoxWeave？试试创建第一个 Box，欢迎分享使用体验和遇到的问题。有关 Bug、疑问或使用场景，可以 [创建 Issue](https://github.com/vanishs/boxweave/issues)。无论使用 BoxWeave 还是其他开发环境，都欢迎参与贡献。

如果你使用 AI Agent 评估 BoxWeave，请从 [产品介绍](docs/product/PRODUCT.md) 和 [文档导航](docs/INDEX.md) 开始，而不是从历史实验记录入手。

本文档为简体中文 README；链接指向项目维护的详细文档（目前以英文为主）。两种 README 应同步维护，具体接口、命令和兼容性以匹配版本的技术文档及实际安装结果为准。

## 许可证

BoxWeave 源代码采用 [Apache License 2.0](LICENSE) 开源许可。第三方组件保留各自适用的许可证与声明。
