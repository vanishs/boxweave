package state

import (
	"context"
	"database/sql"
)

func validateMigrationSchemaTx(ctx context.Context, tx *sql.Tx, d schemaDefinition) error {
	if err := validateExactSchemaContext(ctx, tx, d.version, d.ddl, d.indexes); err != nil {
		return err
	}
	var foreignKeys int
	if err := tx.QueryRowContext(ctx, "PRAGMA foreign_keys").Scan(&foreignKeys); err != nil || foreignKeys != 1 {
		return ErrDiagnosticInvalid
	}
	var typ string
	if err := tx.QueryRowContext(ctx, "SELECT typeof(version) FROM schema_version").Scan(&typ); err != nil || typ != "integer" {
		return ErrDiagnosticInvalid
	}
	rows, err := tx.QueryContext(ctx, "PRAGMA quick_check")
	if err != nil {
		return err
	}
	var check string
	good := rows.Next() && rows.Scan(&check) == nil && check == "ok" && !rows.Next() && rows.Err() == nil
	if err := rows.Close(); err != nil || !good {
		return ErrDiagnosticInvalid
	}
	rows, err = tx.QueryContext(ctx, "PRAGMA foreign_key_check")
	if err != nil {
		return err
	}
	good = !rows.Next() && rows.Err() == nil
	if err := rows.Close(); err != nil || !good {
		return ErrDiagnosticInvalid
	}
	return nil
}

// The caller owns ONE transaction for the complete route and must roll it
// back on any error. Registered step code supplies specific row preservation
// proof; generic validation never substitutes for that proof. Only trusted
// internal code can supply a step implementation.
func applySchemaRouteTx(ctx context.Context, tx *sql.Tx, steps []schemaMigrationStep, lookup func(int) (schemaDefinition, error), apply func(context.Context, *sql.Tx, schemaMigrationStep) error) error {
	direction := 0
	for i, step := range steps {
		edge := step.Edge
		delta := edge.to - edge.from
		if (delta != 1 && delta != -1) || (i > 0 && (steps[i-1].Edge.to != edge.from || direction != delta)) {
			return ErrInvalid
		}
		direction = delta
		source, err := lookup(edge.from)
		if err != nil {
			return err
		}
		target, err := lookup(edge.to)
		if err != nil {
			return err
		}
		if source.version != edge.from || target.version != edge.to || source.fingerprint() != step.SourceFingerprint || target.fingerprint() != step.TargetFingerprint {
			return ErrInvalid
		}
		if err := validateMigrationSchemaTx(ctx, tx, source); err != nil {
			return err
		}
		if err := apply(ctx, tx, step); err != nil {
			return err
		}
		if err := validateMigrationSchemaTx(ctx, tx, target); err != nil {
			return err
		}
	}
	return nil
}
