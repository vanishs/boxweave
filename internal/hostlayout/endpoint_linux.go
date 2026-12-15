package hostlayout

import (
	"errors"
	"os"
	"os/user"
	"path/filepath"
	"strconv"

	"github.com/vanishs/boxweave/internal/endpoint"
	"golang.org/x/sys/unix"
)

var (
	ErrEndpointNamespace = errors.New("managed endpoint namespace unverified")
	ErrEndpointOccupied  = errors.New("managed endpoint pathname occupied")
	ErrEndpointSocket    = errors.New("managed endpoint socket identity unverified")
)

// EndpointOwner is derived from the dedicated Host service account, never
// from a Box or MCP request. The incus group alone does not grant traversal.
type EndpointOwner struct{ UID, GID uint32 }

func (o EndpointOwner) Valid() bool { return o.UID != 0 && o.GID != 0 }

func EndpointServiceOwner() (EndpointOwner, error) {
	u, err := user.Lookup("boxweave")
	if err != nil {
		return EndpointOwner{}, ErrEndpointNamespace
	}
	uid, e1 := strconv.ParseUint(u.Uid, 10, 32)
	gid, e2 := strconv.ParseUint(u.Gid, 10, 32)
	o := EndpointOwner{uint32(uid), uint32(gid)}
	if e1 != nil || e2 != nil || !o.Valid() {
		return EndpointOwner{}, ErrEndpointNamespace
	}
	return o, nil
}

// EndpointIdentity is an observation, not ownership authority or proof of
// liveness. Ctime detects pathname reuse beyond a bare inode comparison.
type EndpointIdentity struct {
	Device, Inode         uint64
	ChangeSec, ChangeNSec int64
}

type EndpointObservation struct {
	Directory EndpointIdentity
	Socket    EndpointIdentity
	Present   bool
}

func endpointIdentity(st unix.Stat_t) EndpointIdentity {
	return EndpointIdentity{uint64(st.Dev), st.Ino, st.Ctim.Sec, st.Ctim.Nsec}
}

func openEndpointChild(fd int, name string, flags uint64) (int, error) {
	return unix.Openat2(fd, name, &unix.OpenHow{
		Flags:   flags | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS | unix.RESOLVE_NO_XDEV,
	})
}

// openEndpointNamespaceAt is private; production callers always use the
// fixed V2 root with root ownership. Tests can exercise real local files
// without modifying an installed namespace.
func openEndpointNamespaceAt(root string, rootUID uint32, owner EndpointOwner) (int, EndpointIdentity, error) {
	if !owner.Valid() {
		return -1, EndpointIdentity{}, ErrEndpointNamespace
	}
	r, err := unix.Openat2(unix.AT_FDCWD, root, &unix.OpenHow{
		Flags:   unix.O_PATH | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return -1, EndpointIdentity{}, ErrEndpointNamespace
	}
	defer unix.Close(r)
	var rs unix.Stat_t
	if unix.Fstat(r, &rs) != nil || rs.Uid != rootUID || rs.Mode&07777 != 0755 {
		return -1, EndpointIdentity{}, ErrEndpointNamespace
	}
	d, err := openEndpointChild(r, filepath.Base(endpoint.HostSocketDir), unix.O_PATH|unix.O_DIRECTORY)
	if err != nil {
		return -1, EndpointIdentity{}, ErrEndpointNamespace
	}
	var st, cur unix.Stat_t
	if unix.Fstat(d, &st) != nil || st.Uid != owner.UID || st.Gid != owner.GID || st.Mode&07777 != 0700 ||
		unix.Lstat(filepath.Join(root, filepath.Base(endpoint.HostSocketDir)), &cur) != nil ||
		cur.Dev != st.Dev || cur.Ino != st.Ino || cur.Mode != st.Mode {
		unix.Close(d)
		return -1, EndpointIdentity{}, ErrEndpointNamespace
	}
	return d, endpointIdentity(st), nil
}

func inspectEndpointAt(root string, rootUID uint32, owner EndpointOwner, id string) (EndpointObservation, error) {
	l, err := endpoint.ManagedUnixListener(id)
	if err != nil {
		return EndpointObservation{}, ErrEndpointNamespace
	}
	d, dirID, err := openEndpointNamespaceAt(root, rootUID, owner)
	if err != nil {
		return EndpointObservation{}, err
	}
	defer unix.Close(d)
	o := EndpointObservation{Directory: dirID}
	f, err := openEndpointChild(d, filepath.Base(l.Path), unix.O_PATH|unix.O_NOFOLLOW)
	if errors.Is(err, unix.ENOENT) {
		return o, nil
	}
	if err != nil {
		return o, ErrEndpointOccupied
	}
	defer unix.Close(f)
	o.Present = true
	var st, cur unix.Stat_t
	if unix.Fstat(f, &st) != nil || st.Mode&unix.S_IFMT != unix.S_IFSOCK || st.Mode&07777 != 0660 ||
		st.Uid != owner.UID || st.Gid != owner.GID || st.Nlink != 1 ||
		unix.Fstatat(d, filepath.Base(l.Path), &cur, unix.AT_SYMLINK_NOFOLLOW) != nil ||
		endpointIdentity(cur) != endpointIdentity(st) {
		return o, ErrEndpointSocket
	}
	o.Socket = endpointIdentity(st)
	return o, nil
}

// InspectEndpointListener never creates, follows or removes a pathname.
// Root ancestors must remain trusted; arbitrary mounts, including a bind
// over endpoints or its leaf, are refused. The installed service currently
// needs only read access; P5 will review its exact writable self-bind if
// normal verified cleanup needs one.
func InspectEndpointListener(owner EndpointOwner, id string) (EndpointObservation, error) {
	actual, err := EndpointServiceOwner()
	if err != nil || actual != owner {
		return EndpointObservation{}, ErrEndpointNamespace
	}
	// Check all fixed parent components, including the original Layout v2
	// no-cross-mount root check, before opening a pinned directory.
	for _, p := range []string{"/", "/var", "/var/lib"} {
		info, err := os.Lstat(p)
		if err != nil || !info.IsDir() || info.Mode().Perm()&0022 != 0 {
			return EndpointObservation{}, ErrEndpointNamespace
		}
		var st unix.Stat_t
		if unix.Lstat(p, &st) != nil || st.Uid != 0 {
			return EndpointObservation{}, ErrEndpointNamespace
		}
	}
	if present, err := InspectV2Root(); err != nil || !present {
		return EndpointObservation{}, ErrEndpointNamespace
	}
	return inspectEndpointAt(V2Root, 0, owner, id)
}

func (o EndpointObservation) RequireAbsent() error {
	if o.Directory.Inode == 0 {
		return ErrEndpointNamespace
	}
	if o.Present {
		return ErrEndpointOccupied
	}
	return nil
}

// SameDirectory excludes ctime: legitimate unrelated socket creation
// changes directory ctime. The pinned directory must be the same inode.
func (o EndpointObservation) SameDirectory(other EndpointObservation) bool {
	return o.Directory.Inode != 0 && o.Directory.Device == other.Directory.Device && o.Directory.Inode == other.Directory.Inode
}
