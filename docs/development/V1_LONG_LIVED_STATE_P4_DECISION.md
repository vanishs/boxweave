# P4 — long-lived state performance and bounded maintenance

Status: **targeted query optimization and focused acceptance complete**. PR #247. Baseline `33a8b28c281fce94b3074d0d23f681fb1b45fd56`; product candidate `641e1a4869001e2e8be3a340d52764e245203089`. Reused isolated P0/P1 development Box `65392b3c-165f-4db8-accc-4b74a342bc22`, Go/SQLite Store fixtures, not live controller data. No installed/native or release claim.

## P4.1 — Scope and source investigation

Preserve #216's [capacity acceptance](V1_CAPACITY_SCALABILITY_P8_ACCEPTANCE.md) and [premerge review](V1_CAPACITY_PREMERGE_REVIEW.md): larger bounded diagnostic captures, complete history hashing, reviewed GC, existing operation navigation and resource limits are not new tasks. Preserve P1 refresh tombstones and Actor/receipt evidence, and P3 existing-ledger opening protection. [Schema validation](../../internal/state/store.go) enforces exact tables and indexes; adding indexes is not a transparent schema-8 optimization.

Source review of [client inventory](../../internal/state/credential_inventory.go), [OAuth](../../internal/state/oauth.go), [operation listing](../../internal/state/operation_query.go) and [diagnostic budgets](../../internal/state/diagnostic_snapshot_budget.go) identified one new bounded target: client inventory has a page limit but its correlated grant counts repeatedly scan the retained grant history (no client_id index). Pending/code counts also repeat lookups. Existing operation listing has scoped indexes and authenticated rowid-watermarked cursors; no new operation-list latency regression was established. Do not weaken schema verification, snapshot budgets or original replay to improve timing.

## P4.2 — Measurement and design

Initial probe used real Schema 8 temporary Store, 200 synthetic clients and evenly distributed 1,000/10,000/100,000 grants. Compared original Store page 1 with a grouped query prototype (not identical end-to-end calls). At 100-item page, medians in ms: 6.731/1.185, 64.021/4.040, 1309.572/47.104. Schema validation median 1.106/2.753/28.432 ms. Logical DB page-count times page-size: 552960/2281472/19689472 bytes. No reason demonstrated to skip exact schema validation.

Final independent comparison invokes actual ListOAuthClientsPage at both exact revisions on the same fixture pattern, starting after client 100, one warm-up and seven timed calls per case. Each call checks page length, exact IDs, grant counts, removable=false, empty pending/code counts, total and lookahead. Final row count must remain 100,000.

| Grants | Page size | Baseline median ms | Candidate median ms |
| ---: | ---: | ---: | ---: |
| 1,000 | 1 | 0.215 | 0.931 |
| 1,000 | 20 | 1.430 | 1.130 |
| 1,000 | 100 | 6.464 | 1.707 |
| 10,000 | 1 | 1.387 | 1.733 |
| 10,000 | 20 | 13.078 | 2.107 |
| 10,000 | 100 | 62.115 | 4.172 |
| 100,000 | 1 | 26.286 | 14.115 |
| 100,000 | 20 | 276.314 | 18.173 |
| 100,000 | 100 | 1307.704 | 47.675 |

At the largest history and full page, about 27.4x faster (96.35% lower observed median); unchanged logical DB size at all three scales. Small one-item pages cost an additional 0.716/0.346 ms at the smaller two histories. Accept this small absolute tradeoff instead of maintaining two query implementations; at large history even limit=1 improves. Timings are warm synthetic Store calls, sequential baseline/candidate runs on one guest, not a universal speedup or a production latency SLA. Logical DB bytes exclude WAL and filesystem allocation; no physical I/O, memory, concurrent workload, query-plan trace, or full HTTP benchmark claimed. These fixtures contain grants, not a comprehensive operation or refresh workload.

## P4.3 — Implementation

A materialized bounded page (including lookahead) and grouped grant/pending/code counts replace repeated correlated scans. All counts remain in the same transaction; preserve exact IDs, ordering, live expiry filters, zero counts, registered totals, limit and next_after. Retained revoked grants still block removal. No schema/index migration, new tools, identity changes, deletion, or change to authorization/retention. [Small regression](../../internal/state/credential_inventory_scale_test.go) tests page sizes 1/2/3/4/100, distinct counts, live versus expired flows, revoked grant count, removable status, cursor advancement, and unchanged source table counts.

## P4.4 — Original receipts

| Original | Observed outcome |
| --- | --- |
| `c20790f68bd3d40f8f63346bee4a4ee0` | Initial temporary probe did not compile (unused fmt import), exit 1. |
| `19c6ae2a5776b62dbb9820058f6e225d` | Corrected import; temporary fixture INSERT supplied three rather than four client values, exit 1. Fixed fixture, not product schema. |
| `0f22b9e6762070987a91ec796d9effd9` | Initial scale/prototype probe PASS, guest exit zero, 14.938s package time. |
| `e02c126e17a647a78f7a91f6372fb234` | Exact candidate gofmt clean; focused aggregate pagination, OAuth, ledger initialization/refusal and admission/revocation tests PASS. State 9.219s, Control 0.333s, CLI 1.242s; guest exit zero. |
| `675d91a45926538d6c0c058aae6c3367` | Exact baseline/candidate actual Store comparison above, both PASS; package 13.975s and 1.166s; guest exit zero. Removed temporary test from both worktrees. |

Focused command: `CGO_ENABLED=1 go test ./internal/state ./internal/control ./cmd/boxweave -run 'TestP4OAuthClientPageAggregate|TestOAuth|TestP3LedgerInitializationPolicy|TestP3InstalledLedgerOpenBoundary|TestAdmissionIdempotencyAndRevocation' -count=1`. No full suite or installed acceptance claimed.

## P4.5 — Maintenance decision and next phase

No measured evidence currently justifies a schema migration, background VACUUM/compaction, history TTL, or automatic credential/grant/Operation cleanup. Keep existing SQLite and staged evidence policies. Growth of preserved history remains a real design constraint, not solved by this change. Do not describe this focused result as general database scalability. New operation/admission/diagnostic regressions should be investigated with representative measurements and preserved exact receipts before changing architecture. P5 covers installed activation/restart/refusal, local credential inventory/revoke/re-registration, and actual authorized client compatibility; P6 covers integrated exact-head checks. Deferred Volume integration, disaster restoration and CIMD decisions stand. No BDH work.

## Reproduce the actual Store comparison

Use a disposable worktree for each exact revision above, with the existing Go/CGO toolchain and newStore test helper. Save the following exact observed temporary fixture as `internal/state/p4_exact_temp_test.go` in each worktree (not in normal CI). Run `CGO_ENABLED=1 go test ./internal/state -run '^TestP4ExactStoreScale$' -count=1 -v`, record timings and delete only that temporary test afterward. Original fixture SHA-256 `35ac5f533e4bd6ccc5f9622037efb7961c4a2274b248ba360be63af1aaa4b34a`. No real credentials or controller database are used.

```go
package state

import (
 "context"
 "fmt"
 "sort"
 "testing"
 "time"
)

func TestP4ExactStoreScale(t *testing.T) {
 ctx := context.Background()
 s := newStore(t)
 must := func(q string, args ...any) {
  t.Helper()
  if _, err := s.db.ExecContext(ctx,q,args...); err != nil { t.Fatal(err) }
 }
 must("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<200) INSERT INTO oauth_clients(id,name,redirects,created_at) SELECT printf('bwc_%064x',i),'fixture','[]',0 FROM n")
 prev := 0
 for _, n := range []int{1000,10000,100000} {
  must("WITH RECURSIVE n(i) AS (SELECT ? UNION ALL SELECT i+1 FROM n WHERE i<?) INSERT INTO oauth_grants(id,client_id,resource,epoch,created_at) SELECT printf('%032x',i),printf('bwc_%064x',1+(i%200)),'https://fixture.invalid/mcp',1,0 FROM n",prev+1,n)
  prev=n
  var pages,size int64
  if err:=s.db.QueryRow("PRAGMA page_count").Scan(&pages);err!=nil{t.Fatal(err)}
  if err:=s.db.QueryRow("PRAGMA page_size").Scan(&size);err!=nil{t.Fatal(err)}
  for _, limit := range []int{1,20,100}{
   after:=fmt.Sprintf("bwc_%064x",100)
   observe:=func() {
    p,e:=s.ListOAuthClientsPage(ctx,limit,after)
    if e!=nil{t.Fatal(e)}
    if len(p.Items)!=limit || p.RegisteredTotal!=200 {t.Fatal("page envelope",p)}
    for i,v:=range p.Items {
     if v.ID!=fmt.Sprintf("bwc_%064x",101+i) || v.GrantCount!=n/200 || v.Removable || v.CodeCount!=0 || v.PendingCount!=0 {t.Fatal("page mismatch",v)}
    }
    if (p.NextAfter!="")!=(limit<100){t.Fatal("lookahead",p.NextAfter)}
   }
   observe()
   times:=make([]float64,7)
   for i:=range times{start:=time.Now();observe();times[i]=float64(time.Since(start).Nanoseconds())/1e6}
   sort.Float64s(times)
   t.Logf("grants=%d logical_db_bytes=%d limit=%d median_ms=%.3f",n,pages*size,limit,times[3])
  }
 }
 var count int
 if err:=s.db.QueryRow("SELECT COUNT(*) FROM oauth_grants").Scan(&count);err!=nil||count!=100000{t.Fatal(count,err)}
}
```
