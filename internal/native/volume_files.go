package native

import (
	"context"
	"io"
	"net"
	"os"
	"time"

	"github.com/pkg/sftp"
)

// VolumeFiles targets only the exact detached, managed filesystem Volume.
// The SDK upgrade uses the same scoped Unix endpoint and bounded lifetime
// as BoxFiles; no helper Box, direct host path or new native authority.
func (r Reader) VolumeFiles(v VolumeIdentity) FileEngine {
	return FileEngine{volumeRoot: true, open: func(ctx context.Context, limit int64, timeout time.Duration) (*sftp.Client, func(), *sftpReadBudget, func() error, error) {
		ctx, cancel := context.WithTimeout(ctx, timeout)
		fail := func(err error) (*sftp.Client, func(), *sftpReadBudget, func() error, error) {
			cancel()
			return nil, nil, nil, nil, err
		}
		if v.CreatedAt == "" {
			return fail(ErrNotOwned)
		}
		c, err := r.confined(ctx)
		if err != nil {
			return fail(err)
		}
		if !c.HasExtension("custom_volume_sftp") {
			return fail(ErrNativeUnsupported)
		}
		if _, err = observeVolume(c, r.Project, v, nil, false); err != nil {
			return fail(err)
		}
		verify := func() error {
			_, err := r.ObserveVolume(ctx, v, nil, false)
			if err != nil {
				return err
			}
			return ctx.Err()
		}
		conn, closeConn, err := openBoundedFileConn(ctx, c, r.Socket, r.Project, func() (net.Conn, error) {
			return c.GetStoragePoolVolumeFileSFTPConn(v.Pool, "custom", volumeNativeName(v.ID))
		})
		if err != nil {
			return fail(err)
		}
		return finishFileSession(ctx, cancel, conn, closeConn, limit, verify)
	}}
}

// VerifyVolumeFile is observation only. A caller must have an acknowledged
// successful original SFTP effect before using this as recovery evidence.
func (r Reader) VerifyVolumeFile(ctx context.Context, v VolumeIdentity, p string, size int64, digest string, permissions int) error {
	if !SafeGuestFilePath(p) || size < 0 || size > MaxGuestTransferBytes || permissions < 0 || permissions > 512 {
		return ErrUnverified
	}
	engine := r.VolumeFiles(v)
	meta, err := engine.Stat(ctx, p)
	if err != nil {
		return err
	}
	if digest == "" {
		if size != 0 || permissions != 0 || meta.Type != "directory" {
			return ErrUnverified
		}
		return nil
	}
	if len(digest) != 64 || meta.Type != "file" || meta.Size != size ||
		permissions != 0 && (meta.Mode.Perm() != os.FileMode(permissions-1) || meta.Mode&(os.ModeSetuid|os.ModeSetgid|os.ModeSticky) != 0) {
		return ErrUnverified
	}
	obs, err := engine.Export(ctx, p, io.Discard)
	if err != nil {
		return err
	}
	if obs.SHA256 != digest || obs.Bytes != size {
		return ErrUnverified
	}
	after, err := engine.Stat(ctx, p)
	if err != nil || !guestFileMetadataEqual(after, meta) {
		return ErrUnverified
	}
	return nil
}
