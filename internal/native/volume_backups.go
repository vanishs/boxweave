package native

import (
	"context"
	"net/http"
	"time"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// VolumeBackupIdentity binds a managed backup to its immutable original ID and
// native creation time. The parent Volume is independently verified.
type VolumeBackupIdentity struct {
	ID        string
	CreatedAt string
}

func (b VolumeBackupIdentity) name() string { return "bw-volbackup-" + b.ID }

type VolumeBackupObservation struct {
	CreatedAt        string     `json:"native_created_at"`
	ExpiresAt        *time.Time `json:"observed_expires_at,omitempty"`
	VolumeOnly       bool       `json:"volume_only"`
	OptimizedStorage bool       `json:"optimized_storage"`
}

func projectVolumeBackup(volumeName string, backup VolumeBackupIdentity, item *api.StorageVolumeBackup) (VolumeBackupObservation, error) {
	if !publicationIDPattern.MatchString(backup.ID) || item == nil ||
		!archiveNameMatches(item.Name, volumeName, backup.name()) ||
		!item.VolumeOnly || item.OptimizedStorage || item.CreatedAt.IsZero() {
		return VolumeBackupObservation{}, ErrNotOwned
	}
	created := item.CreatedAt.UTC().Format(time.RFC3339Nano)
	if backup.CreatedAt != "" && backup.CreatedAt != created {
		return VolumeBackupObservation{}, ErrNotOwned
	}
	return VolumeBackupObservation{
		CreatedAt: created, ExpiresAt: optionalNativeTime(item.ExpiresAt),
		VolumeOnly: item.VolumeOnly, OptimizedStorage: item.OptimizedStorage,
	}, nil
}

func readExactVolumeBackup(c incus.InstanceServer, volume VolumeIdentity, backup VolumeBackupIdentity) (VolumeBackupObservation, error) {
	if !publicationIDPattern.MatchString(backup.ID) {
		return VolumeBackupObservation{}, ErrNotOwned
	}
	item, _, err := c.GetStorageVolumeBackup(volume.Pool, volumeNativeName(volume.ID), backup.name())
	if api.StatusErrorCheck(err, http.StatusNotFound) {
		return VolumeBackupObservation{}, ErrNotOwned
	}
	if err != nil {
		return VolumeBackupObservation{}, err
	}
	return projectVolumeBackup(volumeNativeName(volume.ID), backup, item)
}

// ObserveVolumeBackup verifies the exact parent and child rather than exposing
// native inventory. An expired or otherwise missing backup remains unavailable.
func (r Reader) ObserveVolumeBackup(ctx context.Context, volume VolumeIdentity, backup VolumeBackupIdentity) (VolumeBackupObservation, error) {
	if volume.CreatedAt == "" || backup.CreatedAt == "" {
		return VolumeBackupObservation{}, ErrNotOwned
	}
	c, err := r.confined(ctx)
	if err != nil {
		return VolumeBackupObservation{}, err
	}
	if !c.HasExtension("custom_volume_backup") {
		return VolumeBackupObservation{}, ErrNativeUnsupported
	}
	if _, _, err = exactVolume(c, r.Project, volume); err != nil {
		return VolumeBackupObservation{}, err
	}
	return readExactVolumeBackup(c, volume, backup)
}

// ChangeVolumeBackup admits only portable, volume-only backups of a detached
// managed filesystem volume. It returns the original native operation ID.
func (r Reader) ChangeVolumeBackup(ctx context.Context, volume VolumeIdentity, backup VolumeBackupIdentity, action string, expiry *time.Time) (string, error) {
	if volume.CreatedAt == "" || !publicationIDPattern.MatchString(backup.ID) ||
		(action != "create" && action != "delete") ||
		(action == "create" && backup.CreatedAt != "") ||
		(action == "delete" && backup.CreatedAt == "") ||
		(expiry != nil && (action != "create" || !expiry.After(time.Now()) || expiry.Nanosecond() != 0)) {
		return "", ErrNativeUnsupported
	}
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	if !c.HasExtension("custom_volume_backup") {
		return "", ErrNativeUnsupported
	}
	if err = archiveCapability(c, r.Project, "backup"); err != nil {
		return "", err
	}
	v, _, err := exactVolume(c, r.Project, volume)
	if err != nil {
		return "", err
	}
	if err = volumeAttachmentMatches(c, r.Project, v, volume, nil); err != nil {
		return "", err
	}
	if action == "create" {
		if _, _, err = c.GetStorageVolumeBackup(volume.Pool, v.Name, backup.name()); !api.StatusErrorCheck(err, http.StatusNotFound) {
			if err != nil {
				return "", err
			}
			return "", ErrNativeDependents
		}
		req := api.StorageVolumeBackupsPost{Name: backup.name(), VolumeOnly: true, OptimizedStorage: false}
		if expiry != nil {
			req.ExpiresAt = *expiry
		}
		op, err := c.CreateStorageVolumeBackup(volume.Pool, v.Name, req)
		if err != nil {
			return "", err
		}
		return environmentNativeID(op)
	}
	if _, err = readExactVolumeBackup(c, volume, backup); err != nil {
		return "", err
	}
	op, err := c.DeleteStorageVolumeBackup(volume.Pool, v.Name, backup.name())
	if err != nil {
		return "", err
	}
	return environmentNativeID(op)
}

func verifiedVolumeBackupTask(op *api.Operation, nativeID, project string, volume VolumeIdentity, backup VolumeBackupIdentity, action string) bool {
	if !validVolumeIdentity(volume) || volume.CreatedAt == "" || !publicationIDPattern.MatchString(backup.ID) ||
		(action != "create" && action != "delete") {
		return false
	}
	description := "Creating custom volume backup"
	if action == "delete" {
		description = "Deleting custom volume backup"
	}
	path := "/1.0/storage-pools/" + volume.Pool + "/volumes/custom/" + volumeNativeName(volume.ID)
	return verifiedNativeTask(op, nativeID, project, description, "storage_volumes", path) &&
		verifiedNativeTask(op, nativeID, project, description, "backups", path+"/backups/"+backup.name())
}

// VerifyVolumeBackup requires the original successful task for both resource
// references and an independent observation of the expected postcondition.
func (r Reader) VerifyVolumeBackup(ctx context.Context, volume VolumeIdentity, backup VolumeBackupIdentity, action, nativeID string, expiry *time.Time) (string, error) {
	if nativeID == "" || !validVolumeIdentity(volume) || volume.CreatedAt == "" ||
		!publicationIDPattern.MatchString(backup.ID) ||
		(action != "create" && action != "delete") ||
		(action == "delete" && (backup.CreatedAt == "" || expiry != nil)) {
		return "", ErrUnverified
	}
	op, err := r.ObserveUntilFinal(ctx, nativeID)
	if err != nil {
		return "", err
	}
	if !verifiedVolumeBackupTask(op, nativeID, r.Project, volume, backup, action) {
		return "", ErrUnverified
	}
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	v, _, err := exactVolume(c, r.Project, volume)
	if err != nil {
		return "", err
	}
	if err = volumeAttachmentMatches(c, r.Project, v, volume, nil); err != nil {
		return "", err
	}
	if action == "delete" {
		_, _, err = c.GetStorageVolumeBackup(volume.Pool, v.Name, backup.name())
		if api.StatusErrorCheck(err, http.StatusNotFound) {
			return "", nil
		}
		if err != nil {
			return "", err
		}
		return "", ErrUnverified
	}
	obs, err := readExactVolumeBackup(c, volume, backup)
	if err != nil {
		return "", err
	}
	if expiry != nil && (obs.ExpiresAt == nil || !obs.ExpiresAt.Equal(*expiry)) {
		return "", ErrUnverified
	}
	return obs.CreatedAt, nil
}
