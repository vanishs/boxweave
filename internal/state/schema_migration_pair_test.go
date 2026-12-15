package state

import (
	"context"
	"database/sql"
	"errors"
	"testing"
)

// The first pair retains the actual unpublished schema-nine DDL. The
// second is a minimal isolated table/index example for multi-edge tests.
// Neither is registered by an ordinary binary.
func examplePairs() []schemaMigrationPair {
	return []schemaMigrationPair{
		exampleV8V9Pair(),
		exampleV9V10Pair(),
	}
}

func exampleRoute(from, to int) ([]schemaMigrationStep, error) {
	pairs := examplePairs()
	return planSchemaRoute(from, to, []schemaMigrationEdge{pairs[0].edge, pairs[1].edge}, exampleSchema10For)
}

func TestSchemaMigrationPairedRoundTripAndRollback(t *testing.T) {
	ctx := context.Background()
	s := newHistoricalSchema8Store(t)
	const uuid = "10000000-0000-4000-8000-000000000001"
	if err := s.RegisterOwnedBox(ctx, uuid, "user-1001", "migration-box", uuid); err != nil {
		t.Fatal(err)
	}
	if p := historicalSchemaCatalog().pairs; len(p) != 1 || p[0].edge.id != unknownV8V9ID {
		t.Fatal("wrong historical fixture registry")
	}
	for _, endpoints := range [][2]int{{8, 10}, {10, 8}} {
		if _, err := ForwardSchemaRoute(endpoints[0], endpoints[1]); err == nil {
			t.Fatal("test route accepted", endpoints)
		}
	}
	verify := func(version int) {
		t.Helper()
		d, err := exampleSchema10For(version)
		if err != nil {
			t.Fatal(err)
		}
		if err := labelTx(t, s, func(tx *sql.Tx) error { return validateMigrationSchemaTx(ctx, tx, d) }); err != nil {
			t.Fatal(err)
		}
		var count int
		if err := s.db.QueryRow("SELECT count(*) FROM owned_boxes WHERE uuid=? AND state='OWNED'", uuid).Scan(&count); err != nil || count != 1 {
			t.Fatal(count, err)
		}
	}
	run := func(from, to int, pairs []schemaMigrationPair) error {
		route, err := exampleRoute(from, to)
		if err != nil {
			return err
		}
		return labelTx(t, s, func(tx *sql.Tx) error { return applyVerifiedSchemaRouteTx(ctx, tx, route, exampleSchema10For, pairs) })
	}
	pairs := examplePairs()
	verify(8)
	// Missing Down is refused before any step writes.
	if err := run(8, 10, pairs); err != nil {
		t.Fatal(err)
	}
	verify(10)
	missing := examplePairs()
	missing[0].down = schemaMigrationDirection{}
	if err := run(10, 8, missing); err == nil {
		t.Fatal("missing Down accepted")
	}
	verify(10)
	// The first Down succeeds (drops empty probe) but the second cannot
	// safely drop the populated labels table. Roll back the entire route.
	if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", uuid, "topic", "retain"); err != nil {
		t.Fatal(err)
	}
	if err := run(10, 8, pairs); err == nil {
		t.Fatal("lossy downgrade accepted")
	}
	verify(10)
	var label string
	if err := s.db.QueryRow("SELECT value FROM box_labels WHERE box_uuid=?", uuid).Scan(&label); err != nil || label != "retain" {
		t.Fatal(label, err)
	}
	if _, err := s.db.Exec("DELETE FROM box_labels"); err != nil {
		t.Fatal(err)
	}
	if err := run(10, 8, pairs); err != nil {
		t.Fatal(err)
	}
	verify(8)
	// Mutating existing rows without an explicit preservation projection
	// must fail, even when the target DDL is correct.
	bad := examplePairs()
	change := bad[1].up.change
	bad[1].up.change = func(ctx context.Context, tx *sql.Tx) error {
		if err := change(ctx, tx); err != nil {
			return err
		}
		_, err := tx.ExecContext(ctx, "UPDATE owned_boxes SET name='changed' WHERE uuid=?", uuid)
		return err
	}
	if err := run(8, 10, bad); !errors.Is(err, ErrConflict) {
		t.Fatal("witness mismatch", err)
	}
	verify(8)
	var name string
	if err := s.db.QueryRow("SELECT name FROM owned_boxes WHERE uuid=?", uuid).Scan(&name); err != nil || name != "migration-box" {
		t.Fatal(name, err)
	}
	if err := run(8, 10, pairs); err != nil {
		t.Fatal(err)
	}
	verify(10)
	if err := run(10, 9, pairs); err != nil {
		t.Fatal(err)
	}
	verify(9)
	if err := run(9, 8, pairs); err != nil {
		t.Fatal(err)
	}
	verify(8)
}
