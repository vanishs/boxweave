package state

import (
	"context"
	"database/sql"
	"errors"
	"time"
)

type OwnedVolumeBackup struct {
	ID        string `json:"backup_id"`
	VolumeID  string `json:"volume_id"`
	CreatedAt string `json:"native_created_at"`
}

const volumeBackupCreate = "volume_backup_create"
const volumeBackupPrefix = "VOL_BACKUP:"

const ownedVolumeBackupSelect = `SELECT o.id, o.native_operation_id, substr(e.safe_detail,12)
 FROM operations o JOIN operation_events e ON e.operation_id=o.id
 WHERE o.layer=? AND o.resource_key='volume:'||? AND o.action='volume_backup_create'
 AND o.state='SUCCEEDED' AND e.state='VERIFYING' AND substr(e.safe_detail,1,11)='VOL_BACKUP:'
 AND NOT EXISTS(SELECT 1 FROM operations d WHERE d.layer=o.layer AND d.resource_key=o.resource_key
 AND d.action='volume_backup_delete' AND d.state='SUCCEEDED'
 AND json_extract(CASE WHEN json_valid(d.safe_intent) THEN d.safe_intent ELSE '{}' END,'$.backup_id')=o.id)`

func scanOwnedVolumeBackup(row interface{ Scan(...any) error }, volumeID string) (OwnedVolumeBackup, error) {
	out := OwnedVolumeBackup{VolumeID: volumeID}
	var nativeID string
	if err := row.Scan(&out.ID, &nativeID, &out.CreatedAt); err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return OwnedVolumeBackup{}, ErrNotFound
		}
		return OwnedVolumeBackup{}, err
	}
	if !validHexID(out.ID) || !validEnvironmentNativeID(nativeID) || !validVolumeSnapshotTime(out.CreatedAt) {
		return OwnedVolumeBackup{}, ErrResourceLocked
	}
	return out, nil
}

func readVolumeBackup(ctx context.Context, q credentialRowQuery, project, volumeID, id string) (OwnedVolumeBackup, error) {
	if project == "" || !validHexID(volumeID) || !validHexID(id) {
		return OwnedVolumeBackup{}, ErrInvalid
	}
	return scanOwnedVolumeBackup(q.QueryRowContext(ctx, ownedVolumeBackupSelect+" AND o.id=?", project, volumeID, id), volumeID)
}

func (s *Store) OwnedVolumeBackup(ctx context.Context, project, volumeID, id string) (OwnedVolumeBackup, error) {
	return readVolumeBackup(ctx, s.db, project, volumeID, id)
}

func (s *Store) ListOwnedVolumeBackups(ctx context.Context, project, volumeID, after string, limit int) ([]OwnedVolumeBackup, string, error) {
	if project == "" || !validHexID(volumeID) || after != "" && !validHexID(after) || limit < 0 || limit > 50 {
		return nil, "", ErrInvalid
	}
	if limit == 0 {
		limit = 20
	}
	rows, err := s.db.QueryContext(ctx, ownedVolumeBackupSelect+" AND o.id>? ORDER BY o.id LIMIT ?", project, volumeID, after, limit+1)
	if err != nil {
		return nil, "", err
	}
	defer rows.Close()
	out := make([]OwnedVolumeBackup, 0, limit)
	for rows.Next() {
		snap, err := scanOwnedVolumeBackup(rows, volumeID)
		if err != nil {
			return nil, "", err
		}
		if len(out) == limit {
			return out, out[len(out)-1].ID, nil
		}
		out = append(out, snap)
	}
	return out, "", rows.Err()
}

func recordVolumeBackupIdentity(ctx context.Context, tx *sql.Tx, id, created string, now int64) error {
	if !validVolumeSnapshotTime(created) {
		return ErrInvalid
	}
	detail := volumeBackupPrefix + created
	var existing, matching int
	err := tx.QueryRowContext(ctx, `SELECT COUNT(*), COALESCE(SUM(CASE WHEN state='VERIFYING' AND safe_detail=? THEN 1 ELSE 0 END),0)
 FROM operation_events WHERE operation_id=? AND substr(safe_detail,1,11)='VOL_BACKUP:'`, detail, id).Scan(&existing, &matching)
	if err != nil || existing > 1 || existing != matching {
		return ErrResourceLocked
	}
	if existing == 1 {
		return nil
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'VERIFYING',?)", id, now, detail)
	return err
}

func (s *Store) RecordVolumeBackupIdentity(ctx context.Context, id, nativeID, created string) error {
	if !validEnvironmentNativeID(nativeID) {
		return ErrInvalid
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var n int
	if err = tx.QueryRowContext(ctx, "SELECT COUNT(*) FROM operations WHERE id=? AND native_operation_id=? AND action=? AND state='VERIFYING'", id, nativeID, volumeBackupCreate).Scan(&n); err != nil || n != 1 {
		return ErrState
	}
	if err = recordVolumeBackupIdentity(ctx, tx, id, created, time.Now().UnixNano()); err != nil {
		return err
	}
	return tx.Commit()
}
