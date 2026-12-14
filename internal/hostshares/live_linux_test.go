package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

func TestMountEntryKinds(t *testing.T) {
	root := t.TempDir()
	if err := os.Mkdir(filepath.Join(root, "dir"), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "file"), []byte("fixture"), 0644); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink("file", filepath.Join(root, "alias")); err != nil {
		t.Fatal(err)
	}
	if err := unix.Mkfifo(filepath.Join(root, "fifo"), 0600); err != nil {
		t.Fatal(err)
	}
	fd, err := unix.Open(root, unix.O_PATH|unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(fd)
	for name, want := range map[string]uint32{"dir": unix.S_IFDIR, "file": unix.S_IFREG} {
		entry, kind, err := openMountEntry(fd, name)
		if err != nil {
			t.Fatal(name, err)
		}
		unix.Close(entry)
		if kind != want {
			t.Fatalf("%s: got %o want %o", name, kind, want)
		}
	}
	for _, name := range []string{"alias", "fifo", "../", "/"} {
		entry, _, err := openMountEntry(fd, name)
		if err == nil {
			unix.Close(entry)
			t.Fatalf("accepted %q", name)
		}
	}
}

// Native integration of the actual reconciler in a disposable temporary
// namespace tree. No registered production Shares or Incus devices.
func TestLiveSubmountReconciliation(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("disposable native mount fixture required")
	}
	root := t.TempDir()
	v, err := newView(filepath.Join(root, "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	known := map[string]identity{}
	if err = v.Publish(); err != nil {
		t.Fatal(err)
	}
	// Close published mounts before Go removes temporary operator data.
	t.Cleanup(func() {
		d, e := v.open(false)
		if e != nil {
			t.Error(e)
			return
		}
		fd, mounted, e := v.check(d)
		if e == nil && mounted {
			e = v.syncChildren(d, fd, known, true)
		}
		if fd >= 0 {
			unix.Close(fd)
		}
		d.close()
		if e != nil {
			t.Error("publication cleanup:", e)
			return
		}
		if e = v.Withdraw(); e != nil {
			t.Error(e)
		}
	})
	write := func(p, content string) {
		t.Helper()
		if e := os.WriteFile(p, []byte(content), 0644); e != nil {
			t.Fatal(e)
		}
	}
	mkdir := func(p string) {
		t.Helper()
		if e := os.MkdirAll(p, 0755); e != nil {
			t.Fatal(e)
		}
	}
	srcA, srcB, nested := filepath.Join(root, "a"), filepath.Join(root, "b"), filepath.Join(root, "nested")
	mkdir(filepath.Join(srcA, "deep"))
	mkdir(srcB)
	mkdir(nested)
	write(filepath.Join(srcA, "hello.txt"), "A")
	write(filepath.Join(srcB, "hello.txt"), "B")
	write(filepath.Join(nested, "hello.txt"), "deep")
	fileSource, fileSource2 := filepath.Join(root, "one.txt"), filepath.Join(root, "two.txt")
	write(fileSource, "one")
	write(fileSource2, "two")
	for _, rel := range []string{"a", "b"} {
		mkdir(filepath.Join(v.Input(), rel))
	}
	write(filepath.Join(v.Input(), "file.txt"), "placeholder")
	active := map[string]bool{}
	// This defer runs before publication cleanup. Reconcile all source
	// removals with the exact known identities while the root remains live.
	defer func() {
		for _, rel := range []string{"a/deep", "file.txt", "b", "a"} {
			if active[rel] {
				if e := unix.Unmount(filepath.Join(v.Input(), rel), 0); e != nil {
					t.Error(e)
				}
			}
		}
	}()
	bind := func(source, rel string) {
		t.Helper()
		if e := unix.Mount(source, filepath.Join(v.Input(), rel), "", unix.MS_BIND, ""); e != nil {
			t.Fatal(e)
		}
		active[rel] = true
	}
	unbind := func(rel string) {
		t.Helper()
		if e := unix.Unmount(filepath.Join(v.Input(), rel), 0); e != nil {
			t.Fatal(e)
		}
		delete(active, rel)
	}
	reconcile := func() {
		t.Helper()
		if e := v.reconcileChildren(known); e != nil {
			t.Fatal(e)
		}
	}
	read := func(rel, want string) {
		t.Helper()
		if raw, e := os.ReadFile(filepath.Join(v.Published(), rel)); e != nil || string(raw) != want {
			t.Fatalf("%s: %q %v", rel, raw, e)
		}
	}
	deny := func(rel string) {
		t.Helper()
		if e := os.WriteFile(filepath.Join(v.Published(), rel), []byte("denied"), 0644); !errors.Is(e, unix.EROFS) {
			t.Fatalf("%s: expected EROFS, got %v", rel, e)
		}
	}
	bind(srcA, "a")
	bind(srcB, "b")
	bind(nested, "a/deep")
	bind(fileSource, "file.txt")
	if err := v.Verify(); err != nil {
		t.Fatal("safe existing publication rejected before synchronization", err)
	}
	if err := v.verify(true); err == nil || err.Error() != "SHARES_CHILD_SYNC_PENDING" {
		t.Fatal("incomplete publication reported converged", err)
	}
	reconcile()
	if err := v.verify(true); err != nil {
		t.Fatal("converged publication refused", err)
	}
	read("a/hello.txt", "A")
	read("b/hello.txt", "B")
	read("a/deep/hello.txt", "deep")
	read("file.txt", "one")
	for _, rel := range []string{"a/hello.txt", "b/hello.txt", "a/deep/hello.txt", "file.txt"} {
		deny(rel)
	}
	write(fileSource, "updated")
	read("file.txt", "updated")
	unbind("file.txt")
	reconcile()
	read("file.txt", "placeholder")
	bind(fileSource2, "file.txt")
	reconcile()
	read("file.txt", "two")
	deny("file.txt")
	unbind("a/deep")
	reconcile()
	if _, e := os.Stat(filepath.Join(v.Published(), "a/deep/hello.txt")); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("nested unmount not visible", e)
	}
	unbind("a")
	reconcile()
	if _, e := os.Stat(filepath.Join(v.Published(), "a/hello.txt")); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("directory unmount not visible", e)
	}
	bind(srcB, "a")
	reconcile()
	read("a/hello.txt", "B")
	read("b/hello.txt", "B")
	unbind("file.txt")
	unbind("b")
	unbind("a")
	reconcile()
	if len(known) != 0 {
		t.Fatalf("stale mount identities: %v", known)
	}
	t.Log("multiple directories, nested bind, file bind, live edit, unbind, rebind and readonly passed")
}
