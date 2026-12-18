package install

import (
	"net/netip"
	"reflect"
	"strings"
	"testing"
)

func nativeLANReconcileFixture(t *testing.T) (NativePrepareTarget, nativeLANWorkloadInventory, nativeLANHostInventory, []nativeLANLink) {
	t.Helper()
	target, p, n, i := nativeLANInventoryFixture()
	i[0].Status = "Running"
	i[0].Config["volatile.eth0.host_name"] = "vethowner"
	i[1].Status = "Running"
	i[1].Config["volatile.eth0.host_name"] = "vethforeign"
	work, err := nativeLANWorkloadFromInventory(target, p, n, i)
	if err != nil {
		t.Fatal(err)
	}
	d := nativeLANHostDumpFixture()
	d[0] = []byte(`[{"ifindex":1,"ifname":"lo","group":"default"},{"ifindex":2,"ifname":"eth0","group":"31416","link_index":44,"link_netnsid":0,"address":"02:01:02:03:04:05","linkinfo":{"info_kind":"veth"}},{"ifindex":3,"ifname":"foreign","group":"default","linkinfo":{"info_kind":"bridge"}},{"ifindex":4,"ifname":"vethforeign","group":"default","master":"foreign","link_index":45,"link_netnsid":1,"linkinfo":{"info_kind":"veth"}},{"ifindex":5,"ifname":"incusbr-1001","group":"31415","linkinfo":{"info_kind":"bridge","info_data":{"nf_call_iptables":0,"nf_call_ip6tables":0}}},{"ifindex":6,"ifname":"vethowner","group":"default","master":"incusbr-1001","link_index":46,"link_netnsid":2,"linkinfo":{"info_kind":"veth"}}]`)
	d[1] = []byte(`[{"ifindex":1,"ifname":"lo","addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8,"scope":"host"}]},{"ifindex":2,"ifname":"eth0","addr_info":[{"family":"inet","local":"192.168.9.2","prefixlen":24,"scope":"global"}]},{"ifindex":3,"ifname":"foreign","addr_info":[{"family":"inet","local":"11.22.33.1","prefixlen":24,"scope":"global"},{"family":"inet6","local":"2001:4860:1::1","prefixlen":64,"scope":"global"}]},{"ifindex":4,"ifname":"vethforeign"},{"ifindex":5,"ifname":"incusbr-1001","addr_info":[{"family":"inet","local":"10.83.0.1","prefixlen":24,"scope":"global"},{"family":"inet6","local":"fd83::1","prefixlen":64,"scope":"global"}]},{"ifindex":6,"ifname":"vethowner"}]`)
	d[2] = []byte(`[{"dst":"default","dev":"eth0"},{"dst":"11.22.33.0/24","dev":"foreign"},{"dst":"10.83.0.0/24","dev":"incusbr-1001"}]`)
	d[4] = []byte(`[{"priority":32766,"table":"main"}]`)
	host, err := nativeLANHostFromDumps(d)
	if err != nil {
		t.Fatal(err)
	}
	host.BridgeNetfilter = "absent"
	return target, work, host, []nativeLANLink{host.Links[1]}
}

func TestNativeLANReconcile(t *testing.T) {
	target, w, h, u := nativeLANReconcileFixture(t)
	got, err := nativeLANReconcile(target, w, h, u)
	if err != nil {
		t.Fatal(err)
	}
	if got.Owner.Index != 5 || len(got.WorkloadBridges) != 2 || len(got.WorkloadPorts) != 2 || len(got.Uplinks) != 1 || len(got.HostAddresses) != 5 {
		t.Fatalf("incomplete reconciliation: %+v", got)
	}
	without, err := nativeLANReconcile(target, w, h, nil)
	if err != nil || len(without.Uplinks) != 0 {
		t.Fatalf("unreviewed uplink was inferred: %+v %v", without, err)
	}
}

func TestNativeLANReconcileRefusesDrift(t *testing.T) {
	for _, tc := range []struct {
		name   string
		change func(*nativeLANWorkloadInventory, *nativeLANHostInventory, []nativeLANLink)
	}{
		{"gateway changed", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Addresses[2].Address = netip.MustParseAddr("11.22.33.9")
		}},
		{"gateway prefix changed", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Addresses[2].PrefixLength = 25
		}},
		{"bridge kind changed", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Links[2].LinkInfo.Kind = "veth"
		}},
		{"port master changed", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Links[3].Master = "incusbr-1001"
		}},
		{"port peer local", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Links[3].LinkNetNSID = nil
		}},
		{"unknown extra bridge port", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Links = append(h.Links, nativeLANLink{Index: 7, Name: "other", Master: "foreign"})
		}},
		{"stopped instance still active", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			w.NICs[0].Active = false
			w.NICs[0].HostPort = ""
		}},
		{"uplink reused index", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Links[1].Address = "02:00:00:00:00:01"
		}},
		{"workload bridge reviewed as uplink", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) { u[0] = h.Links[2] }},
		{"host address overlaps foreign", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Addresses[1].Address = netip.MustParseAddr("11.22.33.7")
		}},
		{"unexpected bridge address", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) {
			h.Addresses = append(h.Addresses, nativeLANHostAddress{Interface: 5, Address: netip.MustParseAddr("192.168.9.3"), PrefixLength: 24})
		}},
		{"foreign inventory omitted", func(w *nativeLANWorkloadInventory, h *nativeLANHostInventory, u []nativeLANLink) { w.Foreign = nil }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			target, w, h, u := nativeLANReconcileFixture(t)
			tc.change(&w, &h, u)
			got, err := nativeLANReconcile(target, w, h, u)
			if err == nil || !reflect.DeepEqual(got, nativeLANReconciled{}) {
				t.Fatalf("drift accepted: %+v %v", got, err)
			}
		})
	}
}

func TestPR304R2P4ReconcileAllowUnverifiedBridgePorts(t *testing.T) {
	target, w, h, u := nativeLANReconcileFixture(t)
	h.Links = append(h.Links, nativeLANLink{Index: 7, Name: "other", Master: "foreign"})
	if _, err := nativeLANReconcile(target, w, h, u); err == nil {
		t.Fatal("strict reconcile must refuse unverified live bridge port")
	}
	if _, err := nativeLANReconcileWith(target, w, h, u, nativeLANReconcileMode{allowUnverifiedBridgePorts: true}); err != nil {
		t.Fatalf("boot allow-unverified-ports must accept ephemeral bridge port: %v", err)
	}
	w.NICs = nil
	if _, err := nativeLANReconcile(target, w, h, u); err == nil || !strings.Contains(err.Error(), "unverified live port") {
		t.Fatalf("empty NIC inventory must still refuse live ports under strict reconcile: %v", err)
	}
	got, err := nativeLANReconcileWith(target, w, h, u, nativeLANReconcileMode{allowUnverifiedBridgePorts: true})
	if err != nil || got.Owner.Index == 0 || len(got.Uplinks) != 1 || len(got.WorkloadPorts) != 0 {
		t.Fatalf("boot reconcile with empty NICs: %+v %v", got, err)
	}
}

func TestPR304R2P4BootCompileAllowPortDriftRenumber(t *testing.T) {
	target, _, _, _ := nativeLANReconcileFixture(t)
	w, h, top := nativeLANRouteFixture(t)
	w.NICs = nil
	u := top.Uplinks
	if _, err := nativeLANRouteGuardCompile(target, w, h, u); err == nil {
		t.Fatal("strict compile must refuse empty NIC inventory with live bridge ports")
	}
	oldGuard, err := nativeLANRouteGuardCompileAllowPortDrift(target, w, h, u)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(oldGuard.Ruleset, `meta oif 2 meta oifname "eth0"`) {
		t.Fatalf("expected eth0 ifindex 2 in ruleset")
	}
	for i := range h.Links {
		if h.Links[i].Name == "eth0" {
			h.Links[i].Index = 335
		}
	}
	for i := range h.Addresses {
		if h.Addresses[i].Interface == 2 {
			h.Addresses[i].Interface = 335
		}
	}
	u = nil
	for _, link := range h.Links {
		if link.Name == "eth0" {
			u = []nativeLANLink{link}
		}
	}
	newGuard, err := nativeLANRouteGuardCompileAllowPortDrift(target, w, h, u)
	if err != nil {
		t.Fatal(err)
	}
	if newGuard.DigestSHA256 == oldGuard.DigestSHA256 {
		t.Fatal("ifindex renumber must change guard digest")
	}
	if !strings.Contains(newGuard.Ruleset, `meta oif 335 meta oifname "eth0"`) {
		t.Fatalf("expected eth0 ifindex 335 in ruleset")
	}
	fence, err := nativeLANRouteGuardFenceCompileAllowPortDrift(target, w, h)
	if err != nil || fence.Table != newGuard.Table || fence.DigestSHA256 == newGuard.DigestSHA256 {
		t.Fatalf("fence allow-port-drift: digest=%s table=%s err=%v", fence.DigestSHA256, fence.Table, err)
	}
}
