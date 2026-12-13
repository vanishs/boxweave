package hostshares

import (
	"errors"
	"fmt"
	"maps"
	"os"
	"path/filepath"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

const ViewPrefix = hostlayout.V2SharesDir + "/views"
const DiskPolicyKey = "restricted.devices.disk"
const DiskPathsKey = "restricted.devices.disk.paths"

// Enabled recognizes ONLY the explicit operator-set native policy. The
// installer, Project repair and guest API never opt in on the operator's
// behalf. All published contents, including pathname Unix sockets, are
// intentionally authorized by the Host operator, not filtered by BW.
func Enabled(config map[string]string) bool {
	return config["restricted"] == "true" && config[DiskPolicyKey] == "allow" && config[DiskPathsKey] == ViewPrefix
}

// PolicySupported refuses all other unmanaged disk grants. The legacy
// managed policy may have an unused Incus-created disk.paths preference.
func PolicySupported(config map[string]string) bool {
	return config["restricted"] == "true" && (config[DiskPolicyKey] == "managed" || Enabled(config))
}

func WithOptIn(base api.ProjectPut, observed map[string]string) api.ProjectPut {
	if !Enabled(observed) {
		return base
	}
	base.Config = maps.Clone(base.Config)
	base.Config[DiskPolicyKey] = "allow"
	base.Config[DiskPathsKey] = ViewPrefix
	return base
}

// namespace opens only the fixed trusted directories. It deliberately
// never creates a Box generation or reads a source directory's contents.
func namespace(root string, create bool) (int, error) {
	if create && os.Geteuid() != 0 {
		return -1, errors.New("SHARES_LOCAL_ROOT_REQUIRED")
	}
	parent, err := unix.Openat2(unix.AT_FDCWD, filepath.Dir(root), &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return -1, err
	}
	defer unix.Close(parent)
	var s unix.Stat_t
	if err = unix.Fstat(parent, &s); err != nil {
		return -1, err
	}
	if s.Uid != 0 || s.Gid != 0 || s.Mode&0022 != 0 {
		return -1, errors.New("SHARES_PARENT_UNTRUSTED")
	}
	get := func(fd int, name string, mode uint32) (int, error) {
		if create {
			return ensureDirectory(fd, name, mode)
		}
		d, err := openDirectory(fd, name, false)
		if err == nil {
			if err = modeCheck(d, mode); err != nil {
				unix.Close(d)
				d = -1
			}
		}
		return d, err
	}
	r, err := get(parent, filepath.Base(root), 0755)
	if err != nil {
		return -1, err
	}
	defer unix.Close(r)
	// Operator inputs (including unpublished/retired data) are private
	// to root. The restricted native service can see only published views.
	if create || os.Geteuid() == 0 {
		i, err := get(r, "input", 0700)
		if err != nil {
			return -1, err
		}
		unix.Close(i)
	}
	return get(r, "views", 0755)
}

func PrepareNamespace() error {
	if err := hostlayout.RequireV2Root(); err != nil {
		return err
	}
	fd, err := namespace(hostlayout.V2SharesDir, true)
	if fd >= 0 {
		unix.Close(fd)
	}
	return err
}

func VerifyNamespace() error {
	fd, err := namespace(hostlayout.V2SharesDir, false)
	if fd >= 0 {
		unix.Close(fd)
	}
	return err
}

// Registered views are the root-created generation entries, not arbitrary
// input directory names. Recreate only their mounts before native autostart.
// Missing or conflicting source state is an error, never an empty fallback.
func restoreViews(root string) error {
	if _, err := os.Lstat(root); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	fd, err := namespace(root, false)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), "shares-view-index")
	names, err := f.Readdirnames(-1)
	f.Close()
	if err != nil {
		return err
	}
	for _, name := range names {
		v, err := newView(root, name)
		if err != nil {
			return err
		}
		if err = v.Publish(); err != nil {
			return fmt.Errorf("SHARES_BOOT_VIEW_UNVERIFIED: %w", err)
		}
	}
	return nil
}

func RestoreViews() error {
	return restoreViews(hostlayout.V2SharesDir)
}

func ViewsEmpty() error {
	if _, err := os.Lstat(hostlayout.V2SharesDir); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	fd, err := namespace(hostlayout.V2SharesDir, false)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	if err = emptyDirectory(fd); err != nil {
		return errors.New("SHARES_ACTIVE_VIEWS_REQUIRE_WITHDRAWAL")
	}
	return nil
}

// Spec is an exact native shape, not permission to publish or attach it.
func (v View) Spec() map[string]string {
	return map[string]string{
		"type": "disk", "source": v.Published(), "path": GuestPath,
		"readonly": "true", "recursive": "false", "propagation": "private", "required": "true",
	}
}

// InstanceShape distinguishes the one exact generation view from any
// unapproved Host disk. Other managed pool disks remain independent.
func InstanceShape(inst *api.Instance) (bool, error) {
	if inst == nil {
		return false, errors.New("SHARES_INSTANCE_UNVERIFIED")
	}
	local, effective := inst.Devices[DeviceName], inst.ExpandedDevices[DeviceName]
	has := local != nil || effective != nil
	if has {
		v, err := ForBox(inst.Config["volatile.uuid"])
		if err != nil || !maps.Equal(local, v.Spec()) || !maps.Equal(effective, v.Spec()) {
			return false, errors.New("SHARES_DEVICE_DRIFT")
		}
	}
	for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
		for name, d := range devices {
			if name == DeviceName {
				continue
			}
			if d["type"] == "disk" && d["pool"] == "" && (d["path"] != "/" || d["source"] != "") {
				return false, errors.New("SHARES_FOREIGN_HOST_DISK")
			}
		}
	}
	return has, nil
}

// VerifyPublished is a read-only, non-root observation of the exact fixed
// published mount. Root additionally compares the source inode and the
// Host mount propagation. The controller has no access to retired inputs.
func (v View) VerifyPublished() error {
	if os.Geteuid() == 0 {
		return v.Verify()
	}
	parent, err := namespace(v.root, false)
	if err != nil {
		return err
	}
	defer unix.Close(parent)
	fd, err := openDirectory(parent, v.uuid, true)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	p, err := fileIdentity(parent)
	if err != nil {
		return err
	}
	x, err := fileIdentity(fd)
	if err != nil {
		return err
	}
	if p.mount == x.mount {
		return errors.New("SHARES_VIEW_NOT_PUBLISHED")
	}
	if err = modeCheck(fd, inputMode); err != nil {
		return err
	}
	var fs unix.Statfs_t
	if err = unix.Fstatfs(fd, &fs); err != nil {
		return err
	}
	need := int64(unix.ST_RDONLY | unix.ST_NOSUID | unix.ST_NODEV)
	if int64(fs.Flags)&need != need {
		return errors.New("SHARES_VIEW_FLAGS_UNVERIFIED")
	}
	// The confined systemd service has a separate slave mount namespace.
	// Do not infer Host propagation flags from its local peer group.
	return nil
}

func VerifyInstance(inst *api.Instance) error {
	has, err := InstanceShape(inst)
	if err != nil || !has {
		return err
	}
	v, err := ForBox(inst.Config["volatile.uuid"])
	if err != nil {
		return err
	}
	return v.VerifyPublished()
}

// RetireGeneration is called only after the Root Delete witness proved
// native absence. Retired operator input is never traversed or removed.
func RetireGeneration(uuid string) error {
	v, err := ForBox(uuid)
	if err != nil {
		return err
	}
	if _, err = os.Lstat(v.Published()); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	if err = v.Withdraw(); err != nil {
		return err
	}
	return v.Retire()
}

func VerifyRetired(uuid string) error {
	v, err := ForBox(uuid)
	if err != nil {
		return err
	}
	if _, err = os.Lstat(v.Published()); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	return errors.New("SHARES_RETIRED_VIEW_PRESENT")
}
