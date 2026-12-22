---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 核心网络验收：A3 / A6 / A7

HEAD 仍是 `4dbe513d03130175fc2133583f5504571b58abbf`。完整矩阵见 `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`。建议 HOLD，保持草稿，不合并。UNKNOWN 未解锁。CI 仍是 58 项：50 success，8 skipped。

本轮按 owner 评论 7899235728 推进核心网络行，未扩大 A9 residue，未做 A8 异常拆除。

- A3：`pr333-a1-l1r` 上保护前缀 HTTPS 负对照 PASS（`959471461f368fbd24ffc23a707c115d`）。普通 LAN 仍 BLOCKED，因为嵌套上联就是受保护外层前缀，其余私网地址是 Host 网桥。
- A6：VLAN / parent / network 改 NIC 仍被项目策略拒绝。Create 过程中插入外来网桥端口后，原 Create `273e6729d5d020c2a770fbbcc662446e` 以 `LAN_CREATE_PREFLIGHT_UNVERIFIED` 失败且未出现 Box；清理后干净 Create 成功。`PR333_A6_HANDOFF_PORT=PASS`（`2c8d7c0b8842cb2d684e2f56f7eb845c`）。
- A7 冷启动：观察者在 lab 外的 `pr333-a1-l1r`。packet lab stop `029e95c0e109b7677a87f971deaf4a55` / start `1e4e9df9c073a93b838d6e9361face1e`。围栏 02:12:18 UTC 先于 Incus 02:12:29 UTC。外部 pcap 连续看到 ICMP 请求且无应答。冷启动后隔离 `14abbe54b59b8708d624728c08ac60de` PASS。
- A7 其余子项改在干净的 empty HEAD lab `759e1a7c-30db-47c8-8617-5bce93e4bd5a`（1.8.7 `4dbe513d`，上联 `10.249.1.132`）执行，观察者仍是 l1r：
  - service-only restart `4a3abda26385319b15db408ed2e8ecfa` PASS，handle 保持 20。pcap `67952b19…` 连续 ICMP 请求、无应答。
  - lost receipt `f256711d8bf82c5a553244ec4c1a793d` PASS：Doctor `LAN_BOUNDARY_UNVERIFIED`，guard restart rc 1，随后恢复 receipt。pcap `6c32f2b9…`。
  - changed table handle `daa769e5f188d1fb7f5234b083958021` PASS：handle 16→20，Doctor 未验证，guard restart rc 1。拒绝证据留下后，把 receipt 写成当前 handle 以便实验室恢复健康。pcap `7aa13012…`。
  - replaced exit `13b29b455add8cefd634d0d0f00a650f` PASS：eth0 ifindex 103→4，MAC 改变，Doctor 未验证，随后恢复原上联。pcap `094e99a9…`。
  - interrupted activation `d78eb7e6ec67c3dceafe641bb5fd48bb` PASS：lifecycle 停止并杀掉后 LAN/peer/incus 表仍在，恢复后健康。pcap `b5b345ea…`。
  - 事后健康检查 `1e7b64ff2b1ed1039857359423140236`：四服务 active，digest `2155dbe9…`，Doctor HEALTHY。
- A10：已创建 nesting L2 host `8a1edf15-0e9f-467b-9b07-7956c61ab8ba`。Incus 7.8 装上后 `incus admin init --auto` 失败，`apparmor_parser` 退出 243，策略管理被拒绝。guest 为 enforce，没有 `incusbr0`。未削弱 AppArmor。A10 记为 BLOCKED。

恢复/删除仍无远程路径；UNKNOWN 实验室按 owner 要求搁置。下一步是 A9 保留/报文和 A12，不新造已冲突的 packet key。
