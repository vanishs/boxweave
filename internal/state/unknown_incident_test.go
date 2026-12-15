package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
	"testing"
)

func migrateUnknownFixture(t *testing.T, s *Store) {
	t.Helper()
	ctx := t.Context()
	route, e := historicalSchemaCatalog().plan(8, 9)
	if e != nil {
		t.Fatal(e)
	}
	if e = labelTx(t, s, func(tx *sql.Tx) error {
		return applyVerifiedSchemaRouteTx(ctx, tx, route, schemaDefinitionFor, historicalSchemaCatalog().pairs)
	}); e != nil {
		t.Fatal(e)
	}
	if v, e := s.Schema(ctx); e != nil || v != 9 {
		t.Fatal(v, e)
	}
}
func unknownPowerAdmission(box OwnedBox, token, key string) Admission {
	raw, _ := json.Marshal(struct {
		BoxID string `json:"box_id"`
	}{box.UUID})
	return Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: key, RequestID: key, Action: "box_start", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw}
}

// Source-only enrollment: the fixture factory owns this temporary store
// and created the Box itself. This helper is never built into a CLI/server.
func unknownSourceFixturePermit(t *testing.T, s *Store, a Admission) *unknownFixturePermit {
	t.Helper()
	var create string
	mustUnknownTest(t, s.db.QueryRow("SELECT id FROM operations WHERE layer=? AND action='box_create' AND state='SUCCEEDED' AND box_uuid=? AND incarnation=?", a.Layer, a.BoxUUID, a.Incarnation).Scan(&create))
	return &unknownFixturePermit{store: s, project: a.Layer, uuid: a.BoxUUID, incarnation: a.Incarnation, resource: a.ResourceKey, reviewSHA256: strings.Repeat("a", 64), createID: create, actorID: a.ActorID, tokenID: a.TokenID}
}

func mustUnknownTest(t *testing.T, e error) {
	t.Helper()
	if e != nil {
		t.Fatal(e)
	}
}

func TestUnknownCurrentReplayAndSystemWriters(t *testing.T) {
	ctx := t.Context()
	s, first, token := n3ScopedOwnedFixture(t)
	a := unknownPowerAdmission(first, token, "unknown-v9-historical-original")
	old, e := s.AdmitScoped(ctx, a)
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, old.ID))
	mustUnknownTest(t, s.Unknown(ctx, old.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
	before, _, e := s.ReadReviewedRecoveryEvidence(ctx, first.Project, old.ID, "SCOPED_V2")
	mustUnknownTest(t, e)
	after, _, e := s.ReadReviewedRecoveryEvidence(ctx, first.Project, old.ID, "SCOPED_V2")
	mustUnknownTest(t, e)
	if before.Digest != after.Digest || after.Incident.Source != unknownSourceSystem || after.Incident.Synthetic == nil || *after.Incident.Synthetic {
		t.Fatal("current original changed")
	}
	replay, e := s.AdmitScoped(ctx, a)
	mustUnknownTest(t, e)
	if !replay.Duplicate || replay.ID != old.ID || replay.State != "UNKNOWN" || replay.TrackingID != old.TrackingID {
		t.Fatal(replay)
	}
	if route, e := planSchemaMigration(10, 9); e == nil {
		t.Fatal("pre-baseline downgrade accepted", route)
	}
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	b := unknownPowerAdmission(second, token, "unknown-v9-system-worker")
	r, e := s.AdmitScoped(ctx, b)
	mustUnknownTest(t, e)
	Worker{Store: s}.Execute(r.ID, func(context.Context) (string, error) { return "", errors.New("native receipt missing") }, func(context.Context) error { return nil })
	p, e := s.ReadUnknownIncident(ctx, first.Project, r.ID)
	mustUnknownTest(t, e)
	if p.Source != unknownSourceSystem || p.Reason != "NATIVE_OUTCOME_AMBIGUOUS" || p.Synthetic == nil || *p.Synthetic {
		t.Fatal(p)
	}
	c := unknownPowerAdmission(third, token, "unknown-v9-restart-original")
	restart, e := s.AdmitScoped(ctx, c)
	mustUnknownTest(t, e)
	mustUnknownTest(t, s.Claim(ctx, restart.ID))
	_, e = s.Recover(ctx)
	mustUnknownTest(t, e)
	p, e = s.ReadUnknownIncident(ctx, first.Project, restart.ID)
	mustUnknownTest(t, e)
	if p.Source != unknownSourceSystem || p.Reason != "PROCESS_RESTART_OR_LOST_ACK" || p.Synthetic == nil || *p.Synthetic {
		t.Fatal(p)
	}
	// Provenance is evidence, not a replacement for the existing class.
	r, e = s.Get(ctx, r.ID)
	mustUnknownTest(t, e)
	if r.State != "UNKNOWN" || r.ErrorClass != "NATIVE_OUTCOME_AMBIGUOUS" {
		t.Fatal(r)
	}
	// Missing expected row is not reinterpreted as a legacy incident.
	_, e = s.db.Exec("DELETE FROM unknown_incidents WHERE operation_id=?", r.ID)
	mustUnknownTest(t, e)
	if _, e = s.ReadUnknownIncident(ctx, first.Project, r.ID); !errors.Is(e, ErrDiagnosticInvalid) {
		t.Fatal(e)
	}
}

func TestUnknownCurrentSyntheticClosureAndIntegrity(t *testing.T) {
	for _, mode := range []string{"cli", "dev", "missing-witness", "changed-native", "changed-ledger", "missing-audit", "missing-event", "commit-cut", "invalid-reason", "wrong-fixture", "revoked", "v8-refusal"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, token := n3ScopedOwnedFixture(t)
			if mode == "v8-refusal" {
				// Exact old store refusal is independently covered by
				// TestEndpointExactHistoricalRefusal. Exercise missing
				// current provenance contract without legacy operational SQL.
				_, e := s.db.Exec("UPDATE schema_version SET version=8")
				mustUnknownTest(t, e)
			}
			a := unknownPowerAdmission(box, token, "unknown-v9-synthetic-original")
			permit := unknownSourceFixturePermit(t, s, a)
			reason := "TEST_MISSING_ACK"
			if mode == "invalid-reason" {
				reason = "not a safe reason"
			}
			if mode == "wrong-fixture" {
				permit.uuid = "11111111-1111-4111-8111-000000000003"
			}
			if mode == "revoked" {
				mustUnknownTest(t, s.RevokeToken(ctx, token))
			}
			inject := s.injectCLIUnknown
			want := unknownSourceCLI
			if mode == "dev" {
				inject = s.injectDeveloperUnknown
				want = unknownSourceDev
			}
			r, e := inject(ctx, a, permit, reason)
			if mode == "invalid-reason" || mode == "wrong-fixture" || mode == "revoked" || mode == "v8-refusal" {
				if e == nil {
					t.Fatal("unsafe injection accepted", r)
				}
				var n int
				mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operations WHERE key_digest=?", digest(a.Key)).Scan(&n))
				if n != 0 {
					t.Fatal("partial original")
				}
				return
			}
			mustUnknownTest(t, e)
			if r.State != "UNKNOWN" || r.NativeOperationID != "" || r.ErrorClass != syntheticUnknownClass {
				t.Fatal(r)
			}
			p, e := s.ReadUnknownIncident(ctx, box.Project, r.ID)
			mustUnknownTest(t, e)
			if p.Source != want || p.Reason != reason || p.Synthetic == nil || !*p.Synthetic {
				t.Fatal(p)
			}
			again, e := inject(ctx, a, permit, reason)
			mustUnknownTest(t, e)
			if !again.Duplicate || again.ID != r.ID || again.TrackingID != r.TrackingID {
				t.Fatal(again)
			}
			if _, e = inject(ctx, a, permit, "CHANGED_REASON"); !errors.Is(e, ErrConflict) {
				t.Fatal("changed reason", e)
			}
			other := s.injectDeveloperUnknown
			if mode == "dev" {
				other = s.injectCLIUnknown
			}
			if _, e = other(ctx, a, permit, reason); !errors.Is(e, ErrConflict) {
				t.Fatal("source spoof", e)
			}
			if _, e = s.AdmitScoped(ctx, a); !errors.Is(e, ErrConflict) {
				t.Fatal("normal admission reused synthetic key", e)
			}
			calls := 0
			Worker{Store: s}.Execute(r.ID, func(context.Context) (string, error) { calls++; return "unexpected", nil }, func(context.Context) error { return nil })
			if calls != 0 {
				t.Fatal("synthetic original dispatched")
			}
			_, e = s.Recover(ctx)
			mustUnknownTest(t, e)
			var n int
			mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operation_events WHERE operation_id=? AND state IN ('DISPATCHING','RUNNING','VERIFYING')", r.ID).Scan(&n))
			if n != 0 {
				t.Fatal("invented dispatch evidence")
			}
			next := a
			next.Key = "unknown-v9-new-operation"
			if _, e = s.AdmitScoped(ctx, next); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("synthetic original not protected", e)
			}
			// The fixture digest is a test-only stand-in for the separately
			// authorized native/Root stopped-idle observer; not a native result.
			target, e := s.ReadRecoveryTarget(ctx, box.Project, r.ID)
			mustUnknownTest(t, e)
			proof := RecoveryProof{Kind: RecoveryCloseLocal, Reason: ContainedLocalClosureReason, UUID: target.UUID, NativeID: target.NativeID, Fingerprint: strings.Repeat("c", 64), LifecycleBinding: target.LifecycleBinding}
			req, _ := d4Review(t, s, box.Project, r.ID, "SCOPED_V2", ReviewedLocalClosureLeaf, proof)
			if mode == "commit-cut" {
				_, e = s.db.Exec("CREATE TRIGGER unknown_v9_cut BEFORE INSERT ON unknown_closures BEGIN SELECT RAISE(ABORT,'fixture cut'); END")
				mustUnknownTest(t, e)
			}
			closed, e := s.CommitRecovery(ctx, req, target, proof)
			if mode == "commit-cut" {
				if e == nil {
					t.Fatal("partial closure", closed)
				}
				mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM recovery_audit WHERE operation_id=? AND decision='RELEASED'", r.ID).Scan(&n))
				if n != 0 {
					t.Fatal("partial release audit")
				}
				if _, e = s.AdmitScoped(ctx, next); !errors.Is(e, ErrResourceLocked) {
					t.Fatal(e)
				}
				return
			}
			mustUnknownTest(t, e)
			if closed.Disposition != "LOCAL_CLAIM_CLOSED" || closed.Receipt.ID == r.ID {
				t.Fatal(closed)
			}
			var linked string
			mustUnknownTest(t, s.db.QueryRow("SELECT recovery_id FROM unknown_closures WHERE operation_id=?", r.ID).Scan(&linked))
			if linked != closed.Receipt.ID {
				t.Fatal(linked)
			}
			post, e := s.ReadReviewedRecoveryPostcheck(ctx, req, closed)
			mustUnknownTest(t, e)
			if post.OriginalState != "UNKNOWN" || post.State != "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" {
				t.Fatal(post)
			}
			switch mode {
			case "missing-witness":
				_, e = s.db.Exec("DELETE FROM unknown_closures WHERE operation_id=?", r.ID)
			case "changed-native":
				_, e = s.db.Exec("UPDATE unknown_closures SET native_sha256=? WHERE operation_id=?", strings.Repeat("d", 64), r.ID)
			case "changed-ledger":
				_, e = s.db.Exec("UPDATE unknown_closures SET ledger_sha256=? WHERE operation_id=?", strings.Repeat("e", 64), r.ID)
			case "missing-audit":
				_, e = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_LOCAL_CLAIM_CLOSED'", r.ID)
			case "missing-event":
				_, e = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND safe_detail=?", r.ID, localClosureEvent)
			}
			mustUnknownTest(t, e)
			// Both the bounded Activity/Doctor blocker view and the original
			// navigation must agree with the actual admission predicate.
			activity, e := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "issues", BoxUUID: box.UUID, Limit: 50})
			mustUnknownTest(t, e)
			active, historical := false, false
			for _, issue := range activity.Issues {
				active = active || issue.OperationID == r.ID
			}
			for _, issue := range activity.History {
				historical = historical || issue.OperationID == r.ID
			}
			closedOK := mode == "cli" || mode == "dev"
			if active == closedOK || historical != closedOK {
				t.Fatalf("activity differs from protection: active=%v history=%v closed=%v", active, historical, closedOK)
			}
			_, ledger, e := s.ReadReviewedRecoveryEvidence(ctx, box.Project, r.ID, "SCOPED_V2")
			mustUnknownTest(t, e)
			doctorActive, doctorHistorical := false, false
			for _, op := range ledger.Active {
				doctorActive = doctorActive || op.ID == r.ID
			}
			for _, op := range ledger.HistorySample {
				doctorHistorical = doctorHistorical || op.ID == r.ID
			}
			if doctorActive != active || doctorHistorical != historical {
				t.Fatalf("Doctor differs from Activity: active=%v history=%v", doctorActive, doctorHistorical)
			}

			nav, e := s.ReadRecoveryNavigation(ctx, box.Project, r.ID)
			mustUnknownTest(t, e)
			if nav.UnknownIncident == nil || nav.UnknownIncident.Source != want || nav.UnknownIncident.Reason != reason || nav.UnknownIncident.Synthetic == nil || !*nav.UnknownIncident.Synthetic {
				t.Fatal(nav)
			}
			if mode != "cli" && mode != "dev" {
				if _, e = s.AdmitScoped(ctx, next); !errors.Is(e, ErrResourceLocked) {
					t.Fatal("damaged closure released claim", e)
				}
				nav, e := s.ReadRecoveryNavigation(ctx, box.Project, r.ID)
				mustUnknownTest(t, e)
				if nav.ClaimProtection != "RETAINED" {
					t.Fatal(nav)
				}
				return
			}
			fresh, e := s.AdmitScoped(ctx, next)
			mustUnknownTest(t, e)
			if fresh.ID == r.ID {
				t.Fatal(fresh)
			}
			Worker{Store: s}.Execute(fresh.ID, func(context.Context) (string, error) { return "dddddddd-dddd-4ddd-8ddd-dddddddddddd", nil }, func(context.Context) error { return nil })
			fresh, e = s.Get(ctx, fresh.ID)
			mustUnknownTest(t, e)
			if fresh.State != "SUCCEEDED" {
				t.Fatal(fresh)
			}
			again, e = inject(ctx, a, permit, reason)
			mustUnknownTest(t, e)
			if !again.Duplicate || again.State != "UNKNOWN" || again.ID != r.ID {
				t.Fatal(again)
			}
		})
	}
}
