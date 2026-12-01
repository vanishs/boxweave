package native

import (
	"context"
	"net/http"
	"time"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/lxc/incus/v7/shared/util"
)

type VolumeSnapshotIdentity struct {
	ID        string
	CreatedAt string
}

func (s VolumeSnapshotIdentity) name() string { return "bw-volsnap-" + s.ID }

func exactVolumeSnapshot(c incus.InstanceServer, volume VolumeIdentity, snapshot VolumeSnapshotIdentity) (string, error) {
	if !publicationIDPattern.MatchString(snapshot.ID) {
		return "", ErrNotOwned
	}
	name := volumeNativeName(volume.ID)
	item, _, err := c.GetStoragePoolVolumeSnapshot(volume.Pool, "custom", name, snapshot.name())
	if api.StatusErrorCheck(err, http.StatusNotFound) {
		return "", ErrNotOwned
	}
	if err != nil {
		return "", err
	}
	if item == nil || !archiveNameMatches(item.Name, name, snapshot.name()) || item.Config[managedVolumeKey] != volume.ID ||
		item.ContentType != "filesystem" || item.CreatedAt.IsZero() {
		return "", ErrNotOwned
	}
	created := item.CreatedAt.UTC().Format(time.RFC3339Nano)
	if snapshot.CreatedAt != "" && created != snapshot.CreatedAt {
		return "", ErrNotOwned
	}
	return created, nil
}

func (r Reader) ObserveVolumeSnapshot(ctx context.Context, volume VolumeIdentity, snap VolumeSnapshotIdentity) (string, error) {
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	if _, _, err = exactVolume(c, r.Project, volume); err != nil {
		return "", err
	}
	return exactVolumeSnapshot(c, volume, snap)
}

func (r Reader) ChangeVolumeSnapshot(ctx context.Context, volume VolumeIdentity, snap VolumeSnapshotIdentity, action string) (string, error) {
	if !publicationIDPattern.MatchString(snap.ID) || action != "create" && action != "restore" && action != "delete" || action != "create" && snap.CreatedAt == "" {
		return "", ErrNativeUnsupported
	}
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	if !c.HasExtension("storage_api_volume_snapshots") {
		return "", ErrNativeUnsupported
	}
	if err = archiveCapability(c, r.Project, "snapshot"); err != nil {
		return "", err
	}
	v, etag, err := exactVolume(c, r.Project, volume)
	if err != nil {
		return "", err
	}
	if err = volumeAttachmentMatches(c, r.Project, v, volume, nil); err != nil {
		return "", err
	}
	if action == "create" {
		if _, _, err = c.GetStoragePoolVolumeSnapshot(volume.Pool, "custom", v.Name, snap.name()); !api.StatusErrorCheck(err, http.StatusNotFound) {
			if err != nil {
				return "", err
			}
			return "", ErrNativeDependents
		}
		op, err := c.CreateStoragePoolVolumeSnapshot(volume.Pool, "custom", v.Name, api.StorageVolumeSnapshotsPost{Name: snap.name()})
		if err != nil {
			return "", err
		}
		return environmentNativeID(op)
	}
	if _, err = exactVolumeSnapshot(c, volume, snap); err != nil {
		return "", err
	}
	if action == "delete" {
		op, err := c.DeleteStoragePoolVolumeSnapshot(volume.Pool, "custom", v.Name, snap.name())
		if err != nil {
			return "", err
		}
		return environmentNativeID(op)
	}
	// The native restore implementation can prune siblings on these
	// configurations. Do not opt in to that behavior.
	pool, _, err := c.GetStoragePool(volume.Pool)
	if err != nil {
		return "", err
	}
	if pool == nil || pool.Name != volume.Pool {
		return "", ErrUnverified
	}
	if !volumeSnapshotRestoreSafe(v.Config, pool.Config) || v.Config["block.type"] == "qcow2" {
		return "", ErrNativeUnsupported
	}
	if etag == "" {
		return "", ErrUnverified
	}
	// Some native backends delete newer snapshots during restore. Do not
	// authorize that implicit second effect. A same-time sibling is ambiguous.
	snapshots, err := c.GetStoragePoolVolumeSnapshots(volume.Pool, "custom", v.Name)
	if err != nil {
		return "", err
	}
	cutoff, err := time.Parse(time.RFC3339Nano, snap.CreatedAt)
	if err != nil || cutoff.IsZero() {
		return "", ErrUnverified
	}
	found := false
	for _, item := range snapshots {
		if archiveNameMatches(item.Name, v.Name, snap.name()) {
			if found || !item.CreatedAt.Equal(cutoff) {
				return "", ErrUnverified
			}
			found = true
		} else if item.CreatedAt.IsZero() || !item.CreatedAt.Before(cutoff) {
			return "", ErrNativeDependents
		}
	}
	if !found {
		return "", ErrUnverified
	}
	// Restore is a synchronous native API. Do not send config; the update
	// endpoint uses nil config for a restore-only request.
	return "", c.UpdateStoragePoolVolume(volume.Pool, "custom", v.Name, api.StorageVolumePut{Restore: snap.name()}, etag)
}

// Incus drivers may implicitly delete newer snapshots when restore is allowed
// to prune them. Match the volume-over-pool config inheritance used by Incus;
// refuse enabled or unrecognized values without changing either configuration.
func volumeSnapshotRestoreSafe(volume, pool map[string]string) bool {
	for _, key := range []string{"zfs.remove_snapshots", "linstor.remove_snapshots", "truenas.remove_snapshots"} {
		value, present := volume[key]
		if !present {
			value = pool["volume."+key]
		}
		if !util.IsFalseOrEmpty(value) {
			return false
		}
	}
	return true
}

func (r Reader) VerifyVolumeSnapshot(ctx context.Context, volume VolumeIdentity, snap VolumeSnapshotIdentity, action, nativeID string) (string, error) {
	if !validVolumeIdentity(volume) || !publicationIDPattern.MatchString(snap.ID) || action != "create" && action != "delete" && action != "restore" || action != "create" && snap.CreatedAt == "" {
		return "", ErrUnverified
	}
	if action != "restore" {
		if nativeID == "" {
			return "", ErrUnverified
		}
		op, err := r.ObserveUntilFinal(ctx, nativeID)
		if err != nil {
			return "", err
		}
		description := "Creating storage volume snapshot"
		if action == "delete" {
			description = "Deleting storage volume snapshot"
		}
		path := "/1.0/storage-pools/" + volume.Pool + "/volumes/custom/" + volumeNativeName(volume.ID) + "/snapshots/" + snap.name()
		if !verifiedNativeTask(op, nativeID, r.Project, description, "storage_volume_snapshots", path) {
			return "", ErrUnverified
		}
	} else if nativeID != "" {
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
		_, _, err = c.GetStoragePoolVolumeSnapshot(volume.Pool, "custom", v.Name, snap.name())
		if api.StatusErrorCheck(err, http.StatusNotFound) {
			return "", nil
		}
		if err != nil {
			return "", err
		}
		return "", ErrUnverified
	}
	return exactVolumeSnapshot(c, volume, snap)
}
