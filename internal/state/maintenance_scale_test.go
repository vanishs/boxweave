package state

import (
	"context"
	"database/sql"
	"errors"
	"testing"
)

func TestP1MaintenanceMaterializedBeyondLegacyRows(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	const project = "user-1001"
	// Synthetic retained history only; no native authority is derived from these rows.
	statements := []string{
		`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<8200) INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) SELECT printf('%032x',i), 'user-1001',printf('old-%d',i),printf('%032x',i),'DELETED',i FROM n`,
		`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<8200) INSERT INTO forward_claims(forward_id,project,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,connect_type,connect_port,connect_address,connect_path,state) SELECT printf('%032x',i), 'user-1001',printf('%032x',i),printf('%032x',i),'proxy-old','tcp','127.0.0.1',i,'','tcp',80,'127.0.0.1','','REVOKED' FROM n`,
		`WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<8200) INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,box_uuid,incarnation,state,created_at,updated_at) SELECT printf('%032x',i),printf('%032x',i),printf('%032x',i),'user-1001','actor','token',printf('%032x',i),'box_exec','digest','{}','','','UNKNOWN',i,i FROM n`,
	}
	for _, q := range statements {
		if _, e := s.db.Exec(q); e != nil {
			t.Fatal(e)
		}
	}
	read := func(budget int64) (MaintenanceLedger, error) {
		tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
		if e != nil {
			return MaintenanceLedger{}, e
		}
		defer tx.Rollback()
		v, e := readMaintenanceLedgerBudget(ctx, tx, project, "", budget)
		if e != nil {
			return v, e
		}
		return v, tx.Commit()
	}
	const budget = 128 << 20
	first, e := read(budget)
	if e != nil || len(first.RetiredBoxes) != 8200 || len(first.Forwards) != 8200 || len(first.Originals) != 8200 || first.Retired != 8200 || first.Network.Unsettled != 8200 {
		t.Fatalf("incomplete: %d/%d/%d %v", len(first.RetiredBoxes), len(first.Forwards), len(first.Originals), e)
	}
	if len(first.HistorySHA256) != 64 {
		t.Fatal("missing complete digest")
	}
	again, e := read(budget)
	if e != nil || again.ObservationDigest() != first.ObservationDigest() {
		t.Fatal("unstable witness", e)
	}
	if _, e = s.db.Exec("UPDATE forward_claims SET listen_port=9000 WHERE forward_id=(SELECT max(forward_id) FROM forward_claims)"); e != nil {
		t.Fatal(e)
	}
	changed, e := read(budget)
	if e != nil || changed.ObservationDigest() == first.ObservationDigest() {
		t.Fatal("late forward change not bound", e)
	}
	limited, e := read(1 << 20)
	if !errors.Is(e, ErrDiagnosticBound) || len(limited.RetiredBoxes) != 0 || limited.HistorySHA256 != "" {
		t.Fatal("partial witness returned", e)
	}
}

func TestP1MaintenanceClaimProjectionParity(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	const project = "user-1001"
	const fixture = `INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,'user-1001','actor','token',?,?,'digest','{}','','',?,1,1)`
	cases := []struct {
		id, action, state       string
		released, dependent, gc bool
	}{
		{"11111111111111111111111111111111", "box_exec", "UNKNOWN", false, false, false},
		{"22222222222222222222222222222222", "box_exec", "UNKNOWN", true, false, false},
		{"33333333333333333333333333333333", "box_peer_set", "UNKNOWN", true, false, false},
		{"44444444444444444444444444444444", "endpoint_forward_create", "UNKNOWN", true, false, false},
		{"55555555555555555555555555555555", "box_delete", "UNKNOWN", true, true, false},
		{"66666666666666666666666666666666", "box_exec", "UNKNOWN", true, false, true},
		{"77777777777777777777777777777777", "box_exec", "RUNNING", false, false, false},
	}
	for _, c := range cases {
		if _, e := s.db.Exec(fixture, c.id, c.id, c.id, c.id, c.action, c.state); e != nil {
			t.Fatal(e)
		}
		if c.released {
			if _, e := s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,1,'test','RELEASED','test')", c.id); e != nil {
				t.Fatal(e)
			}
		}
		if c.dependent {
			if _, e := s.db.Exec("INSERT INTO operation_resource_claims VALUES(?,?,'delete-project:user-1001')", c.id, project); e != nil {
				t.Fatal(e)
			}
		}
		if c.gc {
			if _, e := s.db.Exec("INSERT INTO exec_output_gc(operation_id,stream,project,box_uuid,incarnation,name,native_operation_id,path,state,claimed_at) VALUES(?,'stdout',?,'b','i','n','native','/fixture','REVIEW_REQUIRED',1)", c.id, project); e != nil {
				t.Fatal(e)
			}
		}
	}
	snap := DiagnosticSnapshot{store: s}
	ledger, e := snap.ReadMaintenanceLedger(ctx, project)
	if e != nil {
		t.Fatal(e)
	}
	if len(ledger.Originals) != len(cases) {
		t.Fatal("missing originals")
	}
	for _, o := range ledger.Originals {
		nav, e := s.ReadRecoveryNavigation(ctx, project, o.ID)
		if e != nil || nav.ClaimProtection != o.ClaimProtection {
			t.Fatalf("%s: %s != %s, %v", o.ID, o.ClaimProtection, nav.ClaimProtection, e)
		}
	}
}
