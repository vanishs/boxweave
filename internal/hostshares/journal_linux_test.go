package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

func TestDurableChildRecovery(t *testing.T) {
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
	if err = v.Publish(); err != nil {
		t.Fatal(err)
	}
	source, target := filepath.Join(root, "source"), filepath.Join(v.Input(), "child")
	for _, p := range []string{source, target} {
		if err = os.Mkdir(p, 0755); err != nil {
			t.Fatal(err)
		}
	}
	if err = os.WriteFile(filepath.Join(source, "marker"), []byte("retained"), 0644); err != nil {
		t.Fatal(err)
	}
	active := false
	t.Cleanup(func() {
		if active {
			if e := unix.Unmount(target, 0); e != nil {
				t.Error(e)
			}
		}
		if e := v.reconcileChildren(map[string]identity{}); e != nil {
			t.Error("cleanup children", e)
		}
		if e := v.Withdraw(); e != nil {
			t.Error("cleanup root", e)
		}
	})
	bind := func() {
		t.Helper()
		if e := unix.Mount(source, target, "", unix.MS_BIND, ""); e != nil {
			t.Fatal(e)
		}
		active = true
	}
	unbind := func() {
		t.Helper()
		if e := unix.Unmount(target, 0); e != nil {
			t.Fatal(e)
		}
		active = false
	}
	known := map[string]identity{}
	bind()
	if err = v.reconcileChildren(known); err != nil {
		t.Fatal(err)
	}
	if known["child"].unique == 0 {
		t.Fatal("missing durable unique identity")
	}
	pub := filepath.Join(v.Published(), "child", "marker")
	if raw, e := os.ReadFile(pub); e != nil || string(raw) != "retained" {
		t.Fatal("publication missing", e)
	}
	// Lose every process-local observation while a stale published mount
	// remains. A new process can withdraw only its exact recorded ID.
	unbind()
	if err = v.reconcileChildren(map[string]identity{}); err != nil {
		t.Fatal("restart recovery", err)
	}
	if _, e := os.Stat(pub); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("stale publication retained", e)
	}
	if raw, e := os.ReadFile(filepath.Join(source, "marker")); e != nil || string(raw) != "retained" {
		t.Fatal("source changed", e)
	}

	bind()
	if err = v.reconcileChildren(map[string]identity{}); err != nil {
		t.Fatal(err)
	}
	// Reject a valid-looking record with a different non-reusable ID.
	// Restore the exact original record after the negative test.
	d, e := v.open(false)
	if e != nil {
		t.Fatal(e)
	}
	fd, mounted, e := v.check(d)
	if e != nil || !mounted {
		d.close()
		t.Fatal("view missing", e)
	}
	id, e := fileIdentity(fd)
	unix.Close(fd)
	if e != nil {
		d.close()
		t.Fatal(e)
	}
	j, e := v.openChildJournal(d, id)
	if e != nil {
		d.close()
		t.Fatal(e)
	}
	actual := j.record.Children["child"]
	if !actual.valid() {
		j.close()
		d.close()
		t.Fatal("record missing")
	}
	j.record.Children["child"] = mountProof{Device: actual.Device, Inode: actual.Inode, Unique: actual.Unique + 100000000}
	e = j.store()
	j.close()
	d.close()
	if e != nil {
		t.Fatal(e)
	}
	unbind()
	e = v.reconcileChildren(map[string]identity{})
	if e == nil || e.Error() != "SHARES_CHILD_JOURNAL_IDENTITY_CHANGED" {
		t.Fatal("foreign record accepted", e)
	}
	if raw, e := os.ReadFile(pub); e != nil || string(raw) != "retained" {
		t.Fatal("foreign record caused withdrawal", e)
	}
	d, e = v.open(false)
	if e != nil {
		t.Fatal(e)
	}
	j, e = v.openChildJournal(d, id)
	if e != nil {
		d.close()
		t.Fatal(e)
	}
	j.record.Children["child"] = actual
	e = j.store()
	j.close()
	d.close()
	if e != nil {
		t.Fatal(e)
	}
	if err = v.reconcileChildren(map[string]identity{}); err != nil {
		t.Fatal("exact identity recovery", err)
	}
	if _, e := os.Stat(pub); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("stale publication retained", e)
	}
	t.Log("lost volatile observations recovered; wrong unique identity refused; source retained")
}

func TestChildJournalIntentWithoutEffect(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("disposable native mount fixture required")
	}
	v, e := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if e != nil {
		t.Fatal(e)
	}
	if e = v.Prepare(); e != nil {
		t.Fatal(e)
	}
	if e = v.Publish(); e != nil {
		t.Fatal(e)
	}
	defer func() {
		if e := v.Withdraw(); e != nil {
			t.Error(e)
		}
	}()
	d, e := v.open(false)
	if e != nil {
		t.Fatal(e)
	}
	fd, mounted, e := v.check(d)
	if e != nil || !mounted {
		d.close()
		t.Fatal("view missing", e)
	}
	root, e := fileIdentity(fd)
	unix.Close(fd)
	if e != nil {
		d.close()
		t.Fatal(e)
	}
	j, e := v.openChildJournal(d, root)
	if e != nil {
		d.close()
		t.Fatal(e)
	}
	tree, e := cloneReadonlyMount(d.source, false)
	if e != nil {
		j.close()
		d.close()
		t.Fatal(e)
	}
	id, e := fileIdentity(tree)
	if e == nil {
		j.record.Children["never-attached"] = proofFor(id)
		e = j.store()
	}
	unix.Close(tree)
	j.close()
	d.close()
	if e != nil {
		t.Fatal(e)
	}
	if e = v.reconcileChildren(map[string]identity{}); e != nil {
		t.Fatal("unperformed intent recovery", e)
	}
	d, e = v.open(false)
	if e != nil {
		t.Fatal(e)
	}
	defer d.close()
	j, e = v.openChildJournal(d, root)
	if e != nil {
		t.Fatal(e)
	}
	defer j.close()
	if len(j.record.Children) != 0 {
		t.Fatal("unperformed intent not resolved")
	}
}
