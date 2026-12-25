package hostlayout

import (
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/vanishs/boxweave/internal/endpoint"
	"golang.org/x/sys/unix"
)

var ErrEndpointLive = errors.New("managed endpoint listener still live or unverified")

func endpointKernelAbsent(raw, path string) bool {
	lines := strings.Split(raw, "\n")
	if len(lines) == 0 || !strings.HasPrefix(strings.TrimSpace(lines[0]), "Num") {
		return false
	}
	for _, line := range lines[1:] {
		if strings.TrimSpace(line) == "" {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) < 7 {
			return false
		}
		if len(fields) > 7 && strings.Join(fields[7:], " ") == path {
			return false
		}
	}
	return true
}

func staleEndpoint(path string) error {
	f, e := os.Open("/proc/net/unix")
	if e != nil {
		return ErrEndpointLive
	}
	raw, e := io.ReadAll(io.LimitReader(f, (4<<20)+1))
	f.Close()
	if e != nil || len(raw) > 4<<20 || !endpointKernelAbsent(string(raw), path) {
		return ErrEndpointLive
	}
	fd, e := unix.Socket(unix.AF_UNIX, unix.SOCK_STREAM|unix.SOCK_CLOEXEC|unix.SOCK_NONBLOCK, 0)
	if e != nil {
		return ErrEndpointLive
	}
	defer unix.Close(fd)
	if e = unix.Connect(fd, &unix.SockaddrUnix{Name: path}); !errors.Is(e, unix.ECONNREFUSED) {
		return ErrEndpointLive
	}
	return nil
}

func removeStaleEndpointAt(root string, rootUID uint32, owner EndpointOwner, id string, original EndpointObservation) (EndpointObservation, error) {
	if !original.Present || original.Socket.Inode == 0 {
		return EndpointObservation{}, ErrEndpointSocket
	}
	l, e := endpoint.ManagedUnixListener(id)
	if e != nil {
		return EndpointObservation{}, ErrEndpointNamespace
	}
	name := filepath.Base(l.Path)
	path := filepath.Join(root, "endpoints", name)
	d, identity, e := openEndpointNamespaceAt(root, rootUID, owner)
	if e != nil {
		return EndpointObservation{}, e
	}
	defer unix.Close(d)
	if !original.SameDirectory(EndpointObservation{Directory: identity}) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	current, e := inspectEndpointAt(root, rootUID, owner, id)
	if e != nil || !original.SameDirectory(current) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	if !current.Present {
		return current, nil
	}
	if original.Socket.Handle == "" {
		return EndpointObservation{}, ErrEndpointSocket
	}
	if !current.Socket.SameSocket(original.Socket) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	// Pin the original leaf, reject symlink/mount/identity changes, and
	// re-read immediately before unlink. Only the trusted service writes.
	fd, e := openEndpointChild(d, name, unix.O_PATH|unix.O_NOFOLLOW)
	if e != nil {
		return EndpointObservation{}, ErrEndpointSocket
	}
	defer unix.Close(fd)
	var st, again unix.Stat_t
	if unix.Fstat(fd, &st) != nil || !endpointIdentity(st).SameSocket(original.Socket) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	handle, herr := endpointHandle(fd)
	if herr != nil || handle != original.Socket.Handle {
		return EndpointObservation{}, ErrEndpointSocket
	}
	if e = staleEndpoint(path); e != nil {
		return EndpointObservation{}, e
	}
	if unix.Fstatat(d, name, &again, unix.AT_SYMLINK_NOFOLLOW) != nil || !endpointIdentity(again).SameSocket(original.Socket) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	if latest, e := inspectEndpointAt(root, rootUID, owner, id); e != nil || !latest.Present || !original.SameDirectory(latest) || !latest.Socket.SameSocket(original.Socket) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	if e = unix.Unlinkat(d, name, 0); e != nil {
		return EndpointObservation{}, e
	}
	// Durable filesystem absence before committing the original SQLite terminal.
	syncfd, e := openEndpointChild(d, ".", unix.O_RDONLY|unix.O_DIRECTORY)
	if e != nil {
		return EndpointObservation{}, e
	}
	e = unix.Fsync(syncfd)
	unix.Close(syncfd)
	if e != nil {
		return EndpointObservation{}, e
	}
	after, e := inspectEndpointAt(root, rootUID, owner, id)
	if e != nil || after.Present || !original.SameDirectory(after) {
		return EndpointObservation{}, ErrEndpointSocket
	}
	return after, nil
}

// RemoveStaleEndpointListener is a private product primitive; the caller
// must first prove the original successful native delete and absent device.
// Never use for arbitrary paths, stopped-but-configured proxies or UNKNOWN.
func RemoveStaleEndpointListener(owner EndpointOwner, id string, original EndpointObservation) (EndpointObservation, error) {
	if uint32(os.Geteuid()) != owner.UID {
		return EndpointObservation{}, ErrEndpointNamespace
	}
	if _, e := InspectEndpointListener(owner, id); e != nil {
		return EndpointObservation{}, e
	}
	return removeStaleEndpointAt(V2Root, 0, owner, id, original)
}
