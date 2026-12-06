package native

import (
	"context"
	"fmt"
	"io"
	"math"
	"os"
	"syscall"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

// Bound temporary download storage independently of the artifact ledger.
// At most one promotion per controller process owns these anonymous stages.
const promotionMaxBytes int64 = 2 << 30
const imageStageSpaceInterval int64 = 16 << 20

var (
	ErrImageStageSpaceLow        = fmt.Errorf("image temporary staging space low: %w", ErrNativeUnsupported)
	ErrImageStageSpaceUnverified = fmt.Errorf("image temporary staging capacity unverified: %w", ErrNativeUnsupported)
)

func imageStageSpaceFits(blocks uint64, blockSize int64, requested int64) error {
	if blockSize <= 0 || requested < 0 || blocks > math.MaxUint64/uint64(blockSize) {
		return ErrImageStageSpaceUnverified
	}
	free := blocks * uint64(blockSize)
	if free < minNativePoolFreeBytes || uint64(requested) > free-minNativePoolFreeBytes {
		return ErrImageStageSpaceLow
	}
	return nil
}

// Observation only: even a successful check cannot guarantee quota or
// exclude concurrent writers. Preserve the existing combined byte cap.
func imageStageSpace(f *os.File, requested int64) error {
	if f == nil {
		return ErrImageStageSpaceUnverified
	}
	var fs syscall.Statfs_t
	if e := syscall.Fstatfs(int(f.Fd()), &fs); e != nil {
		return ErrImageStageSpaceUnverified
	}
	return imageStageSpaceFits(fs.Bavail, fs.Bsize, requested)
}

var promotionSlot = make(chan struct{}, 1)

type promotionStage struct {
	ctx            context.Context
	f              *os.File
	n              int64
	total          *int64
	nextSpaceCheck int64
}

func (w *promotionStage) Write(p []byte) (int, error) {
	if err := w.ctx.Err(); err != nil {
		return 0, err
	}
	if w.total == nil || *w.total < 0 || *w.total > promotionMaxBytes || int64(len(p)) > promotionMaxBytes-*w.total {
		return 0, ErrNativeUnsupported
	}
	// Recheck periodically, not once per tiny SDK write. Both anonymous
	// parts are checked independently; no allocation or quota is promised.
	if w.n+int64(len(p)) >= w.nextSpaceCheck {
		if err := imageStageSpace(w.f, int64(len(p))); err != nil {
			return 0, err
		}
		w.nextSpaceCheck = w.n + int64(len(p)) + imageStageSpaceInterval
	}
	n, err := w.f.Write(p)
	w.n += int64(n)
	*w.total += int64(n)
	if err == nil && n != len(p) {
		err = io.ErrShortWrite
	}
	return n, err
}
func (w *promotionStage) Seek(off int64, whence int) (int64, error) {
	if (whence == io.SeekCurrent && off == 0) || (whence == io.SeekStart && off == w.n) || (whence == io.SeekEnd && off == 0) {
		return w.n, nil
	}
	return 0, ErrNativeUnsupported
}
func (w *promotionStage) Read([]byte) (int, error) { return 0, ErrNativeUnsupported }

func catalogPromotionExpiryOK(image *api.Image, now time.Time) bool {
	return image != nil && (image.ExpiresAt.IsZero() || image.ExpiresAt.Unix() <= 0 || image.ExpiresAt.After(now))
}

func ValidCatalogPromotion(alias, fp string) bool {
	return validImageAlias(alias) && imageFingerprintPattern.MatchString(fp)
}

func (r Reader) PromoteLocalImage(ctx context.Context, alias, fingerprint, publicationID string) (string, error) {
	if !ValidCatalogPromotion(alias, fingerprint) || !publicationIDPattern.MatchString(publicationID) {
		return "", ErrNativeUnsupported
	}
	release, err := acquireImageSlot(ctx)
	if err != nil {
		return "", err
	}
	defer release()
	c, err := r.confined(ctx)
	if err != nil {
		return "", err
	}
	if err = privateImageProject(c, r.Project); err != nil {
		return "", err
	}
	choice := PinnedImageChoice{CatalogAlias: alias, Fingerprint: fingerprint}
	source, err := resolvePinnedImage(c, r.Project, choice)
	if err != nil {
		return "", err
	}
	if !catalogPromotionExpiryOK(source, time.Now()) {
		return "", ErrNativeUnsupported
	}
	parts, err := downloadImageParts(ctx, c, fingerprint)
	if err != nil {
		return "", err
	}
	defer parts.close()
	source, err = resolvePinnedImage(c, r.Project, choice)
	if err != nil {
		return "", err
	}
	if !catalogPromotionExpiryOK(source, time.Now()) {
		return "", ErrNativeUnsupported
	}
	if parts.rootSize == 0 {
		return r.PublishPortableRootImage(ctx, parts.meta, publicationID, "image")
	}
	arch, err := canonicalImageArchitecture(source.Architecture)
	if err != nil {
		return "", err
	}
	if err = validateSplitHeaders(parts.meta, parts.root, parts.metaSize, parts.rootSize); err != nil {
		return "", err
	}
	return r.publishTrustedSplitRoot(ctx, c, parts.root, 0, parts.rootSize, arch, publicationID, fingerprint)
}
