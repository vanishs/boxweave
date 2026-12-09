package native

import (
	"context"
	"net"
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
