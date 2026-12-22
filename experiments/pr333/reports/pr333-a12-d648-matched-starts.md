---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A12：9eeb2f08 与 d648e194 同实验室 start/stop

HEAD `d648e1941e7b9b68ecab2cb69de3a8ef7856d716`。Lab `5f226434-8639-4e82-b70c-e83d66448fcd` `pr333-a12-f045`。建议 HOLD，保持草稿，不合并。UNKNOWN 未解锁。完整矩阵见 `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`。

Same-protocol 升级 `b06aa4844f150930eb1400e9375c4507` 从 1.8.10 `9eeb2f08` binary `fd9a220d…` 到 1.8.11 `d648e194` binary `396b00c4f49b7c9e6c03f1f8fa6ee81f774d0392b44ca1e5285f1bad952cb142`。LAN digest `48dbc4efc258f3c1dd8c478a2eb6b4b56f7eda690213f1b57e16934387e452f1`。Start/stop 期间 policy/peer 历史 180，`grants=none`。

## Start/stop

| 配置 | 9eeb2f08 | d648e194 |
| --- | --- | --- |
| 2-Box cold start | 11.195s `cec20ad09e0347a2ce9f992e5cba49aa` | 6.240s `db6c36df6f8c1f7aa02bc0776c1d4861` |
| 2-Box warm start median / range | 4.398 / 3.423–4.953s | 3.950 / 3.445–4.613s |
| 8-Box cold start | 24.782s `bfc5825cddb29640a991e44d5cc12d01` | 25.664s `25ce93f8aaf6f821a683dbff2c4151de` |
| 8-Box warm start median / range | 16.320 / 14.169–17.340s | 14.788 / 14.221–15.729s |

TRACE `4f78b829bbb013a765c20613e62b5ae7`：`history_records=180`，`history_us` 336237/471279，`lan_us` 9189/9420，`peer_us` 3865/6439，`ownership_us` 56746/63200，`lock_us=0`，`scope_reads=8`。单元已恢复。相对 v1.7.1 历史 8-Box warm start 9.951s 的差距仍在。本轮 live identity `4ec5f4cc91acf8d7892ebeaf1fa16443`：仍为 1.8.11 d648e194，POLICY 276，sample Boxes Stopped，TRACE drop-in 不存在。L0 readiness `ee1009129e3ecdd56a6c7926e0c01a0e` 因 parked UNKNOWN `9a7503d4…` TIMED_OUT；后续 exec 仍成功。

## Grant/revoke

9eeb2f08 在 start/stop 之后没有采集配对 grant/revoke，升级前历史已无法补齐。d648e194 单独采集：2-Box warm grant/revoke 中位数 13.775 / 13.878s；8-Box warm 中位数 107.708 / 106.912s。这些样本不混入 start/stop 中位数。采集后 policy 文件与 peer 目录均为 276。A12 仍 OPEN。
