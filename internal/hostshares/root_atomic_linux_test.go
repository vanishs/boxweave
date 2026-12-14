package hostshares

import (
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

// Probe whether the isolated shared group can be finalized on the detached
// readonly mount before its single visible attachment. No registered
// installed generation or native device is touched.
func TestDetachedSharedRootPublication(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("disposable native mount fixture required")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	d, err := v.open(false)
	if err != nil {
		t.Fatal(err)
	}
	target, mounted, err := v.check(d)
	if err != nil || mounted {
		d.close()
		t.Fatal("fixture target", err)
	}
	tree, err := cloneReadonlyMount(d.source, false)
	if err != nil {
		unix.Close(target)
		d.close()
		t.Fatal(err)
	}
	err = unix.MountSetattr(tree, "", unix.AT_EMPTY_PATH, &unix.MountAttr{Propagation: unix.MS_SHARED})
	if err != nil {
		unix.Close(tree)
		unix.Close(target)
		d.close()
		t.Fatal("detached shared", err)
	}
	err = unix.MoveMount(tree, "", target, "", unix.MOVE_MOUNT_F_EMPTY_PATH|unix.MOVE_MOUNT_T_EMPTY_PATH)
	unix.Close(tree)
	unix.Close(target)
	d.close()
	if err != nil {
		t.Fatal("attach shared tree", err)
	}
	defer func() {
		if e := unix.Unmount(v.Published(), 0); e != nil {
			t.Error("fixture unmount", e)
		}
	}()
	// Observe as a new process would, without any post-attach mutation.
	if err = v.Verify(); err != nil {
		t.Fatal("atomic shared publication", err)
	}
	if err = v.Publish(); err != nil {
		t.Fatal("lost acknowledgement recovery", err)
	}
	t.Log("detached readonly shared root verified immediately after single attachment")
}
