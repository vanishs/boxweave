package state

import (
	"context"
	"database/sql"
)

type OwnedVolumeSnapshot struct {
	ID        string `json:"snapshot_id"`
	VolumeID  string `json:"volume_id"`
	CreatedAt string `json:"native_created_at"`
}

const volumeSnapshotCreate = "volume_snapshot_create"
const volumeSnapshotPrefix = "VOL_SNAPSHOT:"

const ownedVolumeSnapshotSelect = `SELECT o.id, o.native_operation_id, substr(e.safe_detail,14)
 FROM operations o JOIN operation_events e ON e.operation_id=o.id
 WHERE o.layer=? AND o.resource_key='volume:'||? AND o.action='volume_snapshot_create'
 AND o.state='SUCCEEDED' AND e.state='VERIFYING' AND substr(e.safe_detail,1,13)='VOL_SNAPSHOT:'
 AND NOT EXISTS(SELECT 1 FROM operations d WHERE d.layer=o.layer AND d.resource_key=o.resource_key
 AND d.action='volume_snapshot_delete' AND d.state='SUCCEEDED'
 AND json_extract(CASE WHEN json_valid(d.safe_intent) THEN d.safe_intent ELSE '{}' END,'$.snapshot_id')=o.id)`

func makeVolumeSnapshot(id, volumeID, created string) OwnedVolumeSnapshot {
	return OwnedVolumeSnapshot{ID: id, VolumeID: volumeID, CreatedAt: created}
}

func readVolumeSnapshot(ctx context.Context, q credentialRowQuery, project, volumeID, id string) (OwnedVolumeSnapshot, error) {
	return readVolumeChild(ctx, q, ownedVolumeSnapshotSelect, project, volumeID, id, makeVolumeSnapshot)
}

func (s *Store) OwnedVolumeSnapshot(ctx context.Context, project, volumeID, id string) (OwnedVolumeSnapshot, error) {
	return readVolumeSnapshot(ctx, s.db, project, volumeID, id)
}

func (s *Store) ListOwnedVolumeSnapshots(ctx context.Context, project, volumeID, after string, limit int) ([]OwnedVolumeSnapshot, string, error) {
	return listVolumeChildren(ctx, s.db, ownedVolumeSnapshotSelect, project, volumeID, after, limit, makeVolumeSnapshot, func(v OwnedVolumeSnapshot) string { return v.ID })
}

func recordVolumeSnapshotIdentity(ctx context.Context, tx *sql.Tx, id, created string, now int64) error {
	return recordVolumeChildIdentity(ctx, tx, id, created, volumeSnapshotPrefix, now)
}

func (s *Store) RecordVolumeSnapshotIdentity(ctx context.Context, id, nativeID, created string) error {
	return s.recordVerifiedVolumeChild(ctx, id, nativeID, created, volumeSnapshotCreate, volumeSnapshotPrefix)
}
