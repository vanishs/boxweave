---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A10 WAN-on capture on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a10x` UUID `bb40c2b9-4cb5-4811-86fd-ea315fbc5edb`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. PR remains draft. This updates the earlier note that tcpdump was absent.

tcpdump install L0 `c80b86dfa570537e10e452f67fcd012a`. First capture used raw IP HTTPS without `--resolve` and guest SSL handshake failed. r2 capture L0 `2739c90fe3934165cddfee0003f013a8` guest exit 0: `GUEST_WAN_ON 200`, `GUEST_PROTECTED_DENIED`, `L1_WAN 200`, pcap `/root/pr333/a10-wan-bb2f-r2.pcap` 16949 bytes, `PACKET_TOTAL 55`, `GUEST_SRC 0`, `L1_SRC 55`, `PUBLIC_DST 55`, `PROTECTED_EXACT 0`. Protected packet count used an exact regex so L1 `10.249.1.124` was not counted as `10.249.1.1`.

This is on-path capture after the earlier WAN helper already passed off/on. It does not include the earlier off interval. Public IPv6 remains OPEN. Foreign leftover `pr333-a10-foreign` remains Running on the nested default project. `pr333-a10-l1v` was not changed.

## Verdict

A10 public IPv4 WAN and nested churn remain **PASS**. WAN-on capture is now collected. WAN-off capture remains optional. Public IPv6 remains **OPEN**.
