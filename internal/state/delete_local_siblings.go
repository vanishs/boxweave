package state

import (
	"context"
	"database/sql"
	"errors"
)

// Keep the existing whole-Project exclusion while proving a narrower effect
// domain for a pinned-only Delete. This proof is not a recovery release and
// does not authorize effects on the retained sibling. The native executor
// independently proves every sibling stopped and idle before any Delete.
func deleteLocalSiblingsTx(ctx context.Context, tx *sql.Tx, project, uuid, inc, resource, parent string) ([]MaintenanceLocalOriginal, error) {
	released, err := effectiveClaimReleasedPredicate(ctx, tx)
	if err != nil {
		return nil, err
	}
	blockers := `SELECT o.id,o.state FROM operations o WHERE o.layer=? AND o.id<>? AND o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN') AND (o.action='box_peer_set' OR NOT (` + released + `))`
	blocked := admissionBlock(ctx, tx, blockers, project, parent)
	if blocked == nil {
		return nil, nil
	}
	var actual AdmissionBlock
	if !errors.As(blocked, &actual) {
		return nil, blocked
	}

	// This exception is only for modern, exact pinned targets without traffic
	// children. Legacy cascades and real shared cleanup retain the old barrier.
	peer, fwd, bind, fence, err := countDeleteDependencies(ctx, tx, project, uuid)
	if err != nil || peer+fwd != 0 || bind != 1 || fence != 2 || uuid != inc {
		return nil, blocked
	}
	if err = requireDeletePinLineage(ctx, tx, project, uuid, inc, resource); err != nil {
		return nil, blocked
	}
	var createID string
	if err = tx.QueryRowContext(ctx, "SELECT id FROM operations WHERE layer=? AND box_uuid=? AND incarnation=? AND action='box_create' AND state IN ('SUCCEEDED','FAILED')", project, uuid, inc).Scan(&createID); err != nil {
		return nil, blocked
	}
	if schema, e := scopedCreateIntentSchema(ctx, tx, createID); e != nil || schema != 2 {
		return nil, blocked
	}
	if parent != "" {
		var n int
		if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM operation_resource_claims WHERE resource_key=?", deleteParentKey(parent)).Scan(&n); err != nil || n != 0 {
			return nil, blocked
		}
	}
	// In the exceptional path read the complete unsettled set, even historical
	// generic releases and readiness observations. Never filter away an
	// unproven effect. A single scope/lineage mismatch denies the new route.
	localClosed, err := reviewedLocalClosurePredicate(ctx, tx)
	if err != nil {
		return nil, err
	}
	rows, err := tx.QueryContext(ctx, `SELECT o.id FROM operations o WHERE o.layer=? AND o.id<>? AND o.state IN ('ADMITTED','DISPATCHING','RUNNING','VERIFYING','UNKNOWN','OBSERVING') AND NOT ((`+localClosed+`) OR (`+reviewedContainedUpdateReleasedSQL+`)) ORDER BY o.id LIMIT 129`, project, parent)
	if err != nil {
		return nil, err
	}
	var ids []string
	for rows.Next() {
		var id string
		if err = rows.Scan(&id); err != nil || len(ids) >= 128 {
			rows.Close()
			return nil, blocked
		}
		ids = append(ids, id)
	}
	if err = rows.Err(); err != nil {
		rows.Close()
		return nil, err
	}
	if err = rows.Close(); err != nil {
		return nil, err
	}
	if len(ids) == 0 {
		return nil, blocked
	}
	seen := map[string]bool{uuid: true}
	out := make([]MaintenanceLocalOriginal, 0, len(ids))
	for _, id := range ids {
		proof, e := readLocalOriginalScopeTx(ctx, tx, project, id, true)
		if e != nil || proof.Impact != ImpactBoxLocal {
			return nil, blocked
		}
		t := proof.Original.Target
		if seen[t.UUID] || t.Resource == resource {
			return nil, blocked
		}
		seen[t.UUID] = true
		// The exact one-claim lineage rejects linked children and shared claims.
		// Check GC and traffic separately; no generic recovery exception is used.
		peer, fwd, bind, fence, e := countDeleteDependencies(ctx, tx, project, t.UUID)
		if e != nil || peer+fwd != 0 || bind != 1 || fence != 2 {
			return nil, blocked
		}
		var gc int
		if e = tx.QueryRowContext(ctx, "SELECT count(*) FROM exec_output_gc WHERE project=? AND state IN ('DELETE_SENT','REVIEW_REQUIRED') AND (box_uuid=? OR name=?)", project, t.UUID, t.Name).Scan(&gc); e != nil || gc != 0 {
			return nil, blocked
		}
		out = append(out, proof)
	}
	return out, nil
}

// Only the exact admitted, claimed Delete parent may request this observation.
// The project claim is not released; the result is private native preflight.
func (s *Store) ReadDeleteLocalSiblings(ctx context.Context, id string) ([]MaintenanceLocalOriginal, error) {
	tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if e != nil {
		return nil, e
	}
	defer tx.Rollback()
	p, e := readCascadeParent(ctx, tx, id)
	if e != nil || p.State != "DISPATCHING" {
		return nil, ErrResourceLocked
	}
	active, e := activeCredentialForActor(ctx, tx, p.Actor, p.Token)
	if e != nil || !active {
		return nil, ErrRevoked
	}
	out, e := deleteLocalSiblingsTx(ctx, tx, p.Project, p.UUID, p.Incarnation, "box:"+p.Name, p.ID)
	if e != nil {
		return nil, e
	}
	return out, tx.Commit()
}
