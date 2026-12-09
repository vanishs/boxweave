package state

import (
	"context"
	"errors"
	"io"
	"os"
	"strings"
	"time"

	"golang.org/x/sys/unix"
)

// A single per-Host budget shared by the CLI and daemon. Count both
// published files and retained crash partials; neither is auto-removed.
const DeliveryMaxBytes int64 = 1 << 30
const DeliveryMaxFiles = 128
const deliveryMaxDirectories = 32
const deliveryMaxDepth = 4

var ErrLocalArtifactResidueUnconfirmed = errors.New("local delivery staging residue unconfirmed")

func validDeliveryComponent(s string) bool {
	if len(s) == 0 || len(s) > 96 || s[0] == '.' {
		return false
	}
	for _, c := range s {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '-' || c == '_' || c == '.') {
			return false
		}
	}
	return true
}

func validDeliveryTarget(subdir, name string) bool {
	if name != "" && !validDeliveryComponent(name) {
		return false
	}
	if subdir == "" {
		return true
	}
	parts := strings.Split(subdir, "/")
	if len(parts) > deliveryMaxDepth {
		return false
	}
	for _, p := range parts {
		if !validDeliveryComponent(p) {
			return false
		}
	}
	return true
}

func lockDeliveryRoot(ctx context.Context, root *os.File) error {
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		err := unix.Flock(int(root.Fd()), unix.LOCK_EX|unix.LOCK_NB)
		if err == nil {
			return nil
		}
		if !errors.Is(err, unix.EWOULDBLOCK) && !errors.Is(err, unix.EINTR) {
			return err
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(25 * time.Millisecond):
		}
	}
}

func openDeliverySubdirectory(root *os.File, subdir string) (*os.File, error) {
	if !validDeliveryTarget(subdir, "") {
		return nil, ErrInvalid
	}
	if subdir == "" {
		subdir = "."
	}
	fd, err := unix.Openat2(int(root.Fd()), subdir, &unix.OpenHow{
		Flags:   unix.O_RDONLY | unix.O_DIRECTORY | unix.O_CLOEXEC,
		Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV,
	})
	if err != nil {
		return nil, err
	}
	f := os.NewFile(uintptr(fd), "delivery-subdirectory")
	info, err := f.Stat()
	if err != nil || !validPrivateStageDirectory(info) || info.Mode()&(os.ModeSetuid|os.ModeSetgid|os.ModeSticky) != 0 {
		f.Close()
		return nil, ErrState
	}
	// Intermediate directories are also checked by the bounded tree scan.
	return f, nil
}

func checkDeliveryCapacity(root *os.File, requested int64) error {
	if requested < 0 || requested > TransferMaxBytes {
		return ErrInvalid
	}
	var used int64
	files, dirs := 0, 0
	var scan func(*os.File, int) error
	scan = func(dir *os.File, depth int) error {
		if depth > deliveryMaxDepth {
			return ErrStageReservationCapacity
		}
		// One extra entry detects excess without unbounded allocation.
		entries, err := dir.ReadDir(DeliveryMaxFiles + deliveryMaxDirectories + 1)
		if err != nil && !errors.Is(err, io.EOF) {
			return err
		}
		if len(entries) > DeliveryMaxFiles+deliveryMaxDirectories {
			return ErrStageReservationCapacity
		}
		for _, entry := range entries {
			var st unix.Stat_t
			if err := unix.Fstatat(int(dir.Fd()), entry.Name(), &st, unix.AT_SYMLINK_NOFOLLOW); err != nil {
				return err
			}
			if st.Uid != uint32(os.Geteuid()) {
				return ErrState
			}
			switch st.Mode & unix.S_IFMT {
			case unix.S_IFDIR:
				dirs++
				if dirs > deliveryMaxDirectories {
					return ErrStageReservationCapacity
				}
				child, err := openDeliverySubdirectory(dir, entry.Name())
				if err != nil {
					return err
				}
				err = scan(child, depth+1)
				child.Close()
				if err != nil {
					return err
				}
			case unix.S_IFREG:
				files++
				if st.Nlink != 1 || st.Size < 0 || st.Mode&07777 != 0600 {
					return ErrState
				}
				// Reject file mount aliases too, even when st_dev matches.
				fd, err := unix.Openat2(int(dir.Fd()), entry.Name(), &unix.OpenHow{Flags: unix.O_PATH | unix.O_CLOEXEC, Resolve: unix.RESOLVE_BENEATH | unix.RESOLVE_NO_SYMLINKS | unix.RESOLVE_NO_XDEV})
				if err != nil {
					return err
				}
				var pinned unix.Stat_t
				err = unix.Fstat(fd, &pinned)
				unix.Close(fd)
				if err != nil || pinned.Dev != st.Dev || pinned.Ino != st.Ino {
					return ErrState
				}
				if files >= DeliveryMaxFiles || st.Size > DeliveryMaxBytes-used {
					return ErrStageReservationCapacity
				}
				used += st.Size
			default:
				return ErrState
			}
		}
		return nil
	}
	copy, err := openDeliverySubdirectory(root, "")
	if err != nil {
		return err
	}
	defer copy.Close()
	if err = scan(copy, 0); err != nil {
		return err
	}
	if requested > DeliveryMaxBytes-used {
		return ErrStageReservationCapacity
	}
	free, err := stageFileSpace(root)
	if err != nil {
		return err
	}
	return stageSpaceFits(free, requested)
}
