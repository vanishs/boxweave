package state

import (
	"context"
	"database/sql"
	"time"
)

// settleRecoveredCreateTx settles the independently proved Scoped recovery path.
// Keep the original transaction, ownership and durable event semantics together.
func settleRecoveredCreateTx(ctx context.Context, tx *sql.Tx, t RecoveryTarget, p RecoveryProof) error {
	now := time.Now().UnixNano()
	if _, err := tx.ExecContext(ctx, "INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) VALUES(?,?,?,?,'OWNED',?)", p.UUID, t.Layer, t.Name, p.UUID, now); err != nil {
		return err
	}
	if err := insertVerifiedCreateBinding(ctx, tx, t.ID, t.Layer, p.UUID, p.CreateBinding, now); err != nil {
		return err
	}
	phase, class, detail := "SUCCEEDED", "", "RECOVERY_SCOPED_CREATE_ATOMIC_NO_REPLAY"
	if p.ScopedLifecycle.StartFailed {
		phase, class, detail = "FAILED", ScopedCreateStartFailedClass, scopedCreateStartFailedEvent
	}
	res, err := tx.ExecContext(ctx, "UPDATE operations SET box_uuid=?,incarnation=?,state=?,error_class=?,updated_at=? WHERE id=? AND state='UNKNOWN' AND box_uuid='' AND incarnation='' AND updated_at=?", p.UUID, p.UUID, phase, class, now, t.ID, t.UpdatedAt)
	if err != nil {
		return err
	}
	n, err := res.RowsAffected()
	if err != nil || n != 1 {
		return ErrConflict
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,?,?)", t.ID, now, phase, detail)
	return err
}
