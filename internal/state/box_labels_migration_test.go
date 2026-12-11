package state

import (
	"context"
	"database/sql"
	"errors"
	"testing"
	"time"
)

func TestBoxLabelSchemaMigrationExactRowsAndResume(t *testing.T) {
	ctx := context.Background()
	s, b, digest := labelMigrationFixture(t)
	for i := 0; i < 2; i++ {
		if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err != nil {
			t.Fatal(i, err)
		}
		var v int
		if err := s.db.QueryRow("SELECT version FROM schema_version").Scan(&v); err != nil || v != 9 {
			t.Fatal(v, err)
		}
		var n int
		if err := s.db.QueryRow("SELECT count(*) FROM box_labels WHERE box_uuid=?", b.UUID).Scan(&n); err != nil || n != 0 {
			t.Fatal(n, err)
		}
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		after, err := boxLabelMigrationDigestTx(ctx, tx, 9)
		if err != nil {
			return err
		}
		if after != digest {
			t.Fatal("historical witness changed")
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	// Production remains on exact Schema 8; the migrated demo must not
	// become an ordinary supported store.
	if err := s.validateExistingSchema(); err == nil {
		t.Fatal("ordinary v8 reader accepted test-only schema 9")
	}
	d, err := exampleSchemaDefinitionFor(9)
	if err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return validateMigrationSchemaTx(ctx, tx, d) }); err != nil {
		t.Fatal(err)
	}
	if err := validateHistoricalSchema8(s); err == nil {
		t.Fatal("historical validator accepted target")
	}
	// A changed historical row cannot be silently rebased during resume.
	if _, err := s.db.Exec("UPDATE owned_boxes SET name='changed' WHERE uuid=?", b.UUID); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); !errors.Is(err, ErrConflict) {
		t.Fatal(err)
	}
}

func TestBoxLabelSchemaMigrationAtomicRollbackAndRefusal(t *testing.T) {
	ctx := context.Background()
	s, b, digest := labelMigrationFixture(t)
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		if err := migrateBoxLabelSchemaTx(ctx, tx, digest); err != nil {
			return err
		}
		return errors.New("synthetic coordinator failure")
	}); err == nil {
		t.Fatal("unexpected commit")
	}
	if err := validateHistoricalSchema8(s); err != nil {
		t.Fatal("v8 preimage not restored", err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, "bad") }); !errors.Is(err, ErrInvalid) {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", b.UUID, "topic", "new"); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err == nil {
		t.Fatal("nonempty migration target accepted")
	}
}

func TestBoxLabelSchemaMigrationRejectsForeignDDLAndPending(t *testing.T) {
	ctx := context.Background()
	for _, change := range []string{"CREATE TABLE foreign_table(x TEXT)", "CREATE INDEX foreign_index ON owned_boxes(name)", "CREATE VIEW foreign_view AS SELECT uuid FROM owned_boxes", "UPDATE schema_version SET version=7", "INSERT INTO schema_version VALUES(8)"} {
		t.Run(change, func(t *testing.T) {
			s, _, digest := labelMigrationFixture(t)
			if _, err := s.db.Exec(change); err != nil {
				t.Fatal(err)
			}
			if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err == nil {
				t.Fatal("foreign schema accepted")
			}
			var count int
			if err := s.db.QueryRow("SELECT count(*) FROM sqlite_master WHERE name='box_labels'").Scan(&count); err != nil || count != 0 {
				t.Fatal(count, err)
			}
		})
	}
	s, b, digest := labelMigrationFixture(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := s.AdmitScoped(ctx, Admission{Layer: b.Project, ActorID: tok.ID, TokenID: tok.ID, Key: "label-migration-pending-001", Action: "test", SafeIntent: []byte(`{}`), RequestID: "pending"}); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err == nil {
		t.Fatal("pending work accepted")
	}
	if err := validateHistoricalSchema8(s); err != nil {
		t.Fatal(err)
	}
}
