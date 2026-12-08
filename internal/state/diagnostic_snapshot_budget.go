package state

import (
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"golang.org/x/sys/unix"
)

// Budget is a conservative observation, not a reservation. Preserve most
// available tmpfs and memory for the controller, concurrent readers and
// the private SQLite WAL index. Keep the former ceiling if memory accounting
// cannot be verified. The independent two-second copy deadline still applies.
func diagnosticCaptureBudget(fs unix.Statfs_t) int64 {
	if fs.Bsize <= 0 {
		return 0
	}
	free := int64(math.MaxInt64)
	if fs.Bavail <= uint64(math.MaxInt64)/uint64(fs.Bsize) {
		free = int64(fs.Bavail) * fs.Bsize
	}
	budget := free / 4
	available, ok := diagnosticAvailableMemory()
	if !ok {
		return min(budget, diagnosticFallbackBytes)
	}
	return min(budget, available/4)
}

func diagnosticAvailableMemory() (int64, bool) {
	raw, err := os.ReadFile("/proc/meminfo")
	if err != nil {
		return 0, false
	}
	var available int64
	found := false
	for _, line := range strings.Split(string(raw), "\n") {
		fields := strings.Fields(line)
		if len(fields) == 3 && fields[0] == "MemAvailable:" && fields[2] == "kB" {
			n, err := strconv.ParseInt(fields[1], 10, 64)
			if err != nil || n < 0 || n > math.MaxInt64/1024 {
				return 0, false
			}
			available, found = n*1024, true
			break
		}
	}
	if !found {
		return 0, false
	}
	// cgroup v2 only. Inspect the process's group and every visible ancestor,
	// not just the mount root (e.g. a systemd service with MemoryMax).
	const root = "/sys/fs/cgroup"
	var fs unix.Statfs_t
	if unix.Statfs(root, &fs) != nil || uint64(fs.Type) != 0x63677270 {
		return 0, false
	}
	raw, err = os.ReadFile("/proc/self/cgroup")
	if err != nil {
		return 0, false
	}
	group, ok := strings.CutPrefix(strings.TrimSpace(string(raw)), "0::")
	if !ok || !filepath.IsAbs(group) || filepath.Clean(group) != group || strings.ContainsAny(group, "\n\r") {
		return 0, false
	}
	return diagnosticCgroupHeadroom(root, group, available)
}

func diagnosticCgroupHeadroom(root, group string, available int64) (int64, bool) {
	for dir := filepath.Join(root, group); ; dir = filepath.Dir(dir) {
		current, ok := diagnosticMemoryValue(filepath.Join(dir, "memory.current"))
		// On a real unrestricted cgroup v2 root, memory.current/max/high
		// are absent. A non-root group must provide complete accounting.
		if !ok {
			if dir == root {
				_, e := os.Stat(filepath.Join(dir, "memory.current"))
				if os.IsNotExist(e) {
					_, maxErr := os.Stat(filepath.Join(dir, "memory.max"))
					_, highErr := os.Stat(filepath.Join(dir, "memory.high"))
					if os.IsNotExist(maxErr) && os.IsNotExist(highErr) {
						return available, true
					}
				}
			}
			return 0, false
		}
		if current < 0 {
			return 0, false
		}
		for _, file := range []string{"memory.max", "memory.high"} {
			limit, ok := diagnosticMemoryValue(filepath.Join(dir, file))
			if !ok {
				return 0, false
			}
			if limit >= 0 {
				available = min(available, max(0, limit-current))
			}
		}
		if dir == root {
			return available, true
		}
	}
}

func diagnosticMemoryValue(path string) (int64, bool) {
	raw, e := os.ReadFile(path)
	if e != nil {
		return 0, false
	}
	s := strings.TrimSpace(string(raw))
	if s == "max" {
		return -1, true
	}
	n, e := strconv.ParseInt(s, 10, 64)
	return n, e == nil && n >= 0
}

// A stopped-retirement copy is disk-backed and has a separate bound.
// Reserve at least three quarters of currently available filesystem space
// for WAL reconstruction, concurrent users and the retained archive.
const retirementCaptureMaxBytes int64 = 1 << 30

func retirementCaptureBudget(fs unix.Statfs_t) int64 {
	if fs.Bsize <= 0 {
		return 0
	}
	free := int64(math.MaxInt64)
	if fs.Bavail <= uint64(math.MaxInt64)/uint64(fs.Bsize) {
		free = int64(fs.Bavail) * fs.Bsize
	}
	return min(retirementCaptureMaxBytes, free/4)
}
