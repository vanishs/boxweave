package hostlayout

import (
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"golang.org/x/sys/unix"
)

type endpointMount struct{ device, root, point, fs, options string }

func endpointMountByID(raw string, id uint64) (endpointMount, bool) {
	var found endpointMount
	count := 0
	decode := strings.NewReplacer("\\040", " ", "\\011", "\t", "\\012", "\n", "\\134", "\\")
	for _, line := range strings.Split(raw, "\n") {
		f := strings.Fields(line)
		if len(f) < 10 {
			continue
		}
		n, e := strconv.ParseUint(f[0], 10, 64)
		if e != nil || n != id {
			continue
		}
		count++
		sep := 6
		for sep < len(f) && f[sep] != "-" {
			sep++
		}
		if sep+3 >= len(f) {
			return endpointMount{}, false
		}
		found = endpointMount{f[2], decode.Replace(f[3]), decode.Replace(f[4]), f[sep+1], f[5]}
	}
	return found, count == 1 && filepath.IsAbs(found.root) && filepath.IsAbs(found.point)
}

func endpointSelfBindMatches(raw string, parentID, childID uint64, path string) bool {
	if parentID == childID {
		return false
	}
	a, ok := endpointMountByID(raw, parentID)
	if !ok {
		return false
	}
	b, ok := endpointMountByID(raw, childID)
	if !ok {
		return false
	}
	rel, e := filepath.Rel(a.point, path)
	if e != nil || rel == "." || rel == ".." || strings.HasPrefix(rel, "../") {
		return false
	}
	return b.point == path && b.device == a.device && b.fs == a.fs && b.root == filepath.Join(a.root, rel) && strings.Contains(","+b.options+",", ",rw,")
}

func verifiedEndpointSelfBind(parent, child int, path string) bool {
	var a, b unix.Statx_t
	for _, v := range []struct {
		fd int
		st *unix.Statx_t
	}{{parent, &a}, {child, &b}} {
		if unix.Statx(v.fd, "", unix.AT_EMPTY_PATH, unix.STATX_MNT_ID, v.st) != nil || v.st.Mask&unix.STATX_MNT_ID == 0 {
			return false
		}
	}
	f, e := os.Open("/proc/self/mountinfo")
	if e != nil {
		return false
	}
	defer f.Close()
	raw, e := io.ReadAll(io.LimitReader(f, (1<<20)+1))
	return e == nil && len(raw) <= 1<<20 && endpointSelfBindMatches(string(raw), a.Mnt_id, b.Mnt_id, path)
}
