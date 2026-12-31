package hostshares

import (
	"context"
	"errors"
	"fmt"
	"io"
	"maps"
	"os"
	"path/filepath"
	"slices"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/networklimits"
	"golang.org/x/sys/unix"
)

const ViewPrefix = hostlayout.V2SharesDir + "/views"
const DiskPolicyKey = "restricted.devices.disk"
const DiskPathsKey = "restricted.devices.disk.paths"

// Enabled recognizes only the exact root-controlled view policy. All
// published contents, including pathname Unix sockets, are intentionally
// authorized by the Host operator, not filtered by BW. No caller path is
// accepted here.
func Enabled(config map[string]string) bool {
	return config["restricted"] == "true" && config[DiskPolicyKey] == "allow" && config[DiskPathsKey] == ViewPrefix
}

// PolicySupported refuses all other unmanaged disk grants. The legacy
// managed policy may have an unused Incus-created disk.paths preference.
func PolicySupported(config map[string]string) bool {
	return config["restricted"] == "true" && (config[DiskPolicyKey] == "managed" || Enabled(config))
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

// VerifyFreshNamespace is the strict empty namespace proof for the
// historical layout Forward route. Fresh reinstall uses the distinct
// retained-input proof below; neither route adopts old generations.
func VerifyFreshNamespace() error {
	if err := hostlayout.RequireV2Root(); err != nil {
		return err
	}
	return verifyFreshNamespaceAt(hostlayout.V2SharesDir, false)
}

// VerifyFreshInstallNamespace permits only inactive retained operator input
// under the existing private root. Published views must be entirely empty.
// Old generation content is opaque, not traversed, deleted or re-enrolled.
func VerifyFreshInstallNamespace() error {
	if err := hostlayout.RequireV2Root(); err != nil {
		return err
	}
	return verifyFreshNamespaceAt(hostlayout.V2SharesDir, true)
}

func verifyFreshNamespaceAt(path string, retained bool) error {
	if os.Geteuid() != 0 {
		return errors.New("SHARES_LOCAL_ROOT_REQUIRED")
	}
	v, err := namespace(path, false)
	if err != nil {
		return err
	}
	defer unix.Close(v)
	if err = emptyDirectory(v); err != nil {
		return err
	}
	root, err := unix.Openat2(unix.AT_FDCWD, path, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return err
	}
	defer unix.Close(root)
	if err = modeCheck(root, 0755); err != nil {
		return err
	}
	rw, e := openDirectory(root, "rw", false)
	if e == nil {
		defer unix.Close(rw)
		if e = modeCheck(rw, 0700); e != nil {
			return e
		}
		if retained {
			e = verifyRetainedInputs(path, rw)
		} else {
			e = emptyDirectory(rw)
		}
	}
	if e != nil && !errors.Is(e, unix.ENOENT) {
		return e
	}
	i, err := openDirectory(root, "input", false)
	if err != nil {
		return err
	}
	defer unix.Close(i)
	if err = modeCheck(i, 0700); err != nil {
		return err
	}
	if retained {
		return verifyRetainedInputs(path, i)
	}
	return emptyDirectory(i)
}

func verifyRetainedInputs(root string, fd int) error {
	dup, err := unix.Dup(fd)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(dup), "shares-retained-input")
	defer f.Close()
	// Retired generations can outnumber the live Box limit. Iterate
	// without retaining a full historical inventory in memory.
	for {
		names, readErr := f.Readdirnames(128)
		for _, name := range names {
			if _, err := newView(root, name); err != nil {
				return err
			}
			child, err := openDirectory(fd, name, false)
			if err != nil {
				return err
			}
			err = modeCheck(child, inputMode)
			unix.Close(child)
			if err != nil {
				return err
			}
		}
		if errors.Is(readErr, io.EOF) {
			return nil
		}
		if readErr != nil {
			return readErr
		}
	}
}

func VerifyFreshInstallNamespaceOrAbsent() error {
	if _, err := os.Lstat(hostlayout.V2SharesDir); errors.Is(err, os.ErrNotExist) {
		return nil
	} else if err != nil {
		return err
	}
	return VerifyFreshInstallNamespace()
}

// VerifyFreshNamespacePrefix is a read-only observation of a possibly
// interrupted empty namespace preparation. No existing path is adopted if
// it is mounted, symbolic, incorrectly owned, or nonempty. Only the two
// fixed empty directory entries are allowed before the native policy write.
func VerifyFreshNamespacePrefix() error {
	if err := hostlayout.RequireV2Root(); err != nil {
		return err
	}
	if os.Geteuid() != 0 {
		return errors.New("SHARES_LOCAL_ROOT_REQUIRED")
	}
	parent, err := unix.Openat2(unix.AT_FDCWD, hostlayout.V2Root, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return err
	}
	defer unix.Close(parent)
	if err = modeCheck(parent, 0755); err != nil {
		return err
	}
	fd, err := openDirectory(parent, "shares", false)
	if errors.Is(err, unix.ENOENT) {
		return nil
	}
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), "shares-fresh-prefix")
	defer f.Close()
	if err = modeCheck(fd, 0755); err != nil {
		return err
	}
	names, err := f.Readdirnames(3)
	if err != nil && !errors.Is(err, io.EOF) {
		return err
	}
	if len(names) > 2 {
		return errors.New("SHARES_FRESH_PREFIX_CONFLICT")
	}
	for _, name := range names {
		var mode uint32
		switch name {
		case "input":
			mode = 0700
		case "views":
			mode = 0755
		default:
			return errors.New("SHARES_FRESH_PREFIX_CONFLICT")
		}
		child, err := openDirectory(fd, name, false)
		if err != nil {
			return err
		}
		err = modeCheck(child, mode)
		if err == nil {
			err = emptyDirectory(child)
		}
		unix.Close(child)
		if err != nil {
			return err
		}
	}
	return nil
}

// Called after the original fresh preparation record is durable. Empty
// partial directory creation is resumable; no data is removed or imported.
func PrepareFreshNamespace() error {
	if err := PrepareNamespace(); err != nil {
		return err
	}
	return VerifyFreshNamespace()
}

// The fresh native preparation intent can resume with existing retired
// input. It never changes or publishes those generations.
func PrepareFreshInstallNamespace() error {
	if err := PrepareNamespace(); err != nil {
		return err
	}
	return VerifyFreshInstallNamespace()
}

func VerifyNamespace() error {
	fd, err := namespace(hostlayout.V2SharesDir, false)
	if fd >= 0 {
		unix.Close(fd)
	}
	return err
}

// Read the complete registered generation set before making any mount
// change. Directory names are only claims; they are not ownership evidence.
func registeredViews(root string) ([]string, error) {
	if _, err := os.Lstat(root); errors.Is(err, os.ErrNotExist) {
		return nil, nil
	} else if err != nil {
		return nil, err
	}
	fd, err := namespace(root, false)
	if err != nil {
		return nil, err
	}
	f := os.NewFile(uintptr(fd), "shares-view-index")
	defer f.Close()
	names, err := f.Readdirnames(networklimits.MaxProjectBoxes + 1)
	if err != nil && !errors.Is(err, io.EOF) {
		return nil, err
	}
	if len(names) > networklimits.MaxProjectBoxes {
		return nil, errors.New("SHARES_VIEW_INVENTORY_LIMIT")
	}
	// nil denotes an absent namespace, not an observed empty directory.
	if names == nil {
		names = []string{}
	}
	slices.Sort(names)
	for _, name := range names {
		if _, err = newView(root, name); err != nil {
			return nil, err
		}
	}
	return names, nil
}

// Validate the entire inventory before dispatching any restore effect.
// The caller supplies independent protected generation/receipt evidence;
// never reconstruct an orphan merely because its directory still exists.
func checkedViews(root string, authorize func([]string) error) ([]string, error) {
	names, err := registeredViews(root)
	if err != nil || names == nil {
		return names, err
	}
	if authorize == nil {
		if len(names) == 0 {
			return names, nil
		}
		return nil, errors.New("SHARES_VIEW_LINEAGE_REQUIRED")
	}
	if err = authorize(slices.Clone(names)); err != nil {
		return nil, err
	}
	again, err := registeredViews(root)
	if err != nil || again == nil || !slices.Equal(names, again) {
		return nil, errors.New("SHARES_VIEW_INVENTORY_CHANGED")
	}
	return names, nil
}

func requiredViews(root string, authorize func([]string) error) ([]string, error) {
	names, err := checkedViews(root, authorize)
	if err == nil && names == nil {
		return nil, errors.New("SHARES_NAMESPACE_MISSING")
	}
	return names, err
}

func restoreViews(root string, authorize func([]string) error, required bool) error {
	return restoreViewsContext(context.Background(), root, authorize, required)
}

func restoreViewsContext(ctx context.Context, root string, authorize func([]string) error, required bool) error {
	names, err := checkedViews(root, authorize)
	if err != nil {
		return err
	}
	if names == nil && required {
		return errors.New("SHARES_NAMESPACE_MISSING")
	}
	for _, name := range names {
		v, err := newView(root, name)
		if err != nil {
			return err
		}
		if err = v.publish(ctx, func() error {
			again, e := checkedViews(root, authorize)
			if e != nil {
				return e
			}
			if again == nil || !slices.Equal(names, again) {
				return errors.New("SHARES_BOOT_VIEW_INVENTORY_CHANGED")
			}
			return nil
		}); err != nil {
			return fmt.Errorf("SHARES_BOOT_VIEW_UNVERIFIED: %w", err)
		}
	}
	return nil
}

// RestoreViews restores an authorized registered inventory before native
// autostart. Only a recorded managed-only installation may lack a namespace.
func RestoreViews(ctx context.Context, authorize func([]string) error, required bool) error {
	return restoreViewsContext(ctx, hostlayout.V2SharesDir, authorize, required)
}

// A lifecycle service restart is not a native cold boot. Never create
// missing mounts underneath an already active native controller.
func VerifyRegisteredViews(authorize func([]string) error) error {
	names, err := requiredViews(hostlayout.V2SharesDir, authorize)
	if err != nil {
		return err
	}
	for _, name := range names {
		v, err := ForBox(name)
		if err != nil {
			return err
		}
		if err = v.verify(true); err != nil {
			return err
		}
	}
	return nil
}

// RecoverRegisteredViews is the normal Root lifecycle startup path. It
// may reconcile children of a verified existing publication, but never
// creates a missing root under an already running Incus daemon.
// Invalid child inventory is deferred the same way the live watcher
// defers it: the Root service stays up, publication stays refused, and
// a later exact observation retries after the operator repairs the input.
func RecoverRegisteredViews(authorize func([]string) error) error {
	names, err := requiredViews(hostlayout.V2SharesDir, authorize)
	if err != nil {
		return err
	}
	for _, name := range names {
		v, err := ForBox(name)
		if err != nil {
			return err
		}
		if err = recoverRegisteredView(v); err != nil {
			return err
		}
	}
	return nil
}

func recoverRegisteredView(v View) error {
	if err := v.requirePublished(); err != nil {
		return fmt.Errorf("SHARES_STARTUP_RECONCILE: %w", err)
	}
	if err := v.reconcileChildren(map[string]identity{}); err != nil {
		if pubErr := v.requirePublished(); pubErr != nil {
			return fmt.Errorf("SHARES_STARTUP_RECONCILE: %w", pubErr)
		}
		fmt.Fprintln(os.Stderr, "SHARES_CHILD_SYNC_DEFERRED:", v.uuid, err)
	}
	return nil
}

// VerifyOfflineRetirementViews accepts only the exact still-owned published
// generations plus, after proven native absence, one pending withdrawal.
// The latter may already be absent or an exact unmounted placeholder after
// interruption. No mount is changed here; RetireGeneration performs the
// existing checked withdrawal only under the archive-bound instance intent.
func VerifyOfflineRetirementViews(live []string, pending string, required bool) error {
	return verifyOfflineRetirementViewsAt(hostlayout.V2SharesDir, live, pending, required)
}

func verifyOfflineRetirementViewsAt(root string, live []string, pending string, required bool) error {
	want := map[string]bool{}
	for _, name := range live {
		if _, err := newView(root, name); err != nil || want[name] {
			return errors.New("SHARES_OFFLINE_LINEAGE_UNVERIFIED")
		}
		want[name] = true
	}
	if pending != "" {
		if _, err := newView(root, pending); err != nil || want[pending] {
			return errors.New("SHARES_OFFLINE_LINEAGE_UNVERIFIED")
		}
	}
	names, err := checkedViews(root, func(names []string) error {
		seen := map[string]bool{}
		for _, name := range names {
			if (!want[name] && name != pending) || seen[name] {
				return errors.New("SHARES_OFFLINE_VIEW_INVENTORY_MISMATCH")
			}
			seen[name] = true
		}
		for name := range want {
			if !seen[name] {
				return errors.New("SHARES_OFFLINE_VIEW_INVENTORY_MISMATCH")
			}
		}
		return nil
	})
	if err != nil {
		return err
	}
	if names == nil {
		if required || len(live) != 0 || pending != "" {
			return errors.New("SHARES_NAMESPACE_MISSING")
		}
		return nil
	}
	for _, name := range names {
		v, err := newView(root, name)
		if err != nil {
			return err
		}
		if name != pending {
			if err = v.verify(true); err != nil {
				return err
			}
			continue
		}
		d, err := v.open(false)
		if err != nil {
			return err
		}
		fd, _, err := v.check(d)
		if fd >= 0 {
			unix.Close(fd)
		}
		d.close()
		if err != nil {
			return err
		}
	}
	again, err := registeredViews(root)
	if err != nil || again == nil || !slices.Equal(names, again) {
		return errors.New("SHARES_OFFLINE_VIEW_INVENTORY_CHANGED")
	}
	return nil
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
		// Incus rejects recursive+readonly; policy is imposed and verified
		// on every Host mount before attachment instead.
		"readonly": "false", "recursive": "true", "propagation": "rslave", "required": "true",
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
			if d["type"] != "disk" {
				continue
			}
			if d["pool"] == "" && (d["path"] != "/" || d["source"] != "") {
				return false, errors.New("SHARES_FOREIGN_HOST_DISK")
			}
		}
	}
	if has && GuestMountConflict(inst) {
		return false, errors.New("SHARES_DISK_PATH_CONFLICT")
	}
	return has, nil
}

// GuestMountConflict is an observation of both native device projections.
// It also works for historical managed-only Boxes. It grants no attachment
// authority and does not inspect or overwrite files in the guest root.
func GuestMountConflict(inst *api.Instance) bool {
	if inst == nil {
		return true
	}
	for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
		for name, d := range devices {
			if name == DeviceName || d["type"] != "disk" || (name == "root" && d["path"] == "/") {
				continue
			}
			p := d["path"]
			if p == "" || !filepath.IsAbs(p) || filepath.Clean(p) != p ||
				p == "/" || p == GuestPath || strings.HasPrefix(p, GuestPath+"/") ||
				strings.HasPrefix(GuestPath, p+"/") {
				return true
			}
		}
	}
	return false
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
	// Check every descendant against its grant, not Host peer-group flags.
	raw, err := mountSnapshot()
	if err != nil {
		return err
	}
	return verifyShareMounts(raw, v.Published(), x.mount, false)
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
