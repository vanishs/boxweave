package install

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func TestForwardLayoutFileRoots(t *testing.T) {
	for _, pair := range [][2]int{{1, 1}, {1, 2}, {2, 1}, {2, 2}} {
		roots, err := forwardLayoutFileRoots(pair[0], pair[1], 1001)
		if err != nil {
			t.Fatal(err)
		}
		state := map[int]string{1: hostlayout.V1StateDir, 2: hostlayout.V2StateDir}
		scoped := map[int]string{1: hostlayout.V1ScopedDir, 2: hostlayout.V2ScopedDir}
		if roots[0] != (forwardFileRoot{path: state[pair[0]], witnessPath: state[pair[1]], uid: 1001, state: true}) ||
			roots[1] != (forwardFileRoot{path: scoped[pair[0]], witnessPath: scoped[pair[1]]}) {
			t.Fatalf("unexpected roots for %v: %+v", pair, roots)
		}
	}
	for _, pair := range [][2]int{{0, 1}, {1, 0}, {2, 3}} {
		if _, err := forwardLayoutFileRoots(pair[0], pair[1], 1001); err == nil {
			t.Fatalf("unknown route accepted: %v", pair)
		}
	}
}

func TestForwardLayoutWitnessKeepsOriginalLabelAndIdentity(t *testing.T) {
	dir := t.TempDir()
	old, next := filepath.Join(dir, "old"), filepath.Join(dir, "new")
	if err := os.Mkdir(old, 0700); err != nil {
		t.Fatal(err)
	}
	for name, contents := range map[string]string{"ledger.sqlite": "sqlite-placeholder", "stage": "sealed", "install-manifest.json": "source"} {
		if err := os.WriteFile(filepath.Join(old, name), []byte(contents), 0600); err != nil {
			t.Fatal(err)
		}
	}
	ctx := context.Background()
	root := forwardFileRoot{path: old, witnessPath: old, uid: uint32(os.Getuid()), state: true}
	seal, err := forwardFilesAt(ctx, []forwardFileRoot{root})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(old, next); err != nil {
		t.Fatal(err)
	}
	root.path = next
	if err := os.WriteFile(filepath.Join(next, "install-manifest.json"), []byte("target"), 0600); err != nil {
		t.Fatal(err)
	}
	got, err := forwardFilesAt(ctx, []forwardFileRoot{root})
	if err != nil || got != seal {
		t.Fatalf("original witness changed: %s %v", got, err)
	}
	root.witnessPath = next
	got, err = forwardFilesAt(ctx, []forwardFileRoot{root})
	if err != nil || got == seal {
		t.Fatalf("path-sensitive legacy witness lost: %s %v", got, err)
	}
	root.witnessPath = old
	if err := os.WriteFile(filepath.Join(next, "stage"), []byte("changed"), 0600); err != nil {
		t.Fatal(err)
	}
	got, err = forwardFilesAt(ctx, []forwardFileRoot{root})
	if err != nil || got == seal {
		t.Fatalf("changed stage accepted: %s %v", got, err)
	}
	if err := os.WriteFile(filepath.Join(next, "stage"), []byte("sealed"), 0600); err != nil {
		t.Fatal(err)
	}
	// A second file with identical contents is not the original inode.
	replacement := filepath.Join(next, "replacement")
	if err := os.WriteFile(replacement, []byte("sealed"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(replacement, filepath.Join(next, "stage")); err != nil {
		t.Fatal(err)
	}
	got, err = forwardFilesAt(ctx, []forwardFileRoot{root})
	if err != nil || got == seal {
		t.Fatalf("replacement inode accepted: %s %v", got, err)
	}
}
