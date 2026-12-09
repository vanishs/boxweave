package state

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestP3VolumeLedgerLifecycleAndRecovery(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const layer = "user-1001"
	const created = "2026-11-30T00:00:00Z"
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	must(s.RegisterOwnedBox(ctx, rUUID, layer, "owned", rUUID))
	admit := func(action, key, resource string, in VolumeIntent, extra ...string) (Receipt, error) {
		raw, err := json.Marshal(in)
		must(err)
		return s.AdmitScoped(ctx, Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: key, Action: action, RequestID: key, ResourceKey: resource, ResourceKeys: extra, BoxUUID: in.BoxID, Incarnation: in.BoxID, SafeIntent: raw})
	}
	in := VolumeIntent{Name: "data", SizeGiB: 1}
	r, err := admit("volume_create", "p3-create-original", volumeNameClaim(in.Name), in)
	must(err)
	must(s.Claim(ctx, r.ID))
	must(s.RecordVolumePreparation(ctx, r.ID, "pool"))
	must(s.RecordVolumeSyncAck(ctx, r.ID))
	if _, err := s.OwnedVolume(ctx, layer, r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("unverified create visible", err)
	}
	must(s.Unknown(ctx, r.ID, "VERIFYING", "TEST_LOST_ACK"))
	target, err := s.ReadRecoveryTarget(ctx, layer, r.ID)
	must(err)
	if !target.Volume.SyncAck || target.NativeID != "" {
		t.Fatal(target)
	}
	req := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: r.ID, Key: "p3-recover-create-original"}
	proof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("a", 64), Volume: target.Volume, VolumeCreatedAt: created}
	wrong := proof
	wrong.Volume.SyncAck = false
	if _, err := s.CommitScopedRecovery(ctx, req, target, wrong); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("wrong evidence accepted", err)
	}
	res, err := s.CommitScopedRecovery(ctx, req, target, proof)
	must(err)
	if res.Disposition != "SETTLED" || res.Receipt.NativeOperationID != "" {
		t.Fatal(res)
	}
	again, err := admit("volume_create", "p3-create-original", volumeNameClaim(in.Name), in)
	must(err)
	if !again.Duplicate || again.ID != r.ID {
		t.Fatal(again)
	}
	v, err := s.OwnedVolume(ctx, layer, r.ID)
	must(err)
	if v.Name != "data" || v.Pool != "pool" || v.CreatedAt != created || v.Attachment != nil {
		t.Fatal(v)
	}
	_, releaseRead, err := s.BeginVolumeFileRead(ctx, layer, r.ID)
	must(err)
	if _, err = admit("volume_delete", "p3-read-gate-delete", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID}); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("admitted delete during read gate", err)
	}
	if replay, err := admit("volume_create", "p3-create-original", volumeNameClaim(in.Name), in); err != nil || !replay.Duplicate {
		t.Fatal("read gate blocked exact replay", err)
	}
	releaseRead()
	fileIntent := VolumeIntent{VolumeID: r.ID, FilePath: "/fixture", FileBytes: 4, FileSHA256: hashTransferBytes([]byte("data")), FilePermissions: 0651}
	fileOriginal, err := admit("volume_file_create", "p3-file-create-original", volumeClaim(r.ID), fileIntent)
	must(err)
	if _, unlock, err := s.BeginVolumeFileRead(ctx, layer, r.ID); err == nil {
		unlock()
		t.Fatal("read gate ignored active file mutation")
	}
	must(s.Claim(ctx, fileOriginal.ID))
	must(s.RecordVolumeSyncAck(ctx, fileOriginal.ID))
	must(s.Verified(ctx, fileOriginal.ID))
	if _, err := s.OwnedVolume(ctx, "foreign", r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("foreign volume visible", err)
	}
	if _, err := admit("volume_create", "p3-duplicate-name", volumeNameClaim(in.Name), in); !errors.Is(err, ErrConflict) {
		t.Fatal("duplicate name accepted", err)
	}
	attach, err := admit("volume_attach", "p3-attach-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, BoxID: rUUID, Path: "/mnt/data", ReadOnly: true}, "box:owned")
	must(err)
	must(s.Claim(ctx, attach.ID))
	must(s.RecordVolumePolicy(ctx, attach.ID, strings.Repeat("b", 64)))
	must(s.NativeAck(ctx, attach.ID, rNative))
	must(s.Verified(ctx, attach.ID))
	v, err = s.OwnedVolume(ctx, layer, r.ID)
	must(err)
	if v.Attachment == nil || v.Attachment.BoxID != rUUID || v.Attachment.Path != "/mnt/data" || !v.Attachment.ReadOnly {
		t.Fatal(v)
	}
	filtered, next, err := s.ListOwnedVolumesAttached(ctx, layer, "", 1, rUUID)
	must(err)
	if len(filtered) != 1 || filtered[0].ID != r.ID || next != "" {
		t.Fatal(filtered, next)
	}
	filtered, next, err = s.ListOwnedVolumesAttached(ctx, "foreign", "", 1, rUUID)
	must(err)
	if len(filtered) != 0 || next != "" {
		t.Fatal("foreign attachment exposed", filtered, next)
	}
	if _, unlock, err := s.BeginVolumeFileRead(ctx, layer, r.ID); !errors.Is(err, ErrDependencyReview) {
		if unlock != nil {
			unlock()
		}
		t.Fatal("attached volume file read accepted", err)
	}
	if _, err := admit("volume_file_create", "p3-file-create-attached", volumeClaim(r.ID), fileIntent); !errors.Is(err, ErrDependencyReview) {
		t.Fatal("attached volume file mutation accepted", err)
	}
	if _, err := admit(volumeBackupCreate, "p1-backup-attached", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID}); !errors.Is(err, ErrDependencyReview) {
		t.Fatal("attached backup creation accepted", err)
	}
	if _, err := admit("volume_delete", "p3-delete-attached", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID}); !errors.Is(err, ErrDependencyReview) {
		t.Fatal("attached volume deletion accepted", err)
	}
	detach, err := admit("volume_detach", "p3-detach-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, BoxID: rUUID}, "box:owned")
	must(err)
	must(s.Claim(ctx, detach.ID))
	must(s.RecordVolumePolicy(ctx, detach.ID, strings.Repeat("b", 64)))
	must(s.NativeAck(ctx, detach.ID, rNative))
	must(s.Unknown(ctx, detach.ID, "VERIFYING", "TEST_LOST_ACK"))
	detachTarget, err := s.ReadRecoveryTarget(ctx, layer, detach.ID)
	must(err)
	if !detachTarget.Volume.PriorReadOnly || detachTarget.Volume.PriorPath != "/mnt/data" {
		t.Fatal(detachTarget.Volume)
	}
	detachRequest := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: detach.ID, Key: "c6-detach-recovery"}
	detachProof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("c", 64), NativeID: rNative, UUID: rUUID, Volume: detachTarget.Volume, LifecycleBinding: detachTarget.LifecycleBinding}
	_, err = s.CommitScopedRecovery(ctx, detachRequest, detachTarget, detachProof)
	must(err)
	filtered, next, err = s.ListOwnedVolumesAttached(ctx, layer, "", 1, rUUID)
	must(err)
	if len(filtered) != 0 || next != "" {
		t.Fatal("detached volume exposed", filtered, next)
	}

	copy, err := admit("volume_copy", "p3-copy-original", volumeNameClaim("copy"), VolumeIntent{Name: "copy", VolumeID: r.ID}, volumeClaim(r.ID))
	must(err)
	must(s.Claim(ctx, copy.ID))
	must(s.RecordVolumePreparation(ctx, copy.ID, "pool"))
	must(s.RecordVolumeCopySize(ctx, copy.ID, "1GiB"))
	must(s.NativeAck(ctx, copy.ID, rNative))
	must(s.RecordVolumeIdentity(ctx, copy.ID, rNative, VolumeIdentityEvidence{Pool: "pool", CreatedAt: created}))
	must(s.Verified(ctx, copy.ID))
	snapshot, err := admit(volumeSnapshotCreate, "c6-create-snapshot", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID})
	must(err)
	must(s.Claim(ctx, snapshot.ID))
	must(s.NativeAck(ctx, snapshot.ID, rNative))
	must(s.RecordVolumeSnapshotIdentity(ctx, snapshot.ID, rNative, created))
	if _, err = s.OwnedVolumeSnapshot(ctx, layer, r.ID, snapshot.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("unsettled snapshot visible", err)
	}
	must(s.Unknown(ctx, snapshot.ID, "VERIFYING", "TEST_LOST_ACK"))
	snapshotTarget, err := s.ReadRecoveryTarget(ctx, layer, snapshot.ID)
	must(err)
	snapshotRequest := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: snapshot.ID, Key: "c6-snapshot-recovery"}
	snapshotProof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("d", 64), NativeID: rNative, Volume: snapshotTarget.Volume, VolumeCreatedAt: created}
	_, err = s.CommitScopedRecovery(ctx, snapshotRequest, snapshotTarget, snapshotProof)
	must(err)
	snaps, cursor, err := s.ListOwnedVolumeSnapshots(ctx, layer, r.ID, "", 1)
	must(err)
	if len(snaps) != 1 || snaps[0].ID != snapshot.ID || snaps[0].CreatedAt != created || cursor != "" {
		t.Fatal(snaps, cursor)
	}
	if _, err = s.OwnedVolumeSnapshot(ctx, "foreign", r.ID, snapshot.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("foreign snapshot visible", err)
	}
	if _, err = admit("volume_snapshot_restore", "c6-wrong-parent-restore", volumeClaim(copy.ID), VolumeIntent{VolumeID: copy.ID, SnapshotID: snapshot.ID}); !errors.Is(err, ErrNotFound) {
		t.Fatal("wrong parent restore admitted", err)
	}
	restore, err := admit("volume_snapshot_restore", "c6-restore-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, SnapshotID: snapshot.ID})
	must(err)
	must(s.Claim(ctx, restore.ID))
	must(s.RecordVolumeSyncAck(ctx, restore.ID))
	must(s.Verified(ctx, restore.ID))
	deleteSnapshot, err := admit("volume_snapshot_delete", "c6-delete-snapshot", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, SnapshotID: snapshot.ID})
	must(err)
	must(s.Claim(ctx, deleteSnapshot.ID))
	must(s.NativeAck(ctx, deleteSnapshot.ID, rNative))
	must(s.Verified(ctx, deleteSnapshot.ID))
	if _, err = s.OwnedVolumeSnapshot(ctx, layer, r.ID, snapshot.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted snapshot visible", err)
	}
	backupIntent := VolumeIntent{VolumeID: r.ID}
	backup, err := admit(volumeBackupCreate, "p1-create-backup", volumeClaim(r.ID), backupIntent)
	must(err)
	replay, err := admit(volumeBackupCreate, "p1-create-backup", volumeClaim(r.ID), backupIntent)
	must(err)
	if !replay.Duplicate || replay.ID != backup.ID {
		t.Fatal("backup replay created another original", replay)
	}
	if _, err := admit(volumeBackupCreate, "p1-create-backup", volumeClaim(copy.ID), VolumeIntent{VolumeID: copy.ID}); !errors.Is(err, ErrConflict) {
		t.Fatal("changed backup replay accepted", err)
	}
	for _, action := range []string{volumeBackupCreate, "volume_delete", volumeSnapshotCreate} {
		if _, err := admit(action, "p1-busy-"+action, volumeClaim(r.ID), backupIntent); err == nil {
			t.Fatal("conflicting volume operation admitted", action)
		}
	}
	must(s.Claim(ctx, backup.ID))
	must(s.NativeAck(ctx, backup.ID, rNative))
	must(s.RecordVolumeBackupIdentity(ctx, backup.ID, rNative, created))
	if _, err = s.OwnedVolumeBackup(ctx, layer, r.ID, backup.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("unsettled backup visible", err)
	}
	must(s.Unknown(ctx, backup.ID, "VERIFYING", "TEST_LOST_ACK"))
	if _, err := admit(volumeBackupCreate, "p1-unknown-backup", volumeClaim(r.ID), backupIntent); err == nil {
		t.Fatal("UNKNOWN backup claim did not block conflicting admission")
	}
	backupTarget, err := s.ReadRecoveryTarget(ctx, layer, backup.ID)
	must(err)
	backupRequest := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: backup.ID, Key: "p1-backup-recovery"}
	backupProof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("e", 64), NativeID: rNative, Volume: backupTarget.Volume, VolumeCreatedAt: created}
	_, err = s.CommitScopedRecovery(ctx, backupRequest, backupTarget, backupProof)
	must(err)
	backups, cursor, err := s.ListOwnedVolumeBackups(ctx, layer, r.ID, "", 1)
	must(err)
	if len(backups) != 1 || backups[0].ID != backup.ID || backups[0].CreatedAt != created || cursor != "" {
		t.Fatal(backups, cursor)
	}
	if _, err = s.OwnedVolumeBackup(ctx, "foreign", r.ID, backup.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("foreign backup visible", err)
	}
	if _, err = admit("volume_backup_delete", "p1-wrong-parent-backup", volumeClaim(copy.ID), VolumeIntent{VolumeID: copy.ID, BackupID: backup.ID}); !errors.Is(err, ErrNotFound) {
		t.Fatal("wrong parent backup delete admitted", err)
	}
	finalReplay, err := admit(volumeBackupCreate, "p1-create-backup", volumeClaim(r.ID), backupIntent)
	must(err)
	if !finalReplay.Duplicate || finalReplay.ID != backup.ID || finalReplay.State != "SUCCEEDED" {
		t.Fatal("settled backup original replay mismatch", finalReplay)
	}
	deleteBackup, err := admit("volume_backup_delete", "p1-delete-backup", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID, BackupID: backup.ID})
	must(err)
	must(s.Claim(ctx, deleteBackup.ID))
	must(s.NativeAck(ctx, deleteBackup.ID, rNative))
	must(s.Verified(ctx, deleteBackup.ID))
	if _, err = s.OwnedVolumeBackup(ctx, layer, r.ID, backup.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted backup visible", err)
	}
	list, next, err := s.ListOwnedVolumes(ctx, layer, "", 1)
	must(err)
	if len(list) != 1 || next == "" {
		t.Fatal(list, next)
	}
	list, next, err = s.ListOwnedVolumes(ctx, layer, next, 1)
	must(err)
	if len(list) != 1 || next != "" {
		t.Fatal(list, next)
	}
	del, err := admit("volume_delete", "p3-delete-original", volumeClaim(r.ID), VolumeIntent{VolumeID: r.ID})
	must(err)
	must(s.Claim(ctx, del.ID))
	must(s.RecordVolumeSyncAck(ctx, del.ID))
	must(s.Verified(ctx, del.ID))
	if _, err := s.OwnedVolume(ctx, layer, r.ID); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted volume still visible", err)
	}
	_, err = s.OwnedVolume(ctx, layer, copy.ID)
	must(err)
}
