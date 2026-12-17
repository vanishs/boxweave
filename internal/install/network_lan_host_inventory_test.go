package install

import (
	"context"
	"net/netip"
	"os"
	"reflect"
	"testing"
)

func nativeLANHostDumpFixture() [7][]byte {
	return [7][]byte{
		[]byte(`[{"ifindex":1,"ifname":"lo"},{"ifindex":2,"ifname":"eth0","link_index":44,"link_netnsid":0,"linkinfo":{"info_kind":"veth"}},{"ifindex":3,"ifname":"br-other","linkinfo":{"info_kind":"bridge"}},{"ifindex":4,"ifname":"guest0","master":"br-other"}]`),
		[]byte(`[{"ifindex":1,"ifname":"lo","addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8,"scope":"host"}]},{"ifindex":2,"ifname":"eth0","addr_info":[{"family":"inet","local":"192.168.9.2","prefixlen":24,"scope":"global"},{"family":"inet6","local":"fe80::2","prefixlen":64,"scope":"link"}]},{"ifindex":3,"ifname":"br-other"},{"ifindex":4,"ifname":"guest0"}]`),
		[]byte(`[{"dst":"default","dev":"eth0","table":100},{"dst":"11.22.33.0/24","dev":"br-other"}]`),
		[]byte(`[{"dst":"default","nhid":7}]`),
		[]byte(`[{"priority":100,"iif":"br-other","table":100}]`),
		[]byte(`[{"priority":32766,"table":"main"}]`),
		[]byte(`[{"id":7,"dev":"eth0","gateway":"fe80::1"}]`),
	}
}

func TestNativeLANHostInventory(t *testing.T) {
	got, err := nativeLANHostFromDumps(nativeLANHostDumpFixture())
	if err != nil {
		t.Fatal(err)
	}
	if len(got.Links) != 4 || len(got.Addresses) != 3 || got.Addresses[2].Address != netip.MustParseAddr("fe80::2") {
		t.Fatalf("incomplete host addresses or links: %+v", got)
	}
	if got.Links[1].LinkNetNSID == nil || *got.Links[1].LinkNetNSID != 0 || got.Links[3].Master != "br-other" {
		t.Fatalf("missing relative link or master identity: %+v", got.Links)
	}
	if string(got.Routes6[0]) != `{"dst":"default","nhid":7}` || len(got.Nexthops) != 1 || len(got.Rules4) != 1 {
		t.Fatalf("lost route/rule/nexthop semantics: %+v", got)
	}
}

func TestNativeLANHostInventoryRefusesInconsistentDumps(t *testing.T) {
	for _, tc := range []struct {
		name  string
		index int
		data  string
	}{
		{"malformed", 0, `null`},
		{"duplicate link", 0, `[{"ifindex":1,"ifname":"lo"},{"ifindex":1,"ifname":"eth0"}]`},
		{"link drift", 1, `[{"ifindex":1,"ifname":"lo"}]`},
		{"missing master", 0, `[{"ifindex":1,"ifname":"lo","master":"missing"}]`},
		{"unknown route interface", 2, `[{"dst":"default","dev":"missing"}]`},
		{"unknown rule interface", 4, `[{"priority":1,"iif":"missing"}]`},
		{"unknown nexthop interface", 6, `[{"id":7,"dev":"missing"}]`},
		{"omitted required route dump", 3, `null`},
		{"invalid rule shape", 5, `[null]`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			d := nativeLANHostDumpFixture()
			d[tc.index] = []byte(tc.data)
			got, err := nativeLANHostFromDumps(d)
			if err == nil || !reflect.DeepEqual(got, nativeLANHostInventory{}) {
				t.Fatalf("incomplete host inventory accepted: %+v %v", got, err)
			}
		})
	}
}

func TestNativeLANHostInventoryOutputBound(t *testing.T) {
	var b nativeLANBoundedOutput
	if n, err := b.Write(make([]byte, nativeLANMaxIPJSON)); err != nil || n != nativeLANMaxIPJSON {
		t.Fatalf("valid bounded write: %d %v", n, err)
	}
	if n, err := b.Write([]byte{0}); err == nil || n != 0 {
		t.Fatalf("oversized output accepted: %d %v", n, err)
	}
}

// Run only on an explicitly selected owned Linux lab. No networking changes.
func TestNativeLANHostInventoryLiveRead(t *testing.T) {
	if os.Getenv("BOXWEAVE_TEST_LAN_HOST_READ") != "1" {
		t.Skip("explicit read-only lab observation required")
	}
	got, err := nativeLANHostSnapshot(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if len(got.Links) == 0 || len(got.Addresses) == 0 || len(got.Rules4) == 0 || len(got.Rules6) == 0 {
		t.Fatal("incomplete kernel observation")
	}
	t.Logf("observed links=%d addresses=%d IPv4 routes=%d IPv6 routes=%d IPv4 rules=%d IPv6 rules=%d nexthops=%d", len(got.Links), len(got.Addresses), len(got.Routes4), len(got.Routes6), len(got.Rules4), len(got.Rules6), len(got.Nexthops))
}
