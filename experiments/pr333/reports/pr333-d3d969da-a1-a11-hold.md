---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 d3d969da A1–A11 continuation after owner comments 7906414081 / 7906660429

HEAD `d3d969da31c0645dc42422dcef3faafc305d0881`. PR still draft. CI 50 success / 8 skipped / 0 fail. Recommend HOLD. UNKNOWN not unlocked. A12 not started. Conflicted packet key not replayed.

Full matrix: `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`.

## Closed this continuation

- Re-read latest comments: still 7906414081 and 7906660429. PR updated_at 2026-12-21T08:47:37Z. Draft. Mergeable clean.
- Recovered public WAN IDs: `8ed20b63e30d13f6781a576b85cc078c` PASS, recapture `ca54be52c7f0406e4b5417912afa2b78`, off-capture `4570b9cb700d2b69ded34543cff89694` PASS. l1v remains negative control.
- A1 HEAD fresh labs `pr333-a1-l1x` / `pr333-a1-l1y`: nested setup PASS, invalid `b93c14a9…` PASS, unattended `7c92f6df…` PASS, interactive `89664120…` PASS, Doctor PASS.
- Empty v1.7.1 round trip on `pr333-a1-l1x`: `17248d14…` downgrade PASS, `2defbe12…` re-upgrade PASS, Doctor `05a7144f…` PASS.
- A6 VLAN evidence-only: HEAD probe absent OPEN; historical l1d VLAN UNSET BLOCKED. No VLAN inject.

## Still OPEN / BLOCKED

A2/A7 controller cold boot and observer gaps; A3 packet-lab WAN invalid; A6 VLAN; A7 pcap/replaced-exit; A8 installed interrupt historical; A9 retain fixtures still d648; A9 stopped Forward BLOCKED; A10 IPv6 WAN uncovered. Labs left Running. Untracked helpers not committed.
