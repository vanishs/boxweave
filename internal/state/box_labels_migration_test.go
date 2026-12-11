package state

import (
	"context"
	"database/sql"
	"errors"
	"testing"
	"time"
)

func labelMigrationFixture(t *testing.T) (*Store, OwnedBox, string) {
	t.Helper()
	ctx := context.Background()
	s := newHistoricalSchema8Store(t)
	b := labelFixtureBox(t, s, "user-1001", 1)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.AdmitScoped(ctx, Admission{Layer: b.Project, ActorID: tok.ID, TokenID: tok.ID, Key: "label-migration-fixture-001", Action: "test", SafeIntent: []byte(`{"purpose":"migration proof"}`), RequestID: "request"})
	if err != nil {
		t.Fatal(err)
	}
	if err := s.CancelQueued(ctx, b.Project, r.ID); err != nil {
		t.Fatal(err)
	}
	var digest string
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		var err error
		digest, err = boxLabelMigrationDigestTx(ctx, tx, 8)
		if err != nil {
			return err
		}
		// The new digest is domain-separated; do not replace the old
		// historical receipt algorithm or require its digest to be equal.
		ordinary, err := forwardLogicalRowsTx(ctx, tx, 8, false)
		if err != nil {
			return err
		}
		if ordinary == digest {
			t.Fatal("new witness must have an independent format")
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	return s, b, digest
}

func TestBoxLabelSchemaMigrationExactRowsAndResume(t *testing.T) {
	ctx := context.Background()
	s, b, digest := labelMigrationFixture(t)
	var legacy string
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		var err error
		legacy, err = forwardLogicalRowsTx(ctx, tx, 8, false)
		return err
	}); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2; i++ {
		if err := labelTx(t, s, func(tx *sql.Tx) error { return migrateBoxLabelSchemaTx(ctx, tx, digest) }); err != nil {
			t.Fatal(i, err)
		}
		var v int
		if err := s.db.QueryRow("SELECT version FROM schema_version").Scan(&v); err != nil || v != 9 {
			t.Fatal(v, err)
		}
		if labels, err := readBoxLabels(ctx, s.db, b.Project, b.UUID, b.Incarnation); err != nil || len(labels) != 0 {
			t.Fatal(labels, err)
		}
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		after, err := forwardLogicalRowsTx(ctx, tx, 8, true)
		if err != nil {
			return err
		}
		if after != legacy {
			t.Fatal("historical witness changed")
		}
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	// Ordinary startup now requires the exact target. The old validator must refuse it.
	if err := s.validateExistingSchema(); err != nil {
		t.Fatal("migrated target refused", err)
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
