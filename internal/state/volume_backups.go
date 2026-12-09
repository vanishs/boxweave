package state

import (
	"context"
	"database/sql"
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

func makeVolumeBackup(id, volumeID, created string) OwnedVolumeBackup {
	return OwnedVolumeBackup{ID: id, VolumeID: volumeID, CreatedAt: created}
}

func readVolumeBackup(ctx context.Context, q credentialRowQuery, project, volumeID, id string) (OwnedVolumeBackup, error) {
	return readVolumeChild(ctx, q, ownedVolumeBackupSelect, project, volumeID, id, makeVolumeBackup)
}

func (s *Store) OwnedVolumeBackup(ctx context.Context, project, volumeID, id string) (OwnedVolumeBackup, error) {
	return readVolumeBackup(ctx, s.db, project, volumeID, id)
}

func (s *Store) ListOwnedVolumeBackups(ctx context.Context, project, volumeID, after string, limit int) ([]OwnedVolumeBackup, string, error) {
	return listVolumeChildren(ctx, s.db, ownedVolumeBackupSelect, project, volumeID, after, limit, makeVolumeBackup, func(v OwnedVolumeBackup) string { return v.ID })
}

func recordVolumeBackupIdentity(ctx context.Context, tx *sql.Tx, id, created string, now int64) error {
	return recordVolumeChildIdentity(ctx, tx, id, created, volumeBackupPrefix, now)
}

func (s *Store) RecordVolumeBackupIdentity(ctx context.Context, id, nativeID, created string) error {
	return s.recordVerifiedVolumeChild(ctx, id, nativeID, created, volumeBackupCreate, volumeBackupPrefix)
}
