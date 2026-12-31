package native

import (
	"errors"
	"maps"
	"path"
	"regexp"
	"slices"
	"strconv"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
)

type DeviceChange struct {
	Before map[string]string `json:"before,omitempty"`
	Action string            `json:"action"`
	Name   string            `json:"name"`
	Config map[string]string `json:"config,omitempty"`
	Keys   []string          `json:"keys,omitempty"`
}

var deviceName = regexp.MustCompile("^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}$")
var deviceHex = regexp.MustCompile("^[0-9a-f]{4}$")
var invalidDevice = errors.New("invalid or unauthorized device change")

// ErrInvalidDevice is a caller device change that can be refused before admission.
var ErrInvalidDevice = invalidDevice

func validNode(s string) bool {
	return strings.HasPrefix(s, "/dev/") && len(s) <= 256 && path.Clean(s) == s && !strings.ContainsAny(s, "\x00\n\r,")
}

func deviceIdentity(d map[string]string) string {
	for k, v := range d {
		switch k {
		case "type":
		case "uid", "gid":
			if d["type"] == "nic" {
				return ""
			}
			if _, err := strconv.ParseUint(v, 10, 32); err != nil {
				return ""
			}
		case "mode":
			if d["type"] == "nic" {
				return ""
			}
			if _, err := strconv.ParseUint(v, 8, 9); err != nil {
				return ""
			}
		case "required":
			if d["type"] == "nic" || v != "true" && v != "false" {
				return ""
			}
		case "source", "path":
			if d["type"] != "unix-char" && d["type"] != "unix-block" || !validNode(v) {
				return ""
			}
		case "vendorid", "productid":
			if d["type"] != "unix-hotplug" || !deviceHex.MatchString(v) {
				return ""
			}
		case "nictype", "parent", "name":
			if d["type"] != "nic" {
				return ""
			}
		default:
			return ""
		}
	}
	switch d["type"] {
	case "unix-char", "unix-block":
		if validNode(d["source"]) {
			return d["source"]
		}
	case "unix-hotplug":
		if deviceHex.MatchString(d["vendorid"]) && deviceHex.MatchString(d["productid"]) {
			return d["vendorid"] + ":" + d["productid"]
		}
	case "nic":
		for _, s := range []string{d["name"], d["parent"]} {
			if !deviceName.MatchString(s) || len(s) > 15 || s == "lo" {
				return ""
			}
		}
		if d["nictype"] == "physical" && d["name"] != "eth0" {
			return d["parent"]
		}
	}
	return ""
}

func (p *DeviceChange) next(old map[string]string) (map[string]string, error) {
	if !deviceName.MatchString(p.Name) || p.Name == "eth0" || p.Name == "root" || len(p.Config) > 10 || len(p.Keys) > 8 {
		return nil, invalidDevice
	}
	if old != nil && deviceIdentity(old) == "" {
		return nil, invalidDevice
	}
	d := maps.Clone(old)
	if p.Action != "unset" && len(p.Keys) > 0 {
		return nil, invalidDevice
	}
	switch p.Action {
	case "add":
		if old != nil {
			return nil, invalidDevice
		}
		d = maps.Clone(p.Config)
	case "remove":
		if old == nil || len(p.Config) > 0 {
			return nil, invalidDevice
		}
		return nil, nil
	case "set":
		if old == nil || len(p.Config) == 0 {
			return nil, invalidDevice
		}
		maps.Copy(d, p.Config)
	case "unset":
		if len(p.Config) > 0 || len(p.Keys) == 0 {
			return nil, invalidDevice
		}
		for _, k := range p.Keys {
			if _, ok := d[k]; !ok {
				return nil, invalidDevice
			}
			delete(d, k)
		}
	default:
		return nil, invalidDevice
	}
	if deviceIdentity(d) == "" || old != nil && (old["type"] != d["type"] || deviceIdentity(old) != deviceIdentity(d)) {
		return nil, invalidDevice
	}
	return d, nil
}

const devicePrefix = "bwdev-"

func (p *DeviceChange) Valid() bool {
	_, err := p.next(p.Before)
	return err == nil
}

// CheckAdmission refuses duplicate guest NIC names and management parents
// against the current owned inventory. Observation failures stay native errors.
func (p *DeviceChange) CheckAdmission(b BoxState) error {
	next, err := p.next(p.Before)
	if err != nil {
		return ErrInvalidDevice
	}
	var blocked map[string]bool
	if next != nil && next["type"] == "nic" {
		blocked, err = ObservedManagementParents(b.ManagedBridge)
		if err != nil {
			return ErrNativeUnsupported
		}
	}
	return p.checkAdmission(b, blocked)
}

func (p *DeviceChange) checkAdmission(b BoxState, blocked map[string]bool) error {
	if b.DeviceInventory == nil {
		return ErrUnverified
	}
	next, err := p.next(p.Before)
	if err != nil {
		return ErrInvalidDevice
	}
	if next == nil || next["type"] != "nic" {
		return nil
	}
	for name, d := range b.DeviceInventory {
		if name != p.Name && d["type"] == "nic" && d["name"] == next["name"] {
			return ErrInvalidDevice
		}
	}
	if blocked[next["parent"]] {
		return ErrInvalidDevice
	}
	return nil
}

// PhysicalDevice recognizes only the reserved local device shape.
// Callers with instance data must also check local and expanded agreement.
func PhysicalDevice(name string, d map[string]string) bool {
	return strings.HasPrefix(name, devicePrefix) && deviceName.MatchString(strings.TrimPrefix(name, devicePrefix)) && d["type"] == "nic" && deviceIdentity(d) != ""
}

// Require the exact ordered native network grant as well as explicit opt-in.
func ProjectNICPolicy(c map[string]string, bridge string) bool {
	mode := c["restricted.devices.nic"]
	access := c["restricted.networks.access"]
	if PeerManagedNICPolicy(mode) {
		return access == bridge
	}
	parents := c["user.boxweave.nic"]
	if mode != "allow" || access != bridge+","+parents || bridge == "" {
		return false
	}
	seen := map[string]bool{bridge: true, "lo": true}
	for _, s := range strings.Split(parents, ",") {
		if seen[s] || !deviceName.MatchString(s) || len(s) > 15 {
			return false
		}
		seen[s] = true
	}
	return true
}

func granted(c map[string]string, bridge string, d map[string]string) bool {
	t := d["type"]
	id := deviceIdentity(d)
	return id != "" && c["restricted"] == "true" && c["restricted.devices."+t] == "allow" &&
		(t != "nic" || ProjectNICPolicy(c, bridge)) && slices.Contains(strings.Split(c["user.boxweave."+t], ","), id)
}

func deviceInventory(i *api.Instance) (map[string]map[string]string, bool) {
	out := map[string]map[string]string{}
	for _, ds := range []api.DevicesMap{i.Devices, i.ExpandedDevices} {
		for k, d := range ds {
			if !strings.HasPrefix(k, devicePrefix) {
				if passthroughType(d) {
					return nil, false
				}
				continue
			}
			n := strings.TrimPrefix(k, devicePrefix)
			if !deviceName.MatchString(n) || deviceIdentity(d) == "" || !maps.Equal(i.Devices[k], i.ExpandedDevices[k]) {
				return nil, false
			}
			out[n] = maps.Clone(d)
		}
	}
	return out, true
}

// PhysicalGrantsMatch checks the Project allowlist independently of eth0 ACLs.
func PhysicalGrantsMatch(i *api.Instance, c map[string]string, bridge string) bool {
	if i == nil {
		return false
	}
	inv, ok := deviceInventory(i)
	if !ok {
		return false
	}
	for _, d := range inv {
		if d["type"] == "nic" && !granted(c, bridge, d) {
			return false
		}
	}
	return true
}

func (p *DeviceChange) matches(b BoxState) bool {
	if b.DeviceInventory == nil {
		return false
	}
	want, e := p.next(p.Before)
	return e == nil && maps.Equal(want, b.DeviceInventory[p.Name])
}

func (p *DeviceChange) apply(i *api.Instance, w *api.InstancePut, c map[string]string) error {
	inv, ok := deviceInventory(i)
	if !ok || i.Status != "Stopped" || i.Type != "container" || i.Stateful || !maps.Equal(inv[p.Name], p.Before) || !nicPrivate(i.ExpandedDevices) {
		return ErrNativeUnsupported
	}
	next, e := p.next(p.Before)
	if e != nil {
		return ErrNativeUnsupported
	}
	k := devicePrefix + p.Name
	w.Devices = maps.Clone(i.Devices)
	if next == nil {
		delete(w.Devices, k)
		return nil
	}
	if !granted(c, i.ExpandedDevices["eth0"]["network"], next) {
		return ErrNativeUnsupported
	}
	for name, d := range i.ExpandedDevices {
		if name == k {
			continue
		}
		if next["type"] == "unix-char" || next["type"] == "unix-block" {
			if passthroughType(d) && deviceTarget(d) == deviceTarget(next) {
				return ErrNativeUnsupported
			}
		}
		if next["type"] == "nic" && (d["parent"] == next["parent"] || d["name"] == next["name"]) {
			return ErrNativeUnsupported
		}
		if d["type"] == next["type"] && deviceIdentity(d) == deviceIdentity(next) {
			return ErrNativeUnsupported
		}
	}
	if w.Devices == nil {
		w.Devices = api.DevicesMap{}
	}
	w.Devices[k] = next
	return nil
}

func passthroughType(d map[string]string) bool {
	switch d["type"] {
	case "unix-char", "unix-block", "unix-hotplug":
		return true
	case "nic":
		return d["nictype"] == "physical"
	}
	return false
}

func deviceTarget(d map[string]string) string {
	if d["path"] != "" {
		return d["path"]
	}
	return d["source"]
}
