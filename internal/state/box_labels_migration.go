package state

import (
	"context"
	"database/sql"
	"fmt"
)

const boxLabelTargetSchema = 9

// Exact old and proposed new fingerprints. This implementation stage does
// not enroll a new startup schema or expose a migration command.
func boxLabelSchemaDDL() ([]string, []string) {
	return append(append([]string(nil), schemaDDL...), boxLabelsDDL),
		append(append([]string(nil), schemaIndexes...), boxLabelsIndexDDL)
}

func boxLabelMigrationDigestTx(ctx context.Context, tx *sql.Tx, version int) (string, error) {
	switch version {
	case 8:
		if err := validateExactSchemaContext(ctx, tx, 8, schemaDDL, schemaIndexes); err != nil {
			return "", err
		}
	case boxLabelTargetSchema:
		ddl, indexes := boxLabelSchemaDDL()
		if err := validateExactSchemaContext(ctx, tx, boxLabelTargetSchema, ddl, indexes); err != nil {
			return "", err
		}
	default:
		return "", ErrInvalid
	}
	rows, err := tx.QueryContext(ctx, "PRAGMA foreign_key_check")
	if err != nil {
		return "", err
	}
	valid := !rows.Next() && rows.Err() == nil
	if err := rows.Close(); err != nil || !valid {
		return "", ErrDiagnosticInvalid
	}
	// A migration is not a way to settle blocked work. For the first
	// schema-changing upgrade require no unresolved persistent work.
	blockers, err := forwardPersistentBlockers(ctx, tx, "")
	if err != nil || len(blockers) != 0 {
		return "", fmt.Errorf("UPGRADE_LABEL_SCHEMA_UNSETTLED_WORK")
	}
	return forwardLogicalRowsTx(ctx, tx, 8, true)
}

// migrateBoxLabelSchemaTx is the transactional primitive for a future
// fenced coordinator. No production entrypoint invokes it in this stage.
// The caller owns the transaction; on error it MUST roll back. Never
// relax ordinary Open or infer that a matching digest is authority.
func migrateBoxLabelSchemaTx(ctx context.Context, tx *sql.Tx, reviewedDigest string) error {
	if !scopedPeerSHA(reviewedDigest) {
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
	if before != reviewedDigest {
		return ErrConflict
	}
	if version == boxLabelTargetSchema {
		// An interrupted coordinator may observe the already committed
		// transition; verify exact empty target and all old rows, never replay.
		return nil
	}
	for _, ddl := range []string{boxLabelsDDL, boxLabelsIndexDDL} {
		if _, err := tx.ExecContext(ctx, ddl); err != nil {
			return err
		}
	}
	result, err := tx.ExecContext(ctx, "UPDATE schema_version SET version=? WHERE version=8", boxLabelTargetSchema)
	if err != nil {
		return err
	}
	if n, err := result.RowsAffected(); err != nil || n != 1 {
		return ErrState
	}
	after, err := boxLabelMigrationDigestTx(ctx, tx, boxLabelTargetSchema)
	if err != nil {
		return err
	}
	if after != reviewedDigest {
		return ErrConflict
	}
	return nil
}
