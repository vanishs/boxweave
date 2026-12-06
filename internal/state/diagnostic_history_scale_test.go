package state

import (
	"context"
	"strings"
	"testing"
)

func TestP1DiagnosticHistoryBeyondLegacyLimits(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	tok := activityTestToken(t, s)
	rec := activityAdmit(t, s, tok, "user-1001", "p1-history-original-001", "box_exec", strings.Repeat("a", 32), "box:fixture")
	snap := DiagnosticSnapshot{store: s}
	small, err := snap.ReadOriginal(ctx, "user-1001", rec.ID)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.Exec(`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<100100)
 INSERT INTO operation_events(operation_id,at,state,safe_detail) SELECT ?,i,'ADMITTED','scale-fixture' FROM n`, rec.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.Exec(`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<1100)
 INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) SELECT ?,i,'fixture','OBSERVED','scale-fixture' FROM n`, rec.ID); err != nil {
		t.Fatal(err)
	}
	large, err := snap.ReadOriginal(ctx, "user-1001", rec.ID)
	if err != nil || large.Digest == small.Digest || len(large.Digest) != 64 {
		t.Fatal("large original", err)
	}
	again, err := snap.ReadOriginal(ctx, "user-1001", rec.ID)
	if err != nil || again.Digest != large.Digest {
		t.Fatal("unstable original", err)
	}
	before, err := snap.ReadMaintenanceLedger(ctx, "user-1001")
	if err != nil || len(before.HistorySHA256) != 64 {
		t.Fatal("large maintenance", err)
	}
	if _, err = s.db.Exec("UPDATE operation_events SET state='RUNNING' WHERE seq=(SELECT max(seq) FROM operation_events WHERE operation_id=?)", rec.ID); err != nil {
		t.Fatal(err)
	}
	changed, err := snap.ReadOriginal(ctx, "user-1001", rec.ID)
	if err != nil || changed.Digest == large.Digest {
		t.Fatal("late event not bound", err)
	}
	after, err := snap.ReadMaintenanceLedger(ctx, "user-1001")
	if err != nil || after.HistorySHA256 == before.HistorySHA256 {
		t.Fatal("late event not bound in maintenance", err)
	}
	if _, err = s.db.Exec("UPDATE recovery_audit SET evidence_digest='changed' WHERE seq=(SELECT max(seq) FROM recovery_audit WHERE operation_id=?)", rec.ID); err != nil {
		t.Fatal(err)
	}
	audit, err := snap.ReadOriginal(ctx, "user-1001", rec.ID)
	if err != nil || audit.Digest == changed.Digest {
		t.Fatal("late audit not bound", err)
	}
	final, err := snap.ReadMaintenanceLedger(ctx, "user-1001")
	if err != nil || final.HistorySHA256 == after.HistorySHA256 {
		t.Fatal("late audit not bound in maintenance", err)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	canceled, cancel := context.WithCancel(ctx)
	cancel()
	if digest, err := maintenanceHistoryWitness(canceled, tx, "user-1001"); err == nil || digest != "" {
		t.Fatal("canceled maintenance returned digest", err)
	}
	if original, err := readDiagnosticOriginalTx(canceled, tx, "user-1001", rec.ID); err == nil || original.Digest != "" {
		t.Fatal("canceled recovery returned digest", err)
	}
}
