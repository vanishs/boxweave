package hostshares

import (
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"golang.org/x/sys/unix"
)

func (v View) Writable() string { return filepath.Join(v.root, "rw", v.uuid) }

// The controller cannot traverse either private input. Root marks the
// readonly generation root before attaching a writable child. This is a
// publication witness only. Source selection always comes from rw/UUID.
func witnessKey(name string) string {
	return fmt.Sprintf("user.boxweave.rw.%x", sha256.Sum256([]byte(name)))
}

func witnessValue(id identity) string { return fmt.Sprintf("%d:%d", id.dev, id.ino) }

func verifyWriteGrant(root, rel string, m shareMount) error {
	if !validChildPath(rel) || strings.Contains(rel, "/") || !uuidPattern.MatchString(filepath.Base(root)) {
		return errors.New("SHARES_WRITE_TARGET_INVALID")
	}
	parent, err := unix.Open(root, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_NOFOLLOW|unix.O_CLOEXEC, 0)
	if err != nil {
		return err
	}
	defer unix.Close(parent)
	fd, _, err := openMountEntry(parent, rel)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	id, err := fileIdentity(fd)
	var buf [64]byte
	n, e := unix.Fgetxattr(parent, witnessKey(rel), buf[:])
	if err != nil || id.mount != m.id || e != nil || string(buf[:n]) != witnessValue(id) {
		return errors.New("SHARES_WRITE_WITNESS_UNVERIFIED")
	}
	return nil
}

// Never cover an operator entry. Only a tagged, empty, root-owned target
// on the original input filesystem may be reused or removed.
const targetTag = "user.boxweave.placeholder"

func placeholder(parent int, name string, kind uint32, action string) error {
	flags := uint64(unix.O_RDONLY | unix.O_NONBLOCK | unix.O_CLOEXEC | unix.O_NOCTTY)
	open := func() (int, error) {
		return unix.Openat2(parent, name, &unix.OpenHow{Flags: flags, Resolve: safeResolve | unix.RESOLVE_NO_XDEV})
	}
	var st unix.Stat_t
	err := unix.Fstatat(parent, name, &st, unix.AT_SYMLINK_NOFOLLOW)
	fresh := errors.Is(err, unix.ENOENT)
	if fresh {
		if action != "create" {
			return nil
		}
		if kind == unix.S_IFDIR {
			err = unix.Mkdirat(parent, name, 0500)
		} else {
			var f int
			f, err = unix.Openat(parent, name, unix.O_CREAT|unix.O_EXCL|unix.O_CLOEXEC, 0400)
			if err == nil {
				unix.Close(f)
			}
		}
	} else if err == nil && st.Mode&unix.S_IFMT != unix.S_IFDIR && st.Mode&unix.S_IFMT != unix.S_IFREG {
		return errors.New("SHARES_NAME_CONFLICT")
	}
	if err != nil {
		return err
	}
	fd, err := open()
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	if unix.Fstat(fd, &st) != nil || st.Uid != 0 || st.Gid != 0 {
		return errors.New("SHARES_NAME_CONFLICT")
	}
	actual := st.Mode & unix.S_IFMT
	if action != "remove" && kind != actual {
		return errors.New("SHARES_NAME_CONFLICT")
	}
	remove := 0
	switch actual {
	case unix.S_IFDIR:
		if modeCheck(fd, 0500) != nil || emptyDirectory(fd) != nil {
			return errors.New("SHARES_NAME_CONFLICT")
		}
		remove = unix.AT_REMOVEDIR
	case unix.S_IFREG:
		if modeCheck(fd, 0400) != nil || st.Size != 0 || st.Nlink != 1 {
			return errors.New("SHARES_NAME_CONFLICT")
		}
	default:
		return errors.New("SHARES_NAME_CONFLICT")
	}
	tag := fmt.Sprintf("%d:%d:%s", st.Dev, st.Ino, name)
	if fresh {
		return unix.Fsetxattr(fd, targetTag, []byte(tag), unix.XATTR_CREATE)
	}
	var buf [320]byte
	n, err := unix.Fgetxattr(fd, targetTag, buf[:])
	if err != nil || string(buf[:n]) != tag {
		return errors.New("SHARES_NAME_CONFLICT")
	}
	if action == "remove" {
		return unix.Unlinkat(parent, name, remove)
	}
	return nil
}

func (v View) sources(raw string, d directories) (map[string]identity, map[string]bool, error) {
	src, err := observedChildren(raw, v.Input(), d.source)
	writes := map[string]bool{}
	if err != nil || d.rw < 0 {
		return src, writes, err
	}
	mounts, err := shareMounts(raw, v.Writable())
	if err != nil {
		return nil, nil, err
	}
	for name := range mounts {
		if name == "." || strings.Contains(name, "/") {
			return nil, nil, errors.New("SHARES_WRITE_NESTING_REFUSED")
		}
	}
	fd, err := openDirectory(d.rw, ".", false)
	if err != nil {
		return nil, nil, err
	}
	f := os.NewFile(uintptr(fd), "shares-rw")
	defer f.Close()
	names, err := f.Readdirnames(1025)
	if err != nil && !errors.Is(err, io.EOF) {
		return nil, nil, err
	}
	if len(names)+len(src) > 1023 {
		return nil, nil, errors.New("SHARES_SUBMOUNT_LIMIT")
	}
	for _, name := range names {
		if !validChildPath(name) || strings.Contains(name, "/") {
			return nil, nil, errors.New("SHARES_WRITE_TARGET_INVALID")
		}
		if _, exists := src[name]; exists {
			return nil, nil, errors.New("SHARES_NAME_CONFLICT")
		}
		entry, kind, e := openMountEntry(d.rw, name)
		if e != nil {
			return nil, nil, e
		}
		id, e := fileIdentity(entry)
		unix.Close(entry)
		if e != nil {
			return nil, nil, e
		}
		if e = placeholder(d.source, name, kind, "check"); e != nil {
			return nil, nil, e
		}
		src[name], writes[name] = id, true
	}
	return src, writes, nil
}
