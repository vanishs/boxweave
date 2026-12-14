package hostshares

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"golang.org/x/sys/unix"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

const testUUID = "03236547-9abc-4def-8234-0123456789ab"

func TestFixedGenerationPaths(t *testing.T) {
	v, err := ForBox(testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if v.Input() != filepath.Join(hostlayout.V2SharesDir, "input", testUUID) ||
		v.Published() != filepath.Join(hostlayout.V2SharesDir, "views", testUUID) {
		t.Fatal("unexpected generation paths")
	}
	for _, bad := range []string{"", ".", "..", "../" + testUUID, testUUID + "/x", "A3236547-9abc-4def-8234-0123456789ab", "00000000-0000-0000-0000-000000000000"} {
		if _, err := ForBox(bad); err == nil {
			t.Errorf("accepted %q", bad)
		}
	}
}

func TestPrepareAndRetireDoNotTouchOperatorData(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned temporary directory fixture")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	marker := filepath.Join(v.Input(), "data.txt")
	if err = os.WriteFile(marker, []byte("operator data"), 0644); err != nil {
		t.Fatal(err)
	}
	if _, err = v.Device(); err == nil {
		t.Fatal("empty view accepted as published")
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	if err = v.Withdraw(); err != nil {
		t.Fatal(err)
	}
	if err = v.Retire(); err != nil {
		t.Fatal(err)
	}
	if err = v.Retire(); err != nil {
		t.Fatal(err)
	}
	if _, err = os.Lstat(v.Published()); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("empty view not retired", err)
	}
	if raw, err := os.ReadFile(marker); err != nil || string(raw) != "operator data" {
		t.Fatal("operator data changed", err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(v.Published(), "foreign.txt"), []byte("foreign"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = v.Publish(); err == nil {
		t.Fatal("occupied underlying view accepted")
	}
	if err = v.Retire(); err == nil {
		t.Fatal("occupied view retired")
	}
}

func TestPrepareRejectsSymlinkAndWrongMode(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned temporary directory fixture")
	}
	for _, kind := range []string{"symlink", "mode"} {
		t.Run(kind, func(t *testing.T) {
			v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
			if err != nil {
				t.Fatal(err)
			}
			if err = v.Prepare(); err != nil {
				t.Fatal(err)
			}
			if err = os.Remove(v.Published()); err != nil {
				t.Fatal(err)
			}
			if kind == "symlink" {
				if err = os.Symlink(v.Input(), v.Published()); err != nil {
					t.Fatal(err)
				}
			} else {
				if err = os.Mkdir(v.Published(), 0777); err != nil {
					t.Fatal(err)
				}
				if err = os.Chmod(v.Published(), 0777); err != nil {
					t.Fatal(err)
				}
			}
			if err = v.Prepare(); err == nil {
				t.Fatal("adopted untrusted view")
			}
			if err = v.Publish(); err == nil {
				t.Fatal("published over untrusted view")
			}
		})
	}
}

func TestPrepareRejectsSourceSubstitution(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned temporary directory fixture")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	if err = os.Remove(v.Input()); err != nil {
		t.Fatal(err)
	}
	if err = os.Symlink(t.TempDir(), v.Input()); err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err == nil {
		t.Fatal("adopted source symlink")
	}
	if err = v.Publish(); err == nil {
		t.Fatal("published source symlink")
	}
}

// A real independent flock contends with the boot path, without requiring
// mount privileges or dispatching any mount effects in this test.
func TestBootViewLockContention(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-owned fixture")
	}
	v, err := newView(filepath.Join(t.TempDir(), "shares"), testUUID)
	if err != nil {
		t.Fatal(err)
	}
	if err = v.Prepare(); err != nil {
		t.Fatal(err)
	}
	held, err := unix.Open(v.root, unix.O_RDONLY|unix.O_DIRECTORY|unix.O_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer unix.Close(held)
	if err = unix.Flock(held, unix.LOCK_EX|unix.LOCK_NB); err != nil {
		t.Fatal(err)
	}
	if _, err = v.open(false); !errors.Is(err, unix.EWOULDBLOCK) {
		t.Fatal("ordinary observation did not defer", err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 75*time.Millisecond)
	defer cancel()
	called := false
	if _, err = v.openWithBootWait(false, ctx, func() error { called = true; return nil }); !errors.Is(err, context.DeadlineExceeded) || called {
		t.Fatal("timed out boot acquired authority", err, called)
	}
	done := make(chan error, 1)
	go func() {
		time.Sleep(100 * time.Millisecond)
		done <- unix.Flock(held, unix.LOCK_UN)
	}()
	denied := errors.New("lineage changed during wait")
	// The callback runs under the acquired lock; a refusal must close it
	// and return before opening or touching a generation.
	if _, err = v.openWithBootWait(false, context.Background(), func() error { called = true; return denied }); !errors.Is(err, denied) || !called {
		t.Fatal("boot failed to reauthorize after contention", err, called)
	}
	if err = <-done; err != nil {
		t.Fatal(err)
	}
	d, err := v.open(false)
	if err != nil {
		t.Fatal("lock leaked after refusal", err)
	}
	d.close()
}
