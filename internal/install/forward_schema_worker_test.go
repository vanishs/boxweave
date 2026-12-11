package install

import (
	"context"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	"golang.org/x/sys/unix"
)

// Real kernel lock lifetime across an exec, using only a temporary fixture
// inode. No installation, root journal, or existing service is changed.
func TestForwardSchemaWorkerInheritedLocks(t *testing.T) {
	if os.Getenv("BW_TEST_INHERITED_GATE") == "1" {
		inherited := os.NewFile(3, "inherited")
		other, err := os.Open(os.Getenv("BW_TEST_GATE_PATH"))
		if err != nil {
			t.Fatal(err)
		}
		defer other.Close()
		defer inherited.Close()
		if err := verifyInheritedForwardSchemaGate(inherited, other); err != nil {
			t.Fatal(err)
		}
		if _, err := os.Stdout.Write([]byte("ready\n")); err != nil {
			t.Fatal(err)
		}
		var b [1]byte
		if _, err := os.Stdin.Read(b[:]); err != nil {
			t.Fatal(err)
		}
		return
	}
	path := filepath.Join(t.TempDir(), "gate")
	gate, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		t.Fatal(err)
	}
	defer gate.Close()
	other, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer other.Close()
	if err := verifyInheritedForwardSchemaGate(gate, other); err == nil {
		t.Fatal("unlocked gate accepted")
	}
	// The failed probe may have briefly acquired a shared lock on its
	// independent descriptor. Production always closes that descriptor.
	if err := other.Close(); err != nil {
		t.Fatal(err)
	}
	other, err = os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer other.Close()
	if err := unix.Flock(int(gate.Fd()), unix.LOCK_EX|unix.LOCK_NB); err != nil {
		t.Fatal(err)
	}
	if err := forwardRequestLock(gate, true); err != nil {
		t.Fatal(err)
	}
	if err := verifyInheritedForwardSchemaGate(gate, other); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command(os.Args[0], "-test.run=^TestForwardSchemaWorkerInheritedLocks$")
	cmd.Env = append(os.Environ(), "BW_TEST_INHERITED_GATE=1", "BW_TEST_GATE_PATH="+path)
	cmd.ExtraFiles = []*os.File{gate}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	stdin, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	cmd.Stderr = os.Stderr
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = cmd.Process.Kill(); _ = cmd.Wait() }()
	ready := make(chan error, 1)
	go func() {
		var b [6]byte
		_, err := io.ReadFull(stdout, b[:])
		if err == nil && string(b[:]) != "ready\n" {
			err = errors.New("worker did not acknowledge locks")
		}
		ready <- err
	}()
	select {
	case err := <-ready:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("child readiness timeout")
	}
	if err := gate.Close(); err != nil {
		t.Fatal(err)
	}
	if err := unix.Flock(int(other.Fd()), unix.LOCK_SH|unix.LOCK_NB); !errors.Is(err, unix.EWOULDBLOCK) {
		t.Fatal("lifetime lock released before worker exit", err)
	}
	if err := forwardRequestLock(other, false); !errors.Is(err, unix.EAGAIN) && !errors.Is(err, unix.EACCES) {
		t.Fatal("request lock released before worker exit", err)
	}
	if _, err := stdin.Write([]byte{1}); err != nil {
		t.Fatal(err)
	}
	stdin.Close()
	if err := cmd.Wait(); err != nil {
		t.Fatal(err)
	}
	if err := unix.Flock(int(other.Fd()), unix.LOCK_SH|unix.LOCK_NB); err != nil {
		t.Fatal("lifetime lock leaked", err)
	}
	if err := forwardRequestLock(other, false); err != nil {
		t.Fatal("request lock leaked", err)
	}
}

// Exercise actual kernel exec across a service UID change. The fixture
// never opens an installed gate, receipt, candidate or database.
func TestForwardSchemaWorkerStagedExecutablePermissions(t *testing.T) {
	if os.Getenv("BW_TEST_SCHEMA_WORKER_UID") == "1" {
		if os.Geteuid() != 65534 || os.Getegid() != 65534 {
			t.Fatal("wrong child identity")
		}
		return
	}
	if os.Geteuid() != 0 {
		t.Skip("root-owned disposable exec fixture")
	}
	dir, err := os.MkdirTemp("/tmp", "bw-schema-exec-test-")
	if err != nil {
		t.Fatal(err)
	}
	defer os.RemoveAll(dir)
	if err := os.Chmod(dir, 0755); err != nil {
		t.Fatal(err)
	}
	private := filepath.Join(dir, "private")
	if err := os.Mkdir(private, 0700); err != nil {
		t.Fatal(err)
	}
	copyBinary := func(path string, mode os.FileMode) {
		t.Helper()
		src, err := os.Open("/proc/self/exe")
		if err != nil {
			t.Fatal(err)
		}
		defer src.Close()
		dst, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := io.Copy(dst, src); err != nil {
			dst.Close()
			t.Fatal(err)
		}
		if err := dst.Close(); err != nil {
			t.Fatal(err)
		}
		if err := os.Chmod(path, mode); err != nil {
			t.Fatal(err)
		}
	}
	old := filepath.Join(private, "coordinator")
	staged := filepath.Join(dir, "staged")
	copyBinary(old, 0500)
	copyBinary(staged, 0555)
	null, err := os.Open(os.DevNull)
	if err != nil {
		t.Fatal(err)
	}
	defer null.Close()
	command := func(path string) *exec.Cmd {
		cmd := forwardSchemaWorkerCommand(context.Background(), 65534, 65534, null, null)
		if cmd.Path != forwardCandidatePath || len(cmd.Args) != 2 || cmd.Args[1] != "forward-schema-worker" {
			t.Fatal("worker does not select protected staged candidate")
		}
		// Substitute only a test-owned executable; the production path is fixed.
		cmd.Path = path
		cmd.Args = []string{path, "-test.run=^TestForwardSchemaWorkerStagedExecutablePermissions$"}
		cmd.Env = append(cmd.Env, "BW_TEST_SCHEMA_WORKER_UID=1")
		return cmd
	}
	if err := command(old).Run(); err == nil || !errors.Is(err, os.ErrPermission) {
		t.Fatal("root-only coordinator unexpectedly executable by service", err)
	}
	if out, err := command(staged).CombinedOutput(); err != nil {
		t.Fatalf("staged worker service exec failed: %v %s", err, out)
	}
}
