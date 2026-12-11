package state

import (
	"context"
	"database/sql"
)

// ForwardSchemaStep is the stable serializable identity of a compiled
// migration edge. The registry, not caller-supplied SQL, defines its meaning.
type ForwardSchemaStep struct {
	From              int    `json:"from"`
	To                int    `json:"to"`
	ID                string `json:"id"`
	SourceFingerprint string `json:"source_fingerprint"`
	TargetFingerprint string `json:"target_fingerprint"`
}

// ForwardSchemaRoute supplies the exact ordered route for the installed
// upgrade review. An empty route means identical schema versions.
func ForwardSchemaRoute(from, to int) ([]ForwardSchemaStep, error) {
	route, err := planSchemaMigration(from, to)
	if err != nil {
		return nil, err
	}
	if len(route) == 0 {
		return nil, nil
	}
	out := make([]ForwardSchemaStep, 0, len(route))
	for _, s := range route {
		out = append(out, ForwardSchemaStep{From: s.Edge.from, To: s.Edge.to, ID: s.Edge.id, SourceFingerprint: s.SourceFingerprint, TargetFingerprint: s.TargetFingerprint})
	}
	return out, nil
}

// ForwardMigrationDigest is the edge-specific preservation witness for a
// private snapshot of the exact expected endpoint. A migration receipt
// stores this digest separately from historical same-schema witnesses.
func (s *DiagnosticSnapshot) ForwardMigrationDigest(ctx context.Context, step ForwardSchemaStep, expectedVersion int) (string, error) {
	route, err := ForwardSchemaRoute(step.From, step.To)
	if err != nil || len(route) != 1 || route[0] != step {
		return "", ErrInvalid
	}
	if expectedVersion != step.From && expectedVersion != step.To {
		return "", ErrInvalid
	}
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return "", err
	}
	defer tx.Rollback()
	digest, err := registeredMigrationDigestTx(ctx, tx, step, expectedVersion)
	if err != nil {
		return "", err
	}
	if err := tx.Commit(); err != nil {
		return "", err
	}
	return digest, nil
}

// A sealed installed edge may be read from either exact endpoint. The
// coordinator retains its original review and exclusive lifetime fence.
func registeredMigrationDigestTx(ctx context.Context, tx *sql.Tx, step ForwardSchemaStep, version int) (string, error) {
	if version != step.From && version != step.To {
		return "", ErrInvalid
	}
	definition, err := schemaDefinitionFor(version)
	if err != nil {
		return "", err
	}
	if err := validateMigrationSchemaTx(ctx, tx, definition); err != nil {
		return "", err
	}
	blockers, err := forwardPersistentBlockers(ctx, tx, "")
	if err != nil || len(blockers) != 0 {
		return "", ErrResourceLocked
	}
	route, err := planSchemaMigration(step.From, step.To)
	if err != nil || len(route) != 1 || route[0].Edge.id != step.ID ||
		route[0].SourceFingerprint != step.SourceFingerprint || route[0].TargetFingerprint != step.TargetFingerprint {
		return "", ErrInvalid
	}
	direction, err := migrationDirectionFor(route[0], registeredSchemaPairs())
	if err != nil {
		return "", err
	}
	digest, err := direction.witness(ctx, tx, version)
	if err != nil {
		return "", err
	}
	if !scopedPeerSHA(digest) {
		return "", ErrDiagnosticInvalid
	}
	return digest, nil
}

func applyRegisteredMigrationTx(ctx context.Context, tx *sql.Tx, step ForwardSchemaStep, sealed string) error {
	var version int
	if err := tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); err != nil {
		return err
	}
	before, err := registeredMigrationDigestTx(ctx, tx, step, version)
	if err != nil {
		return err
	}
	if before != sealed {
		return ErrConflict
	}
	if version == step.To {
		return nil
	}
	route, err := planSchemaMigration(step.From, step.To)
	if err != nil {
		return err
	}
	if err := applyVerifiedSchemaRouteTx(ctx, tx, route, schemaDefinitionFor, registeredSchemaPairs()); err != nil {
		return err
	}
	after, err := registeredMigrationDigestTx(ctx, tx, step, step.To)
	if err != nil {
		return err
	}
	if after != sealed {
		return ErrConflict
	}
	return nil
}
