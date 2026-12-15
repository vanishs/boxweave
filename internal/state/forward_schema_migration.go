package state

import (
	"context"
	"database/sql"
	"slices"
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
	return productionSchemaCatalog().route(from, to)
}

func (c schemaMigrationCatalog) route(from, to int) ([]ForwardSchemaStep, error) {
	route, err := c.plan(from, to)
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
func (s *DiagnosticSnapshot) ForwardMigrationDigest(ctx context.Context, step ForwardSchemaStep, expectedVersion int, retained ...LocalOriginalSeal) (string, error) {
	return productionSchemaCatalog().snapshotDigest(ctx, s, step, expectedVersion, retained...)
}

func (c schemaMigrationCatalog) snapshotDigest(ctx context.Context, s *DiagnosticSnapshot, step ForwardSchemaStep, expectedVersion int, retained ...LocalOriginalSeal) (string, error) {
	route, err := c.route(step.From, step.To)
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
	digest, err := c.digestTx(ctx, tx, step, expectedVersion, retained...)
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
func (c schemaMigrationCatalog) digestTx(ctx context.Context, tx *sql.Tx, step ForwardSchemaStep, version int, retained ...LocalOriginalSeal) (string, error) {
	if version != step.From && version != step.To {
		return "", ErrInvalid
	}
	definition, err := c.definition(version)
	if err != nil {
		return "", err
	}
	if err := validateMigrationSchemaTx(ctx, tx, definition); err != nil {
		return "", err
	}
	ctx = withMigrationSchemaEndpoint(ctx, tx, definition)
	route, err := c.plan(step.From, step.To)
	if err != nil || len(route) != 1 || route[0].Edge.id != step.ID ||
		route[0].SourceFingerprint != step.SourceFingerprint || route[0].TargetFingerprint != step.TargetFingerprint {
		return "", ErrInvalid
	}
	direction, err := migrationDirectionFor(route[0], c.pairs)
	if err != nil {
		return "", err
	}
	digest, err := direction.witness(ctx, tx, version)
	if err != nil {
		return "", err
	}
	ids, err := validateMigrationRetainedLocal(ctx, tx, retained)
	if err != nil {
		return "", err
	}
	blockers, err := forwardPersistentBlockersForRetained(ctx, tx, ids)
	if err != nil || len(blockers) != 0 {
		return "", ErrResourceLocked
	}
	if !scopedPeerSHA(digest) {
		return "", ErrDiagnosticInvalid
	}
	return digest, nil
}

// The writer receives only the original root receipt's exact seals.
func validateMigrationRetainedLocal(ctx context.Context, tx *sql.Tx, retained []LocalOriginalSeal) ([]string, error) {
	if len(retained) == 0 {
		return nil, nil
	}
	if len(retained) > 128 {
		return nil, ErrInvalid
	}
	var project string
	if err := tx.QueryRowContext(ctx, "SELECT layer FROM operations WHERE id=?", retained[0].ID).Scan(&project); err != nil {
		return nil, ErrResourceLocked
	}
	local, pendingCreate, err := readProjectRepairCandidatesTx(ctx, tx, project, "")
	if err != nil || pendingCreate != "" || len(local) != len(retained) {
		return nil, ErrResourceLocked
	}
	want := make([]LocalOriginalSeal, 0, len(local))
	for _, p := range local {
		want = append(want, LocalOriginalSeal{ID: p.Original.Target.ID, SHA256: p.Original.Digest})
	}
	if !slices.Equal(want, retained) {
		return nil, ErrResourceLocked
	}
	ids := make([]string, 0, len(want))
	for _, seal := range want {
		ids = append(ids, seal.ID)
	}
	return ids, nil
}

func (c schemaMigrationCatalog) applyTx(ctx context.Context, tx *sql.Tx, step ForwardSchemaStep, sealed string, retained ...LocalOriginalSeal) error {
	var version int
	if err := tx.QueryRowContext(ctx, "SELECT version FROM schema_version").Scan(&version); err != nil {
		return err
	}
	before, err := c.digestTx(ctx, tx, step, version, retained...)
	if err != nil {
		return err
	}
	if before != sealed {
		return ErrConflict
	}
	if version == step.To {
		return nil
	}
	route, err := c.plan(step.From, step.To)
	if err != nil {
		return err
	}
	if err := applyVerifiedSchemaRouteTx(ctx, tx, route, c.definition, c.pairs); err != nil {
		return err
	}
	after, err := c.digestTx(ctx, tx, step, step.To, retained...)
	if err != nil {
		return err
	}
	if after != sealed {
		return ErrConflict
	}
	return nil
}

// These private values are set only after validating exact endpoint DDL and
// version in the same transaction. They cannot authorize an ordinary Store,
// a different transaction, or an unregistered numeric version.
type migrationSchemaEndpointKey struct{}
type migrationSchemaEndpoint struct {
	tx              *sql.Tx
	version         int
	unknownContract unknownSchemaContract
}

func withMigrationSchemaEndpoint(ctx context.Context, tx *sql.Tx, d schemaDefinition) context.Context {
	return context.WithValue(ctx, migrationSchemaEndpointKey{}, migrationSchemaEndpoint{tx, d.version, d.unknownContract})
}
