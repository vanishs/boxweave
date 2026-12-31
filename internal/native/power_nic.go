package native

import (
	"context"
	"maps"

	"github.com/lxc/incus/v7/shared/api"
)

// PowerNIC is an operation-local observation made before LAN preflight.
// Keep only network evidence. It never enters the durable client intent.
type PowerNIC struct {
	uuid, host, mac string
	local, expanded api.ConfigMap
}

func observePowerNIC(inst *api.Instance) *PowerNIC {
	return &PowerNIC{
		uuid:     inst.Config["volatile.uuid"],
		host:     inst.Config["volatile.eth0.host_name"],
		mac:      inst.Config["volatile.eth0.hwaddr"],
		local:    maps.Clone(inst.Devices["eth0"]),
		expanded: maps.Clone(inst.ExpandedDevices["eth0"]),
	}
}

func (r Reader) ObservePowerNIC(ctx context.Context, name, uuid, bridge, acl, mac, v4, v6 string) (*PowerNIC, error) {
	_, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return nil, err
	}
	if err = ValidatePeerACLBox(inst, r.Project, bridge, acl, PeerACLBox{Name: name, UUID: uuid, MAC: mac, IPv4: v4, IPv6: v6}, false); err != nil {
		return nil, err
	}
	return observePowerNIC(inst), nil
}

// The final native read can still have a private NIC after a different
// static address, route or ACL has replaced the one observed upstream.
func stablePowerNIC(pin *PowerNIC, first, last *api.Instance) bool {
	if pin == nil {
		// Unpinned historical instances retain their own NIC naming contract.
		return true
	}
	for _, inst := range []*api.Instance{first, last} {
		if inst.Config["volatile.uuid"] != pin.uuid || inst.Config["volatile.eth0.host_name"] != pin.host ||
			inst.Config["volatile.eth0.hwaddr"] != pin.mac ||
			!maps.Equal(inst.Devices["eth0"], pin.local) || !maps.Equal(inst.ExpandedDevices["eth0"], pin.expanded) {
			return false
		}
		for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
			for name, dev := range devices {
				if name != "eth0" && dev["type"] == "nic" && !PhysicalDevice(name, dev) {
					return false
				}
			}
		}
	}
	return true
}
