package native

import (
	"archive/tar"
	"compress/gzip"
	"context"
	"fmt"
	"io"
	"time"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/resourcepolicy"
	"go.yaml.in/yaml/v4"
)

// ExportVolumeBackup streams the exact detached Volume, or its exact managed
// named backup, through the caller's bounded private Artifact writer.
func (r Reader) ExportVolumeBackup(ctx context.Context, v VolumeIdentity, b *VolumeBackupIdentity, writer io.WriteSeeker) (int64, error) {
	if v.CreatedAt == "" || writer == nil || b != nil && b.CreatedAt == "" {
		return 0, ErrNativeUnsupported
	}
	c, err := r.confined(ctx)
	if err != nil {
		return 0, err
	}
	if !c.HasExtension("custom_volume_backup") || b == nil && !c.HasExtension("direct_backup") {
		return 0, ErrNativeUnsupported
	}
	if err = archiveCapability(c, r.Project, "backup"); err != nil {
		return 0, err
	}
	check := func() error {
		obj, _, err := exactVolume(c, r.Project, v)
		if err != nil {
			return err
		}
		if err = volumeAttachmentMatches(c, r.Project, obj, v, nil); err != nil {
			return err
		}
		if b != nil {
			_, err = readExactVolumeBackup(c, v, *b)
		}
		return err
	}
	if err = check(); err != nil {
		return 0, err
	}
	req := &incus.BackupFileRequest{BackupFile: writer}
	start, err := writer.Seek(0, io.SeekCurrent)
	if err != nil || start != 0 {
		return 0, ErrUnverified
	}
	var reported int64
	if b == nil {
		err = c.CreateStorageVolumeBackupStream(v.Pool, volumeNativeName(v.ID), api.StorageVolumeBackupsPost{VolumeOnly: true, OptimizedStorage: false, CompressionAlgorithm: "gzip"}, req)
	} else {
		reply, e := c.GetStorageVolumeBackupFile(v.Pool, volumeNativeName(v.ID), b.name(), req)
		err = e
		if err == nil {
			if reply == nil || reply.Size <= 0 {
				return 0, ErrUnverified
			}
			reported = reply.Size
		}
	}
	if err != nil {
		return 0, err
	}
	n, err := writer.Seek(0, io.SeekCurrent)
	if err != nil || n <= 0 || b != nil && reported != n {
		return 0, ErrUnverified
	}
	if err = check(); err != nil {
		return 0, err
	}
	return n, ctx.Err()
}

type volumeImportIndex struct {
	Name      string `yaml:"name"`
	Backend   string `yaml:"backend"`
	Pool      string `yaml:"pool"`
	Type      string `yaml:"type"`
	Optimized bool   `yaml:"optimized"`
	Config    struct {
		Volume api.StorageVolume `yaml:"volume"`
	} `yaml:"config"`
}

func newVolumeImportIndex(target VolumeIdentity, project, backend string, size int64, description *string, now time.Time) ([]byte, error) {
	if !validVolumeIdentity(target) || target.CreatedAt != "" || !resourcepolicy.ValidVolume(size) || description != nil && len(*description) > 512 {
		return nil, ErrNativeUnsupported
	}
	name := volumeNativeName(target.ID)
	index := volumeImportIndex{Name: name, Backend: backend, Pool: target.Pool, Type: "custom"}
	index.Config.Volume = api.StorageVolume{
		Name: name, Type: "custom", ContentType: "filesystem", Project: project, CreatedAt: now.UTC().Truncate(time.Second),
		StorageVolumePut: api.StorageVolumePut{Config: api.ConfigMap{managedVolumeKey: target.ID, "size": fmt.Sprintf("%dGiB", size)}},
	}
	if description != nil {
		index.Config.Volume.Description = *description
	}
	return yaml.Marshal(index)
}

type boundedVolumeImportWriter struct {
	w         io.Writer
	remaining int64
}

func (w *boundedVolumeImportWriter) Write(p []byte) (int, error) {
	if int64(len(p)) > w.remaining {
		return 0, fmt.Errorf("normalized volume archive exceeds import byte limit")
	}
	n, err := w.w.Write(p)
	w.remaining -= int64(n)
	return n, err
}

// ImportVolumeBackup never sends original metadata to Incus. Validate the
// complete immutable Artifact first, then stream a reconstructed archive with
// a fresh identity, explicit size and optional description. No local extraction
// or second on-disk archive. An error after dispatch is ambiguous.
func (r Reader) ImportVolumeBackup(ctx context.Context, target VolumeIdentity, input io.ReadSeeker, size int64, description *string, maxArchiveBytes int64) (string, error) {
	if input == nil || maxArchiveBytes <= 0 || !validVolumeIdentity(target) || target.CreatedAt != "" || !resourcepolicy.ValidVolume(size) {
		return "", ErrNativeUnsupported
	}
	logical, err := scanVolumeBackup(ctx, input, "", nil, nil)
	if err != nil {
		return "", err
	}
	bytes, ok := resourcepolicy.BytesForGiB(size)
	if !ok || logical > bytes {
		return "", archiveFormatError("VOLUME_ARCHIVE_SIZE")
	}
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	if !c.HasExtension("custom_volume_backup") || !c.HasExtension("backup_override_name") {
		return "", ErrNativeUnsupported
	}
	if err = archiveCapability(c, r.Project, "backup"); err != nil {
		return "", err
	}
	if err = volumeNamespace(c, r.Project); err != nil {
		return "", err
	}
	pool, _, err := c.GetStoragePool(target.Pool)
	if err != nil {
		return "", err
	}
	if !StoragePoolReady(pool) {
		return "", ErrNativeUnsupported
	}
	index, err := newVolumeImportIndex(target, r.Project, pool.Driver, size, description, time.Now())
	if err != nil {
		return "", err
	}
	if err = volumeMustBeAbsent(c, target); err != nil {
		return "", err
	}
	reader, writer := io.Pipe()
	defer reader.Close()
	stop := context.AfterFunc(ctx, func() { _ = reader.CloseWithError(ctx.Err()) })
	defer stop()
	done := make(chan error, 1)
	go func() {
		z := gzip.NewWriter(&boundedVolumeImportWriter{w: writer, remaining: maxArchiveBytes})
		tw := tar.NewWriter(z)
		_, err := scanVolumeBackup(ctx, input, "", tw, index)
		if err == nil {
			err = tw.Close()
		}
		if err == nil {
			err = z.Close()
		}
		_ = writer.CloseWithError(err)
		done <- err
	}()
	op, nativeErr := c.CreateStoragePoolVolumeFromBackup(target.Pool, incus.StorageVolumeBackupArgs{Name: volumeNativeName(target.ID), BackupFile: reader})
	_ = reader.Close()
	produceErr := <-done
	var id string
	if op != nil {
		id, err = environmentNativeID(op)
		if err != nil {
			return "", err
		}
	}
	if nativeErr != nil {
		return id, fmt.Errorf("volume import native request failed: %v", nativeErr)
	}
	if produceErr != nil || id == "" {
		return id, ErrUnverified
	}
	return id, nil
}

// VerifyImportedVolume ties the new Volume to the original native restore
// task and independently verifies new managed identity, config and absence of
// dependent children. It never repeats an import.
func (r Reader) VerifyImportedVolume(ctx context.Context, target VolumeIdentity, nativeID string, size int64, description *string) (string, error) {
	if !validVolumeIdentity(target) || target.CreatedAt != "" || !resourcepolicy.ValidVolume(size) {
		return "", ErrUnverified
	}
	op, err := r.ObserveUntilFinal(ctx, nativeID)
	if err != nil {
		return "", err
	}
	path := "/1.0/storage-pools/" + target.Pool + "/volumes/custom/" + volumeNativeName(target.ID)
	if !verifiedNativeTask(op, nativeID, r.Project, "Restoring custom volume backup", "storage_volumes", path) {
		return "", ErrUnverified
	}
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	v, _, err := exactVolume(c, r.Project, target)
	if err != nil {
		return "", err
	}
	desc := ""
	if description != nil {
		desc = *description
	}
	if v.CreatedAt.IsZero() || v.Description != desc || !volumeSizeMatches(v.Config["size"], size) || len(v.UsedBy) != 0 {
		return "", ErrUnverified
	}
	snaps, err := c.GetStoragePoolVolumeSnapshotNames(target.Pool, "custom", v.Name)
	if err != nil {
		return "", err
	}
	backups, err := c.GetStorageVolumeBackupNames(target.Pool, v.Name)
	if err != nil {
		return "", err
	}
	if len(snaps) != 0 || len(backups) != 0 {
		return "", ErrUnverified
	}
	return v.CreatedAt.UTC().Format(time.RFC3339Nano), nil
}
