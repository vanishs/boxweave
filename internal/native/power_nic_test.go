package native

import (
	"maps"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestPowerNICReadback(t *testing.T) {
	instance := func() *api.Instance {
		i := &api.Instance{}
		i.Config = api.ConfigMap{"volatile.uuid": "original", "volatile.eth0.host_name": "veth1", "volatile.eth0.hwaddr": "02:00:00:00:00:01"}
		i.Devices = api.DevicesMap{"eth0": {"type": "nic", "network": "br0", "ipv4.address": "10.0.0.2", "ipv6.address": "fd01::2", "security.acls": "private"}}
		i.ExpandedDevices = api.DevicesMap{"eth0": maps.Clone(i.Devices["eth0"])}
		return i
	}
	base := instance()
	pin := observePowerNIC(base)
	base.Devices["eth0"]["vlan"] = "30"
	base.ExpandedDevices["eth0"]["security.acls"] = "changed"
	other := instance()
	other.Config["user.note"] = "unrelated"
	other.Devices["root"] = api.ConfigMap{"type": "disk"}
	if !stablePowerNIC(pin, other, instance()) {
		t.Fatal("unrelated change or aliased pin")
	}
	for _, change := range []func(*api.Instance){
		func(i *api.Instance) { i.Config["volatile.uuid"] = "replacement" },
		func(i *api.Instance) { i.Config["volatile.eth0.host_name"] = "veth2" },
		func(i *api.Instance) { delete(i.Config, "volatile.eth0.hwaddr") },
		func(i *api.Instance) { i.Devices["eth0"]["ipv4.routes"] = "10.12.0.0/16" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv6.routes.external"] = "fd02::/64" },
		func(i *api.Instance) { i.Devices["eth0"]["vlan"] = "7" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["vlan.tagged"] = "7,8" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["ipv4.address"] = "10.0.0.3" },
		func(i *api.Instance) { i.Devices["eth0"]["ipv6.address"] = "fd01::3" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["security.acls"] = "other" },
		func(i *api.Instance) { i.Devices["extra"] = api.ConfigMap{"type": "nic"} },
		func(i *api.Instance) { i.ExpandedDevices["extra"] = api.ConfigMap{"type": "nic"} },
	} {
		drift := instance()
		change(drift)
		if stablePowerNIC(pin, drift, instance()) || stablePowerNIC(pin, instance(), drift) || stablePowerNIC(pin, drift, drift) {
			t.Fatal("accepted changed NIC or incarnation", drift)
		}
	}
}
