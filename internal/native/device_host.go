package native

import (
	"bufio"
	"bytes"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"syscall"
)

// Protect both default routes and all lower interfaces (including VLAN,
// bridge and bond dependencies). A disappeared interface invalidates the read.
func ObservedManagementParents(bridge string) (map[string]bool, error) {
	return observedManagementParents(bridge, os.ReadFile, os.ReadDir)
}

func observedManagementParents(bridge string, readFile func(string) ([]byte, error), readDir func(string) ([]os.DirEntry, error)) (map[string]bool, error) {
	blocked := map[string]bool{}
	var visit func(string) error
	visit = func(name string) error {
		if blocked[name] {
			return nil
		}
		if name == "" || name == "." || name == ".." || strings.Contains(name, "/") {
			return errDeviceObservation
		}
		blocked[name] = true
		entries, e := readDir(filepath.Join("/sys/class/net", name))
		if e != nil {
			return e
		}
		for _, entry := range entries {
			if lower, ok := strings.CutPrefix(entry.Name(), "lower_"); ok {
				if e := visit(lower); e != nil {
					return e
				}
			}
			if entry.Name() == "brif" {
				members, e := readDir(filepath.Join("/sys/class/net", name, "brif"))
				if e != nil {
					return e
				}
				for _, m := range members {
					if e := visit(m.Name()); e != nil {
						return e
					}
				}
			}
		}
		return nil
	}
	for _, name := range []string{"lo", bridge} {
		if e := visit(name); e != nil {
			return nil, e
		}
	}
	for _, file := range []string{"/proc/net/route", "/proc/net/ipv6_route"} {
		data, e := readFile(file)
		if e != nil {
			return nil, e
		}
		names, e := defaultRoutes(data, file == "/proc/net/ipv6_route")
		if e != nil {
			return nil, e
		}
		for _, name := range names {
			if e := visit(name); e != nil {
				return nil, e
			}
		}
	}
	return blocked, nil
}

func defaultRoutes(data []byte, v6 bool) ([]string, error) {
	sc := bufio.NewScanner(bytes.NewReader(data))
	if !v6 {
		if !sc.Scan() {
			return nil, errDeviceObservation
		}
		f := strings.Fields(sc.Text())
		if len(f) != 11 || f[0] != "Iface" || f[1] != "Destination" || f[7] != "Mask" {
			return nil, errDeviceObservation
		}
	}
	var names []string
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		if v6 {
			if len(f) != 10 || len(f[0]) != 32 || len(f[1]) != 2 {
				return nil, errDeviceObservation
			}
			if _, e := hex.DecodeString(f[0] + f[1]); e != nil {
				return nil, errDeviceObservation
			}
			if f[1] == "00" {
				names = append(names, f[9])
			}
		} else {
			if len(f) != 11 || len(f[1]) != 8 || len(f[7]) != 8 {
				return nil, errDeviceObservation
			}
			if _, e := hex.DecodeString(f[1] + f[7]); e != nil {
				return nil, errDeviceObservation
			}
			if f[7] == "00000000" {
				names = append(names, f[0])
			}
		}
	}
	return names, sc.Err()
}

func checkParent(parent string, blocked map[string]bool) error {
	if blocked[parent] {
		return errDeviceConflict
	}
	entries, e := os.ReadDir(filepath.Join("/sys/class/net", parent))
	if e != nil {
		return errDeviceObservation
	}
	for _, entry := range entries {
		if entry.Name() == "master" || strings.HasPrefix(entry.Name(), "upper_") {
			return errDeviceConflict
		}
	}
	return nil
}

// A grant names a path. Compare kernel device numbers across observations,
// without opening the device. No namespace-local inventory proves that a raw
// block device is unused by the host, including swap and stacked filesystems.
func sourceID(d map[string]string, stat func(string, *syscall.Stat_t) error) (uint64, error) {
	switch d["type"] {
	case "unix-char", "unix-block":
		want := uint32(syscall.S_IFCHR)
		if d["type"] == "unix-block" {
			want = syscall.S_IFBLK
		}
		var st syscall.Stat_t
		if e := stat(d["source"], &st); e != nil {
			if os.IsNotExist(e) && d["required"] == "false" {
				return 0, nil
			}
			return 0, errDeviceObservation
		}
		if uint32(st.Mode)&syscall.S_IFMT != want || st.Rdev == 0 {
			return 0, errDeviceObservation
		}
		return uint64(st.Rdev), nil
	}
	return 0, nil
}

func sourceIDs(inv map[string]map[string]string) (map[string]uint64, error) {
	ids := map[string]uint64{}
	for name, d := range inv {
		id, e := sourceID(d, syscall.Stat)
		if e != nil {
			return nil, e
		}
		ids[name] = id
	}
	return ids, nil
}
