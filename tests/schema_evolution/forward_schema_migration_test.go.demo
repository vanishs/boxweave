package state

import (
	"context"
	"database/sql"
	"os"
	"path/filepath"
	"testing"
)

func TestForwardSchemaMigrationReadOnlyEndpoints(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	s, err := historicalSchema8Fixture(t, path, true)
	if err != nil {
		t.Fatal(err)
	}
	route, err := ForwardSchemaRoute(8, 9)
	if err != nil || len(route) != 1 {
		t.Fatal(route, err)
	}
	step := route[0]
	var sealed string
	if err := labelTx(t, s, func(tx *sql.Tx) error { var err error; sealed, err = boxLabelMigrationDigestTx(ctx, tx, 8); return err }); err != nil {
		t.Fatal(err)
	}
	if err := s.Close(); err != nil {
		t.Fatal(err)
	}
	read := func(version int) string {
		t.Helper()
		snap, err := OpenForwardSchemaSnapshot(ctx, path, version)
		if err != nil {
			t.Fatal(err)
		}
		defer snap.Close()
		if _, err := snap.store.db.Exec("UPDATE schema_version SET version=7"); err == nil {
			t.Fatal("snapshot accepted write")
		}
		actual, err := snap.ForwardMigrationDigest(ctx, step, version)
		if err != nil {
			t.Fatal(err)
		}
		bad := step
		bad.ID = "foreign-step"
		if _, err := snap.ForwardMigrationDigest(ctx, bad, version); err == nil {
			t.Fatal("unregistered route accepted")
		}
		return actual
	}
	refuse := func(version int) {
		t.Helper()
		if snap, err := OpenForwardSchemaSnapshot(ctx, path, version); err == nil {
			snap.Close()
			t.Fatal("wrong exact version accepted")
		}
		if db, err := OpenForwardNetworkAuditReadOnly(path, version); err == nil {
			db.Close()
			t.Fatal("wrong exact audit version accepted")
		}
	}
	audit := func(version int) {
		t.Helper()
		db, err := OpenForwardNetworkAuditReadOnly(path, version)
		if err != nil {
			t.Fatal(err)
		}
		defer db.Close()
		if !db.IsNetworkAuditReadOnly() {
			t.Fatal("missing read-only audit identity")
		}
		if _, err := db.db.Exec("UPDATE schema_version SET version=7"); err == nil {
			t.Fatal("audit accepted write")
		}
	}
	if read(8) != sealed {
		t.Fatal("source witness changed")
	}
	audit(8)
	refuse(9)
	refuse(7)
	// All ordinary readers refuse the old version before migration.
	for _, open := range []func(string) (*Store, error){Open, OpenNetworkAuditReadOnly} {
		if db, err := open(path); err == nil {
			db.Close()
			t.Fatal("ordinary reader accepted old schema")
		}
	}
	if snap, err := OpenDiagnosticSnapshot(ctx, path); err == nil {
		snap.Close()
		t.Fatal("ordinary snapshot accepted old schema")
	}
	s, err = historicalSchema8Fixture(t, path, false)
	if err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, sealed) }); err != nil {
		t.Fatal(err)
	}
	if err := s.Close(); err != nil {
		t.Fatal(err)
	}
	if read(9) != sealed {
		t.Fatal("target witness changed")
	}
	audit(9)
	refuse(8)
	for _, open := range []func(string) (*Store, error){Open, OpenNetworkAuditReadOnly} {
		db, err := open(path)
		if err != nil {
			t.Fatal("current reader refused migrated target", err)
		}
		db.Close()
	}
	snap, err := OpenDiagnosticSnapshot(ctx, path)
	if err != nil {
		t.Fatal(err)
	}
	snap.Close()
}
