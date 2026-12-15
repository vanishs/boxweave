package state

import (
	"database/sql"
	"strings"
	"testing"
)

func TestProductSchemaDowngradeRefusesUnknownHistory(t *testing.T) {
	for _, mode := range []string{"typed-original", "missing-typed-row", "legacy-generic-release", "closure-marker", "synthetic-marker-only", "synthetic-class-only"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, actor := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
			if mode == "typed-original" || mode == "missing-typed-row" {
				migrateUnknownFixture(t, s)
			}
			a := unknownPowerAdmission(box, actor, "downgrade-provenance-"+mode)
			r, e := s.AdmitScoped(ctx, a)
			mustUnknownTest(t, e)
			mustUnknownTest(t, s.Claim(ctx, r.ID))
			mustUnknownTest(t, s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
			if mode != "typed-original" && mode != "missing-typed-row" {
				migrateUnknownFixture(t, s)
			}
			switch mode {
			case "missing-typed-row":
				_, e = s.db.Exec("DELETE FROM unknown_incidents WHERE operation_id=?", r.ID)
				mustUnknownTest(t, e)
			case "legacy-generic-release":
				_, e = s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,1,'fixture','RELEASED',?)", r.ID, strings.Repeat("a", 64))
				mustUnknownTest(t, e)
			case "synthetic-marker-only":
				_, e = s.db.Exec("INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,1,'UNKNOWN',?)", r.ID, syntheticFixtureReviewMarker+strings.Repeat("a", 64))
				mustUnknownTest(t, e)
			case "synthetic-class-only":
				_, e = s.db.Exec("UPDATE operations SET error_class=? WHERE id=?", syntheticUnknownClass, r.ID)
				mustUnknownTest(t, e)
			case "closure-marker":
				_, e = s.db.Exec("INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,1,'UNKNOWN',?)", r.ID, localClosureEvent)
				mustUnknownTest(t, e)
			}
			snap := &DiagnosticSnapshot{store: s}
			if e := snap.CheckUnknownDowngradeCompatibility(ctx); e == nil || !strings.Contains(e.Error(), "DOWNGRADE_UNKNOWN_HISTORY_NOT_REPRESENTABLE") {
				t.Fatal(e)
			}
			route, e := historicalSchemaCatalog().route(9, 8)
			mustUnknownTest(t, e)
			if e := labelTx(t, s, func(tx *sql.Tx) error {
				return historicalSchemaCatalog().applyTx(ctx, tx, route[0], strings.Repeat("b", 64))
			}); e == nil || !strings.Contains(e.Error(), "DOWNGRADE_UNKNOWN_HISTORY_NOT_REPRESENTABLE") {
				t.Fatal(e)
			}
			var v, n int
			mustUnknownTest(t, s.db.QueryRow("SELECT version FROM schema_version").Scan(&v))
			mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=?", r.ID).Scan(&n))
			if v != 9 || n != 1 {
				t.Fatal(v, n)
			}
			replay, e := s.AdmitScoped(ctx, a)
			mustUnknownTest(t, e)
			if !replay.Duplicate || replay.ID != r.ID || replay.State != "UNKNOWN" {
				t.Fatal(replay)
			}
		})
	}
}
