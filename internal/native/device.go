package native

import (
	"errors"
	"fmt"
	"maps"
	"net/http"
	"path"
	"regexp"
	"slices"
	"strconv"
	"strings"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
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
	return strings.TrimSpace(s) == s && strings.HasPrefix(s, "/dev/") && len(s) <= 256 && path.Clean(s) == s && !strings.ContainsAny(s, "\x00\n\r,")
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

var (
	errDeviceObservation = fmt.Errorf("device observation unavailable: %w", ErrNativeUnsupported)
	errDeviceGrant       = fmt.Errorf("device grant denied: %w", ErrNativeUnsupported)
	errDeviceState       = fmt.Errorf("requires a stopped non-stateful container: %w", ErrNativeUnsupported)
	errDeviceConflict    = fmt.Errorf("device configuration changed or in use: %w", ErrNativeUnsupported)
)

func (p *DeviceChange) InvalidField() string {
	if !deviceName.MatchString(p.Name) || p.Name == "eth0" || p.Name == "root" {
		return "name"
	}
	switch p.Action {
	case "add":
		if p.Before != nil {
			return "before"
		}
	case "set", "unset", "remove":
		if deviceIdentity(p.Before) == "" {
			return "before"
		}
	default:
		return "action"
	}
	if p.Action != "unset" && p.Keys != nil {
		return "keys"
	}
	if (p.Action == "remove" || p.Action == "unset") && p.Config != nil {
		return "config"
	}
	if !p.Valid() {
		if p.Action == "unset" {
			return "keys"
		}
		return "config"
	}
	return ""
}

func (p *DeviceChange) CheckAdmission(b BoxState) error {
	return p.checkAdmission(b, nil)
}

func (p *DeviceChange) checkAdmission(b BoxState, blocked map[string]bool) error {
	if b.DeviceInventory == nil {
		return ErrUnverified
	}
	next, e := p.next(p.Before)
	if e != nil {
		return ErrInvalidDevice
	}
	if !maps.Equal(b.DeviceInventory[p.Name], p.Before) {
		return errDeviceConflict
	}
	if next == nil {
		return nil
	}
	for name, d := range b.DeviceInventory {
		if name != p.Name && deviceCollision(d, next) {
			return ErrInvalidDevice
		}
	}
	if next["type"] == "nic" {
		if blocked == nil {
			blocked, e = ObservedManagementParents(b.ManagedBridge)
			if e != nil {
				return errDeviceObservation
			}
			if e = checkParent(next["parent"], blocked); e != nil {
				return e
			}
		}
		if blocked[next["parent"]] {
			return errDeviceConflict
		}
	}
	return nil
}

func deviceCollision(d, next map[string]string) bool {
	if d["type"] == next["type"] && deviceIdentity(d) == deviceIdentity(next) {
		return true
	}
	switch next["type"] {
	case "nic":
		return d["parent"] == next["parent"] || d["name"] == next["name"]
	case "unix-char", "unix-block":
		return passthroughType(d) && deviceTarget(d) == deviceTarget(next)
	}
	return false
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
		return bridge != "" && access == bridge && c["user.boxweave.nic"] == ""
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

// DeviceOptIn also detects partial and revoked grants for maintenance.
func DeviceOptIn(c map[string]string) bool {
	for _, t := range []string{"nic", "unix-char", "unix-block", "unix-hotplug"} {
		if c["restricted.devices."+t] == "allow" || c["user.boxweave."+t] != "" {
			return true
		}
	}
	return false
}

func DevicePolicy(c map[string]string, bridge string) bool {
	if DeviceOptIn(c) {
		// Opt-in must not silently broaden unrelated device or container grants.
		for _, key := range []string{"restricted.devices.usb", "restricted.devices.pci", "restricted.devices.infiniband", "restricted.containers.lowlevel", "restricted.virtual-machines.lowlevel", "restricted.cluster.target"} {
			if c[key] != "" && c[key] != "block" {
				return false
			}
		}
		switch c["restricted.containers.privilege"] {
		case "", "unprivileged", "isolated":
		default:
			return false
		}
		if c[hostshares.DiskPolicyKey] != "" && !hostshares.PolicySupported(c) {
			return false
		}
	}
	if c["restricted"] != "true" || c["features.networks"] != "false" || !ProjectNICPolicy(c, bridge) {
		return false
	}
	for _, t := range []string{"unix-char", "unix-block", "unix-hotplug"} {
		mode, list := c["restricted.devices."+t], c["user.boxweave."+t]
		if list == "" {
			if mode != "" && mode != "block" {
				return false
			}
			continue
		}
		if mode != "allow" {
			return false
		}
		seen := map[string]bool{}
		for _, id := range strings.Split(list, ",") {
			if seen[id] {
				return false
			}
			seen[id] = true
			if t == "unix-hotplug" {
				v, p, _ := strings.Cut(id, ":")
				if !deviceHex.MatchString(v) || !deviceHex.MatchString(p) {
					return false
				}
			} else if !validNode(id) {
				return false
			}
		}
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
			if n == "root" || n == "eth0" || !deviceName.MatchString(n) || deviceIdentity(d) == "" || !maps.Equal(i.Devices[k], i.ExpandedDevices[k]) {
				return nil, false
			}
			for other, existing := range out {
				if other != n && deviceCollision(existing, d) {
					return nil, false
				}
			}
			out[n] = maps.Clone(d)
		}
	}
	return out, true
}

// UpgradeGrantsMatch verifies all local and expanded device assignments
// without opening hardware or requiring an optional device to be present.
func UpgradeGrantsMatch(i *api.Instance, c map[string]string, bridge string) bool {
	if i == nil || !DevicePolicy(c, bridge) {
		return false
	}
	inv, ok := deviceInventory(i)
	if !ok {
		return false
	}
	for _, d := range inv {
		if !granted(c, bridge, d) {
			return false
		}
	}
	return true
}

// PhysicalGrantsMatch checks the Project allowlist independently of eth0 ACLs.
func PhysicalGrantsMatch(i *api.Instance, c map[string]string, bridge string) bool {
	if i == nil || !DevicePolicy(c, bridge) {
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
	if b.DeviceInventory == nil || b.Type != "container" || b.Stateful == nil || *b.Stateful || b.ManagedBridge == "" {
		return false
	}
	want, e := p.next(p.Before)
	return e == nil && maps.Equal(want, b.DeviceInventory[p.Name])
}

func (p *DeviceChange) apply(i *api.Instance, w *api.InstancePut, c map[string]string) error {
	inv, ok := deviceInventory(i)
	if !ok || !nicPrivate(i.ExpandedDevices) {
		return errDeviceObservation
	}
	if i.Status != "Stopped" || i.Type != "container" || i.Stateful {
		return errDeviceState
	}
	if !maps.Equal(inv[p.Name], p.Before) {
		return errDeviceConflict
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
		return errDeviceGrant
	}
	for name, d := range i.ExpandedDevices {
		if name != k && deviceCollision(d, next) {
			return errDeviceConflict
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

// Check current Project siblings before the final Project read. The instance
// ETag protects only the instance, never the grants or the host topology.
func verifyDeviceDispatch(c incus.InstanceServer, project string, i *api.Instance, inv map[string]map[string]string, ids map[string]uint64) error {
	bridge := i.ExpandedDevices["eth0"]["network"]
	parents := map[string]bool{}
	for _, d := range inv {
		if d["type"] == "nic" {
			parents[d["parent"]] = true
		}
		if unixCharUserNSBlocked(d) && HostInUserNS() {
			return ErrNativeUnsupported
		}
	}
	if len(parents) > 0 {
		all, e := c.GetInstances(api.InstanceTypeAny)
		if e != nil {
			return errDeviceObservation
		}
		for _, other := range all {
			if other.Name == i.Name {
				if other.Config["volatile.uuid"] != i.Config["volatile.uuid"] {
					return errDeviceConflict
				}
				continue
			}
			for _, d := range other.ExpandedDevices {
				if d["type"] == "nic" && parents[d["parent"]] {
					return errDeviceConflict
				}
			}
		}
		blocked, e := ObservedManagementParents(bridge)
		if e != nil {
			return errDeviceObservation
		}
		for parent := range parents {
			if blocked[parent] {
				return errDeviceConflict
			}
			if i.Status == "Stopped" {
				if e := checkParent(parent, blocked); e != nil {
					return e
				}
			}
		}
	}
	pr, _, e := c.GetProject(project)
	if e != nil || pr == nil || pr.Name != project {
		return errDeviceObservation
	}
	if !hostshares.PolicySupported(pr.Config) || !PhysicalGrantsMatch(i, pr.Config, bridge) {
		return errDeviceGrant
	}
	for _, d := range inv {
		if !granted(pr.Config, bridge, d) {
			return errDeviceGrant
		}
	}
	final, e := sourceIDs(inv)
	if e != nil {
		return e
	}
	if !maps.Equal(ids, final) {
		return errDeviceConflict
	}
	return nil
}

// Only a definitive failed precondition proves the conditional PUT did
// not run. Preserve transport errors for the worker's UNKNOWN handling.
func deviceWriteError(err error) error {
	if api.StatusErrorCheck(err, http.StatusPreconditionFailed) {
		return errDeviceConflict
	}
	return err
}
