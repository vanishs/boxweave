---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A12：v1.7.1、f04549ad 与 13c579ef 对照

HEAD 现为 `9eeb2f088716a7995a45ca572ae9bbedfbacebf4`。产品 Go 代码与 `13c579efe30f6fb6f1f4b3f607cc5a94a3c6daf3` 相同。完整矩阵见 `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`。建议 HOLD，保持草稿，不合并。UNKNOWN 未解锁。A9 post-reupgrade packets 仍 OPEN：冲突 key `pr333-a9-post-reupgrade-packets-20261220` 未换新 key。

13c5 重测在独立 lab `5f226434-8639-4e82-b70c-e83d66448fcd` `pr333-a12-f045`，same-protocol 升级 `1c33c173743e4b67b0c3fcae4c106d48` 后为 1.8.9 binary `276dccfd8e348fe3cc21feb6dc4e88c8074b6fb8832d84dd8ba33fe6b1d7b27a`。f045 样本仍是该 lab 升级前的 1.8.8 记录。v1.7.1 基线仍在 `0df18672-868b-408b-9aa2-5c70d4365a48`。硬件与镜像 fingerprint `637f32184878c59cd7f8f0066aa12c23793266389f206c30115ea1db837e37f3` 保持一致。13c5 冷样本本轮未重跑。

## 2-Box

| 样本 | v1.7.1 | f04549ad 1.8.8 | 13c579ef 1.8.9 |
| --- | --- | --- | --- |
| cold create/start/grant/revoke | 14.278 / 6.373 / 1.672 / 2.218 s | 17.847 / 6.101 / 2.210 / 2.700 s | 未重跑 |
| warm start median / range | 2.277 / 2.258–2.923 s | 2.792 / 2.250–2.838 s | 3.339 / 3.322–3.384 s |
| warm grant median / range | 2.183 / 2.172–2.201 s | 2.220 / 2.179–2.791 s | 5.276 / 5.204–5.736 s |
| warm revoke median / range | 2.201 / 2.183–2.390 s | 2.493 / 2.209–2.818 s | 5.741 / 5.259–5.805 s |

13c5 操作：warm `64087f4464770c69553bf09559c61f0c` `85bb4d1b406f8ecd4a153b2b79900ad4` `50d5c06f90ac3d52ba78ca2bcf63c698` `ea46ed6e4fec461ae02e4e0ca065f0ac` `79ddfe7d0e1cff7c375870a87af3a5f6`。

隔离 trace `21df90a0b1e27ebe5ed72515d0bb7096` 在 `BOXWEAVE_TRACE_LAN_PREFLIGHT=1` 下记录两次 `box_start`：`lock_us=0`，`original_guard_us=415842` / `527299`，`ownership_us=29313` / `43618`，`scope_reads=8`，`origin_us=686` / `448`，`history_us=404018` / `515323`，`lan_us=10039` / `10506`，`peer_us=4059` / `6376`。`history_us` 占主导；LAN 与 peer 重叠，不能相加。trace 周期本身不计入中位数。unit 已恢复，drop-in 已删除（`403dfd2b504caa904bb17adcd18ca2b1`）。

## 8-Box

| 样本 | v1.7.1 | f04549ad 1.8.8 | 13c579ef 1.8.9 |
| --- | --- | --- | --- |
| cold create/start/grant/revoke | 60.960 / 19.857 / 33.671 / 32.928 s | 65.984 / 23.045 / 32.990 / 37.573 s | 未重跑 |
| warm start median / range | 9.951 / 9.422–9.990 s | 12.975 / 12.957–14.351 s | 14.048 / 12.976–15.079 s |
| warm grant median / range | 36.122 / 35.293–36.761 s | 38.103 / 34.733–40.104 s | 40.532 / 39.412–44.195 s |
| warm revoke median / range | 37.570 / 34.529–39.034 s | 38.943 / 37.486–40.163 s | 40.747 / 38.310–42.283 s |

13c5 操作：warm `1c8cb48243332e9599c469c6144c68ea` `3b1ed2fb42136b57413569315d352d40` `3807b5c72fe62ab971ca35b307ffe7e4` `e3f78cacf62dcb29fe27f478080d33a9` `bbb91c38cde9bb28f634da9e9fbe2e94`。

13c5 8-Box warm start 中位数 14.048s，比 v1.7.1 9.951s 大约慢 41%，比 f045 12.975s 大约慢 8%。不能声称 30% 差距已关闭。`scope_reads=8` 是 ownership 调用，不是全部 SDK。grant/revoke 的完整 SDK 计数仍未知。

A12 仍 OPEN。
