package native

import (
	"context"
	"errors"
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/pkg/sftp"
)

func localTreeEngine(t *testing.T) FileEngine {
	t.Helper()
	a, b := net.Pipe()
	srv, err := sftp.NewServer(a)
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan struct{})
	go func() { defer close(done); defer srv.Close(); _ = srv.Serve() }()
	t.Cleanup(func() { _ = a.Close(); _ = b.Close(); <-done })
	client, err := sftp.NewClientPipe(b, b)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = client.Close() })
	return FileEngine{open: func(context.Context, int64, time.Duration) (*sftp.Client, func(), *sftpReadBudget, func() error, error) {
		return client, func() {}, nil, func() error { return nil }, nil
	}}
}

func waitPath(t *testing.T, path string) {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		if _, err := os.Lstat(path); err == nil {
			return
		}
		time.Sleep(5 * time.Millisecond)
	}
	t.Fatalf("timed out waiting for %s", path)
}

func TestCopyFileTreeSourceMutationLeavesUnknownRemainder(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src")
	dst := filepath.Join(root, "dst")
	if err := os.Mkdir(src, 0700); err != nil {
		t.Fatal(err)
	}
	payload := make([]byte, 4<<20)
	for _, name := range []string{"a.bin", "b.bin", "c.bin"} {
		if err := os.WriteFile(filepath.Join(src, name), payload, 0600); err != nil {
			t.Fatal(err)
		}
	}
	engine := localTreeEngine(t)
	done := make(chan error, 1)
	go func() {
		_, err := CopyFileTree(context.Background(), engine, engine, src, dst, func() error { return nil })
		done <- err
	}()
	waitPath(t, dst)
	for _, name := range []string{"a.bin", "b.bin", "c.bin"} {
		_ = os.WriteFile(filepath.Join(src, name), []byte("changed"), 0600)
	}
	err := <-done
	if !errors.Is(err, ErrUnverified) {
		t.Fatalf("mutated source settled as verified: %v", err)
	}
	if _, statErr := os.Lstat(dst); statErr != nil {
		t.Fatal("partial destination disappeared")
	}
	_, retry := CopyFileTree(context.Background(), engine, engine, src, dst, func() error { return nil })
	if !errors.Is(retry, ErrGuestFileExists) {
		t.Fatalf("retry overwrote remainder: %v", retry)
	}
}

func TestCopyFileTreeInterruptAfterMkdirStaysUnverified(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "src")
	dst := filepath.Join(root, "dst")
	if err := os.Mkdir(src, 0700); err != nil {
		t.Fatal(err)
	}
	payload := make([]byte, 16<<20)
	if err := os.WriteFile(filepath.Join(src, "large.bin"), payload, 0600); err != nil {
		t.Fatal(err)
	}
	engine := localTreeEngine(t)
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() {
		_, err := CopyFileTree(ctx, engine, engine, src, dst, func() error { return nil })
		done <- err
	}()
	waitPath(t, dst)
	cancel()
	err := <-done
	if err == nil {
		info, statErr := os.Lstat(filepath.Join(dst, "large.bin"))
		if statErr == nil && info.Size() == int64(len(payload)) {
			t.Fatal("copy finished before interrupt could be observed")
		}
		t.Fatal("interrupted copy reported success")
	}
	if !errors.Is(err, ErrUnverified) && !errors.Is(err, context.Canceled) {
		t.Fatalf("interrupt class %v", err)
	}
	if _, statErr := os.Lstat(dst); statErr != nil {
		t.Fatal("interrupted copy removed destination")
	}
	_, retry := CopyFileTree(context.Background(), engine, engine, src, dst, func() error { return nil })
	if !errors.Is(retry, ErrGuestFileExists) {
		t.Fatalf("retry after interrupt: %v", retry)
	}
}
