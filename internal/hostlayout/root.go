package hostlayout

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"syscall"

	"golang.org/x/sys/unix"
)

// LayoutVersion identifies the filesystem contract, independently of the
// SQLite schema. V1 is the published legacy layout; V2 is the new root.
const (
	LayoutV1 = 1
	LayoutV2 = 2
)

// RootMode permits the controller to open its trusted delivery parent,
// but never permits it to create, rename or replace sibling entries.
const RootMode os.FileMode = 0755

// TraversalMode lets the service check known maintenance fence names
// without listing the root-owned maintenance/upgrade directories.
const TraversalMode os.FileMode = 0711

func trustedDirectory(info os.FileInfo, mode os.FileMode) bool {
	if info == nil || !info.IsDir() || info.Mode()&(os.ModePerm|os.ModeSetuid|os.ModeSetgid|os.ModeSticky) != mode {
		return false
	}
	owner, ok := info.Sys().(*syscall.Stat_t)
	return ok && owner.Uid == 0 && owner.Gid == 0
}

// InspectV2Root is read-only. A missing root is allowed at preflight;
// an existing untrusted, symlinked, mounted or legacy service-owned root
// is a conflict, not permission to adopt it or change its owner.
func InspectV2Root() (bool, error) {
	return inspectRoot(V2Root, RootMode)
}

func inspectRoot(path string, mode os.FileMode) (bool, error) {
	parent := filepath.Dir(path)
	fd, err := unix.Openat2(unix.AT_FDCWD, parent, &unix.OpenHow{
		Flags:   unix.O_PATH | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return false, err
	}
	defer unix.Close(fd)
	var st unix.Stat_t
	if err = unix.Fstat(fd, &st); err != nil {
		return false, err
	}
	if st.Uid != 0 || st.Mode&0022 != 0 {
		return false, errors.New("LAYOUT_PARENT_UNTRUSTED")
	}
	child, err := unix.Openat2(fd, filepath.Base(path), &unix.OpenHow{
		Flags:   unix.O_PATH | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV,
	})
	if errors.Is(err, unix.ENOENT) {
		return false, nil
	}
	if err != nil {
		return false, fmt.Errorf("LAYOUT_DIRECTORY_UNVERIFIED: %w", err)
	}
	f := os.NewFile(uintptr(child), path)
	defer f.Close()
	observed, err := f.Stat()
	if err != nil || !trustedDirectory(observed, mode) {
		return false, errors.New("LAYOUT_DIRECTORY_CONFLICT")
	}
	current, err := os.Lstat(path)
	if err != nil || !os.SameFile(observed, current) {
		return false, errors.New("LAYOUT_DIRECTORY_CHANGED")
	}
	return true, nil
}

// RequireV2Root verifies the fixed root and maintenance parents without
// mutating them. The installed manifest must still be checked separately.
func RequireV2Root() error {
	for _, dir := range []struct {
		path string
		mode os.FileMode
	}{
		{V2Root, RootMode}, {V2MaintenanceDir, TraversalMode}, {V2UpgradeDir, TraversalMode},
	} {
		present, err := inspectRoot(dir.path, dir.mode)
		if err != nil {
			return err
		}
		if !present {
			return errors.New("LAYOUT_DIRECTORY_MISSING")
		}
	}
	return nil
}

// StateLayout identifies the fixed path expected by an installed manifest.
// It is not proof that the filesystem or manifest is trustworthy.
func StateLayout(path string) int {
	switch path {
	case V1StateDir:
		return LayoutV1
	case V2StateDir:
		return LayoutV2
	default:
		return 0
	}
}

// PrepareV2Root is for the already reviewed local fresh-account setup.
// It does not create state, scoped journals, backup, or shares; those
// remain absent until their respective owners create them. It never
// renames/chowns existing data or accepts an arbitrary Host path.
func PrepareV2Root() error {
	if os.Geteuid() != 0 {
		return errors.New("LAYOUT_ROOT_REQUIRED")
	}
	for _, dir := range []struct {
		path string
		mode os.FileMode
	}{
		{V2Root, RootMode}, {V2MaintenanceDir, TraversalMode}, {V2UpgradeDir, TraversalMode},
	} {
		if err := ensureRootDirectory(dir.path, dir.mode); err != nil {
			return err
		}
	}
	return nil
}

func ensureRootDirectory(path string, mode os.FileMode) error {
	present, err := inspectRoot(path, mode)
	if err != nil || present {
		return err
	}
	parent := filepath.Dir(path)
	// Parent has already been verified, and is not writable by the
	// service. Publish only a new directory; never replace an entry.
	tmp, err := os.MkdirTemp(parent, ".bw-layout-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	if err = os.Chown(tmp, 0, 0); err != nil {
		return err
	}
	if err = os.Chmod(tmp, mode); err != nil {
		return err
	}
	f, err := os.Open(tmp)
	if err != nil {
		return err
	}
	err = f.Sync()
	closeErr := f.Close()
	if err != nil || closeErr != nil {
		return errors.Join(err, closeErr)
	}
	if err = unix.Renameat2(unix.AT_FDCWD, tmp, unix.AT_FDCWD, path, unix.RENAME_NOREPLACE); err != nil {
		return err
	}
	parentFile, err := os.Open(parent)
	if err != nil {
		return err
	}
	err = parentFile.Sync()
	closeErr = parentFile.Close()
	if err != nil || closeErr != nil {
		return errors.Join(err, closeErr)
	}
	present, err = inspectRoot(path, mode)
	if err != nil {
		return err
	}
	if !present {
		return errors.New("LAYOUT_DIRECTORY_MISSING")
	}
	return nil
}
