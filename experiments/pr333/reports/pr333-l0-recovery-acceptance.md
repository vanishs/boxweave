---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 L0 恢复后的安装验收进展

HEAD 仍是 `e373e5bae5b3bcefd1b097fd4f8e61855453de5f`。完整矩阵见 `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`。建议 HOLD，保持草稿，不合并。

本轮完成：packet 实验室外层 stop/start 后 A7 围栏先于 Incus、autostart 与 A2 冷启动后隔离；A2 名称复用 r3；A8 空卸载后用 candidate-e373 重装；A11 健康与漂移复读；empty 实验室 same-protocol 与身份复读。

A9 回升后包测密钥 `pr333-a9-post-reupgrade-packets-20261220` 仍 IDEMPOTENCY_CONFLICT，八个嵌套 Box 仍 Stopped，未换新密钥。A7 连续冷启动应用包未观察到。A1/A10/A12 对照仍 OPEN。UNKNOWN 未解锁。
