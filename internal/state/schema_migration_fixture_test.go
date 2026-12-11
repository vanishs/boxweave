package state

import (
	"context"
	"database/sql"
	"fmt"
	"testing"
	"time"
)

func labelTx(t *testing.T, s *Store, f func(*sql.Tx) error) error {
	t.Helper()
	tx, err := s.db.Begin()
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	if err := f(tx); err != nil {
		return err
	}
	return tx.Commit()
}

func boxLabelMigrationDigestTx(ctx context.Context, tx *sql.Tx, version int) (string, error) {
	d, err := exampleSchemaDefinitionFor(version)
	if err != nil {
		return "", err
	}
	if err := validateMigrationSchemaTx(ctx, tx, d); err != nil {
		return "", err
	}
	for _, q := range []string{
		"SELECT count(*) FROM operations o WHERE o.state NOT IN ('SUCCEEDED','FAILED','CANCELLED') AND NOT (o.action='box_wait_ready' AND o.state='TIMED_OUT') AND NOT (" + reviewedContainedUpdateReleasedSQL + ")",
		"SELECT count(*) FROM operation_resource_claims c LEFT JOIN operations o ON o.id=c.operation_id WHERE o.id IS NULL OR c.layer!=o.layer",
		"SELECT count(*) FROM file_transfers WHERE state IN ('RESERVED','FINALIZING','UNKNOWN')",
		"SELECT count(*) FROM file_transfer_ranges WHERE state='PENDING'",
		"SELECT count(*) FROM exec_output_gc WHERE state='DELETE_SENT'",
	} {
		var n int
		if e := tx.QueryRowContext(ctx, q).Scan(&n); e != nil || n != 0 {
			return "", ErrResourceLocked
		}
	}
	return examplePairs()[0].up.witness(ctx, tx, version)
}
func migrateBoxLabelSchemaTx(ctx context.Context, tx *sql.Tx, sealed string) error {
	if !scopedPeerSHA(sealed) {
		return ErrInvalid
	}
	var version int
	if err := tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); err != nil {
		return err
	}
	before, err := boxLabelMigrationDigestTx(ctx, tx, version)
	if err != nil {
		return err
	}
	if before != sealed {
		return ErrConflict
	}
	if version == 9 {
		return nil
	}
	route, err := exampleRoute(version, 9)
	if err != nil {
		return err
	}
	return applyVerifiedSchemaRouteTx(ctx, tx, route, exampleSchemaDefinitionFor, examplePairs())
}

func labelFixtureBox(t *testing.T, s *Store, project string, n int) OwnedBox {
	t.Helper()
	id := fmt.Sprintf("10000000-0000-4000-8000-%012d", n)
	box := OwnedBox{UUID: id, Project: project, Name: fmt.Sprintf("label-box-%d", n), Incarnation: id, State: "OWNED"}
	if err := s.RegisterOwnedBox(context.Background(), box.UUID, box.Project, box.Name, box.Incarnation); err != nil {
		t.Fatal(err)
	}
	return box
}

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
		ordinary, err := forwardLogicalRowsTx(ctx, tx, 8)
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
