package hostshares

import (
	"context"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

type shareMount struct {
	id            uint64
	shared, slave bool
	options       string
}

var mountPathUnescape = strings.NewReplacer(`\040`, " ", `\011`, "\t", `\012`, "\n", `\134`, "\\")

// The relative path is the key. Stacked or ambiguous mounts are unsupported.
func shareMounts(raw, root string) (map[string]shareMount, error) {
	out := map[string]shareMount{}
	for _, line := range strings.Split(raw, "\n") {
		if line == "" {
			continue
		}
		f := strings.Fields(line)
		if len(f) < 7 {
			return nil, errors.New("SHARES_MOUNTINFO_MALFORMED")
		}
		path := mountPathUnescape.Replace(f[4])
		if path != root && !strings.HasPrefix(path, root+"/") {
			continue
		}
		rel, err := filepath.Rel(root, path)
		if err != nil || filepath.Clean(path) != path {
			return nil, errors.New("SHARES_MOUNT_PATH_INVALID")
		}
		if _, exists := out[rel]; exists {
			return nil, errors.New("SHARES_STACKED_MOUNT")
		}
		id, err := strconv.ParseUint(f[0], 10, 64)
		if err != nil {
			return nil, err
		}
		m := shareMount{id: id, options: f[5]}
		for _, flag := range f[6:] {
			if flag == "-" {
				break
			}
			m.shared = m.shared || strings.HasPrefix(flag, "shared:")
			m.slave = m.slave || strings.HasPrefix(flag, "master:") || strings.HasPrefix(flag, "propagate_from:")
		}
		out[rel] = m
		if len(out) > 1024 {
			return nil, errors.New("SHARES_SUBMOUNT_LIMIT")
		}
	}
	return out, nil
}

func readonlyMount(m shareMount) bool {
	flags := strings.Split(m.options, ",")
	return slices.Contains(flags, "ro") && slices.Contains(flags, "nosuid") && slices.Contains(flags, "nodev")
}

func verifyShareMounts(raw, root string, rootID uint64, host bool) error {
	mounts, err := shareMounts(raw, root)
	if err != nil {
		return err
	}
	if m, ok := mounts["."]; !ok || m.id != rootID {
		return errors.New("SHARES_VIEW_MOUNT_UNVERIFIED")
	}
	for _, m := range mounts {
		if !readonlyMount(m) {
			return errors.New("SHARES_VIEW_FLAGS_UNVERIFIED")
		}
		// The Host publication has its own peer group and no incoming
		// propagation from writable input. A guest/service slave can have
		// a different local peer group.
		if host && (!m.shared || m.slave) {
			return errors.New("SHARES_VIEW_PROPAGATION_UNVERIFIED")
		}
	}
	return nil
}

func mountSnapshot() (string, error) {
	raw, err := os.ReadFile("/proc/self/mountinfo")
	return string(raw), err
}

// A submount may be a directory or a regular file. O_PATH pins the
// resolved object without opening its contents (or blocking on a FIFO).
// The existing no-symlink, beneath-root resolution contract is unchanged.
func openMountEntry(parent int, rel string) (int, uint32, error) {
	fd, err := unix.Openat2(parent, rel, &unix.OpenHow{
		Flags:   unix.O_PATH | unix.O_CLOEXEC,
		Resolve: safeResolve,
	})
	if err != nil {
		return -1, 0, err
	}
	var st unix.Stat_t
	if err = unix.Fstat(fd, &st); err != nil {
		unix.Close(fd)
		return -1, 0, err
	}
	kind := st.Mode & unix.S_IFMT
	if kind != unix.S_IFDIR && kind != unix.S_IFREG {
		unix.Close(fd)
		return -1, 0, errors.New("SHARES_SUBMOUNT_TYPE_UNSUPPORTED")
	}
	return fd, kind, nil
}

func observedChildren(raw, root string, parent int) (map[string]identity, error) {
	mounts, err := shareMounts(raw, root)
	if err != nil {
		return nil, err
	}
	out := map[string]identity{}
	for rel, m := range mounts {
		if rel == "." {
			continue
		}
		fd, _, err := openMountEntry(parent, rel)
		if err != nil {
			return nil, err
		}
		id, err := fileIdentity(fd)
		unix.Close(fd)
		if err != nil || id.mount != m.id {
			return nil, errors.New("SHARES_SUBMOUNT_CHANGED")
		}
		out[rel] = id
	}
	return out, nil
}

func sameObject(a, b identity) bool  { return a.dev == b.dev && a.ino == b.ino }
func under(path, parent string) bool { return strings.HasPrefix(path, parent+"/") }
func childOrder(m map[string]identity, reverse bool) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	slices.SortFunc(keys, func(a, b string) int {
		c := len(a) - len(b)
		if c == 0 {
			c = strings.Compare(a, b)
		}
		if reverse {
			return -c
		}
		return c
	})
	return keys
}

func (v View) childInventory(d directories, viewFD int) (map[string]identity, map[string]identity, error) {
	raw, err := mountSnapshot()
	if err != nil {
		return nil, nil, err
	}
	src, err := observedChildren(raw, v.Input(), d.source)
	if err != nil {
		return nil, nil, err
	}
	pub, err := observedChildren(raw, v.Published(), viewFD)
	return src, pub, err
}

func (v View) verifyCurrentChildren(d directories, viewFD int) error {
	src, pub, err := v.childInventory(d, viewFD)
	if err != nil {
		return err
	}
	for rel, id := range pub {
		if s, ok := src[rel]; !ok || !sameObject(s, id) {
			return errors.New("SHARES_STALE_SUBMOUNT_LINEAGE_UNVERIFIED")
		}
	}
	return nil
}

// Reconcile fixed directory and regular-file submounts. Each is cloned detached,
// made readonly/nosuid/nodev, then attached below the shared publication.
// Never propagate the original writable source mount. Parent-first attachment
// and child-first removal implement recursive trees without a writable window.
func (v View) syncChildren(d directories, viewFD int, known map[string]identity, withdraw bool) error {
	src, pub, err := v.childInventory(d, viewFD)
	if err != nil {
		return err
	}
	root, err := fileIdentity(viewFD)
	if err != nil {
		return err
	}
	remove := map[string]identity{}
	for rel, id := range pub {
		s, exists := src[rel]
		match := exists && sameObject(s, id)
		if match {
			known[rel] = id
		}
		if withdraw || !match {
			if known[rel] != id {
				return errors.New("SHARES_STALE_SUBMOUNT_LINEAGE_UNVERIFIED")
			}
			remove[rel] = id
		}
	}
	// A changed parent must be removed after all its mounted children.
	for rel, id := range pub {
		for parent := range remove {
			if under(rel, parent) {
				if known[rel] != id {
					return errors.New("SHARES_SUBMOUNT_LINEAGE_UNVERIFIED")
				}
				remove[rel] = id
				break
			}
		}
	}
	for _, rel := range childOrder(remove, true) {
		fd, _, err := openMountEntry(viewFD, rel)
		if err != nil {
			return err
		}
		id, err := fileIdentity(fd)
		unix.Close(fd)
		if err != nil || id != remove[rel] {
			return errors.New("SHARES_SUBMOUNT_CHANGED")
		}
		if err = unix.Unmount(filepath.Join(v.Published(), rel), 0); err != nil {
			return fmt.Errorf("SHARES_CHILD_WITHDRAW: %w", err)
		}
		delete(pub, rel)
		delete(known, rel)
	}
	if withdraw {
		return nil
	}
	for _, rel := range childOrder(src, false) {
		if _, exists := pub[rel]; exists {
			continue
		}
		source, sourceKind, err := openMountEntry(d.source, rel)
		if err != nil {
			return err
		}
		id, err := fileIdentity(source)
		if err != nil || id != src[rel] {
			unix.Close(source)
			return errors.New("SHARES_SOURCE_SUBMOUNT_CHANGED")
		}
		target, targetKind, err := openMountEntry(viewFD, rel)
		if err != nil {
			unix.Close(source)
			return err
		}
		targetID, err := fileIdentity(target)
		parentID := root.mount
		for p := filepath.Dir(rel); p != "."; p = filepath.Dir(p) {
			if x, ok := pub[p]; ok {
				parentID = x.mount
				break
			}
		}
		if err != nil || targetKind != sourceKind || targetID.mount != parentID {
			unix.Close(source)
			unix.Close(target)
			return errors.New("SHARES_SUBMOUNT_TARGET_CHANGED")
		}
		tree, err := cloneReadonlyMount(source, false)
		unix.Close(source)
		if err != nil {
			unix.Close(target)
			return err
		}
		newID, err := fileIdentity(tree)
		if err == nil && !sameObject(newID, id) {
			err = errors.New("SHARES_SUBMOUNT_CLONE_CHANGED")
		}
		if err == nil {
			err = unix.MoveMount(tree, "", target, "", unix.MOVE_MOUNT_F_EMPTY_PATH|unix.MOVE_MOUNT_T_EMPTY_PATH)
		}
		unix.Close(target)
		if err == nil {
			known[rel] = newID
		}
		unix.Close(tree)
		if err != nil {
			return fmt.Errorf("SHARES_CHILD_PUBLICATION: %w", err)
		}
		// Prove the attached mount and flags before accepting it.
		raw, err := mountSnapshot()
		if err != nil {
			return err
		}
		if err = verifyShareMounts(raw, v.Published(), root.mount, true); err != nil {
			return err
		}
		current, err := observedChildren(raw, v.Published(), viewFD)
		if err != nil || current[rel] != newID {
			return errors.New("SHARES_CHILD_POSTSTATE_UNVERIFIED")
		}
		pub[rel] = newID
	}
	// Reobserve the source and publication to detect concurrent changes.
	actual, published, err := v.childInventory(d, viewFD)
	if err != nil {
		return err
	}
	if len(actual) != len(published) {
		return errors.New("SHARES_CHILD_INVENTORY_CHANGED")
	}
	for rel, id := range actual {
		if p, ok := published[rel]; !ok || !sameObject(id, p) {
			return errors.New("SHARES_CHILD_INVENTORY_CHANGED")
		}
	}
	raw, err := mountSnapshot()
	if err != nil {
		return err
	}
	return verifyShareMounts(raw, v.Published(), root.mount, true)
}

func (v View) reconcileChildren(known map[string]identity) error {
	d, err := v.open(false)
	if err != nil {
		return err
	}
	defer d.close()
	fd, mounted, err := v.check(d)
	if err != nil {
		return err
	}
	defer unix.Close(fd)
	if !mounted {
		return errors.New("SHARES_VIEW_NOT_PUBLISHED")
	}
	return v.syncChildren(d, fd, known, false)
}

// The existing Root lifecycle service observes mount changes. No new public
// mutation endpoint or arbitrary Host-path input is introduced. In-memory
// mount IDs authorize removal during this service lifetime. After restart,
// only a current exact source/view match can be adopted; an unmatched stale
// child fails closed instead of unmounting a foreign mount.
func WatchViews(ctx context.Context, authorize func([]string) error) {
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	known := map[string]map[string]identity{}
	last, lastError := "", ""
	for {
		raw, err := mountSnapshot()
		if err == nil && raw != last {
			names, e := checkedViews(hostlayout.V2SharesDir, authorize)
			err = e
			if err == nil {
				for _, name := range names {
					if known[name] == nil {
						known[name] = map[string]identity{}
					}
					v, e := ForBox(name)
					if e == nil {
						e = v.reconcileChildren(known[name])
					}
					if e != nil {
						err = e
						break
					}
				}
				if err == nil {
					for name := range known {
						if !slices.Contains(names, name) {
							delete(known, name)
						}
					}
					last = raw
				}
			}
		}
		if err != nil && ctx.Err() == nil {
			if err.Error() != lastError {
				fmt.Fprintln(os.Stderr, "SHARES_CHILD_SYNC_DEFERRED:", err)
			}
			lastError = err.Error()
		} else {
			lastError = ""
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}
