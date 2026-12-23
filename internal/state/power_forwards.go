package state

import (
	"context"
	"database/sql"
	"encoding/json"
)

// The original resource claim binds the complete ordered projection without
// changing the client intent, creating a new schema or releasing any listener.
const powerForwardPrefix = "power-forwards:"

func powerForwardSet(ctx context.Context, q credentialRowQuery, layer, uuid, inc string) ([]ForwardClaim, string, error) {
	reader, ok := q.(interface {
		QueryContext(context.Context, string, ...any) (*sql.Rows, error)
	})
	if !ok {
		return nil, "", ErrResourceLocked
	}
	released, err := effectiveClaimReleasedPredicate(ctx, q)
	if err != nil {
		return nil, "", err
	}
	// Unlock does not rewrite leftover PENDING/UNKNOWN rows. Stop and Start
	// retain only live CONFIRMED proxies; protection-released leftovers are
	// history and must not fail the retain set.
	rows, err := reader.QueryContext(ctx, "SELECT "+forwardColumns+" FROM forward_claims WHERE project=? AND box_uuid=? AND state!='REVOKED' AND NOT ("+unlockedUnknownForwardSQL(released)+") ORDER BY forward_id", layer, uuid)
	if err != nil {
		return nil, "", err
	}
	defer rows.Close()
	var all []ForwardClaim
	for rows.Next() {
		f, e := scanForward(rows)
		if e != nil || f.Incarnation != inc || f.State != "CONFIRMED" || !validHexID(f.ForwardID) ||
			f.OperationID != f.ForwardID || !f.Endpoints.PowerRetainable() {
			return nil, "", ErrDependencyReview
		}
		all = append(all, f)
	}
	if err = rows.Err(); err != nil || len(all) == 0 {
		return nil, "", err
	}
	for _, f := range all {
		var nativeID string
		if err = q.QueryRowContext(ctx, "SELECT native_operation_id FROM operations WHERE id=? AND layer=? AND state='SUCCEEDED'", f.ForwardID, layer).Scan(&nativeID); err != nil || nativeID == "" ||
			verifyEndpointOriginal(ctx, q, f.ForwardID, "endpoint_forward_create", f) != nil {
			return nil, "", ErrDependencyReview
		}
	}
	raw, err := json.Marshal(all)
	if err != nil {
		return nil, "", err
	}
	return all, powerForwardPrefix + digest(string(raw)), nil
}

func boundPowerForwards(ctx context.Context, q credentialRowQuery, id, layer, uuid, inc string) ([]ForwardClaim, error) {
	// Historical migration snapshots predate the endpoint columns. Read
	// only common fields unless this original actually bound a proxy set.
	var count int
	var actual string
	err := q.QueryRowContext(ctx, "SELECT COUNT(*),COALESCE(MIN(resource_key),'') FROM operation_resource_claims WHERE operation_id=? AND layer=? AND resource_key GLOB ?", id, layer, powerForwardPrefix+"*").Scan(&count, &actual)
	if err != nil || count > 1 {
		return nil, ErrResourceLocked
	}
	if count == 0 {
		var live bool
		released, e := effectiveClaimReleasedPredicate(ctx, q)
		if e != nil {
			return nil, e
		}
		err = q.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM forward_claims WHERE project=? AND box_uuid=? AND state!='REVOKED' AND NOT ("+unlockedUnknownForwardSQL(released)+"))", layer, uuid).Scan(&live)
		if err != nil || live {
			return nil, ErrResourceLocked
		}
		return nil, nil
	}
	all, key, err := powerForwardSet(ctx, q, layer, uuid, inc)
	if err != nil || key == "" || key != actual {
		return nil, ErrResourceLocked
	}
	return all, nil
}

// Read only the claimed power operation. Check again after native completion.
func (s *Store) PowerForwards(ctx context.Context, id string, box OwnedBox) ([]ForwardClaim, error) {
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	var count int
	if err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM operations WHERE id=? AND layer=? AND box_uuid=? AND incarnation=? AND action IN ('box_start','box_stop','box_pause','box_resume') AND state IN ('DISPATCHING','VERIFYING')", id, box.Project, box.UUID, box.Incarnation).Scan(&count); err != nil || count != 1 {
		return nil, ErrResourceLocked
	}
	all, err := boundPowerForwards(ctx, tx, id, box.Project, box.UUID, box.Incarnation)
	if err != nil {
		return nil, err
	}
	if len(all) != 0 {
		if pinned, e := verifyDeletePinned(ctx, tx, box.Project, box.UUID, box.Incarnation); e != nil || !pinned {
			return nil, ErrResourceLocked
		}
	}
	return all, tx.Commit()
}
