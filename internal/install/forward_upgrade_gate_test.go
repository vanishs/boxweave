package install

import (
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/unix"
)

func TestForwardAdmissionAndLifetimeLocksAreIndependent(t *testing.T) {
	path := filepath.Join(t.TempDir(), "gate")
	root, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	life, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer life.Close()
	if err = unix.Flock(int(life.Fd()), unix.LOCK_SH|unix.LOCK_NB); err != nil {
		t.Fatal(err)
	}
	request, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	if err = forwardRequestLock(request, false); err != nil {
		t.Fatal(err)
	}
	if forwardRequestLock(root, true) == nil {
		t.Fatal("active request was not fenced")
	}
	request.Close()
	if err = forwardRequestLock(root, true); err != nil {
		t.Fatal(err)
	}
	late, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer late.Close()
	if forwardRequestLock(late, false) == nil {
		t.Fatal("late request crossed exclusive drain")
	}
	if unix.Flock(int(root.Fd()), unix.LOCK_EX|unix.LOCK_NB) == nil {
		t.Fatal("live writer was not fenced")
	}
	life.Close()
	if err = unix.Flock(int(root.Fd()), unix.LOCK_EX|unix.LOCK_NB); err != nil {
		t.Fatal(err)
	}
}
