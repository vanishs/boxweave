package hostlayout

import (
	"errors"
	"net"
	"os"
	"path/filepath"
	"testing"

	"github.com/vanishs/boxweave/internal/endpoint"
	"golang.org/x/sys/unix"
)

const testEndpointID = "0123456789abcdef0123456789abcdef"

func endpointFixture(t *testing.T) (string, EndpointOwner, string) {
	t.Helper()
	root, err := os.MkdirTemp("", "bw-p3-")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(root) })
	if err = os.Chmod(root, 0755); err != nil {
		t.Fatal(err)
	}
	owner := EndpointOwner{uint32(os.Geteuid()), uint32(os.Getegid())}
	if os.Geteuid() == 0 {
		owner = EndpointOwner{1001, 990}
	}
	if !owner.Valid() {
		t.Skip("needs nonroot service identity")
	}
	dir := filepath.Join(root, "endpoints")
	if err = os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	if err = os.Chown(dir, int(owner.UID), int(owner.GID)); err != nil {
		t.Fatal(err)
	}
	return root, owner, filepath.Join(dir, testEndpointID+".sock")
}
func TestManagedEndpointNamespaceAndCollision(t *testing.T) {
	root, owner, p := endpointFixture(t)
	inspect := func() (EndpointObservation, error) {
		return inspectEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID)
	}
	first, e := inspect()
	if e != nil || first.RequireAbsent() != nil {
		t.Fatal(first, e)
	}
	if err := os.WriteFile(p, []byte("sentinel"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, e = inspect(); !errors.Is(e, ErrEndpointSocket) {
		t.Fatal("regular file accepted", e)
	}
	if v, e := os.ReadFile(p); e != nil || string(v) != "sentinel" {
		t.Fatal("regular file modified", e)
	}
	if err := os.Remove(p); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink("/does-not-exist", p); err != nil {
		t.Fatal(err)
	}
	if _, e = inspect(); e == nil {
		t.Fatal("dangling symlink treated absent")
	}
	if v, e := os.Readlink(p); e != nil || v != "/does-not-exist" {
		t.Fatal(v, e)
	}
	if err := os.Remove(p); err != nil {
		t.Fatal(err)
	}
	l, e := net.ListenUnix("unix", &net.UnixAddr{Name: p, Net: "unix"})
	if e != nil {
		t.Fatal(e)
	}
	defer l.Close()
	l.SetUnlinkOnClose(false)
	if e = os.Chmod(p, 0660); e != nil {
		t.Fatal(e)
	}
	if e = os.Chown(p, int(owner.UID), int(owner.GID)); e != nil {
		t.Fatal(e)
	}
	live, e := inspect()
	if e != nil || !live.Present || live.Socket.Inode == 0 || !first.SameDirectory(live) || !errors.Is(live.RequireAbsent(), ErrEndpointOccupied) {
		t.Fatal(live, e)
	}
	if e = l.Close(); e != nil {
		t.Fatal(e)
	}
	stale, e := inspect()
	if e != nil || stale != live || stale.RequireAbsent() == nil {
		t.Fatal("stale adopted", stale, e)
	}
	if e = os.Chmod(p, 0666); e != nil {
		t.Fatal(e)
	}
	if _, e = inspect(); !errors.Is(e, ErrEndpointSocket) {
		t.Fatal("wrong mode accepted", e)
	}
	if e = os.Remove(p); e != nil {
		t.Fatal(e)
	}
	absent, e := inspect()
	if e != nil || absent.RequireAbsent() != nil {
		t.Fatal(absent, e)
	}
}
func TestManagedEndpointNamespaceRefusesDirectoryDrift(t *testing.T) {
	root, owner, p := endpointFixture(t)
	dir := filepath.Dir(p)
	inspect := func() error { _, e := inspectEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID); return e }
	if e := inspect(); e != nil {
		t.Fatal(e)
	}
	if e := os.Chmod(dir, 0770); e != nil {
		t.Fatal(e)
	}
	if e := inspect(); e == nil {
		t.Fatal("group-writable directory accepted")
	}
	if e := os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	if e := os.Rename(dir, dir+".old"); e != nil {
		t.Fatal(e)
	}
	if e := os.Symlink(dir+".old", dir); e != nil {
		t.Fatal(e)
	}
	if e := inspect(); e == nil {
		t.Fatal("symlink directory accepted")
	}
	if e := os.Remove(dir); e != nil {
		t.Fatal(e)
	}
	if e := os.Rename(dir+".old", dir); e != nil {
		t.Fatal(e)
	}
	if e := os.Chmod(root, 0777); e != nil {
		t.Fatal(e)
	}
	if e := inspect(); e == nil {
		t.Fatal("untrusted parent accepted")
	}
	if e := os.Chmod(root, 0755); e != nil {
		t.Fatal(e)
	}
	if _, e := inspectEndpointAt(root, uint32(os.Geteuid()), owner, "../outside"); e == nil {
		t.Fatal("invalid ID accepted")
	}
}
func TestManagedEndpointNamespaceRejectsBindMount(t *testing.T) {
	root, owner, p := endpointFixture(t)
	dir := filepath.Dir(p)
	if e := unix.Mount(dir, dir, "", unix.MS_BIND, ""); e != nil {
		t.Skipf("private test bind unavailable: %v", e)
	}
	defer unix.Unmount(dir, 0)
	if _, e := inspectEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID); e == nil {
		t.Fatal("bind mount accepted")
	}
}
func TestEndpointNamespaceMatchesModel(t *testing.T) {
	if filepath.Dir(endpoint.HostSocketDir) != V2Root {
		t.Fatal(endpoint.HostSocketDir)
	}
}
