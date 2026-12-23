package native

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path"
	"strings"
	"time"

	"github.com/pkg/sftp"
)

const (
	MaxGuestTreeBytes       int64 = MaxGuestTransferBytes
	MaxGuestTreeEntries           = MaxGuestFileEntries
	MaxGuestTreeDepth             = 32
	guestTreeSessionTimeout       = 10 * time.Minute
)

var ErrGuestTreeTooLarge = errors.New("guest directory tree exceeds copy cap")

type GuestTreeObservation struct {
	Files       int64
	Directories int64
	Bytes       int64
	SHA256      string
}

type guestTreeBudget struct {
	files, dirs, bytes int64
}

func overlappingTreePaths(a, b string) bool {
	return a == b || strings.HasPrefix(a, b+"/") || strings.HasPrefix(b, a+"/")
}

func (r Reader) CopyGuestTree(ctx context.Context, sn, su, sp, tn, tu, tp string, authorize func() error) (GuestTreeObservation, error) {
	if su == tu && sn != tn {
		return GuestTreeObservation{}, ErrGuestFilePreDispatchDenied
	}
	if su == tu && overlappingTreePaths(sp, tp) {
		return GuestTreeObservation{}, ErrGuestFilePreDispatchDenied
	}
	return CopyFileTree(ctx, r.BoxFiles(sn, su), r.BoxFiles(tn, tu), sp, tp, authorize)
}

func (r Reader) CopyBoxTreeToVolume(ctx context.Context, name, uuid, boxPath string, v VolumeIdentity, volumePath string, authorize func() error) (GuestTreeObservation, error) {
	return CopyFileTree(ctx, r.BoxFiles(name, uuid), r.VolumeFiles(v), boxPath, volumePath, authorize)
}

func (r Reader) CopyVolumeTreeToBox(ctx context.Context, v VolumeIdentity, volumePath, name, uuid, boxPath string, authorize func() error) (GuestTreeObservation, error) {
	return CopyFileTree(ctx, r.VolumeFiles(v), r.BoxFiles(name, uuid), volumePath, boxPath, authorize)
}

func (r Reader) CopyVolumeTree(ctx context.Context, src, dst VolumeIdentity, srcPath, dstPath string, authorize func() error) (GuestTreeObservation, error) {
	if src.ID == dst.ID && overlappingTreePaths(srcPath, dstPath) {
		return GuestTreeObservation{}, ErrGuestFilePreDispatchDenied
	}
	return CopyFileTree(ctx, r.VolumeFiles(src), r.VolumeFiles(dst), srcPath, dstPath, authorize)
}

func CopyFileTree(ctx context.Context, src, dst FileEngine, srcPath, dstPath string, authorize func() error) (GuestTreeObservation, error) {
	var out GuestTreeObservation
	if !SafeGuestFilePath(srcPath) || !SafeGuestFilePath(dstPath) || authorize == nil {
		return out, ErrGuestFilePreDispatchDenied
	}
	ctx, cancel := context.WithTimeout(ctx, guestTreeSessionTimeout)
	defer cancel()
	sc, sclose, _, sv, e := src.open(ctx, 0, guestTreeSessionTimeout)
	if e != nil {
		return out, ErrGuestFilePreDispatchDenied
	}
	defer sclose()
	dc, dclose, _, dv, e := dst.open(ctx, 0, guestTreeSessionTimeout)
	if e != nil {
		return out, ErrGuestFilePreDispatchDenied
	}
	defer dclose()
	if _, e = src.inspect(sc, srcPath, "directory", false); e != nil {
		return out, ErrGuestFilePreDispatchDenied
	}
	if _, e = dst.inspect(dc, dstPath, "directory", true); e != nil {
		if errors.Is(e, ErrGuestFileExists) {
			return out, e
		}
		return out, ErrGuestFilePreDispatchDenied
	}
	if sv() != nil || dv() != nil || ctx.Err() != nil {
		return out, ErrGuestFilePreDispatchDenied
	}
	if e = authorize(); e != nil {
		return out, fmt.Errorf("%w: %w", ErrGuestFilePreDispatchDenied, e)
	}
	// Walk the source before creating the destination so a cap, symlink or
	// special-file refusal cannot leave a partial exclusive tree.
	if e = scanGuestTreeDir(ctx, sc, srcPath, 1, &guestTreeBudget{}); e != nil {
		return out, e
	}
	if e = dc.Mkdir(dstPath); e != nil {
		if errors.Is(e, os.ErrExist) {
			return out, ErrGuestFileExists
		}
		return out, e
	}
	h := sha256.New()
	budget := &guestTreeBudget{}
	if e = copyGuestTreeDir(ctx, sc, dc, src, dst, srcPath, dstPath, 1, budget, h, sv, dv); e != nil {
		// Destination mkdir already happened. Later failures are partial
		// effects, never a proved no-dispatch refusal.
		return out, ErrUnverified
	}
	if sv() != nil || dv() != nil {
		return out, ErrUnverified
	}
	out.Files, out.Directories, out.Bytes = budget.files, budget.dirs+1, budget.bytes
	out.SHA256 = hex.EncodeToString(h.Sum(nil))
	return out, nil
}

func scanGuestTreeDir(ctx context.Context, sc *sftp.Client, srcPath string, depth int, budget *guestTreeBudget) error {
	if depth > MaxGuestTreeDepth {
		return ErrGuestTreeTooLarge
	}
	infos, e := sc.ReadDir(srcPath)
	if e != nil {
		return ErrGuestFilePreDispatchDenied
	}
	for _, info := range infos {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if info == nil || !validGuestEntryName(info.Name()) {
			return ErrGuestFilePreDispatchDenied
		}
		if budget.files+budget.dirs+1 > MaxGuestTreeEntries {
			return ErrGuestTreeTooLarge
		}
		childSrc := path.Join(srcPath, info.Name())
		if !SafeGuestFilePath(childSrc) {
			return ErrGuestFilePreDispatchDenied
		}
		fresh, e := sc.Lstat(childSrc)
		if e != nil || !guestMetadataUnchanged(info, fresh) {
			return ErrGuestFilePreDispatchDenied
		}
		switch guestFileType(fresh) {
		case "directory":
			budget.dirs++
			if e = scanGuestTreeDir(ctx, sc, childSrc, depth+1, budget); e != nil {
				return e
			}
		case "file":
			if fresh.Size() < 0 || budget.bytes+fresh.Size() > MaxGuestTreeBytes {
				return ErrGuestTreeTooLarge
			}
			budget.files++
			budget.bytes += fresh.Size()
		default:
			return ErrGuestFilePreDispatchDenied
		}
	}
	return nil
}

func copyGuestTreeDir(ctx context.Context, sc, dc *sftp.Client, src, dst FileEngine, srcPath, dstPath string, depth int, budget *guestTreeBudget, h io.Writer, sv, dv func() error) error {
	if depth > MaxGuestTreeDepth {
		return ErrGuestTreeTooLarge
	}
	infos, e := sc.ReadDir(srcPath)
	if e != nil {
		return ErrUnverified
	}
	for _, info := range infos {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if info == nil || !validGuestEntryName(info.Name()) {
			return ErrGuestFilePreDispatchDenied
		}
		if budget.files+budget.dirs+1 > MaxGuestTreeEntries {
			return ErrGuestTreeTooLarge
		}
		childSrc := path.Join(srcPath, info.Name())
		childDst := path.Join(dstPath, info.Name())
		if !SafeGuestFilePath(childSrc) || !SafeGuestFilePath(childDst) {
			return ErrGuestFilePreDispatchDenied
		}
		fresh, e := sc.Lstat(childSrc)
		if e != nil || !guestMetadataUnchanged(info, fresh) {
			return ErrUnverified
		}
		switch guestFileType(fresh) {
		case "directory":
			budget.dirs++
			if e = dc.Mkdir(childDst); e != nil {
				if errors.Is(e, os.ErrExist) {
					return ErrGuestFileExists
				}
				return e
			}
			if _, e = fmt.Fprintf(h, "d %s\n", strings.TrimPrefix(childDst, dstPath+"/")); e != nil {
				return e
			}
			if e = copyGuestTreeDir(ctx, sc, dc, src, dst, childSrc, childDst, depth+1, budget, h, sv, dv); e != nil {
				return e
			}
		case "file":
			if fresh.Size() < 0 || budget.bytes+fresh.Size() > MaxGuestTreeBytes {
				return ErrGuestTreeTooLarge
			}
			obs, e := copyGuestTreeFile(ctx, sc, dc, childSrc, childDst, fresh)
			if e != nil {
				return e
			}
			budget.files++
			budget.bytes += obs.Bytes
			if _, e = fmt.Fprintf(h, "f %s %d %s\n", strings.TrimPrefix(childDst, dstPath+"/"), obs.Bytes, obs.SHA256); e != nil {
				return e
			}
		default:
			return ErrGuestFilePreDispatchDenied
		}
		if sv() != nil || dv() != nil {
			return ErrUnverified
		}
	}
	return nil
}

func copyGuestTreeFile(ctx context.Context, sc, dc *sftp.Client, srcPath, dstPath string, before os.FileInfo) (GuestTransferObservation, error) {
	f, e := sc.Open(srcPath)
	if e != nil {
		return GuestTransferObservation{}, ErrUnverified
	}
	defer f.Close()
	info, e := f.Stat()
	if e != nil || !guestMetadataUnchanged(before, info) {
		return GuestTransferObservation{}, ErrUnverified
	}
	dst, e := dc.OpenFile(dstPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL)
	if e != nil {
		if errors.Is(e, os.ErrExist) {
			return GuestTransferObservation{}, ErrGuestFileExists
		}
		return GuestTransferObservation{}, e
	}
	obs, e := transferObserved(ctx, dst, f, before.Size())
	ce := dst.Close()
	if e != nil || ce != nil {
		return GuestTransferObservation{}, errors.Join(ErrUnverified, ctx.Err())
	}
	after, e := sc.Lstat(srcPath)
	if e != nil || !guestMetadataUnchanged(before, after) {
		return GuestTransferObservation{}, ErrUnverified
	}
	return obs, nil
}

func (engine FileEngine) DirectoryExists(ctx context.Context, p string) error {
	if !SafeGuestFilePath(p) {
		return ErrNativeUnsupported
	}
	ctx, cancel := context.WithTimeout(ctx, guestFileSessionTimeout)
	defer cancel()
	c, cleanup, _, verify, err := engine.session(ctx, 0)
	if err != nil {
		return err
	}
	defer cleanup()
	if _, err = engine.inspect(c, p, "directory", false); err != nil {
		return err
	}
	return verify()
}
