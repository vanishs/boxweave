package state

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"errors"
	"testing"
)

func TestSchemaMigrationTypedWitnessRejectsJSONCollision(t *testing.T) {
	ctx := context.Background()
	s, _, _ := labelMigrationFixture(t)
	var before, legacy string
	if _, err := s.db.Exec("UPDATE operations SET safe_intent=CAST('a' AS BLOB)"); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		var err error
		before, err = boxLabelMigrationDigestTx(ctx, tx, 8)
		if err != nil {
			return err
		}
		legacy, err = forwardLogicalRowsTx(ctx, tx, 8, false)
		return err
	}); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.Exec("UPDATE operations SET safe_intent='YQ=='"); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		after, err := forwardLogicalRowsTx(ctx, tx, 8, false)
		if err != nil {
			return err
		}
		if after != legacy {
			t.Fatal("fixture did not reproduce legacy JSON type collision")
		}
		typed, err := boxLabelMigrationDigestTx(ctx, tx, 8)
		if err != nil {
			return err
		}
		if typed == before {
			t.Fatal("typed witness missed a storage class change")
		}
		return migrateBoxLabelSchemaTx(ctx, tx, before)
	}); !errors.Is(err, ErrConflict) {
		t.Fatal(err)
	}
	if err := validateHistoricalSchema8(s); err != nil {
		t.Fatal(err)
	}
}

func TestSchemaMigrationTypedWitnessStorageClassesAndMultiplicity(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	if _, err := s.db.Exec("CREATE TABLE synthetic(value)"); err != nil {
		t.Fatal(err)
	}
	digest := func(sqlText string) string {
		t.Helper()
		if _, err := s.db.Exec("DELETE FROM synthetic"); err != nil {
			t.Fatal(err)
		}
		if _, err := s.db.Exec(sqlText); err != nil {
			t.Fatal(err)
		}
		h := sha256.New()
		if err := labelTx(t, s, func(tx *sql.Tx) error {
			return migrationHashTable(ctx, tx, h, "synthetic", new(migrationWitnessBudget), false)
		}); err != nil {
			t.Fatal(err)
		}
		return string(h.Sum(nil))
	}
	cases := []string{"INSERT INTO synthetic VALUES(NULL)", "INSERT INTO synthetic VALUES('')", "INSERT INTO synthetic VALUES(x'')", "INSERT INTO synthetic VALUES(1)", "INSERT INTO synthetic VALUES(1.0)", "INSERT INTO synthetic VALUES(CAST(x'ff' AS TEXT))", "INSERT INTO synthetic VALUES(CAST(x'fe' AS TEXT))", "INSERT INTO synthetic VALUES(x'ff')", "INSERT INTO synthetic VALUES(1),(1)"}
	seen := map[string]bool{}
	for _, q := range cases {
		d := digest(q)
		if seen[d] {
			t.Fatal("distinct typed rows collided", q)
		}
		seen[d] = true
	}
	a := digest("INSERT INTO synthetic VALUES(1),(1.0),('1'),(NULL)")
	b := digest("INSERT INTO synthetic VALUES(NULL),('1'),(1.0),(1)")
	if a != b {
		t.Fatal("row order changed the logical witness")
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return migrationHashTable(ctx, tx, sha256.New(), "synthetic", &migrationWitnessBudget{rows: migrationWitnessMaxRows}, false)
	}); !errors.Is(err, ErrDiagnosticBound) {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return migrationHashTable(ctx, tx, sha256.New(), "synthetic", &migrationWitnessBudget{bytes: migrationWitnessMaxBytes}, false)
	}); !errors.Is(err, ErrDiagnosticBound) {
		t.Fatal(err)
	}
}

func TestSchemaMigrationAtomicSyntheticMultiEdge(t *testing.T) {
	ctx := context.Background()
	db, err := sql.Open("sqlite3", ":memory:?_foreign_keys=on")
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	db.SetMaxOpenConns(1)
	lookup := func(v int) (schemaDefinition, error) {
		d := schemaDefinition{version: v, ddl: []string{"CREATE TABLE schema_version (version INTEGER NOT NULL)", "CREATE TABLE seed (id INTEGER PRIMARY KEY)"}}
		if v < 8 || v > 10 {
			return schemaDefinition{}, ErrInvalid
		}
		if v >= 9 {
			d.ddl = append(d.ddl, "CREATE TABLE step_one (id INTEGER PRIMARY KEY)")
		}
		if v >= 10 {
			d.ddl = append(d.ddl, "CREATE TABLE step_two (id INTEGER PRIMARY KEY)")
		}
		return d, nil
	}
	old, _ := lookup(8)
	for _, q := range old.ddl {
		if _, err := db.Exec(q); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := db.Exec("INSERT INTO schema_version VALUES(8); INSERT INTO seed VALUES(42)"); err != nil {
		t.Fatal(err)
	}
	route, err := planSchemaRoute(8, 10, []schemaMigrationEdge{{8, 9, "a"}, {9, 10, "b"}}, lookup)
	if err != nil {
		t.Fatal(err)
	}
	fail := errors.New("synthetic second step failure")
	run := func(inject bool) error {
		tx, err := db.Begin()
		if err != nil {
			return err
		}
		defer tx.Rollback()
		err = applySchemaRouteTx(ctx, tx, route, lookup, func(ctx context.Context, tx *sql.Tx, s schemaMigrationStep) error {
			target, _ := lookup(s.Edge.to)
			if _, err := tx.Exec(target.ddl[len(target.ddl)-1]); err != nil {
				return err
			}
			if _, err := tx.Exec("UPDATE schema_version SET version=?", s.Edge.to); err != nil {
				return err
			}
			if inject && s.Edge.to == 10 {
				return fail
			}
			return nil
		})
		if err != nil {
			return err
		}
		return tx.Commit()
	}
	if err := run(true); !errors.Is(err, fail) {
		t.Fatal(err)
	}
	if err := validateExactSchemaContext(ctx, db, 8, old.ddl, old.indexes); err != nil {
		t.Fatal("partial edge committed", err)
	}
	if err := run(false); err != nil {
		t.Fatal(err)
	}
	target, _ := lookup(10)
	if err := validateExactSchemaContext(ctx, db, 10, target.ddl, target.indexes); err != nil {
		t.Fatal(err)
	}
	var id int
	if err := db.QueryRow("SELECT id FROM seed").Scan(&id); err != nil || id != 42 {
		t.Fatal(id, err)
	}
}
