package install

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/state"
)

func TestSharesStatusInventory(t *testing.T) {
	const project = "user-1001"
	const uuid = "514d1696-1b4d-430a-9100-1ef00808398a"
	l := state.NativeNetworkLedger{Project: project, Boxes: []state.NativeNetworkBox{{Name: "fixture", UUID: uuid, Incarnation: uuid, OriginalID: "create", OriginalCount: 1, OriginalState: "SUCCEEDED", OriginalProof: true, NameLineageOK: true}}}
	i := api.Instance{Name: "fixture", Project: project}
	i.Config = api.ConfigMap{"volatile.uuid": uuid, "user.boxweave.create_operation": "create"}
	managed := api.ConfigMap{"restricted": "true", hostshares.DiskPolicyKey: "managed"}
	shares := api.ConfigMap{"restricted": "true", hostshares.DiskPolicyKey: "allow", hostshares.DiskPathsKey: hostshares.ViewPrefix}
	check := func(conf api.ConfigMap, ledger state.NativeNetworkLedger, inst api.Instance) (HostSharesStatus, error) {
		return sharesStatusInventory(project, conf, ledger, []api.Instance{inst})
	}
	got, e := check(managed, l, i)
	if e != nil || got.Policy != "managed" || got.ManagedBoxes != 1 || got.DefaultForNewBoxes {
		t.Fatalf("managed observation: %+v %v", got, e)
	}
	got, e = check(shares, l, i)
	if e != nil || got.ManagedBoxes != 1 || !got.DefaultForNewBoxes {
		t.Fatalf("non-retrofit observation: %+v %v", got, e)
	}
	for _, policy := range []api.ConfigMap{managed, shares} {
		i.ExpandedDevices = api.DevicesMap{"legacy-volume": {"type": "disk", "pool": "default", "path": "/mnt/shares"}}
		got, e = check(policy, l, i)
		if e != nil || len(got.LegacyMountConflicts) != 1 || got.LegacyMountConflicts[0] != uuid || got.ManagedBoxes != 1 {
			t.Fatalf("legacy overlap observation: %+v %v", got, e)
		}
		i.ExpandedDevices = api.DevicesMap{"legacy-volume": {"type": "disk", "pool": "default", "path": "/mnt/shares-other"}}
		got, e = check(policy, l, i)
		if e != nil || len(got.LegacyMountConflicts) != 0 {
			t.Fatalf("disjoint legacy volume: %+v %v", got, e)
		}
	}
	i.ExpandedDevices = nil
	v, e := hostshares.ForBox(uuid)
	if e != nil {
		t.Fatal(e)
	}
	i.Devices = api.DevicesMap{hostshares.DeviceName: v.Spec()}
	i.ExpandedDevices = api.DevicesMap{hostshares.DeviceName: v.Spec()}
	got, e = check(shares, l, i)
	if e != nil || len(got.SharedGenerations) != 1 || got.SharedGenerations[0] != uuid || got.ManagedBoxes != 0 {
		t.Fatalf("shared observation: %+v %v", got, e)
	}
	// A verified failed-start ownership is still a real Box with its
	// exact managed Share. An unproved failed receipt is not ownership.
	l.Boxes[0].OriginalState = "FAILED"
	if _, e = check(shares, l, i); e != nil {
		t.Fatal("proved failed-start ownership refused", e)
	}
	l.Boxes[0].OriginalProof = false
	if _, e = check(shares, l, i); e == nil {
		t.Fatal("unproved failed-start accepted")
	}
	l.Boxes[0].OriginalProof = true
	l.Boxes[0].OriginalState = "SUCCEEDED"
	if _, e = check(managed, l, i); e == nil {
		t.Fatal("managed accepted shares device")
	}
	if _, e = check(api.ConfigMap{"restricted": "true", hostshares.DiskPolicyKey: "allow"}, l, i); e == nil {
		t.Fatal("unrestricted path grant accepted")
	}
	i.Project = "user-1002"
	if _, e = check(shares, l, i); e == nil {
		t.Fatal("foreign instance accepted")
	}
	i.Project = project
	l.OrphanBindings = 1
	if _, e = check(shares, l, i); e == nil {
		t.Fatal("orphan ledger accepted")
	}
}
