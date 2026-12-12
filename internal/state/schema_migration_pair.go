package state

import (
	"context"
	"database/sql"
)

// The catalog holds immutable adjacent version pairs. Each direction has its
// own precondition, transformation and preservation projection. A missing
// direction is an explicit refusal, not an implied inverse.
type schemaMigrationDirection struct {
	check   func(context.Context, *sql.Tx) error
	change  func(context.Context, *sql.Tx) error
	witness func(context.Context, *sql.Tx, int) (string, error)
}

type schemaMigrationPair struct {
	edge     schemaMigrationEdge
	up, down schemaMigrationDirection
}

// Compile exact reviewed adjacent pairs. The installed lineage still selects
// its active schema separately; no ordinary Store.Open migration occurs.
func registeredSchemaPairs() []schemaMigrationPair { return []schemaMigrationPair{unknownV8V9Pair()} }

func migrationDirectionFor(step schemaMigrationStep, pairs []schemaMigrationPair) (schemaMigrationDirection, error) {
	var found bool
	var direction schemaMigrationDirection
	for _, pair := range pairs {
		if pair.edge.id != step.Edge.id {
			continue
		}
		if found {
			return schemaMigrationDirection{}, ErrInvalid
		}
		found = true
		switch {
		case pair.edge.from == step.Edge.from && pair.edge.to == step.Edge.to:
			direction = pair.up
		case pair.edge.from == step.Edge.to && pair.edge.to == step.Edge.from:
			direction = pair.down
		default:
			return schemaMigrationDirection{}, ErrInvalid
		}
	}
	if !found || direction.check == nil || direction.change == nil || direction.witness == nil {
		return schemaMigrationDirection{}, ErrInvalid
	}
	return direction, nil
}

// applyVerifiedSchemaRouteTx owns no commits. The caller holds a single
// transaction for the complete route; all failures require rollback. The
// engine updates the version row exactly once per edge and checks the
// direction-specific preservation proof after the exact target is validated.
func applyVerifiedSchemaRouteTx(ctx context.Context, tx *sql.Tx, steps []schemaMigrationStep, lookup func(int) (schemaDefinition, error), pairs []schemaMigrationPair) error {
	for _, step := range steps {
		if _, err := migrationDirectionFor(step, pairs); err != nil {
			return err
		}
	}
	return applySchemaRouteTx(ctx, tx, steps, lookup, func(ctx context.Context, tx *sql.Tx, step schemaMigrationStep) error {
		direction, err := migrationDirectionFor(step, pairs)
		if err != nil {
			return err
		}
		if err := direction.check(ctx, tx); err != nil {
			return err
		}
		before, err := direction.witness(ctx, tx, step.Edge.from)
		if err != nil || !scopedPeerSHA(before) {
			if err != nil {
				return err
			}
			return ErrDiagnosticInvalid
		}
		if err := direction.change(ctx, tx); err != nil {
			return err
		}
		result, err := tx.ExecContext(ctx, "UPDATE schema_version SET version=? WHERE version=?", step.Edge.to, step.Edge.from)
		if err != nil {
			return err
		}
		if n, err := result.RowsAffected(); err != nil || n != 1 {
			return ErrState
		}
		target, err := lookup(step.Edge.to)
		if err != nil {
			return err
		}
		if err := validateMigrationSchemaTx(ctx, tx, target); err != nil {
			return err
		}
		after, err := direction.witness(ctx, tx, step.Edge.to)
		if err != nil {
			return err
		}
		if before != after {
			return ErrConflict
		}
		return nil
	})
}
