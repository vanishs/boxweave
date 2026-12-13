package state

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"

	"golang.org/x/sys/unix"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

const LocalArtifactDeliveryDirectory = hostlayout.V1DeliveryDir

const localArtifactLedger = hostlayout.V1Ledger

type LocalArtifactReview struct {
	Project    string
	ArtifactID string
	Size       int64
	SHA256     string
}

type LocalArtifactCopy struct {
	Status     string `json:"status"`
	Method     string `json:"method"`
	Project    string `json:"project"`
	ArtifactID string `json:"artifact_id"`
	Size       int64  `json:"size"`
	SHA256     string `json:"sha256"`
	Path       string `json:"path"`
	ObservedAt string `json:"observed_at"`
}

var ErrLocalArtifactUnconfirmed = errors.New("local publication occurred; completion unconfirmed")

// LocalArtifactFailureClass is a fixed phase classification for the local CLI.
// Raw filesystem, native and ledger errors remain private.
type localArtifactDiagnostic struct {
	class string
	cause error
}

func (e localArtifactDiagnostic) Error() string { return e.class }
func (e localArtifactDiagnostic) Unwrap() error { return e.cause }

func LocalArtifactFailureClass(err error) string {
	if errors.Is(err, ErrLocalArtifactUnconfirmed) {
		return "LOCAL_ARTIFACT_PUBLICATION_UNCONFIRMED"
	}
	if errors.Is(err, context.Canceled) || errors.Is(err, context.DeadlineExceeded) {
		return "LOCAL_ARTIFACT_INTERRUPTED"
	}
	if errors.Is(err, ErrStageReservationCapacity) || errors.Is(err, ErrStageSpaceLow) {
		return "LOCAL_ARTIFACT_CAPACITY_LIMIT"
	}
	if errors.Is(err, ErrLocalArtifactResidueUnconfirmed) {
		return "LOCAL_ARTIFACT_RESIDUE_UNCONFIRMED"
	}
	var detail localArtifactDiagnostic
	if errors.As(err, &detail) {
		return detail.class
	}
	return "LOCAL_ARTIFACT_EVIDENCE_UNVERIFIED"
}

func (r LocalArtifactReview) valid() bool {
	return r.Project != "" && validHexID(r.ArtifactID) && r.Size >= 0 &&
		r.Size <= TransferMaxBytes && validTransferHex(r.SHA256, 64)
}

// ExportLocalArtifact is a local CLI-only copy. Its caller must verify
// installed identity and hold the ordinary local command gate. No MCP
// handler, arbitrary ledger/path or privileged helper is provided.
func ExportLocalArtifact(ctx context.Context, r LocalArtifactReview, check func() error) (LocalArtifactCopy, error) {
	if os.Geteuid() == 0 || os.Getuid() != os.Geteuid() ||
		r.Project != "user-"+strconv.Itoa(os.Geteuid()) || check == nil {
		return LocalArtifactCopy{}, localArtifactDiagnostic{"LOCAL_ARTIFACT_INSTALLED_IDENTITY_UNVERIFIED", ErrInvalid}
	}
	for _, path := range []string{"/", "/var", "/var/lib"} {
		info, err := os.Lstat(path)
		if err != nil || !trustedDeliveryParent(info, 0) {
			return LocalArtifactCopy{}, localArtifactDiagnostic{"LOCAL_ARTIFACT_DESTINATION_UNVERIFIED", ErrState}
		}
	}
	return exportLocalArtifact(ctx, localArtifactLedger, LocalArtifactDeliveryDirectory, 0, r, check)
}

func trustedDeliveryParent(info os.FileInfo, uid uint32) bool {
	if info == nil || !info.IsDir() || info.Mode().Perm()&0022 != 0 {
		return false
	}
	st, ok := info.Sys().(*syscall.Stat_t)
	return ok && st.Uid == uid
}

func openLocalDeliveryDirectory(path string, parentUID uint32, selfBind bool) (*os.File, error) {
	if !filepath.IsAbs(path) || filepath.Clean(path) != path || path == "/" {
		return nil, ErrInvalid
	}
	fd, err := unix.Openat2(unix.AT_FDCWD, filepath.Dir(path), &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return nil, err
	}
	parent := os.NewFile(uintptr(fd), "delivery-parent")
	defer parent.Close()
	info, err := parent.Stat()
	if err != nil || !trustedDeliveryParent(info, parentUID) {
		return nil, ErrState
	}
	fd, err = unix.Openat2(int(parent.Fd()), filepath.Base(path), &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV,
	})
	crossed := errors.Is(err, unix.EXDEV) && selfBind && path == LocalArtifactDeliveryDirectory
	if crossed {
		fd, err = unix.Openat2(int(parent.Fd()), filepath.Base(path), &unix.OpenHow{
			Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
			Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS,
		})
	}
	if err != nil {
		return nil, err
	}
	dir := os.NewFile(uintptr(fd), "delivery-directory")
	if crossed && !verifiedDeliverySelfBind(parent, dir, path) {
		dir.Close()
		return nil, ErrState
	}
	info, err = dir.Stat()
	if err != nil || !validPrivateStageDirectory(info) || info.Mode()&(os.ModeSetuid|os.ModeSetgid|os.ModeSticky) != 0 {
		dir.Close()
		return nil, ErrState
	}
	return dir, nil
}

func checkLocalDeliveryDirectory(path string, parentUID uint32, dir *os.File, selfBind bool) error {
	current, err := openLocalDeliveryDirectory(path, parentUID, selfBind)
	if err != nil {
		return err
	}
	defer current.Close()
	a, e := current.Stat()
	b, f := dir.Stat()
	if e != nil || f != nil || !os.SameFile(a, b) {
		return ErrState
	}
	return nil
}

func artifactMatchesLocalReview(a Artifact, r LocalArtifactReview) bool {
	return r.valid() && a.ID == r.ArtifactID && (a.Kind == "file" || a.Kind == "volume_backup") && a.State == "SEALED" &&
		a.Size == r.Size && a.VerifiedBytes == r.Size && a.SHA256 == r.SHA256 && a.Final == nil && a.PendingRange == nil
}

func readReviewedArtifact(ctx context.Context, s *Store, r LocalArtifactReview) (Artifact, error) {
	tx, err := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return Artifact{}, err
	}
	defer tx.Rollback()
	a, err := readArtifact(ctx, tx, r.Project, r.ArtifactID)
	if err != nil {
		return Artifact{}, err
	}
	if !artifactMatchesLocalReview(a, r) {
		return Artifact{}, ErrState
	}
	if err = tx.Commit(); err != nil {
		return Artifact{}, err
	}
	return a, nil
}

func localArtifactMetadata(ctx context.Context, s *Store, r LocalArtifactReview) (Artifact, error) {
	if s.auditConnector == nil || !s.auditReadOnly {
		return Artifact{}, ErrState
	}
	if err := s.auditConnector.verifyIdentity(); err != nil {
		return Artifact{}, err
	}
	a, err := readReviewedArtifact(ctx, s, r)
	if err != nil {
		return Artifact{}, err
	}
	return a, s.auditConnector.verifyIdentity()
}

func localArtifactSourceMatches(root *os.Root, id string, src *os.File, a Artifact) error {
	info, err := src.Stat()
	if err != nil || info.Size() != a.Size {
		return ErrState
	}
	identity, err := transferIdentity(info)
	if err != nil || identity != a.identity {
		return ErrState
	}
	entry, err := root.Lstat(id)
	if err != nil {
		return ErrState
	}
	entryIdentity, err := transferIdentity(entry)
	if err != nil || entryIdentity != a.identity || !os.SameFile(entry, info) {
		return ErrState
	}
	return nil
}

func localArtifactEntryIdentity(dir *os.File, name string, want unix.Stat_t) (unix.Stat_t, bool) {
	var got unix.Stat_t
	err := unix.Fstatat(int(dir.Fd()), name, &got, unix.AT_SYMLINK_NOFOLLOW)
	return got, err == nil && got.Dev == want.Dev && got.Ino == want.Ino &&
		got.Mode&unix.S_IFMT == unix.S_IFREG && got.Nlink == 1 && got.Uid == uint32(os.Geteuid())
}

func localArtifactEntryMatches(dir *os.File, name string, want unix.Stat_t) bool {
	got, ok := localArtifactEntryIdentity(dir, name, want)
	return ok && got.Mode&07777 == 0600
}

func copyLocalArtifactBytes(ctx context.Context, dst io.Writer, src io.Reader, r LocalArtifactReview) error {
	h := sha256.New()
	buf := make([]byte, 128<<10)
	for remaining := r.Size; remaining > 0; {
		if err := ctx.Err(); err != nil {
			return err
		}
		n, err := io.ReadFull(src, buf[:min(int64(len(buf)), remaining)])
		if err != nil {
			return err
		}
		if nWritten, err := dst.Write(buf[:n]); err != nil || nWritten != n {
			return errors.Join(io.ErrShortWrite, err)
		}
		_, _ = h.Write(buf[:n])
		remaining -= int64(n)
	}
	var extra [1]byte
	if n, err := src.Read(extra[:]); n != 0 || err != io.EOF || hex.EncodeToString(h.Sum(nil)) != r.SHA256 {
		return ErrState
	}
	return ctx.Err()
}

// A successful rename is a publication, even if a later sync or verification
// fails. The caller must not remove the destination or silently replay.
func publishLocalArtifact(dir *os.File, temp, name string, stage unix.Stat_t, verify func() error) (bool, error) {
	if err := unix.Renameat2(int(dir.Fd()), temp, int(dir.Fd()), name, unix.RENAME_NOREPLACE); err != nil {
		return false, err
	}
	if err := dir.Sync(); err != nil || !localArtifactEntryMatches(dir, name, stage) || verify() != nil {
		return true, ErrLocalArtifactUnconfirmed
	}
	return true, nil
}

// Fixture parameters are internal only, never command or network selectors.
func exportLocalArtifact(ctx context.Context, ledger, destination string, parentUID uint32, r LocalArtifactReview, check func() error) (out LocalArtifactCopy, err error) {
	phase := "LOCAL_ARTIFACT_REVIEW_INVALID"
	defer func() {
		var diagnostic localArtifactDiagnostic
		if err != nil && !errors.Is(err, ErrLocalArtifactUnconfirmed) && !errors.As(err, &diagnostic) {
			err = localArtifactDiagnostic{phase, err}
		}
	}()
	if !r.valid() || check == nil {
		return out, ErrInvalid
	}
	if err = ctx.Err(); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_INSTALLED_IDENTITY_UNVERIFIED"
	if err = check(); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_LEDGER_UNVERIFIED"
	s, err := openProtectedReadOnly(ledger)
	if err != nil {
		return out, err
	}
	defer s.Close()
	uid := uint32(os.Geteuid())
	for _, info := range []os.FileInfo{s.auditConnector.parent, s.auditConnector.file} {
		owner, ok := info.Sys().(*syscall.Stat_t)
		if !ok || owner.Uid != uid {
			return out, ErrState
		}
	}
	return exportReviewedArtifact(ctx, ledger+".artifact-stage", filepath.Dir(ledger), destination, parentUID, r, "", "", false, func() (Artifact, error) { return localArtifactMetadata(ctx, s, r) }, check)
}

// Shared only with the authenticated durable export worker. All path roots
// are installed configuration or private fixture parameters, never MCP input.
func exportReviewedArtifact(ctx context.Context, stagePath, stateDir, destination string, parentUID uint32, r LocalArtifactReview, subdir, filename string, selfBind bool, metadata func() (Artifact, error), check func() error) (out LocalArtifactCopy, err error) {
	phase := "LOCAL_ARTIFACT_REVIEW_INVALID"
	defer func() {
		if err != nil && !errors.Is(err, ErrLocalArtifactUnconfirmed) {
			err = localArtifactDiagnostic{phase, err}
		}
	}()
	if !r.valid() || metadata == nil || check == nil || !validDeliveryTarget(subdir, filename) {
		return out, ErrInvalid
	}
	phase = "LOCAL_ARTIFACT_METADATA_UNVERIFIED"
	a, err := metadata()
	if err != nil {
		return out, err
	}
	if !artifactMatchesLocalReview(a, r) {
		return out, ErrState
	}
	phase = "LOCAL_ARTIFACT_SOURCE_UNVERIFIED"
	root, err := openPrivateStageDirectory(stagePath, false)
	if err != nil {
		return out, err
	}
	defer root.Close()
	src, err := openTransferStage(root, a.ID, a.identity, os.O_RDONLY|syscall.O_NONBLOCK)
	if err != nil {
		return out, err
	}
	defer src.Close()
	if err = localArtifactSourceMatches(root, a.ID, src, a); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_DESTINATION_UNVERIFIED"
	deliveryRoot, err := openLocalDeliveryDirectory(destination, parentUID, selfBind)
	if err != nil {
		return out, err
	}
	defer deliveryRoot.Close()
	if err = lockDeliveryRoot(ctx, deliveryRoot); err != nil {
		return out, err
	}
	defer unix.Flock(int(deliveryRoot.Fd()), unix.LOCK_UN)
	dir, err := openDeliverySubdirectory(deliveryRoot, subdir)
	if err != nil {
		return out, err
	}
	defer dir.Close()
	verifyDestination := func() error {
		if err := checkLocalDeliveryDirectory(destination, parentUID, deliveryRoot, selfBind); err != nil {
			return err
		}
		current, err := openDeliverySubdirectory(deliveryRoot, subdir)
		if err != nil {
			return err
		}
		defer current.Close()
		a, e := current.Stat()
		b, f := dir.Stat()
		if e != nil || f != nil || !os.SameFile(a, b) {
			return ErrState
		}
		return nil
	}
	srcDir, err := root.Stat(".")
	if err != nil {
		return out, err
	}
	dstDir, err := dir.Stat()
	if err != nil {
		return out, err
	}
	stateInfo, e := os.Lstat(stateDir)
	if e != nil || os.SameFile(stateInfo, dstDir) || os.SameFile(srcDir, dstDir) || strings.HasPrefix(destination+"/", stateDir+"/") || destination == stateDir {
		return out, ErrState
	}
	name := filename
	if name == "" {
		name = a.ID + ".bin"
	}
	var existing unix.Stat_t
	if err = unix.Fstatat(int(dir.Fd()), name, &existing, unix.AT_SYMLINK_NOFOLLOW); !errors.Is(err, unix.ENOENT) {
		if err == nil {
			phase = "LOCAL_ARTIFACT_DESTINATION_EXISTS"
		}
		return out, ErrState
	}
	phase = "LOCAL_ARTIFACT_CAPACITY_UNVERIFIED"
	if err = verifyDestination(); err != nil {
		return out, err
	}
	if err = checkDeliveryCapacity(deliveryRoot, r.Size); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_STAGE_UNVERIFIED"
	var nonce [16]byte
	if _, err = rand.Read(nonce[:]); err != nil {
		return out, err
	}
	temp := "." + a.ID + "." + hex.EncodeToString(nonce[:]) + ".partial"
	fd, err := unix.Openat(int(dir.Fd()), temp, unix.O_RDWR|unix.O_CREAT|unix.O_EXCL|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0600)
	if err != nil {
		return out, err
	}
	f := os.NewFile(uintptr(fd), "delivery-stage")
	defer f.Close()
	var stage unix.Stat_t
	if err = unix.Fstat(fd, &stage); err != nil {
		return out, ErrLocalArtifactResidueUnconfirmed // cannot prove stage identity; leave it for local review
	}
	published := false
	defer func() {
		if !published {
			if _, same := localArtifactEntryIdentity(dir, temp, stage); same {
				if e := unix.Unlinkat(int(dir.Fd()), temp, 0); e != nil || dir.Sync() != nil {
					err = errors.Join(err, ErrLocalArtifactResidueUnconfirmed)
				}
			} else {
				err = errors.Join(err, ErrLocalArtifactResidueUnconfirmed)
			}
		}
	}()
	if err = f.Chmod(0600); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_COPY_UNVERIFIED"
	if err = copyLocalArtifactBytes(ctx, f, src, r); err != nil {
		return out, err
	}
	if err = f.Sync(); err != nil {
		return out, err
	}
	if _, err = f.Seek(0, io.SeekStart); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_READBACK_UNVERIFIED"
	digest, err := hashPrivateStage(ctx, f, r.Size)
	if err != nil || digest != r.SHA256 {
		return out, ErrState
	}
	info, err := f.Stat()
	if err != nil || info.Size() != r.Size || !localArtifactEntryMatches(dir, temp, stage) {
		return out, ErrState
	}
	phase = "LOCAL_ARTIFACT_INSTALLED_IDENTITY_UNVERIFIED"
	if err = check(); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_METADATA_UNVERIFIED"
	last, err := metadata()
	if err != nil || !artifactMatchesLocalReview(last, r) || last.identity != a.identity {
		return out, ErrState
	}
	phase = "LOCAL_ARTIFACT_SOURCE_UNVERIFIED"
	current, err := openPrivateStageDirectory(stagePath, false)
	if err != nil {
		return out, err
	}
	currentInfo, e := current.Stat(".")
	current.Close()
	if e != nil || !os.SameFile(srcDir, currentInfo) || localArtifactSourceMatches(root, a.ID, src, last) != nil {
		return out, ErrState
	}
	phase = "LOCAL_ARTIFACT_DESTINATION_UNVERIFIED"
	if err = verifyDestination(); err != nil {
		return out, err
	}
	phase = "LOCAL_ARTIFACT_STAGE_UNVERIFIED"
	if err = ctx.Err(); err != nil || !localArtifactEntryMatches(dir, temp, stage) {
		return out, ErrState
	}
	// No overwrite fallback; the pinned directory is the only target.
	phase = "LOCAL_ARTIFACT_PUBLICATION_REFUSED"
	published, err = publishLocalArtifact(dir, temp, name, stage, func() error {
		if err := verifyDestination(); err != nil {
			return err
		}
		return ctx.Err()
	})
	if err != nil {
		if !published && errors.Is(err, unix.EEXIST) {
			phase = "LOCAL_ARTIFACT_DESTINATION_EXISTS"
		}
		return out, err
	}
	if err = f.Close(); err != nil {
		return out, ErrLocalArtifactUnconfirmed
	}
	return LocalArtifactCopy{
		Status: "VERIFIED_COPY", Method: "native_local", Project: r.Project,
		ArtifactID: r.ArtifactID, Size: r.Size, SHA256: r.SHA256,
		Path: filepath.Join(destination, subdir, name), ObservedAt: time.Now().UTC().Format(time.RFC3339Nano),
	}, nil
}
