package state

import (
	"context"
	"database/sql"
)

const unknownV8V9ID = "schema-8-to-9-unknown-incidents-v1"

// The forward migration adds empty typed adjuncts. Historical originals
// remain byte-for-byte unchanged, and missing provenance on old rows is
// explicitly legacy/unspecified. No downgrade direction is registered.
func unknownV8V9Pair() schemaMigrationPair {
	witness := func(ctx context.Context, tx *sql.Tx, version int) (string, error) {
		switch version {
		case 8:
			return migrationProjectedWitnessTx(ctx, tx, unknownV8V9ID, version, 8, nil)
		case 9:
			return migrationProjectedWitnessTx(ctx, tx, unknownV8V9ID, version, 8, []string{"unknown_incidents", "unknown_closures"})
		default:
			return "", ErrInvalid
		}
	}
	return schemaMigrationPair{
		edge: schemaMigrationEdge{8, 9, unknownV8V9ID},
		up: schemaMigrationDirection{
			check: func(context.Context, *sql.Tx) error { return nil },
			change: func(ctx context.Context, tx *sql.Tx) error {
				for _, q := range []string{unknownIncidentDDL, unknownClosureDDL, unknownSourceIndexDDL} {
					if _, err := tx.ExecContext(ctx, q); err != nil {
						return err
					}
				}
				return nil
			},
			witness: witness,
		},
	}
}
