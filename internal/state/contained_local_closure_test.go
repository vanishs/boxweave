package state

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"
)

// This is a ledger/transaction test, not installed native proof. The
// restricted observer's digest is deliberately a fixture here.
func TestContainedLocalClosureCore(t *testing.T) {
	for _, mode := range []string{"missing-ack", "expired-ack", "local-update", "shared-update", "same-target", "expired-review", "changed-proof", "extra-claim", "wrong-mode", "no-review", "remote", "commit-cut", "new-review", "drift"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, token := n3ScopedOwnedFixture(t)
			raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
			a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "p2-local-closure-original", RequestID: "closure-original", Action: "box_start", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw}
			switch mode {
			case "local-update", "shared-update":
				a.Action = "box_update"
				change := map[string]any{"Description": "new metadata"}
				if mode == "shared-update" {
					change = map[string]any{"Internet": true}
				}
				a.SafeIntent, _ = json.Marshal(map[string]any{"box_id": box.UUID, "changes": change})
			}
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			orig, e := s.AdmitScoped(ctx, a)
			must(e)
			must(s.Claim(ctx, orig.ID))
			if mode == "expired-ack" || mode == "local-update" || mode == "shared-update" {
				must(s.NativeAck(ctx, orig.ID, rNative))
				must(s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
			} else {
				must(s.Unknown(ctx, orig.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
			}
			target, e := s.ReadRecoveryTarget(ctx, box.Project, orig.ID)
			must(e)
			p := RecoveryProof{Kind: RecoveryCloseLocal, Reason: ContainedLocalClosureReason, NativeID: target.NativeID, UUID: target.UUID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
			snap := &DiagnosticSnapshot{store: s}
			if mode == "shared-update" {
				if e = snap.CheckScopedPlanRecoveryProof(ctx, target, p); !errors.Is(e, ErrResourceLocked) {
					t.Fatal(e)
				}
				return
			}
			must(snap.CheckScopedPlanRecoveryProof(ctx, target, p))
			r, _ := d4Review(t, s, box.Project, orig.ID, "SCOPED_V2", ReviewedLocalClosureLeaf, p)
			next := a
			next.Key = "p2-new-work-after-local-closure"
			if _, e = s.AdmitScoped(ctx, next); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("original was not blocking", e)
			}
			switch mode {
			case "expired-review":
				r.Review.ExpiresNS = time.Now().Add(-time.Second).UnixNano()
			case "changed-proof":
				p.Fingerprint = strings.Repeat("d", 64)
			case "extra-claim":
				_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'listener:tcp:127.0.0.1:12345')", orig.ID, box.Project)
				must(e)
			case "wrong-mode":
				r.Review.Mode = "LEGACY"
			case "no-review":
				r.Review = nil
			case "remote":
				r.LocalReviewer = ""
				r.ActorID = token
				r.TokenID = token
			case "commit-cut":
				_, e = s.db.Exec("CREATE TRIGGER p2_abort BEFORE INSERT ON recovery_audit WHEN NEW.decision='RELEASED' BEGIN SELECT RAISE(ABORT,'fixture commit cut'); END")
				must(e)
			case "new-review":
				// A synthetic pending reviewed attempt in this fixture represents
				// an unresolved shared reviewed scope; it is not native evidence.
				_, e = s.db.Exec("INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,state,created_at,updated_at) SELECT 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',tracking_id,request_id,layer,actor_id,token_id,'fixture-review-key','operation_recover',intent_digest,safe_intent,'project-repair:'||layer,'','','UNKNOWN',created_at,updated_at FROM operations WHERE id=?", orig.ID)
				must(e)
			case "same-target":
				// Simulate a second in-flight same-Box original introduced by a
				// corrupt historical ledger; review must refuse the changed set.
				_, e = s.db.Exec("INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,state,created_at,updated_at) SELECT 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',tracking_id,request_id,layer,actor_id,token_id,'fixture-live-key',action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,'VERIFYING',created_at,updated_at FROM operations WHERE id=?", orig.ID)
				must(e)
			case "drift":
				_, e = s.db.Exec("UPDATE operation_events SET safe_detail=safe_detail||'-drift' WHERE operation_id=?", orig.ID)
				must(e)
			}
			rec, e := s.CommitRecovery(ctx, r, target, p)
			success := mode == "missing-ack" || mode == "expired-ack" || mode == "local-update"
			if !success {
				if e == nil {
					t.Fatal("unproved closure committed", rec)
				}
				var n int
				must(s.db.QueryRow("SELECT count(*) FROM recovery_audit WHERE operation_id=? AND decision='RELEASED'", orig.ID).Scan(&n))
				if n != 0 {
					t.Fatal("partial release")
				}
				cur, e := s.Get(ctx, orig.ID)
				must(e)
				if cur.State != "UNKNOWN" {
					t.Fatal(cur)
				}
				return
			}
			must(e)
			if rec.Disposition != "LOCAL_CLAIM_CLOSED" || rec.Receipt.State != "SUCCEEDED" || rec.Receipt.ID == orig.ID {
				t.Fatal(rec)
			}
			post, e := s.ReadReviewedRecoveryPostcheck(ctx, r, rec)
			must(e)
			if post.State != "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" || post.OriginalState != "UNKNOWN" || post.OriginalProtection != "REVIEWED_RELEASED" {
				t.Fatal(post)
			}
			nav, e := s.ReadRecoveryNavigation(ctx, box.Project, orig.ID)
			must(e)
			if nav.ClaimProtection != "REVIEWED_RELEASED" || len(nav.Recent) != 1 || nav.Recent[0].Disposition != "LOCAL_CLAIM_CLOSED" {
				t.Fatal(nav)
			}
			dup, e := s.CommitRecovery(ctx, r, target, p)
			must(e)
			if !dup.Receipt.Duplicate || dup.Receipt.ID != rec.Receipt.ID {
				t.Fatal(dup)
			}
			_, e = s.Recover(ctx)
			must(e)
			again, e := s.AdmitScoped(ctx, a)
			must(e)
			if !again.Duplicate || again.ID != orig.ID || again.State != "UNKNOWN" || again.NativeOperationID != target.NativeID || again.TrackingID != orig.TrackingID {
				t.Fatal(again)
			}
			var n int
			must(s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=?", orig.ID).Scan(&n))
			if n != 1 {
				t.Fatal("original claim history lost")
			}
			ids, e := s.AutomaticRecoveryCandidates(ctx, box.Project, "", time.Now().Add(time.Minute), 8)
			must(e)
			for _, id := range ids {
				if id == orig.ID {
					t.Fatal("closed original consumes automatic recovery slots")
				}
			}
			// An exact reviewed closure permits ordinary fresh Create. Its
			// original history remains UNKNOWN and is still queryable.
			createRaw, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: box.Project, Bridge: "incusbr-1001", Name: "local-closed-new", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
			create := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "p2-closed-fresh-create", RequestID: "create", Action: "box_create", ResourceKey: "box:local-closed-new", SafeIntent: createRaw}
			created, e := s.AdmitScoped(ctx, create)
			must(e)
			must(s.CancelQueued(ctx, box.Project, created.ID))
			fresh, e := s.AdmitScoped(ctx, next)
			must(e)
			if fresh.ID == orig.ID {
				t.Fatal("new work reused original")
			}
			// Verify actual normal worker flow, without native side effects.
			calls := 0
			Worker{Store: s}.Execute(fresh.ID, func(_ context.Context) (string, error) { calls++; return "dddddddd-dddd-4ddd-8ddd-dddddddddddd", nil }, func(_ context.Context) error { return nil })
			fresh, e = s.Get(ctx, fresh.ID)
			must(e)
			if fresh.State != "SUCCEEDED" || calls != 1 {
				t.Fatal(fresh, calls)
			}
			cur, e := s.Get(ctx, orig.ID)
			must(e)
			if cur.State != "UNKNOWN" || cur.TrackingID != orig.TrackingID {
				t.Fatal(cur)
			}
		})
	}
}
