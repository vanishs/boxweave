package native

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"os"
	"time"

	"github.com/pkg/sftp"
)

// Internal native observations, not newly advertised MCP modes. Callers
// debit the remaining aggregate budget and revalidate ownership and token.
const (
	MaxGuestScanBytes int64 = 32 << 20
	guestStreamBuffer       = 128 << 10
)

type GuestFileMetadata struct {
	Name    string
	Type    string
	Size    int64
	Mode    os.FileMode
	ModTime time.Time
	UID     *uint32
	GID     *uint32
}

type GuestDigestObservation struct {
	Metadata     GuestFileMetadata
	CoveredBytes int64
	SHA256       string
	Complete     bool
}

func guestMetadata(info os.FileInfo) GuestFileMetadata {
	out := GuestFileMetadata{Name: info.Name(), Type: guestFileType(info), Size: info.Size(), Mode: info.Mode(), ModTime: info.ModTime()}
	out.UID, out.GID = guestOwnerIDs(info)
	return out
}

// guestOwnerIDs reports numeric guest UID/GID from an SFTP FileStat. Fixtures
// whose Sys() is not *sftp.FileStat omit the fields. A reported 0 is treated
// as root; the SFTP client library does not preserve a missing UIDGID flag.
func guestOwnerIDs(info os.FileInfo) (*uint32, *uint32) {
	if info == nil {
		return nil, nil
	}
	st, ok := info.Sys().(*sftp.FileStat)
	if !ok || st == nil {
		return nil, nil
	}
	uid, gid := st.UID, st.GID
	return &uid, &gid
}

func guestOwnerUnchanged(before, after os.FileInfo) bool {
	bu, bg := guestOwnerIDs(before)
	au, ag := guestOwnerIDs(after)
	if (bu == nil) != (au == nil) || (bg == nil) != (ag == nil) {
		return false
	}
	if bu != nil && *bu != *au {
		return false
	}
	if bg != nil && *bg != *ag {
		return false
	}
	return true
}

func guestMetadataUnchanged(before, after os.FileInfo) bool {
	return before != nil && after != nil && before.Size() >= 0 &&
		before.Size() == after.Size() && before.Mode() == after.Mode() &&
		before.ModTime().Equal(after.ModTime()) && guestOwnerUnchanged(before, after)
}

func uint32PtrEqual(a, b *uint32) bool {
	if (a == nil) != (b == nil) {
		return false
	}
	return a == nil || *a == *b
}

// guestFileMetadataEqual compares observed metadata by value. UID/GID are
// pointers, so struct inequality would treat two independent observations of
// the same owner as a change.
func guestFileMetadataEqual(a, b GuestFileMetadata) bool {
	return a.Name == b.Name && a.Type == b.Type && a.Size == b.Size && a.Mode == b.Mode &&
		a.ModTime.Equal(b.ModTime) && uint32PtrEqual(a.UID, b.UID) && uint32PtrEqual(a.GID, b.GID)
}

// Read exactly the observed prefix. No extra probe byte beyond the budget,
// and no snapshot or fabricated whole-file digest.
func digestGuestPrefix(reader io.Reader, size, limit int64) (GuestDigestObservation, error) {
	return digestGuestPrefixContext(context.Background(), reader, size, limit)
}

func digestGuestPrefixContext(ctx context.Context, reader io.Reader, size, limit int64) (GuestDigestObservation, error) {
	var out GuestDigestObservation
	if e := ctx.Err(); e != nil {
		return out, e
	}
	if size < 0 || limit < 0 || limit > MaxGuestScanBytes {
		return out, ErrNativeUnsupported
	}
	wanted := min(size, limit)
	h := sha256.New()
	n, err := io.CopyBuffer(h, io.LimitReader(backupContextReader{ctx, reader}, wanted), make([]byte, guestStreamBuffer))
	if err != nil {
		return out, err
	}
	if e := ctx.Err(); e != nil {
		return out, e
	}
	if n != wanted {
		return out, ErrUnverified
	}
	out.CoveredBytes = n
	out.SHA256 = hex.EncodeToString(h.Sum(nil))
	out.Complete = n == size
	return out, nil
}

func (r Reader) DigestGuestFile(ctx context.Context, name, uuid, p string, byteBudget int64) (GuestDigestObservation, error) {
	return r.BoxFiles(name, uuid).Digest(ctx, p, byteBudget)
}

func (engine FileEngine) Digest(ctx context.Context, p string, byteBudget int64) (GuestDigestObservation, error) {
	var out GuestDigestObservation
	if !SafeGuestFilePath(p) || byteBudget < 0 || byteBudget > MaxGuestScanBytes {
		return out, ErrNativeUnsupported
	}
	ctx, cancel := context.WithTimeout(ctx, guestFileSessionTimeout)
	defer cancel()
	c, cleanup, _, verify, err := engine.session(ctx, 0)
	if err != nil {
		return out, err
	}
	defer cleanup()
	before, err := inspectGuestComponents(c, p, "file", false)
	if err != nil {
		return out, err
	}
	if !before.Mode().IsRegular() || before.Size() < 0 {
		return out, ErrNativeUnsupported
	}
	f, err := c.Open(p)
	if err != nil {
		return out, err
	}
	out, err = digestGuestPrefixContext(ctx, f, before.Size(), byteBudget)
	closeErr := f.Close()
	if err != nil {
		return GuestDigestObservation{}, err
	}
	if closeErr != nil {
		return GuestDigestObservation{}, closeErr
	}
	after, err := c.Lstat(p)
	if err != nil || !guestMetadataUnchanged(before, after) {
		return GuestDigestObservation{}, ErrUnverified
	}
	if err = verify(); err != nil {
		return GuestDigestObservation{}, err
	}
	out.Metadata = guestMetadata(before)
	return out, nil
}

// StatGuestFile observes metadata without following the final symlink or
// opening a special object. Its result does not authorize a subsequent read.
func (r Reader) StatGuestFile(ctx context.Context, name, uuid, p string) (GuestFileMetadata, error) {
	return r.BoxFiles(name, uuid).Stat(ctx, p)
}

func (engine FileEngine) Stat(ctx context.Context, p string) (GuestFileMetadata, error) {
	var out GuestFileMetadata
	if !engine.safeBrowsePath(p) {
		return out, ErrNativeUnsupported
	}
	ctx, cancel := context.WithTimeout(ctx, guestFileSessionTimeout)
	defer cancel()
	c, cleanup, _, verify, err := engine.session(ctx, 0)
	if err != nil {
		return out, err
	}
	defer cleanup()
	info, err := engine.inspect(c, p, "metadata", false)
	if err != nil {
		return out, err
	}
	if info.Size() < 0 {
		return out, ErrUnverified
	}
	if err = verify(); err != nil {
		return out, err
	}
	return guestMetadata(info), nil
}
