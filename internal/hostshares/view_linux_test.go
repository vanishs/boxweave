package hostshares

import (
	"errors"
	"os"
	"path/filepath"
	"testing"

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
