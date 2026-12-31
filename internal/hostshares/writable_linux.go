package hostshares

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"golang.org/x/sys/unix"
)

// A boot-local, operator-owned grant is separate from all guest-visible
// data. It authorizes one top-level directory object, never a subtree of
// mounts. Install before binding and remove only after verified withdrawal.
const grantRoot = "/run/boxweave-shares-rw"

var grantName = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$`)

func grantMatches(raw string, id identity, kind uint32) bool {
	return kind == unix.S_IFDIR && id.ino != 0 && raw == fmt.Sprintf("rw-v1 %d:%d\n", id.dev, id.ino)
}

func (v View) writable(rel string, id identity, kind uint32) (bool, error) {
	if !grantName.MatchString(rel) || !uuidPattern.MatchString(v.uuid) {
		return false, nil
	}
	dir, err := unix.Openat2(unix.AT_FDCWD, grantRoot, &unix.OpenHow{
		Flags:   unix.O_DIRECTORY | unix.O_CLOEXEC | unix.O_RDONLY,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if errors.Is(err, unix.ENOENT) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	defer unix.Close(dir)
	if err = modeCheck(dir, 0755); err != nil {
		return false, err
	}
	fd, err := unix.Openat2(dir, v.uuid+"."+rel, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_CLOEXEC | unix.O_NONBLOCK | unix.O_NOCTTY,
		Resolve: safeResolve | unix.RESOLVE_NO_XDEV,
	})
	if errors.Is(err, unix.ENOENT) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	f := os.NewFile(uintptr(fd), "shares-write-grant")
	defer f.Close()
	var st unix.Stat_t
	if unix.Fstat(fd, &st) != nil || st.Mode&unix.S_IFMT != unix.S_IFREG ||
		st.Nlink != 1 || modeCheck(fd, 0644) != nil {
		return false, errors.New("SHARES_WRITE_GRANT_UNTRUSTED")
	}
	raw, err := io.ReadAll(io.LimitReader(f, 128))
	if err != nil || !grantMatches(string(raw), id, kind) {
		return false, errors.New("SHARES_WRITE_GRANT_MISMATCH")
	}
	return true, nil
}

func writableLeaf(rel string, children map[string]identity) bool {
	if !grantName.MatchString(rel) {
		return false
	}
	for other := range children {
		if strings.HasPrefix(other, rel+"/") {
			return false
		}
	}
	return true
}

func verifyWriteGrant(root, rel string, m shareMount) error {
	v, err := ForBox(filepath.Base(root))
	if err != nil || v.Published() != root || !grantName.MatchString(rel) {
		return errors.New("SHARES_WRITE_TARGET_INVALID")
	}
	parent, err := unix.Open(root, unix.O_PATH|unix.O_DIRECTORY|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if err != nil {
		return err
	}
	defer unix.Close(parent)
	fd, kind, err := openMountEntry(parent, rel)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	id, err := fileIdentity(fd)
	if err != nil || id.mount != m.id {
		return errors.New("SHARES_WRITE_MOUNT_CHANGED")
	}
	ok, err := v.writable(rel, id, kind)
	if err != nil || !ok {
		return errors.New("SHARES_WRITE_GRANT_UNVERIFIED")
	}
	return nil
}
