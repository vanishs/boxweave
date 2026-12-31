package hostshares

import (
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

func TestWritableInputPath(t *testing.T) {
	v, err := ForBox(testUUID)
	if err != nil || v.Writable() != filepath.Join(filepath.Dir(filepath.Dir(v.Input())), "rw", testUUID) {
		t.Fatal(v, err)
	}
	if witnessKey("a") == witnessKey("b") {
		t.Fatal("witness alias")
	}
	if err = verifyWriteGrant(v.Published(), ".", shareMount{}); err == nil {
		t.Fatal("writable root accepted")
	}
	if err = verifyWriteGrant(v.Published(), "a/b", shareMount{}); err == nil {
		t.Fatal("nested write accepted")
	}
	if fd, err := cloneShareMount(-1, true, true); fd != -1 || err == nil || err.Error() != "SHARES_RECURSIVE_WRITE_REFUSED" {
		t.Fatal("recursive writable clone reached syscall")
	}
}

func TestWritableDualInput(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("requires disposable native mount fixture")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	check := func(e error) {
		t.Helper()
		if e != nil {
			t.Fatal(e)
		}
	}
	check(v.Prepare())
	ro := filepath.Join(v.Input(), "reference")
	rw := filepath.Join(v.Writable(), "media")
	file := filepath.Join(v.Writable(), "file")
	check(os.WriteFile(ro, []byte("original"), 0644))
	check(os.Mkdir(rw, 0755))
	check(os.WriteFile(file, []byte("initial"), 0644))
	check(v.Publish())
	defer func() { check(v.Withdraw()) }()
	check(v.Verify())
	if os.WriteFile(filepath.Join(v.Published(), "reference"), nil, 0644) == nil {
		t.Fatal("read-only sibling writable")
	}
	for _, name := range []string{"media/new", "file"} {
		check(os.WriteFile(filepath.Join(v.Published(), name), []byte("changed"), 0644))
		data, e := os.ReadFile(filepath.Join(v.Writable(), name))
		if e != nil || string(data) != "changed" {
			t.Fatal(name, e)
		}
	}
	conflict := filepath.Join(v.Writable(), "reference")
	check(os.Mkdir(conflict, 0755))
	if v.Publish() == nil {
		t.Fatal("collision accepted")
	}
	check(os.Remove(conflict))
	check(os.Remove(file))
	check(v.Publish())
	if _, e := os.Stat(filepath.Join(v.Published(), "file")); !os.IsNotExist(e) {
		t.Fatal("stale target", e)
	}
	data, err := os.ReadFile(ro)
	if err != nil || string(data) != "original" {
		t.Fatal("operator data changed", err)
	}
}

func TestRecoverRegisteredViewDefersNameConflict(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("requires disposable native mount fixture")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	check := func(e error) {
		t.Helper()
		if e != nil {
			t.Fatal(e)
		}
	}
	check(v.Prepare())
	if err = recoverRegisteredView(v); err == nil || err.Error() != "SHARES_STARTUP_RECONCILE: SHARES_VIEW_NOT_PUBLISHED" {
		t.Fatal("unpublished root accepted", err)
	}
	ro := filepath.Join(v.Input(), "reference")
	rw := filepath.Join(v.Writable(), "media")
	check(os.Mkdir(ro, 0755))
	check(os.WriteFile(filepath.Join(ro, "ro.txt"), []byte("original"), 0644))
	check(os.Mkdir(rw, 0755))
	check(os.WriteFile(filepath.Join(rw, "note.txt"), []byte("media"), 0644))
	check(v.Publish())
	defer func() { check(v.Withdraw()) }()
	check(v.reconcileChildren(map[string]identity{}))
	conflict := filepath.Join(v.Writable(), "reference")
	check(os.Mkdir(conflict, 0755))
	if err = v.reconcileChildren(map[string]identity{}); err == nil || err.Error() != "SHARES_NAME_CONFLICT" {
		t.Fatal("duplicate name accepted", err)
	}
	if err = recoverRegisteredView(v); err != nil {
		t.Fatal("startup refused a published root with invalid child inventory", err)
	}
	if err = v.requirePublished(); err != nil {
		t.Fatal("conflict withdrew the generation root", err)
	}
	data, err := os.ReadFile(filepath.Join(ro, "ro.txt"))
	if err != nil || string(data) != "original" {
		t.Fatal("operator data changed", err)
	}
	check(os.Remove(conflict))
	check(recoverRegisteredView(v))
	check(v.reconcileChildren(map[string]identity{}))
	check(v.verify(true))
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
	err = unix.MoveMount(tree, "", unix.AT_FDCWD, view, unix.MOVE_MOUNT_F_EMPTY_PATH)
	unix.Close(tree)
	if err != nil {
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
