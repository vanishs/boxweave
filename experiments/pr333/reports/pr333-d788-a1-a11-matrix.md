---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A1–A11 matrix after d1f5 A1, A2, A4, A5, A6 and A11 installed reruns

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed lab identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. d788c2e4 changed observer, checker and docs only. Completed A3/A9 installed rows were not rebuilt or replayed solely for this delta. PR #333 remains draft. A12 deferred. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` parked. No merge, publication, AppArmor weakening, or retained-parent reboot.

CI on d788c2e4: 58 checks, 50 success, 8 skipped, 0 fail.

Experiment assets: branch `experiment/pr333-acceptance-assets` previous commit `8e752ec8625dc4e255cf2b1c4637280e6bb8cbee`. This increment paths: `scripts/pr333_a1_fresh_apply.sh`, `scripts/pr333_a1_invalid_fresh.sh`, `scripts/pr333_nested_host_setup.sh`, `experiments/pr333/reports/pr333-d788-a1-d1f5-installed.md`, `experiments/pr333/reports/pr333-d788-a1-a11-matrix.md`, `experiments/pr333/INDEX.md`. Draft archive PR https://github.com/vanishs/boxweave/pull/335. Do not merge.

Hosted CI digest `f9b6bd0467d7d521020f93b679020768a86fdee27c312a617884bbf7bc377bae` is not the nested lab binary.

## Current matrix

| ID / case | Tested identity | Evidence | Inherited | Cleanup | Verdict |
| --- | --- | --- | --- | --- | --- |
| CI | d788c2e4 | 58/50/8/0 | d1f5cb76 same counts | n/a | PASS hosted |
| A1 unattended / interactive / invalid | d1f5cb76 a1i `3bb69c45-6b83-40a4-b45d-1101a9bdf2f5` / a1u `1bf0a2a6-140c-47e8-bead-3a3f5c630df2` / a1x `5665d22e-ef44-4514-8c8a-b2ef477ef298` `95fad942…` | `internal/pr333-d788-a1-d1f5-installed.md` | bb2f PASS retained as historical | a1i/a1u installed empty; a1x still empty; labs retained | PASS |
| A2 isolation / reuse / IPv6 / power / Incus restart | d1f5cb76 a9e `0fbb0fda-a94b-4cb4-953f-9911b91402ea` `95fad942…` | `internal/pr333-d788-a2-d1f5-installed.md` | bb2f PASS retained as historical | isolation pair retained; reuse pair deleted | PASS |
| A3 ordinary LAN IPv4 HTTPS / stream / remaining | d1f5cb76 a3w `962448d8-4ce4-49bf-bf08-e7ae7d64e77e` `95fad942…` | `internal/pr333-d1f5cb76-a3-stream.md`, `internal/pr333-d1f5cb76-a3-remaining.md` | bb2f stream FAIL historical | guests retained, internet restored False | PASS |
| A3 routed IPv6 | d1f5cb76 a3w | `internal/pr333-d1f5cb76-a3-ipv6.md` documentation prefix | separate from public IPv6 | guests retained | PASS routed |
| A3 public IPv4 WAN | d1f5cb76 a10x `4dca7da7-0444-480a-a4fa-4cb3c734b54d` | `internal/pr333-d1f5cb76-a3-public-wan.md` | bb2f IPv4 WAN historical | lab retained | PASS |
| A3/A10 public IPv6 | d1f5cb76 a10x | `internal/pr333-d788-a3-a10-ipv6.md` recheck `b6e81ff7e4aed08ac411273e15d8dbae` curl -6 exit 7 | routed IPv6 not substituted | lab retained | OPEN |
| A4 Host / Forward / hairpin / alternate exit | d1f5cb76 a9e `0fbb0fda-a94b-4cb4-953f-9911b91402ea` `95fad942…` | `internal/pr333-d788-a4-d1f5-installed.md` | bb2f PASS retained as historical | Forward deleted; leftover Host listeners stopped; isolation pair retained | PASS |
| A5 stop-before-delete / concurrent / live revoke | d1f5cb76 a9e `0fbb0fda-a94b-4cb4-953f-9911b91402ea` `95fad942…` | `internal/pr333-d788-a5-d1f5-installed.md` | bb2f PASS retained as historical | dedicated A5 Boxes deleted; isolation pair retained | PASS |
| A6 Peer / NIC / unexpected port | d1f5cb76 a9e `0fbb0fda-a94b-4cb4-953f-9911b91402ea` `95fad942…` | `internal/pr333-d788-a6-d1f5-installed.md`, `internal/pr333-d788-a6-coverage-map.md` | earlier bb2f/944d/1c7f PASS retained as historical | probes deleted; lab empty | PASS installed; VLAN/route/UUID PREVENTED; between-read injection unobserved |
| A7 extra-layer / cold boot | d1f5cb76 a3w helpers d788c2e4 | `internal/pr333-d788-a7-preflight.md` r4 `74362ea554a5fe3eec0d89cf0dca1f3d` `BLOCKED_SHARED_RECEIVER` | extra-layer 243 and recursion BLOCKED retained | deny restored; no reboot | BLOCKED |
| A8 hosted / installed | bb2f0294 | `internal/pr333-bb2f0294-a8-installed.md` | not transferred to d1f5 | populated Boxes deleted with uninstall | PASS inherited |
| A9 hops / refusals / interrupt / digest | d1f5cb76 a9g / a9e / a9mw / a3w | remaining interrupt PASS; digest r2 `eb75f7702f69a529dde297bf1b153d1f` MATCH True | two-ACL successes retained from bb2f | labs retained | PASS installed rows; digest recomputation observed |
| A10 IPv4 WAN / churn / capture | bb2f0294 a10x plus d1f5 public IPv4 | `internal/pr333-bb2f0294-a10-public-wan.md`, d1f5 public WAN | IPv6 remains OPEN | labs retained | PASS IPv4 inherited/d1f5; IPv6 OPEN |
| A11 Doctor / CLI-MCP | d1f5cb76 a9e `0fbb0fda-a94b-4cb4-953f-9911b91402ea` `95fad942…` | `internal/pr333-d788-a11-d1f5-installed.md` | bb2f PASS retained as historical | LAN restored | PASS |
| A12 | deferred | owner exclusion | none | dedicated labs retained | deferred |

## Missing fixtures

- A7: surviving authorized receiver reachable from the guest, outside protected prefixes, and outside the reboot domain, plus a separate surviving control source. Same-controller `s25simwan6` is reachable and shares boot identity. L0 siblings on `10.249.1.0/24` are protected and unreachable from the allowed guest.
- Public IPv6: nested L1 has no working public IPv6 upstream. Default IPv6 remains on protected `fd42:13bd:c9f1:24a3::/64`.
- A6 between-read VLAN/route/UUID injection: project and native policy refuse the mutation. Deterministic tests remain the simulated-drift coverage.

## Recommendation

**HOLD.** A7 remains BLOCKED and public IPv6 remains OPEN. A8 is not yet transferred to d1f5. Keep draft. Do not merge or publish.
