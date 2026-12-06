package control

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"sync"
	"testing"
)

func TestPremergeRunningExecutableDigestCache(t *testing.T) {
	var c executableDigestCache
	if got := c.read(func() (*os.File, error) { return nil, errors.New("fixture unavailable") }); got != "" {
		t.Fatal(got)
	}
	dir := t.TempDir()
	path := filepath.Join(dir, "binary")
	data := []byte("running source")
	if e := os.WriteFile(path, data, 0700); e != nil {
		t.Fatal(e)
	}
	// A pinned fd still identifies the old file after atomic path replacement.
	f, e := os.Open(path)
	if e != nil {
		t.Fatal(e)
	}
	defer f.Close()
	replacement := filepath.Join(dir, "new")
	if e = os.WriteFile(replacement, []byte("replacement source"), 0700); e != nil {
		t.Fatal(e)
	}
	if e = os.Rename(replacement, path); e != nil {
		t.Fatal(e)
	}
	want := sha256.Sum256(data)
	expected := hex.EncodeToString(want[:])
	calls := 0
	open := func() (*os.File, error) { calls++; return f, nil }
	var wg sync.WaitGroup
	for i := 0; i < 8; i++ {
		wg.Go(func() {
			if got := c.read(open); got != expected {
				t.Error(got, expected)
			}
		})
	}
	wg.Wait()
	if calls != 1 {
		t.Fatal("rehash count", calls)
	}
	if got := binaryDigest(); len(got) != 64 || binaryDigest() != got {
		t.Fatal("running identity unavailable")
	}
}
