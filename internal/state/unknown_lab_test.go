//go:build boxweave_lab

package state

import (
	"context"
	"database/sql"
	"errors"
	"strings"
	"testing"
	"time"
)

func labFixtureDigest(t *testing.T, s *Store, project string) string {
	t.Helper()
	tx, e := s.db.BeginTx(t.Context(), &sql.TxOptions{ReadOnly: true})
	mustUnknownTest(t, e)
	defer tx.Rollback()
	l, e := readMaintenanceLedger(t.Context(), tx, project)
	mustUnknownTest(t, e)
	return l.ObservationDigest()
}
func labFixtureReview(t *testing.T, s *Store, q LabFixtureScope, empty bool) error {
	t.Helper()
	tx, e := s.db.BeginTx(t.Context(), &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return e
	}
	defer tx.Rollback()
	return labFreshFixtureTx(t.Context(), tx, q, empty)
}

func TestUnknownLabFreshEnrollmentAndSeparateEntrypoints(t *testing.T) {
	ctx := t.Context()
	s := newStore(t)
	_, tok, e := s.IssueToken(ctx, time.Hour)
	mustUnknownTest(t, e)
	q := LabFixtureScope{Project: "user-1001", ActorID: tok.ID, TokenID: tok.ID}
	q.LedgerSHA256 = labFixtureDigest(t, s, q.Project)
	mustUnknownTest(t, labFixtureReview(t, s, q, true))
	// Enroll before this factory creates its own independent temporary
	// fixtures; all of this remains an isolated source database.
	q.EnrolledNS = time.Now().UnixNano()
	q.EnrollmentSHA256 = strings.Repeat("a", 64)
	_, first, _ := n3ScopedOwnedFixtureWithActor(t, s, tok.ID)
	q.BoxUUID = first.UUID
	mustUnknownTest(t, s.db.QueryRow("SELECT id FROM operations WHERE layer=? AND action='box_create' AND box_uuid=?", q.Project, q.BoxUUID).Scan(&q.CreateID))
	q.LedgerSHA256 = labFixtureDigest(t, s, q.Project)
	if e = labFixtureReview(t, s, q, true); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("existing scope enrolled", e)
	}
	mustUnknownTest(t, labFixtureReview(t, s, q, false))
	for _, mode := range []string{"wrong-create", "foreign", "stale", "wrong-actor", "later-enrollment", "wrong-salt", "expired", "unsafe-action", "invalid-reason"} {
		t.Run(mode, func(t *testing.T) {
			bad := LabUnknownInput{Scope: q, Action: "box_start", Key: "test-lab-negative-" + mode, Reason: "TEST_FIXTURE"}
			switch mode {
			case "wrong-create":
				bad.Scope.CreateID = strings.Repeat("c", 32)
			case "foreign":
				bad.Scope.Project = "user-1002"
			case "stale":
				bad.Scope.LedgerSHA256 = strings.Repeat("b", 64)
			case "wrong-actor":
				bad.Scope.ActorID = strings.Repeat("b", 32)
			case "later-enrollment":
				bad.Scope.EnrolledNS = time.Now().UnixNano()
			case "wrong-salt":
				bad.Scope.EnrollmentSHA256 = "invalid"
			case "expired":
				bad.Scope.EnrolledNS = time.Now().Add(-2 * time.Hour).UnixNano()
			case "unsafe-action":
				bad.Action = "box_delete"
			case "invalid-reason":
				bad.Reason = "unsafe reason"
			}
			if r, e := s.InjectLabCLIUnknown(ctx, bad); e == nil {
				t.Fatal("unexpected admission", r)
			}
			var n int
			mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operations WHERE key_digest=?", digest(bad.Key)).Scan(&n))
			if n != 0 {
				t.Fatal("refusal changed operations")
			}
		})
	}
	in := LabUnknownInput{Scope: q, Action: "box_start", Key: "test-lab-cli-original", Reason: "TEST_CLI"}
	firstReceipt, e := s.InjectLabCLIUnknown(ctx, in)
	mustUnknownTest(t, e)
	if firstReceipt.State != "UNKNOWN" || firstReceipt.NativeOperationID != "" || firstReceipt.ErrorClass != syntheticUnknownClass {
		t.Fatal(firstReceipt)
	}
	incident, e := s.ReadUnknownIncident(ctx, q.Project, firstReceipt.ID)
	mustUnknownTest(t, e)
	if incident.Source != unknownSourceCLI || incident.Reason != in.Reason || incident.Synthetic == nil || !*incident.Synthetic {
		t.Fatal(incident)
	}
	in.Scope.LedgerSHA256 = labFixtureDigest(t, s, q.Project)
	replay, e := s.InjectLabCLIUnknown(ctx, in)
	mustUnknownTest(t, e)
	if !replay.Duplicate || replay.ID != firstReceipt.ID || replay.TrackingID != firstReceipt.TrackingID {
		t.Fatal(replay)
	}
	if _, e = s.InjectLabDeveloperUnknown(ctx, in); !errors.Is(e, ErrConflict) {
		t.Fatal("source collision", e)
	}
	changed := in
	changed.Reason = "CHANGED"
	if _, e = s.InjectLabCLIUnknown(ctx, changed); !errors.Is(e, ErrConflict) {
		t.Fatal("reason collision", e)
	}
	second, e := s.OwnedBox(ctx, q.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	in.Scope.BoxUUID = second.UUID
	mustUnknownTest(t, s.db.QueryRow("SELECT id FROM operations WHERE layer=? AND action='box_create' AND box_uuid=?", q.Project, second.UUID).Scan(&in.Scope.CreateID))
	in.Action = "box_restart"
	in.Key = "test-lab-developer-original"
	in.Reason = "TEST_DEV"
	dev, e := s.InjectLabDeveloperUnknown(ctx, in)
	mustUnknownTest(t, e)
	incident, e = s.ReadUnknownIncident(ctx, q.Project, dev.ID)
	mustUnknownTest(t, e)
	if dev.ID == firstReceipt.ID || dev.NativeOperationID != "" || incident.Source != unknownSourceDev || incident.Synthetic == nil || !*incident.Synthetic {
		t.Fatal(dev, incident)
	}
	for _, id := range []string{dev.ID, firstReceipt.ID} {
		var n int
		mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operation_events WHERE operation_id=? AND state IN ('DISPATCHING','VERIFYING','RUNNING')", id).Scan(&n))
		if n != 0 {
			t.Fatal("synthetic dispatch invented")
		}
		nav, e := s.ReadRecoveryNavigation(ctx, q.Project, id)
		mustUnknownTest(t, e)
		if nav.ClaimProtection != "RETAINED" {
			t.Fatal(nav)
		}
	}
	in.Scope.LedgerSHA256 = labFixtureDigest(t, s, q.Project)
	mustUnknownTest(t, s.RevokeToken(context.Background(), tok.ID))
	if _, e = s.InjectLabDeveloperUnknown(ctx, in); !errors.Is(e, ErrRevoked) {
		t.Fatal("revoked replay accepted", e)
	}
}
