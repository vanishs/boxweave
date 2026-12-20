package lanpolicy

import (
	"net/netip"
	"reflect"
	"slices"
	"testing"
)

func prefixes(s ...string) []netip.Prefix {
	var p []netip.Prefix
	for _, x := range s {
		p = append(p, netip.MustParsePrefix(x))
	}
	return p
}
func addresses(s ...string) []netip.Addr {
	var a []netip.Addr
	for _, x := range s {
		a = append(a, netip.MustParseAddr(x))
	}
	return a
}
func fixture() Inventory {
	return Inventory{
		Own:     prefixes("10.146.117.0/24", "fd42:1db3:7347:7a9a::/64"),
		Foreign: prefixes("10.5.100.0/24", "172.20.0.0/16", "2001:db8:1234::/64"),
		Host:    addresses("10.146.117.1", "fd42:1db3:7347:7a9a::1", "192.168.9.252"),
	}
}
func denied(p Policy, addr string) bool {
	a := netip.MustParseAddr(addr)
	for _, r := range append(slices.Clone(p.RejectIPv4), p.RejectIPv6...) {
		if r.Contains(a) {
			return true
		}
	}
	return false
}
func TestLANAndBoxIsolation(t *testing.T) {
	p, err := Compile(fixture())
	if err != nil {
		t.Fatal(err)
	}
	for _, addr := range []string{"192.168.9.230", "10.50.0.2", "172.16.1.2", "100.64.1.2", "198.18.1.2", "fd12::42", "192.0.0.9", "192.0.0.10", "8.8.8.8", "2606:4700::1111"} {
		if denied(p, addr) {
			t.Errorf("non-workload address rejected: %s", addr)
		}
	}
	for _, addr := range []string{"10.146.117.152", "fd42:1db3:7347:7a9a::1234", "10.5.100.42", "172.20.2.3", "2001:db8:1234::2", "10.146.117.1", "fd42:1db3:7347:7a9a::1", "192.168.9.252", "169.254.169.254", "127.0.0.1", "::1", "224.0.0.251"} {
		if !denied(p, addr) {
			t.Errorf("protected destination was not rejected: %s", addr)
		}
	}
}
func TestExactPeerCarveOut(t *testing.T) {
	in := fixture()
	in.PeerEndpoints = addresses("10.146.117.152", "10.146.117.215", "fd42:1db3:7347:7a9a::1234")
	p, err := Compile(in)
	if err != nil {
		t.Fatal(err)
	}
	for _, a := range in.PeerEndpoints {
		if denied(p, a.String()) {
			t.Fatalf("peer not carved: %s", a)
		}
	}
	for _, a := range []string{"10.146.117.151", "10.146.117.153", "10.146.117.214", "10.146.117.216", "fd42:1db3:7347:7a9a::1235", "192.168.9.252", "10.5.100.42"} {
		if !denied(p, a) {
			t.Fatalf("carve opened adjacent/protected destination: %s", a)
		}
	}
	slices.Reverse(in.PeerEndpoints)
	slices.Reverse(in.Own)
	slices.Reverse(in.Foreign)
	slices.Reverse(in.Host)
	q, err := Compile(in)
	if err != nil || !reflect.DeepEqual(p, q) {
		t.Fatal("policy not deterministic", err)
	}
}
func TestUsableHost(t *testing.T) {
	for _, tc := range []struct {
		prefix, address string
		want            bool
	}{
		{"10.0.0.1/23", "10.0.0.255", true},
		{"10.0.0.1/23", "10.0.1.255", false},
		{"10.0.0.1/23", "10.0.0.0", false},
		{"10.0.0.1/23", "10.0.2.1", false},
		{"fd83::1/64", "fd83::ffff:ffff:ffff:ffff", true},
		{"fd83::1/64", "fd83::", false},
	} {
		if UsableHost(netip.MustParsePrefix(tc.prefix), netip.MustParseAddr(tc.address)) != tc.want {
			t.Errorf("unexpected usability for %s on %s", tc.address, tc.prefix)
		}
	}
}

func TestRejectUnsafeInventory(t *testing.T) {
	for name, mutate := range map[string]func(*Inventory){
		"missing gateway":      func(i *Inventory) { i.Host = nil },
		"missing IPv6 gateway": func(i *Inventory) { i.Host = addresses("10.146.117.1") },
		"overlap":              func(i *Inventory) { i.Foreign = prefixes("10.146.0.0/16") },
		"default route":        func(i *Inventory) { i.Foreign = prefixes("0.0.0.0/0") },
		"broadcast peer":       func(i *Inventory) { i.PeerEndpoints = addresses("10.146.117.255") },
		"broadcast gateway":    func(i *Inventory) { i.Host[0] = netip.MustParseAddr("10.146.117.255") },
		"host peer":            func(i *Inventory) { i.PeerEndpoints = addresses("10.146.117.1") },
		"foreign peer":         func(i *Inventory) { i.PeerEndpoints = addresses("10.5.100.42") },
		"duplicate peer":       func(i *Inventory) { i.PeerEndpoints = addresses("10.146.117.152", "10.146.117.152") },
	} {
		t.Run(name, func(t *testing.T) {
			i := fixture()
			mutate(&i)
			if _, err := Compile(i); err == nil {
				t.Fatal("unsafe input accepted")
			}
		})
	}
}
