package state

import (
	"context"
	"database/sql"
)

// Reusable adjacent-version example. Only the test build and the isolated
// installed demo compile this pair; the normal catalog stays empty.
func exampleV8V9Pair() schemaMigrationPair {
	return exampleAdditivePair(8, "schema-8-to-9-box-labels-v1", "box_labels", boxLabelsDDL, boxLabelsIndexDDL)
}

func exampleAdditivePair(lo int, id, table string, ddl ...string) schemaMigrationPair {
	hi := lo + 1
	witness := func(ctx context.Context, tx *sql.Tx, version int) (string, error) {
		switch version {
		case lo:
			return migrationProjectedWitnessTx(ctx, tx, id, version, lo, nil)
		case hi:
			return migrationProjectedWitnessTx(ctx, tx, id, version, lo, []string{table})
		default:
			return "", ErrInvalid
		}
	}
	up := schemaMigrationDirection{
		check: func(context.Context, *sql.Tx) error { return nil },
		change: func(ctx context.Context, tx *sql.Tx) error {
			for _, stmt := range ddl {
				if _, err := tx.ExecContext(ctx, stmt); err != nil {
					return err
				}
			}
			return nil
		},
		witness: witness,
	}
	down := schemaMigrationDirection{
		check: func(ctx context.Context, tx *sql.Tx) error {
			// This table may contain data which cannot be represented by the
			// older schema. Do not silently drop it.
			_, err := witness(ctx, tx, hi)
			return err
		},
		change: func(ctx context.Context, tx *sql.Tx) error {
			ident, err := migrationIdentifier(table)
			if err != nil {
				return err
			}
			_, err = tx.ExecContext(ctx, "DROP TABLE "+ident)
			return err
		},
		witness: witness,
	}
	return schemaMigrationPair{edge: schemaMigrationEdge{lo, hi, id}, up: up, down: down}
}
