// Package hostshares contains the experimental fixed-path Host Shares view
// primitives. No production lifecycle, permission grant, public command or
// MCP entry point invokes them yet. A read-only view is not an IPC filter.
package hostshares

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

const (
	GuestPath     = "/mnt/shares"
	DeviceName    = "bw-host-shares"
	inputMode     = 0755
	emptyViewMode = 0700
)

var uuidPattern = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// View is one exact Box generation. Native ownership verification and
// serialization with Box operations belong to the future lifecycle caller.
// Never infer ownership from the existence of a directory.
type View struct {
	root string
	uuid string
}

func ForBox(uuid string) (View, error) {
	return newView(hostlayout.V2SharesDir, uuid)
}

func newView(root, uuid string) (View, error) {
	if !uuidPattern.MatchString(uuid) || uuid == "00000000-0000-0000-0000-000000000000" {
		return View{}, errors.New("SHARES_INVALID_BOX_UUID")
	}
	return View{root: root, uuid: uuid}, nil
}

func (v View) Input() string     { return filepath.Join(v.root, "input", v.uuid) }
func (v View) Published() string { return filepath.Join(v.root, "views", v.uuid) }

const safeResolve = unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS | unix.RESOLVE_BENEATH

func openDirectory(parent int, name string, crossMount bool) (int, error) {
	resolve := uint64(safeResolve)
	if !crossMount {
		resolve |= unix.RESOLVE_NO_XDEV
	}
	return unix.Openat2(parent, name, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: resolve,
	})
}

func modeCheck(fd int, mode uint32) error {
	var s unix.Stat_t
	if err := unix.Fstat(fd, &s); err != nil {
		return err
	}
	if s.Uid != 0 || s.Gid != 0 || s.Mode&07777 != mode {
		return errors.New("SHARES_DIRECTORY_UNTRUSTED")
	}
	return nil
}

// mkdir only in an already trusted, root-controlled parent. Never chmod
// existing paths, follow symlinks, adopt mounted paths or recurse.
func ensureDirectory(parent int, name string, mode uint32) (int, error) {
	err := unix.Mkdirat(parent, name, mode)
	created := err == nil
	if err != nil && !errors.Is(err, unix.EEXIST) {
		return -1, err
	}
	fd, err := openDirectory(parent, name, false)
	if err != nil {
		return -1, err
	}
	if created {
		// The parent is root-owned and not writable by the service.
		if err = unix.Fchmod(fd, mode); err == nil {
			err = unix.Fsync(parent)
		}
	}
	if err == nil {
		err = modeCheck(fd, mode)
	}
	if err != nil {
		unix.Close(fd)
		return -1, err
	}
	return fd, nil
}

type directories struct {
	root, inputs, views, source int
}

func (d directories) close() {
	for _, fd := range []int{d.source, d.views, d.inputs, d.root} {
		if fd >= 0 {
			_ = unix.Close(fd)
		}
	}
}

func (v View) open(create bool) (d directories, err error) {
	d = directories{-1, -1, -1, -1}
	if os.Geteuid() != 0 || !uuidPattern.MatchString(v.uuid) || v.root == "" {
		return d, errors.New("SHARES_LOCAL_ROOT_AND_UUID_REQUIRED")
	}
	parent, err := unix.Openat2(unix.AT_FDCWD, filepath.Dir(v.root), &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_MAGICLINKS,
	})
	if err != nil {
		return d, err
	}
	defer unix.Close(parent)
	var p unix.Stat_t
	if err = unix.Fstat(parent, &p); err != nil {
		return d, err
	}
	if p.Uid != 0 || p.Gid != 0 || p.Mode&0022 != 0 {
		return d, errors.New("SHARES_PARENT_UNTRUSTED")
	}
	defer func() {
		if err != nil {
			d.close()
		}
	}()
	get := func(parent int, name string, mode uint32) (int, error) {
		if create {
			return ensureDirectory(parent, name, mode)
		}
		fd, e := openDirectory(parent, name, false)
		if e != nil {
			return -1, e
		}
		if e = modeCheck(fd, mode); e != nil {
			unix.Close(fd)
			return -1, e
		}
		return fd, nil
	}
	if d.root, err = get(parent, filepath.Base(v.root), 0755); err != nil {
		return d, err
	}
	// One serialized view mutation or observation at a time. Future
	// native lifecycle integration must additionally hold its own locks.
	if err = unix.Flock(d.root, unix.LOCK_EX|unix.LOCK_NB); err != nil {
		return d, err
	}
	if d.inputs, err = get(d.root, "input", 0755); err != nil {
		return d, err
	}
	if d.views, err = get(d.root, "views", 0755); err != nil {
		return d, err
	}
	if d.source, err = get(d.inputs, v.uuid, inputMode); err != nil {
		return d, err
	}
	return d, nil
}

type identity struct{ dev, ino, mount uint64 }

func fileIdentity(fd int) (identity, error) {
	var s unix.Stat_t
	var x unix.Statx_t
	if err := unix.Fstat(fd, &s); err != nil {
		return identity{}, err
	}
	if err := unix.Statx(fd, "", unix.AT_EMPTY_PATH, unix.STATX_MNT_ID, &x); err != nil {
		return identity{}, err
	}
	if x.Mask&unix.STATX_MNT_ID == 0 {
		return identity{}, errors.New("SHARES_MOUNT_ID_UNVERIFIED")
	}
	return identity{uint64(s.Dev), s.Ino, x.Mnt_id}, nil
}

func emptyDirectory(fd int) error {
	dup, err := unix.Dup(fd)
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(dup), "share-empty-view")
	defer f.Close()
	names, err := f.Readdirnames(1)
	if len(names) != 0 || !errors.Is(err, io.EOF) {
		return errors.New("SHARES_VIEW_NOT_EMPTY")
	}
	return nil
}

// check returns the actual view fd and whether it is an exact verified
// read-only view of this input. A foreign mount is never adopted.
func (v View) check(d directories) (int, bool, error) {
	fd, err := openDirectory(d.views, v.uuid, true)
	if err != nil {
		return -1, false, err
	}
	fail := func(err error) (int, bool, error) { unix.Close(fd); return -1, false, err }
	parent, err := fileIdentity(d.views)
	if err != nil {
		return fail(err)
	}
	view, err := fileIdentity(fd)
	if err != nil {
		return fail(err)
	}
	if view.mount == parent.mount {
		if err = modeCheck(fd, emptyViewMode); err != nil {
			return fail(err)
		}
		if err = emptyDirectory(fd); err != nil {
			return fail(err)
		}
		return fd, false, nil
	}
	source, err := fileIdentity(d.source)
	if err != nil {
		return fail(err)
	}
	if source.dev != view.dev || source.ino != view.ino {
		return fail(errors.New("SHARES_FOREIGN_MOUNT"))
	}
	var fs unix.Statfs_t
	if err = unix.Fstatfs(fd, &fs); err != nil {
		return fail(err)
	}
	need := int64(unix.ST_RDONLY | unix.ST_NOSUID | unix.ST_NODEV)
	if int64(fs.Flags)&need != need {
		return fail(errors.New("SHARES_VIEW_FLAGS_UNVERIFIED"))
	}
	if err = v.mountInfo(view.mount); err != nil {
		return fail(err)
	}
	return fd, true, nil
}

// A private, nonrecursive view must not expose a mounted descendant.
// This also detects stacked view mounts; fixed UUID paths need no escaping.
func (v View) mountInfo(mount uint64) error {
	raw, err := os.ReadFile("/proc/self/mountinfo")
	if err != nil {
		return err
	}
	want := v.Published()
	count := 0
	for _, line := range strings.Split(string(raw), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 7 {
			continue
		}
		if strings.HasPrefix(fields[4], want+"/") {
			return errors.New("SHARES_VIEW_SUBMOUNT")
		}
		if fields[4] != want {
			continue
		}
		count++
		if fields[0] != fmt.Sprint(mount) {
			return errors.New("SHARES_VIEW_MOUNT_CHANGED")
		}
		for _, f := range fields[6:] {
			if f == "-" {
				break
			}
			if strings.HasPrefix(f, "shared:") || strings.HasPrefix(f, "master:") || strings.HasPrefix(f, "propagate_from:") {
				return errors.New("SHARES_VIEW_NOT_PRIVATE")
			}
		}
	}
	if count != 1 {
		return errors.New("SHARES_VIEW_MOUNT_UNVERIFIED")
	}
	return nil
}

// Prepare makes fixed root-owned generation directories. Existing input
// content is retained. It does not publish a view or touch native policy.
func (v View) Prepare() error {
	d, err := v.open(true)
	if err != nil {
		return err
	}
	defer d.close()
	fd, _, err := v.check(d)
	if errors.Is(err, unix.ENOENT) {
		fd, err = ensureDirectory(d.views, v.uuid, emptyViewMode)
	}
	if fd >= 0 {
		unix.Close(fd)
	}
	return err
}

// Publish clones a single mount, applies flags to the detached tree and
// atomically attaches it. Ordinary file edits are live; existing and future
// source submounts are not recursively propagated. No bind-then-remount
// writable exposure and no fallback to arbitrary recursive source paths.
func (v View) Publish() error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	target, mounted, err := v.check(d)
	if err != nil {
		return err
	}
	// Close the detached and target descriptors before observing or
	// attempting an ordinary unmount. Keeping the new mount fd open
	// can itself make a rollback busy.
	if mounted {
		unix.Close(target)
		return nil
	}
	tree, err := unix.OpenTree(d.source, "", unix.OPEN_TREE_CLONE|unix.OPEN_TREE_CLOEXEC|unix.AT_EMPTY_PATH)
	if err != nil {
		unix.Close(target)
		return fmt.Errorf("SHARES_DETACHED_CLONE: %w", err)
	}
	if err = unix.MountSetattr(tree, "", unix.AT_EMPTY_PATH, &unix.MountAttr{
		Attr_set:    unix.MOUNT_ATTR_RDONLY | unix.MOUNT_ATTR_NOSUID | unix.MOUNT_ATTR_NODEV,
		Propagation: unix.MS_PRIVATE,
	}); err != nil {
		unix.Close(tree)
		unix.Close(target)
		return fmt.Errorf("SHARES_DETACHED_READONLY: %w", err)
	}
	err = unix.MoveMount(tree, "", target, "", unix.MOVE_MOUNT_F_EMPTY_PATH|unix.MOVE_MOUNT_T_EMPTY_PATH)
	unix.Close(target)
	if err != nil {
		unix.Close(tree)
		return fmt.Errorf("SHARES_PUBLISH: %w", err)
	}
	// A shared destination parent can assign a new peer group when
	// the already read-only detached mount is attached. Remove that
	// propagation relationship before handing the view to Incus.
	err = unix.MountSetattr(tree, "", unix.AT_EMPTY_PATH, &unix.MountAttr{Propagation: unix.MS_PRIVATE})
	unix.Close(tree)
	if err != nil {
		return errors.Join(fmt.Errorf("SHARES_PRIVATE_PUBLICATION: %w", err), unix.Unmount(v.Published(), 0))
	}
	fd, ok, err := v.check(d)
	if fd >= 0 {
		unix.Close(fd)
	}
	if err != nil || !ok {
		return errors.Join(errors.New("SHARES_POST_PUBLISH_UNVERIFIED"), err, unix.Unmount(v.Published(), 0))
	}
	return nil
}

// Verify checks a live mount rather than a directory's mere existence.
func (v View) Verify() error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, ok, err := v.check(d)
	if fd >= 0 {
		unix.Close(fd)
	}
	if err != nil {
		return err
	}
	if !ok {
		return errors.New("SHARES_VIEW_NOT_PUBLISHED")
	}
	return nil
}

// Device returns the only candidate disk definition, after actual mount
// verification. A later native caller must bind this exact device to an
// independently verified owned Box generation before each power/attach.
func (v View) Device() (map[string]string, error) {
	if err := v.Verify(); err != nil {
		return nil, err
	}
	return map[string]string{
		"type": "disk", "source": v.Published(), "path": GuestPath,
		"readonly": "true", "recursive": "false", "propagation": "private", "required": "true",
	}, nil
}

// Withdraw is called only after verified native detach or Box deletion.
// It never lazily detaches a busy view, deletes operator files or follows
// a descendant mount. Empty-view absence is idempotent.
func (v View) Withdraw() error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, ok, err := v.check(d)
	if fd >= 0 {
		unix.Close(fd)
	}
	if err != nil || !ok {
		return err
	}
	if err = unix.Unmount(v.Published(), 0); err != nil {
		return err
	}
	fd, ok, err = v.check(d)
	if fd >= 0 {
		unix.Close(fd)
	}
	if err != nil {
		return err
	}
	if ok {
		return errors.New("SHARES_WITHDRAW_UNVERIFIED")
	}
	return nil
}

// Retire removes only the empty view entry after native withdrawal. The
// generation's input directory and all operator content are retained.
func (v View) Retire() error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, ok, err := v.check(d)
	if fd >= 0 {
		unix.Close(fd)
	}
	if errors.Is(err, unix.ENOENT) {
		return nil
	}
	if err != nil {
		return err
	}
	if ok {
		return errors.New("SHARES_VIEW_STILL_PUBLISHED")
	}
	if err = unix.Unlinkat(d.views, v.uuid, unix.AT_REMOVEDIR); err != nil {
		return err
	}
	return unix.Fsync(d.views)
}
