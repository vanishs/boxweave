package state

import (
	"context"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestForwardSchemaMigrationExistingWriterPreservesInodeAndResumes(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	s, err := historicalSchema8Fixture(t, path, true)
	if err != nil {
		t.Fatal(err)
	}
	var sealed string
	if err := labelTx(t, s, func(tx *sql.Tx) error { var err error; sealed, err = boxLabelMigrationDigestTx(ctx, tx, 8); return err }); err != nil {
		t.Fatal(err)
	}
	if err := s.Close(); err != nil {
		t.Fatal(err)
	}
	before, err := os.Lstat(path)
	if err != nil {
		t.Fatal(err)
	}
	route, err := ForwardSchemaRoute(8, 9)
	if err != nil {
		t.Fatal(err)
	}
	step := route[0]
	apply := func(p string, digest string) error {
		return applyForwardSchemaMigrationExisting(ctx, p, os.Geteuid(), step, digest)
	}
	if err := apply(filepath.Join(dir, "missing.sqlite"), sealed); err == nil {
		t.Fatal("missing ledger accepted")
	}
	if _, err := os.Lstat(filepath.Join(dir, "missing.sqlite")); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("missing ledger was created", err)
	}
	if err := apply(path, strings.Repeat("a", 64)); !errors.Is(err, ErrConflict) {
		t.Fatal("wrong source witness accepted", err)
	}
	if err := os.Symlink(path, path+"-wal"); err != nil {
		t.Fatal(err)
	}
	if err := apply(path, sealed); !errors.Is(err, ErrDiagnosticUnsafe) {
		t.Fatal("unsafe sidecar accepted", err)
	}
	if err := os.Remove(path + "-wal"); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2; i++ {
		if err := apply(path, sealed); err != nil {
			t.Fatal(i, err)
		}
		snap, err := OpenForwardSchemaSnapshot(ctx, path, 9)
		if err != nil {
			t.Fatal(err)
		}
		got, e := snap.ForwardMigrationDigest(ctx, step, 9)
		ce := snap.Close()
		if e != nil || ce != nil || got != sealed {
			t.Fatal("committed target witness changed", e, ce)
		}
		after, err := os.Lstat(path)
		if err != nil || !os.SameFile(before, after) || before.Mode() != after.Mode() {
			t.Fatal("ledger identity changed", err)
		}
	}
}
