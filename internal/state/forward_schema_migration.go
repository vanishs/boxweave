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
	if step.From != 8 || step.To != 9 || expectedVersion != step.From && expectedVersion != step.To {
		return "", ErrInvalid
	}
	tx, err := s.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return "", err
	}
	defer tx.Rollback()
	digest, err := boxLabelMigrationDigestTx(ctx, tx, expectedVersion)
	if err != nil {
		return "", err
	}
	if err := tx.Commit(); err != nil {
		return "", err
	}
	return digest, nil
}
