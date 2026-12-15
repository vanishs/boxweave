package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"reflect"
	"strings"
	"testing"
	"time"
)

// This is a deliberately synthetic nonempty ledger fixture. All credential
// values are generated locally by the test and are never emitted. Domain
// rows below exercise storage preservation, not native-effect verification.
func TestSchemaMigrationPreservesEveryHistoricalTableAndReplay(t *testing.T) {
	ctx := context.Background()
	s := newHistoricalSchema8Store(t)
	owner := labelFixtureBox(t, s, "user-1001", 101)
	retired := labelFixtureBox(t, s, owner.Project, 102)
	activeRaw, active, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	revokedRaw, revoked, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	expiredRaw, expired, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.RevokeToken(ctx, revoked.ID); err != nil {
		t.Fatal(err)
	}
	exec := func(q string, args ...any) {
		t.Helper()
		if _, err := s.db.ExecContext(ctx, q, args...); err != nil {
			t.Fatal(err)
		}
	}
	exec("UPDATE credentials SET expires_at=1 WHERE id=?", expired.ID)
	admission := Admission{Layer: owner.Project, ActorID: active.ID, TokenID: active.ID, Key: "historical-replay-fixture-001", Action: "test", SafeIntent: []byte(`{"purpose":"original bytes"}`), RequestID: "original", WorkRef: "fixture-work", AgentRef: "fixture-agent", BoxUUID: owner.UUID, Incarnation: owner.Incarnation}
	original, err := s.AdmitScoped(ctx, admission)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.CancelQueued(ctx, owner.Project, original.ID); err != nil {
		t.Fatal(err)
	}
	// A second settled original gives the transfer range a distinct FK.
	a2 := admission
	a2.Key = "historical-replay-fixture-002"
	a2.RequestID = "second"
	other, err := s.AdmitScoped(ctx, a2)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.CancelQueued(ctx, owner.Project, other.ID); err != nil {
		t.Fatal(err)
	}
	exec("UPDATE owned_boxes SET state='DELETED',deleted_by_operation_id=?,deleted_at=123 WHERE uuid=?", other.ID, retired.UUID)
	exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,1,'fixture','reviewed',?)", original.ID, strings.Repeat("a", 64))
	exec("INSERT INTO exec_outputs(operation_id,stdout_path,stderr_path,exit_code,truncation,observed_at) VALUES(?,'fixture-out','',0,0,1)", original.ID)
	exec("INSERT INTO exec_output_gc(operation_id,stream,project,box_uuid,incarnation,name,native_operation_id,path,state,claimed_at,decided_at) VALUES(?,'stdout',?,?,?,?,?,'fixture-out','EXPIRED',1,2)", original.ID, owner.Project, owner.UUID, owner.Incarnation, owner.Name, "fixture-native")
	exec("INSERT INTO exec_output_gc_audit(operation_id,stream,at,event) VALUES(?,'stdout',2,'EXPIRED')", original.ID)
	exec("UPDATE oauth_config SET public_origin='https://fixture.invalid',epoch=4 WHERE id=1")
	exec("INSERT INTO oauth_clients VALUES('fixture-client','fixture','[]',1)")
	exec("INSERT INTO oauth_pending VALUES('pending','fixture-client','https://fixture.invalid/callback','challenge','https://fixture.invalid/mcp','state',1)")
	exec("INSERT INTO oauth_codes VALUES('code','fixture-client','https://fixture.invalid/callback','challenge','https://fixture.invalid/mcp',1)")
	exec("INSERT INTO oauth_grants VALUES('fixture-grant','fixture-client','https://fixture.invalid/mcp',4,1,1)")
	exec("INSERT INTO oauth_access VALUES(?,'fixture-grant')", revoked.ID)
	exec("INSERT INTO oauth_refresh VALUES('refresh','fixture-grant',1)")
	exec("INSERT INTO oauth_attempts VALUES(1,'fixture')")
	exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,'fixture-retained-claim')", original.ID, owner.Project)
	exec("INSERT INTO network_bindings VALUES(?,?,?,'eth0','fixture-bridge','fixture-acl','02:00:00:00:00:01','192.0.2.10','','PINNED',1)", owner.Project, owner.UUID, owner.Incarnation)
	exec("INSERT INTO network_address_fences VALUES('fixture-bridge','ipv4','192.0.2.10',?,?,?,'RESERVED',?,1)", owner.Project, owner.UUID, owner.Incarnation, original.ID)
	exec("INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status,operation_id,last_verified_operation_id) VALUES(?,?,?,?,?,0,'REVOKED',?,?)", owner.Project, owner.UUID, owner.Incarnation, retired.UUID, retired.Incarnation, original.ID, original.ID)
	exec("INSERT INTO forward_claims VALUES('fixture-forward',?,?,?,'fixture-device','tcp','127.0.0.1',12345,80,'192.0.2.10','REVOKED',?)", owner.Project, owner.UUID, owner.Incarnation, original.ID)
	sha := strings.Repeat("b", 64)
	exec("INSERT INTO file_transfers(begin_operation_id,stage_id,total_bytes,sha256,chunk_bytes,max_range_attempts,expires_at,state,stage_released) VALUES(?,?,1,?,1,2,1,'EXPIRED',1)", original.ID, strings.Repeat("c", 32), sha)
	exec("INSERT INTO file_transfer_ranges VALUES(?,?,0,1,?,'FAILED_NO_EFFECT')", original.ID, other.ID, sha)
	// Ensure future sequence allocation is covered, even if no live row has
	// that maximum. This modifies only a test fixture.
	exec("UPDATE sqlite_sequence SET seq=seq+100 WHERE name='operation_events'")
	verify := func() {
		t.Helper()
		if got, err := s.VerifyToken(ctx, activeRaw); err != nil || got.ID != active.ID {
			t.Fatal("active synthetic credential not preserved", err)
		}
		for _, raw := range []string{revokedRaw, expiredRaw} {
			if _, err := s.VerifyToken(ctx, raw); !errors.Is(err, ErrRevoked) {
				t.Fatal("revoked or expired synthetic credential accepted", err)
			}
		}
		got, err := s.Replay(ctx, admission)
		if err != nil || got.ID != original.ID || got.TrackingID != original.TrackingID || got.State != "CANCELLED" || !got.Duplicate {
			t.Fatal("original replay changed", err)
		}
		different := admission
		different.SafeIntent = []byte(`{"purpose":"different"}`)
		if _, err := s.Replay(ctx, different); !errors.Is(err, ErrConflict) {
			t.Fatal("changed intent replay accepted", err)
		}
	}
	verify()
	ddl, _ := schemaV8()
	tables := make([]string, 0, len(ddl)+1)
	for _, q := range ddl {
		tables = append(tables, strings.Fields(q)[2])
	}
	tables = append(tables, "sqlite_sequence")
	// An independent table-by-table witness is deliberately separate from
	// the edge projection. Check coverage as well as migration equivalence.
	snapshot := func() map[string]string {
		t.Helper()
		out := map[string]string{}
		if err := labelTx(t, s, func(tx *sql.Tx) error {
			for _, table := range tables {
				var n int
				if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM "+table).Scan(&n); err != nil {
					return err
				}
				if n == 0 {
					return fmt.Errorf("fixture did not cover %s", table)
				}
				if table == "schema_version" {
					continue
				}
				h := sha256.New()
				if err := migrationHashTable(ctx, tx, h, table, new(migrationWitnessBudget), 0); err != nil {
					return err
				}
				out[table] = hex.EncodeToString(h.Sum(nil))
			}
			return nil
		}); err != nil {
			t.Fatal(err)
		}
		return out
	}
	before := snapshot()
	var sealed string
	if err := labelTx(t, s, func(tx *sql.Tx) error { var err error; sealed, err = boxLabelMigrationDigestTx(ctx, tx, 8); return err }); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, sealed) }); err != nil {
		t.Fatal(err)
	}
	after := snapshot()
	if len(before) != 25 || !reflect.DeepEqual(before, after) {
		t.Fatal("historical table contents changed")
	}
	verify()
	var n int
	if err := s.db.QueryRow("SELECT count(*) FROM box_labels").Scan(&n); err != nil || n != 0 {
		t.Fatal("unexpected inherited labels", err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, sealed) }); err != nil {
		t.Fatal("already-committed resume failed", err)
	}
	route, err := exampleRoute(9, 8)
	if err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return applyVerifiedSchemaRouteTx(ctx, tx, route, exampleSchemaDefinitionFor, examplePairs())
	}); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(before, snapshot()) {
		t.Fatal("historical table contents changed on Down")
	}
	verify()
	// The production UNKNOWN edge must preserve the same independent,
	// nonempty historical-table oracle; the labels example is not proof
	// for the active product migration.
	product, err := historicalSchemaCatalog().route(8, 9)
	if err != nil || len(product) != 1 {
		t.Fatal(product, err)
	}
	var productSeal string
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		var e error
		productSeal, e = historicalSchemaCatalog().digestTx(ctx, tx, product[0], 8)
		return e
	}); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, product[0], productSeal) }); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(before, snapshot()) {
		t.Fatal("production migration changed historical tables")
	}
	verify()
	for _, table := range []string{"unknown_incidents", "unknown_closures"} {
		var n int
		if e := s.db.QueryRow("SELECT count(*) FROM " + table).Scan(&n); e != nil || n != 0 {
			t.Fatal(table, n, e)
		}
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, product[0], productSeal) }); err != nil {
		t.Fatal(err)
	}
	reverse, err := historicalSchemaCatalog().route(9, 8)
	if err != nil {
		t.Fatal(err)
	}
	var reverseSeal string
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		var e error
		reverseSeal, e = historicalSchemaCatalog().digestTx(ctx, tx, reverse[0], 9)
		return e
	}); err != nil {
		t.Fatal(err)
	}
	if reverseSeal != productSeal {
		t.Fatal("reverse preservation seal changed")
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, reverse[0], reverseSeal) }); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(before, snapshot()) {
		t.Fatal("reverse changed historical tables")
	}
	verify()
	if err := labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, reverse[0], reverseSeal) }); err != nil {
		t.Fatal(err)
	}
	t.Log("covered all 25 historical tables and sqlite_sequence in demo and product round trip; live/revoked/expired auth and original replay preserved")
}
