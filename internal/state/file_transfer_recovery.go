package state

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"time"
)

// Called only at startup under the exclusive controller serve lock, after
// generic Recover classified interrupted originals. No native dispatch.
func (s *Store) RecoverFileTransfers(ctx context.Context) error {
	rows, e := s.db.QueryContext(ctx, `SELECT t.begin_operation_id,o.layer FROM file_transfers t JOIN operations o ON o.id=t.begin_operation_id WHERE t.state='UNKNOWN' AND t.stage_released=0 AND t.stage_inode IS NOT NULL AND EXISTS(SELECT 1 FROM file_transfer_ranges r WHERE r.begin_operation_id=t.begin_operation_id AND r.state='PENDING') LIMIT ?`, TransferMaxStages)
	if e != nil {
		return e
	}
	type item struct{ id, layer string }
	var list []item
	for rows.Next() {
		var x item
		if e = rows.Scan(&x.id, &x.layer); e != nil {
			rows.Close()
			return e
		}
		list = append(list, x)
	}
	e = rows.Err()
	rows.Close()
	if e != nil {
		return e
	}
	for _, x := range list {
		if e = s.recoverTransferRange(ctx, x.id, x.layer); e != nil {
			return e
		}
	}
	return s.CollectFileTransfers(ctx, time.Now())
}
func (s *Store) recoverTransferRange(ctx context.Context, id, layer string) error {
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		return e
	}
	t, e := readTransfer(ctx, tx, layer, id)
	if e != nil {
		tx.Rollback()
		return e
	}
	p, e := transferPrefix(ctx, tx, t)
	tx.Rollback()
	if e != nil {
		return e
	}
	if t.State != "UNKNOWN" || t.BeginState != "SUCCEEDED" || p.Pending == nil || p.PendingState != "UNKNOWN" || t.FinalID != "" {
		return nil
	}
	// Absence, mismatched identity, partial bytes or digest disagreement leave
	// the original UNKNOWN and the reservation intact.
	root, e := s.openTransferDirectory(false)
	if e != nil {
		return nil
	}
	defer root.Close()
	f, e := openTransferStage(root, t.StageID, t.Identity, os.O_RDWR)
	if e != nil {
		return nil
	}
	defer f.Close()
	info, e := f.Stat()
	if e != nil {
		return nil
	}
	r := *p.Pending
	if r.Length <= 0 || r.Length > TransferChunkBytes {
		return ErrState
	}
	next, rangeState, reason := "FAILED", "FAILED_NO_EFFECT", "FILE_RANGE_RESTART_NO_EFFECT_VERIFIED"
	if info.Size() == r.Offset+r.Length {
		data := make([]byte, r.Length)
		n, e := f.ReadAt(data, r.Offset)
		if e != nil || int64(n) != r.Length {
			return nil
		}
		h := sha256.Sum256(data)
		if hex.EncodeToString(h[:]) != p.PendingHash {
			return nil
		}
		next, rangeState, reason = "SUCCEEDED", "VERIFIED", "FILE_RANGE_RESTART_BYTES_VERIFIED"
	} else if info.Size() != r.Offset {
		return nil
	}
	if e = f.Sync(); e != nil {
		return nil
	}
	after, e := f.Stat()
	if e != nil || after.Size() != info.Size() {
		return nil
	}
	tx, e = s.db.BeginTx(ctx, nil)
	if e != nil {
		return e
	}
	defer tx.Rollback()
	current, e := readTransfer(ctx, tx, layer, id)
	if e != nil {
		return e
	}
	cp, e := transferPrefix(ctx, tx, current)
	if e != nil {
		return e
	}
	if current.State != "UNKNOWN" || current.Identity != t.Identity || cp.Pending == nil || *cp.Pending != r || cp.PendingState != "UNKNOWN" || cp.PendingHash != p.PendingHash || cp.Prefix != p.Prefix {
		return ErrState
	}
	if e = oneTransferRow(tx.ExecContext(ctx, "UPDATE file_transfer_ranges SET state=? WHERE operation_id=? AND state='PENDING'", rangeState, r.OperationID)); e != nil {
		return e
	}
	if e = oneTransferRow(tx.ExecContext(ctx, "UPDATE file_transfers SET state='OPEN' WHERE begin_operation_id=? AND state='UNKNOWN'", id)); e != nil {
		return e
	}
	now := time.Now().UnixNano()
	class := ""
	if next == "FAILED" {
		class = reason
	}
	if e = oneTransferRow(tx.ExecContext(ctx, "UPDATE operations SET state=?,error_class=?,updated_at=? WHERE id=? AND state='UNKNOWN' AND native_operation_id=''", next, class, now, r.OperationID)); e != nil {
		return e
	}
	if _, e = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,?,?)", r.OperationID, now, next, reason); e != nil {
		return e
	}
	return tx.Commit()
}
