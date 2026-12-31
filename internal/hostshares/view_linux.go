// Package hostshares implements fixed-generation, operator-authorized Host
// Shares views. A read-only mount is not an IPC filter.
package hostshares

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"time"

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

// RequireFresh refuses reuse of any generation-local input, view or child
// journal, including a retired generation whose input was removed by its
// operator. No historical pathname or receipt is adopted by a new Create.
func (v View) RequireFresh() error {
	record := filepath.Join(v.root, "records", v.uuid+".json")
	for _, path := range []string{v.Input(), v.Writable(), v.Published(), record, record + ".tmp"} {
		if _, err := os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
			return errors.New("SHARES_CREATE_GENERATION_CONFLICT")
		}
	}
	return nil
}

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
	root, inputs, views, source, rw int
}

func (d directories) close() {
	for _, fd := range []int{d.rw, d.source, d.views, d.inputs, d.root} {
		if fd >= 0 {
			_ = unix.Close(fd)
		}
	}
}

// Ordinary lifecycle and watcher calls remain nonblocking. Only boot may
// wait briefly for the existing serialization lock before any mount effect.
func lockViewRoot(ctx context.Context, fd int) (bool, error) {
	if ctx != nil {
		if err := ctx.Err(); err != nil {
			return false, err
		}
	}
	err := unix.Flock(fd, unix.LOCK_EX|unix.LOCK_NB)
	if ctx == nil || !errors.Is(err, unix.EWOULDBLOCK) {
		return false, err
	}
	wait, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	tick := time.NewTicker(25 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case <-wait.Done():
			return true, errors.Join(errors.New("SHARES_BOOT_LOCK_BUSY"), wait.Err())
		case <-tick.C:
			if err := wait.Err(); err != nil {
				return true, err
			}
			err = unix.Flock(fd, unix.LOCK_EX|unix.LOCK_NB)
			if !errors.Is(err, unix.EWOULDBLOCK) {
				return true, err
			}
		}
	}
}

func (v View) open(create bool) (directories, error) {
	return v.openWithBootWait(create, nil, nil)
}

func (v View) openWithBootWait(create bool, ctx context.Context, reauthorize func() error) (d directories, err error) {
	d = directories{-1, -1, -1, -1, -1}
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
	// One serialized view mutation or observation at a time. Native
	// lifecycle integration additionally holds its own coordination gates.
	waited, err := lockViewRoot(ctx, d.root)
	if err != nil {
		return d, err
	}
	// A competing lifecycle effect might have changed the authorized
	// generation set. Recheck it under the lock before proceeding.
	if waited && reauthorize != nil {
		if err = reauthorize(); err != nil {
			return d, err
		}
	}
	if d.inputs, err = get(d.root, "input", 0700); err != nil {
		return d, err
	}
	if d.views, err = get(d.root, "views", 0755); err != nil {
		return d, err
	}
	if d.source, err = get(d.inputs, v.uuid, inputMode); err != nil {
		return d, err
	}
	rw, e := get(d.root, "rw", 0700)
	if !create && errors.Is(e, unix.ENOENT) {
		return d, nil
	}
	if e != nil {
		return d, e
	}
	defer unix.Close(rw)
	d.rw, err = get(rw, v.uuid, inputMode)
	if !create && errors.Is(err, unix.ENOENT) {
		d.rw, err = -1, nil
	}
	return d, err
}

type identity struct{ dev, ino, mount, unique uint64 }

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
	// Ordinary mount IDs are reusable after unmount. A unique ID is
	// required for durable stale-mount authorization within a boot.
	// Keep the ordinary ID for mountinfo comparison on all kernels.
	var unique unix.Statx_t
	err := unix.Statx(fd, "", unix.AT_EMPTY_PATH, unix.STATX_MNT_ID_UNIQUE, &unique)
	id := identity{dev: uint64(s.Dev), ino: s.Ino, mount: x.Mnt_id}
	if err == nil && unique.Mask&unix.STATX_MNT_ID_UNIQUE != 0 {
		id.unique = unique.Mnt_id
	} else if err != nil && !errors.Is(err, unix.EINVAL) && !errors.Is(err, unix.ENOSYS) {
		return identity{}, err
	}
	return id, nil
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

// Verify each published mount, including descendants, rather than only
// the root mount. The operator input is not a propagation peer.
func (v View) mountInfo(mount uint64) error {
	raw, err := mountSnapshot()
	if err != nil {
		return err
	}
	return verifyShareMounts(raw, v.Published(), mount, true)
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

// Publish creates a readonly root with an independent shared peer group.
// Descendants are separately cloned with per-mount policy before one-way publication.
// No writable input mount is itself connected to the guest's peer group.
func (v View) Publish() error {
	return v.publish(nil, nil)
}

// Never retry Publish itself: only a pre-effect lock acquisition can wait.
func (v View) publish(ctx context.Context, reauthorize func() error) error {
	d, err := v.openWithBootWait(false, ctx, reauthorize)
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
		defer unix.Close(target)
		return v.syncChildren(d, target, map[string]identity{}, false)
	}
	tree, err := cloneReadonlyMount(d.source, false)
	if err != nil {
		unix.Close(target)
		return err
	}
	// Finalize the independent group while still detached. The single
	// attachment exposes an already readonly shared mount. There is no
	// visible private-to-shared conversion that can be interrupted.
	if err = unix.MountSetattr(tree, "", unix.AT_EMPTY_PATH, &unix.MountAttr{Propagation: unix.MS_SHARED}); err != nil {
		unix.Close(tree)
		unix.Close(target)
		return fmt.Errorf("SHARES_SHARED_PUBLICATION: %w", err)
	}
	err = unix.MoveMount(tree, "", target, "", unix.MOVE_MOUNT_F_EMPTY_PATH|unix.MOVE_MOUNT_T_EMPTY_PATH)
	unix.Close(target)
	unix.Close(tree)
	if err != nil {
		return fmt.Errorf("SHARES_PUBLISH: %w", err)
	}
	fd, ok, err := v.check(d)
	if err != nil || !ok {
		if fd >= 0 {
			unix.Close(fd)
		}
		return errors.Join(errors.New("SHARES_POST_PUBLISH_UNVERIFIED"), err, unix.Unmount(v.Published(), 0))
	}
	defer unix.Close(fd)
	return v.syncChildren(d, fd, map[string]identity{}, false)
}

// requirePublished proves the generation root is the exact live view.
// Child inventory is checked separately so an invalid operator entry can
// refuse publication without treating the root itself as missing.
func (v View) requirePublished() error {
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

// Verify checks a live mount rather than a directory's mere existence.
// Verify checks safety of the currently published tree; an independent
// convergence observation also requires every input child to be published.
func (v View) Verify() error { return v.verify(false) }

func (v View) verify(complete bool) error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, ok, err := v.check(d)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	if !ok {
		return errors.New("SHARES_VIEW_NOT_PUBLISHED")
	}
	return v.verifyCurrentChildren(d, fd, complete)
}

// Device returns the only candidate disk definition, after actual mount
// verification. A later native caller must bind this exact device to an
// independently verified owned Box generation before each power/attach.
func (v View) Device() (map[string]string, error) {
	if err := v.Verify(); err != nil {
		return nil, err
	}
	return v.Spec(), nil
}

// Withdraw is called only after verified native detach or Box deletion.
// Remove only verified publication mounts, deepest first. Never
// lazily detach a busy view or touch operator input data.
func (v View) Withdraw() error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, ok, err := v.check(d)
	if err != nil || !ok {
		if fd >= 0 {
			unix.Close(fd)
		}
		return err
	}
	err = v.syncChildren(d, fd, map[string]identity{}, true)
	unix.Close(fd)
	if err != nil {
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
