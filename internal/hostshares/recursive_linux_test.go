package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

// A real, isolated nested-Linux probe. Opt-in because it performs mounts;
// it never touches a registered Shares directory or an Incus device.
func TestDetachedRecursiveReadonly(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("requires explicit disposable native mount fixture")
	}
	root := t.TempDir()
	source, external, view := filepath.Join(root, "source"), filepath.Join(root, "external"), filepath.Join(root, "view")
	child := filepath.Join(source, "test")
	for _, p := range []string{source, external, view, child} {
		if err := os.Mkdir(p, 0755); err != nil {
			t.Fatal(err)
		}
	}
	marker := filepath.Join(external, "hello.txt")
	if err := os.WriteFile(marker, []byte("helloworld"), 0644); err != nil {
		t.Fatal(err)
	}
	if err := unix.Mount(external, child, "", unix.MS_BIND, ""); err != nil {
		t.Fatal("source fixture mount:", err)
	}
	defer func() {
		if err := unix.Unmount(child, 0); err != nil {
			t.Error("cleanup input:", err)
		}
	}()
	src, err := unix.Open(source, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(src)
	tree, err := cloneReadonlyMount(src, true)
	if err != nil {
		t.Fatal(err)
	}
	target, err := unix.Open(view, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC|unix.O_NOFOLLOW, 0)
	if err != nil {
		unix.Close(tree)
		t.Fatal(err)
	}
	err = unix.MoveMount(tree, "", target, "", unix.MOVE_MOUNT_F_EMPTY_PATH|unix.MOVE_MOUNT_T_EMPTY_PATH)
	unix.Close(tree)
	unix.Close(target)
	if err != nil {
		t.Fatal(err)
	}
	viewChild := filepath.Join(view, "test")
	defer func() {
		if err := unix.Unmount(viewChild, 0); err != nil {
			t.Error("cleanup published child:", err)
		}
		if err := unix.Unmount(view, 0); err != nil {
			t.Error("cleanup published root:", err)
		}
	}()
	for _, p := range []string{view, viewChild} {
		var fs unix.Statfs_t
		need := int64(unix.ST_RDONLY | unix.ST_NOSUID | unix.ST_NODEV)
		if err := unix.Statfs(p, &fs); err != nil || int64(fs.Flags)&need != need {
			t.Fatalf("recursive flags unverified at %s: %v", p, err)
		}
		if err := os.WriteFile(filepath.Join(p, "write-probe"), []byte("denied"), 0600); !errors.Is(err, unix.EROFS) {
			t.Fatalf("expected EROFS at %s: %v", p, err)
		}
	}
	published := filepath.Join(viewChild, "hello.txt")
	if raw, err := os.ReadFile(published); err != nil || string(raw) != "helloworld" {
		t.Fatalf("nested file not visible: %q %v", raw, err)
	}
	if err := os.WriteFile(marker, []byte("host-edit"), 0644); err != nil {
		t.Fatal("original source must remain writable:", err)
	}
	if raw, err := os.ReadFile(published); err != nil || string(raw) != "host-edit" {
		t.Fatalf("host edit not visible: %q %v", raw, err)
	}
	t.Log("recursive source child visible; every published mount read-only/nosuid/nodev; source writable")
}
