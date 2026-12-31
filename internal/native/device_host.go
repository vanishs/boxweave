package native

import (
	"bufio"
	"bytes"
	"os"
	"path/filepath"
	"strings"
)

// ObservedManagementParents returns host interfaces that must not be used as
// physical NIC parents: the managed bridge, its members, and default-route
// devices. Observation failure is returned rather than guessed.
func ObservedManagementParents(bridge string) (map[string]bool, error) {
	return observedManagementParents(bridge, os.ReadFile, os.ReadDir)
}

func observedManagementParents(bridge string, readFile func(string) ([]byte, error), readDir func(string) ([]os.DirEntry, error)) (map[string]bool, error) {
	blocked := map[string]bool{"lo": true}
	if bridge != "" {
		if err := addBridgeParents(blocked, bridge, readDir); err != nil {
			return nil, err
		}
	}
	v4, err := readFile("/proc/net/route")
	if err != nil {
		return nil, err
	}
	for _, iface := range parseIPv4DefaultRoutes(v4) {
		blocked[iface] = true
		_ = addBridgeParents(blocked, iface, readDir)
	}
	if v6, e := readFile("/proc/net/ipv6_route"); e == nil {
		for _, iface := range parseIPv6DefaultRoutes(v6) {
			blocked[iface] = true
			_ = addBridgeParents(blocked, iface, readDir)
		}
	}
	return blocked, nil
}

func addBridgeParents(blocked map[string]bool, bridge string, readDir func(string) ([]os.DirEntry, error)) error {
	blocked[bridge] = true
	entries, err := readDir(filepath.Join("/sys/class/net", bridge, "brif"))
	if err != nil {
		if os.IsNotExist(err) {
			return nil
		}
		return err
	}
	for _, e := range entries {
		blocked[e.Name()] = true
	}
	return nil
}

func parseIPv4DefaultRoutes(data []byte) []string {
	var out []string
	seen := map[string]bool{}
	sc := bufio.NewScanner(bytes.NewReader(data))
	header := true
	for sc.Scan() {
		if header {
			header = false
			continue
		}
		fields := strings.Fields(sc.Text())
		if len(fields) < 2 || fields[1] != "00000000" || fields[0] == "" || seen[fields[0]] {
			continue
		}
		seen[fields[0]] = true
		out = append(out, fields[0])
	}
	return out
}

func parseIPv6DefaultRoutes(data []byte) []string {
	var out []string
	seen := map[string]bool{}
	sc := bufio.NewScanner(bytes.NewReader(data))
	for sc.Scan() {
		fields := strings.Fields(sc.Text())
		if len(fields) < 10 {
			continue
		}
		iface := fields[len(fields)-1]
		if fields[0] != "00000000000000000000000000000000" || fields[1] != "00" || iface == "" || seen[iface] {
			continue
		}
		seen[iface] = true
		out = append(out, iface)
	}
	return out
}

func refuseManagementParent(parent, bridge string) error {
	blocked, err := ObservedManagementParents(bridge)
	if err != nil || blocked[parent] {
		return ErrNativeUnsupported
	}
	return nil
}
