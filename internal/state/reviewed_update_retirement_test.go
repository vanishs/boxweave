package state

import (
	"errors"
	"fmt"
	"testing"
)

func TestReviewedUpdateRetirementHistory(t *testing.T) {
	for _, fault := range []string{"complete", "unreleased", "missing-audit", "legacy-release-only", "extra-claim", "wrong-recovery-intent", "wrong-native-id", "duplicate-native-id", "wrong-owner", "wrong-original-intent", "wrong-recovery-digest", "missing-release-event", "duplicate-review", "active-original", "retired-delete-drift"} {
		t.Run(fault, func(t *testing.T) {
			s, box, a, orig, target, proof := containedUnknownUpdateFixture(t)
			ctx := t.Context()
			observe := func() (MaintenanceLedger, error) {
				return (&DiagnosticSnapshot{store: s}).ReadScopedMaintenanceLedger(ctx, box.Project)
			}
			if _, err := s.ReadScopedDrainWitness(ctx, box.Project); !errors.Is(err, ErrResourceLocked) {
				t.Fatal("unreviewed original allowed", err)
			}
			if fault == "unreleased" {
				return
			}
			r, _ := d4Review(t, s, box.Project, orig.ID, "SCOPED_V2", ReviewedUpdateReleaseLeaf, proof)
			rec, err := s.CommitRecovery(ctx, r, target, proof)
			if err != nil {
				t.Fatal(err)
			}
			initial, err := observe()
			if err != nil || len(initial.Originals) != 1 || !initial.Originals[0].ReviewedUpdateRetirementHistory() || initial.HasUnsettledRetirementOriginals() {
				t.Fatal("missing reviewed history", initial.Originals, err)
			}
			first := initial.Originals[0]
			if _, err = s.ReadScopedDrainWitness(ctx, box.Project); err != nil {
				t.Fatal("reviewed history blocks drain", err)
			}
			switch fault {
			case "missing-audit":
				_, err = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_UPDATE_CLAIM_RELEASED'", orig.ID)
			case "legacy-release-only":
				_, err = s.db.Exec("UPDATE recovery_audit SET reviewer='legacy' WHERE operation_id=?", orig.ID)
			case "extra-claim":
				_, err = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'box:unexpected')", orig.ID, box.Project)
			case "wrong-recovery-intent":
				_, err = s.db.Exec("UPDATE operations SET safe_intent=json_set(safe_intent,'$.other','bad') WHERE id=?", rec.Receipt.ID)
			case "wrong-native-id":
				_, err = s.db.Exec("UPDATE operations SET native_operation_id='unverified' WHERE id=?", orig.ID)
			case "duplicate-native-id":
				_, err = s.db.Exec("UPDATE operations SET native_operation_id=? WHERE action='box_create' AND box_uuid=?", rNative, box.UUID)
			case "wrong-owner":
				_, err = s.db.Exec("UPDATE operations SET resource_key='box:another' WHERE id=?", orig.ID)
			case "wrong-original-intent":
				_, err = s.db.Exec("UPDATE operations SET safe_intent=json_set(safe_intent,'$.changes.CPU',8) WHERE id=?", orig.ID)
			case "wrong-recovery-digest":
				_, err = s.db.Exec("UPDATE operations SET intent_digest=? WHERE id=?", first.ReviewedUpdateRetirementSHA256, rec.Receipt.ID)
			case "missing-release-event":
				_, err = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND safe_detail='CLAIM_RELEASED_LOCAL_REVIEW_NO_REPLAY'", orig.ID)
			case "duplicate-review":
				_, err = s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) SELECT operation_id,at,reviewer,decision,evidence_digest FROM recovery_audit WHERE operation_id=? AND decision='RELEASED'", orig.ID)
			case "active-original":
				next := a
				next.Key = "pr266-unsettled-other-operation"
				_, err = s.AdmitScoped(ctx, next)
			}
			if err != nil {
				t.Fatal(err)
			}
			if fault != "complete" && fault != "retired-delete-drift" {
				if _, err = s.ReadScopedDrainWitness(ctx, box.Project); !errors.Is(err, ErrResourceLocked) {
					t.Fatal("unproved history allowed", fault, err)
				}
				return
			}
			// Later exact deletion must preserve the proof; final root
			// retirement requires all three owned Boxes to be retired.
			del := n3DeleteOwned(t, s, box, a.TokenID)
			later, err := observe()
			if err != nil || len(later.Originals) != 1 || later.Originals[0] != first {
				t.Fatal("history changed after verified Delete", later.Originals, first, err)
			}
			for i := 2; i <= 3; i++ {
				b, err := s.OwnedBox(ctx, box.Project, fmt.Sprintf("11111111-1111-4111-8111-%012d", i))
				if err != nil {
					t.Fatal(err)
				}
				n3DeleteOwned(t, s, b, a.TokenID)
			}
			s.auditReadOnly = true
			if fault == "retired-delete-drift" {
				if _, err = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND safe_detail='SCOPED_DELETE_ACL_ABSENT_ATOMIC'", del.ID); err != nil {
					t.Fatal(err)
				}
				if _, err = s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001"); err == nil {
					t.Fatal("lost Delete proof allowed")
				}
				return
			}
			ledger, err := s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001")
			if err != nil || len(ledger.Boxes) != 0 || len(ledger.Retired) != 3 || len(ledger.ReviewedUpdates) != 1 || ledger.ReviewedUpdates[0] != first {
				t.Fatal("empty retirement lost original", ledger, err)
			}
			replay, err := s.Get(ctx, orig.ID)
			if err != nil || replay.State != "UNKNOWN" || replay.NativeOperationID != rNative {
				t.Fatal("historical outcome changed", replay, err)
			}
			if _, err = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_UPDATE_CLAIM_RELEASED'", orig.ID); err != nil {
				t.Fatal(err)
			}
			if _, err = s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001"); err == nil {
				t.Fatal("final retirement accepted lost reviewed linkage")
			}
		})
	}
}
