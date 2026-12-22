# PR #333 实验室导出与清理报告

日期：2026-12-21。HEAD 仍是 `e373e5bae5b3bcefd1b097fd4f8e61855453de5f`。PR 保持草稿，未合并。

## 结论

关键实验室现场已经导出。当前 HEAD 实验室保留，继续用于剩余验收。两个已停、无自身 UNKNOWN 的旧 A1 实验室删除被项目级 UNKNOWN 拒绝。没有解锁 UNKNOWN。没有删除任何盒子。其他 PR 的盒子未动。

删除被挡的原因是项目屏障：`pr333-fresh-l1` 上的 UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d`。只读 inspect 结果：`disposition=APPROVAL_REQUIRED`，`reason=ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE`，`next_action=LOCAL_REVIEW_REQUIRED`。该 UNKNOWN 仍锁定。

用户随后要求尝试 recover。本次按合同执行：
- `operation_recover` inspect：仍为 `APPROVAL_REQUIRED` / `ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE` / `LOCAL_REVIEW_REQUIRED`，`native_observation=PRESENT_UUID_CONFIRMED`
- `operation_recover` reconcile，密钥 `pr333-recover-reconcile-9a7503d4-20261221a`：恢复回执 `7303ac60f36e260dba62c0f0c5a146b4` 为 `FAILED` / `RECOVERY_APPROVAL_REQUIRED`，原因仍是 `ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE`。原件仍是 UNKNOWN。`native_retried=false`
- `gc_release_plan` stdout：`RESOURCE_NOT_FOUND_OR_NOT_OWNED`，该原件不是可释放的成功 Exec
- 再次删除 `pr333-unattended-l1e`：仍 `UNKNOWN_BLOCKER` / `NOT_ADMITTED`，指向同一原件
- 当前 Agent 环境不是 L0 Host，没有 `boxweave` CLI，不能做 Host 本地 Doctor/Recover

更早的 reconcile `b7cdf12bba5b04acd81e093f4d593594` 也是同样失败。远程 MCP 无法结算这个 UNKNOWN。下一步只能由 L0 Host 本地审查。

用户随后要求再找方法。本次继续按合同试了剩余远程路径，仍未删除任何盒子，也未解锁 UNKNOWN。

当前项目 UNKNOWN 清单（`operation_list state=UNKNOWN`）：
- `9a7503d4727b03d5a5c74481bcc4839d` `box_exec` `pr333-fresh-l1` `EXEC_NATIVE_READ_UNVERIFIED` — 删除屏障仍指向它
- `9b5923f62982ef7ba79e31fe8954de22` `box_exec` `pr333-upgrade-l1`
- `9daad655b81b9db45d2a549be26ca7b9` `box_exec` `pr333-populated-l1`
- `704de054c4c0ccb652e7b3d618b162dc` `box_exec` `pr333-interactive-l1`
- `24bf247cf54bb5abf8f736bf2daffee4` `box_exec` `pr333-fresh-l1b`
- `dc5f0dbfb20ea504dbb16ed9ec0903bb` `box_exec` `pr333-upgrade-l1b`
- `213b56136cb9a58e949ad2cf3069ac6e` `box_exec` `pr333-a9-head-l1`
- `0d80685dac0da89f7aeeef029c092869` `box_exec` `pr333-interrupt-l1h`
- `71629f4d204c756c3332a631ee129e10` `box_stop` `pr333-interrupt-l1i`
- `af0ec0a79eb9c7345cf724be38282525` `box_stop` `pr333-interactive-l1b` — 本次新产生
- `c716346e927fcf8e6b8cd57f9995c65e` `box_update` 旧 GPU 盒子：inspect 为 `NOT_REQUIRED` / `ORIGINAL_ALREADY_REVIEWED_RELEASED`，不是删除屏障

其余 Exec UNKNOWN 的 inspect 全部是 `APPROVAL_REQUIRED` / `ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE` / `LOCAL_REVIEW_REQUIRED`。`project_repair_plan` 先前为 MATCH / repairable false。

对 `71629f4d…` 的 stop UNKNOWN：inspect 为 `LOCAL_REVIEW_CONTAINED_UNKNOWN`，盒子原生已是 Stopped。reconcile 回执 `af459443cb1ee7216ef61feed334a428` 仍 `FAILED` / `RECOVERY_APPROVAL_REQUIRED`。远程 MCP 不能做 Host 本地 contained close。

为降低干扰，尝试停用无自身 UNKNOWN 的旧实验室 `pr333-interactive-l1b`。`box_stop` 被准入，原件 `af0ec0a79eb9c7345cf724be38282525`，随后变成 UNKNOWN / `POSTCONDITION_UNVERIFIED` / `VERIFY_NATIVE_TERMINAL_FAILURE`。`box_get` 观察该盒子原生已是 Stopped，但原件仍锁定。inspect 为 `LOCAL_REVIEW_CONTAINED_UNKNOWN`。reconcile 回执 `fd6e9c8a1b85e84d7e5aa32cc74b1d0f` 同样失败。未再停其他盒子。

对仍在 Running 且自身带 UNKNOWN 的 `pr333-upgrade-l1b` / `pr333-fresh-l1b` 试停：均 `UNKNOWN_BLOCKER` / `NOT_ADMITTED`，盒子仍 Running。

再次删除 `pr333-unattended-l1e`（新密钥 `pr333-cleanup-delete-unattended-l1e-20261221b`）仍 `UNKNOWN_BLOCKER`，仍指向 `9a7503d4…`。L0 仍是 1.6.0 schema 9 commit `7c9efce6`。当前 HEAD 源码里的 pinned-only Delete 例外要求兄弟 UNKNOWN 盒子全部停机且无流量依赖；本机 L0 未放行这次删除，且仍有 Running 的 UNKNOWN 盒子。

远程 MCP 已无可用结算路径。要删除旧盒子，需要 L0 Host 本地审查这些 UNKNOWN。本次没有再停盒子，也没有解锁。

## 2026-12-21 再试

用户再次要求找方法试试看。L0 仍是 1.6.0。HEAD 已是 `f04549ad`。

- 全部 UNKNOWN 再次 inspect：Exec 仍 `LOCAL_REVIEW_REQUIRED`；stop 仍 `LOCAL_REVIEW_CONTAINED_UNKNOWN`。
- `project_repair_plan` 仍 `MATCH` / `repairable=false`。
- 再次 reconcile `9a7503d4…`：回执 `2da62d52e979a888317148dcc2e3ac27` `FAILED` / `RECOVERY_APPROVAL_REQUIRED`。原件仍 UNKNOWN。
- 再次删除 `pr333-unattended-l1e` 与 `pr333-fresh-l1`：仍 `UNKNOWN_BLOCKER`，仍指向 `9a7503d4…`。
- 试停 `pr333-interactive-l1d`：原件 `9d0bfdf8cedec165a04a95b4bd4946a6` 变成 UNKNOWN / `POSTCONDITION_UNVERIFIED`。盒子原生 Stopped。inspect `LOCAL_REVIEW_CONTAINED_UNKNOWN`。未再停其他盒子。

当前 UNKNOWN 13 条。未解锁。未删除。远程路径仍走不通。

## 已导出材料

目录：`/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/media/pr333-lab-export/`

| 文件 | 内容 |
| --- | --- |
| `packet-l1j-inventory.txt` | packet 实验室 1.8.6、二进制 `3eb45d54…`、LAN digest `e7fb8dcb…`、19 个嵌套 Box 名称/UUID/状态/地址 |
| `empty-l1k-inventory.txt` | empty 实验室 1.8.5、二进制 `d015f271…`、LAN digest `2155dbe9…`、无嵌套 Box |
| `a9-l1b-inventory.txt` | A9 实验室 1.8.5、二进制 `d015f271…`、LAN digest `fcf3b786…`、8 个嵌套 UUID 全部 Stopped，与回升后记录一致 |
| `a8-inventory.txt` | l1m/l1o/l1p 仍为 1.8.5 e373e5ba；l1n 控制器与 LAN 记录已不在 |
| `a7-cold.pcap` | 2086 字节，sha256 `bdad913f9888e5a1f671d013e588ab64a01cff31d5502f4966ffd59f2e4d6662` |
| `a7-cold.tcpdump.log` | 8 个包；接口在外层冷启动时消失 |

未导出内层 MCP token / receipt 文件。

## 保留的当前实验室

- `pr333-interrupt-l1j` `9c468200-69c4-49ca-a5ba-788f481d7f85` Running
- `pr333-empty-l1k` `759e1a7c-30db-47c8-8617-5bce93e4bd5a` Running
- `pr333-a9-head-l1b` `c36925f2-04bc-477f-826d-b8bdc138a352` Running
- `pr333-a8-l1m` `eaf1a971-7f95-4393-a870-11e4c2999b7d` Running
- `pr333-a8-l1n` `95199b2c-7f11-4720-9cb5-dfedecf0528b` Running，控制器已卸载
- `pr333-a8-l1o` `6f164f64-db4f-44f5-b44c-fd43a42c6d76` Running
- `pr333-a8-l1p` `6a0de4db-15dd-43e0-a5e7-99ecb1c911d8` Running

嵌套盒子在 `user-1001` 项目下仍在。默认 `incus list` 会看 `default` 项目并得到空列表，导出已改用 `--project user-1001`。

## 未删除的旧 pr333 盒子

UNKNOWN 锁定，未动：

- `pr333-fresh-l1` Stopped，`9a7503d4727b03d5a5c74481bcc4839d`
- `pr333-fresh-l1b` Running，`24bf247cf54bb5abf8f736bf2daffee4`
- `pr333-upgrade-l1b` Running，`dc5f0dbfb20ea504dbb16ed9ec0903bb`
- `pr333-a9-head-l1` Stopped，`213b56136cb9a58e949ad2cf3069ac6e`
- `pr333-interactive-l1` Stopped，`704de054c4c0ccb652e7b3d618b162dc`
- `pr333-upgrade-l1` Stopped，`9b5923f62982ef7ba79e31fe8954de22`
- `pr333-populated-l1` Stopped，`9daad655b81b9db45d2a549be26ca7b9`
- `pr333-interrupt-l1h` Stopped，`0d80685dac0da89f7aeeef029c092869`
- `pr333-interrupt-l1i` Stopped，`71629f4d204c756c3332a631ee129e10`

exec spool 已满，未再 stop，避免 stop 变成新的 UNKNOWN：

- `pr333-interactive-l1b` Stopped，stop UNKNOWN `af0ec0a79eb9c7345cf724be38282525`
- `pr333-interactive-l1d` Stopped，stop UNKNOWN `9d0bfdf8cedec165a04a95b4bd4946a6`
- `pr333-populated-l1b` Running
- `pr333-interrupt-l1f` Running，本次 identity exec `b90acf1ccf845a44964ec249572fcb87` `NATIVE_EXEC_SPOOL_QUOTA_EXHAUSTED_PRESTART`
- `pr333-interrupt-l1g` Running，本次 identity exec `7df3684aea096065afda20a3488dfd38` 同样 spool 满

已停、自身无 UNKNOWN，但删除被项目 UNKNOWN 屏障拒绝，仍保留：

- `pr333-unattended-l1e` `de3c708a-52a3-4a5c-b422-bd1b818ba5b4`，delete `UNKNOWN_BLOCKER` / `NOT_ADMITTED`
- `pr333-interactive-l1c` `a639dba9-525e-497c-b162-c81c58078cd2`，delete `UNKNOWN_BLOCKER` / `NOT_ADMITTED`

## 当前 L0 状态

仍为 88 个盒子。IPv4 占用 105，剩余上限 148。容量不是这次清理的障碍。真正挡住删除的是未解决的 UNKNOWN 项目屏障。

## 后续

剩余安装验收继续用保留的 HEAD 实验室。远程 inspect/reconcile 已再次试过且被拒绝。旧盒子清理要等 L0 Host 对 `9a7503d4727b03d5a5c74481bcc4839d` 以及各 stop UNKNOWN 做本地审查。在那之前不重试删除，不解锁 UNKNOWN，不再停盒子。
