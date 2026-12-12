package state

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestPR211ProjectRepairReservationProjection(t *testing.T) {
	ctx := context.Background()
	s, original, in, _ := p1CreateFixture(t, true)
	if e := s.Unknown(ctx, original.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
		t.Fatal(e)
	}
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	snapshot := func(r *ProjectRepairRequest) MaintenanceLedger {
		t.Helper()
		tx, e := s.db.BeginTx(ctx, nil)
		if e != nil {
			t.Fatal(e)
		}
		defer tx.Rollback()
		l, e := readProjectRepairLedgerTx(ctx, tx, in.Project, r)
		if e != nil {
			t.Fatal(e)
		}
		return l
	}
	before := snapshot(nil)
	req := ProjectRepairRequest{Layer: in.Project, ActorID: tok.ID, TokenID: tok.ID, Key: "pr211-project-repair-key", ReviewSHA256: strings.Repeat("a", 64)}
	rec, e := s.AdmitReviewedProjectRepair(ctx, req)
	if e != nil || rec.State != "DISPATCHING" || rec.Duplicate {
		t.Fatal(rec, e)
	}
	projected := snapshot(&req)
	if before.ObservationDigest() != projected.ObservationDigest() {
		t.Fatal("admission changed exact reviewed digest", before.ObservationDigest(), projected.ObservationDigest(), before, projected)
	}
	if len(snapshot(nil).Originals) != 2 {
		t.Fatal("normal maintenance view lost reservation")
	}
	dup, e := s.AdmitReviewedProjectRepair(ctx, req)
	if e != nil || !dup.Duplicate || dup.ID != rec.ID {
		t.Fatal(dup, e)
	}
	changed := req
	changed.ReviewSHA256 = strings.Repeat("b", 64)
	if _, e = s.AdmitReviewedProjectRepair(ctx, changed); !errors.Is(e, ErrConflict) {
		t.Fatal("review key conflict lost", e)
	}
	changed = req
	changed.Key = "pr211-second-project-repair-key"
	if _, e = s.AdmitReviewedProjectRepair(ctx, changed); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("concurrent repair admitted", e)
	}
	a := Admission{Layer: in.Project, ActorID: tok.ID, TokenID: tok.ID, Key: "pr211-blocked-project-mutation", Action: "box_exec", SafeIntent: []byte("{}"), RequestID: "fixture"}
	var blocker AdmissionBlock
	if _, e = s.AdmitScoped(ctx, a); !errors.As(e, &blocker) || blocker.OriginalID != rec.ID {
		t.Fatal("real project policy conflict not preserved", blocker, e)
	}
	if _, e = s.Recover(ctx); e != nil {
		t.Fatal(e)
	}
	dup, e = s.AdmitReviewedProjectRepair(ctx, req)
	if e != nil || dup.ID != rec.ID || dup.State != "UNKNOWN" {
		t.Fatal(dup, e)
	}
	if got := snapshot(&req).ObservationDigest(); got != before.ObservationDigest() {
		t.Fatal("same exact review changed after restart", got)
	}
	navigation, e := s.ReadRecoveryNavigation(ctx, in.Project, rec.ID)
	if e != nil || navigation.NextAction.Mode != "project_repair_apply" {
		t.Fatal(navigation, e)
	}
	if _, e = s.FinishReviewedProjectRepair(ctx, req, rec.ID, "PROJECT_POLICY_REPAIRED", ""); !errors.Is(e, ErrInvalid) {
		t.Fatal("unverified finish", e)
	}
	final, e := s.FinishReviewedProjectRepair(ctx, req, rec.ID, "PROJECT_POLICY_REPAIRED", strings.Repeat("c", 64))
	if e != nil || final.State != "SUCCEEDED" || final.TrackingID != rec.TrackingID {
		t.Fatal(final, e)
	}
	p1AssertOriginal(t, s, original.ID, "UNKNOWN", "fixture-native-create")
	dup, e = s.AdmitReviewedProjectRepair(ctx, req)
	if e != nil || dup.ID != rec.ID || dup.State != "SUCCEEDED" || !dup.Duplicate {
		t.Fatal(dup, e)
	}
}

func TestPR211ProjectRepairProjectionRejectsWrongActor(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, a, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	_, b, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	r := ProjectRepairRequest{Layer: p1Project, ActorID: a.ID, TokenID: a.ID, Key: "pr211-projection-actor-key", ReviewSHA256: strings.Repeat("a", 64)}
	if _, e = s.AdmitReviewedProjectRepair(ctx, r); e != nil {
		t.Fatal(e)
	}
	bad := r
	bad.TokenID = b.ID
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	_, e = readProjectRepairLedgerTx(ctx, tx, p1Project, &bad)
	tx.Rollback()
	if !errors.Is(e, ErrRevoked) {
		t.Fatal("wrong actor could project out reservation", e)
	}
	if e = s.RevokeToken(ctx, a.ID); e != nil {
		t.Fatal(e)
	}
	if _, e = s.AdmitReviewedProjectRepair(ctx, r); !errors.Is(e, ErrRevoked) {
		t.Fatal("revoked replay allowed", e)
	}
}

func TestP4aProjectRepairClosedHistory(t *testing.T) {
	for _, mode := range []string{"v8-closed", "v9-closed", "multiple", "v8-damaged", "v9-damaged", "retained", "v9-retained", "multiple-retained", "shared-intent", "generic-release", "live-sibling"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, token := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
			if strings.HasPrefix(mode, "v9") {
				migrateUnknownFixture(t, s)
			}
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			closedIDs := []string{}
			n := 1
			if mode == "multiple" || mode == "multiple-retained" {
				n = 2
			}
			for i := 0; i < n; i++ {
				if i == 1 {
					var e error
					box, e = s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
					must(e)
				}
				a := unknownPowerAdmission(box, token, "p4a-original-power-"+box.UUID)
				if mode == "shared-intent" {
					a.Action = "box_update"
					a.SafeIntent = []byte(`{"box_id":"` + box.UUID + `","changes":{"Internet":true}}`)
				}
				original, e := s.AdmitScoped(ctx, a)
				must(e)
				must(s.Claim(ctx, original.ID))
				must(s.Unknown(ctx, original.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				closedIDs = append(closedIDs, original.ID)
				if mode == "retained" || mode == "v9-retained" || mode == "multiple-retained" || mode == "shared-intent" {
					continue
				}
				if mode == "generic-release" {
					_, e = s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,?,'host-local:test','RELEASED',?)", original.ID, time.Now().UnixNano(), strings.Repeat("e", 64))
					must(e)
					continue
				}
				target, e := s.ReadRecoveryTarget(ctx, box.Project, original.ID)
				must(e)
				proof := RecoveryProof{Kind: RecoveryCloseLocal, Reason: ContainedLocalClosureReason, UUID: target.UUID, NativeID: target.NativeID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
				r, _ := d4Review(t, s, box.Project, original.ID, "SCOPED_V2", ReviewedLocalClosureLeaf, proof)
				r.Key = "p4a-reviewed-local-" + box.UUID
				rec, e := s.CommitRecovery(ctx, r, target, proof)
				must(e)
				if rec.Disposition != "LOCAL_CLAIM_CLOSED" {
					t.Fatal(rec)
				}
				switch mode {
				case "v8-damaged":
					_, e = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_LOCAL_CLAIM_CLOSED'", original.ID)
					must(e)
				case "v9-damaged":
					_, e = s.db.Exec("DELETE FROM unknown_closures WHERE operation_id=?", original.ID)
					must(e)
				}
			}
			if mode == "live-sibling" {
				b, e := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000003")
				must(e)
				_, e = s.AdmitScoped(ctx, unknownPowerAdmission(b, token, "p4a-live-sibling-power"))
				must(e)
			}
			req := ProjectRepairRequest{Layer: box.Project, ActorID: token, TokenID: token, Key: "p4a-project-policy-repair", ReviewSHA256: strings.Repeat("a", 64)}
			read := func(r *ProjectRepairRequest) MaintenanceLedger {
				t.Helper()
				tx, e := s.db.BeginTx(ctx, nil)
				must(e)
				defer tx.Rollback()
				l, e := readProjectRepairLedgerTx(ctx, tx, box.Project, r)
				must(e)
				return l
			}
			before := read(nil)
			closed := mode == "v8-closed" || mode == "v9-closed" || mode == "multiple"
			retained := mode == "retained" || mode == "v9-retained" || mode == "multiple-retained"
			eligible := closed || retained
			if retained && len(before.RepairLocalOriginals) != n {
				t.Fatal("retained proof set missing")
			}
			if !retained && len(before.RepairLocalOriginals) != 0 {
				t.Fatal("unexpected retained proof set")
			}
			for _, o := range before.Originals {
				if o.ID == closedIDs[0] {
					want := closed || mode == "live-sibling"
					if o.ReviewedProjectRepairHistory() != want {
						t.Fatalf("wrong maintenance closure projection: %+v", o)
					}
				}
			}
			rec, e := s.AdmitReviewedProjectRepair(ctx, req)
			if !eligible {
				if !errors.Is(e, ErrResourceLocked) {
					t.Fatal("unsafe repair admitted", rec, e)
				}
				return
			}
			must(e)
			if rec.State != "DISPATCHING" || read(&req).ObservationDigest() != before.ObservationDigest() {
				t.Fatal("reservation changed exact review", rec)
			}
			_, e = s.Recover(ctx)
			must(e)
			replay, e := s.AdmitReviewedProjectRepair(ctx, req)
			must(e)
			if !replay.Duplicate || replay.ID != rec.ID || replay.State != "UNKNOWN" || read(&req).ObservationDigest() != before.ObservationDigest() {
				t.Fatal("restart changed review", replay)
			}
			finished, e := s.FinishReviewedProjectRepair(ctx, req, rec.ID, "PROJECT_POLICY_REPAIRED", strings.Repeat("d", 64))
			must(e)
			if finished.State != "SUCCEEDED" {
				t.Fatal(finished)
			}
			for _, id := range closedIDs {
				current, e := s.Get(ctx, id)
				must(e)
				if current.State != "UNKNOWN" {
					t.Fatal("historical original modified", current)
				}
				nav, e := s.ReadRecoveryNavigation(ctx, box.Project, id)
				must(e)
				want := "REVIEWED_RELEASED"
				if retained {
					want = "RETAINED"
				}
				if nav.ClaimProtection != want {
					t.Fatal(nav)
				}
				if retained {
					a, e := s.OwnedBox(ctx, box.Project, current.BoxUUID)
					must(e)
					if _, e = s.AdmitScoped(ctx, unknownPowerAdmission(a, token, "p4a-new-retained-probe-"+a.UUID)); !errors.Is(e, ErrResourceLocked) {
						t.Fatal("repair lifted retained protection", e)
					}
				}
			}
		})
	}
}
