package hostlayout

import (
	"os"
	"path/filepath"
	"testing"
)

func rootFixture(t *testing.T) string {
	t.Helper()
	if os.Geteuid() != 0 {
		t.Skip("root-only filesystem authority fixture")
	}
	return t.TempDir()
}

func TestPrepareTrustedDirectory(t *testing.T) {
	root := filepath.Join(rootFixture(t), "boxweave")
	if present, err := inspectRoot(root, RootMode); err != nil || present {
		t.Fatalf("absent: %v %v", present, err)
	}
	if err := ensureRootDirectory(root, RootMode); err != nil {
		t.Fatal(err)
	}
	before, err := os.Stat(root)
	if err != nil {
		t.Fatal(err)
	}
	if err = ensureRootDirectory(root, RootMode); err != nil {
		t.Fatal(err)
	}
	after, err := os.Stat(root)
	if err != nil || !os.SameFile(before, after) {
		t.Fatal("root replaced")
	}
	for _, name := range []string{"maintenance", "upgrade"} {
		p := filepath.Join(root, name)
		if err = ensureRootDirectory(p, TraversalMode); err != nil {
			t.Fatal(err)
		}
		if present, err := inspectRoot(p, TraversalMode); err != nil || !present {
			t.Fatalf("%s: %v %v", name, present, err)
		}
	}
	for _, name := range []string{"state", "scoped", "shares", "delivery"} {
		if _, err = os.Lstat(filepath.Join(root, name)); !os.IsNotExist(err) {
			t.Fatalf("premature %s", name)
		}
	}
}

func TestRejectUntrustedLayoutDirectory(t *testing.T) {
	base := rootFixture(t)
	for _, name := range []string{"service-owned", "writable", "symlink", "file", "wrong-mode"} {
		t.Run(name, func(t *testing.T) {
			p := filepath.Join(base, name)
			switch name {
			case "symlink":
				if err := os.Symlink(base, p); err != nil {
					t.Fatal(err)
				}
			case "file":
				if err := os.WriteFile(p, []byte("retained"), 0600); err != nil {
					t.Fatal(err)
				}
			default:
				if err := os.Mkdir(p, 0755); err != nil {
					t.Fatal(err)
				}
				if name == "service-owned" {
					if err := os.Chown(p, 65534, 65534); err != nil {
						t.Fatal(err)
					}
				}
				if name == "writable" {
					if err := os.Chmod(p, 0777); err != nil {
						t.Fatal(err)
					}
				}
				if name == "wrong-mode" {
					if err := os.Chmod(p, 0700); err != nil {
						t.Fatal(err)
					}
				}
			}
			before, err := os.Lstat(p)
			if err != nil {
				t.Fatal(err)
			}
			if err = ensureRootDirectory(p, RootMode); err == nil {
				t.Fatal("adopted invalid directory")
			}
			after, err := os.Lstat(p)
			if err != nil || !os.SameFile(before, after) || before.Mode() != after.Mode() {
				t.Fatal("changed invalid entry")
			}
		})
	}
}

func TestStateLayoutIdentity(t *testing.T) {
	if StateLayout(V1StateDir) != LayoutV1 || StateLayout(V2StateDir) != LayoutV2 ||
		StateLayout(V2Root+"/unknown") != 0 || StateLayout(V2StateDir+"/") != 0 {
		t.Fatal("unexpected layout identity")
	}
}
