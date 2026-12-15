package state

import (
	"context"
	"database/sql"
	"fmt"
)

// Source-only historical fixture. Not part of the production evolution lineage.
func historicalSchemaCatalog() schemaMigrationCatalog {
	return schemaMigrationCatalog{definition: schemaDefinitionFor, pairs: []schemaMigrationPair{unknownV8V9Pair()}}
}

const unknownV8V9ID = "schema-8-to-9-unknown-incidents-v1"

// The forward migration adds empty typed adjuncts. Historical originals
// remain byte-for-byte unchanged, and missing provenance on old rows is
// explicitly legacy/unspecified. The reverse edge is separately guarded.
func unknownV8V9Pair() schemaMigrationPair {
	witness := func(ctx context.Context, tx *sql.Tx, version int) (string, error) {
		switch version {
		case 8:
			var experimental int
			if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM operations o WHERE "+reviewedLocalClosedSQL).Scan(&experimental); err != nil {
				return "", err
			}
			if experimental != 0 {
				return "", ErrResourceLocked
			}
			return migrationProjectedWitnessTx(ctx, tx, unknownV8V9ID, version, 8, nil)
		case 9:
			return migrationProjectedWitnessTx(ctx, tx, unknownV8V9ID, version, 8, []string{"unknown_incidents", "unknown_closures"})
		default:
			return "", ErrInvalid
		}
	}
	downWitness := func(ctx context.Context, tx *sql.Tx, version int) (string, error) {
		if err := unknownDowngradeCompatibilityTx(ctx, tx, version); err != nil {
			return "", err
		}
		return witness(ctx, tx, version)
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
		down: schemaMigrationDirection{
			check: func(ctx context.Context, tx *sql.Tx) error { return unknownDowngradeCompatibilityTx(ctx, tx, 9) },
			change: func(ctx context.Context, tx *sql.Tx) error {
				for _, q := range []string{"DROP TABLE unknown_closures", "DROP TABLE unknown_incidents"} {
					if _, err := tx.ExecContext(ctx, q); err != nil {
						return err
					}
				}
				return nil
			},
			witness: downWitness,
		},
	}
}

// A published v8 reader cannot interpret typed provenance or closure
// protection. Reject rather than delete history, even if its original
// has a terminal/reviewed disposition. A missing adjunct with a retained
// marker must also refuse. The old generic RELEASED admission rule is
// weaker: do not expose such UNKNOWN history to that reader.
func unknownDowngradeCompatibilityTx(ctx context.Context, tx *sql.Tx, version int) error {
	queries := []string{
		"SELECT count(*) FROM operation_events WHERE substr(safe_detail,1,length('" + unknownProvenanceMarker + "'))='" + unknownProvenanceMarker + "' OR substr(safe_detail,1,length('" + localClosureWitnessMarker + "'))='" + localClosureWitnessMarker + "' OR substr(safe_detail,1,length('" + syntheticFixtureReviewMarker + "'))='" + syntheticFixtureReviewMarker + "' OR safe_detail='" + localClosureEvent + "' OR safe_detail LIKE 'LOCAL_CLAIM_CLOSED:%'",
		"SELECT count(*) FROM operations WHERE error_class='" + syntheticUnknownClass + "'",
		"SELECT count(*) FROM recovery_audit WHERE decision IN ('RECOVERY_LOCAL_CLAIM_CLOSED')",
		"SELECT count(*) FROM operations o JOIN recovery_audit a ON a.operation_id=o.id WHERE o.state='UNKNOWN' AND a.decision='RELEASED'",
	}
	if version == 9 {
		queries = append(queries, "SELECT count(*) FROM unknown_incidents", "SELECT count(*) FROM unknown_closures")
	} else if version != 8 {
		return ErrInvalid
	}
	for _, q := range queries {
		var n int
		if err := tx.QueryRowContext(ctx, q).Scan(&n); err != nil {
			return err
		}
		if n != 0 {
			return fmt.Errorf("DOWNGRADE_UNKNOWN_HISTORY_NOT_REPRESENTABLE: %w", ErrResourceLocked)
		}
	}
	return nil
}

// CheckUnknownDowngradeCompatibility reports the direction-specific
// nonrepresentable history before any installed maintenance fence.
func (s *DiagnosticSnapshot) CheckUnknownDowngradeCompatibility(ctx context.Context) error {
	tx, e := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return e
	}
	defer tx.Rollback()
	var version int
	if e = tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); e != nil || version != 9 {
		return ErrInvalid
	}
	if e = unknownDowngradeCompatibilityTx(ctx, tx, version); e != nil {
		return e
	}
	return tx.Commit()
}
