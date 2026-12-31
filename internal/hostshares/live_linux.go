package hostshares

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"

	"golang.org/x/sys/unix"
)

type shareMount struct {
	id      uint64
	shared  uint64
	slave   bool
	options string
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
			if value, ok := strings.CutPrefix(flag, "shared:"); ok {
				group, err := strconv.ParseUint(value, 10, 64)
				if err != nil || group == 0 || m.shared != 0 {
					return nil, errors.New("SHARES_VIEW_PEER_GROUP_INVALID")
				}
				m.shared = group
			}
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
	groups := map[uint64]bool{}
	for rel, m := range mounts {
		flags := strings.Split(m.options, ",")
		if slices.Contains(flags, "rw") {
			if slices.Contains(flags, "ro") || !slices.Contains(flags, "nosuid") || !slices.Contains(flags, "nodev") {
				return errors.New("SHARES_VIEW_FLAGS_UNVERIFIED")
			}
			if err := verifyWriteGrant(root, rel, m); err != nil {
				return err
			}
			for other := range mounts {
				if strings.HasPrefix(other, rel+"/") {
					return errors.New("SHARES_WRITE_NESTING_REFUSED")
				}
			}
		} else if !readonlyMount(m) {
			return errors.New("SHARES_VIEW_FLAGS_UNVERIFIED")
		}
		// The Host publication has its own peer group and no incoming
		// propagation from writable input. A guest/service slave can have
		// a different local peer group.
		if host {
			if m.shared == 0 || m.slave {
				return errors.New("SHARES_VIEW_PROPAGATION_UNVERIFIED")
			}
			if groups[m.shared] {
				return errors.New("SHARES_VIEW_PEER_GROUP_COLLISION")
			}
			groups[m.shared] = true
		}
	}
	if !host {
		return nil
	}
	// Each publication must be the sole peer in the Host mount
	// namespace. An alias outside the fixed view could propagate mounts
	// back into it despite the view being readonly. Slaves are allowed.
	counts := map[uint64]int{}
	for _, line := range strings.Split(raw, "\n") {
		if line == "" {
			continue
		}
		f := strings.Fields(line)
		if len(f) < 7 {
			return errors.New("SHARES_MOUNTINFO_MALFORMED")
		}
		for _, flag := range f[6:] {
			if flag == "-" {
				break
			}
			if value, ok := strings.CutPrefix(flag, "shared:"); ok {
				group, err := strconv.ParseUint(value, 10, 64)
				if err != nil || group == 0 {
					return errors.New("SHARES_VIEW_PEER_GROUP_INVALID")
				}
				if groups[group] {
					counts[group]++
					if counts[group] != 1 {
						return errors.New("SHARES_VIEW_PEER_GROUP_COLLISION")
					}
				}
			}
		}
	}
	for group := range groups {
		if counts[group] != 1 {
			return errors.New("SHARES_VIEW_PEER_GROUP_UNVERIFIED")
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

func sameObject(a, b identity) bool { return a.dev == b.dev && a.ino == b.ino }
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

func (v View) childInventory(d directories, viewFD int) (map[string]identity, map[string]identity, map[string]bool, error) {
	raw, err := mountSnapshot()
	if err != nil {
		return nil, nil, nil, err
	}
	src, writes, err := v.sources(raw, d)
	if err != nil {
		return nil, nil, nil, err
	}
	pub, err := observedChildren(raw, v.Published(), viewFD)
	if err != nil {
		return nil, nil, nil, err
	}
	mounts, err := shareMounts(raw, v.Published())
	if err != nil {
		return nil, nil, nil, err
	}
	for name, id := range pub {
		if s, ok := src[name]; ok && sameObject(s, id) && writes[name] == readonlyMount(mounts[name]) {
			return nil, nil, nil, errors.New("SHARES_CHILD_MODE_CHANGED")
		}
	}
	return src, pub, writes, nil
}

func (v View) verifyCurrentChildren(d directories, viewFD int, complete bool) error {
	src, pub, _, err := v.childInventory(d, viewFD)
	if err != nil {
		return err
	}
	for rel, id := range pub {
		if s, ok := src[rel]; !ok || !sameObject(s, id) {
			return errors.New("SHARES_STALE_SUBMOUNT_LINEAGE_UNVERIFIED")
		}
	}
	if complete && len(src) != len(pub) {
		return errors.New("SHARES_CHILD_SYNC_PENDING")
	}
	return nil
}

// Reconcile fixed directory and regular-file submounts. Each is cloned detached,
// made nosuid/nodev and readonly unless explicitly granted, then attached below the shared publication.
// Never propagate the original writable source mount. Parent-first attachment
// and child-first removal implement recursive trees without a writable window.
func (v View) syncChildren(d directories, viewFD int, known map[string]identity, withdraw bool) error {
	src, pub, writes, inventoryErr := v.childInventory(d, viewFD)
	if inventoryErr != nil {
		// A bad input must not pin a previously writable publication.
		// Retire only journal-proven writable mounts. Leave RO untouched
		// unless the whole generation is being withdrawn.
		raw, e := mountSnapshot()
		if e != nil {
			return e
		}
		pub, e = observedChildren(raw, v.Published(), viewFD)
		if e != nil {
			return e
		}
		mounts, e := shareMounts(raw, v.Published())
		if e != nil {
			return e
		}
		src = map[string]identity{}
		for name, id := range pub {
			if readonlyMount(mounts[name]) && !withdraw {
				src[name] = id
			}
		}
	}
	root, err := fileIdentity(viewFD)
	if err != nil {
		return err
	}
	// No child publication is possible without a non-reusable identity.
	// Older kernels can still use ordinary files in the empty root view.
	if root.unique == 0 && len(src) == 0 && len(pub) == 0 {
		clear(known)
		return inventoryErr
	}
	journal, err := v.openChildJournal(d, root)
	if err != nil {
		return err
	}
	defer journal.close()
	if inventoryErr != nil {
		for name, id := range pub {
			if journal.record.Children[name] != proofFor(id) {
				return inventoryErr
			}
		}
	}
	if err = journal.reconcileKnown(src, pub, known); err != nil {
		return err
	}
	remove := map[string]identity{}
	for rel, id := range pub {
		s, exists := src[rel]
		match := exists && sameObject(s, id)
		if withdraw || !match {
			if known[rel] != id {
				return errors.New("SHARES_STALE_SUBMOUNT_LINEAGE_UNVERIFIED")
			}
			remove[rel] = id
		}
	}
	// A changed parent must be removed after all its mounted children.
	// Walk only path ancestors instead of comparing every pair of mounts.
	for rel, id := range pub {
		for parent := filepath.Dir(rel); parent != "."; parent = filepath.Dir(parent) {
			if _, changed := remove[parent]; changed {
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
		var buf [64]byte
		n, e := unix.Fgetxattr(d.source, witnessKey(rel), buf[:])
		wasWrite := e == nil && string(buf[:n]) == witnessValue(id)
		if err = unix.Unmount(filepath.Join(v.Published(), rel), 0); err != nil {
			return fmt.Errorf("SHARES_CHILD_WITHDRAW: %w", err)
		}
		if wasWrite {
			if err = placeholder(d.source, rel, 0, "remove"); err != nil {
				return err
			}
			if err = unix.Fremovexattr(d.source, witnessKey(rel)); err != nil {
				return err
			}
		}
		delete(pub, rel)
		delete(known, rel)
		delete(journal.record.Children, rel)
		if err = journal.store(); err != nil {
			return err
		}
	}
	if withdraw {
		return nil
	}
	if inventoryErr != nil {
		return inventoryErr
	}
	for _, rel := range childOrder(src, false) {
		if _, exists := pub[rel]; exists {
			continue
		}
		parent := d.source
		if writes[rel] {
			parent = d.rw
		}
		source, sourceKind, err := openMountEntry(parent, rel)
		if err != nil {
			return err
		}
		id, err := fileIdentity(source)
		if err != nil || id != src[rel] {
			unix.Close(source)
			return errors.New("SHARES_SOURCE_SUBMOUNT_CHANGED")
		}
		if writes[rel] {
			if err = placeholder(d.source, rel, sourceKind, "create"); err == nil {
				err = unix.Fsetxattr(d.source, witnessKey(rel), []byte(witnessValue(id)), 0)
			}
			if err != nil {
				unix.Close(source)
				return err
			}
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
		tree, err := cloneShareMount(source, false, writes[rel])
		unix.Close(source)
		if err != nil {
			unix.Close(target)
			return err
		}
		newID, err := fileIdentity(tree)
		if err == nil && (!sameObject(newID, id) || newID.unique == 0) {
			err = errors.New("SHARES_SUBMOUNT_CLONE_CHANGED")
		}
		if err == nil {
			// Record the exact detached mount before the native effect.
			// On lost acknowledgement a new process can prove its identity
			// or absence without replaying an uncertain unmount.
			journal.record.Children[rel] = proofFor(newID)
			err = journal.store()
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
		// Reopen only the new entry here. The complete pinned inventory
		// is compared once after the batch; flags remain checked above.
		fd, _, err := openMountEntry(viewFD, rel)
		if err != nil {
			return err
		}
		attached, err := fileIdentity(fd)
		unix.Close(fd)
		if err != nil || attached != newID {
			return errors.New("SHARES_CHILD_POSTSTATE_UNVERIFIED")
		}
		pub[rel] = newID
	}
	// Reobserve the source and publication to detect concurrent changes.
	actual, published, _, err := v.childInventory(d, viewFD)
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
