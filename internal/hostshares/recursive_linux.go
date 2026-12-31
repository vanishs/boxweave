package hostshares

import (
	"fmt"

	"golang.org/x/sys/unix"
)

// cloneReadonlyMount prepares a detached, private mount tree. Recursive
// clones include existing descendants, and flags must apply to every
// cloned mount before any MoveMount makes it accessible. Setting readonly
// only on the root does not protect descendants. A recursive snapshot
// is not a subscription to future mount events.
//
// The caller owns the returned descriptor, controls its attachment target,
// verifies the actual topology after attachment, and must never attach a
// tree on failure. This primitive grants no native disk or path authority.
func cloneReadonlyMount(source int, recursive bool) (int, error) {
	return cloneShareMount(source, recursive, false)
}

func cloneShareMount(source int, recursive, writable bool) (int, error) {
	attrs := uint64(unix.MOUNT_ATTR_NOSUID | unix.MOUNT_ATTR_NODEV)
	if writable {
		if recursive {
			return -1, fmt.Errorf("SHARES_RECURSIVE_WRITE_REFUSED")
		}
	} else {
		attrs |= unix.MOUNT_ATTR_RDONLY
	}
	flags := uint(unix.OPEN_TREE_CLONE | unix.OPEN_TREE_CLOEXEC | unix.AT_EMPTY_PATH)
	attrFlags := uint(unix.AT_EMPTY_PATH)
	if recursive {
		flags |= unix.AT_RECURSIVE
		attrFlags |= unix.AT_RECURSIVE
	}
	tree, err := unix.OpenTree(source, "", flags)
	if err != nil {
		return -1, fmt.Errorf("SHARES_DETACHED_CLONE: %w", err)
	}
	if err = unix.MountSetattr(tree, "", attrFlags, &unix.MountAttr{
		Attr_set:    attrs,
		Propagation: unix.MS_PRIVATE,
	}); err != nil {
		unix.Close(tree)
		return -1, fmt.Errorf("SHARES_DETACHED_READONLY: %w", err)
	}
	// Never clear a source readonly flag to satisfy a write grant.
	if writable {
		var fs unix.Statfs_t
		if unix.Fstatfs(tree, &fs) != nil || int64(fs.Flags)&unix.ST_RDONLY != 0 {
			unix.Close(tree)
			return -1, fmt.Errorf("SHARES_SOURCE_NOT_WRITABLE")
		}
	}
	return tree, nil
}
