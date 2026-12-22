---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9：f04549ad 填充往返与 1.7.1 准备计数

HEAD `f04549ad87ab9a6065ba3416348243401d397195`。Lab `c36925f2-04bc-477f-826d-b8bdc138a352` `pr333-a9-head-l1b`。建议 HOLD。未换 packet key。UNKNOWN 未解锁。

## 往返

- 停机 autostart-off 后，f045 wrapper 降级到 v1.7.1：`1851bd4f11a20505c94ff3fec9543c40` `PR333_A9_POPULATED_DOWNGRADE=PASS`。
- 独立核对 `5088f105d87e6850c70ac73c21f65310`：binary `5c0a32e68454d382f594cc75b20d4f08b6ecef25f37c3d272057c6005dbadc8f`，LAN record 不存在，无 `bw_lan_` 表，八个原始 UUID 仍 Stopped / autostart false。
- 1.7.1 上升级 `--plan` 诊断 helper `bd728d75f09e3f3e52b570a2eb8b62549669fbe648229e6a974809ec8879b9a9`。
- 再升级 `a1bb36ff1362fedb72b7a9f8001278a9` `PR333_A9_POPULATED_REUPGRADE=PASS` 到 1.8.8 f04549ad binary `352e1484…`。
- 独立核对 `7d6e5789620ef80272e0fafcaab2ca3d`：digest `fcf3b78676c81db72c63f2d4a14d9ad53d94cc3986dd320ca52ac8597d7106da`，保护前缀未改，`bw_lan_` 恢复，UUID 未变。

## 1.7.1 LAN_PREPARATION_REQUIRED

原始拒绝文本保留，并带计数：

| 用例 | 操作 | 计数 |
| --- | --- | --- |
| running | `c3ef9dfaae19f4659fc0859d828a278b` | boxes=1 peer=0 forward=0 |
| Peer-only | `02333a59d91f89025691797d81a3346e` | boxes=2 peer=1 forward=0；诊断 grant 当时 CONFIRMED |
| Forward-only | `011a44d1ba32679d62e89f2f209b5c38` | boxes=1 peer=0 forward=1 |
| mixed | `985e5a6f67e35504c7c81c06973e1a5d` | boxes=2 peer=1 forward=1 |

重建的 Peer/Forward 只用于诊断，随后撤销。不能当作原始 ID 被保留。当前协议 1.8.5 上同类失败仍是 `LAN_MIGRATION_STOP_BOXES_AND_DISABLE_AUTOSTART`，计数为空。确认 Peer 计数出现在 1.7.1，不出现在当前协议 stop/update。

ACL 写入对 identity/devices/power 的再检查有源码测试：`internal/install/network_lan_scope_test.go` 中 `sameTarget` 拒绝 UUID/status/autostart/VLAN/project/create-operation 漂移，并有 `accepted changed migration target` 断言。本次安装往返保持 UUID 与停机状态。未做安装态中途改 NIC/电源的破坏性注入。

post-reupgrade packets 仍 OPEN。
