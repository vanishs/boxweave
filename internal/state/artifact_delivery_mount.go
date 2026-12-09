package state

import (
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"golang.org/x/sys/unix"
)

type deliveryMount struct {
	device, root, point, fs string
}

func deliveryMountByID(raw string, id uint64) (deliveryMount, bool) {
	var found deliveryMount
	count := 0
	decode := strings.NewReplacer("\\040", " ", "\\011", "\t", "\\012", "\n", "\\134", "\\")
	for _, line := range strings.Split(raw, "\n") {
		fields := strings.Fields(line)
		if len(fields) < 10 {
			continue
		}
		got, e := strconv.ParseUint(fields[0], 10, 64)
		if e != nil || got != id {
			continue
		}
		count++
		sep := -1
		for i := 6; i < len(fields); i++ {
			if fields[i] == "-" {
				sep = i
				break
			}
		}
		if sep < 6 || sep+3 >= len(fields) {
			return deliveryMount{}, false
		}
		found = deliveryMount{fields[2], decode.Replace(fields[3]), decode.Replace(fields[4]), fields[sep+1]}
	}
	return found, count == 1 && filepath.IsAbs(found.root) && filepath.IsAbs(found.point)
}

// ProtectSystem=strict uses a self bind for a ReadWritePaths exception.
// Permit only that exact canonical directory on the parent's filesystem,
// never a bind to an alternative directory or a nested mount.
func deliverySelfBindMatches(raw string, parentID, rootID uint64, path string) bool {
	if parentID == rootID {
		return false
	}
	parent, ok := deliveryMountByID(raw, parentID)
	if !ok {
		return false
	}
	root, ok := deliveryMountByID(raw, rootID)
	if !ok {
		return false
	}
	rel, e := filepath.Rel(parent.point, path)
	if e != nil || rel == "." || rel == ".." || strings.HasPrefix(rel, "../") {
		return false
	}
	return root.point == path && root.device == parent.device && root.fs == parent.fs && root.root == filepath.Join(parent.root, rel)
}

func verifiedDeliverySelfBind(parent, root *os.File, path string) bool {
	if path != LocalArtifactDeliveryDirectory {
		return false
	}
	var a, b unix.Statx_t
	for _, x := range []struct {
		f *os.File
		s *unix.Statx_t
	}{{parent, &a}, {root, &b}} {
		if unix.Statx(int(x.f.Fd()), "", unix.AT_EMPTY_PATH, unix.STATX_MNT_ID, x.s) != nil || x.s.Mask&unix.STATX_MNT_ID == 0 {
			return false
		}
	}
	f, e := os.Open("/proc/self/mountinfo")
	if e != nil {
		return false
	}
	defer f.Close()
	raw, e := io.ReadAll(io.LimitReader(f, (1<<20)+1))
	return e == nil && len(raw) <= 1<<20 && deliverySelfBindMatches(string(raw), a.Mnt_id, b.Mnt_id, path)
}
