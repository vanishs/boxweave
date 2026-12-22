---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9：d648e194 保留 Peer 往返

HEAD `d648e1941e7b9b68ecab2cb69de3a8ef7856d716`。Lab `bb13b552-fbf4-47c3-9426-e3015978f9bb` `pr333-a9-l1c`，1.8.11 binary `396b00c4f49b7c9e6c03f1f8fa6ee81f774d0392b44ca1e5285f1bad952cb142`。建议 HOLD。未换冲突 packet key。UNKNOWN 未解锁。完整矩阵见 `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`。

## Peer 路径

- Seed `1a7a34cee89468194a4c4b8b7e312e6a` `PR333_A9_RETAIN_SEED=PASS`。UUID `05eed938-95dc-4882-b52f-8bb6a943c41d` / `33eaf7fc-6aea-49ff-bdb0-5bc332d52ce3`。Grant `1d2264c9134e65d1c92b3258e21d97c8`。
- 普通 stop `aa2b658c72ad373293c1688e1a83b648` `PR333_A9_RETAIN_STOP=PASS`。
- 往返 `d1f9399e8e5d70c0fa234529ddd100fd`：降到 v1.7.1 binary `5c0a32e6…` 后立即升回 1.8.11。`A9_LEDGER_ROWS_UNCHANGED 4`。`PR333_A9_RETAIN_ROUNDTRIP=PASS`。
- 数据包 r2 `9c598c97c76874b8a38df8645c997a40`：重启 HTTP 后 A→B 允许，B→A 拒绝，marker 仍在。`PR333_A9_RETAIN_PACKETS=PASS`。
- 独立 ledger `81ffb78c42752988336c58200c2dd8e0`：CONFIRMED Peer hash `489f94f0595b`，`operation_id` 空，`last_verified_operation_id=1d2264c9…`。
- 本轮 live 复核 `f73415fea08ae58ffa070c3bb3affc1f`：`lan_ledger_check.py compare --require peer` 再次 `A9_LEDGER_ROWS_UNCHANGED 4`。`0b75c81010a7456ea1bf9360872bbf60`：Peer 仍 CONFIRMED。独立数据包 `33e7eb9397e824ba2345f01892240928`：HTTP 仍在，A→B 允许，B→A 拒绝，marker 仍在。`PR333_A9_RETAIN_PACKETS_LIVE=PASS`。

未播种 Shares 与 revoked controls。Boxes 保持 Running、autostart false。L0 readiness `b84b5b9b90a0b24dc65eaeb85719d259` 因 parked UNKNOWN `9a7503d4…` TIMED_OUT；后续 exec 仍成功。

## Forward 屏障

`pr333-a9f` `2070ae44-ebaa-41f5-98ca-9aad0e45a377` 上 live Forward `ebbb4b2b0610b5a71acb729844bdb8f1` 仍 CONFIRMED。普通 stop 原 key `pr333-a9f-stop-20261221f` 拒绝：`DEPENDENCY_REVIEW_REQUIRED` / `NOT_ADMITTED`（`150dc2921e2acd83f96bad8070435fac`）。Box 仍 Running。已停止且保留 Forward 的夹具未形成，该组合记为 BLOCKED。未强制电源，未改 SQLite，未删除 Forward。
