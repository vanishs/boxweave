package hostlayout

import (
	"errors"
	"net"
	"os"
	"path/filepath"
	"strings"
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

func TestEndpointCleanupExactStaleOnly(t *testing.T) {
	root, owner, path := endpointFixture(t)
	observe := func() EndpointObservation {
		t.Helper()
		o, e := inspectEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID)
		if e != nil {
			t.Fatal(e)
		}
		return o
	}
	makeSocket := func() *net.UnixListener {
		t.Helper()
		l, e := net.ListenUnix("unix", &net.UnixAddr{Name: path, Net: "unix"})
		if e != nil {
			t.Fatal(e)
		}
		l.SetUnlinkOnClose(false)
		if e = os.Chmod(path, 0660); e != nil {
			l.Close()
			t.Fatal(e)
		}
		if e = os.Chown(path, int(owner.UID), int(owner.GID)); e != nil {
			l.Close()
			t.Fatal(e)
		}
		return l
	}
	remove := func(o EndpointObservation) (EndpointObservation, error) {
		return removeStaleEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID, o)
	}
	l := makeSocket()
	defer l.Close()
	original := observe()
	if _, e := remove(original); !errors.Is(e, ErrEndpointLive) {
		t.Fatal("live socket removed", e)
	}
	if observe().Socket != original.Socket {
		t.Fatal("live identity changed")
	}
	if e := l.Close(); e != nil {
		t.Fatal(e)
	}
	// A different inode, or different ctime even if the inode is reused,
	// cannot be authorized by the first observation.
	if e := os.Remove(path); e != nil {
		t.Fatal(e)
	}
	replacement := makeSocket()
	if e := replacement.Close(); e != nil {
		t.Fatal(e)
	}
	current := observe()
	if current.Socket == original.Socket {
		t.Fatal("fixture failed to change identity")
	}
	if _, e := remove(original); !errors.Is(e, ErrEndpointSocket) {
		t.Fatal("replacement accepted", e)
	}
	if observe().Socket != current.Socket {
		t.Fatal("replacement modified")
	}
	after, e := remove(current)
	if e != nil || after.Present || !current.SameDirectory(after) {
		t.Fatal(after, e)
	}
	if _, e = os.Lstat(path); !errors.Is(e, os.ErrNotExist) {
		t.Fatal("stale socket remains", e)
	}
	if replay, e := remove(current); e != nil || replay.Present {
		t.Fatal("already absent postcondition", replay, e)
	}
	if e = os.WriteFile(path, []byte("foreign"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = remove(current); e == nil {
		t.Fatal("regular file removed")
	}
	if data, e := os.ReadFile(path); e != nil || string(data) != "foreign" {
		t.Fatal(data, e)
	}
}

func TestEndpointSameSocketRequiresMatchingHandle(t *testing.T) {
	original := EndpointIdentity{Device: 1, Inode: 2, ChangeSec: 3, ChangeNSec: 4, Handle: "aa"}
	same := original
	if !original.SameSocket(same) {
		t.Fatal("identical handle observations differed")
	}
	replaced := original
	replaced.Handle = "bb"
	if original.SameSocket(replaced) {
		t.Fatal("reused inode and ctime matched a different handle")
	}
	legacy := original
	legacy.Handle = ""
	if !legacy.SameSocket(original) {
		t.Fatal("legacy handle-less observation refused non-destructive compare")
	}
}

func TestEndpointCleanupRefusesHandlelessOriginal(t *testing.T) {
	root, owner, path := endpointFixture(t)
	observe := func() EndpointObservation {
		t.Helper()
		o, e := inspectEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID)
		if e != nil {
			t.Fatal(e)
		}
		return o
	}
	l, e := net.ListenUnix("unix", &net.UnixAddr{Name: path, Net: "unix"})
	if e != nil {
		t.Fatal(e)
	}
	l.SetUnlinkOnClose(false)
	if e = os.Chmod(path, 0660); e != nil {
		l.Close()
		t.Fatal(e)
	}
	if e = os.Chown(path, int(owner.UID), int(owner.GID)); e != nil {
		l.Close()
		t.Fatal(e)
	}
	original := observe()
	if original.Socket.Handle == "" {
		t.Fatal("observation omitted the socket handle")
	}
	if e = l.Close(); e != nil {
		t.Fatal(e)
	}
	legacy := original
	legacy.Socket.Handle = ""
	if _, e = removeStaleEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID, legacy); !errors.Is(e, ErrEndpointSocket) {
		t.Fatal("handle-less original authorized cleanup", e)
	}
	if observe().Socket != original.Socket {
		t.Fatal("handle-less cleanup modified the socket")
	}
	after, e := removeStaleEndpointAt(root, uint32(os.Geteuid()), owner, testEndpointID, original)
	if e != nil || after.Present || !original.SameDirectory(after) {
		t.Fatal(after, e)
	}
}

func TestEndpointMountOnlyCanonicalSelfBind(t *testing.T) {
	raw := "10 1 0:38 /fixture/rootfs / ro - btrfs /dev/sda rw\n11 10 0:38 /fixture/rootfs/var/lib/boxweave/endpoints /var/lib/boxweave/endpoints rw - btrfs /dev/sda rw\n"
	if !endpointSelfBindMatches(raw, 10, 11, endpoint.HostSocketDir) {
		t.Fatal("exact self bind refused")
	}
	for _, bad := range []string{
		strings.Replace(raw, "/fixture/rootfs/var/lib/boxweave/endpoints", "/fixture/rootfs/var/lib/boxweave/state", 1),
		strings.Replace(raw, "11 10 0:38", "11 10 0:39", 1),
		strings.Replace(raw, "endpoints rw -", "endpoints ro -", 1),
		raw + raw,
	} {
		if endpointSelfBindMatches(bad, 10, 11, endpoint.HostSocketDir) {
			t.Fatal("invalid self bind accepted", bad)
		}
	}
}
