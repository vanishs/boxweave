package state

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestVerificationObservationRetainsOriginalAndRedacts(t *testing.T) {
	for _, tc := range []struct {
		name, detail, domain string
	}{
		{"native-failed", "VERIFY_NATIVE_TERMINAL_FAILURE", "NATIVE_TERMINAL_FAILURE"},
		{"missing-receipt", "VERIFY_NATIVE_RECEIPT_UNAVAILABLE", "NATIVE_OBSERVATION"},
		{"lifecycle-ledger", "VERIFY_LIFECYCLE_LEDGER_UNVERIFIED", "LIFECYCLE_LEDGER"},
		{"poststate", "VERIFY_REQUESTED_POSTSTATE_MISMATCH", "POSTCONDITION"},
		{"create-root-call", "VERIFY_CREATE_ROOT_CALL_UNVERIFIED", "ROOT_OUTCOME_UNVERIFIED"},
		{"create-root-receipt", "VERIFY_CREATE_ROOT_RECEIPT_UNVERIFIED", "ROOT_OUTCOME_UNVERIFIED"},
		{"create-child-start", "VERIFY_CREATE_START_TERMINAL_FAILURE", "NATIVE_TERMINAL_FAILURE"},
		{"create-final-durability", "VERIFY_CREATE_FINAL_DURABILITY_UNVERIFIED", "SQLITE_DURABILITY"},
		{"untrusted-detail", "private-test-canary", ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx := context.Background()
			s := newStore(t)
			_, token, err := s.IssueToken(ctx, time.Hour)
			if err != nil {
				t.Fatal(err)
			}
			a := Admission{
				Layer: "diagnostic-test", ActorID: token.ID, TokenID: token.ID,
				Key: "diagnostic-original-update-001", RequestID: "original",
				Action: "box_update", ResourceKey: "box:diagnostic",
				BoxUUID: "fixture-uuid", Incarnation: "fixture-uuid",
				SafeIntent: []byte(`{"box_id":"fixture-uuid","cpu":2}`),
			}
			r, err := s.AdmitScoped(ctx, a)
			if err != nil {
				t.Fatal(err)
			}
			dispatches := 0
			effect := func(context.Context) (string, error) {
				dispatches++
				return "original-native-id", nil
			}
			verify := func(context.Context) error {
				return VerificationObservation{Reason: tc.detail, Cause: errors.New("private-test-canary")}
			}
			w := Worker{Store: s}
			w.Execute(r.ID, effect, verify)
			w.Execute(r.ID, effect, verify)
			got, err := s.Get(ctx, r.ID)
			if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "POSTCONDITION_UNVERIFIED" ||
				got.NativeOperationID != "original-native-id" || got.TrackingID != r.TrackingID || dispatches != 1 {
				t.Fatalf("original changed: %+v, %v, dispatches=%d", got, err, dispatches)
			}
			wantDetail := tc.detail
			if tc.domain == "" {
				wantDetail = got.ErrorClass
			}
			var stored string
			if err := s.db.QueryRowContext(ctx, "SELECT safe_detail FROM operation_events WHERE operation_id=? AND state='UNKNOWN' ORDER BY seq DESC LIMIT 1", r.ID).Scan(&stored); err != nil || stored != wantDetail {
				t.Fatalf("wrong event detail: %q / %v", stored, err)
			}
			if domain := s.ReadVerificationCause(ctx, a.Layer, got); domain != tc.domain {
				t.Fatalf("cause=%q want=%q", domain, tc.domain)
			}
			stale := got
			stale.UpdatedAt--
			if s.ReadVerificationCause(ctx, a.Layer, stale) != "" || s.ReadVerificationCause(ctx, "foreign-project", got) != "" {
				t.Fatal("foreign or stale receipt disclosed verification cause")
			}
			again, err := s.Replay(ctx, a)
			if err != nil || !again.Duplicate || again.ID != r.ID || again.State != "UNKNOWN" {
				t.Fatalf("original replay changed: %+v %v", again, err)
			}
			a.Key = "diagnostic-new-update-002"
			if _, err := s.AdmitScoped(ctx, a); !errors.Is(err, ErrResourceLocked) {
				t.Fatalf("UNKNOWN claim was not retained: %v", err)
			}
		})
	}
}
