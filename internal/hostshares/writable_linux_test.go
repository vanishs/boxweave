package hostshares

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"golang.org/x/sys/unix"
)

func TestWriteGrantScope(t *testing.T) {
	id := identity{dev: 45, ino: 123}
	const good = "rw-v1 45:123\n"
	if !grantMatches(good, id, unix.S_IFDIR) || grantMatches(good, id, unix.S_IFREG) {
		t.Fatal("write grants must select directories only")
	}
	for _, raw := range []string{"", "rw", "rw-v1 45:124\n", "rw-v1 46:123\n", good + good} {
		if grantMatches(raw, id, unix.S_IFDIR) {
			t.Fatal("accepted invalid grant", raw)
		}
	}
	children := map[string]identity{"media": id, "media2/sub": id}
	if !writableLeaf("media", children) {
		t.Fatal("unrelated sibling blocked")
	}
	children["media/sub"] = id
	for _, rel := range []string{".", "..", "media", "media/sub", "/media", strings.Repeat("x", 129)} {
		if writableLeaf(rel, children) {
			t.Fatal("unsafe writable mount", rel)
		}
	}
	if fd, err := cloneShareMount(-1, true, true); fd != -1 || err == nil || err.Error() != "SHARES_RECURSIVE_WRITE_REFUSED" {
		t.Fatal("recursive writable clone reached syscall")
	}
}

func TestWritableDetachedDirectory(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("requires disposable native mount fixture")
	}
	source, view := t.TempDir(), t.TempDir()
	fd, err := unix.Open(source, unix.O_PATH|unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(fd)
	tree, err := cloneShareMount(fd, false, true)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(tree)
	if err = unix.MoveMount(tree, "", unix.AT_FDCWD, view, unix.MOVE_MOUNT_F_EMPTY_PATH); err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := unix.Unmount(view, 0); err != nil {
			t.Error(err)
		}
	}()
	var fs unix.Statfs_t
	const mask = unix.ST_NOSUID | unix.ST_NODEV
	if err = unix.Statfs(view, &fs); err != nil || int64(fs.Flags)&mask != mask {
		t.Fatal("missing mount protections", err)
	}
	if err = os.WriteFile(filepath.Join(view, "probe"), []byte("shared"), 0600); err != nil {
		t.Fatal(err)
	}
	if data, err := os.ReadFile(filepath.Join(source, "probe")); err != nil || string(data) != "shared" {
		t.Fatal("write did not reach source", err)
	}
}
