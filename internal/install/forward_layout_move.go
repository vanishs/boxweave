package install

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"strings"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

// Only the frozen published predecessor can participate in this filesystem
// route. An absent layout field is not by itself a legacy identity.
func forwardPublishedLayoutV1(v ForwardUpgradeIdentity, arch string) bool {
	b := v.Build
	if b.FilesystemLayout != 0 || b.Version != "1.6.0" ||
		b.Commit != "7c9efce62d0a153e3ed16b9da7690a15cb56316c" ||
		b.ForwardBaseline != ForwardBaseline || b.StateSchema != ForwardStateSchema ||
		!b.ArtifactHostDelivery || b.UnknownLabEnabled {
		return false
	}
	switch arch {
	case "amd64":
		return v.SHA256 == "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8"
	case "arm64":
		return v.SHA256 == "0853871dffd0889b96df146f1a5a1432b3df18467b2c543b91ae8ea29a1dc108"
	default:
		return false
	}
}

func forwardLayoutIdentity(v ForwardUpgradeIdentity) int {
	if forwardPublishedLayoutV1(v, runtime.GOARCH) {
		return hostlayout.LayoutV1
	}
	if v.Build.FilesystemLayout == hostlayout.LayoutV2 {
		return hostlayout.LayoutV2
	}
	return 0
}

// Accept only the fixed installation identity for read-only Forward native
// observation. This is not a relaxation of safe() or fixedMaintenancePlan().
func forwardLayoutObservationDir(p Plan, layout int) (string, error) {
	switch layout {
	case hostlayout.LayoutV1:
		if p.StateDir == hostlayout.V1StateDir {
			q := p
			q.StateDir = hostlayout.V2StateDir
			if fixedMaintenancePlan(q, hostlayout.V2Ledger) {
				return hostlayout.V1ScopedDir, nil
			}
		}
	case hostlayout.LayoutV2:
		if fixedMaintenancePlan(p, hostlayout.V2Ledger) {
			return hostlayout.V2ScopedDir, nil
		}
	}
	return "", errors.New("UPGRADE_ROOT_FIXED_SCOPE_REQUIRED")
}

// The source directory inode and authority are captured before any effect.
// Mount IDs are intentionally not persisted: they can change on reboot.
// Both parents and the entire source tree must still be on the same mount
// when the original move is executed or reconciled.
type forwardLayoutMoveIdentity struct {
	DeviceMajor uint32 `json:"device_major"`
	DeviceMinor uint32 `json:"device_minor"`
	Inode       uint64 `json:"inode"`
	UID         uint32 `json:"uid"`
	GID         uint32 `json:"gid"`
	Mode        uint16 `json:"mode"`
}

func forwardLayoutStat(fd int, name string, flags int) (forwardLayoutMoveIdentity, uint64, error) {
	var st unix.Statx_t
	required := unix.STATX_TYPE | unix.STATX_MODE | unix.STATX_INO | unix.STATX_UID | unix.STATX_GID | unix.STATX_MNT_ID
	if err := unix.Statx(fd, name, flags, required, &st); err != nil {
		return forwardLayoutMoveIdentity{}, 0, err
	}
	if st.Mask&uint32(required) != uint32(required) || st.Ino == 0 || st.Mnt_id == 0 {
		return forwardLayoutMoveIdentity{}, 0, errors.New("LAYOUT_MOVE_IDENTITY_UNVERIFIED")
	}
	return forwardLayoutMoveIdentity{st.Dev_major, st.Dev_minor, st.Ino, st.Uid, st.Gid, st.Mode}, st.Mnt_id, nil
}

func forwardLayoutMoveParent(path string, owner uint32) (*os.File, uint64, error) {
	if !filepath.IsAbs(path) || filepath.Clean(path) != path || path == "/" {
		return nil, 0, errors.New("LAYOUT_MOVE_PATH_UNVERIFIED")
	}
	parent := filepath.Dir(path)
	fd, err := unix.Openat2(unix.AT_FDCWD, parent, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return nil, 0, err
	}
	f := os.NewFile(uintptr(fd), parent)
	id, mount, err := forwardLayoutStat(fd, "", unix.AT_EMPTY_PATH)
	if err != nil || id.UID != owner || id.Mode&0022 != 0 {
		f.Close()
		return nil, 0, errors.New("LAYOUT_MOVE_PARENT_UNVERIFIED")
	}
	return f, mount, nil
}

func forwardLayoutMoveLeaf(parent *os.File, name string, mount uint64) (forwardLayoutMoveIdentity, bool, error) {
	id, leafMount, err := forwardLayoutStat(int(parent.Fd()), name, unix.AT_SYMLINK_NOFOLLOW)
	if errors.Is(err, unix.ENOENT) {
		return forwardLayoutMoveIdentity{}, false, nil
	}
	if err != nil {
		return forwardLayoutMoveIdentity{}, false, err
	}
	if id.Mode&unix.S_IFMT != unix.S_IFDIR || leafMount != mount {
		return forwardLayoutMoveIdentity{}, false, errors.New("LAYOUT_MOVE_SOURCE_NOT_LOCAL_DIRECTORY")
	}
	return id, true, nil
}

// Reject all mounted descendants, including same-device bind mounts.
// WalkDir never follows symlinks; symlinks are moved as directory entries,
// not traversed. This is a cold-tree check, not a concurrent writer lock.
func forwardLayoutMoveTree(path string, mount uint64) error {
	return filepath.WalkDir(path, func(path string, _ fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		_, observed, err := forwardLayoutStat(unix.AT_FDCWD, path, unix.AT_SYMLINK_NOFOLLOW)
		if err != nil {
			return err
		}
		if observed != mount {
			return errors.New("LAYOUT_MOVE_MOUNTED_DESCENDANT")
		}
		return nil
	})
}

// Preimage capture is read-only. The caller must persist the returned
// identity in its original Forward receipt before invoking the effect.
func captureForwardLayoutMove(path string, parentOwner, uid, gid uint32, mode uint16) (forwardLayoutMoveIdentity, error) {
	parent, mount, err := forwardLayoutMoveParent(path, parentOwner)
	if err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	defer parent.Close()
	id, present, err := forwardLayoutMoveLeaf(parent, filepath.Base(path), mount)
	if err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	if !present || id.UID != uid || id.GID != gid || id.Mode != unix.S_IFDIR|mode {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_SOURCE_AUTHORITY_UNVERIFIED")
	}
	if err = forwardLayoutMoveTree(path, mount); err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	after, ok, err := forwardLayoutMoveLeaf(parent, filepath.Base(path), mount)
	if err != nil || !ok || after != id {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_PREIMAGE_CHANGED")
	}
	return id, nil
}

// Capture an explicitly selected adjacent layout move while both parents
// exist. Refuse occupied targets or another mount at review, before the
// caller records an original or performs any filesystem effect. Rare
// future layout changes select concrete paths in compiled code; this
// helper neither discovers nor authorizes a route.
func captureForwardLayoutMovePair(source, target string, parentOwner, uid, gid uint32, mode uint16) (forwardLayoutMoveIdentity, error) {
	if source == target {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_ORIGINAL_UNVERIFIED")
	}
	// A nested target would move inside the very tree being renamed.
	// Refuse during read-only capture rather than discovering it on effect.
	rel, err := filepath.Rel(source, target)
	if err != nil || rel == "." || rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_OVERLAPPING_ENDPOINTS")
	}
	from, mount, err := forwardLayoutMoveParent(source, parentOwner)
	if err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	defer from.Close()
	to, targetMount, err := forwardLayoutMoveParent(target, parentOwner)
	if err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	defer to.Close()
	if mount != targetMount {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_CROSS_MOUNT_UNSUPPORTED")
	}
	if _, present, err := forwardLayoutMoveLeaf(to, filepath.Base(target), targetMount); err != nil || present {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_ENDPOINT_CONFLICT")
	}
	id, err := captureForwardLayoutMove(source, parentOwner, uid, gid, mode)
	if err != nil {
		return forwardLayoutMoveIdentity{}, err
	}
	// Recheck the two pinned parents and endpoints; a cold maintenance
	// fence remains independently required for both capture and effect.
	if after, present, err := forwardLayoutMoveLeaf(from, filepath.Base(source), mount); err != nil || !present || after != id {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_PREIMAGE_CHANGED")
	}
	if _, present, err := forwardLayoutMoveLeaf(to, filepath.Base(target), targetMount); err != nil || present {
		return forwardLayoutMoveIdentity{}, errors.New("LAYOUT_MOVE_ENDPOINT_CONFLICT")
	}
	return id, nil
}

// Reconcile one already-recorded fixed directory move. No replacement,
// recursive ownership change, cross-filesystem copy, or arbitrary adoption.
// The phase is derived from the original inode at exactly one endpoint;
// the caller retains the original on any error, including fsync errors.
// parentOwner is always root for the installed coordinator (test seam only).
func reconcileForwardLayoutMove(source, target string, original forwardLayoutMoveIdentity, parentOwner uint32) error {
	if source == target || original.Inode == 0 || original.Mode&unix.S_IFMT != unix.S_IFDIR {
		return errors.New("LAYOUT_MOVE_ORIGINAL_UNVERIFIED")
	}
	from, fromMount, err := forwardLayoutMoveParent(source, parentOwner)
	if err != nil {
		return err
	}
	defer from.Close()
	to, toMount, err := forwardLayoutMoveParent(target, parentOwner)
	if err != nil {
		return err
	}
	defer to.Close()
	if fromMount != toMount {
		return errors.New("LAYOUT_MOVE_CROSS_MOUNT_UNSUPPORTED")
	}
	a, hasA, err := forwardLayoutMoveLeaf(from, filepath.Base(source), fromMount)
	if err != nil {
		return err
	}
	b, hasB, err := forwardLayoutMoveLeaf(to, filepath.Base(target), toMount)
	if err != nil {
		return err
	}
	switch {
	case hasA && !hasB && a == original:
		if err = forwardLayoutMoveTree(source, fromMount); err != nil {
			return err
		}
		again, present, e := forwardLayoutMoveLeaf(from, filepath.Base(source), fromMount)
		if e != nil || !present || again != original {
			return errors.New("LAYOUT_MOVE_PREIMAGE_CHANGED")
		}
		if err = unix.Renameat2(int(from.Fd()), filepath.Base(source), int(to.Fd()), filepath.Base(target), unix.RENAME_NOREPLACE); err != nil {
			return fmt.Errorf("LAYOUT_MOVE_RENAME: %w", err)
		}
	case !hasA && hasB && b == original:
		// A previous invocation may have stopped after rename but before
		// parent fsync or the completion receipt. Repeat only readback/sync.
	default:
		return errors.New("LAYOUT_MOVE_ENDPOINT_CONFLICT")
	}
	if err = errors.Join(from.Sync(), to.Sync()); err != nil {
		return err
	}
	_, hasA, err = forwardLayoutMoveLeaf(from, filepath.Base(source), fromMount)
	if err != nil || hasA {
		return errors.New("LAYOUT_MOVE_SOURCE_STILL_PRESENT_OR_UNVERIFIED")
	}
	b, hasB, err = forwardLayoutMoveLeaf(to, filepath.Base(target), toMount)
	if err != nil || !hasB || b != original {
		return errors.New("LAYOUT_MOVE_POSTIMAGE_UNVERIFIED")
	}
	if err = forwardLayoutMoveTree(target, toMount); err != nil {
		return err
	}
	return nil
}
