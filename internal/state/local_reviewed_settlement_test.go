package state

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestPR211LocalReviewedProjectSettlementAfterRevocation(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	r := ProjectRepairRequest{Layer: p1Project, ActorID: tok.ID, TokenID: tok.ID, Key: "pr211-local-settle-project", ReviewSHA256: strings.Repeat("a", 64)}
	rec, e := s.AdmitReviewedProjectRepair(ctx, r)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.RevokeToken(ctx, tok.ID); e != nil {
		t.Fatal(e)
	}
	if _, e = s.AdmitReviewedProjectRepair(ctx, r); !errors.Is(e, ErrRevoked) {
		t.Fatal(e)
	}
	o, e := s.readLocalReviewedTarget(ctx, r.Layer, rec.ID)
	if e != nil {
		t.Fatal(e)
	}
	p := LocalReviewedSettlement{Target: o, Reviewer: "local-test", ReviewSHA256: strings.Repeat("b", 64), EvidenceSHA256: strings.Repeat("c", 64), Outcome: "PROJECT_POLICY_REPAIRED"}
	stale := p
	stale.Target.RowSHA256 = strings.Repeat("d", 64)
	if _, e = s.CommitLocalReviewedSettlement(ctx, stale); !errors.Is(e, ErrConflict) {
		t.Fatal("stale accepted", e)
	}
	final, e := s.CommitLocalReviewedSettlement(ctx, p)
	if e != nil || final.ID != rec.ID || final.TrackingID != rec.TrackingID || final.State != "SUCCEEDED" {
		t.Fatal(final, e)
	}
	var who string
	if e = s.db.QueryRow("SELECT reviewer FROM recovery_audit WHERE operation_id=? AND decision='LOCAL_REVIEWED_SETTLEMENT'", rec.ID).Scan(&who); e != nil || who != "host-local:local-test" {
		t.Fatal(who, e)
	}
	if _, e = s.AdmitReviewedProjectRepair(ctx, r); !errors.Is(e, ErrRevoked) {
		t.Fatal("actor reactivated", e)
	}
}

func TestPR211LocalReviewedDiscardSettlementAfterRevocation(t *testing.T) {
	ctx := context.Background()
	s, orig, in, _ := p1CreateFixture(t, true)
	if e := s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
		t.Fatal(e)
	}
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	r := RecoveryRequest{Layer: in.Project, OriginalID: orig.ID, ActorID: tok.ID, TokenID: tok.ID, Key: "pr211-local-settle-discard", DiscardReviewSHA256: strings.Repeat("a", 64)}
	rec, e := s.AdmitReviewedDiscard(ctx, r)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.RevokeToken(ctx, tok.ID); e != nil {
		t.Fatal(e)
	}
	o, e := s.readLocalReviewedTarget(ctx, r.Layer, rec.ID)
	if e != nil {
		t.Fatal(e)
	}
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	d, e := readDiscardCreateWithReservationTx(ctx, tx, in.Project, in.Bridge, orig.ID, p1UUID, rec.ID)
	tx.Rollback()
	if e != nil {
		t.Fatal(e)
	}
	p := LocalReviewedSettlement{Target: o, Reviewer: "local-test", ReviewSHA256: strings.Repeat("b", 64), EvidenceSHA256: strings.Repeat("c", 64), Outcome: "DISCARDED", Discard: &DiscardCreateProof{Project: in.Project, Bridge: in.Bridge, OriginalID: orig.ID, OriginalSHA256: d.OriginalSHA256, NativeID: d.Original.NativeID, UUID: p1UUID, ReviewSHA256: r.DiscardReviewSHA256, EvidenceSHA256: strings.Repeat("c", 64), AbsenceVerified: true}}
	final, e := s.CommitLocalReviewedSettlement(ctx, p)
	if e != nil || final.ID != rec.ID || final.TrackingID != rec.TrackingID || final.State != "SUCCEEDED" {
		t.Fatal(final, e)
	}
	p1AssertOriginal(t, s, orig.ID, "FAILED", "fixture-native-create")
	var who string
	if e = s.db.QueryRow("SELECT reviewer FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_DISCARDED'", orig.ID).Scan(&who); e != nil || who != "host-local:local-test" {
		t.Fatal(who, e)
	}
	if _, e = s.AdmitReviewedDiscard(ctx, r); !errors.Is(e, ErrRevoked) {
		t.Fatal("actor reactivated", e)
	}
}
