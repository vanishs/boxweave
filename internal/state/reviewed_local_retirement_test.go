package state

import (
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"testing"
)

func TestReviewedLocalRetirementHistoryV9(t *testing.T) {
	for _, mode := range []string{"complete", "expired-ack", "synthetic", "missing-witness", "changed-witness", "wrong-intent", "extra-claim", "retired-delete-drift"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, token := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
			migrateUnknownFixture(t, s)
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
			a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "p4c-local-closure-original", RequestID: "p4c-local", Action: "box_restart", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw}
			var orig Receipt
			var err error
			if mode == "synthetic" {
				permit := &unknownFixturePermit{store: s, project: box.Project, uuid: box.UUID, incarnation: box.Incarnation, resource: a.ResourceKey, reviewSHA256: strings.Repeat("a", 64)}
				orig, err = s.injectCLIUnknown(ctx, a, permit, "TEST_RETIREMENT")
				must(err)
			} else {
				orig, err = s.AdmitScoped(ctx, a)
				must(err)
				must(s.Claim(ctx, orig.ID))
				if mode == "expired-ack" {
					must(s.NativeAck(ctx, orig.ID, rNative))
					must(s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
				} else {
					must(s.Unknown(ctx, orig.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				}
			}
			if _, err = s.ReadScopedDrainWitness(ctx, box.Project); !errors.Is(err, ErrResourceLocked) {
				t.Fatal("unclosed original permitted", err)
			}
			target, err := s.ReadRecoveryTarget(ctx, box.Project, orig.ID)
			must(err)
			p := RecoveryProof{Kind: RecoveryCloseLocal, Reason: ContainedLocalClosureReason, NativeID: target.NativeID, UUID: target.UUID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
			req, _ := d4Review(t, s, box.Project, orig.ID, "SCOPED_V2", ReviewedLocalClosureLeaf, p)
			rec, err := s.CommitRecovery(ctx, req, target, p)
			must(err)
			observe := func() MaintenanceLedger {
				l, e := (&DiagnosticSnapshot{store: s}).ReadScopedMaintenanceLedger(ctx, box.Project)
				must(e)
				return l
			}
			before := observe()
			if len(before.Originals) != 1 || !before.Originals[0].ReviewedLocalRetirementHistory() || before.HasUnsettledRetirementOriginals() {
				t.Fatal("closure not retirement history", before.Originals)
			}
			first := before.Originals[0]
			if _, err = s.ReadScopedDrainWitness(ctx, box.Project); err != nil {
				t.Fatal("closed original blocks", err)
			}
			switch mode {
			case "missing-witness":
				_, err = s.db.Exec("DELETE FROM unknown_closures WHERE operation_id=?", orig.ID)
			case "changed-witness":
				_, err = s.db.Exec("UPDATE unknown_closures SET native_sha256=? WHERE operation_id=?", strings.Repeat("d", 64), orig.ID)
			case "wrong-intent":
				_, err = s.db.Exec("UPDATE operations SET safe_intent=json_set(safe_intent,'$.bad','bad') WHERE id=?", orig.ID)
			case "extra-claim":
				_, err = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'box:unexpected')", orig.ID, box.Project)
			}
			must(err)
			switch mode {
			case "missing-witness", "changed-witness", "wrong-intent", "extra-claim":
				if _, err = s.ReadScopedDrainWitness(ctx, box.Project); !errors.Is(err, ErrResourceLocked) {
					t.Fatal("corrupt history permitted", err)
				}
				return
			}
			del := n3DeleteOwned(t, s, box, token)
			later := observe()
			if len(later.Originals) != 1 || later.Originals[0] != first {
				t.Fatal("history changed after Delete", later.Originals, first)
			}
			for i := 2; i <= 3; i++ {
				b, e := s.OwnedBox(ctx, box.Project, fmt.Sprintf("11111111-1111-4111-8111-%012d", i))
				must(e)
				n3DeleteOwned(t, s, b, token)
			}
			s.auditReadOnly = true
			if mode == "retired-delete-drift" {
				_, err = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND safe_detail='SCOPED_DELETE_ACL_ABSENT_ATOMIC'", del.ID)
				must(err)
				if _, err = s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001"); err == nil {
					t.Fatal("lost native Delete evidence permitted")
				}
				return
			}
			ledger, err := s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001")
			if err != nil || len(ledger.ReviewedUpdates) != 1 || ledger.ReviewedUpdates[0] != first {
				t.Fatal(ledger, err)
			}
			replay, err := s.Get(ctx, orig.ID)
			must(err)
			if replay.State != "UNKNOWN" || replay.NativeOperationID != target.NativeID || rec.Receipt.ID == orig.ID {
				t.Fatal(replay)
			}
		})
	}
}

func TestP4cOfflineMixedRetainedMissingACKAndClosedHistory(t *testing.T) {
	for _, mode := range []string{"mixed", "missing-dispatch", "shared", "foreign-claim", "unclosed"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, b, token := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
			migrateUnknownFixture(t, s)
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			other, e := s.OwnedBox(ctx, b.Project, "11111111-1111-4111-8111-000000000002")
			must(e)
			admit := func(box OwnedBox, key, action string, raw []byte) Receipt {
				a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: key, RequestID: key, Action: action, ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw}
				r, e := s.AdmitScoped(ctx, a)
				must(e)
				must(s.Claim(ctx, r.ID))
				must(s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				return r
			}
			raw, _ := json.Marshal(map[string]string{"box_id": b.UUID})
			closed := admit(b, "p4c-first-closed-original", "box_start", raw)
			target, e := s.ReadRecoveryTarget(ctx, b.Project, closed.ID)
			must(e)
			p := RecoveryProof{Kind: RecoveryCloseLocal, Reason: ContainedLocalClosureReason, NativeID: target.NativeID, UUID: target.UUID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
			req, _ := d4Review(t, s, b.Project, closed.ID, "SCOPED_V2", ReviewedLocalClosureLeaf, p)
			_, e = s.CommitRecovery(ctx, req, target, p)
			must(e)
			raw, _ = json.Marshal(map[string]string{"box_id": other.UUID})
			retained := admit(other, "p4c-second-retained-original", "box_stop", raw)
			switch mode {
			case "missing-dispatch":
				_, e = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND state='DISPATCHING'", retained.ID)
			case "shared":
				_, e = s.db.Exec("UPDATE operations SET action='box_update',safe_intent=? WHERE id=?", fmt.Sprintf(`{"box_id":"%s","changes":{"Internet":true}}`, other.UUID), retained.ID)
			case "foreign-claim":
				_, e = s.db.Exec("UPDATE operation_resource_claims SET layer='user-9999' WHERE operation_id=?", retained.ID)
			case "unclosed":
				_, e = s.db.Exec("DELETE FROM unknown_closures WHERE operation_id=?", closed.ID)
			}
			must(e)
			snap := &DiagnosticSnapshot{store: s}
			proof, e := snap.ReadScopedOfflineArchiveLedger(ctx, b.Project, "incusbr-1001")
			if mode != "mixed" {
				if e == nil {
					t.Fatal("unproved original accepted", proof)
				}
				return
			}
			if e != nil || len(proof.Originals) != 2 || len(proof.Inventory.Boxes) != 3 {
				t.Fatal(proof, e)
			}
			for _, o := range proof.Originals {
				if o.ID == closed.ID && !o.ReviewedLocalRetirementHistory() {
					t.Fatal(o)
				}
				if o.ID == retained.ID && (o.ClaimProtection != "RETAINED" || o.NativeReceipt || o.RetirementScope != "EXACT_OWNED_LOCAL_MISSING_ACK_ORIGINAL") {
					t.Fatal(o)
				}
			}
			if _, e = s.ReadScopedDrainWitness(ctx, b.Project); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("retained original became settled", e)
			}
		})
	}
}
