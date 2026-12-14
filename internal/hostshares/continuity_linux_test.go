package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"slices"
	"testing"

	"golang.org/x/sys/unix"
)

func TestActiveShareContinuity(t *testing.T) {
	if os.Getenv("BW_TEST_RECURSIVE_MOUNTS") != "1" {
		t.Skip("disposable native fixture required")
	}
	root := t.TempDir()
	shares := filepath.Join(root, "shares")
	v, e := newView(shares, testUUID)
	if e != nil {
		t.Fatal(e)
	}
	if e = v.Prepare(); e != nil {
		t.Fatal(e)
	}
	if e = v.Publish(); e != nil {
		t.Fatal(e)
	}
	source, target := filepath.Join(root, "source"), filepath.Join(v.Input(), "child")
	for _, p := range []string{source, target} {
		if e = os.Mkdir(p, 0755); e != nil {
			t.Fatal(e)
		}
	}
	marker := filepath.Join(source, "marker")
	if e = os.WriteFile(marker, []byte("one"), 0644); e != nil {
		t.Fatal(e)
	}
	active := false
	defer func() {
		if active {
			if e := unix.Unmount(target, 0); e != nil {
				t.Error(e)
			}
		}
		if e := v.reconcileChildren(map[string]identity{}); e != nil {
			t.Error(e)
		}
		if e := v.Withdraw(); e != nil {
			t.Error(e)
		}
	}()
	authorize := func(names []string) error {
		if !slices.Equal(names, []string{testUUID}) {
			return errors.New("unexpected generation")
		}
		return nil
	}
	observe := func() Continuity {
		t.Helper()
		w, e := observeContinuity(shares, authorize)
		if e != nil || w.Count != 1 || len(w.StructureSHA256) != 64 || len(w.RuntimeSHA256) != 64 {
			t.Fatal(w, e)
		}
		return w
	}
	before := observe()
	if e = unix.Mount(source, target, "", unix.MS_BIND, ""); e != nil {
		t.Fatal(e)
	}
	active = true
	if _, e = observeContinuity(shares, authorize); e == nil {
		t.Fatal("unpublished child accepted")
	}
	if e = v.reconcileChildren(map[string]identity{}); e != nil {
		t.Fatal(e)
	}
	after := observe()
	if before.StructureSHA256 != after.StructureSHA256 || before.RuntimeSHA256 == after.RuntimeSHA256 {
		t.Fatal("wrong witness partition")
	}
	if e = os.WriteFile(marker, []byte("host edit"), 0644); e != nil {
		t.Fatal(e)
	}
	if now := observe(); now != after {
		t.Fatal("operator file contents were included", now)
	}
	if e = unix.Unmount(target, 0); e != nil {
		t.Fatal(e)
	}
	active = false
	if _, e = observeContinuity(shares, authorize); e == nil {
		t.Fatal("stale child accepted")
	}
	if e = v.reconcileChildren(map[string]identity{}); e != nil {
		t.Fatal(e)
	}
	if now := observe(); now != before {
		t.Fatal("exact withdrawal did not restore witness", now, before)
	}
}
