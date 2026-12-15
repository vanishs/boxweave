package install

import (
	"errors"
	"os"
	"path/filepath"

	"github.com/vanishs/boxweave/internal/hostlayout"
	"golang.org/x/sys/unix"
)

// The staging name is fixed and outside the root being replaced. The
// coordinator must retain its legacy fence until all steps have settled.
const forwardLayoutStateStage = "/var/lib/boxweave-layout-v1-state-stage"

// A small cold preimage for the one supported upgrade direction. No
// caller-provided paths are persisted. Step denotes the next effect, not
// a claim that an effect has occurred. Persist the entire original before
// calling advanceForwardLayoutSequence, and persist each next step before
// allowing the following effect.
type forwardLayoutSequence struct {
	State    forwardLayoutMoveIdentity `json:"state"`
	Home     forwardLayoutMoveIdentity `json:"home"`
	Delivery forwardLayoutMoveIdentity `json:"delivery"`
	Scoped   forwardLayoutMoveIdentity `json:"scoped"`
	Step     int                       `json:"step"`
}

const forwardLayoutSequenceDone = 7

// Private test seam; production always uses the fixed paths below.
type forwardLayoutSequencePaths struct {
	oldState, stage, oldHome, oldDelivery, oldScoped string
	root, state, home, delivery, scoped              string
}

func installedForwardLayoutSequencePaths() forwardLayoutSequencePaths {
	return forwardLayoutSequencePaths{
		hostlayout.V1StateDir, forwardLayoutStateStage, hostlayout.V1HomeDir,
		hostlayout.V1DeliveryDir, hostlayout.V1ScopedDir, hostlayout.V2Root,
		hostlayout.V2StateDir, hostlayout.V2HomeDir, hostlayout.V2DeliveryDir,
		hostlayout.V2ScopedDir,
	}
}

func (s forwardLayoutSequence) valid(uid, gid uint32) bool {
	if s.Step < 0 || s.Step > forwardLayoutSequenceDone {
		return false
	}
	seen := map[forwardLayoutMoveIdentity]bool{}
	for i, id := range []forwardLayoutMoveIdentity{s.State, s.Home, s.Delivery, s.Scoped} {
		u, g := uid, gid
		if i == 3 {
			u, g = 0, 0
		}
		if id.Inode == 0 || id.UID != u || id.GID != g || !forwardLayoutSequenceMode(i, id.Mode) || seen[id] {
			return false
		}
		seen[id] = true
	}
	return true
}

// v1 used the distribution useradd defaults for HOME. Accept the
// ordinary private/traversable modes, never a group/other-writable home.
func forwardLayoutSequenceMode(index int, mode uint16) bool {
	return mode == unix.S_IFDIR|0700 || index == 1 && (mode == unix.S_IFDIR|0750 || mode == unix.S_IFDIR|0755)
}

// Require all sources on the same mount as the future v2 root, and no
// existing temporary endpoint, before any move. In particular a separate
// /home mount is not discovered halfway through activation.
func captureForwardLayoutSequence(p forwardLayoutSequencePaths, uid, gid, owner uint32) (forwardLayoutSequence, error) {
	var s forwardLayoutSequence
	parent, mount, err := forwardLayoutMoveParent(p.stage, owner)
	if err != nil {
		return s, err
	}
	defer parent.Close()
	if _, exists, e := forwardLayoutMoveLeaf(parent, filepath.Base(p.stage), mount); e != nil || exists {
		return s, errors.New("LAYOUT_MOVE_STAGE_CONFLICT")
	}
	for i, entry := range []struct {
		path string
		id   *forwardLayoutMoveIdentity
	}{{p.oldState, &s.State}, {p.oldHome, &s.Home}, {p.oldDelivery, &s.Delivery}, {p.oldScoped, &s.Scoped}} {
		f, sourceMount, e := forwardLayoutMoveParent(entry.path, owner)
		if e != nil {
			return s, e
		}
		f.Close()
		if sourceMount != mount {
			return s, errors.New("LAYOUT_MOVE_CROSS_MOUNT_UNSUPPORTED")
		}
		u, g := uid, gid
		if i == 3 {
			u, g = 0, 0
		}
		mode := uint16(0700)
		if i == 1 {
			f, sourceMount, e := forwardLayoutMoveParent(entry.path, owner)
			if e != nil {
				return s, e
			}
			id, present, e := forwardLayoutMoveLeaf(f, filepath.Base(entry.path), sourceMount)
			f.Close()
			if e != nil || !present || !forwardLayoutSequenceMode(i, id.Mode) {
				return s, errors.New("LAYOUT_MOVE_HOME_AUTHORITY_UNVERIFIED")
			}
			mode = id.Mode & 0777
		}
		*entry.id, e = captureForwardLayoutMove(entry.path, owner, u, g, mode)
		if e != nil {
			return s, e
		}
	}
	if !s.valid(uid, gid) {
		return s, errors.New("LAYOUT_MOVE_ORIGINAL_UNVERIFIED")
	}
	return s, nil
}

// Reconcile each recorded effect, then save its successor. A failed save
// leaves the caller's in-memory original unchanged, and repeating that
// exact step independently verifies and syncs both endpoints.
func advanceForwardLayoutSequence(p forwardLayoutSequencePaths, s *forwardLayoutSequence, uid, gid, owner uint32, prepareRoot func() error, persist func(forwardLayoutSequence) error) error {
	if !s.valid(uid, gid) {
		return errors.New("LAYOUT_MOVE_ORIGINAL_UNVERIFIED")
	}
	for s.Step < forwardLayoutSequenceDone {
		var err error
		switch s.Step {
		case 0:
			err = reconcileForwardLayoutMove(p.oldState, p.stage, s.State, owner)
		case 1:
			// prepareRoot is the existing no-replace root preparation;
			// the legacy state inode is already durably staged.
			err = prepareRoot()
		case 2:
			err = reconcileForwardLayoutMove(p.stage, p.state, s.State, owner)
		case 3:
			err = reconcileForwardLayoutMove(p.oldHome, p.home, s.Home, owner)
		case 4:
			err = reconcileForwardLayoutMove(p.oldDelivery, p.delivery, s.Delivery, owner)
		case 5:
			err = reconcileForwardLayoutMove(p.oldScoped, p.scoped, s.Scoped, owner)
		case 6:
			err = tightenForwardLayoutHome(p.home, s.Home, owner)
		}
		if err != nil {
			return err
		}
		next := *s
		next.Step++
		if err = persist(next); err != nil {
			return err
		}
		*s = next
	}
	// Completion must independently reobserve all target identities;
	// a recorded step is not sufficient proof of a live endpoint.
	for i, entry := range []struct {
		path string
		id   forwardLayoutMoveIdentity
	}{{p.state, s.State}, {p.home, s.Home}, {p.delivery, s.Delivery}, {p.scoped, s.Scoped}} {
		u, g := uid, gid
		if i == 3 {
			u, g = 0, 0
		}
		got, err := captureForwardLayoutMove(entry.path, owner, u, g, 0700)
		expected := entry.id
		if i == 1 {
			expected.Mode = unix.S_IFDIR | 0700
		}
		if err != nil || got != expected {
			return errors.New("LAYOUT_MOVE_POSTIMAGE_UNVERIFIED")
		}
	}
	for _, path := range []string{p.stage, p.oldHome, p.oldDelivery, p.oldScoped} {
		if _, err := os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
			return errors.New("LAYOUT_MOVE_SOURCE_STILL_PRESENT_OR_UNVERIFIED")
		}
	}
	return nil
}

// The final HOME permission change is a separate replayable step. Only
// the original directory inode, either at its original mode or at the
// exact target mode, is accepted. Never chmod an arbitrary replacement.
func tightenForwardLayoutHome(path string, original forwardLayoutMoveIdentity, owner uint32) error {
	if !forwardLayoutSequenceMode(1, original.Mode) {
		return errors.New("LAYOUT_MOVE_HOME_AUTHORITY_UNVERIFIED")
	}
	return reconcileForwardLayoutDirectoryMode(path, original, 0700, owner)
}

// An explicitly reviewed mode change is its own replayable effect. Both
// identities are identical except for mode. A new layout may use this
// small primitive in either direction, without accepting arbitrary chmod,
// recursive ownership changes, or a replacement inode. Only private
// target modes are supported here.
func reconcileForwardLayoutDirectoryMode(path string, original forwardLayoutMoveIdentity, targetMode uint16, owner uint32) error {
	if original.Inode == 0 ||
		(!forwardLayoutSequenceMode(1, original.Mode) && original.Mode != unix.S_IFDIR|0500) ||
		(targetMode != 0700 && targetMode != 0500) ||
		targetMode == 0500 && original.Mode != unix.S_IFDIR|0700 && original.Mode != unix.S_IFDIR|0500 {
		return errors.New("LAYOUT_MOVE_MODE_UNVERIFIED")
	}
	parent, mount, err := forwardLayoutMoveParent(path, owner)
	if err != nil {
		return err
	}
	defer parent.Close()
	fd, err := unix.Openat2(int(parent.Fd()), filepath.Base(path), &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV,
	})
	if err != nil {
		return err
	}
	f := os.NewFile(uintptr(fd), path)
	defer f.Close()
	target := original
	target.Mode = unix.S_IFDIR | targetMode
	before, observedMount, err := forwardLayoutStat(fd, "", unix.AT_EMPTY_PATH)
	if err != nil || observedMount != mount || before != original && before != target {
		return errors.New("LAYOUT_MOVE_MODE_IDENTITY_CHANGED")
	}
	if before != target {
		if err = f.Chmod(os.FileMode(targetMode)); err != nil {
			return err
		}
	}
	if err = errors.Join(f.Sync(), parent.Sync()); err != nil {
		return err
	}
	after, present, err := forwardLayoutMoveLeaf(parent, filepath.Base(path), mount)
	if err != nil || !present || after != target {
		return errors.New("LAYOUT_MOVE_MODE_POSTIMAGE_UNVERIFIED")
	}
	return nil
}
