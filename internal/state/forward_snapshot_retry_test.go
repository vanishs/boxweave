package state

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func TestForwardSnapshotRetryWriterProcess(t *testing.T) {
	path := os.Getenv("BOXWEAVE_FORWARD_SNAPSHOT_RETRY_WRITER")
	if path == "" {
		return
	}
	s, e := Open(path)
	if e != nil {
		t.Fatal(e)
	}
	defer s.Close()
	if _, e = s.db.Exec("PRAGMA wal_autocheckpoint=0"); e != nil {
		t.Fatal(e)
	}
	fmt.Println("READY")
	scan := bufio.NewScanner(os.Stdin)
	n := 1
	for scan.Scan() {
		switch scan.Text() {
		case "spin":
			go func() {
				for {
					n++
					if _, err := s.db.Exec("INSERT INTO oauth_attempts(at,kind) VALUES(?,?)", n, "forward-retry-spin"); err != nil {
						return
					}
					time.Sleep(time.Millisecond)
				}
			}()
			fmt.Println("SPINNING")
		case "hold":
			tx, err := s.db.Begin()
			if err != nil {
				t.Fatal(err)
			}
			if _, err = tx.Exec("INSERT INTO oauth_attempts(at,kind) VALUES(99,'forward-retry-hold')"); err != nil {
				t.Fatal(err)
			}
			fmt.Println("HELD")
			if !scan.Scan() || scan.Text() != "commit" {
				t.Fatal("fixture protocol")
			}
			if err = tx.Commit(); err != nil {
				t.Fatal(err)
			}
			fmt.Println("COMMITTED")
		case "exit":
			return
		default:
			t.Fatal("fixture protocol")
		}
	}
}

func startForwardSnapshotRetryWriter(t *testing.T, path string) (*exec.Cmd, *os.File, *bufio.Scanner) {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=^TestForwardSnapshotRetryWriterProcess$")
	cmd.Env = append(os.Environ(), "BOXWEAVE_FORWARD_SNAPSHOT_RETRY_WRITER="+path)
	r, w, e := os.Pipe()
	if e != nil {
		t.Fatal(e)
	}
	cmd.Stdin = r
	output, e := cmd.StdoutPipe()
	if e != nil {
		t.Fatal(e)
	}
	cmd.Stderr = os.Stderr
	if e = cmd.Start(); e != nil {
		t.Fatal(e)
	}
	r.Close()
	t.Cleanup(func() {
		w.Close()
		if cmd.ProcessState == nil {
			_ = cmd.Process.Kill()
			_ = cmd.Wait()
		}
	})
	scan := bufio.NewScanner(output)
	if !scan.Scan() || scan.Text() != "READY" {
		t.Fatal("writer not ready", scan.Text(), scan.Err())
	}
	return cmd, w, scan
}

func TestForwardSchemaSnapshotRetriesTransientBusyWriter(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	cmd, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "spin"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "SPINNING" {
		t.Fatal("writer not spinning", scan.Text(), scan.Err())
	}
	deadline := time.Now().Add(2 * time.Second)
	attempts := 0
	for time.Now().Before(deadline) {
		attempts++
		snap, e := OpenForwardSchemaSnapshot(context.Background(), path, SchemaVersion)
		if e != nil {
			t.Fatal("transient writer refused after bounded retry", attempts, e)
		}
		if e = snap.Close(); e != nil {
			t.Fatal(e)
		}
	}
	fmt.Fprintln(in, "exit")
	_ = cmd.Wait()
	if attempts == 0 {
		t.Fatal("no capture attempts")
	}
}

func TestForwardSchemaSnapshotRetriesUntilHeldWriterCommits(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	cmd, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	if s, e := OpenDiagnosticSnapshot(context.Background(), path); !errors.Is(e, ErrDiagnosticBusy) {
		if s != nil {
			s.Close()
		}
		t.Fatal("doctor capture must still refuse a held writer immediately", e)
	}
	go func() {
		time.Sleep(150 * time.Millisecond)
		fmt.Fprintln(in, "commit")
	}()
	snap, e := OpenForwardSchemaSnapshot(context.Background(), path, SchemaVersion)
	if e != nil {
		t.Fatal("forward capture did not wait for the held writer", e)
	}
	if e = snap.Close(); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
	_ = cmd.Wait()
}

func TestForwardSchemaSnapshotPersistentBusyStillFailsClosed(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	cmd, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	start := time.Now()
	snap, e := OpenForwardSchemaSnapshot(context.Background(), path, SchemaVersion)
	elapsed := time.Since(start)
	if snap != nil {
		snap.Close()
	}
	if !errors.Is(e, ErrDiagnosticBusy) {
		t.Fatal("persistent writer must remain unverified", e)
	}
	if elapsed < diagnosticLockBudget {
		t.Fatal("persistent busy returned before the retry budget", elapsed)
	}
	fmt.Fprintln(in, "commit")
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
	_ = cmd.Wait()
}

func TestForwardSchemaSnapshotBusyRetryHonorsContext(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	_, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	if s, e := OpenDiagnosticSnapshot(context.Background(), path); !errors.Is(e, ErrDiagnosticBusy) {
		if s != nil {
			s.Close()
		}
		t.Fatal("held writer must be busy before the cancelled retry", e)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 400*time.Millisecond)
	defer cancel()
	start := time.Now()
	snap, e := OpenForwardSchemaSnapshot(ctx, path, SchemaVersion)
	elapsed := time.Since(start)
	if snap != nil {
		snap.Close()
	}
	if !errors.Is(e, ErrDiagnosticBusy) {
		t.Fatal("cancelled busy capture must stay unverified", e)
	}
	if elapsed >= diagnosticLockBudget {
		t.Fatal("cancelled retry waited for the full budget", elapsed)
	}
	fmt.Fprintln(in, "commit")
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
}

func TestRetryBusySnapshotKeepsBusyWhenCancelledAttemptHitsCaptureLimit(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	attempts := 0
	snap, err := retryBusySnapshot(ctx, func() (*DiagnosticSnapshot, error) {
		attempts++
		if attempts == 1 {
			return nil, ErrDiagnosticBusy
		}
		cancel()
		return nil, ErrDiagnosticBound
	})
	if snap != nil {
		snap.Close()
		t.Fatal("cancelled busy retry returned a snapshot")
	}
	if !errors.Is(err, ErrDiagnosticBusy) {
		t.Fatal("cancelled busy retry must keep the busy refusal", err)
	}
	if attempts < 2 {
		t.Fatal("retry did not reach the cancelled capture attempt", attempts)
	}
}

func TestRetryBusySnapshotKeepsCaptureLimitWithoutPriorBusy(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	snap, err := retryBusySnapshot(ctx, func() (*DiagnosticSnapshot, error) {
		return nil, ErrDiagnosticBound
	})
	if snap != nil {
		snap.Close()
		t.Fatal("cancelled first capture returned a snapshot")
	}
	if !errors.Is(err, ErrDiagnosticBound) {
		t.Fatal("cancelled first capture must keep the capture-limit refusal", err)
	}
}

func TestMaintenanceSnapshotRetriesUntilHeldWriterCommits(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	cmd, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	if s, e := OpenDiagnosticSnapshot(context.Background(), path); !errors.Is(e, ErrDiagnosticBusy) {
		if s != nil {
			s.Close()
		}
		t.Fatal("doctor capture must still refuse a held writer immediately", e)
	}
	go func() {
		time.Sleep(150 * time.Millisecond)
		fmt.Fprintln(in, "commit")
	}()
	snap, e := OpenMaintenanceSnapshot(context.Background(), path)
	if e != nil {
		t.Fatal("maintenance capture did not wait for the held writer", e)
	}
	if e = snap.Close(); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
	_ = cmd.Wait()
}

func TestMaintenanceSnapshotPersistentBusyStillFailsClosed(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	cmd, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	start := time.Now()
	snap, e := OpenMaintenanceSnapshot(context.Background(), path)
	elapsed := time.Since(start)
	if snap != nil {
		snap.Close()
	}
	if !errors.Is(e, ErrDiagnosticBusy) {
		t.Fatal("persistent writer must remain unverified", e)
	}
	if elapsed < diagnosticLockBudget {
		t.Fatal("persistent busy returned before the retry budget", elapsed)
	}
	fmt.Fprintln(in, "commit")
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
	_ = cmd.Wait()
}

func TestMaintenanceSnapshotBusyRetryHonorsContext(t *testing.T) {
	dir := t.TempDir()
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, "ledger.sqlite")
	_, in, scan := startForwardSnapshotRetryWriter(t, path)
	if _, e := fmt.Fprintln(in, "hold"); e != nil {
		t.Fatal(e)
	}
	if !scan.Scan() || scan.Text() != "HELD" {
		t.Fatal("writer not held", scan.Text(), scan.Err())
	}
	if s, e := OpenDiagnosticSnapshot(context.Background(), path); !errors.Is(e, ErrDiagnosticBusy) {
		if s != nil {
			s.Close()
		}
		t.Fatal("held writer must be busy before the cancelled retry", e)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 400*time.Millisecond)
	defer cancel()
	start := time.Now()
	snap, e := OpenMaintenanceSnapshot(ctx, path)
	elapsed := time.Since(start)
	if snap != nil {
		snap.Close()
	}
	if !errors.Is(e, ErrDiagnosticBusy) {
		t.Fatal("cancelled busy capture must stay unverified", e)
	}
	if elapsed >= diagnosticLockBudget {
		t.Fatal("cancelled retry waited for the full budget", elapsed)
	}
	fmt.Fprintln(in, "commit")
	if !scan.Scan() || scan.Text() != "COMMITTED" {
		t.Fatal("writer did not commit", scan.Text(), scan.Err())
	}
	fmt.Fprintln(in, "exit")
}
