package state

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"
	"testing"
	"time"
)

func containedUnknownUpdateFixture(t *testing.T) (*Store, OwnedBox, Admission, Receipt, RecoveryTarget, RecoveryProof) {
	t.Helper()
	ctx := t.Context()
	s, box, token := n3ScopedOwnedFixture(t)
	a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "p3-contained-update-original", RequestID: "update", Action: "box_update", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation,
		SafeIntent: []byte(fmt.Sprintf(`{"box_id":%q,"changes":{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912"}],"CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{"boot.autostart":false}}}`, box.UUID))}
	orig, e := s.AdmitScoped(ctx, a)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.Claim(ctx, orig.ID); e != nil {
		t.Fatal(e)
	}
	if e = s.NativeAck(ctx, orig.ID, rNative); e != nil {
		t.Fatal(e)
	}
	if e = s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
		t.Fatal(e)
	}
	target, e := s.ReadRecoveryTarget(ctx, box.Project, orig.ID)
	if e != nil {
		t.Fatal(e)
	}
	p := RecoveryProof{Kind: RecoveryReleaseUpdate, Reason: ContainedUpdateReleaseReason, NativeID: target.NativeID, UUID: target.UUID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
	return s, box, a, orig, target, p
}

func TestContainedUpdateReviewedRelease(t *testing.T) {
	for _, fault := range []string{"complete", "concurrent", "expired", "changed-native-proof", "wrong-leaf", "extra-claim", "wrong-original", "legacy-release", "commit-cut", "remote", "no-review", "review-drift"} {
		t.Run(fault, func(t *testing.T) {
			s, box, a, orig, target, p := containedUnknownUpdateFixture(t)
			ctx := context.Background()
			raw, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: box.Project, Bridge: "incusbr-1001", Name: "independent-new", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
			create := Admission{Layer: box.Project, ActorID: a.ActorID, TokenID: a.TokenID, Key: "p3-independent-new-create", RequestID: "create", Action: "box_create", ResourceKey: "box:independent-new", SafeIntent: raw}
			var block AdmissionBlock
			if _, e := s.AdmitScoped(ctx, create); !errors.As(e, &block) || block.OriginalID != orig.ID {
				t.Fatal("unreviewed original did not block Create", e)
			}
			snap := &DiagnosticSnapshot{store: s}
			if e := snap.CheckScopedPlanRecoveryProof(ctx, target, p); e != nil {
				t.Fatal(e)
			}
			r, _ := d4Review(t, s, box.Project, orig.ID, "SCOPED_V2", ReviewedUpdateReleaseLeaf, p)
			switch fault {
			case "expired":
				r.Review.ExpiresNS = time.Now().Add(-time.Second).UnixNano()
			case "changed-native-proof":
				p.Fingerprint = strings.Repeat("d", 64)
			case "wrong-leaf":
				r.Review.Leaf = "MCP_SETTLE_ORIGINAL_NO_REPLAY"
			case "extra-claim":
				if _, e := s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'unexpected')", orig.ID, box.Project); e != nil {
					t.Fatal(e)
				}
			case "wrong-original":
				p.UUID = "other"
			case "legacy-release":
				if _, e := s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,1,'test','RELEASED','legacy')", orig.ID); e != nil {
					t.Fatal(e)
				}
			case "commit-cut":
				if _, e := s.db.Exec("CREATE TRIGGER p3_abort BEFORE INSERT ON recovery_audit WHEN NEW.decision='RELEASED' BEGIN SELECT RAISE(ABORT,'p3 simulated commit cut'); END"); e != nil {
					t.Fatal(e)
				}
			case "remote":
				r.LocalReviewer = ""
				r.ActorID = a.ActorID
				r.TokenID = a.TokenID
			case "no-review":
				r.Review = nil
			case "review-drift":
				if _, e := s.db.Exec("UPDATE operation_events SET safe_detail=safe_detail||'-changed' WHERE operation_id=?", orig.ID); e != nil {
					t.Fatal(e)
				}
			}
			if fault == "concurrent" {
				var wg sync.WaitGroup
				type result struct {
					rec RecoveryRecord
					err error
				}
				out := make(chan result, 2)
				for i := 0; i < 2; i++ {
					wg.Add(1)
					go func() { defer wg.Done(); q, e := s.CommitRecovery(ctx, r, target, p); out <- result{q, e} }()
				}
				wg.Wait()
				close(out)
				first := ""
				for x := range out {
					if x.err != nil || x.rec.Disposition != "UPDATE_CLAIM_RELEASED" {
						t.Fatal(x)
					}
					if first == "" {
						first = x.rec.Receipt.ID
					} else if first != x.rec.Receipt.ID {
						t.Fatal("duplicate recovery receipts")
					}
				}
			} else {
				rec, e := s.CommitRecovery(ctx, r, target, p)
				if fault != "complete" {
					if e == nil {
						t.Fatal("unsafe release", rec)
					}
					var count int
					if e = s.db.QueryRow("SELECT count(*) FROM operations WHERE action='operation_recover'").Scan(&count); e != nil || count != 0 {
						t.Fatal("partial receipt", count, e)
					}
					if fault != "legacy-release" {
						if e = s.db.QueryRow("SELECT count(*) FROM recovery_audit WHERE operation_id=? AND decision='RELEASED'", orig.ID).Scan(&count); e != nil || count != 0 {
							t.Fatal("partial release", count, e)
						}
					}
					if _, e = s.AdmitScoped(ctx, create); !errors.Is(e, ErrResourceLocked) {
						t.Fatal("unproved original escaped project fence", e)
					}
					return
				}
				if e != nil || rec.Disposition != "UPDATE_CLAIM_RELEASED" || rec.Receipt.State != "SUCCEEDED" || rec.Receipt.NativeOperationID != "" || rec.Receipt.ID == orig.ID {
					t.Fatal(rec, e)
				}
			}
			rec, e := s.ReplayRecovery(ctx, r)
			if e != nil || !rec.Receipt.Duplicate {
				t.Fatal(rec, e)
			}
			post, e := s.ReadReviewedRecoveryPostcheck(ctx, r, rec)
			if e != nil || post.State != "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" || post.OriginalState != "UNKNOWN" || post.OriginalProtection != "REVIEWED_RELEASED" {
				t.Fatal(post, e)
			}
			nav, e := s.ReadRecoveryNavigation(ctx, box.Project, orig.ID)
			if e != nil || nav.ClaimProtection != "REVIEWED_RELEASED" || len(nav.Recent) != 1 || nav.Recent[0].OperationID != rec.Receipt.ID || nav.Recent[0].Disposition != "UPDATE_CLAIM_RELEASED" {
				t.Fatal(nav, e)
			}
			again, e := s.AdmitScoped(ctx, a)
			if e != nil || !again.Duplicate || again.ID != orig.ID || again.State != "UNKNOWN" || again.NativeOperationID != rNative {
				t.Fatal("original replay changed", again, e)
			}
			var count int
			if e = s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=?", orig.ID).Scan(&count); e != nil || count != 1 {
				t.Fatal("claim history lost", count, e)
			}
			if e = s.db.QueryRow("SELECT count(*) FROM recovery_audit WHERE operation_id=?", orig.ID).Scan(&count); e != nil || count != 2 {
				t.Fatal("bad audit", count, e)
			}
			l, e := snap.ReadScopedMaintenanceLedger(ctx, box.Project)
			if e != nil || len(l.Originals) != 1 || !l.Originals[0].ReviewedContainedUpdate {
				t.Fatal("historical original lost", l.Originals, e)
			}
			if d, e := snap.ForwardUpgradeDigest(ctx); e != nil || len(d) != 64 {
				t.Fatal("reviewed release blocks logical upgrade witness", d, e)
			}
			fresh, e := s.AdmitScoped(ctx, create)
			if e != nil || fresh.ID == "" {
				t.Fatal("released original blocks independent Create", e)
			}
			if e = s.CancelQueued(ctx, box.Project, fresh.ID); e != nil {
				t.Fatal(e)
			}
			// A new update of the exact Box has a fresh identity; the old key
			// never becomes a new dispatch even after release.
			next := a
			next.Key = "p3-new-intent-after-release"
			next.SafeIntent = []byte(fmt.Sprintf(`{"box_id":%q,"changes":{"Description":"new","Options":{}}}`, box.UUID))
			rr, e := s.AdmitScoped(ctx, next)
			if e != nil || rr.ID == orig.ID {
				t.Fatal(rr, e)
			}
			if e = s.CancelQueued(ctx, box.Project, rr.ID); e != nil {
				t.Fatal(e)
			}
			again, e = s.AdmitScoped(ctx, a)
			if e != nil || again.ID != orig.ID || again.State != "UNKNOWN" || !again.Duplicate {
				t.Fatal(again, e)
			}
		})
	}
}

func TestGPUUpdateClaimsAreBoxLocal(t *testing.T) {
	s, first, a, original, _, _ := containedUnknownUpdateFixture(t)
	ctx := t.Context()
	second, err := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	sibling := a
	sibling.Key = "p3-sibling-same-gpu"
	sibling.BoxUUID, sibling.Incarnation, sibling.ResourceKey = second.UUID, second.Incarnation, "box:"+second.Name
	sibling.SafeIntent = []byte(strings.ReplaceAll(string(a.SafeIntent), first.UUID, second.UUID))
	same := a
	same.Key = "p3-conflicting-same-box"
	if _, err := s.AdmitScoped(ctx, same); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("same Box escaped unresolved claim", err)
	}
	var wg sync.WaitGroup
	type result struct {
		rec Receipt
		err error
	}
	results := make(chan result, 8)
	for i := 0; i < cap(results); i++ {
		wg.Add(1)
		go func() { defer wg.Done(); r, e := s.AdmitScoped(ctx, sibling); results <- result{r, e} }()
	}
	wg.Wait()
	close(results)
	id := ""
	countNew := 0
	for x := range results {
		if x.err != nil || x.rec.ID == "" || x.rec.ID == original.ID {
			t.Fatal(x)
		}
		if id == "" {
			id = x.rec.ID
		} else if id != x.rec.ID {
			t.Fatal("duplicate sibling admission")
		}
		if !x.rec.Duplicate {
			countNew++
		}
	}
	if countNew != 1 {
		t.Fatal("expected one new sibling admission", countNew)
	}
	if err := s.CancelQueued(ctx, second.Project, id); err != nil {
		t.Fatal(err)
	}
	again, err := s.AdmitScoped(ctx, a)
	if err != nil || !again.Duplicate || again.ID != original.ID || again.State != "UNKNOWN" {
		t.Fatal("original receipt changed", again, err)
	}
}

// Use only the isolated source fixture. A broken durable release must be
// retained by both navigation and ordinary admission, not merely retirement.
func TestReviewedUpdateDamagedReleaseConsistent(t *testing.T) {
	for _, mode := range []string{"complete", "missing-original-event", "wrong-recovery-time", "extra-audit", "unexpected-recovery-claim", "changed-review", "changed-audit"} {
		t.Run(mode, func(t *testing.T) {
			s, box, a, orig, target, p := containedUnknownUpdateFixture(t)
			ctx := t.Context()
			req, _ := d4Review(t, s, box.Project, orig.ID, "SCOPED_V2", ReviewedUpdateReleaseLeaf, p)
			rec, e := s.CommitRecovery(ctx, req, target, p)
			mustUnknownTest(t, e)
			switch mode {
			case "missing-original-event":
				_, e = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND safe_detail='CLAIM_RELEASED_LOCAL_REVIEW_NO_REPLAY'", orig.ID)
			case "wrong-recovery-time":
				_, e = s.db.Exec("UPDATE operation_events SET at=at+1 WHERE operation_id=? AND state='SUCCEEDED'", rec.Receipt.ID)
			case "extra-audit":
				_, e = s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) SELECT operation_id,at,reviewer,decision,evidence_digest FROM recovery_audit WHERE operation_id=? AND decision='RELEASED'", orig.ID)
			case "unexpected-recovery-claim":
				_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'box:unexpected')", rec.Receipt.ID, box.Project)
			case "changed-review":
				_, e = s.db.Exec("UPDATE operations SET safe_intent=json_set(safe_intent,'$.review_sha256',?) WHERE id=?", strings.Repeat("z", 64), rec.Receipt.ID)
			case "changed-audit":
				_, e = s.db.Exec("UPDATE recovery_audit SET evidence_digest=? WHERE operation_id=?", strings.Repeat("z", 64), orig.ID)
			}
			mustUnknownTest(t, e)
			nav, e := s.ReadRecoveryNavigation(ctx, box.Project, orig.ID)
			mustUnknownTest(t, e)
			post, e := s.ReadReviewedRecoveryPostcheck(ctx, req, rec)
			if mode == "complete" {
				if e != nil || post.State != "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" || post.OriginalProtection != "REVIEWED_RELEASED" {
					t.Fatal(post, e)
				}
			} else if e == nil || post.State == "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" || post.OriginalProtection == "REVIEWED_RELEASED" {
				t.Fatal("postcheck accepted inconsistent release", post, e)
			}
			a.Key = "p7-fresh-work-after-release"
			a.RequestID = a.Key
			fresh, e := s.AdmitScoped(ctx, a)
			if mode == "complete" {
				if e != nil || fresh.ID == orig.ID || nav.ClaimProtection != "REVIEWED_RELEASED" {
					t.Fatal(fresh, nav, e)
				}
			} else if !errors.Is(e, ErrResourceLocked) || nav.ClaimProtection != "RETAINED" {
				t.Fatal("damaged release inconsistent", fresh, nav, e)
			}
		})
	}
}
