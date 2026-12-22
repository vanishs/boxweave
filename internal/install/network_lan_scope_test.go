package install

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestLANScopeReadsAndDrift(t *testing.T) {
	b := nativeLANBoundary{Project: "user-1001"}
	b.Owner.Name = "incusbr-1001"
	ctx, cancel := context.WithTimeout(t.Context(), 5*time.Second)
	defer cancel()
	entered := make(chan struct{}, 2)
	release := make(chan struct{})
	read := func(name string) (*api.Project, string, error) {
		entered <- struct{}{}
		select {
		case <-release:
		case <-ctx.Done():
			return nil, "", ctx.Err()
		}
		p := &api.Project{}
		p.Name = name
		p.Config = scopedProjectScope(b.Owner.Name)
		if name == "default" {
			p.Config["features.networks"] = "true"
		}
		return p, name, nil
	}
	network := func(name string) (*api.Network, string, error) {
		defer close(release)
		for range 2 {
			select {
			case <-entered:
			case <-ctx.Done():
				return nil, "", ctx.Err()
			}
		}
		n := &api.Network{}
		n.Name, n.Type, n.Status, n.Managed, n.Project = name, "bridge", "Created", true, "default"
		n.Config = api.ConfigMap{"ipv4.address": b.Gateway4.String(), "ipv6.address": b.Gateway6.String()}
		return n, "bridge-tag", nil
	}
	first, err := b.readScope(ctx, read, read, network)
	if err != nil {
		t.Fatal(err)
	}
	if !first.sameScope(first) {
		t.Fatal("unchanged sample refused")
	}
	for _, mutate := range []func(*lanScopeSample){
		func(s *lanScopeSample) { s.defaultTag = "changed" },
		func(s *lanScopeSample) { s.tenantTag = "changed" },
		func(s *lanScopeSample) { s.nwTag = "changed" },
		func(s *lanScopeSample) {
			n := *s.network
			n.UsedBy = []string{"foreign"}
			s.network = &n
		},
	} {
		next := first
		mutate(&next)
		if first.sameScope(next) {
			t.Fatal("accepted scope drift")
		}
	}
	cancel()
	if _, err := b.readScope(ctx, read, read, network); !errors.Is(err, context.Canceled) {
		t.Fatal("canceled read dispatched", err)
	}
}

func TestLANMigrationRechecksInstance(t *testing.T) {
	makeBox := func() *api.Instance {
		i := &api.Instance{}
		i.Name, i.Project, i.Status = "box-a", "user-1001", "Stopped"
		i.Config = api.ConfigMap{"volatile.uuid": "original", "boot.autostart": "false", "user.boxweave.create_operation": "create"}
		i.ExpandedConfig = api.ConfigMap{"boot.autostart": "false"}
		i.ExpandedDevices = api.DevicesMap{"eth0": {"security.acls": "acl-a"}}
		return i
	}
	a := lanACLChange{box: "box-a", instance: makeBox()}
	if !a.sameTarget(makeBox(), "user-1001", "acl-a") {
		t.Fatal("unchanged target rejected")
	}
	for _, mutate := range []func(*api.Instance){
		func(i *api.Instance) { i.Config["volatile.uuid"] = "replacement" },
		func(i *api.Instance) { i.Devices = api.DevicesMap{"proxy": {"type": "proxy"}} },
		func(i *api.Instance) { i.Profiles = []string{"other"} },
		func(i *api.Instance) { i.Devices = api.DevicesMap{"eth0": {"vlan.tagged": "5"}} },
		func(i *api.Instance) { i.Status = "Running" },
		func(i *api.Instance) { i.Config["boot.autostart"] = "true" },
		func(i *api.Instance) { i.ExpandedConfig["boot.autostart"] = "true" },
		func(i *api.Instance) { i.ExpandedDevices["eth0"]["vlan"] = "7" },
		func(i *api.Instance) { i.Project = "another" },
		func(i *api.Instance) { i.Config["user.boxweave.create_operation"] = "other" },
	} {
		i := makeBox()
		mutate(i)
		if a.sameTarget(i, "user-1001", "acl-a") {
			t.Fatal("accepted changed migration target")
		}
	}
}

func TestLANPreparationCountsOnlyAffectedBoxes(t *testing.T) {
	l := state.MaintenanceLedger{
		Project: "tenant",
		Boxes: []state.MaintenanceBox{
			{Name: "one", UUID: "a", Incarnation: "a"},
			{Name: "two", UUID: "b", Incarnation: "b"},
		},
		Peers: []state.MaintenancePeer{
			{Source: "b", Target: "a", State: "CONFIRMED"},
			{Source: "a", Target: "b", State: "REVOKED"},
		},
		Forwards: []state.MaintenanceForward{
			{Box: "a", State: "CONFIRMED"},
			{Box: "b", State: "CONFIRMED"},
		},
	}
	owned := make([]api.Instance, 2)
	for i, box := range l.Boxes {
		v := &owned[i]
		v.Name, v.Project, v.Status = box.Name, l.Project, "Stopped"
		v.Config = api.ConfigMap{"volatile.uuid": box.UUID, "boot.autostart": "false"}
		v.ExpandedConfig = api.ConfigMap{"boot.autostart": "false"}
	}
	owned[0].Status = "Running"
	for legacy, want := range map[bool]string{true: "1", false: "0"} {
		err := lanPreparationReason(l, owned, legacy, errLANBridgeNotEmpty)
		if !errors.Is(err, errLANBridgeNotEmpty) || !strings.Contains(err.Error(), "boxes=1 blocking_peer_rows="+want+" blocking_forward_rows=1") {
			t.Fatal(err)
		}
	}
	owned[0].Config["volatile.uuid"] = "replacement"
	if lanPreparationReason(l, owned, true, errLANBridgeNotEmpty) != errLANBridgeNotEmpty {
		t.Fatal("diagnosed an unverified replacement")
	}
}

func TestLANRemovalNeedsBothMarkersAbsent(t *testing.T) {
	b := lanTestBoundary()
	for _, link := range []nativeLANLink{b.Owner, b.Uplinks[0]} {
		for _, value := range []uint32{0, link.Group, 999} {
			err := b.unmarked(func(name string) (uint32, error) {
				if name == link.Name {
					return value, nil
				}
				return 0, nil
			})
			if (err == nil) != (value == 0) {
				t.Fatal(link.Name, value, err)
			}
		}
		if b.unmarked(func(name string) (uint32, error) {
			if name == link.Name {
				return 0, errors.New("unreadable")
			}
			return 0, nil
		}) == nil {
			t.Fatal("missing group read accepted", link.Name)
		}
	}
}
