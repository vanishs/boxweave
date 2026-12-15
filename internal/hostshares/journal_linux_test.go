package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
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

// No mount mutation is needed to freeze and exercise the real child-record
// reader and atomic writer across compatible versions.
func TestEvolutionBaselineSharesChildRecord(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned record fixture")
	}
	const a = `{"schema":1,"boot":"11111111-1111-4111-8111-111111111111","generation":"03236547-9abc-4def-8234-0123456789ab","root":{"device":2,"inode":3,"unique_mount":4},"children":{"a":{"device":2,"inode":5,"unique_mount":6}}}`
	const b = `{"schema":1,"boot":"11111111-1111-4111-8111-111111111111","generation":"03236547-9abc-4def-8234-0123456789ab","root":{"device":2,"inode":3,"unique_mount":4},"children":{"a":{"device":2,"inode":5,"unique_mount":6},"b":{"device":2,"inode":7,"unique_mount":8}}}`
	dir := t.TempDir()
	fd, err := unix.Open(dir, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(fd)
	name := "fixture.json"
	path := filepath.Join(dir, name)
	if err = os.WriteFile(path, []byte(a), 0600); err != nil {
		t.Fatal(err)
	}
	old, err := readChildJournal(fd, name, testUUID)
	if err != nil {
		t.Fatal(err)
	}
	j := childJournalFile{dir: fd, name: name, record: old}
	if err = j.store(); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(path)
	if err != nil || string(raw) != a {
		t.Fatal("v1 writer changed bytes", err)
	}
	j.record.Children["b"] = mountProof{Device: 2, Inode: 7, Unique: 8}
	if err = j.store(); err != nil {
		t.Fatal(err)
	}
	raw, err = os.ReadFile(path)
	if err != nil || string(raw) != b {
		t.Fatal("compatible new child not represented", err)
	}
	got, err := readChildJournal(fd, name, testUUID)
	if err != nil || got.Children["a"] != (mountProof{2, 5, 6}) || got.Children["b"] != (mountProof{2, 7, 8}) {
		t.Fatal("baseline reader lost old or new child", err)
	}
	for _, bad := range []string{
		strings.Replace(b, `"schema":1`, `"schema":2`, 1),
		strings.Replace(b, `"schema":1`, `"schema":1,"schema":1`, 1),
		strings.Replace(b, `"unique_mount":8`, `"unique_mount":9,"unique_mount":8`, 1),
		strings.Replace(b, `"unique_mount":8`, `"unique_mount":8,"future":true`, 1),
		b + "\n",
	} {
		if err = os.WriteFile(path, []byte(bad), 0600); err != nil {
			t.Fatal(err)
		}
		if _, err = readChildJournal(fd, name, testUUID); err == nil {
			t.Fatal("unknown/ambiguous Shares record accepted")
		}
		current, err := os.ReadFile(path)
		if err != nil || string(current) != bad {
			t.Fatal("refusal changed original", err)
		}
	}
}

// The Forward continuity check must not create a missing record or silently
// accept an unsupported retained record, even before the next Guard run.
func TestEvolutionBaselineSharesReadOnlyFormat(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned record fixture")
	}
	dir := t.TempDir()
	fd, err := unix.Open(dir, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(fd)
	v, err := newView(dir, testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.checkChildJournalFormat(fd); err != nil {
		t.Fatal(err)
	}
	records := filepath.Join(dir, "records")
	if _, err = os.Stat(records); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("observer created records", err)
	}
	if err = os.Mkdir(records, 0700); err != nil {
		t.Fatal(err)
	}
	if err = v.checkChildJournalFormat(fd); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(records, testUUID+".json")
	if _, err = os.Stat(path); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("observer created record", err)
	}
	const bad = `{"schema":2}`
	if err = os.WriteFile(path, []byte(bad), 0600); err != nil {
		t.Fatal(err)
	}
	if err = v.checkChildJournalFormat(fd); err == nil {
		t.Fatal("future record accepted")
	}
	if raw, e := os.ReadFile(path); e != nil || string(raw) != bad {
		t.Fatal("observer changed record", e)
	}
}
