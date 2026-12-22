---
cursor:
  subagentId: "bc-b5381ae4-d2e7-55d1-8594-31db664efaaa"
---

# #333 对照当前 R3 补救

评价对象：GitHub PR [#333](https://github.com/vanishs/boxweave/pull/333)（草稿，不合并）。对照 [#332](https://github.com/vanishs/boxweave/pull/332) 头 `e34de630`（含 `a5c73864`、`1d0366ce`）、计划钉 `d83670ba` 的 `docs/development/PR304_BOUNDARY_EXPERIMENT.md`，以及 #304 评论 `7829138142`、`7829940685`、`7830260712`、`7830983904`、`7831443629`。只读，未改代码、未合并、未在 GitHub 留言。

## 结论

对正在做的 R3 补救，#333 是冲突方向，不是重复补丁。它的设计意图（全新安装、单一已审核出口、静态保护前缀、严格回读、未知态保留）和 R3-2 以后的目标同向，可以作为之后的候选，但现在不要并进 #332，也不要拿它替换 R3-1。保持独立草稿，等包等价和共享出口实流量之后再挑。

## #333 实际做了什么

- 草稿，基线 `v1` @ `7d149da4`，分支 `codex/lan-boundary-v1`，头 `0f88a26d`。四次提交，37 个文件，+2490/−52。正文写明独立于 #304 和 #332，不导入实验堆叠，且**已经改变运行行为**。
- `485e346c` 写计划 `docs/development/LAN_BOUNDARY_IMPLEMENTATION.md`。`0f76a670` 加入编译器、fence 优先的 inet 表和严格内核回读。`822e52ad` 把边界接到创建、删除、离线审计、Root 转换、阶段恢复、启动和退役。`0f88a26d` 改安装说明、网络与安全文档、MCP 的 internet 描述。
- 安装新增 `--lan-uplink` / `--lan-protected`。只要一个非桥出口；保护前缀是静态列表，空值只允许在“已确认该出口上没有受保护目标”时使用。历史升级若没有 `lan-boundary.json`，或在升级时再改出口，直接拒绝。
- `internal/lanpolicy/policy.go` 与 #332 所在堆叠上的编译器正文几乎相同（注释把 Foreign 从“全部外部前缀”改成“已审核的保护前缀”）。调用方不同：#333 的 `nativeLANBoundary.acl` 先走 v1 的 `nativeScopedACLWithDeniedPeers`，再**替换前两条 egress reject**。Host 只放网关地址，Foreign 只放 `--lan-protected`。v1 原拒绝集在 `nativeACLBlockedIPv4` / `nativeACLBlockedIPv6`，含 `10/8`、`172.16/12`、`192.168/16`、`100.64/10`、ULA `fc00::/7`、`198.18/15` 等。换掉之后，`internet=true` 的网卡默认放行会让**未列入保护表的普通局域网**可达；`internet=false` 仍靠网卡默认拒绝。
- 运行时写入：安装与 `NativeScopedGuardBoot` 做 boot fence；生命周期服务 `activate` 用 handle 删掉 fence 表再装完整 guard，并给桥和出口写固定接口组 31415 / 31416。退役按 handle 删除 inet 表并清标记。阶段恢复在缺 `lan_activation` 时会 `bootstrap` + `activate`。Doctor 在边界未验证时直接返回 `LAN_BOUNDARY_UNVERIFIED`。
- 回读对照的是编译器自己导出的期望 JSON（链、hook、接口、前缀），不是只看表名。同名表 handle 歧义会拒绝；审查时要求目标表尚不存在。`scripts/lan_boundary_namespace.py` 在专用 netns 里做正对照、丢包计数（和必须大于 0）以及同名替换。脚本自己写明这不是已安装验收。计划里的安装矩阵全部仍是未勾选，并引用 #332 @ `e34de630` 的包等价未完成，以及 `1e21f6a1` 留下的停止隔离实例，要求当作回归夹具，不跨二进制复用 PASS。

## 当前 R3 补救在做什么

#332 是草稿，基线是文档分支 `cursor/pr304-r3-docs-base-660a` @ `d83670ba`，头 `cursor/pr304-r3-boundary-660a` @ `e34de630`（19 次提交，+4047/−35）。`a5c73864` 与 `1d0366ce` 都在这个头里。

计划与 Ka `7829138142` 的顺序是：先 R3-1，**数据包规则不变**，把 scoped Ready 里“只为了 Own 却扫描全部 Project / 网络 / 实例”换成精确的自有边界观察；再逐项试 Host/Foreign 清单能不能减；未实测保持 OPEN。#332 的代码就是这一步：`nativeLANLifecycleReadyScopedAt` 改为调用 `nativeLANOwnedBoundaryObserve`，注释写明密封的 Foreign/Host 目录仍是权威，包规则不动。`TestGatewayOnlyHostNarrowsReject` 只证明“Host 只留网关会少一条拒绝”，并写明这**不能**当成系统可达，原保护保留。任务索引把 R3-1 标成 PARTIAL：peer-planning 与 lifecycle-matrix 为 PASS，packet-equiv 为 OPEN，R3-2 及以后为 OPEN。

Ka 后续四条收的是验收工具，不是改架构：

| 评论 | 证明条 | #332 头上的落地 |
| --- | --- | --- |
| `7829940685` | 空日志、缺字段、只有 grant、无关并发不得 PASS；planning 不能外推整次操作 | ready observe 按操作 ID 绑阶段；缺键不是 0 |
| `7830260712` | 两服务都没有 Ready 行不得输出生命周期 PASS；先逐行校验再汇总；Stop/Delete 拆开 | lifecycle observe 在 `1d0366ce` 之后重测为 PASS，整关 R3-1 仍不是全通过 |
| `7830983904` | UNKNOWN、无关错误不得算拒绝通过；空端口集不得比较；`volatile.<dev>.host_name` | 外来端口 Create `1e21f6a1` 记产品故障，不重装换绿灯 |
| `7831443629` | nft 表名 ≠ 隔离；Start 成功 ≠ 泄漏；`VERIFY_CREATE_ROOT_CALL_UNVERIFIED` 无 Root journal 不得映成 FAILED；不明结果保持 UNKNOWN，不重放、不丢弃 | `kernel_guard_tables_present` 只记录；`isolation_pass` 恒为 false；`classify_create_root_unknown` 保留 UNKNOWN，即使日后有桥端口证据也只标 `PENDING_SETTLEMENT_SEMANTICS`，不自动收敛 |

## 重叠与分歧

重叠（意图，不是同一份补丁）：

- 都遵守全新安装基线，不做历史转换。#333 的升级路径会拒绝没有 LAN 记录的旧安装。
- 都保留同桥 Peer Guard、方向性授权、隔离优先；inet 钩子不能代替桥上的二层守卫。
- 都承认同一出口上可以同时有普通设备和受保护负载，不能只凭出口接口分类。#333 用静态保护前缀表达这一点，和 R3-2 的共享出口行同题。
- 都拒绝“表名即隔离”：#333 计划写空表或错误 scope 即使表名相符也要拒绝；#332 把表名从 PASS 里拿掉。
- #333 计划写明调度不明时保留 UNKNOWN，不重放、不自动丢弃，并把 `1e21f6a1` 当作夹具。这和 `7831443629` 一致，但是写在计划里，不是 #332 那套结算分类器。

分歧（所以不能现在吸收）：

1. **阶段不同。** R3 当前补救是观察替换加证明条，包规则冻结。#333 已经把缩小后的拒绝集接到 Create/Delete/恢复/安装/启动/退役。这正是 R3-2 还标着 OPEN、并且 H1 单测禁止出货的那一步。
2. **基线不同。** #333 从 v1 `7d149da` 重做一套 `network_lan_*.go`，不包含 #332 的 `network_lan_owned_boundary.go`，也没有 `pr304_r3_*` 采集脚本。堆叠上的全局扫描替换它没做；v1 上本来就没有那次扫描。计划 P2 仍写着“改编 #332 的自有观察”，代码里的 `nativeLANPorts` 只是在已有实例列表上对一下桥端口。
3. **证明物不同。** #333 的 PASS 字符串来自 netns 夹具，不绑定两个服务的 original_id，不能回答空 Ready、部分行、重复阶段、Start 成功是否等于隔离。它不包含 `VERIFY_CREATE_ROOT_CALL_UNVERIFIED` 这条路径（该结算在实验堆叠上），所以既没有错误地映成 FAILED，也没有把 #332 的保留未知态做完。
4. **同一编译器，不同清单。** 编译函数几乎一样，但 #304 堆叠把 Foreign/Host 当成完整目录；#333 的审查函数不采集全部主机地址和外部前缀，只收网关和操作者写下的保护表。这是策略缩减，不是 R3-1。

## 风险

- 保护表为空时，普通局域网在 internet 打开后可达。这比 v1 的广拒绝更宽，也比堆叠上“完整 Host/Foreign 仍权威”更宽。Ka 要求遇反例就留最小保护；#332 已经有这条反例。
- 并进 #332 会改 A/B 的包行为。R3-1 的“规则不变”和尚未完成的包等价都会失效。安装、启动、阶段恢复和退役都会创建或按 handle 删除 inet 表，并占用 31415/31416。
- 回读期望值由同一编译器生成，能抓住表被换掉或规则对不上，不能代替 R3-4 要求的实流量、正对照和撤销后已建立连接。
- `nativeLANReady` 使用 `live(true)`，组号为 0 时会在内存里重绑 ifindex，再按新索引做回读。同名替换是否被拒绝，取决于标记和规则是否仍对得上；#332 把同名替换标为 OPEN。这条路径比端口差集实验更早接到生产 Ready。
- Doctor 在边界失败时提前返回，可能盖住原有的守卫回读结论。
- 若把 `NATIVE_GUARD_PACKET_MATRIX=PASS` 当成已安装隔离通过，会重复 Ka 刚关掉的那类误判：夹具或表名，不是操作级证据。

## 建议

保持 #333 为独立草稿，不并入 #332，不作为 R3-1 的替代，也不要在包等价完成前启用它的 ACL 替换。R3 继续按现有证明条收口：自有边界观察、规则不动、空/部分结果不得通过、表名不得当隔离、未知态不映射失败、不丢弃 `1e21f6a1`。

#333 里值得以后单列再看的部分：单出口加静态保护表的安装审查、fence 先于放宽、按 handle 而不是按表名刷新、netns 里的正对照和零计数拒绝。这些属于 R3-2/R3-3 的候选材料，要在干净实验上对照控制 A（`03170ccc`）重测，不能把现有夹具 PASS 搬过去。
