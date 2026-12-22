---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 remaining OPEN/BLOCKED continuation on d648e194

HEAD `d648e1941e7b9b68ecab2cb69de3a8ef7856d716`. PR still draft. CI 50 success / 8 skipped / 0 fail. Recommend HOLD. UNKNOWN not unlocked. Conflicted packet key not replayed.

Full matrix: `/cursor/stores/bc-5a8c46b8-c8a9-430b-9ba6-3c24ee622a90/docs/pr333-acceptance-report.md`.

## Closed or explained this continuation

- A12 paired grant/revoke on dedicated labs `pr333-a12-9eeb-p` and `pr333-a12-d648-p`. After start/stop both POLICY 0. After 2-Box grants POLICY 12. After 8-Box grants POLICY 96. 2-Box warm grant medians 7.302s / 7.471s; 8-Box warm grant medians 50.346s / 48.912s. Pairing is collected. A12 remains OPEN because the v1.7.1 8-Box start gap is unexplained: dedicated pair 8-Box warm start medians 18.051s / 18.724s versus historical v1.7.1 9.951s. Same-lab f045 history-180 medians remain 16.320s / 14.788s. SDK totals unknown.
- A9 Shares/revoked live packets `be5726fe16351f103cc78274d4ef8726` PASS. Historical runtime packets `02e56a920207b3267c6b0d296baa6179` PASS. Retain inspect `bf30eba2b8ef34b59a0452d117496546` confirmed Peer still CONFIRMED. Stopped Forward remains BLOCKED.
- f045 live inspect `a590f1dfdaf99b5a055f5ad6d0079248`: still 1.8.8, peers REVOKED, forwards empty. Original grant/Forward IDs not preserved.
- HEAD A2–A6 packet reruns recorded, VLAN BLOCKED. HEAD A7 helper cases refused/restored; observer and cold boot not recaptured.
- A10 nested HEAD guest/foreign/churn/simwan on `pr333-a10-l1v`. Independent L1 WAN CURL_RC 0. Independent L2 WAN CURL_RC 28. Public WAN unproven.
- A8 UNKNOWN `dc5f0dbf…` inspect only: still UNKNOWN, LOCAL_REVIEW_REQUIRED.

## Still OPEN / BLOCKED

A2 postboot, A7 observer/cold boot, A6 VLAN, A8 UNKNOWN teardown, A9 f045 grant/Forward and conflicted key, A9 stopped Forward, A12 v1.7.1 start gap and SDK totals, A10 public L2 WAN, residue cases, v1.7.1 ordinary stop with live claims.
