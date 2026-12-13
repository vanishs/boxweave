package install

import (
	"maps"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
)

// These fixtures exercise production configuration validation without a
// native client, real mount, installed ledger, token or service.
func TestP4OfflineCreateConfiguration(t *testing.T) {
	const uuid = "03236547-9abc-4def-8234-0123456789ab"
	const original = "0123456789abcdef0123456789abcdef"
	p := state.ScopedCreateOriginalProof{
		OriginalID: original,
		Intent:     state.ScopedCreateIntent{Project: "user-1001", Name: "offline-fixture", CPU: 1, MemoryMiB: 256, DiskGiB: 2},
		Quarantine: state.VerifiedCreateBinding{Bridge: "incusbr-1001", MAC: "00:16:3e:12:34:56", IPv4: "10.1.1.2", IPv6: "fd42::2"},
	}
	acl, err := peerscope.ACLName(p.Intent.Project, p.Quarantine.Bridge, uuid)
	if err != nil {
		t.Fatal(err)
	}
	view, err := hostshares.ForBox(uuid)
	if err != nil {
		t.Fatal(err)
	}

	fixture := func(acl string, shared bool) *api.Instance {
		i := &api.Instance{}
		i.Name, i.Project, i.Status = p.Intent.Name, p.Intent.Project, "Stopped"
		i.Profiles = []string{"default"}
		i.Config = api.ConfigMap{
			"user.boxweave.create_operation": original, "volatile.uuid": uuid,
			"volatile.uuid.generation": uuid, "boot.autostart": "false",
			"limits.cpu": "1", "limits.memory": "256MiB",
		}
		i.ExpandedConfig = maps.Clone(i.Config)
		i.Devices = api.DevicesMap{
			"root": {"type": "disk", "path": "/", "pool": "default", "size": "2GiB"},
			"eth0": {"type": "nic", "network": p.Quarantine.Bridge,
				"hwaddr": p.Quarantine.MAC, "ipv4.address": p.Quarantine.IPv4,
				"ipv6.address": p.Quarantine.IPv6, "security.acls": acl,
				"security.acls.default.ingress.action": "reject",
				"security.acls.default.egress.action":  "reject",
				"security.ipv4_filtering":              "true", "security.ipv6_filtering": "true",
				"security.mac_filtering": "true"},
		}
		if shared {
			i.Devices[hostshares.DeviceName] = view.Spec()
		}
		i.ExpandedDevices = api.DevicesMap{}
		for name, device := range i.Devices {
			i.ExpandedDevices[name] = maps.Clone(device)
		}
		return i
	}
	check := func(i *api.Instance, acl string) error {
		return nativeScopedCreateConfigCheck(i, p, acl, false, false, false)
	}

	for _, tc := range []struct {
		name, acl string
		share     bool
		mutate    func(*api.Instance)
		want      bool
	}{
		{"managed_quarantine", peerscope.QuarantineACL, false, nil, true},
		{"managed_final", acl, false, nil, true},
		{"shares_final", acl, true, nil, true},
		{"shares_quarantine_refused", peerscope.QuarantineACL, true, nil, false},
		{"inherited_share_refused", acl, true, func(i *api.Instance) { delete(i.Devices, hostshares.DeviceName) }, false},
		{"wrong_generation_refused", acl, true, func(i *api.Instance) { i.Config["volatile.uuid.generation"] = "other" }, false},
		{"write_flag_refused", acl, true, func(i *api.Instance) { i.ExpandedDevices[hostshares.DeviceName]["readonly"] = "false" }, false},
		{"recursive_flag_refused", acl, true, func(i *api.Instance) { i.ExpandedDevices[hostshares.DeviceName]["recursive"] = "true" }, false},
		{"foreign_device_refused", acl, true, func(i *api.Instance) {
			i.ExpandedDevices["extra"] = map[string]string{"type": "disk", "path": "/mnt/other", "source": "/synthetic/unapproved"}
		}, false},
		{"missing_expanded_share_refused", acl, true, func(i *api.Instance) { delete(i.ExpandedDevices, hostshares.DeviceName) }, false},
		{"wrong_boot_state_refused", acl, true, func(i *api.Instance) { i.Config["boot.autostart"] = "true" }, false},
		{"network_drift_refused", acl, true, func(i *api.Instance) { i.ExpandedDevices["eth0"]["security.mac_filtering"] = "false" }, false},
		{"wrong_original_refused", acl, true, func(i *api.Instance) { i.Config["user.boxweave.create_operation"] = "foreign-original" }, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			i := fixture(tc.acl, tc.share)
			if tc.mutate != nil {
				tc.mutate(i)
			}
			err := check(i, tc.acl)
			if (err == nil) != tc.want {
				t.Fatalf("configuration result: %v; want accepted=%v", err, tc.want)
			}
		})
	}
}
